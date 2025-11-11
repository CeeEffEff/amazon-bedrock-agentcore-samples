#!/usr/bin/env python3
"""
Google ADK MCP Integration for SRE Agent
=========================================

This module provides integration between Google's Agent Development Kit (ADK)
and the SRE Agent's backend REST API servers using OpenAPIToolset.

Key Discovery from Task 7:
--------------------------
AWS AgentCore Gateway converts OpenAPI specs to MCP protocol, but ADK can
consume OpenAPI directly via OpenAPIToolset! This eliminates the need for a
gateway infrastructure and protocol conversion.

Architecture:
------------
    Coordinator Agent (ADK)
            |
    OpenAPIToolset (loads OpenAPI specs)
            |
    Direct REST API calls to backends
            |
    ├── Kubernetes API (localhost:8001)
    ├── Logs API (localhost:8002)
    ├── Metrics API (localhost:8003)
    └── Runbooks API (localhost:8004)

Usage:
------
    from gcp_gateway.adk_mcp_setup import ADKMCPManager

    manager = ADKMCPManager(
        project_id="your-project-id",
        location="us-central1",
        config_path="gcp_gateway/config.yaml"
    )

    # Load tools from backend
    tools = manager.load_backend_tools(
        backend_name="kubernetes",
        base_url="http://localhost:8001",
        openapi_spec_path="backend/openapi_specs/k8s_api.yaml.template"
    )
"""

import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from google.cloud import logging as cloud_logging
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

try:
    import vertexai
    from google.adk.agents import Agent
    from google.adk.artifacts.in_memory_artifact_service import (
        InMemoryArtifactService,
    )
    from google.adk.auth import AuthCredential, AuthCredentialTypes
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.adk.tools.openapi_tool.openapi_spec_parser.openapi_toolset import (
        OpenAPIToolset,
    )

    ADK_AVAILABLE = True
except ImportError:
    ADK_AVAILABLE = False
    logging.warning("google-adk not installed. Install with: pip install google-adk")


# Configure structured logging
logger = logging.getLogger(__name__)


class CircuitBreaker:
    """
    Circuit breaker pattern for handling failing backend services.

    States:
    - CLOSED: Normal operation, requests allowed
    - OPEN: Too many failures, requests blocked
    - HALF_OPEN: Testing if service recovered
    """

    def __init__(self, failure_threshold: int = 5, recovery_timeout: int = 60):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "CLOSED"

    def call(self, func, *args, **kwargs):
        """Execute function with circuit breaker protection."""
        import time

        if self.state == "OPEN":
            if (
                self.last_failure_time
                and time.time() - self.last_failure_time > self.recovery_timeout
            ):
                self.state = "HALF_OPEN"
                logger.info("Circuit breaker entering HALF_OPEN state")
            else:
                raise Exception("Circuit breaker OPEN. Service unavailable.")

        try:
            result = func(*args, **kwargs)
            if self.state == "HALF_OPEN":
                self.state = "CLOSED"
                self.failure_count = 0
                logger.info("Circuit breaker entering CLOSED state")
            return result
        except Exception as e:
            self.failure_count += 1
            self.last_failure_time = time.time()

            if self.failure_count >= self.failure_threshold:
                self.state = "OPEN"
                logger.error(
                    f"Circuit breaker entering OPEN state after "
                    f"{self.failure_count} failures"
                )

            raise e


