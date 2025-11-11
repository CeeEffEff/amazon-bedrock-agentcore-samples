"""Memory module for SRE Agent long-term memory capabilities.

This module provides a three-tier memory architecture for persistent storage and
retrieval of SRE agent data:

1. **BaseMemoryClient**: Abstract interface defining the memory API contract
2. **VertexAIMemoryClient**: Google Memory Bank implementation (PUBLIC PREVIEW)
3. **FirestoreMemoryClient**: Google Firestore implementation (GA, stable)
4. **SmartMemoryClient**: Intelligent fallback orchestrator (recommended)

The SmartMemoryClient automatically attempts Memory Bank first and gracefully falls
back to Firestore if Memory Bank is unavailable or encounters errors, ensuring
maximum reliability.

Quick Start
-----------
The recommended approach is to use SmartMemoryClient for automatic failover:

    >>> from sre_agent.memory import SmartMemoryClient
    >>>
    >>> # Initialize with your GCP project
    >>> client = SmartMemoryClient(
    ...     project_id="my-gcp-project",
    ...     location="us-central1"
    ... )
    >>>
    >>> # Save an event
    >>> memory_id = client.save_event(
    ...     actor_id="sre-user-123",
    ...     content="Deployment succeeded for service-A with zero downtime",
    ...     metadata={"service": "service-A", "status": "success", "duration_ms": 1250},
    ...     namespace="infrastructure"
    ... )
    >>> print(f"Saved memory: {memory_id}")
    >>>
    >>> # Retrieve relevant memories
    >>> memories = client.retrieve_memories(
    ...     actor_id="sre-user-123",
    ...     query="recent deployments for service-A",
    ...     namespace="infrastructure",
    ...     max_results=5
    ... )
    >>> for memory in memories:
    ...     print(f"Memory: {memory['content']}")

Using Specific Backends
-----------------------
You can use individual backends directly when you need specific behavior:

    >>> from sre_agent.memory import VertexAIMemoryClient, FirestoreMemoryClient
    >>>
    >>> # Use Memory Bank directly (PUBLIC PREVIEW - not production-ready)
    >>> vertex_client = VertexAIMemoryClient(
    ...     project_id="my-gcp-project",
    ...     location="us-central1"
    ... )
    >>> memory_id = vertex_client.save_event(
    ...     actor_id="user-456",
    ...     content="Investigation started for pod crashes",
    ...     namespace="investigations"
    ... )
    >>>
    >>> # Or use Firestore directly (GA, production-ready)
    >>> firestore_client = FirestoreMemoryClient(
    ...     project_id="my-gcp-project",
    ...     database="(default)"
    ... )
    >>> memory_id = firestore_client.save_event(
    ...     actor_id="user-789",
    ...     content="User prefers detailed explanations",
    ...     namespace="preferences"
    ... )

Exception Handling
------------------
The module provides custom exceptions for granular error handling:

    >>> from sre_agent.memory import SmartMemoryClient
    >>> from sre_agent.memory.exceptions import (
    ...     MemoryBankUnavailable,
    ...     FirestoreError,
    ...     InvalidMemoryParameterError,
    ...     MemoryOperationFailed
    ... )
    >>>
    >>> try:
    ...     client = SmartMemoryClient(project_id="my-project")
    ...
    ...     # Save with validation
    ...     memory_id = client.save_event(
    ...         actor_id="user-123",
    ...         content="Investigation started for high CPU usage",
    ...         metadata={"severity": "high", "service": "api-gateway"},
    ...         namespace="investigations"
    ...     )
    ...
    ... except InvalidMemoryParameterError as e:
    ...     # Handle invalid input (e.g., missing actor_id, empty content)
    ...     print(f"Invalid input parameter: {e}")
    ...
    ... except MemoryBankUnavailable as e:
    ...     # Memory Bank unavailable but Firestore fallback also failed
    ...     print(f"Memory Bank unavailable: {e}")
    ...     # SmartMemoryClient already tried Firestore fallback
    ...
    ... except FirestoreError as e:
    ...     # Firestore-specific error
    ...     print(f"Firestore operation failed: {e}")
    ...
    ... except MemoryOperationFailed as e:
    ...     # All backends exhausted
    ...     print(f"All memory backends failed: {e}")

Namespace Support
-----------------
Use namespaces to organize different types of data:

    >>> client = SmartMemoryClient(project_id="my-project")
    >>>
    >>> # User preferences and personalization
    >>> client.save_event(
    ...     actor_id="user-123",
    ...     content="User prefers concise summaries and CLI commands",
    ...     metadata={"preference_type": "communication_style"},
    ...     namespace="preferences"
    ... )
    >>>
    >>> # Infrastructure events and state
    >>> client.save_event(
    ...     actor_id="system",
    ...     content="Service deployment completed: api-gateway v2.1.0",
    ...     metadata={"service": "api-gateway", "version": "v2.1.0"},
    ...     namespace="infrastructure"
    ... )
    >>>
    >>> # Investigation history and findings
    >>> client.save_event(
    ...     actor_id="sre-user-456",
    ...     content="Root cause identified: memory leak in worker pool",
    ...     metadata={"incident_id": "INC-2025-001", "root_cause": "memory_leak"},
    ...     namespace="investigations"
    ... )
    >>>
    >>> # Default namespace for general data
    >>> client.save_event(
    ...     actor_id="user-789",
    ...     content="General system note",
    ...     namespace="default"  # or omit for default
    ... )
    >>>
    >>> # Query specific namespace
    >>> infra_memories = client.retrieve_memories(
    ...     actor_id="system",
    ...     query="recent deployments",
    ...     namespace="infrastructure"
    ... )

Best Practices
--------------
1. **Use SmartMemoryClient**: Provides automatic failover and reliability
2. **Specify namespaces**: Organize data by type for easier retrieval
3. **Include metadata**: Add structured data for filtering and context
4. **Handle exceptions**: Catch specific exceptions for better error recovery
5. **Memory Bank status**: Remember that Memory Bank is PUBLIC PREVIEW (not production-ready)

Notes
-----
- Memory Bank launched July 2025 (PUBLIC PREVIEW) - use with caution
- Firestore is GA (production-ready) and serves as reliable fallback
- SmartMemoryClient transparently handles backend selection and failover
- All clients support the same BaseMemoryClient interface
"""

