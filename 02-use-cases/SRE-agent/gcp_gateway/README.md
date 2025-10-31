# GCP Gateway - ADK Integration Research & POC

This directory contains the research, proof-of-concept, and implementation plan for migrating the SRE Agent from AWS Bedrock AgentCore to Google Cloud ADK.

## Quick Navigation

### Start Here: Task 7 Summary
📄 **[TASK_7_SUMMARY.md](./TASK_7_SUMMARY.md)** - Executive summary of research findings

**Read this first!** Contains the critical discovery that simplifies the migration.

### Complete Documentation
📚 **[ADK_API_PATTERNS.md](./ADK_API_PATTERNS.md)** - Comprehensive API reference

Complete technical documentation including:
- Installation instructions
- Import statements and initialization
- OpenAPIToolset patterns (RECOMMENDED)
- MCPToolset patterns (reference)
- Authentication configuration
- Tool discovery and invocation
- Error handling
- Migration guide with code examples

### Working Code
💻 **[mcp_poc.py](./mcp_poc.py)** - Proof-of-concept implementation

Executable POC demonstrating:
- OpenAPIToolset integration (recommended approach)
- MCPToolset patterns (reference)
- Comparison of both approaches
- Real code examples

Run with:
```bash
cd /Users/conor.fehilly/Documents/repos/amazon-bedrock-agentcore-samples/02-use-cases/SRE-agent
python gcp_gateway/mcp_poc.py
```

### Implementation Plan
📋 **[TASK_8_UPDATED_PLAN.md](./TASK_8_UPDATED_PLAN.md)** - Next steps

Day-by-day implementation plan for Task 8:
- Day 1: Setup and utilities (4 hours)
- Day 2: Agent migration (6 hours)
- Day 3: Coordinator implementation (6 hours)
- Day 4: Runner and testing (4 hours)

**Timeline:** 3-4 days (reduced from 1 week!)

---

## Critical Discovery

### The Game Changer

**AWS AgentCore Gateway converts OpenAPI specs to MCP protocol, but Google ADK can consume OpenAPI directly!**

This means:
- ❌ **Don't need** to replicate AgentCore Gateway
- ✅ **Can use** OpenAPIToolset for direct REST API integration
- ✅ **Zero changes** to backend servers
- ✅ **Simpler** architecture than AWS approach

### Impact on Migration

| Aspect | Original Plan | Revised Plan | Improvement |
|--------|---------------|--------------|-------------|
| Gateway Code | Replicate AgentCore | DELETE it | -100% |
| Backend Changes | May need MCP | None | Perfect! |
| Task 8 Duration | 1 week | 3-4 days | -40% |
| Complexity | High | Low | Much better |

---

## Document Purpose

### TASK_7_SUMMARY.md
**Purpose:** Executive summary and research report
**Audience:** Project stakeholders, decision makers
**Length:** 620 lines
**Contains:**
- Critical discoveries
- Research activities (6 days)
- Questions answered
- Risks mitigated
- Recommendations
- Path forward

### ADK_API_PATTERNS.md
**Purpose:** Complete technical reference
**Audience:** Developers implementing Task 8
**Length:** 850 lines
**Contains:**
- Installation guide
- Import statements
- Initialization patterns
- Authentication examples
- Tool discovery/invocation APIs
- Error handling
- Migration guide
- Code examples

### mcp_poc.py
**Purpose:** Working proof-of-concept
**Audience:** Developers needing code examples
**Length:** 230 lines
**Contains:**
- OpenAPIToolset demo (recommended)
- MCPToolset demo (reference)
- Comparison table
- Usage examples
- Runnable code

### TASK_8_UPDATED_PLAN.md
**Purpose:** Implementation roadmap
**Audience:** Development team
**Length:** 650 lines
**Contains:**
- Day-by-day breakdown
- File structure
- Code migration examples
- Testing strategy
- Migration checklist
- Success criteria

---

## Key Findings

### ADK Package Information

**Package Name:** `google-adk`
**Version:** 1.17.0+
**Requirements:** Python 3.9+
**Status:** Generally Available (GA)
**Installation:** `pip install google-adk`

### Two Integration Approaches

#### 1. OpenAPIToolset (RECOMMENDED) ⭐

**Use When:**
- Backends are REST APIs (✅ our case)
- OpenAPI specs exist (✅ we have them)
- Want simpler architecture (✅ yes!)

**Import:**
```python
from google.adk.tools.openapi_tool.openapi_spec_parser.openapi_toolset import OpenAPIToolset
```

**Pattern:**
```python
toolset = OpenAPIToolset(
    spec_dict=openapi_spec,
    auth_scheme="apiKey",
    auth_credential=api_key
)
```

#### 2. MCPToolset (Reference)

**Use When:**
- Backends already speak MCP protocol (❌ not our case)
- Need to connect to external MCP servers (⚠️ maybe future)

**Import:**
```python
from google.adk.tools.mcp_tool import MCPToolset, StreamableHTTPConnectionParams
```

