# ADK Web - Technical Analysis

**Research Date:** November 4, 2025
**Focus:** Architecture, capabilities, integration patterns

## 1. What is `adk web`?

### 1.1 Core Purpose

**ADK Web** (Agent Development Kit Web) is Google's built-in browser-based development UI for testing, debugging, and visualizing AI agents built with the Agent Development Kit framework.

**Official Description:**
> "Agent Development Kit Web (adk web) is the built-in developer UI that is integrated with Agent Development Kit for easier agent development and debugging."
>
> — Source: https://github.com/google/adk-web

### 1.2 Key Capabilities

| Feature | Description | Use Case |
|---------|-------------|----------|
| **Chat Interface** | Browser-based conversational UI | Test agent responses interactively |
| **Agent Selection** | Dropdown to switch between agents | Multi-agent project development |
| **Events Tab** | Timeline of function calls, model responses | Debug execution flow |
| **Trace View** | Latency breakdown per operation | Identify performance bottlenecks |
| **Tool Inspection** | View tool calls with parameters | Validate tool invocation logic |
| **Response Viewer** | Display model outputs | Verify response quality |
| **Voice Interaction** | Microphone-enabled chat (Gemini Live API) | Hands-free testing |

### 1.3 What ADK Web Is NOT

**❌ Not a production monitoring service:**
- Runs locally on `localhost:8000` (or custom port)
- No built-in metrics aggregation
- No alerting or anomaly detection

**❌ Not a deployment platform:**
- Cannot deploy agents to cloud environments
- No orchestration of distributed agents
- Strictly a development tool

**❌ Not an APM tool:**
- Limited historical data retention (in-memory)
- No distributed tracing across services
- No log aggregation from production

**❌ Not a standalone application:**
- Requires ADK-compatible agent structure
- Cannot visualize arbitrary Python programs
- Tightly coupled to ADK Agent SDK

### 1.4 Architecture Components

```
┌─────────────────────────────────────────────────────────────┐
│                      Browser (localhost:4200)                │
│  ┌──────────────────────────────────────────────────────┐   │
│  │         ADK Web UI (Angular Frontend)                 │   │
│  │  • Agent Selector Dropdown                            │   │
│  │  • Chat Interface                                     │   │
│  │  • Events Tab (Tool Calls, Model Responses)           │   │
│  │  • Trace View (Latency Breakdown)                     │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
                              ↓ HTTP
┌─────────────────────────────────────────────────────────────┐
│              ADK API Server (localhost:8000)                 │
│  ┌──────────────────────────────────────────────────────┐   │
│  │         Python Backend (FastAPI/Flask)                │   │
│  │  • Agent Discovery                                    │   │
│  │  • Session Management                                 │   │
│  │  • Tool Execution Proxy                               │   │
│  │  • Event Streaming                                    │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    Your Agent Code                           │
│  ┌──────────────────────────────────────────────────────┐   │
│  │         agent.py (Required)                           │   │
│  │                                                        │   │
│  │  root_agent = Agent(                                  │   │
│  │      model="gemini-2.0-flash",                        │   │
│  │      name="sre_agent",                                │   │
│  │      tools=[...]                                      │   │
│  │  )                                                     │   │
│  └──────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

### 1.5 Technology Stack

**Frontend:**
- Angular framework
- TypeScript (79.6%)
- HTML (9.9%)
- SCSS (9.7%)

**Backend:**
- Python ADK SDK
- FastAPI or custom server
- In-memory session management

**Communication:**
- HTTP/REST between UI and API server
- Server-Sent Events (SSE) for real-time updates

## 2. Integration Requirements

### 2.1 File Structure Requirements

**Minimum Required Structure:**
```
project_root/
└── my_agent/
    ├── __init__.py           # Optional but recommended
    ├── agent.py              # REQUIRED - contains root_agent
    └── .env                  # API keys, project IDs
```

**For Multi-Agent Projects:**
```
project_root/
├── kubernetes_agent/
│   ├── __init__.py
│   ├── agent.py
│   └── .env
├── logs_agent/
│   ├── __init__.py
│   ├── agent.py
│   └── .env
├── metrics_agent/
│   ├── __init__.py
│   ├── agent.py
│   └── .env
└── runbooks_agent/
    ├── __init__.py
    ├── agent.py
    └── .env
