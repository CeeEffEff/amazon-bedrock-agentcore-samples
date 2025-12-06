# ADK MCP Integration - Quick Start Guide

Get started with the Google ADK MCP integration for SRE Agent in 5 minutes.

---

## Prerequisites

- Python 3.12+
- GCP project with Vertex AI API enabled
- Backend servers running (or plan to run them)
- Service account with Vertex AI permissions

---

## 1. Install Dependencies

```bash
# Using uv (recommended)
uv pip install google-adk tenacity

# Or using pip
pip install google-adk tenacity
```

---

## 2. Configure Environment

Create `.env` file or set environment variables:

```bash
# Required
export GOOGLE_CLOUD_PROJECT="your-gcp-project-id"
export SRE_BACKEND_API_KEY="your-backend-api-key"

# Optional
export GCP_LOCATION="us-central1"
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/service-account.json"
export MODEL_NAME="gemini-2.5-flash"
```

---

## 3. Create Configuration (Optional)

Copy the example config:

```bash
cp gcp_gateway/config.yaml.example gcp_gateway/config.yaml
```

Edit as needed for your environment.

---

## 4. Basic Usage

### Initialize Manager

```python
from gcp_gateway.adk_mcp_setup import create_sre_manager

# Create manager (uses environment variables)
manager = create_sre_manager()
```

### Load Backend Tools

```python
from gcp_gateway.adk_mcp_setup import load_all_backend_tools

# Load all backend toolsets
toolsets = load_all_backend_tools(manager)

# Or load single backend
k8s_toolset = manager.load_backend_tools(
    backend_name="kubernetes",
    base_url="http://localhost:8001",
    openapi_spec_path="backend/openapi_specs/k8s_api.yaml.template"
)
```

### Create Agent

```python
# Create Kubernetes specialist agent
k8s_agent = manager.create_agent(
    agent_type="k8s_agent",
    instruction="You are a Kubernetes specialist. Diagnose pod failures.",
    tools=[toolsets["kubernetes"]]
)
```

### Run Investigation (Async)

```python
import asyncio
from google.genai import types

async def investigate():
    # Create session
    session_id = manager.create_session(user_id="user-123")

    # Create runner
    runner = manager.get_runner(agent=k8s_agent)

    # Create query
    content = types.Content(
        role="user",
        parts=[types.Part(text="What pods are failing in production?")]
    )

    # Run investigation
    async for event in runner.run_async(
        session_id=session_id,
        user_id="user-123",
        new_message=content
    ):
        if event.content and event.content.parts[0].text:
            print(f"[{event.author}]: {event.content.parts[0].text}")

# Run
asyncio.run(investigate())
```

---

## 5. Complete Example

```python
#!/usr/bin/env python3
"""Complete SRE Agent example with ADK"""

import asyncio
import os
from gcp_gateway.adk_mcp_setup import (
    create_sre_manager,
    load_all_backend_tools,
)
from google.genai import types

async def main():
    # 1. Initialize
    manager = create_sre_manager()

    # 2. Load all backend tools
    toolsets = load_all_backend_tools(manager)

    # 3. Create specialist agents
    k8s_agent = manager.create_agent(
        agent_type="k8s_agent",
        instruction="You are a Kubernetes specialist.",
        tools=[toolsets["kubernetes"]]
    )

    logs_agent = manager.create_agent(
        agent_type="logs_agent",
        instruction="You are a Logs specialist.",
        tools=[toolsets["logs"]]
    )

    # 4. Create session
    session_id = manager.create_session(user_id="demo-user")

    # 5. Run investigation
    runner = manager.get_runner(agent=k8s_agent)

    query = "Why is the web-service having high latency?"
    content = types.Content(
        role="user",
        parts=[types.Part(text=query)]
    )

    print(f"\n🔍 Investigating: {query}")
    print("=" * 80)

    async for event in runner.run_async(
        session_id=session_id,
        user_id="demo-user",
        new_message=content
    ):
        if event.content and event.content.parts[0].text:
            text = event.content.parts[0].text
            print(f"\n[{event.author}]: {text}")

if __name__ == "__main__":
    asyncio.run(main())
```

Save as `demo_adk.py` and run:

```bash
python demo_adk.py
```

---

## 6. Test Your Setup

Run the test suite:

```bash
python gcp_gateway/test_adk_mcp_setup.py
```

Expected output:
```
Results: 8/8 tests passed
🎉 All tests passed!
```

---

## 7. Common Issues

### Issue: "google-adk not installed"

**Solution:**
```bash
uv pip install google-adk
```

### Issue: "project_id not provided"

