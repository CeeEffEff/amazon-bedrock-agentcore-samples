# GCP Migration Implementation Plan

**Status**: Planning Phase
**Date**: 2025-10-31
**Prerequisite**: See `GCP_MIGRATION_ANALYSIS.md` for research findings

---

## Implementation Strategy

### Approach: Phased Migration
We'll migrate in phases to minimize risk and allow incremental testing.

**Phase 1**: Infrastructure & Dependencies (Week 1)
**Phase 2**: LLM & Core Services (Week 1-2)
**Phase 3**: Gateway & Multi-Agent System (Week 2-3)
**Phase 4**: Memory System (Week 3)
**Phase 5**: Testing & Validation (Week 4)

---

## Phase 1: Infrastructure & Dependencies

### 1.1 Update Python Dependencies

**File**: `pyproject.toml`

**Remove**:
```toml
"langchain-aws>=0.2.29"
"boto3==1.39.7"
"botocore==1.39.7"
"awscli==1.41.7"
"bedrock-agentcore>=0.1.1"
"aws-opentelemetry-distro~=0.10.1"
```

**Add**:
```toml
"google-cloud-aiplatform>=1.68.0"
"langchain-google-vertexai>=2.0.0"
"google-cloud-storage>=2.18.0"
"google-cloud-identity>=1.0.0"
"google-cloud-artifact-registry>=1.11.0"
"google-cloud-logging>=3.11.0"
"opentelemetry-sdk>=1.25.0"
"opentelemetry-exporter-gcp-trace>=1.6.0"
```

**Keep** (cloud-agnostic):
```toml
"langgraph>=0.5.4"
"langchain-anthropic>=0.3.17"
"anthropic>=0.57.1"
```

---

### 1.2 Update Environment Configuration

**File**: `sre_agent/.env.example`

**Current (AWS)**:
```bash
ANTHROPIC_API_KEY=your_anthropic_api_key_here
GATEWAY_ACCESS_TOKEN=your_gateway_access_token_here
LLM_PROVIDER=bedrock
# AWS_PROFILE=your_aws_profile_name
# AWS_DEFAULT_REGION=us-east-1
```

**New (GCP)**:
```bash
# User identification
USER_ID=Alice
# SESSION_ID=session-12345

# Anthropic API Key (for direct API access)
ANTHROPIC_API_KEY=your_anthropic_api_key_here

# LLM Provider Configuration
# Options: vertex-ai, anthropic
LLM_PROVIDER=vertex-ai

# GCP Configuration
GOOGLE_CLOUD_PROJECT=your-gcp-project-id
GOOGLE_CLOUD_REGION=us-central1
# GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account-key.json

# Vertex AI Agent Engine
AGENT_ENGINE_ID=your-agent-engine-id

# Optional: Debug settings
# DEBUG=true
# LOG_LEVEL=INFO
```

---

### 1.3 Update Constants

**File**: `sre_agent/constants.py`

**Changes**:

1. **Rename `AWSConfig` → `GCPConfig`**:
```python
class GCPConfig(BaseModel):
    """GCP configuration constants."""

    default_region: str = Field(
        default="us-central1",
        description="Default GCP region"
    )

    default_project: str = Field(
        default="",
        description="GCP project ID (set via environment)"
    )

    vertex_ai_location: str = Field(
        default="us-central1",
        description="Vertex AI location"
    )

    memory_bank_endpoint: str = Field(
        default="https://aiplatform.googleapis.com",
        description="Vertex AI Memory Bank endpoint"
    )
```

2. **Update `ModelConfig`**:
```python
class ModelConfig(BaseModel):
    """Model configuration constants."""

    # Anthropic model IDs (direct API)
    anthropic_model_id: str = Field(
        default="claude-sonnet-4-20250514",
        description="Anthropic Claude model ID",
    )

    # Vertex AI model IDs
    vertex_ai_model_id: str = Field(
        default="claude-3-7-sonnet@20250318",
        description="Vertex AI Claude model ID",
    )

    # Model parameters (unchanged)
    default_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    default_max_tokens: int = Field(default=4096, ge=1, le=100000)
```

