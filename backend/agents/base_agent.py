"""
Base agent wrapper around Azure AI Foundry Agent Service.
Each specialised agent inherits from this class.
"""

from __future__ import annotations
import logging
import os
from typing import Any, Optional

from azure.ai.projects.aio import AIProjectClient
from azure.ai.projects.models import MessageTextContent
from azure.identity.aio import DefaultAzureCredential
from pydantic_settings import BaseSettings

logger = logging.getLogger(__name__)


class AgentSettings(BaseSettings):
    azure_ai_project_connection_string: str = ""
    azure_ai_agent_model: str = "gpt-4o"
    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_deployment: str = "gpt-4o"
    azure_openai_api_version: str = "2024-08-01-preview"

    class Config:
        env_file = ".env"
        extra = "ignore"


class BaseRPMAgent:
    """Wraps an Azure AI Foundry agent with a fixed system prompt."""

    agent_name: str = "base_agent"
    system_prompt: str = "You are an AI assistant."

    def __init__(self):
        self.settings = AgentSettings()
        self._project_client: Optional[AIProjectClient] = None
        self._agent_id: Optional[str] = None

    async def init(self):
        """Create or retrieve the AI Foundry agent."""
        credential = DefaultAzureCredential()
        self._project_client = AIProjectClient.from_connection_string(
            conn_str=self.settings.azure_ai_project_connection_string,
            credential=credential,
        )

        # Check if agent already exists
        async for agent in self._project_client.agents.list_agents():
            if agent.name == self.agent_name:
                self._agent_id = agent.id
                logger.info(f"Reusing existing agent {self.agent_name} (id={self._agent_id})")
                return

        # Create new agent
        agent = await self._project_client.agents.create_agent(
            model=self.settings.azure_ai_agent_model,
            name=self.agent_name,
            instructions=self.system_prompt,
        )
        self._agent_id = agent.id
        logger.info(f"Created agent {self.agent_name} (id={self._agent_id})")

    async def run(self, user_message: str) -> str:
        """Send a message to the agent and return the text response."""
        if not self._project_client or not self._agent_id:
            raise RuntimeError(f"Agent {self.agent_name} not initialised. Call init() first.")

        thread = await self._project_client.agents.create_thread()

        await self._project_client.agents.create_message(
            thread_id=thread.id,
            role="user",
            content=user_message,
        )

        run = await self._project_client.agents.create_and_process_run(
            thread_id=thread.id,
            assistant_id=self._agent_id,
        )

        if run.status == "failed":
            logger.error(f"Agent run failed: {run.last_error}")
            return f"Agent run failed: {run.last_error}"

        messages = await self._project_client.agents.list_messages(thread_id=thread.id)
        for msg in messages.data:
            if msg.role == "assistant":
                for block in msg.content:
                    if isinstance(block, MessageTextContent):
                        # Clean up thread to avoid accumulation
                        await self._project_client.agents.delete_thread(thread.id)
                        return block.text.value

        await self._project_client.agents.delete_thread(thread.id)
        return ""

    async def close(self):
        if self._project_client:
            await self._project_client.close()
