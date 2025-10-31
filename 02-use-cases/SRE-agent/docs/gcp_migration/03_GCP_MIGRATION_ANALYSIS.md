# GCP Migration Analysis for SRE Agent

**Status**: In Progress
**Date**: 2025-10-31
**Goal**: Migrate AWS-based SRE Agent to GCP infrastructure

## Executive Summary

This SRE Agent is currently deeply integrated with AWS services, particularly Amazon Bedrock AgentCore. The migration to GCP will require replacing several AWS-specific services with GCP equivalents and refactoring the multi-agent orchestration layer.

---

## AWS Dependencies Identified

### 1. **Amazon Bedrock** (Core LLM Service)
**Usage**: Primary AI/LLM provider for Claude models
**Location**:
- `sre_agent/llm_utils.py:95-104` - ChatBedrock initialization
- `sre_agent/constants.py:26-30` - Bedrock model configuration
- `pyproject.toml:35-40` - Dependencies: `langchain-aws`, `boto3`, `bedrock-agentcore`

**Purpose**:
- Provides Claude 3.7 Sonnet model access
- Model invocation and inference
- Fallback LLM provider (alongside direct Anthropic API)

---

### 2. **Amazon Bedrock AgentCore** (Gateway & Runtime)
**Usage**: Multi-agent orchestration, MCP protocol gateway, tool routing
**Location**:
- `gateway/` - Complete gateway setup infrastructure
- `deployment/deploy_agent_runtime.py` - Runtime deployment
- `sre_agent/memory/client.py:5` - Memory system integration

**Purpose**:
- Hosts the AgentCore Gateway for MCP tool routing
- Provides agent runtime environment
- Manages session state and tool execution
- **THIS WAS THE BIGGEST CHALLENGE** - Resolved by ADK's native MCP support

---

### 3. **Amazon Bedrock Memory** (Long-term Memory)
**Usage**: Persistent memory for user preferences, infrastructure knowledge, investigation history
**Location**:
- `sre_agent/memory/client.py` - Complete memory client wrapper
- Uses `MemoryClient` from `bedrock_agentcore.memory`

**Purpose**:
- Stores user preferences (communication, escalation)
- Infrastructure knowledge (dependencies, patterns)
- Investigation summaries (past incidents)
- Multiple memory strategies: user preferences, semantic search, summaries

---

### 4. **AWS Cognito** (Authentication)
**Usage**: User authentication and access token management
**Location**:
- `deployment/setup_cognito.sh` - Cognito setup automation
- `gateway/config.yaml.example:17-20` - Cognito configuration
- `gateway/generate_token.py` - Token generation

**Purpose**:
- User pool management
- OAuth2/OIDC token issuance
- Gateway authentication (24hr token expiry)

---

### 5. **Amazon S3** (Storage)
**Usage**: OpenAPI schema storage for gateway targets
**Location**:
- `gateway/config.yaml.example:23-27` - S3 bucket configuration
- `gateway/create_gateway.sh` - Auto-creates S3 bucket

**Purpose**:
- Stores OpenAPI specifications
- Gateway target definitions
- MCP tool schema files

---

### 6. **AWS IAM** (Identity & Access Management)
**Usage**: Role-based access control for services
**Location**:
- `gateway/config.yaml.example:11-12` - Role configuration
- `deployment/deploy_agent_runtime.py:232-238` - Role ARN requirement

**Purpose**:
- Gateway execution role
- Agent runtime permissions
- Bedrock service access
- S3/Cognito access policies

---

### 7. **Amazon ECR** (Container Registry)
**Usage**: Docker container storage for agent runtime
**Location**:
- `deployment/build_and_deploy.sh` - Builds and pushes containers
- `deployment/deploy_agent_runtime.py:234` - Container URI parameter

**Purpose**:
- Hosts agent runtime container images
- Used for AgentCore Runtime deployment

---

### 8. **AWS SDK (boto3/botocore)**
**Usage**: Programmatic AWS API access
**Location**:
- `pyproject.toml:35-37` - Version-pinned dependencies
- Throughout codebase for AWS service interactions

