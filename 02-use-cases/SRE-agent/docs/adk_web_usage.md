# Using ADK Web for SRE Agent Development

## Overview

ADK Web is a browser-based development UI for Google Cloud's Agent Development Kit (ADK). It provides visual debugging, real-time trace inspection, and interactive testing of the SRE Agent system.

This guide explains how to use ADK Web alongside the production CLI for the SRE Agent project.

## Quick Start

### Prerequisites

1. **Environment Configuration**
   - `GOOGLE_CLOUD_PROJECT` set in `sre_agent/.env`
   - `VERTEX_AI_LOCATION` configured (defaults to us-central1)
   - `GEMINI_MODEL` configured (defaults to gemini-2.0-flash)
   - GCP credentials configured (Application Default Credentials)

2. **Backend Servers Running**
   ```bash
   # Start backend servers in separate terminal
   cd backend
   python app.py
   # Servers run on ports 8001-8004
   ```

3. **Dependencies Installed**
   ```bash
   # Install all dependencies including google-adk
   uv sync
   ```

### Starting ADK Web

```bash
# IMPORTANT: Must run from parent directory, not inside sre_agent/
cd /path/to/02-use-cases

# Start ADK Web
adk web

# Expected output:
# Starting ADK web server on http://localhost:8000
# Discovered agents: sre_agent (sre_agent/agent.py)
```

Open your browser to http://localhost:8000

## Running Investigations

### Step-by-Step Workflow

1. **Select Agent**: Choose "sre_agent" from the dropdown menu
2. **Enter Query**: Type your investigation query in the chat interface
   - Example: "Check pod status in production namespace"
   - Example: "Analyze error logs from api-service"
   - Example: "Show CPU metrics for frontend pods"
3. **View Response**: See the investigation results in the chat
4. **Inspect Traces**: Click the "Events" tab to see execution details

### Example Investigation

**Query:** "Check pod status in production namespace"

**Response:** Investigation report showing pod names, statuses, and any issues detected

**Events Timeline:**
- User Message (0ms)
- Model Request (50ms)
- Tool Call: `run_sre_investigation` (3,200ms)
- Tool Result: "Investigation Report: Found 5 pods..."
- Model Response (150ms)

Total latency: ~3.4 seconds

## Understanding the Event Timeline

The Events tab provides detailed execution traces:

### Event Types

1. **User Message**
   - Your input query
   - Timestamp when query was submitted

2. **Model Request**
   - Shows which model was invoked (gemini-2.0-flash)
   - Includes prompt sent to model
   - Displays latency for model inference

3. **Tool Call**
   - Tool name: `run_sre_investigation`
   - Parameters: `{"query": "your query here"}`
   - Latency: 3-5 seconds (full LangGraph execution)
   - This wraps the entire multi-agent workflow

4. **Tool Result**
   - Investigation report from LangGraph backend
   - Shows complete investigation findings
   - Includes routing decisions and agent outputs

5. **Model Response**
   - Final synthesized answer
   - Formatted response to user

### Performance Profiling

Use the Events tab to identify bottlenecks:
- **Model latency**: Typically 50-200ms
- **Tool execution**: 3-5 seconds for full investigation
- **Backend calls**: Individual MCP tool calls within investigation
- **Total response time**: Usually 3-6 seconds

## When to Use ADK Web vs CLI

### Use ADK Web (`adk web`) For:

✅ **Visual Debugging During Development**
- See exactly which tools are being called
- Inspect tool parameters and return values
- Understand agent decision flow

✅ **Performance Profiling**
- Identify slow operations
- Optimize tool call patterns
- Measure latency per component

✅ **Team Collaboration**
- Share investigation traces via screenshots
- Demo agent capabilities to stakeholders
- Explain multi-agent behavior visually

✅ **Testing New Features**
- Quickly iterate on agent prompts
- Test tool integrations interactively
- Validate error handling

### Use CLI (`uv run sre-agent`) For:

✅ **Production Investigations**
- Real incident response
- Automated monitoring scripts
- Scheduled investigations

✅ **Long-Running Operations**
- Investigations taking >10 minutes
- Batch processing multiple queries
- Complex multi-step investigations

✅ **CI/CD Integration**
- Automated testing pipelines
- Deployment validation scripts
- Regression testing

✅ **File Output**
- Saving investigation reports to disk
- Generating structured JSON output
- Logging to monitoring systems

## Dual-Interface Architecture

Both interfaces use the **same backend**:

```
ADK Web Path:
Browser → adk web (localhost:8000) → sre_agent/agent.py → LangGraph → Results

CLI Path:
Terminal → uv run sre-agent → multi_agent_langgraph.py → LangGraph → Results
```

**Key Point:** Both paths execute identical LangGraph orchestration and produce equivalent results.

## Known Limitations

### 1. State Isolation
- ADK Web sessions don't persist across browser refreshes
- Each session gets a unique session ID: `adk-web-{pid}`
- Conversation history is not saved between restarts

**Workaround:** Use CLI for multi-session conversations that need persistence

### 2. No CLI History Access
- Cannot load previous CLI conversation state into ADK Web
- Memory system is shared, but session context is isolated

**Workaround:** Use same interface for continued conversations

