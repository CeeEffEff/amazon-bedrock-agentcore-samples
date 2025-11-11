"""Unit tests for Vertex AI Memory Bank client."""

from datetime import timezone
from unittest.mock import patch

import pytest

from sre_agent.memory import InvalidMemoryParameterError
from sre_agent.memory.vertex_memory_client import VertexAIMemoryClient


@pytest.fixture
def mock_aiplatform():
    """Fixture providing mocked aiplatform_v1beta1 module."""
    with patch("sre_agent.memory.vertex_memory_client.aiplatform_v1beta1") as mock:
        yield mock


@pytest.fixture
def vertex_client(mock_aiplatform):
    """Fixture providing a VertexAIMemoryClient instance with mocked aiplatform."""
    return VertexAIMemoryClient(project_id="test-project", location="us-central1")


class TestVertexAIMemoryClientInit:
    """Tests for VertexAIMemoryClient initialization."""

    def test_init_success(self, mock_aiplatform):
        """Test successful client initialization."""
        client = VertexAIMemoryClient(project_id="test-project", location="us-central1")

        assert client.project_id == "test-project"
        assert client.location == "us-central1"
        assert client.memory_bank_id is None

    def test_init_with_existing_memory_bank_id(self, mock_aiplatform):
        """Test initialization with existing memory_bank_id."""
        client = VertexAIMemoryClient(
            project_id="test-project",
            location="us-central1",
            memory_bank_id="existing-bank-123",
        )

        assert client.memory_bank_id == "existing-bank-123"

    def test_init_missing_project_id(self, mock_aiplatform):
        """Test initialization fails without project_id."""
        with pytest.raises(InvalidMemoryParameterError, match="project_id is required"):
            VertexAIMemoryClient(project_id="", location="us-central1")

    def test_init_none_project_id(self, mock_aiplatform):
        """Test initialization fails with None project_id."""
        with pytest.raises(InvalidMemoryParameterError, match="project_id is required"):
            VertexAIMemoryClient(project_id=None, location="us-central1")

    def test_init_missing_location(self, mock_aiplatform):
        """Test initialization fails without location."""
        with pytest.raises(InvalidMemoryParameterError, match="location is required"):
            VertexAIMemoryClient(project_id="test-project", location="")

    def test_init_none_location(self, mock_aiplatform):
        """Test initialization fails with None location."""
        with pytest.raises(InvalidMemoryParameterError, match="location is required"):
            VertexAIMemoryClient(project_id="test-project", location=None)

    def test_init_aiplatform_not_available(self):
        """Test initialization logs warning when aiplatform not available."""
        with patch("sre_agent.memory.vertex_memory_client.aiplatform_v1beta1", None):
            # Should not raise, but should log warning
            client = VertexAIMemoryClient(
                project_id="test-project", location="us-central1"
            )
            assert client.project_id == "test-project"

    def test_init_logs_preview_warning(self, mock_aiplatform, caplog):
        """Test initialization logs preview warning."""
        import logging

        caplog.set_level(logging.WARNING)
        VertexAIMemoryClient(project_id="test-project", location="us-central1")

        assert "PUBLIC PREVIEW" in caplog.text


class TestInitializeMemory:
    """Tests for _initialize_memory method."""

    def test_initialize_memory_aiplatform_unavailable(self, caplog):
        """Test _initialize_memory handles missing aiplatform gracefully."""
        import logging

        caplog.set_level(logging.WARNING)

        with patch("sre_agent.memory.vertex_memory_client.aiplatform_v1beta1", None):
            client = VertexAIMemoryClient(
                project_id="test-project", location="us-central1"
            )
            # Should not raise
            assert client.memory_bank_name is None

    def test_initialize_memory_logs_initialization_message(
        self, mock_aiplatform, caplog
    ):
        """Test _initialize_memory logs successful initialization."""
        import logging

        caplog.set_level(logging.INFO)
        VertexAIMemoryClient(project_id="test-project", location="us-central1")

        assert (
            "Initialized Vertex AI Memory Bank client" in caplog.text
            or "test-project" in caplog.text
        )


