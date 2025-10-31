# Claude Context for SRE Agent

## Project Overview

Multi-agent SRE system using Amazon Bedrock AgentCore and MCP protocol. Specialized agents (Kubernetes, Logs, Metrics, Runbooks) collaborate to investigate infrastructure issues.

## Key Files & Locations

### Configuration

- `sre_agent/.env` - API keys, tokens, provider settings
- `sre_agent/config/agent_config.yaml` - Agent configuration, model settings
- `gateway/config.yaml` - AgentCore Gateway configuration
- `scripts/user_config.yaml` - User personas for memory system

### Core Code

- `sre_agent/` - Main agent package
- `sre_agent/agents/` - Specialist agent implementations
- `sre_agent/orchestration/` - Coordinator logic
- `backend/` - Demo API servers (synthetic data)
- `gateway/` - Gateway setup scripts

### Generated Files (ephemeral)

- `gateway/.gateway_uri` - Gateway endpoint
- `gateway/.access_token` - Auth token (expires 24h)
- `.memory_id` - Bedrock memory ID
- `deployment/.agent_arn` - Deployed agent ARN

## Quick Commands

```bash
# Run investigation
sre-agent --prompt "your query" --provider bedrock

# Interactive mode
sre-agent --interactive

# Refresh gateway token (required every 24h)
./scripts/configure_gateway.sh

# Run tests
pytest tests/ -v

# Type check & lint
mypy sre_agent/
ruff check sre_agent/
```

## Important Notes

1. **Gateway Token**: Expires every 24 hours. Run `./scripts/configure_gateway.sh` if connection fails.

2. **Two Providers**:
   - `bedrock` - Uses AWS credentials, no API key needed
   - `anthropic` - Requires ANTHROPIC_API_KEY in .env

3. **Memory System**: Takes 10-12 minutes to initialize. Check status with `uv run python scripts/manage_memories.py list`

4. **Backend Servers**: Demo servers in `backend/` provide synthetic data. Must be running for MCP tools to work.

5. **HTTPS Required**: AgentCore Gateway only works with HTTPS endpoints.

## Common Workflows

**Add new agent capability**: Edit `sre_agent/agents/[agent_name]_agent.py`

**Modify prompts**: Edit files in `sre_agent/config/prompts/`

**Add MCP tool**: Update `gateway/mcp_cmds.sh` and gateway config

**Deploy to production**: See `docs/deployment-guide.md`

## Architecture Pattern

```
Coordinator (Claude) → Delegates to specialist agents
    ├── Kubernetes Agent → MCP tools via Gateway
    ├── Logs Agent → MCP tools via Gateway
    ├── Metrics Agent → MCP tools via Gateway
    └── Runbook Agent → MCP tools via Gateway
```

## Documentation

- `README.md` - Full setup and execution
- `docs/system-components.md` - Architecture details
- `docs/memory-system.md` - Personalization features
- `docs/deployment-guide.md` - Production deployment
- `docs/example-use-cases.md` - Investigation examples
- `docs/gcp_migration/` - GCP migration research documents:
    1. `01_GCP_MIGRATION_README.md` (8KB) - Navigation & quick start
    2. `02_GCP_MIGRATION_SUMMARY.md` (14KB) - Executive decision-making
    3. `03_GCP_MIGRATION_ANALYSIS.md` (14KB) -  Technical deep-dive
    4. `04_GCP_MIGRATION_IMPLEMENTATION_PLAN.md` (22KB) - Code-level guide

## Research Key Findings

### GCP Migration

**Documentation Status**: ~85% implementation-ready (verified and corrected)

AWS Services Identified:

- Amazon Bedrock (Claude LLM)
- Bedrock AgentCore (Multi-agent gateway) ← Was biggest challenge, resolved by ADK
- Bedrock Memory (Long-term memory)
- AWS Cognito (Auth)
- S3, ECR, IAM, boto3

GCP Equivalents Found:

- ✅ Vertex AI + Claude 3.7 Sonnet (GA) / Claude Sonnet 4 (by Oct 2025)
- ✅ Agent Development Kit + Agent Engine (GA) - Native MCP support!
- ⚠️ Memory Bank + Vector Search (Public Preview - use with caution, not production-ready)
- ✅ Cloud Identity Platform (GA)
- ✅ Cloud Storage, Artifact Registry, Cloud IAM (boto3 NOT compatible - use google-cloud-storage)

**Key Corrections Applied**:
- Memory Bank: Preview status clarified (July 2025 launch, not production-ready)
- Timeline: 3-5 weeks (includes 1 week for ADK API verification)
- boto3: Does NOT work with GCS, requires google-cloud-storage SDK
- ADK MCP APIs: Conceptual patterns require verification against actual SDK

## GCP Migration PRD

The GCP Migration findings have been formalised into a PRD to kick-off the project.
**Be warned** - this is a very large file so shouldn't be directly read all at once: `.taskmaster/docs/prd.txt`s

## Current State

- Virtual env: `.venv/` (Python 3.12+)
- Backend: Ready (needs periodic restart)
- Gateway: Configured (check `.gateway_uri` exists)
- Memory: Check with `scripts/manage_memories.py list`
