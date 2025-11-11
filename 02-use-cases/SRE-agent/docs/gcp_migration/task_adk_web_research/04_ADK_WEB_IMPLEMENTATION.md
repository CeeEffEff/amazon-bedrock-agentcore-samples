# ADK Web - Implementation Plan

**Research Date:** November 4, 2025
**Approach:** Dual-Interface (LangGraph Production + ADK Development)
**Estimated Effort:** 2-4 weeks

## 1. Implementation Strategy

We will implement a **Dual-Interface Approach** that maintains our existing LangGraph-based production CLI while adding ADK-compatible entry points for `adk web` visualization.

### 1.1 Architecture Overview

```
┌───────────────────────────────────────────────────────────────┐
│                    Production Path (Existing)                  │
│                                                                 │
│  $ uv run sre-agent --prompt "..."                            │
│        ↓                                                        │
│  multi_agent_langgraph.py                                     │
│        ↓                                                        │
│  graph_builder.py (LangGraph StateGraph)                      │
│        ↓                                                        │
│  [Supervisor → Specialist Agents → Aggregate]                 │
│                                                                 │
└───────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────┐
│                   Development Path (New)                       │
│                                                                 │
│  $ adk web                                                     │
│        ↓                                                        │
│  sre_agent/agent.py (root_agent)                              │
│        ↓                                                        │
│  ADK Agent wrapper                                             │
│        ↓                                                        │
│  graph_builder.py (same LangGraph backend)                    │
│        ↓                                                        │
│  [Supervisor → Specialist Agents → Aggregate]                 │
│                                                                 │
└───────────────────────────────────────────────────────────────┘

                    Both paths share:
              ┌────────────────────────────┐
              │  • Backend API servers      │
              │  • OpenAPI tool definitions │
              │  • Memory system            │
              │  • LLM utilities            │
              └────────────────────────────┘
```

### 1.2 Why Dual-Interface?

**Advantages:**
- ✅ Zero impact on existing production CLI
- ✅ Preserve LangGraph investments (checkpointing, state management)
- ✅ Add visual debugging without major refactor
- ✅ Team can choose tool based on use case

**Disadvantages:**
- ⚠️ Two codepaths to maintain
- ⚠️ State doesn't sync between interfaces
- ⚠️ Feature parity requires vigilance

**Alternative (Full ADK Conversion) Rejected Because:**
- ❌ 4-6 weeks effort vs 2-4 weeks
- ❌ Loses LangGraph ecosystem benefits
- ❌ Higher risk (complete rewrite)
- ❌ No clear business advantage

## 2. Phase Breakdown

### Phase 1: Foundation (Week 1, Days 1-3)

**Goal:** Create minimal `agent.py` that `adk web` can discover

**Tasks:**

**Task 1.1: Create `sre_agent/agent.py`**

File: `/Users/conor.fehilly/Documents/repos/amazon-bedrock-agentcore-samples/02-use-cases/SRE-agent/sre_agent/agent.py`

