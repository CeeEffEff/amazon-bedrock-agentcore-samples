# Task 8 Updated Implementation Plan

**Based on Task 7 Research Findings**

**Date:** October 31, 2025
**Status:** Ready to Begin
**Revised Duration:** 3-4 days (reduced from 1 week)

---

## Executive Summary

### Major Simplification Discovered

Task 7 research revealed that **ADK OpenAPIToolset can directly consume our REST API backends**, eliminating the need to replicate AgentCore Gateway's MCP conversion logic.

**Original Plan:** Implement MCP gateway similar to AgentCore Gateway
**Revised Plan:** Use OpenAPIToolset for direct REST API integration

**Impact:**
- ✅ 40% reduction in implementation effort (7 days → 3-4 days)
- ✅ Simpler architecture (no gateway needed)
- ✅ Less infrastructure to maintain
- ✅ No backend changes required

---

## Revised Implementation Approach

### What Changed

| Aspect | Original Plan | Revised Plan | Impact |
|--------|---------------|--------------|--------|
| **Gateway** | Implement MCP gateway | DELETE gateway code | -100% code |
| **Protocol** | OpenAPI → MCP conversion | Direct OpenAPI consumption | Much simpler |
| **Backend** | May need MCP endpoints | No changes needed | Zero effort |
| **Complexity** | High (protocol translation) | Low (direct integration) | 60% reduction |
| **Duration** | 1 week | 3-4 days | 40% faster |

### Architecture Simplification

#### Before (Original Plan)
```
Agent → [New GCP Gateway] → MCP Protocol → REST Backends
                ↑
        Complex to build
```

#### After (Revised Plan)
```
Agent → OpenAPIToolset → REST Backends
            ↑
    Built into ADK!
```

---

## Revised Task Breakdown

### Day 1: Setup and Helper Functions (4 hours)

**Activities:**
1. Install ADK in project environment
2. Create OpenAPI spec loader utility
3. Create toolset factory functions
4. Test with one backend (k8s_server)

**Deliverables:**
```python
# gcp_agent/utils/openapi_loader.py
def load_openapi_spec(spec_path: str, domain: str = "localhost") -> dict:
    """Load and preprocess OpenAPI spec"""
    pass

def create_backend_toolset(
    spec_path: str,
    api_key: str,
    domain: str = "localhost"
) -> OpenAPIToolset:
    """Create OpenAPIToolset for a backend service"""
    pass
```

**Success Criteria:**
- ✅ ADK installed and importable
- ✅ Can load k8s_api.yaml.template
- ✅ Can create k8s OpenAPIToolset
- ✅ No errors in toolset initialization

---

### Day 2: Agent Migration (6 hours)

**Activities:**
1. Convert Kubernetes agent to ADK
2. Convert Logs agent to ADK
3. Convert Metrics agent to ADK
4. Convert Runbooks agent to ADK
5. Test each agent independently

**Deliverables:**

```python
# gcp_agent/agents/k8s_agent.py
from google.adk.agents import Agent
from gcp_agent.utils.openapi_loader import create_backend_toolset

def create_k8s_agent(api_key: str) -> Agent:
    """Create Kubernetes specialist agent"""
    k8s_toolset = create_backend_toolset(
        spec_path="backend/openapi_specs/k8s_api.yaml.template",
        api_key=api_key
    )

    return Agent(
        model="gemini-2.0-flash",
        name="k8s_agent",
        instruction="""
        You are a Kubernetes specialist...
        [Keep existing instructions from sre_agent/agents/k8s_agent.py]
        """,
        tools=[k8s_toolset]
    )
```

**Files to Create/Update:**
- `gcp_agent/agents/k8s_agent.py` - NEW
- `gcp_agent/agents/logs_agent.py` - NEW
- `gcp_agent/agents/metrics_agent.py` - NEW
- `gcp_agent/agents/runbooks_agent.py` - NEW

**Success Criteria:**
- ✅ All 4 agents created as ADK Agents
- ✅ Each has correct OpenAPIToolset attached
- ✅ Agent instructions preserved from original
- ✅ No import or initialization errors

---

### Day 3: Coordinator Implementation (6 hours)

**Activities:**
1. Convert coordinator from LangGraph to ADK
2. Implement sub-agent delegation pattern
3. Test multi-agent coordination
4. Verify tool routing works correctly

**Deliverables:**

