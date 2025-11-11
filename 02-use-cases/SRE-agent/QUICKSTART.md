# SRE Agent Quick Start Guide

## For Stakeholders and First-Time Users

This guide gets you up and running with the SRE Agent in under 10 minutes, with a focus on using the ADK Web browser interface for visual investigation monitoring.

## What is the SRE Agent

The SRE Agent is an AI-powered multi-agent system that helps Site Reliability Engineers investigate infrastructure issues. It automatically:

- Checks Kubernetes pod status and health
- Analyzes application logs for errors
- Monitors performance metrics (CPU, memory, latency)
- Executes operational runbooks

## Two Ways to Use the SRE Agent

### 1. ADK Web Browser UI (Recommended for Beginners)

- **Visual interface** at <http://localhost:8000>
- **Real-time traces** showing what the agent is doing
- **Interactive chat** for asking questions
- **Best for**: Demos, learning, visual debugging

### 2. Command Line Interface (CLI)

- **Terminal-based** for automation
- **File output** for reports and logs
- **Production-ready** for real incidents
- **Best for**: Production use, CI/CD, scripting

## Prerequisites

Before starting, ensure you have:

- ✅ Python 3.12 or higher installed
- ✅ Access to a terminal/command line
- ✅ Backend servers running (or know how to start them)
- ✅ Environment configured (`.env` file set up)

## Quick Start: ADK Web Browser UI

### Step 1: Start Backend Servers

**IMPORTANT**: For local development, enable LOCAL_DEV_MODE to run without AWS credentials:

```bash
cd backend

# Set LOCAL_DEV_MODE (required for local development)
export LOCAL_DEV_MODE=true

# Start backend servers
./scripts/start_demo_backend.sh
```

**Expected output:**

```text
🚀 Starting SRE Agent Demo Backend...
🌐 Running without SSL (HTTP mode)
📊 Starting FastAPI servers...
🏗️  Starting Kubernetes API server on port 8011...
📋 Starting Logs API server on port 8012...
📈 Starting Metrics API server on port 8013...
📚 Starting Runbooks API server on port 8014...
✅ Demo backend started successfully!
```

**Note**: The backend servers serve synthetic demo data from JSON files. No cloud credentials (AWS or GCP) are required for backend servers when LOCAL_DEV_MODE is enabled.

Leave this terminal window open - the servers need to keep running.

### Step 2: Start ADK Web

Open a **new terminal** window and run:

```bash
# IMPORTANT: Must run from parent directory! So from SRE-agent root
cd ../

# Start ADK Web
adk web
```

**Expected output:**

```text
Starting ADK web server on http://localhost:8000
Discovered agents: sre_agent (sre_agent/agent.py)
```

### Step 3: Open Browser

Open your web browser and navigate to:

```text
http://localhost:8000
```

You should see the ADK Web interface with:

- Agent dropdown at the top
- Chat input box at the bottom
- Events tab for viewing traces

### Step 4: Run Your First Investigation

1. **Select Agent**: Choose "sre_agent" from the dropdown menu
2. **Enter Query**: Type in the chat box:

   ```text
   Check pod status in the production namespace
   ```

3. **Submit**: Press Enter or click Send
4. **View Results**: See the investigation report in the chat
5. **Inspect Trace**: Click the "Events" tab to see:
   - Tool calls made by the agent
   - Execution timeline
   - Performance metrics

**Typical response time:** 3-6 seconds

## Example Investigations to Try

### Check Infrastructure Health

```text
What is the health status of all pods in the cluster?
```

### Investigate Errors

```text
Find all error logs from the api-service in the last hour
```

### Analyze Performance

```text
Show me CPU and memory usage for the frontend pods
```

### Multi-Step Investigation

```text
The payment service is slow. Investigate and tell me what's wrong.
```

## Understanding the Interface

### Chat Tab

- Shows conversation history
- Displays investigation results
- Allows follow-up questions in same session

### Events Tab

Shows detailed execution trace:

- **User Message**: Your query
- **Model Request**: AI thinking process
- **Tool Call**: Action taken (e.g., "check_pod_status")
- **Tool Result**: Raw data returned
- **Model Response**: Final synthesized answer

### Performance Metrics

Look for latency numbers in Events tab:

- **Fast**: < 2 seconds
- **Normal**: 2-5 seconds
- **Slow**: > 5 seconds (may indicate backend issues)

## Quick Start: Command Line Interface (CLI)

If you prefer the terminal or need to automate investigations:

```bash
# Navigate to SRE-agent directory
cd /path/to/SRE-agent

# Run single investigation
uv run sre-agent --prompt "Check pod status" --provider vertex-ai

# Start interactive session
uv run sre-agent --interactive
```

**Available CLI commands:**

- `/help` - Show available commands
- `/agents` - List specialist agents
- `/history` - View conversation history
- `/exit` - Exit the session

## Common Issues and Solutions

### "Unable to locate credentials" / Backend Servers Won't Start

**Problem:** Backend servers fail with "NoCredentialsError" or "Unable to locate credentials"

**Solution:**

The backend servers need LOCAL_DEV_MODE enabled for local development:

```bash
# Option 1: Set environment variable (temporary)
export LOCAL_DEV_MODE=true
./scripts/start_demo_backend.sh

# Option 2: Add to .env file (permanent)
echo "LOCAL_DEV_MODE=true" >> sre_agent/.env
./scripts/start_demo_backend.sh
```

**Why this happens**: Backend servers were originally configured for AWS production deployments. LOCAL_DEV_MODE bypasses AWS credential checks and uses a local API key instead.

**Important**: Never set LOCAL_DEV_MODE=true in production environments. This setting is for local development only.

### "No agents discovered" in ADK Web

**Problem:** Agent dropdown is empty

**Solution:**

```bash
# Make sure you're in the correct directory
pwd  # Should show /path/to/02-use-cases

# Not inside SRE-agent/ - that's wrong!
cd ..  # Go up one level if needed
adk web  # Try again
```

### "Backend connection refused"

**Problem:** Investigation fails with connection error

**Solution:**

```bash
# Check if backend servers are running
ps aux | grep "python.*server.py"

# If not running, start them:
cd /path/to/SRE-agent
./scripts/start_demo_backend.sh
```

### "GOOGLE_CLOUD_PROJECT not set"

**Problem:** ADK Web won't start

**Solution:**

```bash
# Edit environment file
nano sre_agent/.env

# Add this line (replace with your actual project):
GOOGLE_CLOUD_PROJECT=your-gcp-project-id

# Save and try again
```

### Investigation is Slow (> 10 seconds)

**Possible causes:**

- Backend servers overloaded
- Network latency
- Complex query requiring multiple tools

**Solutions:**

- Restart backend servers
- Simplify your query
- Check system resources (CPU, memory)

### Running Individual Backend Servers Manually

**Problem:** You want to start individual backend servers instead of using the startup script

**Solution:**

If you need to run individual backend servers manually (e.g., for debugging), you **must** provide the `--host` and `--port` arguments:

```bash
# IMPORTANT: Set LOCAL_DEV_MODE first for local development
export LOCAL_DEV_MODE=true

# Example: Start only the Kubernetes server
python backend/servers/k8s_server.py --host localhost --port 8011

# Example: Start only the logs server
python backend/servers/logs_server.py --host localhost --port 8012

# Example: Start only the metrics server
python backend/servers/metrics_server.py --host localhost --port 8013

# Example: Start only the runbooks server
python backend/servers/runbooks_server.py --host localhost --port 8014
```

**Notes:**
- The `--host` and `--port` arguments are mandatory
- LOCAL_DEV_MODE must be set to run without AWS credentials
- For normal use, prefer the startup script `./scripts/start_demo_backend.sh` which handles everything automatically

## Tips for Effective Investigations

### Be Specific

❌ Bad: "Check everything"
✅ Good: "Check pod status in production namespace"

