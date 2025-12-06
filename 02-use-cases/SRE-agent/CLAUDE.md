# Claude Context for SRE Agent

## Project Overview

- Multi-agent SRE system using Amazon Bedrock AgentCore and MCP protocol
- Four specialized agents collaborate: Kubernetes, Logs, Metrics, and Runbooks
- Built with Python 3.12+ using LangGraph for orchestration
- Uses UV for dependency management (not pip)

## Key Files & Locations

### Configuration Files

- `sre_agent/.env` - Store API keys (ANTHROPIC_API_KEY, AWS credentials), tokens, and provider settings
- `sre_agent/config/agent_config.yaml` - Define agent behaviors, model settings, and tool configurations
- `gateway/config.yaml` - Configure AgentCore Gateway MCP endpoints and authentication
- `scripts/user_config.yaml` - Set user personas and preferences for memory personalization

### Core Implementation

- `sre_agent/` - Root package containing all agent logic
- `sre_agent/agents/` - Individual agent implementations (kubernetes_agent.py, logs_agent.py, etc.)
- `sre_agent/orchestration/` - Coordinator logic that delegates to specialist agents
- `sre_agent/multi_agent_langgraph.py` - Main entry point for agent graph execution
- `backend/` - Demo API servers providing synthetic Kubernetes, logs, and metrics data
- `gateway/` - Setup scripts for initializing AgentCore Gateway with MCP support

### Generated Files (Do Not Commit)

- `gateway/.gateway_uri` - Stores the Gateway HTTPS endpoint URL
- `gateway/.access_token` - Contains auth token that expires after 24 hours
- `.memory_id` - Bedrock memory identifier for long-term conversation storage
- `deployment/.agent_arn` - AWS ARN of deployed agent in production environment

## Quick Commands

### Running Investigations

```bash
# Run single investigation with bedrock provider (requires AWS credentials)
sre-agent --prompt "your query" --provider bedrock

# Run with Anthropic provider (requires ANTHROPIC_API_KEY in .env)
sre-agent --prompt "your query" --provider anthropic

# Start interactive session for multi-turn conversations
sre-agent --interactive
```

### Testing & Quality

```bash
# Run all tests with verbose output
pytest tests/ -v

# Run specific test file
pytest tests/unit/test_coordinator.py -v

# Type check entire codebase
mypy sre_agent/

# Lint and format code
ruff check sre_agent/
ruff format sre_agent/
```

### Maintenance

```bash
# Refresh gateway token (expires every 24 hours)
./scripts/configure_gateway.sh

# Check memory system status
uv run python scripts/manage_memories.py list

# Restart backend servers if MCP tools fail
# (In separate terminals)
cd backend && python app.py
```

### ADK Web Integration (GCP Development Tool)

```bash
# Start ADK Web browser UI for visual debugging
# IMPORTANT: Must run from parent directory (02-use-cases/), not inside sre_agent/
cd /path/to/02-use-cases
adk web
# Opens browser at http://localhost:8000

# View investigation traces in real-time
# Events tab shows:
# - Tool calls and parameters
# - Model requests/responses
# - Latency breakdown per operation
# - Complete execution trace
```

**When to Use:**
- **ADK Web (`adk web`)**: Visual debugging, trace inspection, team demos, development
- **CLI (`uv run sre-agent`)**: Production investigations, automation, long-running operations, file output

**Prerequisites:**
- `GOOGLE_CLOUD_PROJECT` set in `sre_agent/.env`
- Backend servers running (`cd backend && python app.py`)
- GCP credentials configured (Application Default Credentials)

**Files:**
- `sre_agent/agent.py` - ADK-compatible entry point (wraps LangGraph)
- `docs/adk_web_usage.md` - Complete usage guide
- `tests/integration/test_adk_web_integration.py` - Integration tests

**Dual-Interface Architecture:**
- **Production**: CLI → `multi_agent_langgraph.py` → LangGraph → Results
- **Development**: Browser → `adk web` → `agent.py` → Same LangGraph → Results
- Both interfaces use identical backend logic

## Critical Requirements

### Gateway Authentication

- **Token Expiration**: Auth tokens expire after exactly 24 hours
- **Error Symptom**: Connection failures or 401/403 responses from gateway
- **Solution**: Run `./scripts/configure_gateway.sh` to generate new token
- **Token Location**: Stored in `gateway/.access_token` (never commit this file)

### Provider Configuration

