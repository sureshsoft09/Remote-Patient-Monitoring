"""
Cosmos DB service layer — CRUD for patients, vitals, alerts, and agent logs.
"""

from __future__ import annotations
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional, Any

from azure.cosmos.aio import CosmosClient
from azure.cosmos import PartitionKey, exceptions as cosmos_exc
from pydantic_settings import BaseSettings

from models.schemas import PatientState, VitalsReading, Alert, AgentLog, AlertSeverity

logger = logging.getLogger(__name__)


class CosmosSettings(BaseSettings):
    cosmos_endpoint: str
    cosmos_key: str
    cosmos_database: str = "rpm_db"
    cosmos_patients_container: str = "patients"
    cosmos_vitals_container: str = "vitals"
    cosmos_alerts_container: str = "alerts"
    cosmos_agent_logs_container: str = "agent_logs"

    class Config:
        env_file = ".env"
        extra = "ignore"


class CosmosService:
    def __init__(self):
        self.settings = CosmosSettings()
        self._client: Optional[CosmosClient] = None
        self._db = None
        self._containers: dict = {}

    async def init(self):
        self._client = CosmosClient(self.settings.cosmos_endpoint, self.settings.cosmos_key)
        self._db = self._client.get_database_client(self.settings.cosmos_database)

        # Ensure containers exist
        await self._ensure_container(self.settings.cosmos_patients_container, "/patient_id")
        await self._ensure_container(self.settings.cosmos_vitals_container, "/patient_id")
        await self._ensure_container(self.settings.cosmos_alerts_container, "/patient_id")
        await self._ensure_container(self.settings.cosmos_agent_logs_container, "/patient_id")

        logger.info("CosmosDB initialised successfully")

    async def close(self):
        if self._client:
            await self._client.close()

    async def _ensure_container(self, name: str, partition_key: str):
        try:
            container = await self._db.create_container_if_not_exists(
                id=name, partition_key=PartitionKey(path=partition_key)
            )
            self._containers[name] = container
        except Exception as exc:
            logger.error(f"Failed to ensure container {name}: {exc}")
            # Fall back to getting existing container
            self._containers[name] = self._db.get_container_client(name)

    def _c(self, name: str):
        return self._containers[name]

    # ─────────────────────────────────────────────
    # Patient State
    # ─────────────────────────────────────────────

    async def upsert_patient(self, patient: PatientState) -> PatientState:
        doc = patient.model_dump(mode="json")
        doc["id"] = patient.patient_id
        await self._c(self.settings.cosmos_patients_container).upsert_item(doc)
        return patient

    async def get_patient(self, patient_id: str) -> Optional[PatientState]:
        try:
            doc = await self._c(self.settings.cosmos_patients_container).read_item(
                item=patient_id, partition_key=patient_id
            )
            return PatientState(**doc)
        except cosmos_exc.CosmosResourceNotFoundError:
            return None

    async def list_patients(self) -> list[PatientState]:
        query = "SELECT * FROM c ORDER BY c.risk_score DESC"
        items = self._c(self.settings.cosmos_patients_container).query_items(
            query=query, enable_cross_partition_query=True
        )
        return [PatientState(**item) async for item in items]

    async def update_patient_vitals_and_risk(
        self, patient_id: str, vitals: VitalsReading, risk_score: float, severity: AlertSeverity
    ):
        patient = await self.get_patient(patient_id)
        if not patient:
            return
        patient.current_vitals = vitals
        patient.risk_score = risk_score
        patient.alert_severity = severity
        patient.last_updated = datetime.now(timezone.utc)

        # Keep rolling 48-reading history (48 × 30min = 24h)
        patient.vitals_history.append(vitals)
        if len(patient.vitals_history) > 48:
            patient.vitals_history = patient.vitals_history[-48:]

        await self.upsert_patient(patient)

    # ─────────────────────────────────────────────
    # Vitals
    # ─────────────────────────────────────────────

    async def save_vitals(self, vitals: VitalsReading):
        doc = vitals.model_dump(mode="json")
        doc["id"] = f"{vitals.patient_id}-{vitals.timestamp.isoformat()}"
        await self._c(self.settings.cosmos_vitals_container).upsert_item(doc)

    async def get_recent_vitals(self, patient_id: str, limit: int = 48) -> list[VitalsReading]:
        query = (
            f"SELECT TOP {limit} * FROM c "
            f"WHERE c.patient_id = @pid "
            f"ORDER BY c.timestamp DESC"
        )
        items = self._c(self.settings.cosmos_vitals_container).query_items(
            query=query,
            parameters=[{"name": "@pid", "value": patient_id}]
        )
        readings = [VitalsReading(**item) async for item in items]
        return list(reversed(readings))

    # ─────────────────────────────────────────────
    # Alerts
    # ─────────────────────────────────────────────

    async def save_alert(self, alert: Alert) -> Alert:
        doc = alert.model_dump(mode="json")
        await self._c(self.settings.cosmos_alerts_container).upsert_item(doc)
        return alert

    async def get_alert(self, alert_id: str, patient_id: str) -> Optional[Alert]:
        try:
            doc = await self._c(self.settings.cosmos_alerts_container).read_item(
                item=alert_id, partition_key=patient_id
            )
            return Alert(**doc)
        except cosmos_exc.CosmosResourceNotFoundError:
            return None

    async def list_alerts(
        self,
        severity: Optional[AlertSeverity] = None,
        acknowledged: Optional[bool] = None,
        limit: int = 100
    ) -> list[Alert]:
        conditions = []
        params: list[dict] = []

        if severity:
            conditions.append("c.severity = @severity")
            params.append({"name": "@severity", "value": severity.value})
        if acknowledged is not None:
            conditions.append("c.acknowledged = @ack")
            params.append({"name": "@ack", "value": acknowledged})

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        query = f"SELECT TOP {limit} * FROM c {where} ORDER BY c.created_at DESC"

        items = self._c(self.settings.cosmos_alerts_container).query_items(
            query=query, parameters=params, enable_cross_partition_query=True
        )
        return [Alert(**item) async for item in items]

    async def acknowledge_alert(self, alert_id: str, patient_id: str, acknowledged_by: str) -> Optional[Alert]:
        alert = await self.get_alert(alert_id, patient_id)
        if not alert:
            return None
        alert.acknowledged = True
        alert.acknowledged_by = acknowledged_by
        alert.updated_at = datetime.now(timezone.utc)
        await self.save_alert(alert)
        return alert

    # ─────────────────────────────────────────────
    # Agent Logs
    # ─────────────────────────────────────────────

    async def save_agent_log(self, log: AgentLog):
        doc = log.model_dump(mode="json")
        await self._c(self.settings.cosmos_agent_logs_container).upsert_item(doc)

    async def get_agent_log(self, patient_id: str) -> Optional[AgentLog]:
        query = (
            "SELECT TOP 1 * FROM c "
            "WHERE c.patient_id = @pid "
            "ORDER BY c.run_timestamp DESC"
        )
        items = self._c(self.settings.cosmos_agent_logs_container).query_items(
            query=query,
            parameters=[{"name": "@pid", "value": patient_id}]
        )
        async for item in items:
            return AgentLog(**item)
        return None