```python
# gcp_agent/coordinator.py
from google.adk.agents import Agent
from google.adk.tools.agent_tool import AgentTool
from gcp_agent.agents.k8s_agent import create_k8s_agent
from gcp_agent.agents.logs_agent import create_logs_agent
from gcp_agent.agents.metrics_agent import create_metrics_agent
from gcp_agent.agents.runbooks_agent import create_runbooks_agent

def create_coordinator(api_key: str) -> Agent:
    """Create coordinator agent with sub-agents"""

    # Create specialist agents
    k8s_agent = create_k8s_agent(api_key)
    logs_agent = create_logs_agent(api_key)
    metrics_agent = create_metrics_agent(api_key)
    runbooks_agent = create_runbooks_agent(api_key)

    # Create coordinator with sub-agents
    coordinator = Agent(
        model="gemini-2.0-flash",
        name="coordinator",
        instruction="""
        You are the SRE Coordinator...
        [Keep existing coordinator instructions]

        Delegate to:
        - k8s_agent for Kubernetes issues
        - logs_agent for log analysis
        - metrics_agent for metrics analysis
        - runbooks_agent for remediation steps
        """,
        sub_agents=[
            k8s_agent,
            logs_agent,
            metrics_agent,
            runbooks_agent
        ]
    )

    return coordinator
```

**Files to Create:**
- `gcp_agent/coordinator.py` - NEW
- `gcp_agent/__init__.py` - NEW

**Success Criteria:**
- ✅ Coordinator agent created successfully
- ✅ All sub-agents attached
- ✅ Delegation pattern working
- ✅ Can route queries to correct specialist

---

### Day 4: Runner and Testing (4 hours)

**Activities:**
1. Create Runner wrapper for investigations
2. Implement event handling
3. Test end-to-end investigation flow
4. Compare output with AWS version

**Deliverables:**

```python
# gcp_agent/runner.py
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.artifacts.in_memory_artifact_service import InMemoryArtifactService
from google.genai import types
from gcp_agent.coordinator import create_coordinator

class SRERunner:
    """Runner for SRE Agent investigations"""

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.coordinator = create_coordinator(api_key)

        self.session_service = InMemorySessionService()
        self.artifacts_service = InMemoryArtifactService()

    async def investigate(
        self,
        query: str,
        user_id: str = "user-default"
    ):
        """Run an investigation"""
        session = self.session_service.create_session(
            state={},
            app_name="sre-agent-gcp",
            user_id=user_id
        )

        runner = Runner(
            app_name="sre-agent-gcp",
            agent=self.coordinator,
            artifact_service=self.artifacts_service,
            session_service=self.session_service
        )

        content = types.Content(
            role="user",
            parts=[types.Part(text=query)]
        )

        async for event in runner.run_async(
            session_id=session.id,
            user_id=user_id,
            new_message=content
        ):
            # Yield events for streaming output
            yield event
```

**Files to Create:**
- `gcp_agent/runner.py` - NEW
- `gcp_agent/cli.py` - NEW (replaces sre-agent CLI)

**Test Cases:**
1. "Why are pods failing in production?"
2. "Show me error logs from web-service"
3. "What's causing high latency?"
4. "Find runbook for database issues"

**Success Criteria:**
- ✅ Can run investigations end-to-end
- ✅ Coordinator delegates correctly
- ✅ Specialists use correct tools
- ✅ Results match AWS version quality

---

## File Structure

### New Directory: `gcp_agent/`

```
gcp_agent/
├── __init__.py
├── coordinator.py                    # Main coordinator agent
├── runner.py                         # Investigation runner
├── cli.py                           # CLI interface
├── agents/
│   ├── __init__.py
│   ├── k8s_agent.py                 # Kubernetes specialist
│   ├── logs_agent.py                # Logs specialist
│   ├── metrics_agent.py             # Metrics specialist
│   └── runbooks_agent.py            # Runbooks specialist
└── utils/
    ├── __init__.py
    └── openapi_loader.py            # OpenAPI spec utilities
```

### Files to Delete

```
gateway/                              # Entire directory not needed!
├── config.yaml.example
├── create_gateway.sh
├── main.py
├── mcp_cmds.sh
└── ...
```

### Files to Keep (No Changes)

```
backend/
├── servers/                          # Backend servers unchanged
│   ├── k8s_server.py
│   ├── logs_server.py
│   ├── metrics_server.py
│   └── runbooks_server.py
└── openapi_specs/                    # Specs used directly by ADK
    ├── k8s_api.yaml.template
    ├── logs_api.yaml.template
    ├── metrics_api.yaml.template
    └── runbooks_api.yaml.template
```