3. **Update `get_model_config` method**:
```python
@classmethod
def get_model_config(cls, provider: str, **kwargs) -> dict:
    """Get model configuration for a specific provider.

    Args:
        provider: LLM provider ("anthropic" or "vertex-ai")
        **kwargs: Additional configuration overrides

    Returns:
        Dictionary with model configuration
    """
    if provider == "anthropic":
        return {
            "model_id": kwargs.get("model_id", cls.model.anthropic_model_id),
            "max_tokens": kwargs.get("max_tokens", cls.model.default_max_tokens),
            "temperature": kwargs.get("temperature", cls.model.default_temperature),
        }
    elif provider == "vertex-ai":
        return {
            "model_id": kwargs.get("model_id", cls.model.vertex_ai_model_id),
            "project": kwargs.get("project", cls.gcp.default_project),
            "location": kwargs.get("location", cls.gcp.vertex_ai_location),
            "max_tokens": kwargs.get("max_tokens", cls.model.default_max_tokens),
            "temperature": kwargs.get("temperature", cls.model.default_temperature),
        }
    else:
        raise ValueError(f"Unsupported provider: {provider}")
```

---

## Phase 2: LLM & Core Services

### 2.1 Update LLM Utils

**File**: `sre_agent/llm_utils.py`

**Current imports**:
```python
from langchain_anthropic import ChatAnthropic
from langchain_aws import ChatBedrock
```

**New imports**:
```python
from langchain_anthropic import ChatAnthropic
from langchain_google_vertexai import ChatVertexAI
```

**Update `create_llm_with_error_handling`**:
```python
def create_llm_with_error_handling(provider: str = "vertex-ai", **kwargs):
    """Create LLM instance with proper error handling.

    Args:
        provider: LLM provider ("anthropic" or "vertex-ai")
        **kwargs: Additional configuration overrides

    Returns:
        LLM instance
    """
    if provider not in ["anthropic", "vertex-ai"]:
        raise ValueError(
            f"Unsupported provider: {provider}. Use 'anthropic' or 'vertex-ai'"
        )

    logger.info(f"Creating LLM with provider: {provider}")

    try:
        config = SREConstants.get_model_config(provider, **kwargs)

        if provider == "anthropic":
            logger.info(f"Creating Anthropic LLM - Model: {config['model_id']}")
            return _create_anthropic_llm(config)
        else:  # vertex-ai
            logger.info(
                f"Creating Vertex AI LLM - Model: {config['model_id']}, "
                f"Project: {config['project']}, Location: {config['location']}"
            )
            return _create_vertex_ai_llm(config)

    except Exception as e:
        error_msg = _get_helpful_error_message(provider, e)
        logger.error(f"Failed to create LLM: {error_msg}")

        if _is_auth_error(e):
            raise LLMAuthenticationError(error_msg) from e
        elif _is_access_error(e):
            raise LLMAccessError(error_msg) from e
        else:
            raise LLMProviderError(error_msg) from e
```

**Add new function**:
```python
def _create_vertex_ai_llm(config: Dict[str, Any]):
    """Create Vertex AI LLM instance."""
    return ChatVertexAI(
        model_name=config["model_id"],
        project=config["project"],
        location=config["location"],
        max_output_tokens=config["max_tokens"],
        temperature=config["temperature"],
    )
```

**Update error messages**:
```python
def _get_helpful_error_message(provider: str, error: Exception) -> str:
    """Generate helpful error message based on provider and error type."""
    base_error = str(error)

    if provider == "anthropic":
        # ... existing Anthropic error handling ...
        pass

    else:  # vertex-ai
        if _is_auth_error(error):
            return (
                f"Vertex AI authentication failed: {base_error}\n"
                "Solutions:\n"
                "  1. Set GOOGLE_APPLICATION_CREDENTIALS environment variable\n"
                "  2. Run: gcloud auth application-default login\n"
                "  3. Verify service account has Vertex AI User role\n"
                "  4. Check project ID is correct\n"
                "  5. Or switch to Anthropic: sre-agent --provider anthropic"
            )
        elif _is_access_error(error):
            return (
                f"Vertex AI access denied: {base_error}\n"
                "Solutions:\n"
                "  1. Enable Vertex AI API in GCP console\n"
                "  2. Request Claude model access in Model Garden\n"
                "  3. Verify service account permissions\n"
                "  4. Check if region supports Vertex AI\n"
                "  5. Or switch to Anthropic: sre-agent --provider anthropic"
            )
        else:
            return (
                f"Vertex AI provider error: {base_error}\n"
                "Solutions:\n"
                "  1. Check GCP service status\n"
                "  2. Verify project quota limits\n"
                "  3. Try a different region\n"
                "  4. Check your internet connection\n"
                "  5. Or switch to Anthropic: sre-agent --provider anthropic"
            )
```