```python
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
from typing import Any, Dict

from dotenv import load_dotenv
from google.adk.agents import Agent
from google.adk.tools.openapi_tool.openapi_spec_parser.openapi_toolset import (
    OpenAPIToolset,
)

# Load environment variables
load_dotenv(Path(__file__).parent / ".env")

logger = logging.getLogger(__name__)

# ============================================================================
# Configuration
# ============================================================================

GOOGLE_CLOUD_PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT")
VERTEX_AI_LOCATION = os.getenv("VERTEX_AI_LOCATION", "us-central1")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

if not GOOGLE_CLOUD_PROJECT:
    raise ValueError(
        "GOOGLE_CLOUD_PROJECT environment variable is required. "
        "Set it in sre_agent/.env"
    )

# ============================================================================
# Tool Loading (Shared with LangGraph Implementation)
# ============================================================================


def load_backend_toolset(
    backend_name: str,
    base_url: str,
    spec_path: str,
    domain: str = "localhost",
) -> OpenAPIToolset:
    """Load OpenAPI toolset for a backend server.

    This function is shared between ADK and LangGraph implementations.
    """
    import yaml

    # Load OpenAPI spec
    with open(spec_path, "r") as f:
        spec_content = f.read()

    # Replace template variables
    spec_content = spec_content.replace("{{BACKEND_DOMAIN}}", domain)
    spec_dict = yaml.safe_load(spec_content)

    # Get API key
    api_key = os.getenv("SRE_BACKEND_API_KEY", "demo-key-12345")

    # Create toolset
    toolset = OpenAPIToolset(
        spec_dict=spec_dict,
        auth_scheme="apiKey",
        auth_credential=api_key,
    )

    logger.info(f"Loaded {backend_name} toolset from {spec_path}")
    return toolset


def load_all_tools() -> Dict[str, OpenAPIToolset]:
    """Load all backend tools for SRE agents."""
    specs_dir = Path(__file__).parent.parent / "backend" / "openapi_specs"

    backends = {
        "kubernetes": {
            "base_url": "http://localhost:8001",
            "spec_path": specs_dir / "k8s_api.yaml.template",
        },
        "logs": {
            "base_url": "http://localhost:8002",
            "spec_path": specs_dir / "logs_api.yaml.template",
        },
        "metrics": {
            "base_url": "http://localhost:8003",
            "spec_path": specs_dir / "metrics_api.yaml.template",
        },
        "runbooks": {
            "base_url": "http://localhost:8004",
            "spec_path": specs_dir / "runbooks_api.yaml.template",
        },
    }

    toolsets = {}
    for name, config in backends.items():
        try:
            toolsets[name] = load_backend_toolset(
                backend_name=name,
                base_url=config["base_url"],
                spec_path=str(config["spec_path"]),
            )
        except Exception as e:
            logger.warning(f"Failed to load {name} tools: {e}")

    return toolsets


# ============================================================================
# LangGraph Execution Wrapper (Exposes LangGraph as ADK Tool)
# ============================================================================


def create_langgraph_execution_tool():
    """Create a tool that wraps the LangGraph execution."""
    from langchain_core.tools import tool

    @tool
    def run_sre_investigation(query: str) -> str:
        """Execute a full SRE investigation using the multi-agent system.

        This tool delegates to the existing LangGraph-based SRE Agent system.
        It orchestrates multiple specialist agents (Kubernetes, Logs, Metrics,
        Runbooks) to collaboratively investigate infrastructure issues.

        Args:
            query: The investigation query or problem description.
                   Examples:
                   - "Why is the payment-service pod crashing?"
                   - "Check CPU usage for production namespace"
                   - "Find errors in logs from the last hour"

        Returns:
            A comprehensive investigation report with findings from relevant agents.
        """
        import asyncio
        from langchain_core.messages import HumanMessage

        from .agent_state import AgentState
        from .graph_builder import build_multi_agent_graph

        logger.info(f"Running SRE investigation via LangGraph: {query}")

        # Load tools (shared function)
        all_toolsets = load_all_tools()
        tools_list = list(all_toolsets.values())

        # Build LangGraph system
        graph = build_multi_agent_graph(
            tools=tools_list,
            llm_provider="vertex-ai",
            force_delete_memory=False,
        )

        # Create initial state
        initial_state: AgentState = {
            "messages": [HumanMessage(content=query)],
            "next": "supervisor",
            "agent_results": {},
            "current_query": query,
            "metadata": {},
            "requires_collaboration": False,
            "agents_invoked": [],
            "final_response": None,
            "auto_approve_plan": True,  # Auto-approve in adk web mode
            "user_id": "adk-web-user",
            "session_id": f"adk-web-{os.getpid()}",
        }

        # Execute graph
        try:
            # Run async graph in sync context
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            result = loop.run_until_complete(graph.ainvoke(initial_state))
            loop.close()

            # Extract final response
            final_response = result.get("final_response")
            if final_response:
                logger.info("Investigation completed successfully")
                return final_response
            else:
                logger.warning("No final response generated")
                return "Investigation completed but no final response was generated."

        except Exception as e:
            logger.error(f"Investigation failed: {e}")
            return f"Investigation failed with error: {str(e)}"

    return run_sre_investigation


# ============================================================================
# Root Agent Definition (Required by adk web)
# ============================================================================


def create_root_agent() -> Agent:
    """Create the root agent for ADK Web integration.

    This agent acts as a thin wrapper that exposes the LangGraph-based
    SRE system as a single tool. Users interact with this agent via
    `adk web`, and their queries are delegated to the LangGraph backend.
    """
    # Create the investigation tool
    investigation_tool = create_langgraph_execution_tool()

    # Define agent instruction
    instruction = """You are the SRE Multi-Agent Assistant.

You coordinate a team of specialist agents to investigate infrastructure issues:
- Kubernetes Infrastructure Agent: Monitors clusters, pods, deployments
- Application Logs Agent: Searches and analyzes application logs
- Performance Metrics Agent: Tracks CPU, memory, and resource usage
- Operational Runbooks Agent: Provides troubleshooting procedures

When a user asks a question, use the `run_sre_investigation` tool to delegate
to the multi-agent system. The tool will return a comprehensive report.

Examples of queries you can handle:
- "Why is the payment-service pod crashing in production?"
- "Show me CPU usage for the frontend namespace"
- "Find errors in application logs from the last hour"
- "What's the runbook for high memory usage?"

Always use the investigation tool - do not attempt to answer queries directly.
"""

    # Create agent
    agent = Agent(
        model=GEMINI_MODEL,
        name="sre_agent",
        description="Multi-agent SRE system for infrastructure investigation",
        instruction=instruction,
        tools=[investigation_tool],
    )

    logger.info("Root agent created successfully for adk web")
    return agent


# ============================================================================
# Module-Level Export (Required by adk web)
# ============================================================================

# This variable MUST be named `root_agent` for adk web to discover it
root_agent = create_root_agent()

logger.info(f"ADK Web integration ready. Project: {GOOGLE_CLOUD_PROJECT}")
logger.info(f"Model: {GEMINI_MODEL}, Location: {VERTEX_AI_LOCATION}")
```