- **Bedrock Provider**:
  - Uses AWS credentials from environment or ~/.aws/credentials
  - No API key required in .env file
  - Requires AWS_REGION environment variable set
- **Anthropic Provider**:
  - Requires `ANTHROPIC_API_KEY=sk-ant-...` in sre_agent/.env
  - Does not use AWS credentials
  - Useful for development without AWS access

### Memory System Initialization

- **Initial Setup Time**: 10-12 minutes to create Bedrock memory store
- **Check Status**: Run `uv run python scripts/manage_memories.py list`
- **Memory ID Storage**: Saved to `.memory_id` file in project root
- **Persistence**: Memory persists across sessions once initialized

### Backend Server Dependencies

- **Purpose**: Demo servers in `backend/` provide synthetic Kubernetes, logs, and metrics data
- **MCP Requirement**: Backend servers must be running for MCP tools to function
- **Default Ports**: Check backend/app.py for configured ports
- **Testing**: Verify with curl commands before running investigations

### Gateway Protocol Requirements

- **HTTPS Only**: AgentCore Gateway requires HTTPS endpoints (not HTTP)
- **Local Testing**: Use ngrok or similar for local HTTPS tunneling
- **Production**: Ensure all MCP server endpoints use valid HTTPS certificates

### ADK Web Type Introspection Requirements

- **Annotated Import**: Files that define LangChain `@tool`-decorated functions must import `Annotated` from `typing`, even if not used directly
- **Module-Level Definition**: Tool functions decorated with `@tool` must be defined at module level (not nested inside other functions)
- **Reason**: ADK Web's automatic function calling utility uses `typing.get_type_hints()` to introspect tool signatures at runtime, which requires access to the module's global namespace
- **Error Symptom**: `NameError: name 'Annotated' is not defined` when running `adk web` and executing queries
- **Solution**:
  1. Add `from typing import Annotated` to module imports with `# noqa: F401` comment
  2. Define `@tool`-decorated functions at module level (not nested)
  3. Clear Python bytecode cache: `find . -name "*.pyc" -delete && find . -name "__pycache__" -delete`
- **Affected Files**: `sre_agent/agent.py` (any file creating LangChain tools for ADK)
- **Example**:

  ```python
  from typing import Annotated, Dict  # noqa: F401 - Annotated needed for ADK type introspection
  from langchain_core.tools import tool

  # ✅ CORRECT: Tool defined at module level
  @tool
  def my_tool(query: str) -> str:
      """Tool description."""
      return "result"

  def get_tool():
      return my_tool

  # ❌ INCORRECT: Tool nested inside function (causes NameError)
  # def create_tool():
  #     @tool
  #     def my_tool(query: str) -> str:
  #         return "result"
  #     return my_tool
  ```

## Development Workflows

### Adding New Agent Capabilities

- Edit the specific agent file: `sre_agent/agents/[agent_name]_agent.py`
- Update agent's system prompt to describe new capability
- Add tool definitions if new MCP tools are required
- Update agent_config.yaml to register new tools with agent
- Write unit tests in `tests/unit/agents/test_[agent_name]_agent.py`
- Write integration tests in `tests/integration/test_[agent_name]_integration.py`

### Modifying Agent Prompts

- Edit prompt files in `sre_agent/config/prompts/` directory
- Use descriptive filenames: `coordinator_prompt.txt`, `kubernetes_agent_prompt.txt`
- Keep prompts focused on specific agent responsibilities
- Include examples of expected tool usage in prompts
- Test prompt changes with `sre-agent --prompt "test query" --provider anthropic`

### Adding New MCP Tools

- Update `gateway/mcp_cmds.sh` with new MCP server startup command
- Edit `gateway/config.yaml` to register new MCP tool endpoints
- Ensure tool server uses HTTPS (required by AgentCore Gateway)
- Add tool to agent's available_tools list in agent_config.yaml
- Document tool parameters and return types in agent prompt
- Test tool invocation with integration tests

### Deploying to Production

- Follow step-by-step guide in `docs/deployment-guide.md`
- Ensure all environment variables are set in production .env
- Use AWS CloudFormation templates in `deployment/` directory
- Verify gateway authentication works in production environment
- Test with production AWS credentials before promoting

## System Architecture

### Agent Orchestration Pattern