```

**Current SRE Agent Structure (Incompatible):**
```
sre_agent/
├── __init__.py
├── multi_agent_langgraph.py      # Entry point (not agent.py)
├── graph_builder.py                # LangGraph StateGraph
├── supervisor.py                   # Supervisor logic
├── agent_nodes.py                  # Agent functions
└── config/
    └── agent_config.yaml
```

### 2.2 Required Code Patterns

#### 2.2.1 The `root_agent` Variable

**ADK Web Discovery Mechanism:**
`adk web` scans subdirectories for `agent.py` files and looks for a module-level variable named `root_agent`.

**Minimum Valid Example:**
```python
# agent.py
from google.adk.agents import Agent

root_agent = Agent(
    model="gemini-2.0-flash",
    name="my_agent",
    instruction="You are a helpful assistant."
)
```

**With Tools Example:**
```python
# agent.py
from google.adk.agents import Agent
from google.adk.tools.openapi_tool.openapi_spec_parser.openapi_toolset import (
    OpenAPIToolset,
)

# Load tools (e.g., OpenAPI backend)
k8s_toolset = OpenAPIToolset(
    spec_dict={...},  # OpenAPI spec
    auth_scheme="apiKey",
    auth_credential="your-api-key"
)

root_agent = Agent(
    model="gemini-2.0-flash",
    name="kubernetes_agent",
    instruction="You are a Kubernetes infrastructure specialist.",
    tools=[k8s_toolset]
)
```

#### 2.2.2 Package-Level Agent Loading

**Alternative to `agent.py`:**
If you prefer a different file name, you can export `root_agent` from `__init__.py`:

```python
# my_agent/__init__.py
from .my_custom_file import my_agent as root_agent

__all__ = ["root_agent"]
```

**Note:** This pattern is less common and may cause discovery issues. Stick with `agent.py` for reliability.

### 2.3 LangGraph Incompatibility Details

#### 2.3.1 What ADK Web Expects

```python
# ADK Web expects this pattern:
from google.adk.agents import Agent

root_agent = Agent(...)  # Single Agent object
```

#### 2.3.2 What Our SRE Agent Has

```python
# sre_agent/graph_builder.py
from langgraph.graph import StateGraph

def build_multi_agent_graph(tools, llm_provider, **kwargs):
    workflow = StateGraph(AgentState)

    # Create nodes
    workflow.add_node("supervisor", supervisor.route)
    workflow.add_node("kubernetes_agent", kubernetes_agent)
    workflow.add_node("logs_agent", logs_agent)

    # Define edges
    workflow.add_edge("supervisor", "kubernetes_agent")

    # Compile graph
    return workflow.compile()
```

**Key Differences:**

| Aspect | ADK Pattern | LangGraph Pattern | Compatible? |
|--------|------------|-------------------|-------------|
| **Entry Point** | `root_agent` variable | `build_multi_agent_graph()` function | ❌ No |
| **Agent Type** | `Agent` object | StateGraph compiled graph | ❌ No |
| **Orchestration** | Agent-to-agent delegation | Conditional edges in graph | ⚠️ Different paradigm |
| **State Management** | ADK session state | LangGraph `AgentState` TypedDict | ⚠️ Different APIs |
| **Tool Format** | ADK tools (Function, OpenAPI, MCP) | LangChain `BaseTool` | ✅ Compatible (with adapters) |

### 2.4 Configuration Requirements

#### 2.4.1 Environment Variables

**Required for ADK:**
```bash
# .env file
GOOGLE_CLOUD_PROJECT=your-project-id
VERTEX_AI_LOCATION=us-central1
```

**Optional but Recommended:**
```bash
# API Keys (if using external services)
SRE_BACKEND_API_KEY=your-backend-key

# Model Configuration
GEMINI_MODEL=gemini-2.0-flash
```

#### 2.4.2 Command Execution

**Standard Invocation:**
```bash
# Run from parent directory containing agent folders
cd /path/to/project_root
adk web
```

**Access UI:**
- Open browser to `http://localhost:8000`
- Select agent from dropdown
- Start chatting

**Troubleshooting Commands:**
```bash
# If you get subprocess transport errors
adk web --no-reload

# Specify custom port
adk web --port 8080

# Enable debug logging
DEBUG=true adk web
```