---

### 2.2 Update CLI

**File**: `sre_agent/cli.py`

**Update provider options**:
```python
@click.option(
    "--provider",
    type=click.Choice(["anthropic", "vertex-ai"]),
    default="vertex-ai",
    help="LLM provider (anthropic or vertex-ai, default: vertex-ai)",
)
```

---

## Phase 3: Gateway & Multi-Agent System

### 3.1 Gateway Architecture Decision

**Three options**:

#### Option A: Full ADK Rewrite (Recommended)
- Rewrite multi-agent orchestration using ADK
- Native MCP support
- Production-ready in <100 lines
- Best long-term maintainability

#### Option B: Hybrid (Keep LangGraph)
- Keep existing LangGraph orchestration
- Deploy via Vertex AI Agent Engine
- Use ADK MCP tools
- Minimal code changes
- **RECOMMENDED FOR FASTER MIGRATION**

#### Option C: Custom Gateway
- Build FastAPI-based MCP gateway
- Most control, highest effort
- Not recommended

**Decision**: **Option B (Hybrid)** for faster migration

---

### 3.2 Gateway Migration (Option B)

**New file**: `gcp_gateway/adk_mcp_setup.py`

> **IMPORTANT DISCLAIMER**
>
> The ADK MCP integration code below is a **conceptual reference** based on ADK documentation research.
> Before implementation, you MUST:
> - Verify API patterns against official ADK documentation: https://google.github.io/adk-docs/mcp/
> - Consult ADK MCP examples repository: https://github.com/google/adk-samples
> - Test MCP server connectivity with actual ADK MCP client implementations
>
> ADK APIs may have changed since this document was created. Treat this as implementation guidance, not production-ready code.

```python
"""
GCP Gateway using ADK for MCP tool integration.
Replaces AWS Bedrock AgentCore Gateway.
"""

from google.cloud import aiplatform
from adk import Agent, Session, MemoryBank
from adk.mcp import MCPTool

# Initialize Vertex AI
aiplatform.init(
    project=os.getenv("GOOGLE_CLOUD_PROJECT"),
    location=os.getenv("GOOGLE_CLOUD_REGION", "us-central1"),
)

# Define MCP tools
kubernetes_tools = MCPTool.from_server("http://localhost:8001/k8s")
logs_tools = MCPTool.from_server("http://localhost:8002/logs")
metrics_tools = MCPTool.from_server("http://localhost:8003/metrics")
runbooks_tools = MCPTool.from_server("http://localhost:8004/runbooks")

# Create agent with MCP tools
def create_mcp_agent(agent_type: str):
    """Create an agent with appropriate MCP tools."""

    if agent_type == "kubernetes":
        tools = kubernetes_tools
    elif agent_type == "logs":
        tools = logs_tools
    elif agent_type == "metrics":
        tools = metrics_tools
    elif agent_type == "runbooks":
        tools = runbooks_tools
    else:
        raise ValueError(f"Unknown agent type: {agent_type}")

    return Agent(
        name=f"{agent_type}-agent",
        tools=tools,
        memory=MemoryBank.from_config(),
    )
```

#### 3.2.1 MCP Server Architecture & Backend Compatibility

**Current Backend Servers**:
The existing implementation has FastAPI servers in `backend/`:
- `backend/k8s_server.py` - Kubernetes MCP server
- `backend/logs_server.py` - Logs MCP server
- `backend/metrics_server.py` - Metrics MCP server
- `backend/runbooks_server.py` - Runbooks MCP server