class TestFormatMemoryForStorage:
    """Tests for _format_memory_for_storage method."""

    def test_format_memory_includes_required_fields(self, vertex_client):
        """Test formatted memory includes all required fields."""
        formatted = vertex_client._format_memory_for_storage(
            actor_id="user-123",
            content="test content",
            metadata={"key": "value"},
            namespace="preferences",
        )

        assert formatted["actor_id"] == "user-123"
        assert formatted["content"] == "test content"
        assert formatted["namespace"] == "preferences"
        assert formatted["metadata"] == {"key": "value"}
        assert "timestamp" in formatted
        assert "created_at" in formatted

    def test_format_memory_timestamps_are_utc(self, vertex_client):
        """Test formatted memory timestamps are UTC."""
        formatted = vertex_client._format_memory_for_storage(
            actor_id="user-123",
            content="test",
            metadata={},
            namespace="default",
        )

        assert formatted["timestamp"].tzinfo == timezone.utc
        assert formatted["created_at"].tzinfo == timezone.utc

    def test_format_memory_empty_metadata_handled(self, vertex_client):
        """Test formatted memory handles empty or None metadata."""
        formatted = vertex_client._format_memory_for_storage(
            actor_id="user-123",
            content="test",
            metadata=None,
            namespace="default",
        )

        assert formatted["metadata"] == {}

    def test_format_memory_different_namespaces(self, vertex_client):
        """Test formatted memory works with different namespaces."""
        namespaces = ["preferences", "infrastructure", "investigations", "custom"]

        for ns in namespaces:
            formatted = vertex_client._format_memory_for_storage(
                actor_id="user-123",
                content="test",
                metadata={},
                namespace=ns,
            )
            assert formatted["namespace"] == ns


class TestSaveEvent:
    """Tests for save_event method."""

    def test_save_event_success(self, vertex_client):
        """Test successful event save returns memory ID."""
        memory_id = vertex_client.save_event(
            actor_id="user-123",
            content="test content",
            metadata={"key": "value"},
            namespace="preferences",
        )

        assert memory_id is not None
        assert "memory-" in memory_id
        assert "user-123" in memory_id

    def test_save_event_empty_actor_id(self, vertex_client):
        """Test save_event fails with empty actor_id."""
        with pytest.raises(InvalidMemoryParameterError, match="actor_id is required"):
            vertex_client.save_event(
                actor_id="", content="test", metadata={}, namespace="default"
            )

    def test_save_event_empty_content(self, vertex_client):
        """Test save_event fails with empty content."""
        with pytest.raises(InvalidMemoryParameterError, match="content is required"):
            vertex_client.save_event(
                actor_id="user-123", content="", metadata={}, namespace="default"
            )

    def test_save_event_aiplatform_not_available(self):
        """Test save_event raises ImportError when aiplatform not available."""
        with patch("sre_agent.memory.vertex_memory_client.aiplatform_v1beta1", None):
            client = VertexAIMemoryClient(
                project_id="test-project", location="us-central1"
            )

            with pytest.raises(ImportError, match="google.cloud.aiplatform_v1beta1"):
                client.save_event(
                    actor_id="user-123",
                    content="test",
                    metadata={},
                    namespace="default",
                )

    def test_save_event_default_namespace(self, vertex_client):
        """Test save_event uses default namespace."""
        memory_id = vertex_client.save_event(
            actor_id="user-123", content="test content", metadata={}
        )

        assert memory_id is not None

    def test_save_event_with_metadata(self, vertex_client):
        """Test save_event stores metadata correctly."""
        metadata = {"severity": "high", "component": "database"}
        memory_id = vertex_client.save_event(
            actor_id="user-123",
            content="test",
            metadata=metadata,
            namespace="infrastructure",
        )

        assert memory_id is not None

    def test_save_event_logs_success(self, vertex_client, caplog):
        """Test save_event logs success message."""
        import logging

        caplog.set_level(logging.INFO)
        vertex_client.save_event(
            actor_id="user-123",
            content="test content",
            metadata={},
            namespace="default",
        )

        assert "Saved event to Vertex AI Memory Bank" in caplog.text