**Validation:**
```bash
cd /Users/conor.fehilly/Documents/repos/amazon-bedrock-agentcore-samples/02-use-cases
adk web

# Expected output:
# Starting ADK web server on http://localhost:8000
# Discovered agents: sre_agent

# Open browser to http://localhost:8000
# Agent should appear in dropdown
```

**Success Criteria:**
- ✅ `adk web` command starts without errors
- ✅ "sre_agent" appears in agent dropdown
- ✅ Can select agent and see chat interface
- ✅ No tool calls visible yet (Phase 2 work)

---

**Task 1.2: Update `.env` File**

File: `/Users/conor.fehilly/Documents/repos/amazon-bedrock-agentcore-samples/02-use-cases/SRE-agent/sre_agent/.env`

Add these variables if not already present:
```bash
# ADK Web Integration
GOOGLE_CLOUD_PROJECT=your-gcp-project-id
VERTEX_AI_LOCATION=us-central1
GEMINI_MODEL=gemini-2.0-flash

# Backend API Configuration
SRE_BACKEND_API_KEY=demo-key-12345
```

---

**Task 1.3: Test Basic Agent Discovery**

```bash
# From project root
cd /Users/conor.fehilly/Documents/repos/amazon-bedrock-agentcore-samples/02-use-cases

# Start adk web
adk web

# Should output:
# Starting ADK Dev UI at http://localhost:8000
# Discovered agents:
#   - sre_agent (sre_agent/agent.py)
```

**Expected Issues & Fixes:**

**Issue 1: "No agents discovered"**
```bash
# Fix: Ensure you're in parent directory, not inside sre_agent/
pwd  # Should end with /02-use-cases
```

**Issue 2: "GOOGLE_CLOUD_PROJECT not set"**
```bash
# Fix: Check .env file exists and is loaded
ls sre_agent/.env
cat sre_agent/.env | grep GOOGLE_CLOUD_PROJECT
```

**Issue 3: "ImportError: cannot import name 'Agent'"**
```bash
# Fix: Install google-adk
pip install google-adk
# OR with UV:
uv add google-adk
```

---

### Phase 2: LangGraph Integration (Week 1-2, Days 4-7)

**Goal:** Wire ADK agent to invoke existing LangGraph system

**Current Status After Task 1.1:**
The `agent.py` already includes the LangGraph wrapper via `run_sre_investigation` tool. Now we validate it works end-to-end.

**Task 2.1: Test Investigation Flow**

```bash
# Start backend servers (required)
cd backend
python app.py  # In separate terminal

# Start adk web
cd /Users/conor.fehilly/Documents/repos/amazon-bedrock-agentcore-samples/02-use-cases
adk web

# In browser:
# 1. Select "sre_agent" from dropdown
# 2. Type: "Check pod status in production namespace"
# 3. Observe Events tab
```

**Expected Event Timeline:**
```
1. User Message: "Check pod status in production namespace"
2. Model Request: [gemini-2.0-flash]
3. Tool Call: run_sre_investigation(query="Check pod status...")
   - Should see ~3-5 second execution time
4. Tool Result: "Investigation Report: Found 5 pods in production..."
5. Model Response: "Based on the investigation, here are the pods..."
```

**Success Criteria:**
- ✅ Query reaches LangGraph backend
- ✅ Supervisor routes to kubernetes_agent
- ✅ Tool calls execute successfully
- ✅ Final response displays in chat
- ✅ Events tab shows tool call details

---

**Task 2.2: Debug Common Integration Issues**

**Issue: "run_sre_investigation tool not found"**
```python
# Fix: Verify tool is in agent definition
# In sre_agent/agent.py, check:
root_agent = create_root_agent()  # Should include investigation_tool
```

**Issue: "Backend connection refused"**
```bash
# Fix: Ensure backend servers are running
ps aux | grep "python app.py"

# Restart backends if needed
cd backend
python app.py
```

**Issue: "Graph execution hangs"**
```python
# Fix: Add timeout to graph invocation
# In run_sre_investigation tool:
result = asyncio.wait_for(
    graph.ainvoke(initial_state),
    timeout=60  # 60 second timeout
)
```

---

**Task 2.3: Validate State Isolation**

Confirm that ADK sessions don't interfere with CLI sessions:

```bash
# Terminal 1: Start adk web investigation
adk web
# Chat: "Check pods"

# Terminal 2: Run CLI investigation
uv run sre-agent --prompt "Check logs"

# Verify:
# - Both complete successfully
# - No state pollution between sessions
# - Memory system handles concurrent access
```

---

### Phase 3: Specialist Agent Wrappers (Week 2-3, Days 8-12)

**Goal:** Create individual ADK agents for each specialist (optional enhancement)

This phase is **optional**. The current implementation delegates everything through `run_sre_investigation`. If you want per-agent visibility in `adk web`, follow these steps.

**Task 3.1: Create Kubernetes Agent Wrapper**

File: `/Users/conor.fehilly/Documents/repos/amazon-bedrock-agentcore-samples/02-use-cases/SRE-agent/sre_agent/agents/kubernetes_agent_adk.py`

```python
#!/usr/bin/env python3
"""
ADK-compatible Kubernetes Agent

Provides direct access to Kubernetes agent functionality via adk web.
This is an alternative entry point to the full multi-agent investigation.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from google.adk.agents import Agent

# Load environment
load_dotenv(Path(__file__).parent.parent / ".env")

# Load Kubernetes tools
from sre_agent.agent import load_backend_toolset

k8s_toolset = load_backend_toolset(
    backend_name="kubernetes",
    base_url="http://localhost:8001",
    spec_path=str(
        Path(__file__).parent.parent.parent
        / "backend"
        / "openapi_specs"
        / "k8s_api.yaml.template"
    ),
)

# Define agent
root_agent = Agent(
    model=os.getenv("GEMINI_MODEL", "gemini-2.0-flash"),
    name="kubernetes_agent",
    description="Kubernetes infrastructure specialist",
    instruction="""You are a Kubernetes infrastructure specialist.

You have access to tools for:
- Listing pods, deployments, services
- Getting pod logs and status
- Checking resource usage

When asked about Kubernetes resources, use the available tools to gather
information and provide detailed, actionable responses.

Focus only on Kubernetes infrastructure - do not attempt to answer questions
about logs, metrics, or runbooks unless they're directly related to K8s resources.
""",
    tools=[k8s_toolset],
)
```

**Directory Structure After Phase 3:**
```
sre_agent/
├── agent.py                           # Main root_agent (delegates to LangGraph)
└── agents/
    ├── kubernetes_agent_adk.py       # Direct Kubernetes agent (optional)
    ├── logs_agent_adk.py              # Direct Logs agent (optional)
    ├── metrics_agent_adk.py           # Direct Metrics agent (optional)
    └── runbooks_agent_adk.py          # Direct Runbooks agent (optional)
```

**Usage:**
```bash
# From parent directory
cd /Users/conor.fehilly/Documents/repos/amazon-bedrock-agentcore-samples/02-use-cases

adk web

# Browser shows dropdown:
# - sre_agent (full multi-agent system)
# - kubernetes_agent (direct K8s access)
# - logs_agent (direct logs access)
# - metrics_agent (direct metrics access)
# - runbooks_agent (direct runbooks access)
```

**Note:** Implementing all 4 specialist wrappers is **2-3 days of work**. Skip if time-constrained.

---

### Phase 4: Documentation & Validation (Week 3-4, Days 13-18)

**Goal:** Document usage patterns and validate both interfaces work correctly

**Task 4.1: Update Project Documentation**

File: `/Users/conor.fehilly/Documents/repos/amazon-bedrock-agentcore-samples/02-use-cases/SRE-agent/docs/adk_web_usage.md`

```markdown
# Using ADK Web for SRE Agent Development

## Quick Start

### Starting ADK Web

```bash
# Ensure backend servers are running
cd backend
python app.py  # Terminal 1

# Start adk web
cd /Users/conor.fehilly/Documents/repos/amazon-bedrock-agentcore-samples/02-use-cases
adk web  # Terminal 2

