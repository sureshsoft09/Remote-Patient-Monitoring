# AI-Powered Remote Patient Monitoring Platform

An end-to-end AI platform that ingests continuous remote patient monitoring (RPM) data and uses a multi-agent system to detect early signs of health deterioration, predict adverse events, and autonomously triage alerts so care teams focus on the patients who need them most.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Azure Resources Setup](#azure-resources-setup)
- [Configuration](#configuration)
- [Running the Application](#running-the-application)
- [Agent Pipeline](#agent-pipeline)
- [API Reference](#api-reference)
- [Frontend Features](#frontend-features)
- [Patient Profiles & Simulation](#patient-profiles--simulation)
- [Key Metrics](#key-metrics)

---

## Overview

Traditional RPM systems generate thousands of low-value threshold alerts, overwhelming care teams while missing subtle multi-signal deterioration patterns. This platform addresses that by:

- Ingesting continuous vital sign streams from 50+ simulated patients via **Azure IoT Hub**
- Running a **4-agent AI pipeline** every 15 minutes per patient (or immediately on acute anomaly)
- Predicting adverse events (sepsis, heart failure, DKA) **24–48 hours in advance**
- Autonomously triaging alerts into **Critical → Urgent → Watch → Informational** tiers
- Pushing real-time notifications to the **React care team dashboard** via WebSocket

---

## Architecture

```
Python IoT Simulator
        │  (telemetry every 30s)
        ▼
Azure IoT Hub
        │
        ▼
Azure Stream Analytics  ──► Azure Functions ──► /api/v1/webhook/anomaly
  (aggregation, anomaly flags)                      (event-driven trigger)
        │
        ▼
Azure Cosmos DB  ◄────────────────────────────────────────────────────┐
        │                                                              │
        ▼                                                              │
FastAPI Backend (Python)                                               │
        │                                                              │
        ├── Agent Orchestrator (every 15 min / on anomaly)            │
        │       ├── Vital Trend Agent          (Azure AI Foundry)     │
        │       ├── Multi-Signal Agent         (Azure AI Foundry)     │
        │       ├── Predictive Risk Agent      (Azure AI Foundry)  ───┘
        │       └── Alert Triage Agent         (Azure AI Foundry)
        │
        ├── REST API  ◄──────── React Frontend (port 3000)
        └── WebSocket ──────►  Push Notifications (Critical / Urgent)
```

### Azure Services Used

| Service | Purpose |
|---|---|
| Azure IoT Hub | Ingest simulated wearable telemetry |
| Azure Stream Analytics | Real-time aggregation, anomaly flags |
| Azure AI Foundry Agent Service | Host and run the 4 specialised agents |
| Azure OpenAI (GPT-4o) | Clinical reasoning and natural language summaries |
| Azure Cosmos DB | Patient state, vitals history, alerts, agent logs |
| Azure Machine Learning | Deterioration risk scoring endpoint |
| Azure AI Search | RAG over monitoring protocols (Multi-Signal Agent) |
| Azure Functions | Alert routing, anomaly webhook bridge |

---

## Project Structure

```
Remote Patient Monitoring/
├── .env.example                   # Environment variable template
├── README.md
│
├── simulator/                     # IoT device simulator
│   ├── patient_profiles.py        # 50-patient roster, 4 profiles, 3 deterioration scenarios
│   ├── vital_generator.py         # Realistic vitals with noise, circadian rhythm, artifacts
│   ├── iot_simulator.py           # Async streamer to Azure IoT Hub
│   └── requirements.txt
│
├── backend/                       # Python FastAPI backend
│   ├── main.py                    # App entry point, startup/shutdown lifecycle
│   ├── requirements.txt
│   ├── models/
│   │   └── schemas.py             # Pydantic models (PatientState, Alert, VitalsReading…)
│   ├── services/
│   │   ├── cosmos_service.py      # Cosmos DB CRUD layer
│   │   └── notification_service.py # WebSocket manager, push broadcasts
│   └── agents/
│       ├── base_agent.py          # Azure AI Foundry agent wrapper
│       ├── vital_trend_agent.py   # MEWS scoring, per-signal trend detection
│       ├── multi_signal_agent.py  # qSOFA/SIRS, sepsis/HF/DKA pattern detection
│       ├── predictive_risk_agent.py # ML risk scoring + 24h/48h prediction
│       ├── triage_agent.py        # Severity tier, alert suppression, recommended actions
│       ├── orchestrator.py        # 4-agent pipeline, scheduler, event-driven override
│       └── api/
│           └── routes.py          # REST endpoints + WebSocket + anomaly webhook
│
└── frontend/                      # React dashboard
    ├── index.html
    ├── package.json
    ├── vite.config.ts
    ├── tailwind.config.js
    ├── tsconfig.json
    └── src/
        ├── main.tsx
        ├── App.tsx                # Router (Dashboard / PatientDetail)
        ├── index.css
        ├── services/
        │   └── api.ts             # Typed Axios API client
        ├── hooks/
        │   └── useWebSocket.ts    # Auto-reconnecting WebSocket with keepalive
        ├── components/
        │   ├── SeverityBadge.tsx  # Colour-coded severity badge with pulse dot
        │   ├── VitalsTrendChart.tsx # Recharts multi-line vitals chart
        │   ├── PatientCard.tsx    # Risk gauge + vitals pills card
        │   └── NotificationToast.tsx # Push notification toasts
        └── pages/
            ├── Dashboard.tsx      # Stats bar, patient grid, live WebSocket refresh
            └── PatientDetail.tsx  # Vitals chart, agent reasoning, alert history
```

---

## Prerequisites

- Python 3.11+
- Node.js 20+
- An active Azure subscription with the following resources provisioned:
  - Azure IoT Hub
  - Azure Cosmos DB (NoSQL API)
  - Azure AI Foundry project with a GPT-4o deployment
  - Azure OpenAI Service
  - Azure Machine Learning workspace (optional — heuristic fallback available)
  - Azure AI Search (optional — used by Multi-Signal Agent for RAG)

---

## Azure Resources Setup

### 1. Azure IoT Hub

```bash
az iot hub create --name <hub-name> --resource-group <rg> --sku S1
az iot hub device-identity create --hub-name <hub-name> --device-id rpm-simulator
az iot hub device-identity connection-string show --hub-name <hub-name> --device-id rpm-simulator
```

Copy the connection string into `IOT_HUB_CONNECTION_STRING` in your `.env`.

### 2. Azure Cosmos DB

```bash
az cosmosdb create --name <account-name> --resource-group <rg>
az cosmosdb sql database create --account-name <account-name> --name rpm_db
```

Containers are created automatically on backend startup with partition key `/patient_id`.

### 3. Azure AI Foundry

1. Create an AI Foundry project in [ai.azure.com](https://ai.azure.com)
2. Deploy a `gpt-4o` model
3. Copy the project connection string into `AZURE_AI_PROJECT_CONNECTION_STRING`

### 4. Azure Stream Analytics (Anomaly Webhook)

Configure a Stream Analytics job output to call the Azure Function that forwards anomaly events to:

```
POST /api/v1/webhook/anomaly
{ "patient_id": "PAT-001", ... }
```

---

## Configuration

Copy `.env.example` to `.env` and fill in your Azure resource values:

```bash
cp .env.example .env
```

Key variables:

| Variable | Description |
|---|---|
| `IOT_HUB_CONNECTION_STRING` | IoT Hub device connection string |
| `COSMOS_ENDPOINT` | Cosmos DB account endpoint |
| `COSMOS_KEY` | Cosmos DB primary key |
| `AZURE_AI_PROJECT_CONNECTION_STRING` | AI Foundry project connection string |
| `AZURE_OPENAI_ENDPOINT` | Azure OpenAI endpoint |
| `AZURE_OPENAI_API_KEY` | Azure OpenAI API key |
| `AML_ENDPOINT_URL` | Azure ML risk scoring endpoint (optional) |
| `SIMULATOR_INTERVAL_SECONDS` | Telemetry send interval (default: `30`) |
| `SIMULATOR_PATIENT_COUNT` | Number of virtual patients (default: `50`) |
| `AGENT_PIPELINE_INTERVAL_SECONDS` | Agent run interval (default: `900` = 15 min) |

---

## Running the Application

### 1. Start the Backend

```bash
cd backend
pip install -r requirements.txt
python main.py
```

Backend runs on `http://localhost:8000`. API docs available at `http://localhost:8000/docs`.

### 2. Start the IoT Simulator

```bash
cd simulator
pip install -r requirements.txt
python iot_simulator.py
```

Streams vitals for 50 virtual patients to Azure IoT Hub every 30 seconds.

### 3. Start the Frontend

```bash
cd frontend
npm install
npm run dev
```

Dashboard available at `http://localhost:3000`.

---

## Agent Pipeline

The orchestrator runs a sequential 4-agent pipeline per patient:

```
Vital Trend Agent
      │  MEWS score, per-signal status, trend direction
      ▼
Multi-Signal Correlation Agent
      │  Pattern detection (sepsis/HF/DKA), qSOFA, SIRS criteria
      ▼
Predictive Risk Agent
      │  Overall risk score 0–100, 24h/48h adverse event probability
      ▼
Alert Triage Agent
      │  Severity tier, clinical rationale, recommended actions
      ▼
Cosmos DB + WebSocket Push
```

### Alert Severity Tiers

| Severity | Criteria | Notification |
|---|---|---|
| **Critical** | Risk ≥ 75 or MEWS ≥ 7 or pattern confidence ≥ 0.85 | Immediate WebSocket push toast |
| **Urgent** | Risk 50–74 or MEWS 5–6 or confirmed pattern ≥ 0.6 | WebSocket push toast |
| **Watch** | Risk 25–49 or MEWS 3–4 | Dashboard update |
| **Informational** | Risk < 25 or MEWS ≤ 2 | Batched dashboard update |

### Alert Suppression

The Triage Agent suppresses duplicate alerts to reduce fatigue:
- Does not re-alert if severity has not increased and prior alert was acknowledged within 2 hours
- Batches Informational updates — at most one per 4-hour window per patient

---

## API Reference

Base URL: `http://localhost:8000/api/v1`

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/dashboard/stats` | Aggregated stats (counts, avg risk, alerts/hr) |
| `GET` | `/patients` | Patient worklist sorted by risk score descending |
| `GET` | `/patients/{id}` | Full patient state document |
| `GET` | `/patients/{id}/vitals?limit=48` | Recent vitals readings |
| `GET` | `/patients/{id}/agent-log` | Latest agent pipeline output |
| `POST` | `/patients/{id}/trigger-analysis` | Immediately run the 4-agent pipeline |
| `GET` | `/alerts` | Alert queue (filter by severity, acknowledged) |
| `POST` | `/alerts/{id}/acknowledge` | Acknowledge an alert |
| `POST` | `/webhook/anomaly` | Stream Analytics anomaly event (event-driven trigger) |
| `WS` | `/ws/notifications` | WebSocket — real-time push notifications |

---

## Frontend Features

### Dashboard (`/`)

- **Stats bar** — total patients, counts per severity tier, average risk score, alerts per hour
- **Severity filter tabs** — filter patient grid by Critical / Urgent / Watch / Informational
- **Patient cards** — risk gauge, current vitals pills, severity border colour, last updated time
- **Live indicator** — WebSocket connection status (green pulse = connected)
- **Push notifications** — toast cards appear for Critical and Urgent alerts with acknowledge button; Critical alerts do not auto-dismiss

### Patient Detail (`/patients/:id`)

- **Risk score gauge** — large colour-coded score (red ≥75, orange ≥50, yellow ≥25, green <25)
- **Vitals trend chart** — 24-hour multi-line Recharts chart (HR, BP, SpO2, RR)
- **Current vitals grid** — all 6 signals with units
- **Agent reasoning panel** — expandable JSON output from each of the 4 agents
- **Alert history** — timeline of past alerts with rationale, recommended actions, acknowledge button
- **Run Analysis button** — manually trigger the agent pipeline on demand

---

## Patient Profiles & Simulation

The simulator generates 50 virtual patients across 4 profiles:

| Profile | Count | Description |
|---|---|---|
| `stable` | 20 | Normal baselines, minor noise |
| `slowly_deteriorating` | 10 | Gradual 8-hour linear ramp toward clinical event |
| `acutely_declining` | 10 | Rapid sigmoid deterioration over 2 hours |
| `noisy_healthy` | 10 | Wide physiological variation, no deterioration |

### Planted Deterioration Scenarios

| Scenario | Vital Pattern |
|---|---|
| **Sepsis** | Rising HR + falling BP + falling SpO2 + fever + rising RR |
| **Heart Failure Decompensation** | Rising HR + narrowing pulse pressure + declining SpO2 + elevated RR |
| **Diabetic Ketoacidosis (DKA)** | Glucose >400 + Kussmaul breathing (RR >20) + tachycardia + falling BP |

Vital signs include:
- AR(1) correlated Gaussian noise for physiological realism
- Circadian rhythm offsets (HR/BP higher daytime, temperature peaks evening)
- 2% sensor artifact / missing data rate per signal per reading

---

## Key Metrics

| Metric | Target |
|---|---|
| Early detection rate | ≥ 80% of deterioration events detected ≥ 24h before adverse outcome |
| Alert volume reduction | ≥ 60% fewer alerts vs. simple threshold alerting |
| Triage accuracy | ≥ 90% agreement with clinician-reviewed ground truth |
| Time to action (Critical) | ≤ 2 minutes from detection to care team notification |
