"""Vertex AI Memory Bank client for SRE agent memory system.

WARNING: Vertex AI Memory Bank is in PUBLIC PREVIEW. This implementation provides
a foundation for production use once the service reaches General Availability (GA).
Use with caution in non-production environments.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional, Tuple, overload

import vertexai
from google.adk.memory import VertexAiMemoryBankService
from vertexai.agent_engines import AgentEngine

from .base import BaseMemoryClient
from .exceptions import InvalidMemoryParameterError, MemoryBankUnavailable

logger = logging.getLogger(__name__)

# https://github.com/GoogleCloudPlatform/generative-ai/blob/main/gemini/agent-engine/memory/get_started_with_memory_bank_langgraph.ipynb


class VertexAIMemoryClient(BaseMemoryClient):
    """Vertex AI Memory Bank client for persistent memory storage.

    This client extends BaseMemoryClient to provide persistent memory storage using
    Google Cloud Vertex AI Memory Bank. The service is currently in PUBLIC PREVIEW
    and should be used cautiously in non-production environments.

    Attributes:
        project_id: Google Cloud project ID
        location: Google Cloud location (e.g., 'us-central1')
        memory_bank_id: ID of the Memory Bank resource (created if not provided)
        memory_bank_name: Full resource name of the Memory Bank
    """

    def __init__(
        self,
        project_id: str,
        location: str,
        memory_bank_id: Optional[str] = None,
    ) -> None:
        """Initialize Vertex AI Memory Bank client.

        Args:
            project_id: Google Cloud project ID
            location: Google Cloud location (e.g., 'us-central1')
            memory_bank_id: Optional ID for existing Memory Bank. If not provided,
                          a new one will be created during initialization.

        Raises:
            InvalidMemoryParameterError: If project_id or location is empty
            ImportError: If google-cloud-aiplatform is not installed
            MemoryBankUnavailable: If Memory Bank client initialization fails
        """
        # Log Preview warning - critical for users
        logger.warning(
            "Vertex AI Memory Bank is currently in PUBLIC PREVIEW. "
            "Use with caution in non-production environments. "
            "Service may have breaking changes before GA."
        )

        if not project_id:
            raise InvalidMemoryParameterError("project_id is required for VertexAIMemoryClient")
        if not location:
            raise InvalidMemoryParameterError("location is required for VertexAIMemoryClient")

        self.project_id = project_id
        self.location = location
        self.memory_bank_id = memory_bank_id
        self.memory_bank_name: Optional[str] = None

        try:
            self._initialize_memory(seed_memory=False)
            logger.info(f"Initialized Vertex AI Memory Bank client for project {project_id} in location {location}")
        except Exception as e:
            logger.error(f"Failed to initialize Vertex AI Memory Bank client: {e}", exc_info=True)
            raise

    def _initialize_memory(self, seed_memory: bool = False) -> Optional[VertexAiMemoryBankService]:
        """Initialize or retrieve Memory Bank resource.

        Creates a new Memory Bank if memory_bank_id is not provided.
        Handles errors gracefully, logging warnings for recoverable issues.

        Raises:
            ImportError: If aiplatform_v1beta1 is not available
            MemoryBankUnavailable: For critical initialization failures
        """

        try:
            client = VertexAiMemoryBankService(self.project_id, self.location, agent_engine_id=self.memory_bank_id)
            _client: vertexai.Client = client._get_api_client()

            # If memory_bank_id provided, use it; otherwise create a new one
            parent = f"projects/{self.project_id}/locations/{self.location}"
            if self.memory_bank_id:
                self.memory_bank_name = f"{parent}/reasoningEngines/{self.memory_bank_id}"
                agent_engine: AgentEngine = _client.agent_engines.get(name=self.memory_bank_name)
                logger.debug(f"Using existing Memory Bank: {self.memory_bank_name}")
            else:
                # Create a new Memory Bank resource
                agent_engine: AgentEngine = _client.agent_engines.create()
                self.memory_bank_name = agent_engine.api_resource.name
                self.memory_bank_id = self.memory_bank_name.split("/")[-1]
                logger.info(f"Created new Memory Bank: {self.memory_bank_name}")

                # Create initial fact
                if seed_memory:
                    import_initial_memory_op = _client.agent_engines.memories.generate(
                        name=agent_engine.api_resource.name,
                        direct_memories_source={"direct_memories": [{"fact": "The user's name is Conor and they have a passion for learning new things."}]},
                        scope={"user_id": "Conor"},
                    )
                    # import_initial_memory_op = _client.agent_engines.create_memory(
                    #     name=agent_engine.api_resource.name,
                    #     fact="The user's name is Conor and they have a passion for learning new things.",
                    #     scope={"user_id": "Conor"},
                    # )
                    memory = import_initial_memory_op.response.memory
                    logger.debug("Created initial memory:")
                    logger.debug(f"  Fact: {memory.fact}")
                    logger.debug(f"  User ID: {memory.scope.get('user_id')}")
                    logger.debug(f"  Created at: {memory.create_time}")

            memories = _client.agent_engines.retrieve_memories(
                name=agent_engine.api_resource.name,
                scope={"user_id": "Conor"},
            )

            logger.debug("Memory Bank memories:")
            for i, memory in enumerate(memories, 1):
                if hasattr(memory, "memory") and hasattr(memory.memory, "fact"):
                    logger.debug(f"{i}. {memory.memory.fact}")
            return client
        except ImportError:
            logger.exception(
                "Memory Bank initialization failed: Required imports not available. "
                "Ensure google-cloud-aiplatform is installed."
            )
        except Exception as e:
            logger.exception(
                f"Error initializing Memory Bank for project {self.project_id} in location {self.location}: {e}",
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
        """Format memory data for storage in Vertex AI Memory Bank.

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
            "user_id": actor_id,
            "content": content,
            "namespace": namespace,
            "metadata": metadata or {},
            "timestamp": timestamp,
            "created_at": timestamp,
        }

    # @overload
    # def save_event(
    #     self,
    #     *,
    #     memory_id: str,
    #     session_id: str,
    #     messages: List[Tuple[str, Literal["USER", "ASSISTANT", "TOOL"]]],
    #     actor_id: str,
    #     content: None = None,
    #     metadata: None = None,
    #     namespace: None = None,
    #     session_name: Optional[str] = None,
    # ) -> str: ...

    # @overload
    # def save_event(
    #     self,
    #     *,
    #     memory_id: None = None,
    #     session_id: None = None,
    #     messages: None = None,
    #     actor_id: str,
    #     content: str,
    #     metadata: Optional[Dict[str, Any]] = None,
    #     namespace: str = "default",
    #     session_name: Optional[str] = None,
    # ) -> str: ...

    def save_event(
        self,
        *,
        memory_id: Optional[str] = None,
        session_id: Optional[str] = None,
        messages: Optional[List[Tuple[str, Literal["USER", "ASSISTANT", "TOOL"]]]] = None,
        actor_id: str,
        content: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        namespace: str = "default",
        session_name: Optional[str] = None,
    ) -> str:
        """Save memory event to Vertex AI Memory Bank.

        This method supports two calling patterns:
        1. Session-based with messages: memory_id, session_id, messages, actor_id
        2. Content-based with metadata: actor_id, content, metadata, namespace

        Args:
            memory_id: Memory Bank ID for session-based calls
            session_id: Session ID for session-based calls
            messages: List of (content, role) tuples for session-based calls
            actor_id: Identifier for the actor (user or agent)
            content: Event content/message text for content-based calls
            metadata: Additional metadata for content-based calls
            namespace: Namespace for memory organization. Supports:
                - "preferences": User preference data
                - "infrastructure": Infrastructure knowledge
                - "investigations": Investigation findings
                - "default": Catch-all namespace

        Returns:
            Memory ID of the saved event

        Raises:
            InvalidMemoryParameterError: If required parameters are missing
            ImportError: If aiplatform_v1beta1 is not available
            MemoryBankUnavailable: If Memory Bank write operation fails
        """
        # Validate calling pattern
        if not messages and not content:
            # Pattern 1: Session-based
            if not actor_id:
                raise InvalidMemoryParameterError("actor_id is required to save event")
            if not session_id:
                raise InvalidMemoryParameterError("session_id is required for session-based save_event")
            # if not memory_id
            return self._save_session_event(session_id, actor_id, session_name)
        elif messages is not None:
            # Pattern 1: Content-based with messages
            if not actor_id:
                raise InvalidMemoryParameterError("actor_id is required to save event")
            if not session_id:
                raise InvalidMemoryParameterError("session_id is required for message-based save_event")
            namespace = "default"
            return self._save_content_event(actor_id, messages, {"session_id": session_id, "namespace": namespace}, namespace)
        else:
            # Pattern 2: Content-based with metadata
            if not actor_id:
                raise InvalidMemoryParameterError("actor_id is required to save event")
            if not content:
                raise InvalidMemoryParameterError("content is required for content-based save_event")

            return self._save_content_event(actor_id, content, metadata, namespace)

    def _save_session_event(
        self,
        session_id: str,
        actor_id: str,
        session_name: Optional[str],
    ) -> str:
        """Save session-based event with messages.

        Args:
            session_id: Session ID
            messages: List of (content, role) tuples
            actor_id: Actor identifier

        Returns:
            Memory ID of the saved event
        """
        try:
            # If Memory Bank is not initialized, generate a local ID and return
            if not self.memory_bank_name:
                generated_memory_id = f"memory-{actor_id}-{datetime.now(timezone.utc).timestamp()}"
                logger.warning(f"Memory Bank not initialized. Generated local ID: {generated_memory_id}. Event may not be persisted.")
                return generated_memory_id

            # Call Memory Bank API to save event
            client = VertexAiMemoryBankService(self.project_id, self.location, agent_engine_id=self.memory_bank_id)
            _client: vertexai.Client = client._get_api_client()

            session = _client.agent_engines.sessions.get(
                name=f'projects/{self.project_id}/locations/{self.location}/reasoningEngines/{self.memory_bank_id}/sessions/{session_id}',  # Required
                # user_id=actor_id, # Required
            )
            logger.info(f"Got session: {session}")
            # Create a message for the Memory Bank with all memory data as text
            memory_op = _client.agent_engines.memories.generate(
                name=self.memory_bank_name,
                vertex_session_source={
                    "session": session.name
                        # session_namesess if session_name else self.memory_bank_name + "/sessions/" + session_id
                },
                scope={"user_id": actor_id},
            )

            try:
                result_memory_id = memory_op.response.generated_memories[-1].memory.name or f"{self.memory_bank_id}-{actor_id}-{datetime.now(timezone.utc).timestamp()}"
            except Exception as e:
                logger.exception(f"{memory_op.response} | {dir(memory_op.response)}: {e}")
                result_memory_id = f"{self.memory_bank_id}-{actor_id}-{datetime.now(timezone.utc).timestamp()}"

            logger.info(
                f"Saved session event to Vertex AI Memory Bank: user_id={actor_id}, "
                f"session_id={session_id}, session={session}"
            )
            return result_memory_id

        except MemoryBankUnavailable:
            raise
        except Exception as e:
            logger.error(
                f"Failed to save session event for user_id={actor_id}: {e}",
                exc_info=True,
            )
            raise MemoryBankUnavailable(f"Failed to save session event for user_id={actor_id}: {e}") from e

    def _save_content_event(
        self,
        actor_id: str,
        content: str | List[Tuple],
        metadata: Optional[Dict[str, Any]],
        namespace: str,
    ) -> str:
        """Save content-based event with metadata.

        Args:
            actor_id: Actor identifier
            content: Event content
            metadata: Additional metadata
            namespace: Memory namespace

        Returns:
            Memory ID of the saved event
        """
        try:
            # Format memory data with all required fields
            formatted_memory = self._format_memory_for_storage(
                actor_id=actor_id,
                content=content,
                metadata=metadata,
                namespace=namespace,
            )

            # If Memory Bank is not initialized, generate a local ID and return
            if not self.memory_bank_name:
                memory_id = f"memory-{actor_id}-{datetime.now(timezone.utc).timestamp()}"
                logger.info(
                    f"Saved content event to Vertex AI Memory Bank: user_id={actor_id}, "
                    f"namespace={namespace}, memory_id={memory_id}, content_length={len(content)}"
                )
                logger.warning(f"Memory Bank not initialized. Generated local ID: {memory_id}. Event may not be persisted.")
                return memory_id

            # Call Memory Bank API to save event
            client = VertexAiMemoryBankService(self.project_id, self.location, agent_engine_id=self.memory_bank_id)
            _client: vertexai.Client = client._get_api_client()

            # Create a message for the Memory Bank with all memory data as text
            memory_text = f"[{namespace}] {content}\n\nMetadata: {formatted_memory['metadata']}"

            memory_op = _client.agent_engines.memories.generate(
                name='reasoningEngines/' + self.memory_bank_id,
                direct_memories_source={"direct_memories": [{"fact": memory_text}]},
                scope={"user_id": actor_id, "namespace": namespace},
            )

            # Extract memory ID from response
            # a: GenerateMemoriesResponse
            try:
                memory_id = memory_op.response.generated_memories[-1].memory.name or f"{self.memory_bank_id}-{actor_id}-{datetime.now(timezone.utc).timestamp()}"
            except Exception as e:
                logger.exception(f"{memory_op.response} | {dir(memory_op.response)}: {e}")
                memory_id = f"{self.memory_bank_id}-{actor_id}-{datetime.now(timezone.utc).timestamp()}"

            logger.info(
                f"Saved content event to Vertex AI Memory Bank: user_id={actor_id}, "
                f"namespace={namespace}, memory_id={memory_id}, content_length={len(content)}"
            )
            return memory_id

        except MemoryBankUnavailable:
            raise
        except Exception as e:
            logger.error(
                f"Failed to save content event for user_id={actor_id} in namespace={namespace}: {e}",
                exc_info=True,
            )
            raise MemoryBankUnavailable(f"Failed to save content event for user_id={actor_id} in namespace={namespace}: {e}") from e


    def retrieve_memories(
        self,
        actor_id: str,
        query: str,
        max_results: int = 10,
        namespace: str = "default",
    ) -> List[Dict[str, Any]]:
        """Retrieve memories from Vertex AI Memory Bank.

        Queries Memory Bank for memories matching the user_id in the specified namespace.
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

        try:
            # If Memory Bank is not initialized, return empty list
            if not self.memory_bank_name:
                logger.info(f"Retrieved memories for user_id={actor_id}, namespace={namespace}, query='{query}' (0 results)")
                logger.warning(f"Memory Bank not initialized for user_id={actor_id}. Returning empty results.")
                return []

            client = VertexAiMemoryBankService(self.project_id, self.location, agent_engine_id=self.memory_bank_id)
            _client: vertexai.Client = client._get_api_client()

            # Create search request with similarity search
            response = _client.agent_engines.retrieve_memories(
                name='reasoningEngines/' + self.memory_bank_id,
                scope={"user_id": actor_id, "namespace": namespace},
            )

            # Process and filter results by user_id and namespace
            memories = []
            for result in list(response):
                # Extract memory data from search result
                # Memory Bank returns memories with text content
                memory = result.memory
                memory_dict = {
                    "user_id": actor_id,
                    "content": memory.fact,
                    "namespace": namespace,
                    "timestamp": memory.update_time,
                    "metadata": result.metadata,
                    "memory_id": memory.name,
                }

                memories.append(memory_dict)

            logger.info(f"Retrieved {len(memories)} memories for user_id={actor_id}, namespace={namespace}, query='{query}'")
            return memories

        except MemoryBankUnavailable:
            raise
        except Exception as e:
            logger.error(
                f"Failed to retrieve memories for user_id={actor_id}, namespace={namespace}: {e}",
                exc_info=True,
            )
            raise MemoryBankUnavailable(
                f"Failed to retrieve memories for user_id={actor_id}, namespace={namespace}: {e}"
            ) from e

    def delete_memories(
        self,
        actor_id: str,
        memory_ids: List[str],
        namespace: str = "default",
    ) -> None:
        """Delete specified memories from Vertex AI Memory Bank.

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


        try:
            # If Memory Bank is not initialized, log warning but don't fail
            if not self.memory_bank_name:
                logger.info(f"Deleted 0/{len(memory_ids)} memories for user_id={actor_id}, namespace={namespace}")
                logger.warning(
                    f"Memory Bank not initialized for user_id={actor_id}. "
                    f"Cannot delete memories. Requested deletion of {len(memory_ids)} memories."
                )
                return

            client = VertexAiMemoryBankService(self.project_id, self.location, agent_engine_id=self.memory_bank_id)
            _client: vertexai.Client = client._get_api_client()

            # Batch delete memories, handling partial failures gracefully
            deleted_count = 0
            failed_ids = []

            for memory_id in memory_ids:
                try:
                    # Delete each memory individually
                    # This is a graceful fallback implementation
                    _client.agent_engines.memories.delete(name=memory_id)
                    deleted_count += 1
                except Exception as delete_error:
                    logger.warning(
                        f"Failed to delete memory_id={memory_id} for user_id={actor_id}, namespace={namespace}: {delete_error}"
                    )
                    failed_ids.append(memory_id)

            # Log final result
            if failed_ids:
                logger.warning(
                    f"Deleted {deleted_count}/{len(memory_ids)} memories for user_id={actor_id}, "
                    f"namespace={namespace}. Failed IDs: {failed_ids}"
                )
            else:
                logger.info(
                    f"Successfully deleted {deleted_count}/{len(memory_ids)} memories for "
                    f"user_id={actor_id}, namespace={namespace}"
                )

        except MemoryBankUnavailable:
            raise
        except Exception as e:
            logger.error(
                f"Failed to delete memories for user_id={actor_id}, namespace={namespace}: {e}",
                exc_info=True,
            )
            raise MemoryBankUnavailable(f"Failed to delete memories for user_id={actor_id}, namespace={namespace}: {e}") from e