### Ask Follow-Up Questions

After initial investigation, you can refine:

```text
1. Initial: "Why is the API slow?"
2. Follow-up: "What are the error logs showing?"
3. Follow-up: "Check CPU usage for api-service pods"
```

### Use Natural Language

The agent understands conversational queries:

- "What's wrong with the payment service?"
- "Show me recent errors in production"
- "Is there a runbook for database connection issues?"

### Check the Events Tab

When something unexpected happens:

1. Click Events tab
2. Look at each tool call
3. Check if tool results contain errors
4. Identify where the investigation went wrong

## Next Steps

### For Developers

- Read full documentation: `docs/adk_web_usage.md`
- Explore integration tests: `tests/integration/test_adk_web_integration.py`
- Learn about architecture: `docs/gcp_migration/task_adk_web_research/`

### For Operators

- Set up monitoring: Configure alerts based on investigation results
- Automate common checks: Use CLI in scripts
- Customize responses: Edit user preferences in `scripts/user_config.yaml`

### For Managers

- Demo to team: Use ADK Web to show agent capabilities
- Review investigation reports: Check saved markdown files in output directory
- Evaluate ROI: Track time saved compared to manual investigations

## ADK Web vs CLI: When to Use Which?

| Use Case | Recommended Interface |
|----------|----------------------|
| Learning how the agent works | ADK Web |
| Demonstrating to stakeholders | ADK Web |
| Debugging agent behavior | ADK Web |
| Performance profiling | ADK Web |
| Production incident response | CLI |
| Automated monitoring scripts | CLI |
| CI/CD integration | CLI |
| Long investigations (>10 min) | CLI |
| Generating file reports | CLI |

## Getting Help

### Documentation

- **ADK Web Usage**: `docs/adk_web_usage.md`
- **System Architecture**: `docs/system-components.md`
- **Configuration Guide**: `docs/configuration.md`
- **Example Use Cases**: `docs/example-use-cases.md`

### Troubleshooting

- Check logs in terminal windows
- Review `CLAUDE.md` for project context
- Search for error messages in documentation

### Support

- Open GitHub issue: <https://github.com/awslabs/amazon-bedrock-agentcore-samples>
- Review existing issues for similar problems
- Include error messages and logs when reporting issues

## Appendix: Environment Setup

If starting completely from scratch, follow these steps:

### 1. Install Python and UV

```bash
# Install Python 3.12+ (check your OS documentation)
python3 --version  # Should show 3.12 or higher

# Install UV package manager
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. Clone Repository

```bash
git clone https://github.com/awslabs/amazon-bedrock-agentcore-samples
cd amazon-bedrock-agentcore-samples/02-use-cases/SRE-agent
```

### 3. Install Dependencies

```bash
# Create virtual environment
uv venv --python 3.12
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install SRE Agent
uv pip install -e .
```

### 4. Configure Environment

```bash
# Copy example environment file
cp sre_agent/.env.example sre_agent/.env

# Edit .env file and add required values
nano sre_agent/.env

# Required for local development:
# LOCAL_DEV_MODE=true  (enables backend servers without AWS credentials)

# Required for ADK Web:
# GOOGLE_CLOUD_PROJECT=your-gcp-project-id
# VERTEX_AI_LOCATION=us-central1
# GEMINI_MODEL=gemini-2.5-flash
```

### 5. Generate OpenAPI Specs

```bash
BACKEND_DOMAIN=localhost ./backend/openapi_specs/generate_specs.sh
```

### 6. Start Using

Follow [Quick Start: ADK Web Browser UI](#quick-start-adk-web-browser-ui) above

## Summary

You now have:

- ✅ ADK Web browser interface running
- ✅ Backend servers providing demo data
- ✅ Ability to run investigations visually
- ✅ Understanding of how to troubleshoot issues

**Start your first investigation now** by opening <http://localhost:8000> and asking: "Check the health of all pods in the cluster"

Happy investigating!
