#!/usr/bin/env python3

import logging
import os
from typing import Any, Dict, List, Literal

from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool
from langgraph.graph import END, StateGraph
from langgraph.graph.state import CompiledStateGraph

from gcp_gateway.adk_mcp_setup import (
    create_mcp_agent,
    get_backend_config,
    get_tools_for_agent,
)

from .agent_nodes import (
    create_kubernetes_agent,
    create_logs_agent,
    create_metrics_agent,
    create_runbooks_agent,
)
from .agent_state import AgentState
from .constants import SREConstants
from .supervisor import SupervisorAgent

# Configure logging with basicConfig
logging.basicConfig(
    level=logging.INFO,  # Set the log level to INFO
    # Define log message format
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)

logger = logging.getLogger(__name__)


def load_tools_for_agent(agent_type: str, provider: str) -> List[Any]:
    """Load tools for a specific agent based on provider.

    Args:
        agent_type: Type of agent (e.g., "kubernetes", "logs", "metrics", "runbooks")
        provider: LLM provider ("vertex-ai", "anthropic", or "bedrock")

    Returns:
        List of tools for the agent. For vertex-ai provider, returns OpenAPIToolset
        instances. For other providers, returns empty list (tools loaded via MCP).

    Raises:
        ValueError: If required environment variables are missing for vertex-ai provider
    """
    if provider == "vertex-ai":
        # Get required environment variables
        project_id = os.getenv("GOOGLE_CLOUD_PROJECT")
        location = os.getenv("VERTEX_AI_LOCATION")

        # Validate required environment variables
        if not project_id:
            raise ValueError(
                "GOOGLE_CLOUD_PROJECT environment variable is required for "
                "vertex-ai provider. Please set it in your .env file."
            )
        if not location:
            raise ValueError(
                "VERTEX_AI_LOCATION environment variable is required for "
                "vertex-ai provider. Please set it in your .env file."
            )

        logger.info(
            f"Loading tools for {agent_type} agent using vertex-ai provider "
            f"(project={project_id}, location={location})"
        )

        # Create MCP agent manager and load backend tools
        try:
            mcp_agent = create_mcp_agent(
                project_id=project_id,
                location=location,
                backend_endpoints=get_backend_config(),
            )

            # Get tools for this specific agent type
            tools = get_tools_for_agent(mcp_agent, agent_type)

            logger.info(
                f"Successfully loaded {len(tools)} tool(s) for {agent_type} agent"
            )
            return tools

        except Exception as e:
            logger.error(
                f"Failed to load tools for {agent_type} agent using vertex-ai: {e}"
            )
            raise

    else:
        # For anthropic and bedrock providers, tools are loaded differently
        # (via MCP client in multi_agent_langgraph.py)
        logger.info(
            f"Provider {provider} does not use load_tools_for_agent - tools "
            f"loaded via MCP client"
        )
        return []


def _should_continue(state: AgentState) -> Literal["supervisor", "FINISH"]:
    """Determine if we should continue or finish."""
    next_agent = state.get("next", "FINISH")

    if next_agent == "FINISH":
        return "FINISH"

    # Check if we've already invoked this agent (avoid loops)
    agents_invoked = state.get("agents_invoked", [])
    if next_agent in agents_invoked and not state.get("requires_collaboration", False):
        logger.warning(f"Agent {next_agent} already invoked, finishing to avoid loop")
        return "FINISH"

    return "supervisor"


def _route_supervisor(state: AgentState) -> str:
    """Route from supervisor to the appropriate agent or finish."""
    next_agent = state.get("next", "FINISH")

    if next_agent == "FINISH":
        return "aggregate"

    # Map to actual node names - handle both old short names and new full names
    agent_map = {
        "kubernetes": "kubernetes_agent",
        "logs": "logs_agent",
        "metrics": "metrics_agent",
        "runbooks": "runbooks_agent",
        # Also handle the new full names directly
        "kubernetes_agent": "kubernetes_agent",
        "logs_agent": "logs_agent",
        "metrics_agent": "metrics_agent",
        "runbooks_agent": "runbooks_agent",
    }

    return agent_map.get(next_agent, "aggregate")


async def _prepare_initial_state(state: AgentState) -> Dict[str, Any]:
    """Prepare the initial state with the user's query."""
    # Create initial state
    messages = state.get("messages", [])

    logger.info("Preparing the intial state")
    logger.info(state)
    logger.info(list(state.keys()))
    logger.info(list(state.values()))

    # Extract the current query from the last human message
    current_query = ""
    for msg in reversed(messages):
        if isinstance(msg, HumanMessage):
            current_query = msg.content
            break
    initial_state: AgentState = {
        "messages": [HumanMessage(content=current_query)],
        "next": "supervisor",
        "agent_results": {},
        "current_query": current_query,
        "metadata": {},
        "requires_collaboration": False,
        "agents_invoked": [],
        "final_response": None,
        "auto_approve_plan": True,  # Auto-approve in adk web mode
        "user_id": state.get("user_id", "adk-web-user"),
        "actor_id": state.get("user_id", "adk-web-user"),
        "session_id": state.get("session_id", f"adk-web-{os.getpid()}"),
        "session_name": state.get("session_name")
    }
    return initial_state
    # return {
    #     "current_query": current_query,
    #     "agent_results": {},
    #     "agents_invoked": [],
    #     "requires_collaboration": False,
    #     "metadata": {},
    # }


