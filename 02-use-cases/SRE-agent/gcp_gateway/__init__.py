"""GCP Gateway package for ADK MCP integration.

This package provides GCP-specific implementations for MCP (Model Context Protocol)
integration using Google's Agent Development Kit (ADK).
"""

from gcp_gateway.adk_mcp_setup import (
    create_mcp_agent,
    get_backend_config,
    get_tools_for_agent,
)

__all__ = [
    "create_mcp_agent",
    "get_backend_config",
    "get_tools_for_agent",
]