## 3. Running and Observing Agents

### 3.1 Can `adk web` Display CLI Invocations?

**Short Answer:** Not directly, but yes with a wrapper.

**Current CLI Flow:**
```bash
uv run sre-agent --prompt "Check pod status in production"
```
This invokes `multi_agent_langgraph.py` → `graph_builder.py` → LangGraph execution.

**What `adk web` Sees:**
`adk web` only discovers agents matching the `root_agent` pattern in `agent.py` files. It cannot execute arbitrary CLI commands.

**Solution - Dual Entry Points:**

1. **Production CLI Path (unchanged):**
   ```bash
   uv run sre-agent --prompt "..."
   ```

2. **Development `adk web` Path (new):**
   ```bash
   adk web
   # Then chat via browser UI
   ```

**Implementation:**
Create `sre_agent/agent.py` that wraps your existing LangGraph logic:

```python
# sre_agent/agent.py
from google.adk.agents import Agent
from .graph_builder import build_multi_agent_graph
from .llm_utils import create_llm

# Create ADK-compatible wrapper
def create_root_agent():
    """Wrap LangGraph system in ADK Agent for adk web compatibility."""
    # Load tools
    tools = load_all_backend_tools()  # Your existing tool loading

    # Create LangGraph execution function
    def execute_investigation(query: str) -> str:
        """Execute investigation using LangGraph backend."""
        graph = build_multi_agent_graph(tools, "vertex-ai")
        result = graph.invoke({"current_query": query})
        return result.get("final_response", "No response generated")

    # Wrap in ADK Agent
    return Agent(
        model="gemini-2.0-flash",
        name="sre_agent",
        instruction="You are a multi-agent SRE system. Use the investigation tool.",
        tools=[execute_investigation]  # Expose LangGraph as a tool
    )

root_agent = create_root_agent()
```

### 3.2 Real-Time Agent Execution Traces

**What You Can See:**

**Events Tab:**
- ✅ Tool calls with parameters
- ✅ Tool results/responses
- ✅ Model requests to LLM
- ✅ Model responses
- ✅ Timestamp for each event
- ✅ Latency per operation

**Example Event Timeline:**
```
1. User Message: "Check pod status in production"
2. Model Request: [gemini-2.0-flash]
3. Tool Call: execute_investigation(query="Check pod status...")
4. Tool Result: "Investigation Report: ..."
5. Model Response: "Based on the investigation, here's what I found..."
```

**Trace View:**
```
┌─────────────────────────────────────────────────────┐
│ Event                    │ Latency  │ Timestamp     │
├─────────────────────────────────────────────────────┤
│ User Input               │ 0ms      │ 10:23:45.123  │
│ Model Request            │ 450ms    │ 10:23:45.573  │
│ Tool: execute_investigation │ 3200ms │ 10:23:48.773  │
│ Model Response           │ 320ms    │ 10:23:49.093  │
│ Total                    │ 3970ms   │               │
└─────────────────────────────────────────────────────┘
```

### 3.3 Agent-to-Agent Communication Visualization

**ADK's Native Multi-Agent Pattern:**
ADK supports agent delegation where one agent invokes another. This is visualized in the Events tab.

**Example - Supervisor Delegates to Specialist:**
```python
# supervisor_agent.py (ADK-native)
supervisor = Agent(
    model="gemini-2.0-flash",
    name="supervisor",
    instruction="Delegate tasks to specialist agents.",
    tools=[kubernetes_agent, logs_agent, metrics_agent]  # Agents as tools
)

# kubernetes_agent.py
kubernetes_agent = Agent(
    model="gemini-2.0-flash",
    name="kubernetes_agent",
    instruction="Handle Kubernetes queries.",
    tools=[k8s_toolset]
)
```

**What `adk web` Shows:**
```
1. User: "Check pod status"
2. Supervisor Model: "I'll delegate to kubernetes_agent"
3. Tool Call: kubernetes_agent(query="pod status")
4.   → Kubernetes Agent Model: "Calling get_pods tool"
5.   → Tool Call: get_pods(namespace="production")
6.   → Tool Result: {"pods": [...]}
7.   → Kubernetes Agent Response: "Found 5 pods in production"
8. Supervisor Response: "The kubernetes agent reports..."
```

