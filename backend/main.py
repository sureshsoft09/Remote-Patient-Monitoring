"""
RPM Backend — FastAPI application entry point.
Starts:
  - FastAPI with CORS for React frontend
  - Cosmos DB service
  - Agent Orchestrator (initialises AI Foundry agents)
  - Background scheduled pipeline (every 15 minutes)
  - WebSocket endpoint for real-time push notifications
"""

from __future__ import annotations
import asyncio
import logging
import os
import sys

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# App
# ─────────────────────────────────────────────

app = FastAPI(
    title="RPM Platform API",
    description="AI-Powered Remote Patient Monitoring — Backend API",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─────────────────────────────────────────────
# Singletons (injected into routes via dependency)
# ─────────────────────────────────────────────

from services.cosmos_service import CosmosService
from services.notification_service import notification_service
from agents.orchestrator import AgentOrchestrator

cosmos_service = CosmosService()
orchestrator = AgentOrchestrator(cosmos=cosmos_service, notification=notification_service)

# ─────────────────────────────────────────────
# Routes
# ─────────────────────────────────────────────

from api.routes import router
app.include_router(router, prefix="/api/v1")


# ─────────────────────────────────────────────
# Lifespan
# ─────────────────────────────────────────────

@app.on_event("startup")
async def startup():
    logger.info("Starting RPM Backend...")

    # Init Cosmos DB
    await cosmos_service.init()
    logger.info("Cosmos DB ready")

    # Init AI Foundry agents
    try:
        await orchestrator.init()
        logger.info("AI Foundry agents ready")
    except Exception as exc:
        logger.warning(f"Agent initialisation failed (continuing without agents): {exc}")

    # Start scheduled pipeline in background
    interval = int(os.getenv("AGENT_PIPELINE_INTERVAL_SECONDS", "900"))  # 15 min default
    asyncio.create_task(orchestrator.run_scheduled_pipeline(interval_seconds=interval))
    logger.info(f"Scheduled pipeline started (interval={interval}s)")

    logger.info("RPM Backend startup complete")


@app.on_event("shutdown")
async def shutdown():
    logger.info("Shutting down RPM Backend...")
    await orchestrator.close()
    await cosmos_service.close()
    logger.info("Shutdown complete")


# ─────────────────────────────────────────────
# Health check
# ─────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok", "service": "rpm-backend"}


# ─────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────

if __name__ == "__main__":
    host = os.getenv("BACKEND_HOST", "0.0.0.0")
    port = int(os.getenv("BACKEND_PORT", "8000"))
    uvicorn.run("main:app", host=host, port=port, reload=True)