**Migration Impact**:
- ✅ **No backend server changes required** - These FastAPI servers are cloud-agnostic
- ✅ **MCP protocol compatibility** - ADK MCP integration connects to these existing HTTP endpoints
- ⚠️ **HTTPS requirement** - Agent Engine requires HTTPS endpoints (add TLS termination for production)

**ADK Integration Pattern**:
ADK's MCP integration layer handles the protocol translation between ADK's agent runtime and the MCP server HTTP endpoints. The existing backend servers continue to operate as-is, exposing their tools via HTTP REST APIs that ADK discovers and invokes through MCP protocol.

**Action Items**:
- Verify backend servers are accessible from GCP environment
- Add TLS/SSL certificates for HTTPS endpoints
- Update endpoint URLs in ADK configuration to point to GCP-hosted backend servers

---

### 3.3 Update LangGraph Integration

**File**: `sre_agent/graph_builder.py`

**Minimal changes**:
- Keep existing LangGraph structure
- Replace MCP tool loading with ADK MCP tools
- Update tool invocation to use ADK session

**Changes**:
```python
# OLD:
from bedrock_agentcore.mcp import load_mcp_tools

# NEW:
from gcp_gateway.adk_mcp_setup import create_mcp_agent

# Update tool loading:
def load_tools_for_agent(agent_type: str):
    """Load MCP tools for specific agent."""
    agent = create_mcp_agent(agent_type)
    return agent.tools
```

---

## Phase 4: Memory System

### 4.1 Memory Client Replacement

**File**: `sre_agent/memory/client.py`

**Current**:
```python
from bedrock_agentcore.memory import MemoryClient
```

**New**:
```python
from google.cloud import aiplatform
from google.cloud.aiplatform_v1beta1.services.memory_bank import MemoryBankServiceClient
```

**Create new wrapper**: `sre_agent/memory/vertex_memory_client.py`

```python
"""
Vertex AI Memory Bank client wrapper.
Replaces AWS Bedrock Memory client.
"""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from google.cloud import aiplatform
from google.cloud.aiplatform_v1beta1 import (
    MemoryBankServiceClient,
    Memory,
    MemoryEvent,
)

logger = logging.getLogger(__name__)


class VertexAIMemoryClient:
    """Wrapper for Vertex AI Memory Bank tailored for SRE operations."""

    def __init__(
        self,
        memory_name: str = "sre_agent_memory",
        project: str = None,
        location: str = "us-central1",
    ):
        """Initialize Vertex AI Memory Bank client."""
        self.project = project or os.getenv("GOOGLE_CLOUD_PROJECT")
        self.location = location
        self.memory_name = memory_name

        # Initialize Vertex AI
        aiplatform.init(project=self.project, location=self.location)

        # Create Memory Bank client
        self.client = MemoryBankServiceClient()
        self.memory_id = None

        self._initialize_memory()

    def _initialize_memory(self):
        """Initialize or retrieve existing memory."""
        # Check for existing memory
        existing_memory = self._find_existing_memory()

        if existing_memory:
            self.memory_id = existing_memory.name
            logger.info(f"Using existing memory: {self.memory_id}")
        else:
            # Create new memory
            parent = f"projects/{self.project}/locations/{self.location}"
            memory = Memory(
                display_name=self.memory_name,
                description="SRE Agent long-term memory system",
            )

            response = self.client.create_memory(
                parent=parent,
                memory=memory,
            )
            self.memory_id = response.name
            logger.info(f"Created new memory: {self.memory_id}")

    def save_event(
        self,
        memory_type: str,
        actor_id: str,
        event_data: Dict[str, Any],
        session_id: Optional[str] = None,
    ) -> bool:
        """Save an event to memory."""
        try:
            # Create memory event
            event = MemoryEvent(
                memory=self.memory_id,
                actor_id=actor_id,
                session_id=session_id or "default",
                content=str(event_data),
                metadata={
                    "memory_type": memory_type,
                    "timestamp": datetime.now().isoformat(),
                },
            )

            # Store event
            self.client.create_memory_event(
                parent=self.memory_id,
                memory_event=event,
            )

            logger.info(f"Saved {memory_type} event for {actor_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to save memory event: {e}")
            return False

    def retrieve_memories(
        self,
        memory_type: str,
        actor_id: str,
        query: str,
        max_results: int = 10,
        session_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Retrieve memories using similarity search."""
        try:
            # Build query filter
            filter_str = f"actor_id = '{actor_id}' AND memory_type = '{memory_type}'"
            if session_id:
                filter_str += f" AND session_id = '{session_id}'"

            # Query memories
            response = self.client.query_memories(
                parent=self.memory_id,
                query=query,
                filter=filter_str,
                top_k=max_results,
            )

            memories = [
                {
                    "content": memory.content,
                    "metadata": dict(memory.metadata),
                    "timestamp": memory.create_time,
                }
                for memory in response.memories
            ]

            logger.info(f"Retrieved {len(memories)} {memory_type} memories")
            return memories

        except Exception as e:
            logger.error(f"Failed to retrieve memories: {e}")
            return []
```

