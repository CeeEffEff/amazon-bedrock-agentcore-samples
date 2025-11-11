"""Smart memory client with automatic fallback mechanism.

This module provides SmartMemoryClient that implements automatic failover between
Vertex AI Memory Bank (primary) and Firestore (fallback). It tracks which backend
is active and logs fallback events for monitoring.
"""

import logging
from typing import Any, Dict, List, Optional

from .base import BaseMemoryClient
from .exceptions import (
    FirestoreError,
    InvalidMemoryParameterError,
    MemoryBankUnavailable,
    MemoryOperationFailed,
)
from .firestore_client import FirestoreMemoryClient

logger = logging.getLogger(__name__)


class SmartMemoryClient(BaseMemoryClient):
    """Smart memory client with automatic fallback between Memory Bank and Firestore.

    This client tries to initialize and use Vertex AI Memory Bank as the primary
    backend. If it fails or is unavailable, it automatically falls back to Firestore.
    It implements retry logic for transient errors and tracks fallback metrics.

    Attributes:
        project_id: Google Cloud project ID
        location: Google Cloud location (e.g., 'us-central1')
        prefer_memory_bank: Whether to prefer Memory Bank over Firestore
        _memory_bank_client: Initialized Memory Bank client (or None if unavailable)
        _firestore_client: Initialized Firestore fallback client
        _active_backend: Current active backend ('memory_bank' or 'firestore')
        _fallback_count: Number of times fallback has occurred
        _memory_bank_available: Whether Memory Bank is available
    """

    def __init__(
        self,
        project_id: str,
        location: str,
        prefer_memory_bank: bool = True,
        collection_name: str = "sre_agent_memories",
    ) -> None:
        """Initialize SmartMemoryClient with fallback support.

        Attempts to initialize Vertex AI Memory Bank client. On failure,
        automatically initializes Firestore fallback client. Logs which
        backend is active.

        Args:
            project_id: Google Cloud project ID
            location: Google Cloud location (e.g., 'us-central1')
            prefer_memory_bank: Whether to prefer Memory Bank over Firestore.
                              Defaults to True
            collection_name: Firestore collection name for fallback storage.
                           Defaults to "sre_agent_memories"

        Raises:
            InvalidMemoryParameterError: If project_id is empty
            MemoryOperationFailed: If both Memory Bank and Firestore initialization fail
        """
        if not project_id:
            raise InvalidMemoryParameterError(
                "project_id is required for SmartMemoryClient"
            )

        self.project_id = project_id
        self.location = location
        self.prefer_memory_bank = prefer_memory_bank
        self.collection_name = collection_name

        # Initialize tracking variables
        self._memory_bank_client: Optional[Any] = None
        self._firestore_client: Optional[FirestoreMemoryClient] = None
        self._active_backend: str = "unknown"
        self._fallback_count: int = 0
        self._memory_bank_available: bool = False

        # Try to initialize Memory Bank first
        if self.prefer_memory_bank:
            try:
                self._initialize_memory_bank()
            except MemoryBankUnavailable:
                # Memory Bank is unavailable, but that's OK - we'll use Firestore
                pass

        # Initialize Firestore fallback
        try:
            self._initialize_firestore()
        except FirestoreError:
            # Firestore initialization failed, but we'll check both clients below
            pass

        # Ensure at least one backend is available
        if not self._firestore_client and not self._memory_bank_client:
            raise MemoryOperationFailed(
                "Failed to initialize both Memory Bank and Firestore clients. "
                "Cannot proceed with memory operations."
            )

        logger.info(
            f"Initialized SmartMemoryClient for project {project_id} in {location}. "
            f"Active backend: {self._active_backend}"
        )

    def _initialize_memory_bank(self) -> None:
        """Initialize Vertex AI Memory Bank client.

        Attempts to import and initialize the VertexAIMemoryClient.
        Logs warnings if Memory Bank is not available and stores the result
        in _memory_bank_client.

        Raises:
            MemoryBankUnavailable: When Memory Bank cannot be initialized
        """
        try:
            # Import here to allow graceful degradation if not available
            from .vertex_memory_client import VertexAIMemoryClient

            self._memory_bank_client = VertexAIMemoryClient(
                project_id=self.project_id, location=self.location
            )
            self._memory_bank_available = True
            self._active_backend = "memory_bank"
            logger.info("Successfully initialized Vertex AI Memory Bank client")

        except ImportError as e:
            logger.warning(
                f"Vertex AI Memory Bank not available: {e}. "
                "Install google-cloud-aiplatform to enable Memory Bank support."
            )
            self._memory_bank_available = False
            raise MemoryBankUnavailable(
                f"Memory Bank not available: {e}. "
                "Install google-cloud-aiplatform to enable support."
            ) from e

        except Exception as e:
            logger.warning(
                f"Failed to initialize Vertex AI Memory Bank client: {e}. "
                "Will use Firestore as fallback."
            )
            self._memory_bank_available = False
            raise MemoryBankUnavailable(
                f"Memory Bank initialization failed: {e}. "
                "Will use Firestore as fallback."
            ) from e

    def _initialize_firestore(self) -> None:
        """Initialize Firestore fallback client.

        Creates a FirestoreMemoryClient instance for fallback storage.
        Sets active_backend to 'firestore' if Memory Bank is not available.

        Raises:
            FirestoreError: If Firestore initialization fails critically
        """
        try:
            self._firestore_client = FirestoreMemoryClient(
                project_id=self.project_id, collection_name=self.collection_name
            )
            logger.info("Successfully initialized Firestore fallback client")

            # Set Firestore as active backend if Memory Bank is not available
            if not self._memory_bank_available:
                self._active_backend = "firestore"
                logger.info("Using Firestore as primary backend")

        except FirestoreError as e:
            logger.error(
                f"Failed to initialize Firestore fallback client: {e}", exc_info=True
            )
            # Don't raise here - let the __init__ check for both clients being unavailable
            self._firestore_client = None
            raise FirestoreError(f"Firestore initialization failed: {e}") from e

        except Exception as e:
            logger.error(
                f"Failed to initialize Firestore fallback client: {e}", exc_info=True
            )
            # Don't raise here - let the __init__ check for both clients being unavailable
            self._firestore_client = None
            raise FirestoreError(f"Firestore initialization failed: {e}") from e

    def _call_with_fallback(
        self,
        operation_name: str,
        memory_bank_operation: Any,
        firestore_operation: Any,
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        """Call an operation with automatic fallback on transient errors.

        Implements retry logic for transient errors:
        1. Try primary backend (Memory Bank if available, else Firestore)
        2. On error, retry once on the same backend
        3. If still failing, try fallback backend
        4. Log fallback events for monitoring

        Args:
            operation_name: Name of operation for logging
            memory_bank_operation: Callable for Memory Bank operation
            firestore_operation: Callable for Firestore operation
            *args: Arguments to pass to operations
            **kwargs: Keyword arguments to pass to operations

        Returns:
            Result of the successful operation

        Raises:
            MemoryOperationFailed: If both backends fail
        """
        max_retries = 1
        last_memory_bank_error = None
        last_firestore_error = None

        # Try primary backend first
        if self._active_backend == "memory_bank" and self._memory_bank_client:
            for attempt in range(max_retries + 1):
                try:
                    logger.debug(
                        f"{operation_name}: Attempt {attempt + 1}/{max_retries + 1} "
                        "on Memory Bank"
                    )
                    result = memory_bank_operation(*args, **kwargs)
                    logger.debug(f"{operation_name}: Success on Memory Bank")
                    return result

                except Exception as e:
                    logger.warning(
                        f"{operation_name}: Attempt {attempt + 1} on Memory Bank failed: {e}"
                    )
                    last_memory_bank_error = e

            # Memory Bank failed, try Firestore fallback
            if self._firestore_client:
                logger.warning(
                    f"{operation_name}: Memory Bank exhausted retries. "
                    "Falling back to Firestore."
                )
                self._fallback_count += 1

                for attempt in range(max_retries + 1):
                    try:
                        logger.debug(
                            f"{operation_name}: Attempt {attempt + 1}/{max_retries + 1} "
                            "on Firestore"
                        )
                        result = firestore_operation(*args, **kwargs)
                        self._active_backend = "firestore"
                        logger.warning(
                            f"{operation_name}: Fallback to Firestore successful. "
                            f"Total fallbacks: {self._fallback_count}"
                        )
                        return result

                    except Exception as e:
                        logger.warning(
                            f"{operation_name}: Attempt {attempt + 1} on Firestore failed: {e}"
                        )
                        last_firestore_error = e

                raise MemoryOperationFailed(
                    f"{operation_name} failed on both backends. "
                    f"Memory Bank error: {last_memory_bank_error}. "
                    f"Firestore error: {last_firestore_error}."
                ) from last_firestore_error
            else:
                raise MemoryOperationFailed(
                    f"{operation_name} failed on Memory Bank. "
                    f"Error: {last_memory_bank_error}"
                ) from last_memory_bank_error

        # Firestore as primary backend
        elif self._active_backend == "firestore" and self._firestore_client:
            for attempt in range(max_retries + 1):
                try:
                    logger.debug(
                        f"{operation_name}: Attempt {attempt + 1}/{max_retries + 1} "
                        "on Firestore"
                    )
                    result = firestore_operation(*args, **kwargs)
                    logger.debug(f"{operation_name}: Success on Firestore")
                    return result

                except Exception as e:
                    logger.warning(
                        f"{operation_name}: Attempt {attempt + 1} on Firestore failed: {e}"
                    )
                    last_firestore_error = e

            # Firestore failed, try Memory Bank fallback
            if self._memory_bank_client:
                logger.warning(
                    f"{operation_name}: Firestore exhausted retries. "
                    "Falling back to Memory Bank."
                )
                self._fallback_count += 1

                for attempt in range(max_retries + 1):
                    try:
                        logger.debug(
                            f"{operation_name}: Attempt {attempt + 1}/{max_retries + 1} "
                            "on Memory Bank"
                        )
                        result = memory_bank_operation(*args, **kwargs)
                        self._active_backend = "memory_bank"
                        logger.warning(
                            f"{operation_name}: Fallback to Memory Bank successful. "
                            f"Total fallbacks: {self._fallback_count}"
                        )
                        return result

                    except Exception as e:
                        logger.warning(
                            f"{operation_name}: Attempt {attempt + 1} on Memory Bank failed: {e}"
                        )
                        last_memory_bank_error = e

                raise MemoryOperationFailed(
                    f"{operation_name} failed on both backends. "
                    f"Firestore error: {last_firestore_error}. "
                    f"Memory Bank error: {last_memory_bank_error}."
                ) from last_memory_bank_error
            else:
                raise MemoryOperationFailed(
                    f"{operation_name} failed on Firestore. "
                    f"Error: {last_firestore_error}"
                ) from last_firestore_error

        raise MemoryOperationFailed(
            f"{operation_name}: No available memory backends. "
            f"Memory Bank available: {self._memory_bank_available}, "
            f"Firestore available: {self._firestore_client is not None}"
        )

    def save_event(
        self,
        actor_id: str,
        content: str,
        metadata: Dict[str, Any],
        namespace: str = "default",
    ) -> str:
        """Save memory event with automatic fallback.

        Tries Memory Bank first, falls back to Firestore on error.
        Implements retry logic for transient errors.

        Args:
            actor_id: Identifier for the actor (user or agent)
            content: Event content/message text
            metadata: Additional metadata for the event
            namespace: Namespace for memory organization. Defaults to "default"

        Returns:
            Memory ID of the saved event

        Raises:
            InvalidMemoryParameterError: If actor_id or content is empty
            MemoryOperationFailed: If both backends fail
        """
        if not actor_id:
            raise InvalidMemoryParameterError("actor_id is required to save event")
        if not content:
            raise InvalidMemoryParameterError("content is required to save event")

        def memory_bank_save() -> str:
            if not self._memory_bank_client:
                raise Exception("Memory Bank client not available")
            return self._memory_bank_client.save_event(
                actor_id=actor_id,
                content=content,
                metadata=metadata,
                namespace=namespace,
            )

        def firestore_save() -> str:
            if not self._firestore_client:
                raise Exception("Firestore client not available")
            return self._firestore_client.save_event(
                actor_id=actor_id,
                content=content,
                metadata=metadata,
                namespace=namespace,
            )

        return self._call_with_fallback("save_event", memory_bank_save, firestore_save)

    def retrieve_memories(
        self,
        actor_id: str,
        query: str,
        max_results: int = 10,
        namespace: str = "default",
    ) -> List[Dict[str, Any]]:
        """Retrieve memories with automatic fallback.

        Tries Memory Bank first, falls back to Firestore on error.
        Implements retry logic for transient errors.

        Args:
            actor_id: Identifier for the actor (user or agent)
            query: Search query string for similarity matching
            max_results: Maximum number of results to return. Defaults to 10
            namespace: Namespace to search in. Defaults to "default"

        Returns:
            List of memory dictionaries matching the query

        Raises:
            InvalidMemoryParameterError: If actor_id or namespace is empty
            MemoryOperationFailed: If both backends fail
        """
        if not actor_id:
            raise InvalidMemoryParameterError(
                "actor_id is required to retrieve memories"
            )
        if not namespace:
            raise InvalidMemoryParameterError(
                "namespace is required to retrieve memories"
            )

        def memory_bank_retrieve() -> List[Dict[str, Any]]:
            if not self._memory_bank_client:
                raise Exception("Memory Bank client not available")
            return self._memory_bank_client.retrieve_memories(
                actor_id=actor_id,
                query=query,
                max_results=max_results,
                namespace=namespace,
            )

        def firestore_retrieve() -> List[Dict[str, Any]]:
            if not self._firestore_client:
                raise Exception("Firestore client not available")
            return self._firestore_client.retrieve_memories(
                actor_id=actor_id,
                query=query,
                max_results=max_results,
                namespace=namespace,
            )

        return self._call_with_fallback(
            "retrieve_memories", memory_bank_retrieve, firestore_retrieve
        )

    def delete_memories(
        self, actor_id: str, memory_ids: List[str], namespace: str = "default"
    ) -> None:
        """Delete memories with automatic fallback.

        Tries Memory Bank first, falls back to Firestore on error.
        Implements retry logic for transient errors.

        Args:
            actor_id: Identifier for the actor (user or agent)
            memory_ids: List of memory IDs to delete
            namespace: Namespace containing the memories. Defaults to "default"

        Raises:
            InvalidMemoryParameterError: If actor_id, memory_ids, or namespace is empty
            MemoryOperationFailed: If both backends fail
        """
        if not actor_id:
            raise InvalidMemoryParameterError("actor_id is required to delete memories")
        if not memory_ids:
            raise InvalidMemoryParameterError("memory_ids list cannot be empty")
        if not namespace:
            raise InvalidMemoryParameterError(
                "namespace is required to delete memories"
            )

        def memory_bank_delete() -> None:
            if not self._memory_bank_client:
                raise Exception("Memory Bank client not available")
            return self._memory_bank_client.delete_memories(
                actor_id=actor_id, memory_ids=memory_ids, namespace=namespace
            )

        def firestore_delete() -> None:
            if not self._firestore_client:
                raise Exception("Firestore client not available")
            return self._firestore_client.delete_memories(
                actor_id=actor_id, memory_ids=memory_ids, namespace=namespace
            )

        return self._call_with_fallback(
            "delete_memories", memory_bank_delete, firestore_delete
        )

    def get_fallback_metrics(self) -> Dict[str, Any]:
        """Get metrics about fallback behavior.

        Returns information about fallback frequency and current backend status
        for monitoring and debugging purposes.

        Returns:
            Dictionary containing:
                - fallback_count: Number of times fallback has occurred
                - active_backend: Current active backend ('memory_bank' or 'firestore')
                - memory_bank_available: Whether Memory Bank is initialized and available
                - firestore_available: Whether Firestore is initialized and available
        """
        return {
            "fallback_count": self._fallback_count,
            "active_backend": self._active_backend,
            "memory_bank_available": self._memory_bank_available,
            "firestore_available": self._firestore_client is not None,
        }

    def reset_fallback_metrics(self) -> None:
        """Reset fallback metrics for testing or monitoring purposes.

        Clears the fallback counter to zero. Useful for monitoring periods
        or testing scenarios.
        """
        self._fallback_count = 0
        logger.info("Fallback metrics reset")