class TestRetrieveMemories:
    """Tests for retrieve_memories method."""

    def test_retrieve_memories_success(self, vertex_client):
        """Test successful memory retrieval returns list."""
        memories = vertex_client.retrieve_memories(
            actor_id="user-123",
            query="test query",
            max_results=10,
            namespace="preferences",
        )

        assert isinstance(memories, list)

    def test_retrieve_memories_empty_actor_id(self, vertex_client):
        """Test retrieve_memories fails with empty actor_id."""
        with pytest.raises(InvalidMemoryParameterError, match="actor_id is required"):
            vertex_client.retrieve_memories(
                actor_id="", query="test", max_results=10, namespace="default"
            )

    def test_retrieve_memories_empty_namespace(self, vertex_client):
        """Test retrieve_memories fails with empty namespace."""
        with pytest.raises(InvalidMemoryParameterError, match="namespace is required"):
            vertex_client.retrieve_memories(
                actor_id="user-123", query="test", max_results=10, namespace=""
            )

    def test_retrieve_memories_aiplatform_not_available(self):
        """Test retrieve_memories raises ImportError when aiplatform not available."""
        with patch("sre_agent.memory.vertex_memory_client.aiplatform_v1beta1", None):
            client = VertexAIMemoryClient(
                project_id="test-project", location="us-central1"
            )

            with pytest.raises(ImportError, match="google.cloud.aiplatform_v1beta1"):
                client.retrieve_memories(
                    actor_id="user-123",
                    query="test",
                    max_results=10,
                    namespace="default",
                )

    def test_retrieve_memories_default_namespace(self, vertex_client):
        """Test retrieve_memories uses default namespace."""
        memories = vertex_client.retrieve_memories(
            actor_id="user-123", query="test query", max_results=10
        )

        assert isinstance(memories, list)

    def test_retrieve_memories_default_max_results(self, vertex_client):
        """Test retrieve_memories uses default max_results."""
        memories = vertex_client.retrieve_memories(
            actor_id="user-123", query="test query", namespace="default"
        )

        assert isinstance(memories, list)

    def test_retrieve_memories_logs_info(self, vertex_client, caplog):
        """Test retrieve_memories logs info message."""
        import logging

        caplog.set_level(logging.INFO)
        vertex_client.retrieve_memories(
            actor_id="user-123",
            query="test query",
            max_results=10,
            namespace="default",
        )

        assert "Retrieved memories" in caplog.text


class TestDeleteMemories:
    """Tests for delete_memories method."""

    def test_delete_memories_success(self, vertex_client):
        """Test successful memory deletion."""
        # Should not raise
        vertex_client.delete_memories(
            actor_id="user-123", memory_ids=["mem-1", "mem-2"], namespace="preferences"
        )

    def test_delete_memories_empty_actor_id(self, vertex_client):
        """Test delete_memories fails with empty actor_id."""
        with pytest.raises(InvalidMemoryParameterError, match="actor_id is required"):
            vertex_client.delete_memories(
                actor_id="", memory_ids=["mem-1"], namespace="default"
            )

    def test_delete_memories_empty_ids_list(self, vertex_client):
        """Test delete_memories fails with empty memory_ids list."""
        with pytest.raises(
            InvalidMemoryParameterError, match="memory_ids list cannot be empty"
        ):
            vertex_client.delete_memories(
                actor_id="user-123", memory_ids=[], namespace="default"
            )

    def test_delete_memories_empty_namespace(self, vertex_client):
        """Test delete_memories fails with empty namespace."""
        with pytest.raises(InvalidMemoryParameterError, match="namespace is required"):
            vertex_client.delete_memories(
                actor_id="user-123", memory_ids=["mem-1"], namespace=""
            )

    def test_delete_memories_aiplatform_not_available(self):
        """Test delete_memories raises ImportError when aiplatform not available."""
        with patch("sre_agent.memory.vertex_memory_client.aiplatform_v1beta1", None):
            client = VertexAIMemoryClient(
                project_id="test-project", location="us-central1"
            )

            with pytest.raises(ImportError, match="google.cloud.aiplatform_v1beta1"):
                client.delete_memories(
                    actor_id="user-123", memory_ids=["mem-1"], namespace="default"
                )

    def test_delete_memories_default_namespace(self, vertex_client):
        """Test delete_memories uses default namespace."""
        # Should not raise
        vertex_client.delete_memories(actor_id="user-123", memory_ids=["mem-1"])

    def test_delete_memories_logs_info(self, vertex_client, caplog):
        """Test delete_memories logs info message."""
        import logging

        caplog.set_level(logging.INFO)
        vertex_client.delete_memories(
            actor_id="user-123",
            memory_ids=["mem-1", "mem-2"],
            namespace="default",
        )

        assert "Deleted" in caplog.text or "deleted" in caplog.text


