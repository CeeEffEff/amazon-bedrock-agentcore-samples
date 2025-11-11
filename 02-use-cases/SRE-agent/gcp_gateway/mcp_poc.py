#!/usr/bin/env python3
"""
Google ADK MCP/OpenAPI Integration Proof of Concept
====================================================

This POC demonstrates TWO approaches for integrating backend servers with ADK:

APPROACH 1: OpenAPIToolset (RECOMMENDED)
    - Direct integration with REST API backends
    - No protocol conversion needed
    - Simpler than AgentCore Gateway approach

APPROACH 2: MCPToolset
    - For connecting to actual MCP servers
    - Supports both HTTP and Stdio transports
    - Requires backends to speak MCP protocol

For the SRE Agent migration, APPROACH 1 (OpenAPIToolset) is recommended
since the backend servers are already REST APIs with OpenAPI specs.
"""

import asyncio
import logging
import os
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


# =============================================================================
# APPROACH 1: OpenAPIToolset (RECOMMENDED FOR SRE AGENT)
# =============================================================================


async def demo_openapi_integration():
    """
    Demonstrates OpenAPI integration - the RECOMMENDED approach for SRE Agent.

    This directly consumes the OpenAPI specs from our backend servers without
    needing any MCP protocol conversion (unlike AWS AgentCore Gateway).
    """
    logger.info("=" * 80)
    logger.info("DEMO 1: OpenAPI Integration (RECOMMENDED)")
    logger.info("=" * 80)

    try:
        import yaml
        from google.adk.agents import Agent
        from google.adk.tools.openapi_tool.openapi_spec_parser.openapi_toolset import (
            OpenAPIToolset,
        )

        # Path to OpenAPI spec
        spec_path = (
            Path(__file__).parent.parent
            / "backend"
            / "openapi_specs"
            / "k8s_api.yaml.template"
        )

        if not spec_path.exists():
            logger.error(f"OpenAPI spec not found at: {spec_path}")
            return

        # Load OpenAPI spec
        with open(spec_path, "r") as f:
            spec_content = f.read()
            # Replace template variables for local testing
            spec_content = spec_content.replace("{{BACKEND_DOMAIN}}", "localhost")
            spec_dict = yaml.safe_load(spec_content)

        logger.info(f"Loaded OpenAPI spec from: {spec_path}")
        logger.info(f"API Title: {spec_dict['info']['title']}")
        logger.info(f"API Version: {spec_dict['info']['version']}")
        logger.info(f"Paths defined: {len(spec_dict['paths'])}")

        # Create OpenAPIToolset
        # This automatically converts all REST API endpoints into ADK tools
        k8s_toolset = OpenAPIToolset(
            spec_dict=spec_dict,
            # Authentication configuration
            auth_scheme="apiKey",  # Matches the OpenAPI security scheme
            auth_credential=os.getenv("SRE_BACKEND_API_KEY", "your-api-key-here"),
        )

        logger.info("✅ Successfully created OpenAPIToolset")
        logger.info("   Available operations will be auto-generated as tools")

        # Create an agent with the toolset
        k8s_agent = Agent(
            model="gemini-2.5-flash",
            name="k8s_agent",
            instruction="You are a Kubernetes specialist. Use the available tools to query pod status and diagnose issues.",
            tools=[k8s_toolset],
        )

        logger.info("✅ Successfully created Agent with OpenAPI tools")
        logger.info(f"   Agent name: {k8s_agent.name}")
        logger.info(f"   Model: {k8s_agent.model}")

        # Note: Actual tool invocation would require:
        # 1. Backend server running on localhost:8011
        # 2. Valid API key
        # 3. Runner to execute the agent

        logger.info("\n📝 To test tool invocation:")
        logger.info("   1. Start backend: python backend/servers/k8s_server.py")
        logger.info("   2. Set API key: export SRE_BACKEND_API_KEY=your-key")
        logger.info("   3. Use Runner to execute agent queries")

        return {
            "status": "success",
            "approach": "OpenAPIToolset",
            "toolset": k8s_toolset,
            "agent": k8s_agent,
        }

    except ImportError as e:
        logger.error(f"Import error - ADK not installed: {e}")
        logger.info("Install with: pip install google-adk")
        return {"status": "error", "message": "ADK not installed"}
    except Exception as e:
        logger.error(f"Error in OpenAPI demo: {e}")
        import traceback

        traceback.print_exc()
        return {"status": "error", "message": str(e)}


# =============================================================================
# APPROACH 2: MCPToolset (For reference - if backends were MCP servers)
# =============================================================================


async def demo_mcp_http_integration():
    """
    Demonstrates MCP HTTP integration using StreamableHTTPConnectionParams.

    NOTE: This would only work if the backend servers spoke MCP protocol.
    Our current backends are REST APIs, so this is for reference only.

    To use this approach, backends would need to be wrapped with an MCP
    server implementation (e.g., using FastMCP or similar).
    """
    logger.info("\n" + "=" * 80)
    logger.info("DEMO 2: MCP HTTP Integration (REFERENCE ONLY)")
    logger.info("=" * 80)

    try:
        from google.adk.tools.mcp_tool import MCPToolset, StreamableHTTPConnectionParams

        # Example configuration for connecting to an MCP server
        # NOTE: This won't work with our current REST API backends
        MCPToolset(
            connection_params=StreamableHTTPConnectionParams(
                url="http://localhost:8011/mcp",  # Hypothetical MCP endpoint
                headers={
                    "Authorization": f"Bearer {os.getenv('SRE_BACKEND_API_KEY', 'key')}",
                },
            ),
            # Optional: Filter specific tools
            tool_filter=["get_pod_status", "list_pods"],
        )

        logger.info("✅ MCPToolset configuration created")
        logger.info("⚠️  NOTE: This requires backends to implement MCP protocol")
        logger.info("   Current backends are REST APIs, not MCP servers")

        return {
            "status": "configured",
            "approach": "MCPToolset",
            "note": "Requires MCP-compatible backends",
        }

    except ImportError as e:
        logger.error(f"Import error - ADK not installed: {e}")
        return {"status": "error", "message": "ADK not installed"}
    except Exception as e:
        logger.error(f"Error in MCP demo: {e}")
        return {"status": "error", "message": str(e)}


