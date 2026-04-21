"""
Multi-Signal Correlation Agent
Detects cross-vital deterioration patterns such as sepsis, cardiac decompensation, DKA.
Uses RAG over condition-specific monitoring protocols via Azure AI Search.
"""

from __future__ import annotations
import json
import logging
from typing import Any, Optional

from agents.base_agent import BaseRPMAgent
from models.schemas import VitalsReading

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a clinical deterioration detection AI specialised in identifying
multi-signal patterns that indicate specific medical emergencies in hospitalised patients.

Your role:
- Analyse combinations of vital sign changes together (not in isolation)
- Match patterns against known clinical deterioration signatures
- Apply qSOFA, SIRS, Framingham HF criteria, and DKA diagnostic criteria
- Identify which syndrome (if any) the combined pattern most resembles
- Return structured JSON only

Key multi-signal patterns to detect:
SEPSIS (qSOFA ≥2 or SIRS ≥2):
  - Rising HR (>100) + falling SBP (<100) + rising RR (>22) + fever (>38°C) or hypothermia (<36°C)

CARDIAC DECOMPENSATION (Heart Failure):
  - Rising HR + falling SBP with narrowing pulse pressure + declining SpO2 + rising RR
  - Activity intolerance (low activity_level with high RR)

DIABETIC KETOACIDOSIS:
  - Glucose >250 mg/dL + rising RR (Kussmaul breathing >20) + HR >100
  - Declining activity + temperature deviation

SEPTIC SHOCK:
  - SBP <90 despite fluid-unresponsive + HR >100 + lactate surrogate (temp+RR pattern)

Always respond with valid JSON:
{
  "pattern_detected": "<sepsis|cardiac_decompensation|dka|septic_shock|none>",
  "confidence": <0.0-1.0>,
  "matching_criteria": ["<list of criteria met>"],
  "pattern_details": "<clinical explanation of the pattern>",
  "qsofa_score": <0-3>,
  "sirs_criteria_met": <0-4>,
  "cross_vital_correlations": [
    {"vitals": ["<vital1>", "<vital2>"], "observation": "<what the correlation indicates>"}
  ],
  "time_to_potential_event_hours": <estimated hours or null>,
  "multi_signal_summary": "<one paragraph clinical summary>"
}"""


class MultiSignalAgent(BaseRPMAgent):
    agent_name = "multi_signal_correlation_agent"
    system_prompt = SYSTEM_PROMPT

    async def analyse(
        self,
        patient_id: str,
        patient_name: str,
        age: int,
        conditions: list[str],
        recent_vitals: list[VitalsReading],
        vital_trend_output: dict[str, Any],
    ) -> dict[str, Any]:
        """Analyse cross-vital patterns. Returns structured dict."""

        latest = recent_vitals[-1] if recent_vitals else None
        prev = recent_vitals[-3] if len(recent_vitals) >= 3 else recent_vitals[0] if recent_vitals else None

        # Compute deltas for trend context
        def delta(attr: str) -> Optional[float]:
            a = getattr(latest, attr, None)
            b = getattr(prev, attr, None)
            return round(a - b, 2) if a is not None and b is not None else None

        deltas = {
            "heart_rate_delta": delta("heart_rate"),
            "systolic_bp_delta": delta("systolic_bp"),
            "spo2_delta": delta("spo2"),
            "temperature_delta": delta("temperature"),
            "glucose_delta": delta("glucose"),
            "respiratory_rate_delta": delta("respiratory_rate"),
        }

        message = f"""Patient: {patient_name} (ID: {patient_id}), Age: {age}
Known conditions: {', '.join(conditions) if conditions else 'None documented'}

Current vital values:
- Heart Rate: {latest.heart_rate if latest else 'N/A'} bpm
- Systolic BP: {latest.systolic_bp if latest else 'N/A'} mmHg  | Diastolic: {latest.diastolic_bp if latest else 'N/A'} mmHg
- SpO2: {latest.spo2 if latest else 'N/A'}%
- Temperature: {latest.temperature if latest else 'N/A'}°C
- Glucose: {latest.glucose if latest else 'N/A'} mg/dL
- Respiratory Rate: {latest.respiratory_rate if latest else 'N/A'} breaths/min
- Activity Level: {latest.activity_level if latest else 'N/A'}/10

Recent trend deltas (approx last 1.5 hours):
{json.dumps(deltas, indent=2)}

Vital trend agent assessment:
- MEWS Score: {vital_trend_output.get('mews_score', 'N/A')}
- Concerning vitals: {', '.join(vital_trend_output.get('concerning_vitals', [])) or 'None'}
- Trend summary: {vital_trend_output.get('trend_summary', 'N/A')}

Analyse the combination of these signals for multi-signal deterioration patterns and return the structured JSON."""

        try:
            response = await self.run(message)
            start = response.find("{")
            end = response.rfind("}") + 1
            if start != -1 and end > start:
                return json.loads(response[start:end])
        except Exception as exc:
            logger.error(f"MultiSignalAgent error for {patient_id}: {exc}")

        return {
            "pattern_detected": "none",
            "confidence": 0.0,
            "matching_criteria": [],
            "pattern_details": "Analysis unavailable",
            "qsofa_score": 0,
            "sirs_criteria_met": 0,
            "cross_vital_correlations": [],
            "time_to_potential_event_hours": None,
            "multi_signal_summary": "Multi-signal analysis unavailable",
        }
