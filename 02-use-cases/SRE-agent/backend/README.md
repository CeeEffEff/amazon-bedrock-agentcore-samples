# Backend Demo Infrastructure

This directory contains the complete demo backend infrastructure for SRE Agent testing and development.

## Structure

```text
backend/
├── config_utils.py               # Configuration utilities
├── data/                         # Organized fake data
│   ├── k8s_data/                # Kubernetes mock data
│   ├── logs_data/               # Application logs
│   ├── metrics_data/            # Performance metrics
│   └── runbooks_data/           # Operational procedures
├── openapi_specs/               # API specifications
│   ├── k8s_api.yaml            # Kubernetes API spec
│   ├── logs_api.yaml           # Logs API spec
│   ├── metrics_api.yaml        # Metrics API spec
│   └── runbooks_api.yaml       # Runbooks API spec
├── servers/                     # Mock API implementations
│   ├── k8s_server.py           # Kubernetes API server
│   ├── logs_server.py          # Logs API server
│   ├── metrics_server.py       # Metrics API server
│   ├── runbooks_server.py      # Runbooks API server
│   ├── run_all_servers.py      # Start all servers
│   └── stop_servers.py         # Stop all servers
└── scripts/                    # Operational scripts
    ├── start_demo_backend.sh   # Simplified startup
    └── stop_demo_backend.sh    # Simplified shutdown
```

## Quick Start

### Prerequisites

**IMPORTANT**: For local development, the backend servers require LOCAL_DEV_MODE to be enabled. This bypasses AWS credential requirements since the servers only serve synthetic JSON data.

```bash
# Set LOCAL_DEV_MODE (required for local development)
export LOCAL_DEV_MODE=true

# Or add to your .env file for permanent configuration
echo "LOCAL_DEV_MODE=true" >> ../sre_agent/.env
```

### Simple Startup (Recommended)

```bash
# Ensure LOCAL_DEV_MODE is set (see Prerequisites above)
export LOCAL_DEV_MODE=true

# Start all demo servers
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

### Advanced Startup (Full FastAPI servers)

```bash
# Ensure LOCAL_DEV_MODE is set
export LOCAL_DEV_MODE=true

# Start full-featured servers with FastAPI (run from backend/ directory)
python servers/run_all_servers.py
```

## API Endpoints

When running, the demo backend provides these endpoints:

- **Kubernetes API**: <http://localhost:8011>
- **Logs API**: <http://localhost:8012>
- **Metrics API**: <http://localhost:8013>
- **Runbooks API**: <http://localhost:8014>

## Data Organization

### K8s Data (`data/k8s_data/`)

- `deployments.json` - Deployment status and configurations
- `pods.json` - Pod states and resource usage
- `events.json` - Cluster events and warnings

### Logs Data (`data/logs_data/`)

- `application_logs.json` - Application log entries
- `error_logs.json` - Error-specific log entries

### Metrics Data (`data/metrics_data/`)

- `performance_metrics.json` - Response times, throughput
- `resource_metrics.json` - CPU, memory, disk usage

### Runbooks Data (`data/runbooks_data/`)

- `incident_playbooks.json` - Incident response procedures
- `troubleshooting_guides.json` - Step-by-step guides

## Server Implementations

### Simple HTTP Servers (Default)

Basic Python `http.server` implementations that serve JSON data directly from files.

### FastAPI Servers (Advanced)

Full-featured FastAPI servers with:

- OpenAPI documentation
- Request validation
- Response schemas
- Health endpoints

## OpenAPI Specifications

Complete OpenAPI 3.0 specifications for all APIs:

- Endpoint definitions
- Request/response schemas
- Authentication requirements
- Example data

## Stopping Services

```bash
# Simple method
./scripts/stop_demo_backend.sh

# Advanced method (run from backend/ directory)
python servers/stop_servers.py
```

## Testing

Test individual APIs:

```bash
# Test K8s API
curl http://localhost:8011/health

# Test with specific endpoints
curl http://localhost:8011/api/v1/namespaces/production/pods
curl http://localhost:8012/api/v1/logs/search?query=error
```

## Configuration

The backend uses realistic data scenarios including:

- Failed database pods
- Memory pressure warnings
- Performance degradation patterns
- Common troubleshooting procedures

This provides a comprehensive testing environment for the SRE Agent system.

## Troubleshooting

### "Unable to locate credentials" Error

**Problem**: Backend servers fail to start with error: `NoCredentialsError: Unable to locate credentials`

**Solution**: Enable LOCAL_DEV_MODE for local development:

```bash
# Option 1: Environment variable (temporary)
export LOCAL_DEV_MODE=true
./scripts/start_demo_backend.sh

# Option 2: Add to .env file (permanent)
echo "LOCAL_DEV_MODE=true" >> ../sre_agent/.env
./scripts/start_demo_backend.sh
```

**Why this happens**: Backend servers were originally configured for AWS production deployments with credential provider authentication. LOCAL_DEV_MODE bypasses AWS credential checks and uses a hardcoded API key for local development.

### Servers Not Starting / Port Already in Use

**Problem**: Servers fail to start or show "Address already in use" error

**Solution**:

```bash
# Stop any running backend servers
./scripts/stop_demo_backend.sh

# Wait a moment, then restart
sleep 2
export LOCAL_DEV_MODE=true
./scripts/start_demo_backend.sh
```

### Missing OpenAPI Specs Warnings

**Problem**: Logs show errors about missing OpenAPI spec files (k8s_api.yaml, logs_api.yaml, etc.)

**Solution**: These warnings are non-critical. The servers will still function correctly with default port configurations. The OpenAPI specs are used for production deployments with custom domains. For local development, you can ignore these warnings.

## Production Deployment

For production environments:

1. **Never set LOCAL_DEV_MODE=true** in production
2. Configure AWS credentials through IAM roles
3. Use SSL certificates with proper domain names
4. Configure the AWS Bedrock AgentCore credential provider
5. Follow the main README.md deployment guide
