"""
Generates realistic vital sign readings with:
- Gaussian noise and physiological correlations
- Deterioration trajectory injection per scenario
- Circadian rhythm variation
- Artifact / missing data simulation
"""

import math
import random
import numpy as np
from datetime import datetime
from typing import Optional

from patient_profiles import PatientConfig, PatientProfile, DeteriorationScenario, VitalBaseline


class VitalSignGenerator:
    """Generates one timestep of vitals for a patient given elapsed simulation minutes."""

    def __init__(self, patient: PatientConfig):
        self.patient = patient
        self._noise_state = {k: 0.0 for k in
                             ["hr", "sbp", "dbp", "spo2", "temp", "glucose", "rr", "activity"]}

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def generate(self, elapsed_minutes: int, timestamp: datetime) -> dict:
        """Return a vitals dict for the given simulation time."""
        deterioration_minutes = max(0, elapsed_minutes - self.patient.scenario_start_offset_minutes)
        deterioration_factor = self._deterioration_factor(deterioration_minutes)
        circadian = self._circadian_offset(timestamp)

        vitals = self._compute_vitals(deterioration_factor, circadian)

        # Inject artifacts / missing data (2% probability per signal)
        vitals = self._inject_artifacts(vitals)

        return {
            "patient_id": self.patient.patient_id,
            "timestamp": timestamp.isoformat(),
            "elapsed_minutes": elapsed_minutes,
            "profile": self.patient.profile.value,
            "scenario": self.patient.scenario.value,
            "deterioration_factor": round(deterioration_factor, 3),
            **vitals
        }

    # ------------------------------------------------------------------
    # Deterioration trajectories
    # ------------------------------------------------------------------

    def _deterioration_factor(self, minutes_since_onset: int) -> float:
        """0.0 = baseline, 1.0 = full deterioration."""
        if self.patient.scenario == DeteriorationScenario.NONE:
            return 0.0
        if minutes_since_onset <= 0:
            return 0.0

        profile = self.patient.profile
        if profile == PatientProfile.SLOWLY_DETERIORATING:
            # Gradual linear ramp over 8 hours
            return min(1.0, minutes_since_onset / 480)
        elif profile == PatientProfile.ACUTELY_DECLINING:
            # Rapid sigmoid over 2 hours
            x = (minutes_since_onset - 60) / 20
            return min(1.0, 1 / (1 + math.exp(-x)))
        return 0.0

    def _apply_sepsis_trajectory(self, b: VitalBaseline, f: float) -> dict:
        """Rising HR, falling BP, falling SpO2, rising temp and RR."""
        return {
            "heart_rate": b.heart_rate + f * 45,
            "systolic_bp": b.systolic_bp - f * 40,
            "diastolic_bp": b.diastolic_bp - f * 20,
            "spo2": max(70, b.spo2 - f * 12),
            "temperature": b.temperature + f * 2.5,
            "glucose": b.glucose + f * 60,
            "respiratory_rate": b.respiratory_rate + f * 14,
            "activity_level": max(0, b.activity_level - f * 5),
        }

    def _apply_heart_failure_trajectory(self, b: VitalBaseline, f: float) -> dict:
        """Rising HR, variable BP, declining SpO2, rising RR."""
        return {
            "heart_rate": b.heart_rate + f * 30,
            "systolic_bp": b.systolic_bp - f * 25,
            "diastolic_bp": b.diastolic_bp + f * 5,
            "spo2": max(72, b.spo2 - f * 10),
            "temperature": b.temperature + f * 0.5,
            "glucose": b.glucose + f * 20,
            "respiratory_rate": b.respiratory_rate + f * 12,
            "activity_level": max(0, b.activity_level - f * 4),
        }

    def _apply_dka_trajectory(self, b: VitalBaseline, f: float) -> dict:
        """Skyrocketing glucose, rising RR (Kussmaul breathing), falling BP."""
        return {
            "heart_rate": b.heart_rate + f * 35,
            "systolic_bp": b.systolic_bp - f * 20,
            "diastolic_bp": b.diastolic_bp - f * 10,
            "spo2": max(80, b.spo2 - f * 6),
            "temperature": b.temperature + f * 1.0,
            "glucose": b.glucose + f * 350,
            "respiratory_rate": b.respiratory_rate + f * 18,
            "activity_level": max(0, b.activity_level - f * 6),
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _compute_vitals(self, deterioration_factor: float, circadian: dict) -> dict:
        b = self.patient.baseline
        scenario = self.patient.scenario

        if deterioration_factor > 0:
            if scenario == DeteriorationScenario.SEPSIS:
                target = self._apply_sepsis_trajectory(b, deterioration_factor)
            elif scenario == DeteriorationScenario.HEART_FAILURE:
                target = self._apply_heart_failure_trajectory(b, deterioration_factor)
            elif scenario == DeteriorationScenario.DIABETIC_KETOACIDOSIS:
                target = self._apply_dka_trajectory(b, deterioration_factor)
            else:
                target = b.__dict__.copy()
        else:
            target = {
                "heart_rate": b.heart_rate,
                "systolic_bp": b.systolic_bp,
                "diastolic_bp": b.diastolic_bp,
                "spo2": b.spo2,
                "temperature": b.temperature,
                "glucose": b.glucose,
                "respiratory_rate": b.respiratory_rate,
                "activity_level": b.activity_level,
            }

        # Add circadian and noise
        noise_scale = 2.0 if self.patient.profile == PatientProfile.NOISY_HEALTHY else 1.0

        vitals = {
            "heart_rate": round(max(30, target["heart_rate"] + circadian["hr"] +
                                    self._correlated_noise("hr", 2.5 * noise_scale)), 1),
            "systolic_bp": round(max(60, target["systolic_bp"] + circadian["bp"] +
                                     self._correlated_noise("sbp", 4.0 * noise_scale)), 1),
            "diastolic_bp": round(max(40, target["diastolic_bp"] + circadian["bp"] * 0.6 +
                                      self._correlated_noise("dbp", 3.0 * noise_scale)), 1),
            "spo2": round(min(100, max(50, target["spo2"] +
                                       self._correlated_noise("spo2", 0.5 * noise_scale))), 1),
            "temperature": round(target["temperature"] + circadian["temp"] +
                                  self._correlated_noise("temp", 0.15 * noise_scale), 2),
            "glucose": round(max(40, target["glucose"] + circadian["glucose"] +
                                  self._correlated_noise("glucose", 8.0 * noise_scale)), 1),
            "respiratory_rate": round(max(8, target["respiratory_rate"] +
                                          self._correlated_noise("rr", 1.5 * noise_scale)), 1),
            "activity_level": round(max(0, min(10, target["activity_level"] +
                                                self._correlated_noise("activity", 0.8 * noise_scale))), 1),
        }
        return vitals

    def _correlated_noise(self, key: str, std: float) -> float:
        """AR(1) correlated noise for physiological realism."""
        alpha = 0.7
        innovation = np.random.normal(0, std * math.sqrt(1 - alpha ** 2))
        self._noise_state[key] = alpha * self._noise_state[key] + innovation
        return self._noise_state[key]

    def _circadian_offset(self, timestamp: datetime) -> dict:
        """Circadian rhythm: HR/BP higher daytime, temp peaks evening, glucose rises post-meal."""
        hour = timestamp.hour + timestamp.minute / 60
        phase = 2 * math.pi * (hour - 6) / 24

        return {
            "hr": 4 * math.sin(phase),
            "bp": 6 * math.sin(phase),
            "temp": 0.4 * math.sin(2 * math.pi * (hour - 14) / 24),
            "glucose": 20 * (math.sin(2 * math.pi * (hour - 7) / 8) if 7 <= hour <= 19 else 0),
        }

    def _inject_artifacts(self, vitals: dict) -> dict:
        """Randomly drop or spike individual signals to simulate sensor artifacts."""
        result = {}
        for key, value in vitals.items():
            r = random.random()
            if r < 0.01:
                result[key] = None          # missing / dropped reading
            elif r < 0.02:
                # Transient spike artifact
                spike = random.choice([-1, 1]) * random.uniform(0.3, 0.6) * abs(value or 1)
                result[key] = round(value + spike, 1) if value is not None else None
            else:
                result[key] = value
        return result
