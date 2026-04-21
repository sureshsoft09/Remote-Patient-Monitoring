"""
Alert Triage Agent
Synthesises outputs from all 3 upstream agents, assigns a severity tier,
generates clinical rationale and recommended actions, and determines notification routing.
"""

from __future__ import annotations
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from agents.base_agent import BaseRPMAgent
from models.schemas import Alert, AlertSeverity, PatientState

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are an expert clinical alert triage AI. You synthesise assessments from
multiple monitoring agents and produce a final prioritised alert for a patient's care team.

Severity tiers and criteria:
- CRITICAL: Immediate life threat. Risk score ≥75 OR MEWS ≥7 OR pattern confidence ≥0.85 + septic_shock/cardiac_arrest.
  Action required within minutes. Page on-call physician immediately.
- URGENT: Serious concern requiring prompt attention within 1 hour. Risk score 50-74 OR MEWS 5-6 OR
  confirmed deterioration pattern with confidence ≥0.6.
- WATCH: Patient trending poorly; needs close monitoring. Risk score 25-49 OR MEWS 3-4 OR
  single vital threshold breach with upward trend.
- INFORMATIONAL: Minor deviation from baseline, no immediate concern. Risk score <25 OR MEWS ≤2.

Alert suppression rules (to reduce fatigue):
- Do NOT generate a new alert if the severity is lower than the patient's current alert severity
  and the previous alert was acknowledged within the last 2 hours
- Batch INFORMATIONAL updates — only generate if no informational alert in last 4 hours

Always respond with valid JSON:
{
  "severity": "<Critical|Urgent|Watch|Informational>",
  "scenario_detected": "<sepsis|cardiac_decompensation|dka|none|multiple>",
  "risk_score": <0-100 float — use the overall_risk_score from predictive agent>,
  "clinical_rationale": "<2-3 sentence clinical justification for this severity tier>",
  "recommended_actions": ["<action 1>", "<action 2>", "<action 3>"],
  "notification_routing": "<immediate_page|urgent_notification|dashboard_queue|batch_update>",
  "vital_trend_summary": "<one sentence from vital trend agent>",
  "multi_signal_summary": "<one sentence from multi-signal agent>",
  "predictive_summary": "<one sentence from predictive risk agent>",
  "generate_alert": <true|false — false suppresses alert creation>,
  "suppression_reason": "<reason if generate_alert is false, else null>"
}"""


class TriageAgent(BaseRPMAgent):
    agent_name = "alert_triage_agent"
    system_prompt = SYSTEM_PROMPT

    async def triage(
        self,
        patient: PatientState,
        vital_trend_output: dict[str, Any],
        multi_signal_output: dict[str, Any],
        predictive_risk_output: dict[str, Any],
    ) -> tuple[dict[str, Any], Alert | None]:
        """
        Run triage. Returns (triage_output_dict, Alert | None).
        Alert is None when the agent decides to suppress.
        """

        message = f"""Patient: {patient.name} (ID: {patient.patient_id}), Age: {patient.age}
Known conditions: {', '.join(patient.conditions) if patient.conditions else 'None'}
Current alert severity on record: {patient.alert_severity.value}

=== Vital Trend Agent Output ===
MEWS Score: {vital_trend_output.get('mews_score', 0)}
Concerning vitals: {', '.join(vital_trend_output.get('concerning_vitals', [])) or 'None'}
Requires escalation: {vital_trend_output.get('requires_escalation', False)}
Summary: {vital_trend_output.get('trend_summary', 'N/A')}

=== Multi-Signal Correlation Agent Output ===
Pattern detected: {multi_signal_output.get('pattern_detected', 'none')}
Confidence: {multi_signal_output.get('confidence', 0):.2f}
qSOFA score: {multi_signal_output.get('qsofa_score', 0)} | SIRS criteria: {multi_signal_output.get('sirs_criteria_met', 0)}
Summary: {multi_signal_output.get('multi_signal_summary', 'N/A')}

=== Predictive Risk Agent Output ===
Overall risk score: {predictive_risk_output.get('overall_risk_score', 0):.1f}/100
ML risk score: {predictive_risk_output.get('ml_risk_score', 0):.1f}/100
Adverse event probability 24h: {predictive_risk_output.get('adverse_event_probability_24h', 0):.2f}
Most likely adverse event: {predictive_risk_output.get('most_likely_adverse_event', 'none')}
Confidence level: {predictive_risk_output.get('confidence_level', 'low')}
Key risk factors: {', '.join(predictive_risk_output.get('key_risk_factors', [])) or 'None'}
Monitoring recommendation: {predictive_risk_output.get('recommended_monitoring_intensity', 'standard')}
Clinical prediction: {predictive_risk_output.get('clinical_prediction', 'N/A')}

Triage this patient and return the structured JSON."""

        triage_result = {
            "severity": "Informational",
            "scenario_detected": "none",
            "risk_score": predictive_risk_output.get("overall_risk_score", 0),
            "clinical_rationale": "Triage analysis unavailable",
            "recommended_actions": ["Continue routine monitoring"],
            "notification_routing": "batch_update",
            "vital_trend_summary": vital_trend_output.get("trend_summary", ""),
            "multi_signal_summary": multi_signal_output.get("multi_signal_summary", ""),
            "predictive_summary": predictive_risk_output.get("clinical_prediction", ""),
            "generate_alert": True,
            "suppression_reason": None,
        }

        try:
            response = await self.run(message)
            start = response.find("{")
            end = response.rfind("}") + 1
            if start != -1 and end > start:
                triage_result = json.loads(response[start:end])
        except Exception as exc:
            logger.error(f"TriageAgent error for {patient.patient_id}: {exc}")

        # Build Alert object if not suppressed
        alert = None
        if triage_result.get("generate_alert", True):
            try:
                severity = AlertSeverity(triage_result["severity"])
            except ValueError:
                severity = AlertSeverity.INFORMATIONAL

            alert = Alert(
                id=str(uuid.uuid4()),
                patient_id=patient.patient_id,
                patient_name=patient.name,
                severity=severity,
                scenario_detected=triage_result.get("scenario_detected", "none"),
                risk_score=float(triage_result.get("risk_score", 0)),
                clinical_rationale=triage_result.get("clinical_rationale", ""),
                recommended_actions=triage_result.get("recommended_actions", []),
                vital_trend_summary=triage_result.get("vital_trend_summary", ""),
                multi_signal_summary=triage_result.get("multi_signal_summary", ""),
                predictive_summary=triage_result.get("predictive_summary", ""),
                created_at=datetime.now(timezone.utc),
            )

        return triage_result, alert
