"""
Agent Orchestrator
Runs the 4-agent pipeline per patient:
  VitalTrendAgent → MultiSignalAgent → PredictiveRiskAgent → TriageAgent

Supports:
  - Scheduled runs every 15 minutes per patient
  - Immediate event-driven override for acute anomalies from Stream Analytics
"""

from __future__ import annotations
import asyncio
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

from agents.vital_trend_agent import VitalTrendAgent
from agents.multi_signal_agent import MultiSignalAgent
from agents.predictive_risk_agent import PredictiveRiskAgent
from agents.triage_agent import TriageAgent
from models.schemas import AgentLog, AlertSeverity, PatientState, VitalsReading
from services.cosmos_service import CosmosService
from services.notification_service import NotificationService

logger = logging.getLogger(__name__)


class AgentOrchestrator:
    def __init__(
        self,
        cosmos: CosmosService,
        notification: NotificationService,
    ):
        self.cosmos = cosmos
        self.notification = notification
        self.vital_agent = VitalTrendAgent()
        self.multi_signal_agent = MultiSignalAgent()
        self.predictive_agent = PredictiveRiskAgent()
        self.triage_agent = TriageAgent()
        self._patient_locks: dict[str, asyncio.Lock] = {}

    async def init(self):
        """Initialise all agents (create/retrieve from AI Foundry)."""
        await asyncio.gather(
            self.vital_agent.init(),
            self.multi_signal_agent.init(),
            self.predictive_agent.init(),
            self.triage_agent.init(),
        )
        logger.info("All 4 agents initialised successfully")

    async def close(self):
        await asyncio.gather(
            self.vital_agent.close(),
            self.multi_signal_agent.close(),
            self.predictive_agent.close(),
            self.triage_agent.close(),
        )

    def _get_lock(self, patient_id: str) -> asyncio.Lock:
        """Per-patient lock to prevent concurrent pipeline runs."""
        if patient_id not in self._patient_locks:
            self._patient_locks[patient_id] = asyncio.Lock()
        return self._patient_locks[patient_id]

    async def run_pipeline(self, patient_id: str, triggered_by: str = "scheduled") -> Optional[str]:
        """
        Execute the full 4-agent pipeline for a patient.
        Returns alert ID if an alert was generated, else None.
        """
        lock = self._get_lock(patient_id)
        if lock.locked():
            logger.debug(f"[{patient_id}] Pipeline already running, skipping duplicate trigger")
            return None

        async with lock:
            start_ms = int(time.time() * 1000)
            logger.info(f"[{patient_id}] Starting agent pipeline (trigger={triggered_by})")

            patient = await self.cosmos.get_patient(patient_id)
            if not patient:
                logger.warning(f"[{patient_id}] Patient not found in Cosmos DB")
                return None

            recent_vitals = await self.cosmos.get_recent_vitals(patient_id, limit=12)
            if not recent_vitals:
                logger.warning(f"[{patient_id}] No vitals available for agent analysis")
                return None

            # ── Step 1: Vital Trend Agent ────────────────────────────────
            vital_output = await self.vital_agent.analyse(
                patient_id=patient.patient_id,
                patient_name=patient.name,
                age=patient.age,
                conditions=patient.conditions,
                recent_vitals=recent_vitals,
            )
            logger.debug(f"[{patient_id}] VitalTrend done: MEWS={vital_output.get('mews_score')}")

            # ── Step 2: Multi-Signal Correlation Agent ───────────────────
            multi_output = await self.multi_signal_agent.analyse(
                patient_id=patient.patient_id,
                patient_name=patient.name,
                age=patient.age,
                conditions=patient.conditions,
                recent_vitals=recent_vitals,
                vital_trend_output=vital_output,
            )
            logger.debug(f"[{patient_id}] MultiSignal done: pattern={multi_output.get('pattern_detected')}")

            # ── Step 3: Predictive Risk Agent ────────────────────────────
            predictive_output = await self.predictive_agent.analyse(
                patient=patient,
                recent_vitals=recent_vitals,
                vital_trend_output=vital_output,
                multi_signal_output=multi_output,
            )
            risk_score = float(predictive_output.get("overall_risk_score", 0))
            logger.debug(f"[{patient_id}] PredictiveRisk done: score={risk_score:.1f}")

            # ── Step 4: Alert Triage Agent ───────────────────────────────
            triage_output, alert = await self.triage_agent.triage(
                patient=patient,
                vital_trend_output=vital_output,
                multi_signal_output=multi_output,
                predictive_risk_output=predictive_output,
            )
            severity = AlertSeverity(triage_output.get("severity", "Informational"))
            logger.info(f"[{patient_id}] Triage done: severity={severity.value} risk={risk_score:.1f}")

            # ── Persist results ──────────────────────────────────────────
            alert_id = None

            if alert:
                await self.cosmos.save_alert(alert)
                alert_id = alert.id
                # Update patient state
                if recent_vitals:
                    await self.cosmos.update_patient_vitals_and_risk(
                        patient_id, recent_vitals[-1], risk_score, severity
                    )
                # Push notification for Critical/Urgent
                await self.notification.notify_alert(alert)
                await self.notification.notify_vitals_update(patient_id, risk_score, severity.value)
            else:
                # Still update risk score even if alert suppressed
                if recent_vitals:
                    await self.cosmos.update_patient_vitals_and_risk(
                        patient_id, recent_vitals[-1], risk_score, severity
                    )
                await self.notification.notify_vitals_update(patient_id, risk_score, severity.value)

            # ── Save agent decision log ──────────────────────────────────
            duration_ms = int(time.time() * 1000) - start_ms
            log = AgentLog(
                id=str(uuid.uuid4()),
                patient_id=patient_id,
                run_timestamp=datetime.now(timezone.utc),
                vital_trend_output=vital_output,
                multi_signal_output=multi_output,
                predictive_risk_output=predictive_output,
                triage_output=triage_output,
                total_duration_ms=duration_ms,
            )
            await self.cosmos.save_agent_log(log)
            logger.info(f"[{patient_id}] Pipeline complete in {duration_ms}ms, alert_id={alert_id}")

            return alert_id

    async def run_scheduled_pipeline(self, interval_seconds: int = 900):
        """
        Continuously run the agent pipeline for all patients every interval_seconds (default 15 min).
        Runs patients in batches to limit concurrent agent calls.
        """
        BATCH_SIZE = 10
        logger.info(f"Scheduled pipeline started (interval={interval_seconds}s, batch={BATCH_SIZE})")

        while True:
            patients = await self.cosmos.list_patients()
            patient_ids = [p.patient_id for p in patients]
            logger.info(f"Scheduled run: processing {len(patient_ids)} patients")

            for i in range(0, len(patient_ids), BATCH_SIZE):
                batch = patient_ids[i:i + BATCH_SIZE]
                tasks = [self.run_pipeline(pid, triggered_by="scheduled") for pid in batch]
                await asyncio.gather(*tasks, return_exceptions=True)
                # Brief pause between batches
                await asyncio.sleep(2)

            await asyncio.sleep(interval_seconds)

    async def trigger_immediate(self, patient_id: str):
        """Event-driven override — called by Stream Analytics anomaly webhook."""
        logger.info(f"[{patient_id}] Immediate pipeline trigger (acute anomaly)")
        return await self.run_pipeline(patient_id, triggered_by="acute_anomaly")