**LangGraph Multi-Agent (Not Natively Visualized):**
Our current LangGraph system uses conditional edges and state passing:

```python
# Current implementation (not visible in adk web)
workflow.add_conditional_edges(
    "supervisor",
    _route_supervisor,
    {
        "kubernetes_agent": "kubernetes_agent",
        "logs_agent": "logs_agent",
    }
)
```

This routing logic is opaque to `adk web` unless wrapped in ADK Agent pattern.

### 3.4 MCP Tool Call Display

**Good News:** MCP tools ARE visualized in `adk web`.

**ADK MCPToolset Integration:**
```python
from google.adk.agents import Agent
from google.adk.tools.mcp.mcp_toolset import MCPToolset
from mcp_connection import StdioConnectionParams

# Load MCP tools
filesystem_tools = MCPToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command='npx',
            args=["-y", "@modelcontextprotocol/server-filesystem", "/data"]
        )
    )
)

root_agent = Agent(
    model="gemini-2.0-flash",
    name="file_agent",
    tools=[filesystem_tools]
)
```

**What `adk web` Shows:**
```
Event Timeline:
1. Tool Call: list_directory(path="/data")
   Parameters: {"path": "/data"}
2. Tool Result: {"files": ["file1.txt", "file2.txt"]}
   Latency: 45ms
```

**OpenAPI Tools (What We Use):**
```python
from google.adk.tools.openapi_tool.openapi_spec_parser.openapi_toolset import (
    OpenAPIToolset,
)

k8s_toolset = OpenAPIToolset(
    spec_dict=load_openapi_spec("backend/openapi_specs/k8s_api.yaml"),
    auth_scheme="apiKey",
    auth_credential=os.getenv("SRE_BACKEND_API_KEY")
)

root_agent = Agent(
    model="gemini-2.0-flash",
    name="kubernetes_agent",
    tools=[k8s_toolset]
)
```

**What `adk web` Shows:**
```
Event Timeline:
1. Tool Call: get_pods(namespace="production")
   Parameters: {"namespace": "production"}
   URL: http://localhost:8001/api/k8s/pods?namespace=production
2. Tool Result: {"pods": [...]}
   Status: 200
   Latency: 120ms
```

## 4. Setup and Configuration

### 4.1 Installation Commands

**Prerequisites:**
```bash
# Python 3.9+ required
python --version  # Should be 3.9 or higher

# Install ADK SDK
pip install google-adk

# Verify installation
adk --version
```

**For Development (from source):**
```bash
# Clone adk-web repository
git clone https://github.com/google/adk-web.git
cd adk-web

# Install dependencies
npm install

# Run development server
npm run serve --backend=http://localhost:8000

# In separate terminal, start API server
adk api_server --allow_origins=http://localhost:4200 --host=0.0.0.0
```

### 4.2 Required GCP Project Configuration

**Vertex AI Setup:**
```bash
# Enable Vertex AI API
gcloud services enable aiplatform.googleapis.com

# Set default project
gcloud config set project YOUR_PROJECT_ID

# Authenticate
gcloud auth application-default login
```

**Environment Variables:**
```bash
# In sre_agent/.env
GOOGLE_CLOUD_PROJECT=your-gcp-project-id
VERTEX_AI_LOCATION=us-central1

# Optional: Set quota project
GOOGLE_CLOUD_QUOTA_PROJECT=your-quota-project-id
```

### 4.3 Authentication Requirements

**Application Default Credentials (ADC):**
ADK uses Google Cloud ADC for authentication. Three methods:

**Method 1: gcloud CLI (Development)**
```bash
gcloud auth application-default login
```

**Method 2: Service Account (Production)**
```bash
export GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account-key.json
```

**Method 3: Workload Identity (GKE)**
```yaml
# Kubernetes service account annotation
metadata:
  annotations:
    iam.gke.io/gcp-service-account: my-sa@project.iam.gserviceaccount.com
```

**Required IAM Permissions:**
```
roles/aiplatform.user                  # Vertex AI model access
roles/storage.objectViewer             # Read Cloud Storage (if needed)
roles/secretmanager.secretAccessor     # Access secrets (if needed)
```