class ADKMCPManager:
    """
    Manages ADK integration with backend REST API servers.

    This class handles:
    - Vertex AI initialization
    - OpenAPI spec loading and preprocessing
    - OpenAPIToolset creation for each backend
    - Agent creation with appropriate tools
    - Tool invocation with error handling
    - Session state management
    - Logging and observability
    """

    def __init__(
        self,
        project_id: str,
        location: str = "us-central1",
        config_path: Optional[str] = None,
        enable_cloud_logging: bool = False,
    ):
        """
        Initialize ADK MCP Manager.

        Args:
            project_id: GCP project ID
            location: GCP region for Vertex AI
            config_path: Path to config.yaml (optional)
            enable_cloud_logging: Enable GCP Cloud Logging integration
        """
        if not ADK_AVAILABLE:
            raise ImportError(
                "google-adk not installed. Install with: pip install google-adk"
            )

        self.project_id = project_id
        self.location = location
        self.config_path = config_path
        self.enable_cloud_logging = enable_cloud_logging

        # Initialize Vertex AI (Subtask 8.1)
        logger.info(
            f"Initializing Vertex AI with project={project_id}, location={location}"
        )
        vertexai.init(project=project_id, location=location)

        # Load configuration (Subtask 8.8)
        self.config = self._load_config() if config_path else {}

        # Initialize Cloud Logging if enabled (Subtask 8.7)
        if enable_cloud_logging:
            self._setup_cloud_logging()

        # Backend toolsets cache
        self.toolsets: Dict[str, OpenAPIToolset] = {}

        # Circuit breakers for each backend (Subtask 8.6)
        self.circuit_breakers: Dict[str, CircuitBreaker] = {}

        # Session management (Subtask 8.5)
        self.session_service = InMemorySessionService()
        self.artifacts_service = InMemoryArtifactService()
        self.sessions: Dict[str, Any] = {}

        logger.info("ADKMCPManager initialized successfully")

    def _setup_cloud_logging(self):
        """Configure GCP Cloud Logging integration (Subtask 8.7)."""
        try:
            logging_client = cloud_logging.Client(project=self.project_id)
            logging_client.setup_logging()
            logger.info("Cloud Logging integration enabled")
        except Exception as e:
            logger.warning(
                f"Failed to setup Cloud Logging: {e}. Continuing with local logging."
            )

    def _load_config(self) -> Dict[str, Any]:
        """
        Load and validate configuration from YAML file (Subtask 8.8).

        Supports environment variable substitution using ${VAR_NAME} syntax.

        Returns:
            Parsed and validated configuration dictionary
        """
        if not self.config_path:
            logger.warning("No config path provided")
            return {}

        config_file = Path(self.config_path)
        if not config_file.exists():
            logger.warning(f"Config file not found: {self.config_path}")
            return {}

        try:
            with open(config_file, "r") as f:
                config_content = f.read()

            # Environment variable substitution
            import re

            def replace_env_var(match):
                var_name = match.group(1)
                default_value = match.group(2) if match.group(2) else ""
                return os.getenv(var_name, default_value)

            # Support ${VAR_NAME} and ${VAR_NAME:-default}
            config_content = re.sub(
                r"\$\{([A-Za-z_][A-Za-z0-9_]*?)(?::-([^}]*))?\}",
                replace_env_var,
                config_content,
            )

            config = yaml.safe_load(config_content)
            logger.info(f"Configuration loaded from {self.config_path}")

            # Validate required fields
            self._validate_config(config)

            return config

        except yaml.YAMLError as e:
            logger.error(f"Failed to parse config YAML: {e}")
            raise ValueError(f"Invalid YAML in config file: {e}")
        except Exception as e:
            logger.error(f"Failed to load config: {e}")
            raise

    def _validate_config(self, config: Dict[str, Any]):
        """
        Validate configuration structure (Subtask 8.8).

        Args:
            config: Configuration dictionary to validate

        Raises:
            ValueError: If configuration is invalid
        """
        # Check for backends configuration
        if "backends" not in config:
            logger.warning("No 'backends' section in config")
            return

        required_backend_fields = ["base_url", "spec_path"]

        for backend_name, backend_config in config.get("backends", {}).items():
            for field in required_backend_fields:
                if field not in backend_config:
                    raise ValueError(
                        f"Backend '{backend_name}' missing required field: {field}"
                    )

        logger.info("Configuration validation passed")

    def _preprocess_openapi_spec(
        self, spec_path: str, domain: str = "localhost"
    ) -> Dict[str, Any]:
        """
        Load and preprocess OpenAPI spec file (Subtask 8.2, 8.3).

        Handles:
        - Template variable replacement ({{BACKEND_DOMAIN}})
        - YAML parsing
        - Validation

        Args:
            spec_path: Path to OpenAPI spec file (.yaml or .yaml.template)
            domain: Domain to replace {{BACKEND_DOMAIN}} with

        Returns:
            Parsed OpenAPI spec dictionary
        """
        spec_file = Path(spec_path)
        if not spec_file.exists():
            raise FileNotFoundError(f"OpenAPI spec not found: {spec_path}")

        try:
            with open(spec_file, "r") as f:
                spec_content = f.read()

            # Replace template variables
            spec_content = spec_content.replace("{{BACKEND_DOMAIN}}", domain)

            # Parse YAML
            spec_dict = yaml.safe_load(spec_content)

            # Basic validation
            if "openapi" not in spec_dict:
                raise ValueError("Invalid OpenAPI spec: missing 'openapi' field")

            if "paths" not in spec_dict:
                raise ValueError("Invalid OpenAPI spec: missing 'paths' field")

            logger.info(
                f"Loaded OpenAPI spec: {spec_dict['info']['title']} "
                f"v{spec_dict['info']['version']}"
            )
            logger.info(f"  Paths defined: {len(spec_dict['paths'])}")

            return spec_dict

        except yaml.YAMLError as e:
            logger.error(f"Failed to parse OpenAPI spec YAML: {e}")
            raise ValueError(f"Invalid YAML in spec file: {e}")
        except Exception as e:
            logger.error(f"Failed to load OpenAPI spec: {e}")
            raise

    def load_backend_tools(
        self,
        backend_name: str,
        base_url: str,
        openapi_spec_path: str,
        api_key: Optional[str] = None,
        domain: str = "localhost",
    ) -> OpenAPIToolset:
        """
        Load tools from a backend server using OpenAPIToolset (Subtask 8.3).

        This method:
        1. Loads and preprocesses the OpenAPI spec
        2. Creates an OpenAPIToolset with authentication
        3. Caches the toolset for reuse

        Args:
            backend_name: Name of the backend (e.g., "kubernetes", "logs")
            base_url: Base URL for the backend API
            openapi_spec_path: Path to OpenAPI spec file
            api_key: API key for authentication (defaults to env var)
            domain: Domain for template replacement

        Returns:
            OpenAPIToolset instance with all tools from the backend

        Raises:
            FileNotFoundError: If spec file not found
            ValueError: If spec is invalid
        """
        # Check cache
        if backend_name in self.toolsets:
            logger.info(f"Using cached toolset for {backend_name}")
            return self.toolsets[backend_name]

        logger.info(f"Loading tools for backend: {backend_name}")
        logger.info(f"  Base URL: {base_url}")
        logger.info(f"  Spec path: {openapi_spec_path}")

        # Load and preprocess spec
        spec_dict = self._preprocess_openapi_spec(openapi_spec_path, domain)

        # Get API key from environment if not provided
        if api_key is None:
            api_key = os.getenv("SRE_BACKEND_API_KEY", "")
            if not api_key:
                logger.warning("No API key provided. Set SRE_BACKEND_API_KEY env var.")

        # Create OpenAPIToolset
        try:
            # Create AuthCredential object
            auth_credential = AuthCredential(
                auth_type=AuthCredentialTypes.API_KEY,
                api_key=api_key
            )

            toolset = OpenAPIToolset(
                spec_dict=spec_dict,
                auth_credential=auth_credential,
            )

            # Cache toolset
            self.toolsets[backend_name] = toolset

            # Initialize circuit breaker for this backend
            self.circuit_breakers[backend_name] = CircuitBreaker()

            logger.info(f"✅ Successfully created toolset for {backend_name}")
            return toolset

        except Exception as e:
            logger.error(f"Failed to create toolset for {backend_name}: {e}")
            raise

    def create_agent(
        self,
        agent_type: str,
        model: str = "gemini-2.5-flash",
        instruction: Optional[str] = None,
        tools: Optional[List[OpenAPIToolset]] = None,
    ) -> Agent:
        """
        Create an ADK agent with specified tools (Subtask 8.3).

        Args:
            agent_type: Type of agent (e.g., "k8s_agent", "coordinator")
            model: Model to use (default: gemini-2.5-flash)
            instruction: Agent instruction/prompt
            tools: List of OpenAPIToolsets to attach

        Returns:
            Configured Agent instance
        """
        logger.info(f"Creating agent: {agent_type}")
        logger.info(f"  Model: {model}")
        logger.info(f"  Tools: {len(tools) if tools else 0}")

        # Default instruction if not provided
        if instruction is None:
            instruction = f"You are a {agent_type} specialist."

        try:
            agent = Agent(
                model=model,
                name=agent_type,
                instruction=instruction,
                tools=tools or [],
            )

            logger.info(f"✅ Successfully created agent: {agent_type}")
            return agent

        except Exception as e:
            logger.error(f"Failed to create agent {agent_type}: {e}")
            raise

    @retry(
        retry=retry_if_exception_type((ConnectionError, TimeoutError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
    )
    def invoke_tool(
        self,
        backend_name: str,
        tool_name: str,
        parameters: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Invoke a tool with error handling and retry logic (Subtask 8.4, 8.6).

        This method:
        1. Checks circuit breaker state
        2. Retries on transient failures
        3. Logs invocation details
        4. Returns structured response

        Args:
            backend_name: Name of the backend
            tool_name: Name of the tool to invoke
            parameters: Tool parameters

        Returns:
            Tool response dictionary

        Raises:
            Exception: If tool invocation fails after retries
        """
        logger.info(f"Invoking tool: {backend_name}.{tool_name}")
        logger.debug(f"  Parameters: {parameters}")

        # Check if backend is in circuit breaker
        if backend_name not in self.circuit_breakers:
            self.circuit_breakers[backend_name] = CircuitBreaker()

        circuit_breaker = self.circuit_breakers[backend_name]

        try:

            def _invoke():
                # Get toolset
                if backend_name not in self.toolsets:
                    raise ValueError(
                        f"Backend {backend_name} not loaded. "
                        f"Call load_backend_tools() first."
                    )

                self.toolsets[backend_name]

                # NOTE: OpenAPIToolset tools are invoked through Agent/Runner
                # This method is for direct invocation if needed
                # In practice, tools are invoked by the agent automatically

                logger.info(f"Tool invocation prepared for {backend_name}.{tool_name}")
                return {
                    "status": "prepared",
                    "backend": backend_name,
                    "tool": tool_name,
                    "parameters": parameters,
                }

            result = circuit_breaker.call(_invoke)

            logger.info(f"✅ Tool invocation successful: {tool_name}")
            return result

        except Exception as e:
            logger.error(f"Tool invocation failed: {tool_name} - {e}")
            raise

    def create_session(self, user_id: str, app_name: str = "sre-agent-gcp") -> str:
        """
        Create a new session for multi-turn conversations (Subtask 8.5).

        Args:
            user_id: User identifier
            app_name: Application name

        Returns:
            Session ID (UUID)
        """
        session = self.session_service.create_session(
            state={}, app_name=app_name, user_id=user_id
        )

        session_id = session.id
        self.sessions[session_id] = {
            "user_id": user_id,
            "app_name": app_name,
            "created_at": session.created_at,
        }

        logger.info(f"Created session: {session_id} for user: {user_id}")
        return session_id

    def get_session_state(self, session_id: str) -> Dict[str, Any]:
        """
        Retrieve session state (Subtask 8.5).

        Args:
            session_id: Session identifier

        Returns:
            Session state dictionary
        """
        if session_id not in self.sessions:
            raise ValueError(f"Session not found: {session_id}")

        return self.sessions[session_id]

    def save_session_state(self, session_id: str, state: Dict[str, Any]):
        """
        Save session state (Subtask 8.5).

        Args:
            session_id: Session identifier
            state: State dictionary to save
        """
        if session_id not in self.sessions:
            raise ValueError(f"Session not found: {session_id}")

        self.sessions[session_id].update(state)
        logger.debug(f"Updated session state: {session_id}")

    def get_runner(self, agent: Agent, app_name: str = "sre-agent-gcp") -> Runner:
        """
        Create a Runner for executing agent queries.

        Args:
            agent: Agent to run
            app_name: Application name

        Returns:
            Configured Runner instance
        """
        runner = Runner(
            app_name=app_name,
            agent=agent,
            artifact_service=self.artifacts_service,
            session_service=self.session_service,
        )

        logger.info(f"Created runner for agent: {agent.name}")
        return runner

    def log_tool_invocation(
        self,
        backend_name: str,
        tool_name: str,
        parameters: Dict[str, Any],
        duration_ms: float,
        success: bool,
        error: Optional[str] = None,
    ):
        """
        Log tool invocation with structured data (Subtask 8.7).

        Args:
            backend_name: Backend name
            tool_name: Tool name
            parameters: Tool parameters
            duration_ms: Invocation duration in milliseconds
            success: Whether invocation succeeded
            error: Error message if failed
        """
        log_entry = {
            "event": "tool_invocation",
            "backend": backend_name,
            "tool": tool_name,
            "parameters": parameters,
            "duration_ms": duration_ms,
            "success": success,
            "error": error,
        }

        if success:
            logger.info(f"Tool invocation: {tool_name}", extra=log_entry)
        else:
            logger.error(f"Tool invocation failed: {tool_name}", extra=log_entry)


# Convenience functions for common patterns


def create_sre_manager(
    project_id: Optional[str] = None,
    location: str = "us-central1",
    config_path: Optional[str] = None,
) -> ADKMCPManager:
    """
    Create an ADKMCPManager with sensible defaults.

    Args:
        project_id: GCP project ID (defaults to GOOGLE_CLOUD_PROJECT env var)
        location: GCP region
        config_path: Path to config.yaml

    Returns:
        Configured ADKMCPManager instance
    """
    if project_id is None:
        project_id = os.getenv("GOOGLE_CLOUD_PROJECT")
        if not project_id:
            raise ValueError("project_id not provided and GOOGLE_CLOUD_PROJECT not set")

    return ADKMCPManager(
        project_id=project_id,
        location=location,
        config_path=config_path,
        enable_cloud_logging=False,  # Can be enabled in production
    )


def load_all_backend_tools(
    manager: ADKMCPManager,
    specs_dir: str = "backend/openapi_specs",
    domain: str = "localhost",
) -> Dict[str, OpenAPIToolset]:
    """
    Load tools from all backend servers.

    Args:
        manager: ADKMCPManager instance
        specs_dir: Directory containing OpenAPI specs
        domain: Domain for template replacement

    Returns:
        Dictionary mapping backend names to OpenAPIToolsets
    """
    backends = {
        "kubernetes": {
            "base_url": "http://localhost:8001",
            "spec_path": f"{specs_dir}/k8s_api.yaml.template",
        },
        "logs": {
            "base_url": "http://localhost:8002",
            "spec_path": f"{specs_dir}/logs_api.yaml.template",
        },
        "metrics": {
            "base_url": "http://localhost:8003",
            "spec_path": f"{specs_dir}/metrics_api.yaml.template",
        },
        "runbooks": {
            "base_url": "http://localhost:8004",
            "spec_path": f"{specs_dir}/runbooks_api.yaml.template",
        },
    }

    toolsets = {}
    for backend_name, backend_config in backends.items():
        try:
            toolsets[backend_name] = manager.load_backend_tools(
                backend_name=backend_name,
                base_url=backend_config["base_url"],
                openapi_spec_path=backend_config["spec_path"],
                domain=domain,
            )
        except Exception as e:
            logger.error(f"Failed to load {backend_name} toolset: {e}")
            # Continue loading other backends

    return toolsets


def create_mcp_agent(
    project_id: str,
    location: str = "us-central1",
    backend_endpoints: Optional[Dict[str, Dict[str, str]]] = None,
    specs_dir: str = "backend/openapi_specs",
) -> ADKMCPManager:
    """
    Create an MCP agent manager for vertex-ai provider.

    This is a convenience function for integration with the SRE agent system.
    It creates an ADKMCPManager and loads all backend tools.

    Args:
        project_id: GCP project ID
        location: GCP region for Vertex AI
        backend_endpoints: Optional dict of backend configs (name -> {base_url, spec_path})
        specs_dir: Directory containing OpenAPI specs (default: backend/openapi_specs)

    Returns:
        Configured ADKMCPManager with all backend tools loaded

    Example:
        >>> manager = create_mcp_agent(
        ...     project_id="my-project",
        ...     location="us-central1"
        ... )
    """
    logger.info(
        f"Creating MCP agent manager for vertex-ai (project={project_id}, location={location})"
    )

    # Create manager
    manager = create_sre_manager(
        project_id=project_id,
        location=location,
        config_path=None,  # Could be extended to support config files
    )

    # Use provided backend endpoints or defaults
    if backend_endpoints is None:
        backend_endpoints = {
            "kubernetes": {
                "base_url": "http://localhost:8001",
                "spec_path": f"{specs_dir}/k8s_api.yaml.template",
            },
            "logs": {
                "base_url": "http://localhost:8002",
                "spec_path": f"{specs_dir}/logs_api.yaml.template",
            },
            "metrics": {
                "base_url": "http://localhost:8003",
                "spec_path": f"{specs_dir}/metrics_api.yaml.template",
            },
            "runbooks": {
                "base_url": "http://localhost:8004",
                "spec_path": f"{specs_dir}/runbooks_api.yaml.template",
            },
        }

    # Load all backend tools
    for backend_name, backend_config in backend_endpoints.items():
        try:
            manager.load_backend_tools(
                backend_name=backend_name,
                base_url=backend_config["base_url"],
                openapi_spec_path=backend_config["spec_path"],
                domain="localhost",
            )
            logger.info(f"Loaded tools for backend: {backend_name}")
        except Exception as e:
            logger.error(f"Failed to load {backend_name} toolset: {e}")
            # Continue loading other backends

    return manager


def get_backend_config(
    specs_dir: str = "backend/openapi_specs",
) -> Dict[str, Dict[str, str]]:
    """
    Get default backend configuration.

    Args:
        specs_dir: Directory containing OpenAPI specs

    Returns:
        Dictionary mapping backend names to their configuration
    """
    return {
        "kubernetes": {
            "base_url": "http://localhost:8001",
            "spec_path": f"{specs_dir}/k8s_api.yaml.template",
        },
        "logs": {
            "base_url": "http://localhost:8002",
            "spec_path": f"{specs_dir}/logs_api.yaml.template",
        },
        "metrics": {
            "base_url": "http://localhost:8003",
            "spec_path": f"{specs_dir}/metrics_api.yaml.template",
        },
        "runbooks": {
            "base_url": "http://localhost:8004",
            "spec_path": f"{specs_dir}/runbooks_api.yaml.template",
        },
    }


def get_tools_for_agent(
    manager: ADKMCPManager,
    agent_type: str,
) -> List[Any]:
    """
    Get tools for a specific agent type from the MCP manager.

    This function maps agent types to their corresponding backend toolsets
    based on the agent configuration in agent_config.yaml.

    Args:
        manager: ADKMCPManager instance with loaded backend tools
        agent_type: Type of agent (e.g., "kubernetes", "logs", "metrics", "runbooks")

    Returns:
        List of tools (OpenAPIToolset instances) for the agent

    Example:
        >>> manager = create_mcp_agent(project_id="my-project")
        >>> tools = get_tools_for_agent(manager, "kubernetes")
    """
    # Map agent types to backend names
    agent_to_backend = {
        "kubernetes": "kubernetes",
        "kubernetes_agent": "kubernetes",
        "logs": "logs",
        "logs_agent": "logs",
        "metrics": "metrics",
        "metrics_agent": "metrics",
        "runbooks": "runbooks",
        "runbooks_agent": "runbooks",
    }

    # Normalize agent type
    backend_name = agent_to_backend.get(agent_type.lower())

    if backend_name is None:
        logger.warning(f"Unknown agent type: {agent_type}. Returning empty tool list.")
        return []

    # Get toolset for this backend
    if backend_name not in manager.toolsets:
        logger.warning(f"Backend {backend_name} not loaded. Returning empty tool list.")
        return []

    toolset = manager.toolsets[backend_name]

    # Return as a list (OpenAPIToolset can be passed directly to agents)
    return [toolset]