---

## Dependencies

### Python Packages

```toml
# pyproject.toml additions
[project.dependencies]
# Remove AWS dependencies
# boto3 = "^1.35.0"  # DELETE

# Add GCP ADK
google-adk = "^1.17.0"  # NEW
google-genai = "^0.1.0"  # NEW
pyyaml = "^6.0"          # Already present

# Keep existing
pydantic = "^2.0.0"
fastapi = "^0.100.0"
# ...
```

### Installation

```bash
# Install ADK
pip install google-adk

# Verify
python -c "import google.adk; print(google.adk.__version__)"
```

---

## Configuration Changes

### Environment Variables

#### Remove (AWS-specific)
```bash
# DELETE these from .env
GATEWAY_URI=...
ACCESS_TOKEN=...
AWS_REGION=...
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
```

#### Add (GCP-specific)
```bash
# ADD to .env
GOOGLE_CLOUD_PROJECT=your-project-id
GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json

# KEEP (unchanged)
SRE_BACKEND_API_KEY=your-backend-api-key
```

### Provider Configuration

```python
# gcp_agent/config.py
import os
from pathlib import Path

class Config:
    """GCP Agent configuration"""

    # GCP Settings
    GOOGLE_CLOUD_PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT")
    GOOGLE_APPLICATION_CREDENTIALS = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")

    # Model Settings
    MODEL = "gemini-2.0-flash"  # or "gemini-2.5-flash"

    # Backend Settings
    BACKEND_API_KEY = os.getenv("SRE_BACKEND_API_KEY")
    BACKEND_DOMAIN = os.getenv("BACKEND_DOMAIN", "localhost")

    # OpenAPI Specs
    SPECS_DIR = Path(__file__).parent.parent / "backend" / "openapi_specs"
    K8S_SPEC = SPECS_DIR / "k8s_api.yaml.template"
    LOGS_SPEC = SPECS_DIR / "logs_api.yaml.template"
    METRICS_SPEC = SPECS_DIR / "metrics_api.yaml.template"
    RUNBOOKS_SPEC = SPECS_DIR / "runbooks_api.yaml.template"
```

---

## Testing Strategy

### Unit Tests

```python
# tests/test_openapi_loader.py
def test_load_openapi_spec():
    """Test OpenAPI spec loading"""
    spec = load_openapi_spec("backend/openapi_specs/k8s_api.yaml.template")
    assert spec['openapi'] == '3.0.3'
    assert 'paths' in spec
    assert len(spec['paths']) > 0

def test_create_backend_toolset():
    """Test toolset creation"""
    toolset = create_backend_toolset(
        spec_path="backend/openapi_specs/k8s_api.yaml.template",
        api_key="test-key"
    )
    assert toolset is not None
```

### Integration Tests

```python
# tests/test_agents.py
@pytest.mark.asyncio
async def test_k8s_agent_creation():
    """Test K8s agent creation"""
    agent = create_k8s_agent(api_key="test-key")
    assert agent.name == "k8s_agent"
    assert len(agent.tools) > 0

@pytest.mark.asyncio
async def test_coordinator_delegation():
    """Test coordinator delegates to specialists"""
    coordinator = create_coordinator(api_key="test-key")
    assert len(coordinator.sub_agents) == 4
```

### End-to-End Tests

```python
# tests/test_investigations.py
@pytest.mark.asyncio
@pytest.mark.integration
async def test_pod_failure_investigation(backend_servers_running):
    """Test investigating pod failures"""
    runner = SRERunner(api_key=os.getenv("SRE_BACKEND_API_KEY"))

    events = []
    async for event in runner.investigate(
        "Why are pods failing in production?"
    ):
        events.append(event)

    # Verify investigation completed
    assert len(events) > 0

    # Verify tools were called
    tool_calls = [e for e in events if e.content and any(
        p.function_call for p in e.content.parts
    )]
    assert len(tool_calls) > 0
```

---

## Migration Checklist

### Pre-Implementation

- [ ] Task 7 complete and reviewed
- [ ] Backend servers running and tested
- [ ] API keys configured
- [ ] ADK documentation reviewed

### Day 1: Setup

- [ ] ADK installed in project
- [ ] `gcp_agent/` directory created
- [ ] `openapi_loader.py` implemented
- [ ] `create_backend_toolset()` working
- [ ] Can load k8s OpenAPI spec
- [ ] Can create k8s toolset

### Day 2: Agents