**Solution:**
```bash
export GOOGLE_CLOUD_PROJECT="your-project-id"
```

### Issue: "OpenAPI spec not found"

**Solution:**
Check that you're running from project root:
```bash
cd /path/to/SRE-agent
python gcp_gateway/test_adk_mcp_setup.py
```

### Issue: "Backend server not responding"

**Solution:**
Start the backend servers:
```bash
# In separate terminals
python backend/servers/k8s_server.py
python backend/servers/logs_server.py
python backend/servers/metrics_server.py
python backend/servers/runbooks_server.py
```

---

## 8. Next Steps

### For Development
1. Create agent implementations (Task 9)
2. Build coordinator agent
3. Implement CLI interface
4. Add integration tests

### For Production
1. Enable Cloud Logging
2. Configure persistent sessions
3. Set up monitoring
4. Deploy to GKE/Cloud Run

---

## API Reference

### create_sre_manager()

```python
def create_sre_manager(
    project_id: Optional[str] = None,
    location: str = "us-central1",
    config_path: Optional[str] = None,
) -> ADKMCPManager
```

Creates manager with defaults from environment.

### load_all_backend_tools()

```python
def load_all_backend_tools(
    manager: ADKMCPManager,
    specs_dir: str = "backend/openapi_specs",
    domain: str = "localhost",
) -> Dict[str, OpenAPIToolset]
```

Loads toolsets for all 4 backends.

### ADKMCPManager.load_backend_tools()

```python
def load_backend_tools(
    self,
    backend_name: str,
    base_url: str,
    openapi_spec_path: str,
    api_key: Optional[str] = None,
    domain: str = "localhost",
) -> OpenAPIToolset
```

Loads tools from a single backend.

### ADKMCPManager.create_agent()

```python
def create_agent(
    self,
    agent_type: str,
    model: str = "gemini-2.5-flash",
    instruction: Optional[str] = None,
    tools: Optional[List[OpenAPIToolset]] = None,
) -> Agent
```

Creates an ADK agent with tools.

### ADKMCPManager.create_session()

```python
def create_session(
    self,
    user_id: str,
    app_name: str = "sre-agent-gcp"
) -> str
```

Creates a new session, returns session ID.

### ADKMCPManager.get_runner()

```python
def get_runner(
    self,
    agent: Agent,
    app_name: str = "sre-agent-gcp"
) -> Runner
```

Creates a Runner for the agent.

---

## Configuration Reference

### Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `GOOGLE_CLOUD_PROJECT` | Yes | - | GCP project ID |
| `SRE_BACKEND_API_KEY` | Yes | - | Backend API key |
| `GCP_LOCATION` | No | us-central1 | GCP region |
| `GOOGLE_APPLICATION_CREDENTIALS` | No | - | Service account JSON |
| `MODEL_NAME` | No | gemini-2.5-flash | Model to use |
| `LOG_LEVEL` | No | INFO | Logging level |

### Backend URLs (Optional)

| Variable | Default | Description |
|----------|---------|-------------|
| `K8S_BACKEND_URL` | http://localhost:8001 | Kubernetes API |
| `LOGS_BACKEND_URL` | http://localhost:8002 | Logs API |
| `METRICS_BACKEND_URL` | http://localhost:8003 | Metrics API |
| `RUNBOOKS_BACKEND_URL` | http://localhost:8004 | Runbooks API |

---

## Architecture Overview

```
Your Application
       ↓
ADKMCPManager
       ↓
OpenAPIToolset (per backend)
       ↓
Agent (with tools)
       ↓
Runner (executes queries)
       ↓
Backend REST APIs
```

**Key Points:**
- No gateway infrastructure needed
- Direct REST API calls
- OpenAPI specs consumed directly
- Circuit breaker per backend
- Automatic retry on failures

---

## Support

### Documentation
- [IMPLEMENTATION_SUMMARY.md](IMPLEMENTATION_SUMMARY.md) - Complete implementation details
- [ADK_API_PATTERNS.md](ADK_API_PATTERNS.md) - ADK API patterns and examples
- [TASK_8_UPDATED_PLAN.md](TASK_8_UPDATED_PLAN.md) - Original implementation plan

### Testing
- Run tests: `python gcp_gateway/test_adk_mcp_setup.py`
- Check imports: `python -c "from gcp_gateway.adk_mcp_setup import ADKMCPManager"`

### Issues
If you encounter issues:
1. Check environment variables are set
2. Verify ADK is installed
3. Check backend servers are running
4. Review test output for specific errors

---

**Last Updated:** November 1, 2025
**Version:** 1.0
**Status:** Production Ready
