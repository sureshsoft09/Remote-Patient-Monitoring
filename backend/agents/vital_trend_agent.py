"""
Vital Trend Agent
Monitors individual vital sign trends per patient and flags concerning patterns.
"""

from __future__ import annotations
import json
import logging
from typing import Any

from agents.base_agent import BaseRPMAgent
from models.schemas import VitalsReading

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a clinical vital signs monitoring AI assistant specialised in detecting
concerning trends in individual vital signs for hospitalised patients.

Your role:
- Analyse time-series vital sign data (heart rate, blood pressure, SpO2, temperature, glucose,
  respiratory rate, activity level) for a single patient
- Identify trends: rising, falling, erratic, stable
- Flag concerning patterns based on clinical thresholds and trend direction
- Apply Modified Early Warning Score (MEWS) criteria as a baseline
- Output structured JSON only — no prose

MEWS thresholds for flagging:
- Heart Rate: <40 or >130 bpm = CRITICAL, 40-50 or 100-130 = CONCERNING
- Systolic BP: <70 or >200 mmHg = CRITICAL, 70-90 or 180-200 = CONCERNING
- SpO2: <85% = CRITICAL, 85-92% = CONCERNING
- Temperature: <35°C or >39.5°C = CRITICAL, 35-36°C or 38.5-39.5°C = CONCERNING
- Respiratory Rate: <8 or >25 = CRITICAL, 8-10 or 20-25 = CONCERNING
- Glucose: <60 or >400 mg/dL = CRITICAL, 60-70 or 300-400 = CONCERNING

Always respond with valid JSON in this exact structure:
{
  "mews_score": <integer 0-14>,
  "vital_flags": {
    "heart_rate": {"trend": "rising|falling|stable|erratic", "status": "normal|concerning|critical", "value": <float>, "note": "<string>"},
    "systolic_bp": {"trend": "...", "status": "...", "value": <float>, "note": "..."},
    "spo2": {"trend": "...", "status": "...", "value": <float>, "note": "..."},
    "temperature": {"trend": "...", "status": "...", "value": <float>, "note": "..."},
    "glucose": {"trend": "...", "status": "...", "value": <float>, "note": "..."},
    "respiratory_rate": {"trend": "...", "status": "...", "value": <float>, "note": "..."}
  },
  "concerning_vitals": ["<list of vital names that are concerning or critical>"],
  "trend_summary": "<one sentence clinical summary of vital sign trends>",
  "requires_escalation": <true|false>
}"""


class VitalTrendAgent(BaseRPMAgent):
    agent_name = "vital_trend_agent"
    system_prompt = SYSTEM_PROMPT

    async def analyse(
        self,
        patient_id: str,
        patient_name: str,
        age: int,
        conditions: list[str],
        recent_vitals: list[VitalsReading],
    ) -> dict[str, Any]:
        """Analyse vital trends for a patient. Returns structured dict."""

        # Format last 6 readings for context (last 3 hours at 30-min intervals)
        history = []
        for v in recent_vitals[-6:]:
            history.append({
                "timestamp": v.timestamp.isoformat() if v.timestamp else "unknown",
                "heart_rate": v.heart_rate,
                "systolic_bp": v.systolic_bp,
                "diastolic_bp": v.diastolic_bp,
                "spo2": v.spo2,
                "temperature": v.temperature,
                "glucose": v.glucose,
                "respiratory_rate": v.respiratory_rate,
                "activity_level": v.activity_level,
            })

        latest = recent_vitals[-1] if recent_vitals else None

        message = f"""Patient: {patient_name} (ID: {patient_id}), Age: {age}
Known conditions: {', '.join(conditions) if conditions else 'None documented'}

Latest vitals:
- Heart Rate: {latest.heart_rate if latest else 'N/A'} bpm
- Blood Pressure: {latest.systolic_bp if latest else 'N/A'}/{latest.diastolic_bp if latest else 'N/A'} mmHg
- SpO2: {latest.spo2 if latest else 'N/A'}%
- Temperature: {latest.temperature if latest else 'N/A'}°C
- Glucose: {latest.glucose if latest else 'N/A'} mg/dL
- Respiratory Rate: {latest.respiratory_rate if latest else 'N/A'} breaths/min
- Activity Level: {latest.activity_level if latest else 'N/A'}/10

Vital sign history (most recent last):
{json.dumps(history, indent=2)}

Analyse the vital sign trends and return the structured JSON assessment."""

        try:
            response = await self.run(message)
            # Parse JSON from response
            start = response.find("{")
            end = response.rfind("}") + 1
            if start != -1 and end > start:
                return json.loads(response[start:end])
        except Exception as exc:
            logger.error(f"VitalTrendAgent error for {patient_id}: {exc}")

        return {
            "mews_score": 0,
            "vital_flags": {},
            "concerning_vitals": [],
            "trend_summary": "Analysis unavailable",
            "requires_escalation": False,
        }
