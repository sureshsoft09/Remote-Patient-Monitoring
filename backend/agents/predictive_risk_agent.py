"""
Predictive Risk Agent
Consumes ML model risk scores, patient history, vital trends, and multi-signal outputs
to generate a clinical deterioration prediction with confidence level and time horizon.
"""

from __future__ import annotations
import json
import logging
from typing import Any, Optional

import httpx
from pydantic_settings import BaseSettings

from agents.base_agent import BaseRPMAgent
from models.schemas import VitalsReading, PatientState

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a predictive clinical risk assessment AI. Your role is to synthesise
multiple data sources to generate a deterioration prediction for a hospitalised patient.

You receive:
1. A machine-learning model risk score (0-100)
2. Patient demographics and medical history
3. Vital trend analysis from the Vital Trend Agent
4. Multi-signal pattern analysis from the Multi-Signal Correlation Agent

Your task:
- Generate a holistic deterioration risk assessment
- Provide a probability of adverse event in the next 24 and 48 hours
- Identify the most likely adverse event type
- Explain the key contributing risk factors
- Provide a recommended monitoring intensity level

Always respond with valid JSON:
{
  "overall_risk_score": <0-100 float>,
  "adverse_event_probability_24h": <0.0-1.0>,
  "adverse_event_probability_48h": <0.0-1.0>,
  "most_likely_adverse_event": "<sepsis|cardiac_arrest|respiratory_failure|dka_crisis|hemodynamic_collapse|none>",
  "confidence_level": "<low|medium|high>",
  "key_risk_factors": ["<factor 1>", "<factor 2>", ...],
  "protective_factors": ["<factor 1>", ...],
  "recommended_monitoring_intensity": "<standard|enhanced|continuous|icu_level>",
  "time_horizon_hours": <estimated hours to potential event or null>,
  "clinical_prediction": "<2-3 sentence clinical narrative of the prediction>",
  "ml_score_alignment": "<agrees|disagrees|neutral> — whether clinical signals align with ML score"
}"""


class AMLSettings(BaseSettings):
    aml_endpoint_url: str = ""
    aml_endpoint_key: str = ""

    class Config:
        env_file = ".env"
        extra = "ignore"


class PredictiveRiskAgent(BaseRPMAgent):
    agent_name = "predictive_risk_agent"
    system_prompt = SYSTEM_PROMPT

    def __init__(self):
        super().__init__()
        self.aml_settings = AMLSettings()

    async def get_ml_risk_score(self, vitals: list[VitalsReading]) -> float:
        """Call the Azure ML endpoint for the deterioration risk score."""
        if not self.aml_settings.aml_endpoint_url:
            # Fallback: compute simple heuristic score when AML not configured
            return self._heuristic_risk_score(vitals)

        try:
            features = self._build_feature_vector(vitals)
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    self.aml_settings.aml_endpoint_url,
                    headers={
                        "Authorization": f"Bearer {self.aml_settings.aml_endpoint_key}",
                        "Content-Type": "application/json",
                    },
                    json={"data": [features]},
                )
                result = response.json()
                return float(result.get("result", [0])[0])
        except Exception as exc:
            logger.warning(f"AML endpoint call failed, using heuristic: {exc}")
            return self._heuristic_risk_score(vitals)

    def _build_feature_vector(self, vitals: list[VitalsReading]) -> list[float]:
        """Build feature vector from last 6 readings for the ML model."""
        features = []
        for v in vitals[-6:]:
            features.extend([
                v.heart_rate or 0,
                v.systolic_bp or 0,
                v.diastolic_bp or 0,
                v.spo2 or 0,
                v.temperature or 0,
                v.glucose or 0,
                v.respiratory_rate or 0,
                v.activity_level or 0,
            ])
        # Pad if fewer than 6 readings
        while len(features) < 48:
            features.append(0.0)
        return features

    def _heuristic_risk_score(self, vitals: list[VitalsReading]) -> float:
        """Rule-based fallback risk score when ML endpoint unavailable."""
        if not vitals:
            return 0.0
        v = vitals[-1]
        score = 0.0

        if v.heart_rate:
            if v.heart_rate > 130 or v.heart_rate < 40:
                score += 25
            elif v.heart_rate > 100 or v.heart_rate < 50:
                score += 12
        if v.systolic_bp:
            if v.systolic_bp < 70:
                score += 30
            elif v.systolic_bp < 90:
                score += 15
        if v.spo2:
            if v.spo2 < 85:
                score += 25
            elif v.spo2 < 92:
                score += 12
        if v.temperature:
            if v.temperature > 39.5 or v.temperature < 35:
                score += 15
        if v.glucose:
            if v.glucose > 400 or v.glucose < 60:
                score += 20
            elif v.glucose > 300:
                score += 10
        if v.respiratory_rate:
            if v.respiratory_rate > 25 or v.respiratory_rate < 8:
                score += 15

        return min(100.0, score)

    async def analyse(
        self,
        patient: PatientState,
        recent_vitals: list[VitalsReading],
        vital_trend_output: dict[str, Any],
        multi_signal_output: dict[str, Any],
    ) -> dict[str, Any]:
        """Generate deterioration prediction. Returns structured dict."""

        ml_score = await self.get_ml_risk_score(recent_vitals)

        message = f"""Patient: {patient.name} (ID: {patient.patient_id}), Age: {patient.age}, Gender: {patient.gender}
Known conditions: {', '.join(patient.conditions) if patient.conditions else 'None documented'}

ML Model Deterioration Risk Score: {ml_score:.1f}/100

Vital Trend Agent Assessment:
- MEWS Score: {vital_trend_output.get('mews_score', 'N/A')}
- Concerning vitals: {', '.join(vital_trend_output.get('concerning_vitals', [])) or 'None'}
- Requires escalation: {vital_trend_output.get('requires_escalation', False)}
- Summary: {vital_trend_output.get('trend_summary', 'N/A')}

Multi-Signal Correlation Assessment:
- Pattern detected: {multi_signal_output.get('pattern_detected', 'none')}
- Confidence: {multi_signal_output.get('confidence', 0.0):.2f}
- qSOFA score: {multi_signal_output.get('qsofa_score', 0)}
- SIRS criteria met: {multi_signal_output.get('sirs_criteria_met', 0)}
- Estimated time to event: {multi_signal_output.get('time_to_potential_event_hours', 'N/A')} hours
- Summary: {multi_signal_output.get('multi_signal_summary', 'N/A')}

Generate a comprehensive deterioration prediction and return the structured JSON."""

        try:
            response = await self.run(message)
            start = response.find("{")
            end = response.rfind("}") + 1
            if start != -1 and end > start:
                result = json.loads(response[start:end])
                result["ml_risk_score"] = ml_score
                return result
        except Exception as exc:
            logger.error(f"PredictiveRiskAgent error for {patient.patient_id}: {exc}")

        return {
            "overall_risk_score": ml_score,
            "ml_risk_score": ml_score,
            "adverse_event_probability_24h": ml_score / 100,
            "adverse_event_probability_48h": ml_score / 100 * 0.7,
            "most_likely_adverse_event": "none",
            "confidence_level": "low",
            "key_risk_factors": [],
            "protective_factors": [],
            "recommended_monitoring_intensity": "standard",
            "time_horizon_hours": None,
            "clinical_prediction": "Prediction unavailable",
            "ml_score_alignment": "neutral",
        }