**Update imports in `sre_agent/memory/client.py`**:
```python
# OLD:
from bedrock_agentcore.memory import MemoryClient

# NEW:
from .vertex_memory_client import VertexAIMemoryClient as MemoryClient
```

---

## Phase 5: Deployment & Infrastructure

### 5.1 Container Registry

**File**: `deployment/build_and_deploy.sh`

**Changes**:
```bash
# OLD:
ECR_REPO="123456789012.dkr.ecr.us-east-1.amazonaws.com/sre-agent"
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin $ECR_REPO
docker build -t sre-agent:latest .
docker tag sre-agent:latest $ECR_REPO:latest
docker push $ECR_REPO:latest

# NEW:
GCP_PROJECT="your-project-id"
GCP_REGION="us-central1"
ARTIFACT_REPO="${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT}/sre-agent/sre-agent"

# Authenticate with Artifact Registry
gcloud auth configure-docker ${GCP_REGION}-docker.pkg.dev

# Build and push
docker build -t sre-agent:latest .
docker tag sre-agent:latest ${ARTIFACT_REPO}:latest
docker push ${ARTIFACT_REPO}:latest
```

---

### 5.2 Agent Deployment

**New file**: `deployment/deploy_to_vertex_ai.py`

```python
"""
Deploy SRE Agent to Vertex AI Agent Engine.
Replaces deploy_agent_runtime.py (AWS Bedrock AgentCore).
"""

import argparse
import logging
import os
from pathlib import Path

from google.cloud import aiplatform
from dotenv import load_dotenv

logging.basicConfig(level=logging.INFO)


def deploy_agent_to_vertex_ai(
    agent_name: str,
    container_uri: str,
    project: str,
    location: str,
    service_account: str = None,
):
    """Deploy agent to Vertex AI Agent Engine."""

    # Initialize Vertex AI
    aiplatform.init(project=project, location=location)

    # Deploy agent
    logging.info(f"Deploying agent '{agent_name}' to Vertex AI...")
    logging.info(f"Container: {container_uri}")

    # Create custom job for agent runtime
    job = aiplatform.CustomContainerTrainingJob(
        display_name=agent_name,
        container_uri=container_uri,
        service_account=service_account,
    )

    # Run job
    job.run(
        replica_count=1,
        machine_type="n1-standard-4",
        environment_variables={
            "GOOGLE_CLOUD_PROJECT": project,
            "GOOGLE_CLOUD_REGION": location,
        },
    )

    logging.info(f"Agent deployed successfully: {job.resource_name}")
    return job


def main():
    parser = argparse.ArgumentParser(
        description="Deploy SRE Agent to Vertex AI"
    )
    parser.add_argument("--agent-name", default="sre-agent")
    parser.add_argument("--container-uri", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--location", default="us-central1")
    parser.add_argument("--service-account", required=False)

    args = parser.parse_args()

    deploy_agent_to_vertex_ai(
        agent_name=args.agent_name,
        container_uri=args.container_uri,
        project=args.project,
        location=args.location,
        service_account=args.service_account,
    )


if __name__ == "__main__":
    main()
```

---

### 5.3 Authentication Setup

**New file**: `deployment/setup_identity_platform.sh`