import logging

from .base import BaseMemoryClient
from .config import MemoryConfig
from .exceptions import (
    FirestoreError,
    InvalidMemoryParameterError,
    MemoryBankUnavailable,
    MemoryClientError,
    MemoryOperationFailed,
)
from .firestore_client import FirestoreMemoryClient

logger = logging.getLogger(__name__)

# Import optional components that may not be available in test environments
try:
    from .client import SREMemoryClient, get_memory_client
except ImportError as e:
    logger.debug(f"SREMemoryClient not available: {e}")
    SREMemoryClient = None
    get_memory_client = None

try:
    from .conversation_manager import (
        ConversationMemoryManager,
        ConversationMessage,
        create_conversation_memory_manager,
    )
except ImportError as e:
    logger.debug(f"ConversationMemoryManager not available: {e}")
    ConversationMemoryManager = None
    ConversationMessage = None
    create_conversation_memory_manager = None

try:
    from .strategies import (
        InfrastructureKnowledge,
        InvestigationSummary,
        UserPreference,
    )
except ImportError as e:
    logger.debug(f"Strategies not available: {e}")
    InfrastructureKnowledge = None
    InvestigationSummary = None
    UserPreference = None

try:
    from .tools import (
        RetrieveMemoryTool,
        SaveInfrastructureTool,
        SaveInvestigationTool,
        SavePreferenceTool,
    )
except ImportError as e:
    logger.debug(f"Tools not available: {e}")
    RetrieveMemoryTool = None
    SaveInfrastructureTool = None
    SaveInvestigationTool = None
    SavePreferenceTool = None

try:
    from .vertex_memory_client import VertexAIMemoryClient
except ImportError as e:
    logger.debug(f"VertexAIMemoryClient not available: {e}")
    VertexAIMemoryClient = None

try:
    from .smart_memory_client import SmartMemoryClient
except ImportError as e:
    logger.debug(f"SmartMemoryClient not available: {e}")
    SmartMemoryClient = None

__all__ = [
    # Base classes and config
    "BaseMemoryClient",
    "MemoryConfig",
    # Exception classes
    "MemoryClientError",
    "MemoryBankUnavailable",
    "FirestoreError",
    "InvalidMemoryParameterError",
    "MemoryOperationFailed",
    # Memory clients
    "SREMemoryClient",
    "get_memory_client",  # Factory function for creating memory clients
    "FirestoreMemoryClient",
    "VertexAIMemoryClient",
    "SmartMemoryClient",
    # Data models
    "UserPreference",
    "InfrastructureKnowledge",
    "InvestigationSummary",
    # Tools
    "SavePreferenceTool",
    "SaveInfrastructureTool",
    "SaveInvestigationTool",
    "RetrieveMemoryTool",
    # Conversation management
    "ConversationMemoryManager",
    "ConversationMessage",
    "create_conversation_memory_manager",
]