### 3. Timeout Handling
- Default timeout: 60 seconds per tool call
- Long investigations may timeout in ADK Web

**Workaround:**
- Increase timeout in `sre_agent/agent.py`
- Use CLI for long investigations

### 4. Backend Dependency
- Must manually start backend servers before using ADK Web
- If backends are down, investigations will fail

**Workaround:**
- Start backends in separate terminal
- Verify backends are running: `ps aux | grep "python app.py"`

### 5. LangGraph Features Not Visible
- Supervisor routing decisions not shown in Events tab
- State transitions in graph are hidden
- Intermediate agent results are collapsed

**Workaround:** Use LangGraph tracing tools for detailed state inspection

## Troubleshooting

### "No agents discovered"

**Symptom:** ADK Web starts but shows empty agent dropdown

**Cause:** Running from wrong directory or `root_agent` not defined

**Solution:**
```bash
# Verify you're in parent directory
pwd  # Should end with /02-use-cases

# Check agent.py exists
ls sre_agent/agent.py

# Verify root_agent is defined
grep "root_agent = " sre_agent/agent.py
```

### "Backend connection refused"

**Symptom:** Investigations fail with connection errors

**Cause:** Backend servers not running

**Solution:**
```bash
# Check if backends are running
ps aux | grep "python app.py"

# Start backends if needed
cd backend
python app.py
```

### "GOOGLE_CLOUD_PROJECT not set"

**Symptom:** ADK Web fails to start with environment error

**Cause:** GCP project ID not configured in `.env`

**Solution:**
```bash
# Edit sre_agent/.env
echo "GOOGLE_CLOUD_PROJECT=your-actual-project-id" >> sre_agent/.env

# Verify configuration
grep GOOGLE_CLOUD_PROJECT sre_agent/.env
```

### "Investigation timeout"

**Symptom:** Long investigations timeout after 60 seconds

**Cause:** Default timeout too short

**Solution:** Edit `sre_agent/agent.py` to increase timeout:
```python
# Find this line in create_langgraph_execution_tool()
result = asyncio.wait_for(graph.ainvoke(state), timeout=120)  # Increase from 60 to 120
```

### "ImportError: cannot import Agent"

**Symptom:** ADK Web fails to import Agent class

**Cause:** google-adk package not installed

**Solution:**
```bash
# Verify google-adk is installed
uv pip list | grep google-adk

# Reinstall dependencies if needed
uv sync
```

### "Tool execution failed"

**Symptom:** Investigations complete but show errors in Events tab

**Cause:** Backend API errors or authentication issues

**Solution:**
```bash
# Check backend logs
cd backend
# Look for errors in terminal running app.py

# Verify API key in .env
grep SRE_BACKEND_API_KEY sre_agent/.env
```

## Advanced Usage

### Running Multiple Queries

You can run multiple investigations in the same session:
1. Enter first query and wait for response
2. Enter second query in same chat
3. ADK Web maintains conversation context within session

### Concurrent Testing

Test both interfaces simultaneously:
```bash
# Terminal 1: Start ADK Web
cd 02-use-cases
adk web

# Terminal 2: Run CLI query
cd SRE-agent
uv run sre-agent --prompt "Check logs" --provider vertex-ai
```

Both will work independently without interference.

### Memory System Integration

ADK Web sessions share memory with CLI:
- Memory retrieval works across both interfaces
- User preferences persist
- Investigation history is accessible

**Session IDs:**
- ADK Web: `adk-web-{process_id}`
- CLI: `prompt-{timestamp}` or from `SESSION_ID` env var

## Best Practices

### Development Workflow

1. **Use ADK Web for rapid iteration**
   - Test queries interactively
   - Debug tool call issues
   - Verify agent behavior

2. **Switch to CLI for production testing**
   - Validate full end-to-end flow
   - Test with real authentication
   - Verify output formats

3. **Document findings**
   - Screenshot Events tab for complex traces
   - Save investigation reports from CLI
   - Share traces with team

### Performance Optimization

1. **Profile with ADK Web**
   - Identify slow tool calls
   - Measure model latency
   - Find optimization opportunities

2. **Validate with CLI**
   - Confirm performance improvements
   - Test at scale
   - Measure real-world latency

### Collaboration

1. **Demo to stakeholders**
   - Use ADK Web for live demonstrations
   - Show visual agent workflow
   - Explain multi-agent coordination

2. **Share traces**
   - Screenshot Events timeline
   - Export conversation history
   - Document investigation patterns

## Next Steps

- **Configure GCP Project**: Set `GOOGLE_CLOUD_PROJECT` in `.env`
- **Start Backend Servers**: Run `cd backend && python app.py`
- **Test ADK Web**: Run `adk web` and submit test query
- **Compare with CLI**: Run same query via `uv run sre-agent`
- **Read Implementation Guide**: See `docs/gcp_migration/task_adk_web_research/` for technical details

## Additional Resources

- [ADK Documentation](https://google.github.io/adk-docs/)
- [ADK Web GitHub](https://github.com/google/adk-web)
- [MCP Integration Guide](https://google.github.io/adk-docs/mcp/)
- [Implementation Details](docs/gcp_migration/task_adk_web_research/04_ADK_WEB_IMPLEMENTATION.md)
