"""
IoT Device Simulator
Streams vital sign telemetry for 50 virtual patients to Azure IoT Hub.
Each patient runs as an async task sending data at configurable intervals.
"""

import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone

from azure.iot.device.aio import IoTHubDeviceClient
from azure.iot.device import Message
from dotenv import load_dotenv

from patient_profiles import generate_patient_roster, PatientConfig
from vital_generator import VitalSignGenerator

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("iot_simulator")

# IoT Hub connection strings per device are expensive to provision for 50 devices.
# For simulation we use a single shared-access connection and encode patient_id in telemetry.
# In production each device would have its own connection string.
IOT_HUB_CONNECTION_STRING = os.getenv("IOT_HUB_CONNECTION_STRING", "")
SEND_INTERVAL_SECONDS = int(os.getenv("SIMULATOR_INTERVAL_SECONDS", "30"))
PATIENT_COUNT = int(os.getenv("SIMULATOR_PATIENT_COUNT", "50"))


class PatientDevice:
    """Represents a single virtual patient device sending telemetry."""

    def __init__(self, patient: PatientConfig, client: IoTHubDeviceClient):
        self.patient = patient
        self.client = client
        self.generator = VitalSignGenerator(patient)
        self.elapsed_minutes = 0

    async def send_telemetry(self):
        now = datetime.now(timezone.utc)
        payload = self.generator.generate(self.elapsed_minutes, now)

        # Enrich with patient demographics (static, not repeated in prod for bandwidth)
        payload["patient_name"] = self.patient.name
        payload["age"] = self.patient.age
        payload["gender"] = self.patient.gender
        payload["conditions"] = self.patient.conditions

        msg = Message(json.dumps(payload))
        msg.content_encoding = "utf-8"
        msg.content_type = "application/json"
        msg.custom_properties["patient_id"] = self.patient.patient_id
        msg.custom_properties["profile"] = self.patient.profile.value

        await self.client.send_message(msg)
        logger.debug(
            f"[{self.patient.patient_id}] sent vitals | "
            f"HR={payload.get('heart_rate')} BP={payload.get('systolic_bp')}/{payload.get('diastolic_bp')} "
            f"SpO2={payload.get('spo2')} scenario={self.patient.scenario.value}"
        )
        self.elapsed_minutes += SEND_INTERVAL_SECONDS // 60 or 1


async def run_patient(patient: PatientConfig, client: IoTHubDeviceClient, interval: int):
    device = PatientDevice(patient, client)
    logger.info(f"Started device for {patient.patient_id} ({patient.name}) profile={patient.profile.value}")
    while True:
        try:
            await device.send_telemetry()
        except Exception as exc:
            logger.error(f"[{patient.patient_id}] send error: {exc}")
        await asyncio.sleep(interval)


async def main():
    if not IOT_HUB_CONNECTION_STRING:
        logger.error("IOT_HUB_CONNECTION_STRING not set. Check your .env file.")
        sys.exit(1)

    patients = generate_patient_roster()[:PATIENT_COUNT]
    logger.info(f"Initialising {len(patients)} virtual patient devices...")

    client = IoTHubDeviceClient.create_from_connection_string(IOT_HUB_CONNECTION_STRING)
    await client.connect()
    logger.info("Connected to Azure IoT Hub")

    tasks = [
        asyncio.create_task(run_patient(p, client, SEND_INTERVAL_SECONDS))
        for p in patients
    ]

    try:
        await asyncio.gather(*tasks)
    except (KeyboardInterrupt, asyncio.CancelledError):
        logger.info("Simulator shutting down...")
    finally:
        for t in tasks:
            t.cancel()
        await client.disconnect()
        logger.info("Disconnected from IoT Hub")


if __name__ == "__main__":
    asyncio.run(main())