```
Coordinator (Claude Sonnet)
    ├→ Analyzes user query and creates investigation plan
    ├→ Delegates specific tasks to specialist agents
    └→ Synthesizes findings into comprehensive report

Specialist Agents (each with dedicated Claude instance):
    ├── Kubernetes Agent
    │   └→ Uses kubectl_* MCP tools via AgentCore Gateway
    ├── Logs Agent
    │   └→ Uses log_query_* MCP tools via AgentCore Gateway
    ├── Metrics Agent
    │   └→ Uses metrics_* MCP tools via AgentCore Gateway
    └── Runbook Agent
        └→ Uses runbook_* MCP tools via AgentCore Gateway
```

### Key Architecture Principles

- **Separation of Concerns**: Each agent specializes in one domain (k8s, logs, metrics, runbooks)
- **Stateless Agents**: Agents don't maintain state between invocations
- **Gateway Pattern**: All MCP tools accessed through centralized AgentCore Gateway
- **Memory System**: Long-term memory stored in Bedrock Memory for personalization
- **LangGraph Orchestration**: State machine manages agent transitions and data flow

## Documentation Reference

### Setup & Operation

- `README.md` - Complete installation and execution instructions
- `docs/system-components.md` - Detailed architecture and component descriptions
- `docs/memory-system.md` - Personalization features and user persona configuration
- `docs/deployment-guide.md` - AWS production deployment steps and CloudFormation templates
- `docs/example-use-cases.md` - Real-world investigation examples and expected outputs

### GCP Migration Documentation

- `docs/gcp_migration/` - Complete GCP migration research (4 documents, ~58KB total):
  - `01_GCP_MIGRATION_README.md` (8KB) - Navigation guide and quick start
  - `02_GCP_MIGRATION_SUMMARY.md` (14KB) - Executive summary for decision-making
  - `03_GCP_MIGRATION_ANALYSIS.md` (14KB) - Technical deep-dive and service mapping
  - `04_GCP_MIGRATION_IMPLEMENTATION_PLAN.md` (22KB) - Implementation tasks and code examples

### Migration PRD

- `.taskmaster/docs/prd.txt` - Formalized Product Requirements Document for GCP migration
  - **Warning**: Very large file (avoid reading entirely at once)
  - Use grep or search tools to find specific sections
  - Contains detailed requirements, acceptance criteria, and implementation tasks

## GCP Migration Research Findings

### Migration Readiness Status

- **Documentation Status**: ~85% implementation-ready (verified and corrected against official GCP docs)
- **Estimated Timeline**: 3-5 weeks (includes 1 week for ADK API verification)
- **Risk Level**: Medium (Memory Bank in Public Preview, ADK MCP patterns need verification)

### AWS to GCP Service Mapping

**Current AWS Services**:
- Amazon Bedrock Claude LLM → **GCP Equivalent**: Vertex AI + Claude 3.7 Sonnet (GA) / Claude Sonnet 4 (October 2025)
- Bedrock AgentCore Gateway → **GCP Equivalent**: Agent Development Kit + Agent Engine (GA, native MCP support)
- Bedrock Memory → **GCP Equivalent**: Memory Bank + Vector Search (Public Preview - NOT production-ready yet)
- AWS Cognito → **GCP Equivalent**: Cloud Identity Platform (GA)
- S3, ECR, IAM → **GCP Equivalent**: Cloud Storage, Artifact Registry, Cloud IAM (GA)

### Critical Migration Issues Identified

- **boto3 Incompatibility**: boto3 does NOT work with Google Cloud Storage
  - Must use `google-cloud-storage` SDK instead
  - All S3 calls need rewriting to GCS API patterns
- **Memory Bank Preview Status**: Public Preview launches July 2025
  - Not recommended for production use yet
  - Consider temporary alternatives (Redis, Firestore) until GA
- **ADK MCP API Verification**: Conceptual patterns documented but need verification
  - Allocate 1 week for testing actual ADK SDK behavior
  - MCP integration patterns may differ from documentation

## Coding Standards

### Python Code Style

- **Indentation**: Use 4 spaces (not tabs) - enforced by ruff formatter
- **Line Length**: Maximum 100 characters per line
- **Imports**: Group in order: standard library, third-party, local imports (use isort via ruff)
- **Type Hints**: Use type hints for all function parameters and return types
- **Docstrings**: Use Google-style docstrings for all public functions and classes

### Testing Requirements

- **Test Files**: Write tests to pytest files in `tests/` directory (not as Python script arguments)
- **Coverage**: Aim for >80% code coverage for new features
- **Test Structure**: Use `tests/unit/` for unit tests, `tests/integration/` for integration tests
- **Fixtures**: Define shared fixtures in `tests/conftest.py`
- **Naming**: Test functions must start with `test_` prefix

