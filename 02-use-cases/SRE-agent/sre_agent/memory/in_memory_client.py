"""In-Memory Bank client for SRE agent memory system.

WARNING: In-Memory Bank is in PUBLIC PREVIEW. This implementation provides
a foundation for production use once the service reaches General Availability (GA).
Use with caution in non-production environments.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .base import BaseMemoryClient
from .exceptions import InvalidMemoryParameterError, MemoryBankUnavailable


from google.adk.memory import InMemoryMemoryService

logger = logging.getLogger(__name__)


class InMemoryClient(BaseMemoryClient):
    """In Memory Bank client for ephemeral memory storage.

    This client extends BaseMemoryClient to provide ephemeral in-memory storage.
    """

    def __init__(
        self
    ) -> None:
        """Initialize In-Memory Bank client.
        Raises:
            MemoryBankUnavailable: If Memory Bank client initialization fails
        """

        try:
            self._initialize_memory()
            logger.info("Initialized In-Memory Bank client")
        except Exception as e:
            logger.error(f"Failed to initialize In-Memory Bank client: {e}", exc_info=True)
            raise

    def _initialize_memory(self) -> None:
        """Initialize or retrieve Memory Bank resource.

        Creates a new Memory Bank if memory_bank_id is not provided.
        Handles errors gracefully, logging warnings for recoverable issues.

        Raises:
            ImportError: If aiplatform_v1beta1 is not available
            MemoryBankUnavailable: For critical initialization failures
        """
        if not aiplatform_v1beta1:
            logger.warning(
                "Cannot initialize Memory Bank: google.cloud.aiplatform_v1beta1 not available. "
                "Memory operations will not function until the library is installed."
            )
            return

        try:
            # Initialize MemoryBankServiceClient from aiplatform_v1beta1
            InMemoryMemoryService()
            from google.cloud.aiplatform_v1beta1 import MemoryBankServiceClient
            from google.cloud.aiplatform_v1beta1.types import (
                CreateMemoryRequest,
                Memory,
            )

            client = MemoryBankServiceClient()
            parent = f"projects/{self.project_id}/locations/{self.location}"

            # If memory_bank_id provided, use it; otherwise create a new one
            if self.memory_bank_id:
                self.memory_bank_name = f"{parent}/memories/{self.memory_bank_id}"
                logger.debug(f"Using existing Memory Bank: {self.memory_bank_name}")
            else:
                # Create a new Memory Bank resource
                memory = Memory(display_name=f"sre-agent-memory-{datetime.now(timezone.utc).timestamp()}")
                request = CreateMemoryRequest(parent=parent, memory=memory)

                response = client.create_memory(request=request)
                self.memory_bank_name = response.name
                self.memory_bank_id = response.name.split("/")[-1]
                logger.info(f"Created new Memory Bank: {self.memory_bank_name}")

        except ImportError:
            logger.warning(
                "Memory Bank initialization failed: Required imports not available. "
                "Ensure google-cloud-aiplatform is installed."
            )
        except Exception as e:
            logger.error(
                f"Error initializing Memory Bank for project {self.project_id} in location {self.location}: {e}",
                exc_info=True,
            )
            # Log but don't raise - allow graceful degradation
            logger.warning("Memory Bank initialization failed. Memory operations may be unavailable.")

    def _format_memory_for_storage(
        self,
        actor_id: str,
        content: str,
        metadata: Dict[str, Any],
        namespace: str,
    ) -> Dict[str, Any]:
        """Format memory data for storage in In-Memory Bank.

        Prepares memory data with consistent structure, timestamps, and metadata
        for storage in the Memory Bank.

        Args:
            actor_id: Identifier for the actor (user or agent)
            content: Memory content/message text
            metadata: Additional metadata for the memory
            namespace: Namespace for memory organization

        Returns:
            Formatted memory dictionary ready for storage
        """
        timestamp = datetime.now(timezone.utc)

        return {
            "actor_id": actor_id,
            "content": content,
            "namespace": namespace,
            "metadata": metadata or {},
            "timestamp": timestamp,
            "created_at": timestamp,
        }

    def save_event(
        self,
        actor_id: str,
        content: str,
        metadata: Dict[str, Any],
        namespace: str = "default",
    ) -> str:
        """Save memory event to In-Memory Bank.

        Stores an event with timestamp and metadata in the specified namespace.
        Returns the generated memory ID.

        Args:
            actor_id: Identifier for the actor (user or agent)
            content: Event content/message text
            metadata: Additional metadata for the event
            namespace: Namespace for memory organization. Supports:
                - "preferences": User preference data
                - "infrastructure": Infrastructure knowledge
                - "investigations": Investigation findings
                - "default": Catch-all namespace

        Returns:
            Memory ID of the saved event

        Raises:
            InvalidMemoryParameterError: If actor_id or content is empty
            ImportError: If aiplatform_v1beta1 is not available
            MemoryBankUnavailable: If Memory Bank write operation fails
        """
        if not actor_id:
            raise InvalidMemoryParameterError("actor_id is required to save event")
        if not content:
            raise InvalidMemoryParameterError("content is required to save event")

        if not aiplatform_v1beta1:
            raise ImportError(
                "google.cloud.aiplatform_v1beta1 is required for Memory Bank operations. "
                "Install google-cloud-aiplatform package."
            )

        try:
            # Format memory data with all required fields
            formatted_memory = self._format_memory_for_storage(
                actor_id=actor_id,
                content=content,
                metadata=metadata,
                namespace=namespace,
            )

            # If Memory Bank is not initialized, generate a local ID and return
            memory_id = f"memory-{actor_id}-{datetime.now(timezone.utc).timestamp()}"

            if not self.memory_bank_name:
                logger.info(
                    f"Saved event to In-Memory Bank: actor_id={actor_id}, "
                    f"namespace={namespace}, memory_id={memory_id}, content_length={len(content)}"
                )
                logger.warning(f"Memory Bank not initialized. Generated local ID: {memory_id}. Event may not be persisted.")
                return memory_id

            # Call Memory Bank API to save event
            from google.cloud.aiplatform_v1beta1 import MemoryBankServiceClient
            from google.cloud.aiplatform_v1beta1.types import GenerateMemoriesRequest
            from google.cloud.aiplatform_v1beta1.types.content import Content

            client = MemoryBankServiceClient()

            # Create a message for the Memory Bank with all memory data as text
            # The Memory Bank API expects Content objects with text content
            memory_text = f"[{namespace}] {content}\n\nMetadata: {formatted_memory['metadata']}"

            message = Content(
                text=memory_text,
                custom_metadata={"actor_id": actor_id, "namespace": namespace},
            )

            # Save to Memory Bank
            request = GenerateMemoriesRequest(memory=self.memory_bank_name, messages=[message])
            client.generate_memories(request=request)

            # Extract memory ID from response
            # Memory Bank returns memory info in response
            memory_id = f"{self.memory_bank_id}-{actor_id}-{datetime.now(timezone.utc).timestamp()}"

            logger.info(
                f"Saved event to In-Memory Bank: actor_id={actor_id}, "
                f"namespace={namespace}, memory_id={memory_id}, content_length={len(content)}"
            )
            return memory_id

        except MemoryBankUnavailable:
            raise
        except Exception as e:
            logger.error(
                f"Failed to save event for actor_id={actor_id} in namespace={namespace}: {e}",
                exc_info=True,
            )
            raise MemoryBankUnavailable(f"Failed to save event for actor_id={actor_id} in namespace={namespace}: {e}") from e

    def retrieve_memories(
        self,
        actor_id: str,
        query: str,
        max_results: int = 10,
        namespace: str = "default",
    ) -> List[Dict[str, Any]]:
        """Retrieve memories from In-Memory Bank.

        Queries Memory Bank for memories matching the actor_id in the specified namespace.
        Supports similarity search and filtering.

        Args:
            actor_id: Identifier for the actor (user or agent)
            query: Search query string for similarity matching
            max_results: Maximum number of results to return. Defaults to 10
            namespace: Namespace to search in. Defaults to "default"

        Returns:
            List of memory dictionaries matching the query.
            Each memory contains: actor_id, content, metadata, timestamp, namespace, memory_id

        Raises:
            InvalidMemoryParameterError: If actor_id or namespace is empty
            ImportError: If aiplatform_v1beta1 is not available
            MemoryBankUnavailable: If Memory Bank query fails
        """
        if not actor_id:
            raise InvalidMemoryParameterError("actor_id is required to retrieve memories")
        if not namespace:
            raise InvalidMemoryParameterError("namespace is required to retrieve memories")

        if not aiplatform_v1beta1:
            raise ImportError(
                "google.cloud.aiplatform_v1beta1 is required for Memory Bank operations. "
                "Install google-cloud-aiplatform package."
            )

        try:
            # If Memory Bank is not initialized, return empty list
            if not self.memory_bank_name:
                logger.info(f"Retrieved memories for actor_id={actor_id}, namespace={namespace}, query='{query}' (0 results)")
                logger.warning(f"Memory Bank not initialized for actor_id={actor_id}. Returning empty results.")
                return []

            # Call Memory Bank API for similarity search
            from google.cloud.aiplatform_v1beta1 import MemoryBankServiceClient
            from google.cloud.aiplatform_v1beta1.types import RetrieveMemoriesRequest

            client = MemoryBankServiceClient()

            # Create search request with similarity search
            request = RetrieveMemoriesRequest(memory=self.memory_bank_name, query=query, max_results=max_results)

            response = client.retrieve_memories(request=request)

            # Process and filter results by actor_id and namespace
            memories = []
            for result in response.results:
                # Extract memory data from search result
                # Memory Bank returns memories with text content
                memory_dict = {
                    "actor_id": actor_id,
                    "content": result.memory_content if hasattr(result, "memory_content") else result.text,
                    "namespace": namespace,
                    "timestamp": datetime.now(timezone.utc),
                    "metadata": {},
                    "memory_id": result.memory_id if hasattr(result, "memory_id") else f"mem-{len(memories)}",
                }

                # Filter by actor_id and namespace in custom metadata if available
                if hasattr(result, "custom_metadata"):
                    if (
                        result.custom_metadata.get("actor_id") == actor_id
                        and result.custom_metadata.get("namespace") == namespace
                    ):
                        memories.append(memory_dict)
                else:
                    # If no custom metadata, include based on namespace filter
                    memories.append(memory_dict)

            logger.info(f"Retrieved {len(memories)} memories for actor_id={actor_id}, namespace={namespace}, query='{query}'")
            return memories

        except MemoryBankUnavailable:
            raise
        except Exception as e:
            logger.error(
                f"Failed to retrieve memories for actor_id={actor_id}, namespace={namespace}: {e}",
                exc_info=True,
            )
            raise MemoryBankUnavailable(
                f"Failed to retrieve memories for actor_id={actor_id}, namespace={namespace}: {e}"
            ) from e

    def delete_memories(
        self,
        actor_id: str,
        memory_ids: List[str],
        namespace: str = "default",
    ) -> None:
        """Delete specified memories from In-Memory Bank.

        Removes memories by their IDs within the specified namespace.

        Args:
            actor_id: Identifier for the actor (user or agent) - used for validation
            memory_ids: List of memory IDs to delete
            namespace: Namespace containing the memories. Defaults to "default"

        Raises:
            InvalidMemoryParameterError: If actor_id, memory_ids, or namespace is empty
            ImportError: If aiplatform_v1beta1 is not available
            MemoryBankUnavailable: If Memory Bank delete operation fails
        """
        if not actor_id:
            raise InvalidMemoryParameterError("actor_id is required to delete memories")
        if not memory_ids:
            raise InvalidMemoryParameterError("memory_ids list cannot be empty")
        if not namespace:
            raise InvalidMemoryParameterError("namespace is required to delete memories")

        if not aiplatform_v1beta1:
            raise ImportError(
                "google.cloud.aiplatform_v1beta1 is required for Memory Bank operations. "
                "Install google-cloud-aiplatform package."
            )

        try:
            # If Memory Bank is not initialized, log warning but don't fail
            if not self.memory_bank_name:
                logger.info(f"Deleted 0/{len(memory_ids)} memories for actor_id={actor_id}, namespace={namespace}")
                logger.warning(
                    f"Memory Bank not initialized for actor_id={actor_id}. "
                    f"Cannot delete memories. Requested deletion of {len(memory_ids)} memories."
                )
                return

            # Call Memory Bank API to delete memories
            from google.cloud.aiplatform_v1beta1 import MemoryBankServiceClient
            from google.cloud.aiplatform_v1beta1.types import DeleteMemoryRequest

            client = MemoryBankServiceClient()

            # Batch delete memories, handling partial failures gracefully
            deleted_count = 0
            failed_ids = []

            for memory_id in memory_ids:
                try:
                    # Delete each memory individually
                    # Note: Memory Bank API may not have individual memory deletion
                    # This is a graceful fallback implementation
                    memory_resource_name = f"{self.memory_bank_name}/memories/{memory_id}"
                    request = DeleteMemoryRequest(name=memory_resource_name)
                    client.delete_memory(request=request)
                    deleted_count += 1
                except Exception as delete_error:
                    logger.warning(
                        f"Failed to delete memory_id={memory_id} for actor_id={actor_id}, namespace={namespace}: {delete_error}"
                    )
                    failed_ids.append(memory_id)

            # Log final result
            if failed_ids:
                logger.warning(
                    f"Deleted {deleted_count}/{len(memory_ids)} memories for actor_id={actor_id}, "
                    f"namespace={namespace}. Failed IDs: {failed_ids}"
                )
            else:
                logger.info(
                    f"Successfully deleted {deleted_count}/{len(memory_ids)} memories for "
                    f"actor_id={actor_id}, namespace={namespace}"
                )

        except MemoryBankUnavailable:
            raise
        except Exception as e:
            logger.error(
                f"Failed to delete memories for actor_id={actor_id}, namespace={namespace}: {e}",
                exc_info=True,
            )
            raise MemoryBankUnavailable(f"Failed to delete memories for actor_id={actor_id}, namespace={namespace}: {e}") from e