# Open browser to http://localhost:8000
```

### Running Investigations

1. **Select Agent**: Choose "sre_agent" from dropdown
2. **Enter Query**: Type investigation query (e.g., "Check pod status")
3. **View Results**: See response in chat
4. **Inspect Traces**: Click Events tab to see tool calls

### Understanding Event Timeline

Events tab shows:
- **User Message**: Your query
- **Model Request**: LLM invocation
- **Tool Call**: `run_sre_investigation` execution
  - Latency: 3-5 seconds (full graph execution)
- **Tool Result**: Investigation report
- **Model Response**: Final answer

### When to Use ADK Web vs CLI

**Use ADK Web (`adk web`) for:**
- ✅ Visual debugging during development
- ✅ Understanding agent decision flow
- ✅ Inspecting tool call parameters
- ✅ Performance profiling (latency breakdown)
- ✅ Sharing traces with team (screenshot Events tab)

**Use CLI (`uv run sre-agent`) for:**
- ✅ Production investigations
- ✅ Automated scripts and integrations
- ✅ CI/CD pipelines
- ✅ Long-running investigations (>10 minutes)
- ✅ Saving reports to files

### Known Limitations

1. **State Isolation**: ADK Web sessions don't persist across restarts
2. **No CLI History**: Can't load CLI conversation state in adk web
3. **Timeout Handling**: Long investigations may timeout (60s default)
4. **Backend Dependency**: Must manually start backend servers

### Troubleshooting

**"No agents discovered"**
- Ensure running from parent directory (`02-use-cases/`)
- Check `sre_agent/agent.py` exists and has `root_agent` variable

**"Backend connection refused"**
- Verify backend servers running: `ps aux | grep "python app.py"`
- Check backend URLs in `.env` file

**"Investigation timeout"**
- Increase timeout in `agent.py`:
  ```python
  result = asyncio.wait_for(graph.ainvoke(state), timeout=120)
  ```
```

---

**Task 4.2: Create Integration Tests**

File: `/Users/conor.fehilly/Documents/repos/amazon-bedrock-agentcore-samples/02-use-cases/SRE-agent/tests/integration/test_adk_web_integration.py`

```python
#!/usr/bin/env python3
"""
Integration tests for ADK Web compatibility.

These tests validate that the ADK wrapper correctly delegates to the
LangGraph backend and produces equivalent results to the CLI path.
"""

import os
import sys
from pathlib import Path

import pytest

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))


@pytest.fixture
def adk_agent():
    """Load the ADK root agent."""
    from sre_agent.agent import root_agent

    return root_agent


@pytest.fixture
def ensure_backends_running():
    """Verify backend servers are accessible."""
    import requests

    backends = [
        "http://localhost:8001",
        "http://localhost:8002",
        "http://localhost:8003",
        "http://localhost:8004",
    ]

    for url in backends:
        try:
            response = requests.get(f"{url}/health", timeout=2)
            if response.status_code != 200:
                pytest.skip(f"Backend {url} not healthy")
        except requests.exceptions.RequestException:
            pytest.skip(f"Backend {url} not accessible")


def test_agent_discovery(adk_agent):
    """Test that root_agent is correctly defined."""
    assert adk_agent is not None
    assert adk_agent.name == "sre_agent"
    assert len(adk_agent.tools) > 0


def test_investigation_tool_exists(adk_agent):
    """Test that run_sre_investigation tool is available."""
    tool_names = [tool.name for tool in adk_agent.tools]
    assert "run_sre_investigation" in tool_names


@pytest.mark.slow
def test_simple_investigation(adk_agent, ensure_backends_running):
    """Test a simple investigation via ADK agent.

    This test validates the full flow:
    1. User query → ADK Agent
    2. ADK Agent → run_sre_investigation tool
    3. Tool → LangGraph backend
    4. LangGraph → Backend APIs
    5. Response propagates back
    """
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService

    # Create runner
    session_service = InMemorySessionService()
    runner = Runner(
        app_name="test-sre-agent",
        agent=adk_agent,
        session_service=session_service,
    )

    # Create session
    session = session_service.create_session(
        state={}, app_name="test-sre-agent", user_id="test-user"
    )

    # Send query
    query = "List pods in default namespace"
    response = runner.run(session_id=session.id, user_message=query)

    # Validate response
    assert response is not None
    # Should mention pods or provide investigation results
    assert any(
        keyword in response.lower()
        for keyword in ["pod", "default", "namespace", "investigation"]
    )


@pytest.mark.slow
def test_investigation_vs_cli_parity(ensure_backends_running):
    """Test that ADK path produces similar results to CLI path.

    This validates that both entry points use the same backend logic.
    """
    import asyncio

    from langchain_core.messages import HumanMessage

    # Test via ADK path
    from sre_agent.agent import root_agent
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService

    session_service = InMemorySessionService()
    runner = Runner(
        app_name="test-sre-agent",
        agent=root_agent,
        session_service=session_service,
    )
    session = session_service.create_session(
        state={}, app_name="test-sre-agent", user_id="test-user"
    )

    query = "Get pod count in production namespace"
    adk_response = runner.run(session_id=session.id, user_message=query)

    # Test via CLI path (LangGraph directly)
    from sre_agent.agent_state import AgentState
    from sre_agent.graph_builder import build_multi_agent_graph
    from sre_agent.agent import load_all_tools

    tools = list(load_all_tools().values())
    graph = build_multi_agent_graph(
        tools=tools, llm_provider="vertex-ai", force_delete_memory=False
    )

    initial_state: AgentState = {
        "messages": [HumanMessage(content=query)],
        "next": "supervisor",
        "agent_results": {},
        "current_query": query,
        "metadata": {},
        "requires_collaboration": False,
        "agents_invoked": [],
        "final_response": None,
        "auto_approve_plan": True,
        "user_id": "test-user",
        "session_id": "test-session",
    }

    loop = asyncio.new_event_loop()
    result = loop.run_until_complete(graph.ainvoke(initial_state))
    cli_response = result.get("final_response", "")

    # Both should mention pods or provide count
    assert any(keyword in adk_response.lower() for keyword in ["pod", "production"])
    assert any(keyword in cli_response.lower() for keyword in ["pod", "production"])

    # Responses should be similar (not exact, but related)
    # This is a weak assertion - manual review recommended
    assert len(adk_response) > 50  # Non-trivial response
    assert len(cli_response) > 50


def test_backend_error_handling(adk_agent):
    """Test that backend errors are gracefully handled."""
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService

    session_service = InMemorySessionService()
    runner = Runner(
        app_name="test-sre-agent",
        agent=adk_agent,
        session_service=session_service,
    )
    session = session_service.create_session(
        state={}, app_name="test-sre-agent", user_id="test-user"
    )

    # Query that should trigger an error (invalid namespace)
    query = "Get pods in namespace 'this-definitely-does-not-exist-12345'"

    response = runner.run(session_id=session.id, user_message=query)

    # Should return error message, not crash
    assert response is not None
    assert isinstance(response, str)
    # Error messages should be informative
    assert len(response) > 20
```

