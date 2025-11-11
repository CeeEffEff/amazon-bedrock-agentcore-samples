#!/usr/bin/env python3
"""
ADK Web Integration Entry Point for SRE Agent

This file provides an ADK-compatible wrapper around the existing LangGraph-based
SRE Agent system. It enables `adk web` visualization and debugging while
maintaining the production CLI path unchanged.

Usage:
    # Development with adk web
    adk web
    # Then chat via browser at http://localhost:8000

    # Production CLI (unchanged)
    uv run sre-agent --prompt "Check pod status"
"""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from google.adk.agents import LlmAgent

# from google.adk.agents.langgraph_agent import LangGraphAgent
from sre_agent.langgraph_agent import LangGraphAgent

# from vertexai import agent_engines
from sre_agent.multi_agent_langgraph import MultiStageLangGraphApp, create_multi_agent_system

# Load environment variables
load_dotenv(Path(__file__).parent / ".env")

logger = logging.getLogger(__name__)


GOOGLE_CLOUD_PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT")
VERTEX_AI_LOCATION = os.getenv("VERTEX_AI_LOCATION", "europe-west1")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

if not GOOGLE_CLOUD_PROJECT:
    raise ValueError("GOOGLE_CLOUD_PROJECT environment variable is required. Set it in sre_agent/.env")


# ============================================================================
# Configuration
# ============================================================================


def set_up(*args, **kwargs) -> None:
    try:
        logger.info("Initializing SRE Agent system...")

        # Get provider from environment variable with bedrock as default
        provider = os.getenv("LLM_PROVIDER", "vertex-ai").lower()

        # Validate provider
        if provider not in ["anthropic", "bedrock", "vertex-ai"]:
            logger.warning(f"Invalid provider '{provider}', defaulting to 'vertex-ai'")
            provider = "vertex-ai"

        logger.info(f"Environment LLM_PROVIDER: {os.getenv('LLM_PROVIDER', 'NOT_SET')}")
        logger.info(f"Using LLM provider: {provider}")
        logger.info(f"Calling create_multi_agent_system with provider: {provider}")

        # Create multi-agent system using the same function as CLI
        agent_graph, tools, agent_engine_id = create_multi_agent_system(provider, memory_bank_id=kwargs.get("agent_engine_id"))

        logger.info(f"SRE Agent system initialized successfully with {len(tools)} tools")
        return agent_graph, agent_engine_id

    except Exception as e:
        from .llm_utils import LLMAccessError, LLMAuthenticationError, LLMProviderError

        if isinstance(e, (LLMAuthenticationError, LLMAccessError, LLMProviderError)):
            logger.error(f"LLM Provider Error: {e}")
            print(f"\n❌ {type(e).__name__}:")
            print(str(e))
            print("\n💡 Set LLM_PROVIDER environment variable to switch providers:")
        else:
            logger.error(f"Failed to initialize SRE Agent system: {e}")
        raise


def create_concept_agent() -> LangGraphAgent:
    instruction = """This agent is powered by a LangGraph state machine for a multi-agent SRE system for infrastructure investigation. Interact normally."""
    agent_engine_id = os.environ.get("AGENT_ENGINE_ID")
    graph, agent_engine_id = set_up(agent_engine_id=agent_engine_id)
    root_agent = LangGraphAgent(
        name="sre_langgraph_powered_agent",
        graph=graph,
        description="This agent is powered by a LangGraph state machine. Interact normally. Multi-agent SRE system for infrastructure investigation",
        sub_agents=[],
        instruction=instruction,
    )
    return root_agent, agent_engine_id


def create_app() -> MultiStageLangGraphApp:
    agent = MultiStageLangGraphApp(GOOGLE_CLOUD_PROJECT, VERTEX_AI_LOCATION)
    agent.set_up()
    return agent


def create_adk_agent(langgraph_agent: MultiStageLangGraphApp):
    orchestrator = LlmAgent(
        name="sre_agent",
        description="Multi-agent SRE system for infrastructure investigation",
        model=GEMINI_MODEL,  # Orchestrator's own model
        instruction="Delegate all tasks to sre_langgraph_powered_agent.",
        sub_agents=[langgraph_agent]
    )
    return orchestrator


# ============================================================================
# Module-Level Export (Required by adk web)
# ============================================================================

# This variable MUST be named `root_agent` for adk web to discover it
root_agent, agent_engine_id = create_concept_agent()

logger.info(f"ADK Web integration ready. Project: {GOOGLE_CLOUD_PROJECT}")
logger.info(f"Model: {GEMINI_MODEL}, Location: {VERTEX_AI_LOCATION}, AGENT_ENGINE_ID: {agent_engine_id}")
