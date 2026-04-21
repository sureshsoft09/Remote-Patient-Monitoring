"""
Pydantic models for API request/response and Cosmos DB documents.
"""

from __future__ import annotations
from datetime import datetime
from typing import Optional, Any
from enum import Enum
from pydantic import BaseModel, Field


# ─────────────────────────────────────────────
# Enums
# ─────────────────────────────────────────────

class AlertSeverity(str, Enum):
    CRITICAL = "Critical"
    URGENT = "Urgent"
    WATCH = "Watch"
    INFORMATIONAL = "Informational"


class DeteriorationScenario(str, Enum):
    NONE = "none"
    SEPSIS = "sepsis"
    HEART_FAILURE = "heart_failure"
    DIABETIC_KETOACIDOSIS = "diabetic_ketoacidosis"


class PatientProfile(str, Enum):
    STABLE = "stable"
    SLOWLY_DETERIORATING = "slowly_deteriorating"
    ACUTELY_DECLINING = "acutely_declining"
    NOISY_HEALTHY = "noisy_healthy"


# ─────────────────────────────────────────────
# Vitals
# ─────────────────────────────────────────────

class VitalsReading(BaseModel):
    patient_id: str
    timestamp: datetime
    heart_rate: Optional[float] = None
    systolic_bp: Optional[float] = None
    diastolic_bp: Optional[float] = None
    spo2: Optional[float] = None
    temperature: Optional[float] = None
    glucose: Optional[float] = None
    respiratory_rate: Optional[float] = None
    activity_level: Optional[float] = None
    deterioration_factor: Optional[float] = None
    profile: Optional[str] = None
    scenario: Optional[str] = None


# ─────────────────────────────────────────────
# Patient State (Cosmos DB document)
# ─────────────────────────────────────────────

class PatientState(BaseModel):
    id: str                          # Cosmos DB document id = patient_id
    patient_id: str
    name: str
    age: int
    gender: str
    conditions: list[str] = []
    profile: str
    scenario: str
    current_vitals: Optional[VitalsReading] = None
    risk_score: float = 0.0          # 0-100 from ML model
    alert_severity: AlertSeverity = AlertSeverity.INFORMATIONAL
    last_alert_id: Optional[str] = None
    last_updated: Optional[datetime] = None
    vitals_history: list[VitalsReading] = []  # last N readings cached


# ─────────────────────────────────────────────
# Alert
# ─────────────────────────────────────────────

class Alert(BaseModel):
    id: str
    patient_id: str
    patient_name: str
    severity: AlertSeverity
    scenario_detected: str
    risk_score: float
    clinical_rationale: str
    recommended_actions: list[str]
    vital_trend_summary: str
    multi_signal_summary: str
    predictive_summary: str
    acknowledged: bool = False
    acknowledged_by: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None


# ─────────────────────────────────────────────
# Agent Log
# ─────────────────────────────────────────────

class AgentLog(BaseModel):
    id: str
    patient_id: str
    run_timestamp: datetime
    vital_trend_output: dict[str, Any] = {}
    multi_signal_output: dict[str, Any] = {}
    predictive_risk_output: dict[str, Any] = {}
    triage_output: dict[str, Any] = {}
    total_duration_ms: Optional[int] = None


# ─────────────────────────────────────────────
# API Response models
# ─────────────────────────────────────────────

class PatientSummary(BaseModel):
    patient_id: str
    name: str
    age: int
    gender: str
    conditions: list[str]
    risk_score: float
    alert_severity: AlertSeverity
    current_vitals: Optional[VitalsReading] = None
    last_updated: Optional[datetime] = None


class DashboardStats(BaseModel):
    total_patients: int
    critical_count: int
    urgent_count: int
    watch_count: int
    informational_count: int
    avg_risk_score: float
    alerts_last_hour: int


class PushNotification(BaseModel):
    type: str = "alert"
    alert_id: str
    patient_id: str
    patient_name: str
    severity: AlertSeverity
    risk_score: float
    clinical_rationale: str
    recommended_actions: list[str]
    timestamp: datetime


class AlertAcknowledgeRequest(BaseModel):
    acknowledged_by: str
