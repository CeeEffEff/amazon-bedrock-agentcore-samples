"""Base memory client interface for SRE agent memory system."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List


class BaseMemoryClient(ABC):
    """Base class for memory clients. WARNING: Memory Bank is PUBLIC PREVIEW."""

    @abstractmethod
    def save_event(
        self,
        actor_id: str,
        content: str,
        metadata: Dict[str, Any],
        namespace: str = "default",
    ) -> str:
        """Save memory event. Returns memory ID."""
        pass

    @abstractmethod
    def retrieve_memories(
        self,
        actor_id: str,
        query: str,
        max_results: int = 10,
        namespace: str = "default",
    ) -> List[Dict[str, Any]]:
        """Retrieve memories via similarity search."""
        pass

    @abstractmethod
    def delete_memories(
        self, actor_id: str, memory_ids: List[str], namespace: str = "default"
    ) -> None:
        """Delete specified memories."""
        pass
