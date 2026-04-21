"""
Patient profiles defining baseline vitals and deterioration patterns
for 50 virtual patients across 4 configurable profiles.
"""

import random
from dataclasses import dataclass, field
from typing import Optional
from enum import Enum


class PatientProfile(str, Enum):
    STABLE = "stable"
    SLOWLY_DETERIORATING = "slowly_deteriorating"
    ACUTELY_DECLINING = "acutely_declining"
    NOISY_HEALTHY = "noisy_healthy"


class DeteriorationScenario(str, Enum):
    NONE = "none"
    SEPSIS = "sepsis"
    HEART_FAILURE = "heart_failure"
    DIABETIC_KETOACIDOSIS = "diabetic_ketoacidosis"


@dataclass
class VitalBaseline:
    heart_rate: float          # bpm
    systolic_bp: float         # mmHg
    diastolic_bp: float        # mmHg
    spo2: float                # %
    temperature: float         # Celsius
    glucose: float             # mg/dL
    respiratory_rate: float    # breaths/min
    activity_level: float      # 0-10 scale


@dataclass
class PatientConfig:
    patient_id: str
    name: str
    age: int
    gender: str
    profile: PatientProfile
    scenario: DeteriorationScenario
    baseline: VitalBaseline
    conditions: list = field(default_factory=list)
    scenario_start_offset_minutes: int = 0  # minutes from sim start before deterioration begins


# Clinically realistic baselines per profile
PROFILE_BASELINES = {
    PatientProfile.STABLE: VitalBaseline(
        heart_rate=72, systolic_bp=120, diastolic_bp=80,
        spo2=98, temperature=36.8, glucose=95, respiratory_rate=16, activity_level=5
    ),
    PatientProfile.SLOWLY_DETERIORATING: VitalBaseline(
        heart_rate=82, systolic_bp=135, diastolic_bp=88,
        spo2=96, temperature=37.2, glucose=140, respiratory_rate=18, activity_level=3
    ),
    PatientProfile.ACUTELY_DECLINING: VitalBaseline(
        heart_rate=95, systolic_bp=105, diastolic_bp=70,
        spo2=93, temperature=38.1, glucose=200, respiratory_rate=22, activity_level=2
    ),
    PatientProfile.NOISY_HEALTHY: VitalBaseline(
        heart_rate=75, systolic_bp=118, diastolic_bp=76,
        spo2=98, temperature=36.9, glucose=90, respiratory_rate=15, activity_level=7
    ),
}


def generate_patient_roster() -> list[PatientConfig]:
    """Generate 50 virtual patients with distributed profiles and scenarios."""
    random.seed(42)

    first_names = [
        "James", "Mary", "John", "Patricia", "Robert", "Jennifer", "Michael", "Linda",
        "William", "Barbara", "David", "Elizabeth", "Richard", "Susan", "Joseph", "Jessica",
        "Thomas", "Sarah", "Charles", "Karen", "Christopher", "Lisa", "Daniel", "Nancy",
        "Matthew", "Betty", "Anthony", "Margaret", "Mark", "Sandra"
    ]
    last_names = [
        "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis",
        "Wilson", "Taylor", "Anderson", "Thomas", "Jackson", "White", "Harris", "Martin",
        "Thompson", "Young", "Allen", "King"
    ]

    # Distribution: 20 stable, 10 slowly deteriorating, 10 acutely declining, 10 noisy healthy
    distribution = (
        [(PatientProfile.STABLE, DeteriorationScenario.NONE)] * 20 +
        [(PatientProfile.SLOWLY_DETERIORATING, DeteriorationScenario.HEART_FAILURE)] * 4 +
        [(PatientProfile.SLOWLY_DETERIORATING, DeteriorationScenario.DIABETIC_KETOACIDOSIS)] * 3 +
        [(PatientProfile.SLOWLY_DETERIORATING, DeteriorationScenario.SEPSIS)] * 3 +
        [(PatientProfile.ACUTELY_DECLINING, DeteriorationScenario.SEPSIS)] * 4 +
        [(PatientProfile.ACUTELY_DECLINING, DeteriorationScenario.HEART_FAILURE)] * 3 +
        [(PatientProfile.ACUTELY_DECLINING, DeteriorationScenario.DIABETIC_KETOACIDOSIS)] * 3 +
        [(PatientProfile.NOISY_HEALTHY, DeteriorationScenario.NONE)] * 10
    )

    conditions_map = {
        DeteriorationScenario.SEPSIS: ["infection", "fever"],
        DeteriorationScenario.HEART_FAILURE: ["CHF", "hypertension"],
        DeteriorationScenario.DIABETIC_KETOACIDOSIS: ["Type 2 Diabetes", "hyperglycemia"],
        DeteriorationScenario.NONE: [],
    }

    patients = []
    used_names = set()

    for i in range(50):
        profile, scenario = distribution[i]
        baseline = PROFILE_BASELINES[profile]

        # Add slight individual variation to baseline
        varied = VitalBaseline(
            heart_rate=baseline.heart_rate + random.uniform(-5, 5),
            systolic_bp=baseline.systolic_bp + random.uniform(-8, 8),
            diastolic_bp=baseline.diastolic_bp + random.uniform(-5, 5),
            spo2=min(100, baseline.spo2 + random.uniform(-1, 1)),
            temperature=baseline.temperature + random.uniform(-0.3, 0.3),
            glucose=baseline.glucose + random.uniform(-10, 10),
            respiratory_rate=baseline.respiratory_rate + random.uniform(-1, 1),
            activity_level=max(0, min(10, baseline.activity_level + random.uniform(-1, 1)))
        )

        # Generate unique name
        while True:
            name = f"{random.choice(first_names)} {random.choice(last_names)}"
            if name not in used_names:
                used_names.add(name)
                break

        patients.append(PatientConfig(
            patient_id=f"PAT-{str(i + 1).zfill(3)}",
            name=name,
            age=random.randint(45, 85),
            gender=random.choice(["M", "F"]),
            profile=profile,
            scenario=scenario,
            baseline=varied,
            conditions=conditions_map[scenario] + (["COPD"] if random.random() < 0.2 else []),
            scenario_start_offset_minutes=random.randint(30, 120) if scenario != DeteriorationScenario.NONE else 0
        ))

    return patients
