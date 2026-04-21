"""
FastAPI route definitions for the RPM backend.
"""

from __future__ import annotations
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, Query
from fastapi.responses import JSONResponse

from models.schemas import (
    Alert, AlertAcknowledgeRequest, AlertSeverity,
    DashboardStats, PatientState, PatientSummary
)
from services.cosmos_service import CosmosService
from services.notification_service import notification_service

logger = logging.getLogger(__name__)

router = APIRouter()


# ─────────────────────────────────────────────
# Dependency injection helpers
# ─────────────────────────────────────────────

def get_cosmos() -> CosmosService:
    from main import cosmos_service
    return cosmos_service


def get_orchestrator():
    from main import orchestrator
    return orchestrator


# ─────────────────────────────────────────────
# WebSocket — real-time push notifications
# ─────────────────────────────────────────────

@router.websocket("/ws/notifications")
async def websocket_notifications(websocket: WebSocket):
    await notification_service.connect(websocket)
    try:
        while True:
            # Keep connection alive; client sends pings
            await websocket.receive_text()
    except WebSocketDisconnect:
        notification_service.disconnect(websocket)


# ─────────────────────────────────────────────
# Dashboard
# ─────────────────────────────────────────────

@router.get("/dashboard/stats", response_model=DashboardStats)
async def get_dashboard_stats(cosmos: CosmosService = Depends(get_cosmos)):
    patients = await cosmos.list_patients()
    recent_alerts = await cosmos.list_alerts(limit=1000)

    from datetime import datetime, timezone, timedelta
    one_hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)
    alerts_last_hour = sum(1 for a in recent_alerts if a.created_at and a.created_at >= one_hour_ago)

    return DashboardStats(
        total_patients=len(patients),
        critical_count=sum(1 for p in patients if p.alert_severity == AlertSeverity.CRITICAL),
        urgent_count=sum(1 for p in patients if p.alert_severity == AlertSeverity.URGENT),
        watch_count=sum(1 for p in patients if p.alert_severity == AlertSeverity.WATCH),
        informational_count=sum(1 for p in patients if p.alert_severity == AlertSeverity.INFORMATIONAL),
        avg_risk_score=round(sum(p.risk_score for p in patients) / max(len(patients), 1), 1),
        alerts_last_hour=alerts_last_hour,
    )


# ─────────────────────────────────────────────
# Patients
# ─────────────────────────────────────────────

@router.get("/patients", response_model=list[PatientSummary])
async def list_patients(cosmos: CosmosService = Depends(get_cosmos)):
    patients = await cosmos.list_patients()
    return [
        PatientSummary(
            patient_id=p.patient_id,
            name=p.name,
            age=p.age,
            gender=p.gender,
            conditions=p.conditions,
            risk_score=p.risk_score,
            alert_severity=p.alert_severity,
            current_vitals=p.current_vitals,
            last_updated=p.last_updated,
        )
        for p in patients
    ]


@router.get("/patients/{patient_id}", response_model=PatientState)
async def get_patient(patient_id: str, cosmos: CosmosService = Depends(get_cosmos)):
    patient = await cosmos.get_patient(patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")
    return patient


@router.get("/patients/{patient_id}/vitals")
async def get_patient_vitals(
    patient_id: str,
    limit: int = Query(default=48, ge=1, le=200),
    cosmos: CosmosService = Depends(get_cosmos)
):
    vitals = await cosmos.get_recent_vitals(patient_id, limit=limit)
    return vitals


@router.get("/patients/{patient_id}/agent-log")
async def get_patient_agent_log(patient_id: str, cosmos: CosmosService = Depends(get_cosmos)):
    log = await cosmos.get_agent_log(patient_id)
    if not log:
        raise HTTPException(status_code=404, detail="No agent log found for this patient")
    return log


@router.post("/patients/{patient_id}/trigger-analysis")
async def trigger_patient_analysis(
    patient_id: str,
    orchestrator=Depends(get_orchestrator),
    cosmos: CosmosService = Depends(get_cosmos)
):
    patient = await cosmos.get_patient(patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")

    alert_id = await orchestrator.trigger_immediate(patient_id)
    return {"status": "triggered", "patient_id": patient_id, "alert_id": alert_id}


# ─────────────────────────────────────────────
# Alerts
# ─────────────────────────────────────────────

@router.get("/alerts", response_model=list[Alert])
async def list_alerts(
    severity: Optional[AlertSeverity] = Query(default=None),
    acknowledged: Optional[bool] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    cosmos: CosmosService = Depends(get_cosmos)
):
    return await cosmos.list_alerts(severity=severity, acknowledged=acknowledged, limit=limit)


@router.get("/alerts/{alert_id}", response_model=Alert)
async def get_alert(
    alert_id: str,
    patient_id: str = Query(...),
    cosmos: CosmosService = Depends(get_cosmos)
):
    alert = await cosmos.get_alert(alert_id, patient_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


@router.post("/alerts/{alert_id}/acknowledge", response_model=Alert)
async def acknowledge_alert(
    alert_id: str,
    patient_id: str = Query(...),
    body: AlertAcknowledgeRequest = ...,
    cosmos: CosmosService = Depends(get_cosmos)
):
    alert = await cosmos.acknowledge_alert(alert_id, patient_id, body.acknowledged_by)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


# ─────────────────────────────────────────────
# Stream Analytics anomaly webhook
# ─────────────────────────────────────────────

@router.post("/webhook/anomaly")
async def stream_analytics_anomaly(
    payload: dict,
    orchestrator=Depends(get_orchestrator)
):
    """
    Receives acute anomaly events from Azure Stream Analytics output to Azure Functions.
    Immediately triggers the full agent pipeline for the affected patient.
    """
    patient_id = payload.get("patient_id")
    if not patient_id:
        raise HTTPException(status_code=400, detail="patient_id required")

    logger.info(f"Anomaly webhook received for {patient_id}: {payload}")
    # Fire and forget — don't block the webhook response
    import asyncio
    asyncio.create_task(orchestrator.trigger_immediate(patient_id))
    return {"status": "accepted", "patient_id": patient_id}
