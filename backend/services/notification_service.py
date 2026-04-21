"""
WebSocket notification service.
Manages connected React frontend clients and broadcasts push notifications
for Critical and Urgent alerts in real time.
"""

from __future__ import annotations
import json
import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket
from models.schemas import Alert, AlertSeverity, PushNotification

logger = logging.getLogger(__name__)


class NotificationService:
    def __init__(self):
        self._connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self._connections.append(websocket)
        logger.info(f"WebSocket client connected. Total: {len(self._connections)}")

    def disconnect(self, websocket: WebSocket):
        if websocket in self._connections:
            self._connections.remove(websocket)
        logger.info(f"WebSocket client disconnected. Total: {len(self._connections)}")

    async def broadcast(self, payload: dict[str, Any]):
        """Send JSON payload to all connected clients, removing dead connections."""
        message = json.dumps(payload, default=str)
        dead = []
        for ws in self._connections:
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)

    async def notify_alert(self, alert: Alert):
        """Push a notification for Critical or Urgent alerts."""
        if alert.severity not in (AlertSeverity.CRITICAL, AlertSeverity.URGENT):
            return

        notification = PushNotification(
            type="alert",
            alert_id=alert.id,
            patient_id=alert.patient_id,
            patient_name=alert.patient_name,
            severity=alert.severity,
            risk_score=alert.risk_score,
            clinical_rationale=alert.clinical_rationale,
            recommended_actions=alert.recommended_actions,
            timestamp=datetime.now(timezone.utc),
        )

        await self.broadcast(notification.model_dump(mode="json"))
        logger.info(
            f"Push notification sent: {alert.severity.value} alert for "
            f"{alert.patient_name} (risk={alert.risk_score:.1f}) to "
            f"{len(self._connections)} client(s)"
        )

    async def notify_vitals_update(self, patient_id: str, risk_score: float, severity: str):
        """Lightweight vitals update broadcast for dashboard real-time refresh."""
        await self.broadcast({
            "type": "vitals_update",
            "patient_id": patient_id,
            "risk_score": risk_score,
            "severity": severity,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })


# Singleton
notification_service = NotificationService()