```bash
#!/bin/bash
# Replaces setup_cognito.sh

set -e

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-your-project-id}"
REGION="${GOOGLE_CLOUD_REGION:-us-central1}"

echo "Setting up Cloud Identity Platform for project: $PROJECT_ID"

# Enable Identity Platform API
echo "Enabling Identity Platform API..."
gcloud services enable identitytoolkit.googleapis.com --project=$PROJECT_ID

# Create Identity Platform tenant (equivalent to Cognito User Pool)
echo "Creating Identity Platform tenant..."
gcloud alpha identity tenant create sre-agent-tenant \
    --display-name="SRE Agent Users" \
    --enable-email-link-signin \
    --project=$PROJECT_ID

# Get tenant ID
TENANT_ID=$(gcloud alpha identity tenant list --project=$PROJECT_ID --format="value(name)")

echo "✅ Identity Platform setup complete!"
echo "Tenant ID: $TENANT_ID"
echo ""
echo "Next steps:"
echo "1. Configure OAuth providers in GCP Console"
echo "2. Update sre_agent/.env with tenant details"
```

**Warning Token Generation Implementation Required**

The current AWS implementation uses `gateway/generate_token.py` to create 24-hour access tokens from Cognito. This script is marked for removal but a GCP equivalent is needed:

**Action Required**:
- Create `gcp_gateway/generate_token.py` to issue Identity Platform tokens
- Implement token refresh logic for agent authentication
- Document token lifetime configuration (matching or improving on 24hr Cognito pattern)
- Update authentication flow in agent initialization

**Reference**: Current token generation at `gateway/generate_token.py` (to be replaced)

---

## File Change Summary

### Files to Modify
| File | Changes | Complexity |
|------|---------|-----------|
| `pyproject.toml` | Replace AWS deps with GCP deps | Low |
| `sre_agent/.env.example` | Update environment variables | Low |
| `sre_agent/constants.py` | Rename configs, update model IDs | Medium |
| `sre_agent/llm_utils.py` | Add Vertex AI support | Medium |
| `sre_agent/cli.py` | Update provider options | Low |
| `sre_agent/graph_builder.py` | Update MCP tool loading | Medium |
| `sre_agent/memory/client.py` | Update imports | Low |
| `deployment/build_and_deploy.sh` | Switch to Artifact Registry | Low |

### Files to Create
| File | Purpose | Lines |
|------|---------|-------|
| `gcp_gateway/adk_mcp_setup.py` | ADK MCP integration | ~100 |
| `sre_agent/memory/vertex_memory_client.py` | Memory Bank client | ~200 |
| `deployment/deploy_to_vertex_ai.py` | Vertex AI deployment | ~100 |
| `deployment/setup_identity_platform.sh` | Auth setup | ~50 |
| `gcp_gateway/config.yaml` | Gateway config | ~50 |

### Files to Remove
- `deployment/deploy_agent_runtime.py` (AWS-specific)
- `deployment/setup_cognito.sh` (AWS-specific)
- `gateway/create_gateway.sh` (AWS-specific)
- `gateway/create_credentials_provider.py` (AWS-specific)

---

## Testing Strategy

### Phase Testing
1. **Unit Tests**: Test individual components (LLM, memory client)
2. **Integration Tests**: Test agent + MCP tools
3. **E2E Tests**: Full investigation flow
4. **Load Tests**: Multi-agent performance

### Validation Checklist
- [ ] LLM provider switches correctly (anthropic/vertex-ai)
- [ ] MCP tools connect and respond
- [ ] Memory stores and retrieves correctly
- [ ] Multi-agent orchestration works
- [ ] Authentication flows properly
- [ ] Container builds and deploys
- [ ] Observability/logging works

---

## Rollback Plan

1. Keep AWS code in `aws_legacy/` branch
2. Feature flags for gradual migration
3. Document rollback procedures
4. Maintain parallel AWS/GCP environments during transition

---

## Next Actions

1. Set up GCP project and enable APIs
2. Create service accounts with appropriate permissions
3. Implement Phase 1 (dependencies)
4. Test LLM provider switching
5. Implement Phase 2 (LLM services)
6. Build ADK MCP gateway
7. Test multi-agent system
8. Migrate memory system
9. E2E testing
10. Production deployment

---

*Ready for implementation. See `GCP_MIGRATION_ANALYSIS.md` for research background.*