**Purpose**:
- Bedrock API calls
- S3 operations
- Cognito management
- IAM operations

---

## Python Dependencies to Replace

```toml
# AWS-specific (from pyproject.toml)
"langchain-aws>=0.2.29"          # AWS LangChain integrations
"boto3==1.39.7"                  # AWS SDK
"botocore==1.39.7"               # AWS SDK core
"awscli==1.41.7"                 # AWS CLI
"bedrock-agentcore>=0.1.1"       # AgentCore SDK (no GCP equivalent)
"aws-opentelemetry-distro~=0.10.1"  # AWS telemetry
```

**Unchanged**:
```toml
"langgraph>=0.5.4"               # Multi-agent orchestration
"langchain-anthropic>=0.3.17"    # Direct Anthropic API (no AWS dependency)
"anthropic>=0.57.1"              # Can work directly with Anthropic or via Vertex AI
```

---

## Configuration Files to Update

1. `sre_agent/.env.example` - AWS credentials, Bedrock settings
2. `sre_agent/config/agent_config.yaml` - Model configurations
3. `gateway/config.yaml.example` - AWS account, region, Cognito, S3
4. `sre_agent/constants.py` - AWS regions, endpoints

---

---

## GCP Service Equivalents (Research Complete ✅)

### 1. **LLM Provider: Vertex AI + Claude 3.7 Sonnet**
**GCP Alternative**: Vertex AI Model Garden
**Status**: ✅ Available (GA as of March 2025)

**Details**:
- Claude 3.7 Sonnet became GA in March 2025. By October 2025, Claude Sonnet 4 is also available on Vertex AI and supersedes 3.7 with improved coding and reasoning capabilities.
- Supports all Anthropic models including Claude 4 Opus/Sonnet
- Features:
  - Citations (GA)
  - Batch predictions (Preview) - 50% cost reduction
  - Prompt caching (Preview)
  - Native integration with Google Cloud billing

**Migration Path**:
- Replace `langchain-aws` with `langchain-google-vertexai`
- Update `ChatBedrock` → `ChatVertexAI`
- Alternative: Keep `langchain-anthropic` for direct API (no GCP dependency)

**Code Location**: `sre_agent/llm_utils.py:95-104`

---

### 2. **AgentCore Gateway → Vertex AI Agent Engine + ADK**
**GCP Alternative**: Vertex AI Agent Engine with Agent Development Kit (ADK)
**Status**: ✅ Available (GA)

**Details**:
- **Agent Development Kit (ADK)**: Open-source framework for multi-agent systems
- **MCP Support**: Native MCP integration via:
  - MCP Toolbox for Databases (BigQuery, AlloyDB, Cloud SQL)
  - MCP Tools for Genmedia Services
  - Data Commons MCP Server
- **Agent2Agent Protocol**: Cross-framework communication (ADK, LangGraph, CrewAI)
- **LangGraph Integration**: Seamless integration with existing LangGraph agents
- **Workflow Agents**: Sequential, Parallel, Loop workflows
- **Agent Engine**: Deploys agents from any framework (ADK, LangGraph, CrewAI)

**Migration Path**:
- **Option A**: Rewrite using ADK (production-ready, <100 lines of code)
- **Option B**: Keep LangGraph, deploy via Agent Engine, use ADK for MCP tools
- **Option C**: Build custom FastAPI gateway with MCP server implementations

**Code Impact**:
- `gateway/` - Replace with ADK setup
- `deployment/deploy_agent_runtime.py` - Replace with Vertex AI deployment

---

### 3. **Memory System → Vertex AI Memory Bank**
**GCP Alternative**: Vertex AI Memory Bank + Vector Search + Firestore
**Status**: ✅ Available (Public Preview since July 2025)

**Details**:
- **Memory Bank**: Managed long-term memory service for agents
  - User-scoped memory with similarity search
  - Automatic memory extraction from conversation history
  - TTL-based expiration
  - Integrated with ADK and Agent Engine Sessions