**Run Tests:**
```bash
# Ensure backends running
cd backend
python app.py &

# Run integration tests
cd /Users/conor.fehilly/Documents/repos/amazon-bedrock-agentcore-samples/02-use-cases/SRE-agent
pytest tests/integration/test_adk_web_integration.py -v

# Expected output:
# test_agent_discovery PASSED
# test_investigation_tool_exists PASSED
# test_simple_investigation PASSED (slow)
# test_investigation_vs_cli_parity PASSED (slow)
# test_backend_error_handling PASSED
```

---

**Task 4.3: Update CLAUDE.md**

File: `/Users/conor.fehilly/Documents/repos/amazon-bedrock-agentcore-samples/02-use-cases/SRE-agent/CLAUDE.md`

Add section:

```markdown
## ADK Web Integration (Development Tool)

### Overview

The SRE Agent supports two entry points:
- **Production CLI**: `uv run sre-agent` (LangGraph-based)
- **Development UI**: `adk web` (ADK-compatible wrapper)

Both paths use the same backend (LangGraph, backend APIs, memory system).

### Using ADK Web

```bash
# Start backend servers
cd backend && python app.py

# Start adk web (from parent directory)
cd /Users/conor.fehilly/Documents/repos/amazon-bedrock-agentcore-samples/02-use-cases
adk web