### 4.4 Port and Network Configuration

**Default Ports:**
- **ADK API Server:** `8000`
- **ADK Web UI (dev):** `4200`
- **Agent Communication:** HTTP/REST (localhost)

**Custom Port Configuration:**
```bash
# Change API server port
adk api_server --port 8080

# Change web UI port (dev mode only)
npm run serve --port 4300 --backend=http://localhost:8080
```

**Network Requirements:**
- Localhost-only by default (secure)
- No inbound internet traffic required
- Outbound HTTPS to Vertex AI API (`aiplatform.googleapis.com`)
- Outbound HTTP to backend servers (localhost:8001-8004 in our case)

**Firewall Rules (if deployed to server):**
```bash
# Allow ADK web UI access from specific IP
gcloud compute firewall-rules create allow-adk-web \
    --allow tcp:8000 \
    --source-ranges YOUR_IP_ADDRESS/32
```

### 4.5 Required Environment Variables

**Minimum Configuration:**
```bash
# sre_agent/.env

# GCP Project
GOOGLE_CLOUD_PROJECT=your-project-id
VERTEX_AI_LOCATION=us-central1

# Backend API Authentication (for OpenAPI tools)
SRE_BACKEND_API_KEY=your-backend-api-key

# Optional: Model Configuration
GEMINI_MODEL=gemini-2.0-flash
```

**Full Configuration:**
```bash
# GCP Configuration
GOOGLE_CLOUD_PROJECT=your-project-id
VERTEX_AI_LOCATION=us-central1
GOOGLE_CLOUD_QUOTA_PROJECT=your-quota-project-id  # Optional

# Authentication
GOOGLE_APPLICATION_CREDENTIALS=/path/to/sa-key.json  # Optional

# Backend Servers
K8S_BACKEND_URL=http://localhost:8001
LOGS_BACKEND_URL=http://localhost:8002
METRICS_BACKEND_URL=http://localhost:8003
RUNBOOKS_BACKEND_URL=http://localhost:8004
SRE_BACKEND_API_KEY=demo-key-12345

# Model Configuration
GEMINI_MODEL=gemini-2.0-flash
TEMPERATURE=0.7
MAX_OUTPUT_TOKENS=2048

# Debugging
DEBUG=false
ADK_LOG_LEVEL=INFO
```

## 5. Known Limitations and Gotchas

### 5.1 Synchronous Agent Requirements (Critical)

**From Official Docs:**
> "Agents with MCP tools must define their configuration **synchronously** in production environments like Cloud Run and Vertex AI Agent Engine, unlike `adk web`'s async flexibility."

**What This Means:**
```python
# ✅ GOOD - Synchronous (works in production)
k8s_toolset = OpenAPIToolset(spec_dict={...})
root_agent = Agent(model="...", tools=[k8s_toolset])

# ❌ BAD - Asynchronous (only works in adk web)
async def create_agent():
    k8s_toolset = await load_tools_async()  # Don't do this
    return Agent(model="...", tools=[k8s_toolset])
```

### 5.2 Agent Discovery Quirks

**Must Run from Parent Directory:**
```bash
# ✅ CORRECT
/project_root$ adk web
# Discovers: kubernetes_agent/, logs_agent/, etc.

# ❌ WRONG
/project_root/kubernetes_agent$ adk web
# Discovers: Nothing (you're inside the agent directory)
```

**Agent Name Collisions:**
If multiple agents have the same `name` parameter, only the first discovered will appear in dropdown.

### 5.3 State Management Differences

**ADK Session State:**
- Managed by `InMemorySessionService` (default)
- Lost on server restart
- Not shared across `adk web` instances

**LangGraph Checkpoints:**
- Can persist to disk/database
- Support time-travel debugging
- Richer state history

**Impact on Dual-Interface:**
If you maintain both CLI and `adk web` paths, conversation state will NOT sync between them.

### 5.4 Tool Format Compatibility

**Fully Compatible:**
- ✅ ADK Function Tools
- ✅ OpenAPIToolset (what we use)
- ✅ MCPToolset
- ✅ Google Cloud Tools (APIHubToolset, etc.)

**Requires Adaptation:**
- ⚠️ LangChain `BaseTool` (need wrapper)
- ⚠️ Custom tool classes (must implement ADK tool interface)