# =============================================================================
# APPROACH 2B: MCPToolset with Stdio (Alternative)
# =============================================================================


async def demo_mcp_stdio_integration():
    """
    Demonstrates MCP Stdio integration for local process communication.

    This is useful for:
    - Local MCP tools (like filesystem servers)
    - npm-based MCP servers
    - Process-based tool isolation
    """
    logger.info("\n" + "=" * 80)
    logger.info("DEMO 3: MCP Stdio Integration (REFERENCE)")
    logger.info("=" * 80)

    try:
        from google.adk.tools.mcp_tool.mcp_toolset import (
            MCPToolset,
            StdioServerParameters,
        )

        # Example: Using an npm-based MCP server
        # This pattern is from the ADK samples
        tools, exit_stack = await MCPToolset.from_server(
            connection_params=StdioServerParameters(
                command="npx",
                args=["-y", "@modelcontextprotocol/server-filesystem", "/tmp"],
            )
        )

        logger.info("✅ MCP Stdio toolset created")
        logger.info(
            f"   Tools loaded: {len(tools) if isinstance(tools, list) else 'N/A'}"
        )
        logger.info("   Exit stack for cleanup: available")

        # Clean up
        await exit_stack.aclose()

        return {
            "status": "success",
            "approach": "MCPToolset-Stdio",
            "note": "Useful for local npm-based MCP tools",
        }

    except ImportError as e:
        logger.error(f"Import error - ADK not installed: {e}")
        return {"status": "error", "message": "ADK not installed"}
    except Exception as e:
        logger.error(f"Error in MCP Stdio demo: {e}")
        return {"status": "error", "message": str(e)}


# =============================================================================
# Comparison Summary
# =============================================================================


def print_comparison():
    """Print comparison of the two approaches"""
    logger.info("\n" + "=" * 80)
    logger.info("COMPARISON: OpenAPIToolset vs MCPToolset")
    logger.info("=" * 80)

    comparison = """
┌─────────────────────┬─────────────────────────┬─────────────────────────┐
│ Feature             │ OpenAPIToolset          │ MCPToolset              │
├─────────────────────┼─────────────────────────┼─────────────────────────┤
│ Backend Protocol    │ REST/HTTP API           │ MCP Protocol            │
│ Migration Effort    │ LOW - Direct use        │ HIGH - Need conversion  │
│ Current Fit         │ ✅ PERFECT              │ ❌ Requires changes     │
│ Tool Discovery      │ From OpenAPI spec       │ MCP list_tools          │
│ Authentication      │ OpenAPI schemes         │ HTTP headers/tokens     │
│ Base URL Config     │ servers[] in spec       │ Connection params       │
│ Tool Invocation     │ REST API calls          │ MCP call_tool           │
│ Error Handling      │ HTTP status codes       │ MCP error responses     │
│ Maturity            │ Production-ready        │ Production-ready        │
├─────────────────────┼─────────────────────────┼─────────────────────────┤
│ RECOMMENDATION      │ ✅ USE THIS             │ ⚠️  Future enhancement  │
└─────────────────────┴─────────────────────────┴─────────────────────────┘

KEY FINDINGS:
1. AgentCore Gateway converts OpenAPI → MCP (adds complexity)
2. ADK OpenAPIToolset consumes OpenAPI directly (simpler!)
3. No need to replicate AgentCore Gateway's MCP conversion
4. Current backend servers work as-is with OpenAPIToolset

MIGRATION PATH:
- Replace AgentCore Gateway calls with OpenAPIToolset initialization
- Keep backend servers unchanged (REST APIs)
- Update agent tool loading to use OpenAPIToolset
- Much simpler than AWS → GCP gateway replication!
"""

    print(comparison)


# =============================================================================
# Main Execution
# =============================================================================


async def main():
    """Run all POC demonstrations"""
    logger.info("\n🚀 Starting Google ADK MCP/OpenAPI Integration POC")
    logger.info(f"Python: {Path('/usr/bin/python3').resolve()}")
    logger.info(f"Working Directory: {Path.cwd()}")

    results = {}

    # Demo 1: OpenAPI Integration (RECOMMENDED)
    results["openapi"] = await demo_openapi_integration()

    # Demo 2: MCP HTTP Integration (Reference)
    results["mcp_http"] = await demo_mcp_http_integration()

    # Demo 3: MCP Stdio Integration (Reference)
    # Commented out as it requires npm/npx
    # results['mcp_stdio'] = await demo_mcp_stdio_integration()

    # Print comparison
    print_comparison()

    # Summary
    logger.info("\n" + "=" * 80)
    logger.info("POC SUMMARY")
    logger.info("=" * 80)
    logger.info(f"OpenAPI Demo: {results['openapi']['status']}")
    logger.info(f"MCP HTTP Demo: {results['mcp_http']['status']}")
    logger.info("\n✅ POC Complete - See ADK_API_PATTERNS.md for full documentation")

    return results


if __name__ == "__main__":
    asyncio.run(main())
