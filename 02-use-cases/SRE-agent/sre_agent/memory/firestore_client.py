"""Firestore fallback client for SRE agent memory system."""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List

from google.cloud import firestore

from .base import BaseMemoryClient
from .exceptions import (
    FirestoreError,
    InvalidMemoryParameterError,
)

logger = logging.getLogger(__name__)


class FirestoreMemoryClient(BaseMemoryClient):
    """Firestore-based memory client providing fallback storage when primary system is unavailable.

    This client extends BaseMemoryClient to provide persistent memory storage using
    Google Cloud Firestore. It supports namespace isolation for organizing memories
    by type (preferences, infrastructure, investigations).

    Attributes:
        project_id: Google Cloud project ID
        collection_name: Firestore collection name for storing memories
        db: Initialized Firestore client
    """

    def __init__(self, project_id: str, collection_name: str = "sre_agent_memories"):
        """Initialize Firestore memory client.

        Args:
            project_id: Google Cloud project ID for Firestore
            collection_name: Firestore collection name. Defaults to "sre_agent_memories"

        Raises:
            InvalidMemoryParameterError: If project_id is empty or None
            FirestoreError: If Firestore client initialization fails
        """
        if not project_id:
            raise InvalidMemoryParameterError(
                "project_id is required for FirestoreMemoryClient"
            )

        self.project_id = project_id
        self.collection_name = collection_name

        try:
            self.db = firestore.Client(project=project_id)
            logger.info(
                f"Initialized Firestore client for project {project_id} "
                f"using collection '{collection_name}'"
            )
        except Exception as e:
            logger.error(f"Failed to initialize Firestore client: {e}", exc_info=True)
            raise FirestoreError(f"Firestore client initialization failed: {e}") from e

    def save_event(
        self,
        actor_id: str,
        content: str,
        metadata: Dict[str, Any],
        namespace: str = "default",
    ) -> str:
        """Save memory event to Firestore.

        Stores an event with timestamp and metadata in the specified namespace.
        Returns the generated document ID.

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
            Document ID of the saved event

        Raises:
            InvalidMemoryParameterError: If actor_id or content is empty
            FirestoreError: If Firestore write operation fails
        """
        if not actor_id:
            raise InvalidMemoryParameterError("actor_id is required to save event")
        if not content:
            raise InvalidMemoryParameterError("content is required to save event")

        try:
            timestamp = datetime.now(timezone.utc)

            event_data = {
                "actor_id": actor_id,
                "content": content,
                "namespace": namespace,
                "metadata": metadata or {},
                "timestamp": timestamp,
                "created_at": timestamp,
            }

            # Add event to subcollection organized by namespace
            collection_ref = self.db.collection(self.collection_name)
            namespace_ref = collection_ref.document(namespace)
            events_ref = namespace_ref.collection("events")

            doc_ref = events_ref.add(event_data)
            doc_id = doc_ref[1].id

            logger.info(
                f"Saved event to Firestore: actor_id={actor_id}, namespace={namespace}, "
                f"doc_id={doc_id}, content_length={len(content)}"
            )

            return doc_id

        except Exception as e:
            logger.error(
                f"Failed to save event for actor_id={actor_id} in namespace={namespace}: {e}",
                exc_info=True,
            )
            raise FirestoreError(
                f"Failed to save event for actor_id={actor_id}: {e}"
            ) from e

    def retrieve_memories(
        self,
        actor_id: str,
        query: str,
        max_results: int = 10,
        namespace: str = "default",
    ) -> List[Dict[str, Any]]:
        """Retrieve memories from Firestore.

        Queries Firestore for memories matching the actor_id in the specified namespace.
        Results are ordered by timestamp (newest first) and limited to max_results.

        Args:
            actor_id: Identifier for the actor (user or agent)
            query: Search query string (used for logging/filtering if needed)
            max_results: Maximum number of results to return. Defaults to 10
            namespace: Namespace to search in. Defaults to "default"

        Returns:
            List of memory dictionaries, ordered by timestamp descending.
            Each memory contains: actor_id, content, metadata, timestamp, namespace, doc_id

        Raises:
            InvalidMemoryParameterError: If actor_id or namespace is empty
            FirestoreError: If Firestore query fails
        """
        if not actor_id:
            raise InvalidMemoryParameterError(
                "actor_id is required to retrieve memories"
            )
        if not namespace:
            raise InvalidMemoryParameterError(
                "namespace is required to retrieve memories"
            )

        try:
            collection_ref = self.db.collection(self.collection_name)
            namespace_ref = collection_ref.document(namespace)
            events_ref = namespace_ref.collection("events")

            # Query for memories matching actor_id, ordered by timestamp descending
            query_result = (
                events_ref.where("actor_id", "==", actor_id)
                .order_by("timestamp", direction=firestore.Query.DESCENDING)
                .limit(max_results)
                .stream()
            )

            memories = []
            for doc in query_result:
                memory = doc.to_dict()
                memory["doc_id"] = doc.id  # Include document ID for deletion
                memories.append(memory)

            logger.info(
                f"Retrieved {len(memories)} memories for actor_id={actor_id}, "
                f"namespace={namespace}, query='{query}'"
            )

            return memories

        except Exception as e:
            logger.error(
                f"Failed to retrieve memories for actor_id={actor_id}, namespace={namespace}: {e}",
                exc_info=True,
            )
            raise FirestoreError(
                f"Failed to retrieve memories for actor_id={actor_id}: {e}"
            ) from e

    def delete_memories(
        self, actor_id: str, memory_ids: List[str], namespace: str = "default"
    ) -> None:
        """Delete specified memories from Firestore.

        Removes documents by their IDs within the specified namespace.

        Args:
            actor_id: Identifier for the actor (user or agent) - used for validation
            memory_ids: List of document IDs to delete
            namespace: Namespace containing the memories. Defaults to "default"

        Raises:
            InvalidMemoryParameterError: If actor_id, memory_ids, or namespace is empty
            FirestoreError: If Firestore delete operation fails
        """
        if not actor_id:
            raise InvalidMemoryParameterError("actor_id is required to delete memories")
        if not memory_ids:
            raise InvalidMemoryParameterError("memory_ids list cannot be empty")
        if not namespace:
            raise InvalidMemoryParameterError(
                "namespace is required to delete memories"
            )

        try:
            collection_ref = self.db.collection(self.collection_name)
            namespace_ref = collection_ref.document(namespace)
            events_ref = namespace_ref.collection("events")

            deleted_count = 0
            for doc_id in memory_ids:
                try:
                    events_ref.document(doc_id).delete()
                    deleted_count += 1
                except Exception as doc_error:
                    logger.warning(
                        f"Failed to delete memory doc_id={doc_id} for actor_id={actor_id}: {doc_error}"
                    )

            logger.info(
                f"Deleted {deleted_count}/{len(memory_ids)} memories for actor_id={actor_id}, "
                f"namespace={namespace}"
            )

        except Exception as e:
            logger.error(
                f"Failed to delete memories for actor_id={actor_id}, namespace={namespace}: {e}",
                exc_info=True,
            )
            raise FirestoreError(
                f"Failed to delete memories for actor_id={actor_id}: {e}"
            ) from e

    def get_namespace_doc_count(self, namespace: str) -> int:
        """Get count of events in a namespace.

        Utility method to check memory usage in a namespace.

        Args:
            namespace: Namespace to count documents in

        Returns:
            Number of documents in the namespace

        Raises:
            Exception: If Firestore query fails
        """
        try:
            collection_ref = self.db.collection(self.collection_name)
            namespace_ref = collection_ref.document(namespace)
            events_ref = namespace_ref.collection("events")

            count = 0
            for _ in events_ref.stream():
                count += 1

            logger.debug(f"Namespace '{namespace}' contains {count} events")
            return count

        except Exception as e:
            logger.error(
                f"Failed to count events in namespace '{namespace}': {e}", exc_info=True
            )
            raise

    def cleanup_old_memories(self, namespace: str, days_retention: int) -> int:
        """Delete memories older than the retention period.

        Utility method for memory maintenance to clean up old events.

        Args:
            namespace: Namespace to clean up
            days_retention: Keep only memories created within this many days

        Returns:
            Number of documents deleted

        Raises:
            InvalidMemoryParameterError: If days_retention is not positive
            FirestoreError: If Firestore operations fail
        """
        if days_retention <= 0:
            raise InvalidMemoryParameterError(
                "days_retention must be a positive integer"
            )

        try:
            from datetime import timedelta

            collection_ref = self.db.collection(self.collection_name)
            namespace_ref = collection_ref.document(namespace)
            events_ref = namespace_ref.collection("events")

            cutoff_time = datetime.now(timezone.utc) - timedelta(days=days_retention)

            old_docs = (
                events_ref.where("created_at", "<", cutoff_time)
                .order_by("created_at")
                .stream()
            )

            deleted_count = 0
            for doc in old_docs:
                doc.reference.delete()
                deleted_count += 1

            logger.info(
                f"Cleaned up {deleted_count} old memories from namespace '{namespace}' "
                f"(retention: {days_retention} days)"
            )

            return deleted_count

        except Exception as e:
            logger.error(
                f"Failed to cleanup old memories in namespace '{namespace}': {e}",
                exc_info=True,
            )
            raise FirestoreError(
                f"Failed to cleanup old memories in namespace '{namespace}': {e}"
            ) from e