# Open browser to http://localhost:8000
# Select "sre_agent" from dropdown
```

### Files Related to ADK Web

- `sre_agent/agent.py` - ADK root agent definition (required by `adk web`)
- `sre_agent/agents/*_agent_adk.py` - Optional specialist agent wrappers
- `tests/integration/test_adk_web_integration.py` - Integration tests
- `docs/adk_web_usage.md` - Usage guide

### When to Use Each Interface

**Use ADK Web for:**
- Visual debugging during development
- Inspecting tool call traces
- Sharing execution examples with team

**Use CLI for:**
- Production investigations
- Automated scripts
- Saving reports to files

### Troubleshooting

**Agent not discovered:**
Ensure running `adk web` from parent directory (`02-use-cases/`), not from within `sre_agent/`.

**Backend connection errors:**
Verify backend servers are running on ports 8001-8004.

**State differences:**
ADK Web sessions don't persist across restarts and don't sync with CLI sessions.
```

---

**Task 4.4: Acceptance Testing Checklist**

Before marking implementation complete, validate:

**Functional Tests:**
- [ ] `adk web` command starts without errors
- [ ] "sre_agent" appears in agent dropdown
- [ ] Can submit query via chat interface
- [ ] Query reaches LangGraph backend
- [ ] Backend tool calls execute successfully
- [ ] Final response displays in chat
- [ ] Events tab shows tool call details
- [ ] Multiple queries in same session work correctly
- [ ] Backend errors are handled gracefully
- [ ] Timeout protection works (long-running queries)

**CLI Compatibility:**
- [ ] Production CLI still works (`uv run sre-agent --prompt "..."`)
- [ ] Both interfaces can run simultaneously
- [ ] No state pollution between CLI and ADK sessions
- [ ] Memory system handles concurrent access

**Documentation:**
- [ ] `docs/adk_web_usage.md` created
- [ ] `CLAUDE.md` updated with ADK section
- [ ] Integration tests passing
- [ ] README mentions dual-interface setup

**Performance:**
- [ ] ADK path adds <500ms overhead vs direct LangGraph
- [ ] Events tab loads in <2 seconds
- [ ] No memory leaks during extended sessions

---

## 3. Code Change Locations

### 3.1 New Files

| File | Purpose | LOC |
|------|---------|-----|
| `sre_agent/agent.py` | ADK root agent with LangGraph wrapper | ~250 |
| `sre_agent/agents/kubernetes_agent_adk.py` | Optional K8s agent wrapper | ~50 |
| `sre_agent/agents/logs_agent_adk.py` | Optional logs agent wrapper | ~50 |
| `sre_agent/agents/metrics_agent_adk.py` | Optional metrics agent wrapper | ~50 |
| `sre_agent/agents/runbooks_agent_adk.py` | Optional runbooks agent wrapper | ~50 |
| `tests/integration/test_adk_web_integration.py` | Integration tests | ~150 |
| `docs/adk_web_usage.md` | Usage documentation | N/A |

**Total New Code:** ~600 LOC

### 3.2 Modified Files

| File | Change | Impact |
|------|--------|--------|
| `sre_agent/.env` | Add GOOGLE_CLOUD_PROJECT, VERTEX_AI_LOCATION | Low |
| `CLAUDE.md` | Add ADK Web section | Low |
| `README.md` | Mention dual-interface setup | Low |
| `pyproject.toml` | Add `google-adk` dependency | Low |

**Total Modified Code:** ~50 LOC

### 3.3 No Changes Required

These files remain **unchanged**:
- ✅ `sre_agent/multi_agent_langgraph.py` (CLI entry point)
- ✅ `sre_agent/graph_builder.py` (LangGraph orchestration)
- ✅ `sre_agent/supervisor.py` (Supervisor agent)
- ✅ `sre_agent/agent_nodes.py` (Specialist agents)
- ✅ `gcp_gateway/adk_mcp_setup.py` (OpenAPI tool loading)
- ✅ Backend API servers
- ✅ OpenAPI specs

**Key Insight:** 95% of existing code untouched. Only adding new entry point.

---

## 4. Testing Strategy

### 4.1 Unit Tests

**Not Required.** The ADK wrapper is thin - integration tests suffice.

### 4.2 Integration Tests

**File:** `tests/integration/test_adk_web_integration.py` (see Task 4.2)

**Coverage:**
- Agent discovery
- Tool availability
- Simple investigation flow
- CLI vs ADK parity
- Error handling

**Run Frequency:**
- Before merging to main
- After any graph_builder.py changes
- Weekly regression tests

### 4.3 Manual Testing Scenarios

**Scenario 1: Basic Investigation**
```
Query: "Check pod status in production namespace"
Expected: Response lists pods with status
Validate: Events tab shows tool call to kubernetes backend
```

**Scenario 2: Multi-Agent Collaboration**
```
Query: "Why is payment-service slow? Check logs and metrics."
Expected: Response includes log analysis and metric data
Validate: Events tab shows multiple tool calls (logs + metrics)
```

**Scenario 3: Error Handling**
```
Query: "Get pods in namespace that-does-not-exist"
Expected: Graceful error message, not crash
Validate: Events tab shows tool call failure with error details
```

**Scenario 4: Long-Running Investigation**
```
Query: "Analyze all logs from the last 24 hours"
Expected: Timeout message or streaming response
Validate: No browser hang, clear timeout feedback
```

**Scenario 5: Concurrent Sessions**
```
Terminal 1: adk web (query: "Check pods")
Terminal 2: uv run sre-agent --prompt "Check logs"
Expected: Both complete successfully, no interference
```

### 4.4 Rollback Plan

If integration fails or causes issues:

**Rollback Steps:**
```bash
# Remove ADK files
rm sre_agent/agent.py
rm -rf sre_agent/agents/*_agent_adk.py
rm tests/integration/test_adk_web_integration.py

# Revert dependency
uv remove google-adk

# Revert documentation
git checkout CLAUDE.md README.md docs/

# Validate CLI still works
uv run sre-agent --prompt "Test query"
```

**Impact:** Zero. Production CLI is untouched.

---

## 5. Known Issues and Workarounds

### 5.1 Async/Sync Mismatch

**Issue:** LangGraph graph.ainvoke() is async, ADK tools are sync.

**Workaround (already implemented in agent.py):**
```python
# Wrap async call in sync context
loop = asyncio.new_event_loop()
result = loop.run_until_complete(graph.ainvoke(state))
loop.close()
```

**Risk:** Low. Standard pattern for sync/async bridging.

### 5.2 State Isolation

**Issue:** ADK sessions don't persist and can't load CLI conversation history.

**Workaround:** Document limitation. Users should use one interface per investigation.

**Future Enhancement:** Implement shared session storage (Redis, Firestore) that both interfaces can access.

### 5.3 Timeout Handling

**Issue:** Long investigations may timeout ADK web UI.

**Workaround:** Set reasonable timeout (60-120s) and surface clear error message.

**Code (in agent.py):**
```python
result = asyncio.wait_for(
    graph.ainvoke(state),
    timeout=120  # 2 minute timeout
)
```

### 5.4 Backend Dependency

**Issue:** Backends must be manually started before using `adk web`.

**Workaround:** Document requirement. Consider startup script.

**Enhancement (future):**
```bash
# start_dev_env.sh
cd backend && python app.py &
cd /Users/conor.fehilly/Documents/repos/amazon-bedrock-agentcore-samples/02-use-cases && adk web
```

### 5.5 Model Switching

**Issue:** ADK web uses model from GEMINI_MODEL env var. CLI can use --provider flag.

**Workaround:** Document that ADK path always uses Vertex AI. To test with Anthropic, use CLI.

---

## 6. Success Metrics

### 6.1 Implementation Success (Week 4)

- ✅ All acceptance tests passing
- ✅ Zero production CLI regressions
- ✅ ADK web successfully visualizes investigations
- ✅ Documentation complete and reviewed
- ✅ Team trained on dual-interface usage

### 6.2 Post-Deployment Metrics (Month 1)

**Developer Adoption:**
- Target: 50% of team uses `adk web` at least once/week
- Measure: Tracking usage logs (if implemented)

**Debugging Efficiency:**
- Target: 30% reduction in time-to-resolve-bug
- Measure: Compare JIRA resolution times before/after

**Bug Prevention:**
- Target: 20% fewer production incidents from misconfigured tools
- Measure: Incident reports mentioning tool configuration

### 6.3 Maintenance Burden (Ongoing)

**Code Maintenance:**
- Target: <2 hours/month maintaining ADK wrapper
- Measure: Time spent on ADK-related bug fixes

**Documentation Drift:**
- Target: Keep `docs/adk_web_usage.md` current with <1 week lag
- Measure: Review documentation during sprint retrospectives

---

## 7. Alternative Implementations (Not Chosen)

### 7.1 Full ADK Conversion

**What:** Replace LangGraph entirely with ADK Agent objects.

**Why Not Chosen:**
- 4-6 weeks effort vs 2-4 weeks
- Loses LangGraph checkpointing features
- Higher risk (complete rewrite)
- No clear business advantage

**When to Reconsider:**
If ADK Agent Engine deployment becomes strategic priority (native GCP agent runtime).

### 7.2 Langfuse Integration

**What:** Add Langfuse tracing to LangGraph without ADK.

**Why Not Chosen:**
- External service dependency
- Not Google-native
- Requires API keys and potential costs

**When to Reconsider:**
If team needs production observability (not just dev debugging) or if `adk web` integration fails.

### 7.3 Custom Dev UI

**What:** Build custom web UI on top of LangGraph.

**Why Not Chosen:**
- High effort (6-8 weeks)
- Maintenance burden
- Reinventing wheel

**When to Reconsider:**
Never. Use existing tools (ADK Web, Langfuse, LangSmith).

---

## 8. Post-Implementation Enhancements

### 8.1 Phase 5: Advanced Features (Optional, Future)

**Enhancement 1: Streaming Responses**
Currently, the ADK wrapper waits for full investigation completion. Future enhancement: stream intermediate results.

**Enhancement 2: Shared Session Storage**
Allow CLI and ADK sessions to sync via Redis or Firestore.

**Enhancement 3: Voice Interaction**
Leverage ADK's Gemini Live API support for voice queries.

**Enhancement 4: Custom Metrics Dashboard**
Export ADK traces to BigQuery for analytics.

### 8.2 Monitoring Production Usage

**What to Track:**
- Number of ADK web sessions/week
- Average investigation duration via ADK vs CLI
- Tool call failure rates
- User feedback on visualization usefulness

**How:**
- Add analytics to `agent.py` (optional)
- Survey team quarterly
- Review Jira tickets for debugging efficiency

---

## 9. Conclusion

This implementation plan provides a **low-risk, incremental path** to integrate `adk web` with our existing LangGraph-based SRE Agent system.

**Key Takeaways:**
- ✅ Dual-interface preserves production stability
- ✅ Only ~600 LOC new code required
- ✅ 95% of existing system untouched
- ✅ 2-4 week timeline is realistic
- ✅ Clear rollback path if needed

**Next Step:**
Review this plan with team, get approval, and begin Phase 1 (Week 1 implementation).

**Questions? See:**
- [02_ADK_WEB_SUMMARY.md](02_ADK_WEB_SUMMARY.md) for decision rationale
- [03_ADK_WEB_ANALYSIS.md](03_ADK_WEB_ANALYSIS.md) for technical deep-dive