- **Vertex AI Vector Search**: High-scale semantic memory (vector DB)
- **Firestore**: Episodic memory, structured data, user profiles

**Migration Path**:
- Replace `bedrock_agentcore.memory.MemoryClient` with Memory Bank API
- Update namespace strategy:
  - Preferences: User-scoped memories
  - Infrastructure: Vector Search for semantic queries
  - Investigations: Firestore for structured summaries
- Use LangGraph/CrewAI integration for existing frameworks

**Code Location**: `sre_agent/memory/client.py`

---

### 4. **Authentication: Cloud Identity Platform + IAP**
**GCP Alternative**: Cloud Identity Platform (Firebase Auth) or Identity-Aware Proxy
**Status**: ✅ Available (GA)

**Details**:
- **Cloud Identity Platform**: Direct Cognito equivalent
  - User pools, OAuth2/OIDC
  - Ease of administration: 9.7/10 (vs Cognito 8.7/10)
  - Support quality: 8.8/10 (vs Cognito 7.5/10)
- **Identity-Aware Proxy (IAP)**: Automatic OAuth 2.0 client creation
- **Firebase Authentication**: Simpler alternative for basic use cases

**Migration Path**:
- Replace Cognito User Pools with Cloud Identity Platform
- Update `deployment/setup_cognito.sh` → Cloud Identity setup script
- Modify `gateway/generate_token.py` for Identity Platform tokens

**Code Location**: `deployment/setup_cognito.sh`, `gateway/generate_token.py`

---

### 5. **Storage: Cloud Storage (GCS)**
**GCP Alternative**: Google Cloud Storage with S3 compatibility
**Status**: ✅ Available (GA)

**Details**:
- **S3 API Compatibility**: GCS provides XML API compatibility with HMAC authentication (limited compatibility)
- **Important**: boto3 does NOT work directly with GCS - must be replaced with `google-cloud-storage` SDK
- **Migration Impact**: Minimal code changes required (~50-100 lines for typical S3 usage patterns)
  - Replace boto3 S3 client with GCS client
  - Update S3 bucket references to `gs://` URIs
  - Not all S3 features supported (e.g., S3 Select, Object Lock)

**Migration Path**:
- Replace S3 bucket references with GCS bucket names
- Update `gateway/config.yaml.example` bucket configuration
- Minimal code changes due to S3 compatibility layer

**Code Location**: `gateway/config.yaml.example:23-27`

---

### 6. **IAM: Cloud IAM**
**GCP Alternative**: Google Cloud Identity and Access Management
**Status**: ✅ Available (GA)

**Details**:
- Role-based access control (RBAC)
- Service accounts (equivalent to IAM roles)
- Fine-grained permissions
- Workload Identity for containerized workloads

**Migration Path**:
- Map IAM Role ARNs → Service Account emails
- Update role policies to IAM bindings
- Use Workload Identity for GKE/Cloud Run

**Code Location**: `gateway/config.yaml.example:11-12`, `deployment/deploy_agent_runtime.py`

---

### 7. **Container Registry: Artifact Registry**
**GCP Alternative**: Google Artifact Registry
**Status**: ✅ Available (GA)

**Details**:
- Next-gen container registry (evolution of GCR)
- **Multi-format**: Docker, Maven, NPM, Python, OS packages
- Native GCP integration (IAM, Cloud Build, GKE, Cloud Run)
- Vulnerability scanning, lifecycle policies, immutable tags

**Migration Path**:
- Replace ECR URIs with Artifact Registry paths
- Update `deployment/build_and_deploy.sh` Docker push commands
- Format: `REGION-docker.pkg.dev/PROJECT-ID/REPO-NAME/IMAGE:TAG`

**Code Location**: `deployment/build_and_deploy.sh`, `deployment/deploy_agent_runtime.py:234`

---

### 8. **SDK: Google Cloud Client Libraries**
**GCP Alternative**: `google-cloud-*` Python packages
**Status**: ✅ Available (GA)

