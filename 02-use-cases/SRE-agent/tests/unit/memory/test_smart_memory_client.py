"""Unit tests for SmartMemoryClient with fallback mechanism."""

from unittest.mock import MagicMock, patch

import pytest

from sre_agent.memory.smart_memory_client import SmartMemoryClient


@pytest.fixture
def mock_firestore_db():
    """Fixture providing a mocked Firestore client."""
    with patch("sre_agent.memory.firestore_client.firestore.Client") as mock_client:
        db = MagicMock()
        mock_client.return_value = db
        yield db


@pytest.fixture
def mock_memory_bank_client():
    """Fixture providing a mocked Memory Bank client."""
    with patch(
        "sre_agent.memory.vertex_memory_client.VertexAIMemoryClient"
    ) as mock_client:
        yield mock_client


class TestSmartMemoryClientInit:
    """Tests for SmartMemoryClient initialization."""

    def test_init_with_both_backends_available(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test initialization with both Memory Bank and Firestore available."""
        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        assert client.project_id == "test-project"
        assert client.location == "us-central1"
        assert client.prefer_memory_bank is True
        assert client._memory_bank_available is True
        assert client._active_backend == "memory_bank"
        assert client._firestore_client is not None

    def test_init_fallback_to_firestore_on_memory_bank_failure(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test initialization falls back to Firestore when Memory Bank fails."""
        mock_memory_bank_client.side_effect = Exception("Memory Bank unavailable")

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        assert client._memory_bank_available is False
        assert client._active_backend == "firestore"
        assert client._firestore_client is not None

    def test_init_memory_bank_not_imported(self, mock_firestore_db):
        """Test initialization when google-cloud-aiplatform is not installed."""
        with patch(
            "sre_agent.memory.vertex_memory_client.VertexAIMemoryClient",
            side_effect=ImportError("Not installed"),
        ):
            client = SmartMemoryClient(
                project_id="test-project", location="us-central1"
            )

            assert client._memory_bank_available is False
            assert client._active_backend == "firestore"
            assert client._firestore_client is not None

    def test_init_memory_bank_disabled(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test initialization with prefer_memory_bank=False."""
        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(
            project_id="test-project",
            location="us-central1",
            prefer_memory_bank=False,
        )

        # Memory Bank should not be initialized if prefer_memory_bank is False
        assert client.prefer_memory_bank is False
        # Active backend should be firestore since Memory Bank wasn't attempted
        assert client._active_backend == "firestore"

    def test_init_missing_project_id(self, mock_firestore_db):
        """Test initialization fails without project_id."""
        from sre_agent.memory import InvalidMemoryParameterError

        with pytest.raises(InvalidMemoryParameterError, match="project_id is required"):
            SmartMemoryClient(project_id="", location="us-central1")

    def test_init_custom_collection_name(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test initialization with custom Firestore collection name."""
        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(
            project_id="test-project",
            location="us-central1",
            collection_name="custom_memories",
        )

        assert client.collection_name == "custom_memories"

    def test_init_both_backends_fail(self, mock_memory_bank_client):
        """Test initialization fails if both backends are unavailable."""
        from sre_agent.memory import MemoryOperationFailed

        mock_memory_bank_client.side_effect = Exception("Memory Bank failed")

        with patch(
            "sre_agent.memory.firestore_client.firestore.Client"
        ) as mock_firestore:
            mock_firestore.side_effect = Exception("Firestore failed")

            with pytest.raises(
                MemoryOperationFailed,
                match="Failed to initialize both Memory Bank and Firestore clients",
            ):
                SmartMemoryClient(project_id="test-project", location="us-central1")


class TestSaveEventWithFallback:
    """Tests for save_event method with fallback logic."""

    def test_save_event_memory_bank_success(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test save_event succeeds on Memory Bank."""
        mock_mb_instance = MagicMock()
        mock_mb_instance.save_event.return_value = "memory-id-123"
        mock_memory_bank_client.return_value = mock_mb_instance

        client = SmartMemoryClient(project_id="test-project", location="us-central1")
        memory_id = client.save_event(
            actor_id="user-123",
            content="test content",
            metadata={"key": "value"},
            namespace="preferences",
        )

        assert memory_id == "memory-id-123"
        mock_mb_instance.save_event.assert_called_once()
        assert client._fallback_count == 0

    def test_save_event_fallback_to_firestore(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test save_event falls back to Firestore on Memory Bank error."""
        # Setup Memory Bank to fail
        mock_mb_instance = MagicMock()
        mock_mb_instance.save_event.side_effect = Exception("Memory Bank error")
        mock_memory_bank_client.return_value = mock_mb_instance

        # Setup Firestore to succeed
        mock_doc_ref = MagicMock()
        mock_doc_ref.id = "firestore-doc-123"
        mock_collection = MagicMock()
        mock_collection.add.return_value = (None, mock_doc_ref)

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        client = SmartMemoryClient(project_id="test-project", location="us-central1")
        memory_id = client.save_event(
            actor_id="user-123",
            content="test content",
            metadata={},
            namespace="default",
        )

        assert memory_id == "firestore-doc-123"
        assert client._active_backend == "firestore"
        assert client._fallback_count == 1

    def test_save_event_with_retry_logic(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test save_event retries on transient errors."""
        # Setup Memory Bank to fail first, then succeed
        mock_mb_instance = MagicMock()
        mock_mb_instance.save_event.side_effect = [
            Exception("Transient error"),
            "memory-id-456",  # Success on retry
        ]
        mock_memory_bank_client.return_value = mock_mb_instance

        client = SmartMemoryClient(project_id="test-project", location="us-central1")
        memory_id = client.save_event(
            actor_id="user-123", content="test", metadata={}, namespace="default"
        )

        assert memory_id == "memory-id-456"
        assert client._fallback_count == 0  # No fallback needed

    def test_save_event_empty_actor_id(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test save_event fails with empty actor_id."""
        from sre_agent.memory import InvalidMemoryParameterError

        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        with pytest.raises(InvalidMemoryParameterError, match="actor_id is required"):
            client.save_event(
                actor_id="", content="test", metadata={}, namespace="default"
            )

    def test_save_event_empty_content(self, mock_firestore_db, mock_memory_bank_client):
        """Test save_event fails with empty content."""
        from sre_agent.memory import InvalidMemoryParameterError

        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        with pytest.raises(InvalidMemoryParameterError, match="content is required"):
            client.save_event(
                actor_id="user-123", content="", metadata={}, namespace="default"
            )

    def test_save_event_both_backends_fail(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test save_event fails when both backends fail."""
        # Memory Bank fails
        mock_mb_instance = MagicMock()
        mock_mb_instance.save_event.side_effect = Exception("Memory Bank error")
        mock_memory_bank_client.return_value = mock_mb_instance

        # Firestore fails
        mock_collection_ref = MagicMock()
        mock_collection_ref.document.side_effect = Exception("Firestore error")
        mock_firestore_db.collection.return_value = mock_collection_ref

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        with pytest.raises(Exception, match="failed on both backends"):
            client.save_event(
                actor_id="user-123", content="test", metadata={}, namespace="default"
            )

        assert client._fallback_count == 1


class TestRetrieveMemoriesWithFallback:
    """Tests for retrieve_memories method with fallback logic."""

    def test_retrieve_memories_memory_bank_success(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test retrieve_memories succeeds on Memory Bank."""
        mock_mb_instance = MagicMock()
        mock_mb_instance.retrieve_memories.return_value = [
            {"memory_id": "mem-1", "content": "test"}
        ]
        mock_memory_bank_client.return_value = mock_mb_instance

        client = SmartMemoryClient(project_id="test-project", location="us-central1")
        memories = client.retrieve_memories(
            actor_id="user-123",
            query="test query",
            max_results=10,
            namespace="preferences",
        )

        assert len(memories) == 1
        assert memories[0]["memory_id"] == "mem-1"
        assert client._fallback_count == 0

    def test_retrieve_memories_fallback_to_firestore(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test retrieve_memories falls back to Firestore on Memory Bank error."""
        # Memory Bank fails
        mock_mb_instance = MagicMock()
        mock_mb_instance.retrieve_memories.side_effect = Exception("Memory Bank error")
        mock_memory_bank_client.return_value = mock_mb_instance

        # Firestore succeeds
        mock_doc1 = MagicMock()
        mock_doc1.id = "firestore-doc-1"
        mock_doc1.to_dict.return_value = {
            "actor_id": "user-123",
            "content": "firestore memory",
        }

        mock_query = MagicMock()
        mock_query.where.return_value = mock_query
        mock_query.order_by.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.stream.return_value = [mock_doc1]

        mock_collection = MagicMock()
        mock_collection.where.return_value = mock_query

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        client = SmartMemoryClient(project_id="test-project", location="us-central1")
        memories = client.retrieve_memories(
            actor_id="user-123", query="test", max_results=10, namespace="default"
        )

        assert len(memories) == 1
        assert memories[0]["doc_id"] == "firestore-doc-1"
        assert client._active_backend == "firestore"
        assert client._fallback_count == 1

    def test_retrieve_memories_empty_actor_id(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test retrieve_memories fails with empty actor_id."""
        from sre_agent.memory import InvalidMemoryParameterError

        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        with pytest.raises(InvalidMemoryParameterError, match="actor_id is required"):
            client.retrieve_memories(
                actor_id="", query="test", max_results=10, namespace="default"
            )

    def test_retrieve_memories_empty_namespace(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test retrieve_memories fails with empty namespace."""
        from sre_agent.memory import InvalidMemoryParameterError

        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        with pytest.raises(InvalidMemoryParameterError, match="namespace is required"):
            client.retrieve_memories(
                actor_id="user-123", query="test", max_results=10, namespace=""
            )


class TestDeleteMemoriesWithFallback:
    """Tests for delete_memories method with fallback logic."""

    def test_delete_memories_memory_bank_success(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test delete_memories succeeds on Memory Bank."""
        mock_mb_instance = MagicMock()
        mock_mb_instance.delete_memories.return_value = None
        mock_memory_bank_client.return_value = mock_mb_instance

        client = SmartMemoryClient(project_id="test-project", location="us-central1")
        result = client.delete_memories(
            actor_id="user-123",
            memory_ids=["mem-1", "mem-2"],
            namespace="preferences",
        )

        assert result is None
        mock_mb_instance.delete_memories.assert_called_once()
        assert client._fallback_count == 0

    def test_delete_memories_fallback_to_firestore(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test delete_memories falls back to Firestore on Memory Bank error."""
        # Memory Bank fails
        mock_mb_instance = MagicMock()
        mock_mb_instance.delete_memories.side_effect = Exception("Memory Bank error")
        mock_memory_bank_client.return_value = mock_mb_instance

        # Firestore succeeds
        mock_doc_ref = MagicMock()

        mock_collection = MagicMock()
        mock_collection.document.return_value = mock_doc_ref

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        client = SmartMemoryClient(project_id="test-project", location="us-central1")
        result = client.delete_memories(
            actor_id="user-123", memory_ids=["doc-1"], namespace="default"
        )

        assert result is None
        assert client._active_backend == "firestore"
        assert client._fallback_count == 1

    def test_delete_memories_empty_actor_id(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test delete_memories fails with empty actor_id."""
        from sre_agent.memory import InvalidMemoryParameterError

        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        with pytest.raises(InvalidMemoryParameterError, match="actor_id is required"):
            client.delete_memories(
                actor_id="", memory_ids=["doc-1"], namespace="default"
            )

    def test_delete_memories_empty_ids_list(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test delete_memories fails with empty memory_ids list."""
        from sre_agent.memory import InvalidMemoryParameterError

        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        with pytest.raises(
            InvalidMemoryParameterError, match="memory_ids list cannot be empty"
        ):
            client.delete_memories(
                actor_id="user-123", memory_ids=[], namespace="default"
            )

    def test_delete_memories_empty_namespace(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test delete_memories fails with empty namespace."""
        from sre_agent.memory import InvalidMemoryParameterError

        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        with pytest.raises(InvalidMemoryParameterError, match="namespace is required"):
            client.delete_memories(
                actor_id="user-123", memory_ids=["doc-1"], namespace=""
            )


class TestFallbackFromFirestore:
    """Tests for fallback scenarios when Firestore is primary."""

    def test_fallback_to_memory_bank_when_firestore_primary(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test fallback to Memory Bank when Firestore is primary."""
        # Setup Memory Bank
        mock_mb_instance = MagicMock()
        mock_mb_instance.save_event.return_value = "memory-id-789"
        mock_memory_bank_client.return_value = mock_mb_instance

        # Create client with Firestore as primary
        client = SmartMemoryClient(
            project_id="test-project",
            location="us-central1",
            prefer_memory_bank=False,
        )

        # Manually set up the scenario
        client._active_backend = "firestore"
        client._memory_bank_client = mock_mb_instance

        # Now test fallback: Firestore will fail, Memory Bank should work
        mock_collection_ref = MagicMock()
        mock_collection_ref.document.side_effect = Exception(
            "Firestore transient error"
        )
        mock_firestore_db.collection.return_value = mock_collection_ref

        memory_id = client.save_event(
            actor_id="user-123", content="test", metadata={}, namespace="default"
        )

        assert memory_id == "memory-id-789"
        assert client._active_backend == "memory_bank"
        assert client._fallback_count == 1


class TestFallbackMetrics:
    """Tests for fallback metrics tracking."""

    def test_get_fallback_metrics_initial_state(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test get_fallback_metrics returns correct initial state."""
        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(project_id="test-project", location="us-central1")
        metrics = client.get_fallback_metrics()

        assert metrics["fallback_count"] == 0
        assert metrics["active_backend"] == "memory_bank"
        assert metrics["memory_bank_available"] is True
        assert metrics["firestore_available"] is True

    def test_get_fallback_metrics_after_fallback(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test get_fallback_metrics after a fallback event."""
        mock_mb_instance = MagicMock()
        mock_mb_instance.save_event.side_effect = Exception("Memory Bank error")
        mock_memory_bank_client.return_value = mock_mb_instance

        mock_doc_ref = MagicMock()
        mock_doc_ref.id = "doc-123"
        mock_collection = MagicMock()
        mock_collection.add.return_value = (None, mock_doc_ref)

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        client = SmartMemoryClient(project_id="test-project", location="us-central1")
        client.save_event(
            actor_id="user-123", content="test", metadata={}, namespace="default"
        )

        metrics = client.get_fallback_metrics()

        assert metrics["fallback_count"] == 1
        assert metrics["active_backend"] == "firestore"
        assert metrics["memory_bank_available"] is True
        assert metrics["firestore_available"] is True

    def test_reset_fallback_metrics(self, mock_firestore_db, mock_memory_bank_client):
        """Test reset_fallback_metrics clears the counter."""
        mock_mb_instance = MagicMock()
        mock_memory_bank_client.return_value = mock_mb_instance
        mock_mb_instance.save_event.side_effect = Exception("Error")

        mock_doc_ref = MagicMock()
        mock_doc_ref.id = "doc-123"
        mock_collection = MagicMock()
        mock_collection.add.return_value = (None, mock_doc_ref)

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        client = SmartMemoryClient(project_id="test-project", location="us-central1")
        client.save_event(
            actor_id="user-123", content="test", metadata={}, namespace="default"
        )

        assert client.get_fallback_metrics()["fallback_count"] == 1

        client.reset_fallback_metrics()

        assert client.get_fallback_metrics()["fallback_count"] == 0


class TestMultipleOperationsSequential:
    """Tests for sequential operations with fallback."""

    def test_multiple_save_operations_with_mixed_results(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test multiple save operations with fallback occurring on second."""
        mock_mb_instance = MagicMock()
        # First call succeeds, second fails, then we retry on Firestore
        mock_mb_instance.save_event.side_effect = [
            "memory-id-1",
            Exception("Memory Bank error"),
        ]
        mock_memory_bank_client.return_value = mock_mb_instance

        # Setup Firestore for fallback
        mock_doc_ref = MagicMock()
        mock_doc_ref.id = "firestore-doc-2"
        mock_collection = MagicMock()
        mock_collection.add.return_value = (None, mock_doc_ref)

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        # First save on Memory Bank
        id1 = client.save_event(
            actor_id="user-123", content="test1", metadata={}, namespace="default"
        )
        assert id1 == "memory-id-1"
        assert client._fallback_count == 0

        # Second save - Memory Bank fails, falls back to Firestore
        id2 = client.save_event(
            actor_id="user-123", content="test2", metadata={}, namespace="default"
        )
        assert id2 == "firestore-doc-2"
        assert client._fallback_count == 1
        assert client._active_backend == "firestore"

        # Third save should use Firestore as primary now
        # Setup for success
        mock_doc_ref_3 = MagicMock()
        mock_doc_ref_3.id = "firestore-doc-3"
        mock_collection.add.return_value = (None, mock_doc_ref_3)

        id3 = client.save_event(
            actor_id="user-123", content="test3", metadata={}, namespace="default"
        )
        assert id3 == "firestore-doc-3"


class TestBaseClientInterface:
    """Tests to ensure SmartMemoryClient implements BaseMemoryClient interface."""

    def test_implements_base_client_interface(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test that SmartMemoryClient implements all BaseMemoryClient methods."""
        from sre_agent.memory.base import BaseMemoryClient

        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        assert isinstance(client, BaseMemoryClient)
        assert hasattr(client, "save_event")
        assert hasattr(client, "retrieve_memories")
        assert hasattr(client, "delete_memories")
        assert callable(client.save_event)
        assert callable(client.retrieve_memories)
        assert callable(client.delete_memories)