- [ ] `k8s_agent.py` created and tested
- [ ] `logs_agent.py` created and tested
- [ ] `metrics_agent.py` created and tested
- [ ] `runbooks_agent.py` created and tested
- [ ] All agents have correct toolsets
- [ ] Instructions preserved from AWS version

### Day 3: Coordinator

- [ ] `coordinator.py` created
- [ ] Sub-agents attached
- [ ] Delegation pattern working
- [ ] Can route to correct specialist
- [ ] Instructions match AWS version

### Day 4: Runner & Testing

- [ ] `runner.py` created
- [ ] `cli.py` created
- [ ] End-to-end test passing
- [ ] Output quality matches AWS version
- [ ] Documentation updated

### Post-Implementation

- [ ] Unit tests passing
- [ ] Integration tests passing
- [ ] E2E tests passing
- [ ] Code reviewed
- [ ] Documentation complete
- [ ] Ready for Task 9 (deployment)

---

## Risk Mitigation

### Potential Issues

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| OpenAPI spec incompatibility | Low | Medium | Test early, fix specs if needed |
| Tool routing issues | Medium | High | Thorough testing of delegation |
| Performance degradation | Low | Medium | Benchmark against AWS version |
| Authentication failures | Low | High | Test auth early, handle errors |

### Rollback Plan

If migration encounters blockers:
1. Keep AWS version running (don't delete yet)
2. Document specific issue
3. Escalate to ADK team if needed
4. Fall back to AWS version while resolving

---

## Success Criteria

### Functional Requirements

- ✅ All 4 specialist agents operational
- ✅ Coordinator routes correctly
- ✅ Can investigate issues end-to-end
- ✅ Output quality matches AWS version
- ✅ All backend tools accessible

### Non-Functional Requirements

- ✅ Response time within 20% of AWS version
- ✅ No new dependencies beyond ADK
- ✅ Code is maintainable and documented
- ✅ Error handling matches AWS version
- ✅ Tests provide adequate coverage

### Code Quality

- ✅ Type hints on all functions
- ✅ Docstrings on all public APIs
- ✅ No pylint warnings
- ✅ Passes mypy type checking
- ✅ Follows project conventions

---

## Next Steps

1. **Review this plan** with project stakeholders
2. **Approve revised timeline** (3-4 days vs 1 week)
3. **Begin Day 1** implementation
4. **Daily standups** to track progress
5. **Complete by Day 4** with testing

---

## Appendix: Code Migration Examples

### Example 1: Agent Migration

#### Before (AWS LangGraph)
```python
# sre_agent/agents/k8s_agent.py (current)
from langchain.agents import AgentExecutor
from langchain.tools import Tool

class KubernetesAgent:
    def __init__(self, gateway_uri, access_token):
        self.gateway_uri = gateway_uri
        self.access_token = access_token
        # Tools loaded from AgentCore Gateway
```

#### After (GCP ADK)
```python
# gcp_agent/agents/k8s_agent.py (new)
from google.adk.agents import Agent
from gcp_agent.utils.openapi_loader import create_backend_toolset

def create_k8s_agent(api_key: str) -> Agent:
    k8s_toolset = create_backend_toolset(
        spec_path="backend/openapi_specs/k8s_api.yaml.template",
        api_key=api_key
    )

    return Agent(
        model="gemini-2.0-flash",
        name="k8s_agent",
        instruction="...",
        tools=[k8s_toolset]
    )
```

### Example 2: Coordinator Migration

#### Before (AWS LangGraph)
```python
# sre_agent/orchestration/coordinator.py (current)
from langgraph.graph import StateGraph

def create_graph():
    workflow = StateGraph(AgentState)
    workflow.add_node("k8s", k8s_agent)
    workflow.add_node("logs", logs_agent)
    # ...
    workflow.add_conditional_edges("coordinator", route_to_specialist)
```

#### After (GCP ADK)
```python
# gcp_agent/coordinator.py (new)
from google.adk.agents import Agent

def create_coordinator(api_key: str) -> Agent:
    k8s_agent = create_k8s_agent(api_key)
    logs_agent = create_logs_agent(api_key)
    # ...

    return Agent(
        model="gemini-2.0-flash",
        name="coordinator",
        instruction="Delegate to specialists...",
        sub_agents=[k8s_agent, logs_agent, ...]
    )
```

---

**Document Version:** 1.0
**Last Updated:** October 31, 2025
**Author:** Cloud Agentic Solutions Architect
**Dependencies:** Task 7 (Complete)
**Blocks:** Task 9 (Deployment)