**Details**:
- Replace `boto3`/`botocore` with Google Cloud libraries
- Service-specific clients:
  - `google-cloud-aiplatform` - Vertex AI
  - `google-cloud-storage` - GCS
  - `google-cloud-identity` - Cloud Identity
  - `google-cloud-artifact-registry` - Artifact Registry

**Migration Path**:
- Update `pyproject.toml` dependencies
- Replace boto3 client initialization throughout codebase

---

## Updated Migration Complexity Assessment

| Component | Complexity | GCP Service | Status | Migration Effort |
|-----------|-----------|-------------|--------|-----------------|
| LLM Provider | 🟢 Low | Vertex AI | GA | 1-2 days |
| AgentCore Gateway | 🟡 Medium | ADK + Agent Engine | GA | 1-2 weeks |
| Memory System | 🟡 Medium | Memory Bank + Vector Search | Preview | 3-5 days |
| Authentication | 🟢 Low | Cloud Identity Platform | GA | 2-3 days |
| Storage | 🟢 Low | Cloud Storage (GCS) | GA | 1 day |
| Container Registry | 🟢 Low | Artifact Registry | GA | 1 day |
| IAM | 🟢 Low | Cloud IAM | GA | 2-3 days |
| SDK | 🟢 Low | google-cloud-* | GA | 2-3 days |

**Estimated Total**: 3-5 weeks for complete migration (includes 1 week for API verification and corrections)

---

## New Python Dependencies (GCP)

```toml
# Replace AWS dependencies with:
"google-cloud-aiplatform>=1.68.0"     # Vertex AI
"langchain-google-vertexai>=2.0.0"    # LangChain Vertex AI
"google-cloud-storage>=2.18.0"         # GCS
"google-cloud-identity>=1.0.0"         # Cloud Identity
"google-cloud-artifact-registry>=1.11.0"  # Artifact Registry
"google-cloud-logging>=3.11.0"         # Cloud Logging (replaces CloudWatch)
"opentelemetry-sdk"                    # OpenTelemetry (cloud-agnostic)

# Keep these (cloud-agnostic):
"langgraph>=0.5.4"
"langchain-anthropic>=0.3.17"
"anthropic>=0.57.1"
```

---

## Architecture Changes

### Before (AWS):
```
User → Cognito → Bedrock AgentCore Gateway → MCP Tools
                      ↓
                 Bedrock LLM
                      ↓
                 Bedrock Memory
```

### After (GCP):
```
User → Cloud Identity → Vertex AI Agent Engine (ADK) → MCP Servers
                              ↓
                         Vertex AI (Claude)
                              ↓
                         Memory Bank + Vector Search
```

---

## Next Steps

1. ✅ Complete AWS service inventory
2. ✅ Research GCP equivalent services
3. 🔄 Document detailed migration strategy
4. ⏳ Identify code refactoring requirements

---

## Critical Success Factors

1. **MCP Protocol**: ADK has native MCP support - no custom implementation needed ✅
2. **Multi-Agent**: ADK supports LangGraph integration - can keep existing orchestration ✅
3. **Memory**: Memory Bank provides user-scoped, cross-session memory ✅
4. **Claude Models**: All versions available on Vertex AI (including 3.7 Sonnet) ✅

---

## Resolved Questions ✅

1. ✅ What GCP service can replace AgentCore Gateway functionality?
   → **Vertex AI Agent Engine + ADK**

2. ✅ How to handle MCP protocol without AgentCore?
   → **ADK has native MCP support, plus MCP Toolbox for databases**

3. ✅ What managed memory solution exists on GCP?
   → **Vertex AI Memory Bank (Public Preview)**

4. ✅ Should we use Vertex AI for Claude, or direct Anthropic API?
   → **Vertex AI recommended for GCP integration, but both work**

5. ✅ What about observability/telemetry migration?
   → **Replace AWS OpenTelemetry with Cloud Logging + OpenTelemetry SDK**

---

*Document Status: Research phase complete. Ready for migration planning.*
*Last Updated: 2025-10-31*