def build_multi_agent_graph(
    tools: List[BaseTool],
    llm_provider: str = "bedrock",
    force_delete_memory: bool = False,
    export_graph: bool = False,
    graph_output_path: str = "./docs/sre_agent_architecture.md",
    agent_engine_id: str = None,
    **llm_kwargs,
) -> CompiledStateGraph:
    """Build the multi-agent collaboration graph.

    Args:
        tools: List of all available tools
        llm_provider: LLM provider to use
        force_delete_memory: Whether to force delete existing memory
        export_graph: Whether to export the graph as a Mermaid diagram
        graph_output_path: Path to save the exported Mermaid diagram (default: ./docs/sre_agent_architecture.md)
        **llm_kwargs: Additional arguments for LLM

    Returns:
        CompiledStateGraph for multi-agent collaboration
    """
    logger.info("Building multi-agent collaboration graph")

    # Create the state graph
    workflow = StateGraph(AgentState)

    # Create supervisor
    supervisor = SupervisorAgent(
        llm_provider=llm_provider, force_delete_memory=force_delete_memory, agent_engine_id=agent_engine_id, **llm_kwargs
    )

    # Create agent nodes with filtered tools and metadata from constants
    kubernetes_agent = create_kubernetes_agent(
        tools,
        agent_metadata=SREConstants.agents.agents["kubernetes"],
        llm_provider=llm_provider,
        agent_engine_id=agent_engine_id,
        **llm_kwargs,
    )
    logs_agent = create_logs_agent(
        tools,
        agent_metadata=SREConstants.agents.agents["logs"],
        llm_provider=llm_provider,
        agent_engine_id=agent_engine_id,
        **llm_kwargs,
    )
    metrics_agent = create_metrics_agent(
        tools,
        agent_metadata=SREConstants.agents.agents["metrics"],
        llm_provider=llm_provider,
        agent_engine_id=agent_engine_id,
        **llm_kwargs,
    )
    runbooks_agent = create_runbooks_agent(
        tools,
        agent_metadata=SREConstants.agents.agents["runbooks"],
        llm_provider=llm_provider,
        agent_engine_id=agent_engine_id,
        **llm_kwargs,
    )

    # Add nodes to the graph
    workflow.add_node("prepare", _prepare_initial_state)
    workflow.add_node("supervisor", supervisor.route)
    workflow.add_node("kubernetes_agent", kubernetes_agent)
    workflow.add_node("logs_agent", logs_agent)
    workflow.add_node("metrics_agent", metrics_agent)
    workflow.add_node("runbooks_agent", runbooks_agent)
    workflow.add_node("aggregate", supervisor.aggregate_responses)

    # Set entry point
    workflow.set_entry_point("prepare")

    # Add edges from prepare to supervisor
    workflow.add_edge("prepare", "supervisor")

    # Add conditional edges from supervisor
    workflow.add_conditional_edges(
        "supervisor",
        _route_supervisor,
        {
            "kubernetes_agent": "kubernetes_agent",
            "logs_agent": "logs_agent",
            "metrics_agent": "metrics_agent",
            "runbooks_agent": "runbooks_agent",
            "aggregate": "aggregate",
        },
    )

    # Add edges from agents back to supervisor
    workflow.add_edge("kubernetes_agent", "supervisor")
    workflow.add_edge("logs_agent", "supervisor")
    workflow.add_edge("metrics_agent", "supervisor")
    workflow.add_edge("runbooks_agent", "supervisor")

    # Add edge from aggregate to END
    workflow.add_edge("aggregate", END)
    # Compile the graph
    compiled_graph = workflow.compile()

    # Export graph visualization if requested
    if export_graph:
        try:
            # Create docs directory if it doesn't exist
            from pathlib import Path

            output_path = Path(graph_output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)

            # Get the Mermaid representation of the graph
            mermaid_diagram = compiled_graph.get_graph().draw_mermaid()

            # Save to file
            with open(graph_output_path, "w") as f:
                f.write("# SRE Agent Architecture\n\n")
                f.write("```mermaid\n")
                f.write(mermaid_diagram)
                f.write("\n```\n")

            logger.info(
                f"Graph architecture (Mermaid) exported to: {graph_output_path}"
            )
            print(
                f"✅ Graph architecture (Mermaid diagram) exported to: {graph_output_path}"
            )
        except Exception as e:
            logger.error(f"Failed to export graph: {e}")
            print(f"❌ Failed to export graph: {e}")

    logger.info("Multi-agent collaboration graph built successfully")
    return compiled_graph