### Error Handling

- **Specific Exceptions**: Catch specific exceptions rather than bare `except:`
- **Error Context**: Include relevant context in error messages (agent name, tool name, parameters)
- **Logging**: Use `logging` module (not print statements) with appropriate log levels
- **Retry Logic**: Implement exponential backoff for transient failures (API calls, network requests)

### Agent Development Best Practices

- **Single Responsibility**: Each agent focuses on one domain only
- **Tool Descriptions**: Provide clear descriptions in tool definitions for LLM understanding
- **Prompt Engineering**: Include 2-3 examples of expected tool usage in agent prompts
- **State Management**: Use LangGraph state objects, never global variables
- **MCP Tool Naming**: Use descriptive prefixes: `kubectl_`, `logs_`, `metrics_`, `runbook_`

### Task Completion and Delegation Standards

When working on tasks (especially orchestrating agents or subagents):

- **Complete All Work**: NEVER skip implementation steps that are part of a task's scope
- **Mark Status Accurately**: Only mark tasks as "done" when 100% complete, including:
  - All code changes specified in task description
  - All files updated (not just one file)
  - All environment variables set (if required)
  - All tests passing (if applicable)
- **Communicate Blockers**: If you cannot complete a task, mark it as "in-progress" and clearly document:
  - What was completed
  - What remains incomplete
  - Why it's blocked (missing info, dependency, etc.)
- **No Silent Failures**: Never claim "orchestration complete" if work remains unfinished
- **Verify Completeness**: Before marking a task done, review the task description and verify every requirement is met
- **Update All Usage Sites**: When refactoring infrastructure (like memory clients), update ALL files that use it, not just the definition file
- **One Subtask = One Agent**: Each TaskMaster subtask gets its own agent delegation. 6 subtasks = 6 agents, not 1.
- **Large Tasks Without Subtasks**: If task is complex (multiple files, multiple steps), break into subtasks first, then delegate one agent per subtask.

## Project Current State

### Environment Setup

- **Python Version**: 3.12+ (verified in .python-version file)
- **Dependency Manager**: UV (not pip) - use `uv sync` to install dependencies
- **Virtual Environment**: `.venv/` directory (automatically created by UV)
- **Environment Variables**: Set in `sre_agent/.env` (copy from .env.example)

### Service Status Checklist

- **Backend Servers**: Must be running on expected ports (check with `ps aux | grep python`)
- **Gateway Configuration**: Verify `gateway/.gateway_uri` file exists and contains valid HTTPS URL
- **Gateway Token**: Check `gateway/.access_token` is less than 24 hours old
- **Memory System**: Run `uv run python scripts/manage_memories.py list` to verify initialization
- **AWS Credentials**: Confirm AWS_REGION set and credentials valid for Bedrock access

## Memory Best Practices for CLAUDE.md

When updating this file, follow these guidelines to ensure Claude has actionable context:

### Be Specific and Actionable

- ✅ **Good**: "Use 4-space indentation for Python files (enforced by ruff)"
- ❌ **Bad**: "Format code properly"
- ✅ **Good**: "Run `uv sync` to install dependencies (not pip install)"
- ❌ **Bad**: "Install packages correctly"
- ✅ **Good**: "Store auth tokens in `gateway/.access_token` (expires after 24 hours)"
- ❌ **Bad**: "Handle authentication properly"

### Use Structure to Organize

- Format each individual guideline as a bullet point with clear hierarchy
- Group related guidelines under descriptive markdown headings
- Use `###` for major sections, `####` for subsections
- Include code examples in fenced code blocks with language identifiers
- Add file paths using backticks for easy reference: `sre_agent/memory/client.py`

### Review and Update Periodically

- Update memories as the project evolves to keep information current
- Remove outdated information (e.g., deprecated commands, old file locations)
- Verify examples still work before documenting them
- Mark preview/beta features with status indicators: "(Public Preview)", "(GA)"
- Document version-specific behavior when relevant

### Command and Configuration Examples

- Always include the exact command syntax: `sre-agent --prompt "query" --provider bedrock`
- Show environment variable format: `ANTHROPIC_API_KEY=sk-ant-...`
- Include file paths for configuration: `sre_agent/.env`, `gateway/config.yaml`
- Provide expected output or error messages when helpful