### 5.5 Voice Interaction Limitations

**Requires Gemini Live API:**
Voice features only work with specific Gemini models:
- `gemini-2.0-flash` (Live API enabled)
- `gemini-2.5-flash` (Live API enabled)

**Not Available For:**
- Claude models (even via Vertex AI)
- Older Gemini versions
- Custom fine-tuned models

### 5.6 Production Deployment Constraints

**`adk web` is Development-Only:**
- Cannot deploy `adk web` to production
- No API for external integrations
- Not designed for multi-user access

**For Production Monitoring:**
Use these instead:
- Google Cloud Logging
- OpenTelemetry instrumentation
- Langfuse or LangSmith
- Custom observability stack

## 6. Alternatives if ADK Web Doesn't Fit

### 6.1 Langfuse Integration

**Best For:** LangGraph-native observability without code restructuring

**Setup:**
```bash
pip install langfuse

# In sre_agent/.env
LANGFUSE_PUBLIC_KEY=pk-...
LANGFUSE_SECRET_KEY=sk-...
LANGFUSE_HOST=https://cloud.langfuse.com  # Or self-hosted
```

**Integration:**
```python
from langfuse.callback import CallbackHandler

langfuse_handler = CallbackHandler()

# Add to LangGraph execution
result = graph.invoke(
    state,
    config={"callbacks": [langfuse_handler]}
)
```

**What You Get:**
- ✅ LangGraph execution traces
- ✅ Tool call visualization
- ✅ Cost tracking
- ✅ Production-ready observability
- ✅ No agent restructuring required

**Limitations:**
- Requires external service dependency
- Free tier has usage limits
- Not Google-native (separate vendor)

### 6.2 LangSmith Integration

**Best For:** Official LangChain/LangGraph observability with commercial support

**Setup:**
```bash
pip install langsmith

# In sre_agent/.env
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=lsv2_...
LANGCHAIN_PROJECT=sre-agent-gcp
```

**What You Get:**
- ✅ Full LangGraph support
- ✅ Production monitoring
- ✅ Collaboration features
- ✅ Prompt management
- ✅ Dataset evaluation

**Limitations:**
- Commercial product (costs money)
- Vendor lock-in to LangChain ecosystem

### 6.3 Custom OpenTelemetry

**Best For:** Enterprise deployments with existing observability infrastructure

**Setup:**
```python
from opentelemetry import trace
from opentelemetry.exporter.cloud_trace import CloudTraceSpanExporter

tracer = trace.get_tracer(__name__)

with tracer.start_as_current_span("investigation"):
    result = graph.invoke(state)
```

**What You Get:**
- ✅ Full control
- ✅ Integrate with existing monitoring
- ✅ Standards-based (OpenTelemetry)
- ✅ No vendor lock-in

**Limitations:**
- High implementation effort (3-4 weeks)
- Requires deep observability expertise
- Ongoing maintenance burden

### 6.4 Enhanced Logging (No-Code Option)

**Best For:** Quick wins with zero dependencies

**Implementation:**
```python
import logging
import json

logger = logging.getLogger(__name__)

# Structured logging
logger.info(
    "Agent execution",
    extra={
        "event": "agent_start",
        "agent": "kubernetes_agent",
        "query": state["current_query"]
    }
)
```

**What You Get:**
- ✅ Zero dependencies
- ✅ Immediate implementation
- ✅ Works with existing infrastructure

**Limitations:**
- Poor developer experience
- No visualization
- Manual log parsing required

## 7. Summary

**ADK Web is a powerful development tool BUT:**
- Requires agent restructuring (add `agent.py` with `root_agent`)
- Not compatible with pure LangGraph out-of-the-box
- Limited to development use (not production monitoring)
- Best suited for ADK-native agent architectures

**For Our SRE Agent System:**
- **Dual-Interface Approach:** Most pragmatic (maintain LangGraph + add ADK wrapper)
- **Alternative Tools:** Langfuse or LangSmith offer better fit for LangGraph-first architectures
- **Full ADK Conversion:** Only if ADK's Agent Engine deployment is strategic priority

See [04_ADK_WEB_IMPLEMENTATION.md](04_ADK_WEB_IMPLEMENTATION.md) for detailed integration steps.