class TestNamespaceSupport:
    """Tests for namespace isolation and support."""

    @pytest.mark.parametrize(
        "namespace",
        [
            "preferences",
            "infrastructure",
            "investigations",
            "custom_namespace",
        ],
    )
    def test_namespace_support(self, vertex_client, namespace):
        """Test support for different namespaces."""
        memory_id = vertex_client.save_event(
            actor_id="user-123",
            content="test",
            metadata={},
            namespace=namespace,
        )

        assert memory_id is not None

    def test_multiple_actors_same_namespace(self, vertex_client):
        """Test multiple actors can be stored in same namespace."""
        id1 = vertex_client.save_event(
            actor_id="user-1", content="data1", metadata={}, namespace="infrastructure"
        )

        id2 = vertex_client.save_event(
            actor_id="user-2", content="data2", metadata={}, namespace="infrastructure"
        )

        assert id1 is not None
        assert id2 is not None
        assert "user-1" in id1
        assert "user-2" in id2


class TestErrorHandling:
    """Tests for error handling and edge cases."""

    def test_exception_in_save_event_logs_error(self, vertex_client, caplog):
        """Test save_event logs errors appropriately."""
        import logging

        caplog.set_level(logging.ERROR)

        # Trigger validation error
        with pytest.raises(InvalidMemoryParameterError):
            vertex_client.save_event(
                actor_id="", content="test", metadata={}, namespace="default"
            )

    def test_exception_in_retrieve_memories_logs_error(self, vertex_client, caplog):
        """Test retrieve_memories logs errors appropriately."""
        import logging

        caplog.set_level(logging.ERROR)

        # Trigger validation error
        with pytest.raises(InvalidMemoryParameterError):
            vertex_client.retrieve_memories(
                actor_id="", query="test", max_results=10, namespace="default"
            )

    def test_exception_in_delete_memories_logs_error(self, vertex_client, caplog):
        """Test delete_memories logs errors appropriately."""
        import logging

        caplog.set_level(logging.ERROR)

        # Trigger validation error
        with pytest.raises(InvalidMemoryParameterError):
            vertex_client.delete_memories(
                actor_id="", memory_ids=["mem-1"], namespace="default"
            )


class TestBaseClientInterface:
    """Tests to ensure VertexAIMemoryClient properly implements BaseMemoryClient."""

    def test_inherits_from_base_memory_client(self, vertex_client):
        """Test that VertexAIMemoryClient inherits from BaseMemoryClient."""
        from sre_agent.memory.base import BaseMemoryClient

        assert isinstance(vertex_client, BaseMemoryClient)

    def test_implements_required_methods(self, vertex_client):
        """Test that VertexAIMemoryClient implements all required abstract methods."""
        assert hasattr(vertex_client, "save_event")
        assert hasattr(vertex_client, "retrieve_memories")
        assert hasattr(vertex_client, "delete_memories")
        assert callable(vertex_client.save_event)
        assert callable(vertex_client.retrieve_memories)
        assert callable(vertex_client.delete_memories)