**Pattern:**
```python
toolset = MCPToolset(
    connection_params=StreamableHTTPConnectionParams(
        url="https://mcp-server.example.com/mcp",
        headers={"Authorization": "Bearer token"}
    )
)
```

### Architecture Comparison

#### Current: AWS AgentCore
```
Agent → AgentCore Gateway → OpenAPI→MCP conversion → REST Backends
         (Complex infrastructure)
```

#### Proposed: GCP ADK
```
Agent → OpenAPIToolset → REST Backends
         (Simple, direct)
```

---

## Migration Path

### Files to DELETE ❌

```
gateway/                              # Entire directory not needed!
├── config.yaml.example
├── create_gateway.sh
├── main.py
├── mcp_cmds.sh
└── ...                               # ~2000 lines

AWS-specific dependencies:
├── boto3
├── bedrock-agentcore
└── cognito auth
```

### Files to CREATE ✅

```
gcp_agent/                            # New implementation
├── coordinator.py                    # Main coordinator
├── runner.py                         # Investigation runner
├── cli.py                           # CLI interface
├── agents/
│   ├── k8s_agent.py                 # With OpenAPIToolset
│   ├── logs_agent.py                # With OpenAPIToolset
│   ├── metrics_agent.py             # With OpenAPIToolset
│   └── runbooks_agent.py            # With OpenAPIToolset
└── utils/
    └── openapi_loader.py            # OpenAPI utilities

Total: ~500 lines
```

### Files UNCHANGED ✅

```
backend/
├── servers/                          # REST APIs - no changes
│   ├── k8s_server.py
│   ├── logs_server.py
│   ├── metrics_server.py
│   └── runbooks_server.py
└── openapi_specs/                    # Used directly by ADK
    ├── k8s_api.yaml.template
    ├── logs_api.yaml.template
    ├── metrics_api.yaml.template
    └── runbooks_api.yaml.template
```

**Net Result:** Delete ~2000 lines, add ~500 lines = -1500 lines!

---

## Task Status

### ✅ Task 7: Research and Verify ADK MCP APIs
**Status:** COMPLETE
**Duration:** 6 days (as planned)
**Deliverables:**
- ✅ Working POC
- ✅ Complete API documentation
- ✅ Updated Task 8 plan
- ✅ Summary report

### ➡️ Task 8: MCP Integration Implementation
**Status:** READY TO BEGIN
**Duration:** 3-4 days (revised from 1 week)
**Approach:** OpenAPIToolset (not MCPToolset)
**Plan:** See TASK_8_UPDATED_PLAN.md

### ⏸️ Task 9: Deployment
**Status:** BLOCKED by Task 8
**Duration:** 1 week (unchanged)
**Dependencies:** Task 8 completion

---

## Quick Start for Task 8

### Prerequisites

```bash
# Install ADK
pip install google-adk

# Verify installation
python -c "import google.adk; print(google.adk.__version__)"

# Set up environment
export GOOGLE_CLOUD_PROJECT=your-project-id
export GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json
export SRE_BACKEND_API_KEY=your-backend-api-key
```

### Day 1: Setup (4 hours)

1. Create `gcp_agent/` directory structure
2. Implement `openapi_loader.py` utility
3. Test with k8s backend

### Day 2: Agents (6 hours)

1. Convert k8s_agent to ADK
2. Convert logs_agent to ADK
3. Convert metrics_agent to ADK
4. Convert runbooks_agent to ADK

### Day 3: Coordinator (6 hours)

1. Create coordinator with sub-agents
2. Test delegation pattern
3. Verify tool routing

### Day 4: Testing (4 hours)

1. Create Runner
2. End-to-end tests
3. Compare with AWS version

---

## Resources

### Official Documentation
- [ADK Documentation](https://google.github.io/adk-docs/)
- [OpenAPI Tools](https://google.github.io/adk-docs/tools-custom/openapi-tools/)
- [MCP Tools](https://google.github.io/adk-docs/tools/mcp-tools/)
- [API Reference](https://google.github.io/adk-docs/api-reference/)

### Sample Repositories
- [ADK Samples](https://github.com/google/adk-samples)
- [ADK Python](https://github.com/google/adk-python)
- [GitHub Agent Example](https://github.com/arjunprabhulal/adk-github-agent)

### Related Docs
- [Model Context Protocol](https://modelcontextprotocol.io/)
- [OpenAPI 3.0 Spec](https://spec.openapis.org/oas/v3.0.3)

---

## Contact

For questions about this research or implementation:

1. Review the documentation in order:
   - TASK_7_SUMMARY.md (overview)
   - ADK_API_PATTERNS.md (technical details)
   - mcp_poc.py (code examples)
   - TASK_8_UPDATED_PLAN.md (next steps)

2. Check the existing SRE agent documentation:
   - `../docs/gcp_migration/` (previous research)
   - `../README.md` (project overview)
   - `../CLAUDE.md` (development context)

---

**Last Updated:** October 31, 2025
**Task:** Task 7 Complete, Task 8 Ready
**Next Action:** Begin Task 8 implementation
