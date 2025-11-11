"""Unit tests for Firestore memory client."""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from sre_agent.memory.firestore_client import FirestoreMemoryClient


@pytest.fixture
def mock_firestore_db():
    """Fixture providing a mocked Firestore client."""
    with patch("sre_agent.memory.firestore_client.firestore.Client") as mock_client:
        db = MagicMock()
        mock_client.return_value = db
        yield db


@pytest.fixture
def firestore_client(mock_firestore_db):
    """Fixture providing a FirestoreMemoryClient instance with mocked Firestore."""
    return FirestoreMemoryClient(
        project_id="test-project", collection_name="test_memories"
    )


class TestFirestoreMemoryClientInit:
    """Tests for FirestoreMemoryClient initialization."""

    def test_init_success(self, mock_firestore_db):
        """Test successful client initialization."""
        client = FirestoreMemoryClient(project_id="test-project")

        assert client.project_id == "test-project"
        assert client.collection_name == "sre_agent_memories"
        assert client.db is not None

    def test_init_custom_collection_name(self, mock_firestore_db):
        """Test initialization with custom collection name."""
        client = FirestoreMemoryClient(
            project_id="test-project", collection_name="custom_collection"
        )

        assert client.collection_name == "custom_collection"

    def test_init_missing_project_id(self):
        """Test initialization fails without project_id."""
        from sre_agent.memory import InvalidMemoryParameterError

        with pytest.raises(InvalidMemoryParameterError, match="project_id is required"):
            FirestoreMemoryClient(project_id="")

    def test_init_none_project_id(self):
        """Test initialization fails with None project_id."""
        from sre_agent.memory import InvalidMemoryParameterError

        with pytest.raises(InvalidMemoryParameterError, match="project_id is required"):
            FirestoreMemoryClient(project_id=None)

    def test_init_firestore_error(self):
        """Test initialization handles Firestore client errors."""
        with patch("sre_agent.memory.firestore_client.firestore.Client") as mock_client:
            mock_client.side_effect = Exception("Connection failed")

            with pytest.raises(Exception, match="Connection failed"):
                FirestoreMemoryClient(project_id="test-project")


class TestSaveEvent:
    """Tests for save_event method."""

    def test_save_event_success(self, firestore_client, mock_firestore_db):
        """Test successful event save."""
        # Setup mock return
        mock_doc_ref = MagicMock()
        mock_doc_ref.id = "doc-123"
        mock_collection = MagicMock()
        mock_collection.add.return_value = (None, mock_doc_ref)

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        # Call save_event
        doc_id = firestore_client.save_event(
            actor_id="user-123",
            content="test content",
            metadata={"key": "value"},
            namespace="preferences",
        )

        assert doc_id == "doc-123"
        mock_firestore_db.collection.assert_called_once_with("test_memories")
        mock_collection_ref.document.assert_called_once_with("preferences")

    def test_save_event_empty_actor_id(self, firestore_client):
        """Test save_event fails with empty actor_id."""
        from sre_agent.memory import InvalidMemoryParameterError

        with pytest.raises(InvalidMemoryParameterError, match="actor_id is required"):
            firestore_client.save_event(
                actor_id="", content="test", metadata={}, namespace="default"
            )

    def test_save_event_empty_content(self, firestore_client):
        """Test save_event fails with empty content."""
        from sre_agent.memory import InvalidMemoryParameterError

        with pytest.raises(InvalidMemoryParameterError, match="content is required"):
            firestore_client.save_event(
                actor_id="user-123", content="", metadata={}, namespace="default"
            )

    def test_save_event_default_namespace(self, firestore_client, mock_firestore_db):
        """Test save_event uses default namespace."""
        mock_doc_ref = MagicMock()
        mock_doc_ref.id = "doc-456"
        mock_collection = MagicMock()
        mock_collection.add.return_value = (None, mock_doc_ref)

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        # Save without specifying namespace
        firestore_client.save_event(
            actor_id="user-123", content="test content", metadata={}
        )

        # Verify default namespace was used
        mock_collection_ref.document.assert_called_once_with("default")

    def test_save_event_with_metadata(self, firestore_client, mock_firestore_db):
        """Test save_event stores metadata correctly."""
        mock_doc_ref = MagicMock()
        mock_doc_ref.id = "doc-789"

        captured_data = {}

        def capture_add(data):
            captured_data.update(data)
            return (None, mock_doc_ref)

        mock_collection = MagicMock()
        mock_collection.add.side_effect = capture_add

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        metadata = {"severity": "high", "component": "database"}
        firestore_client.save_event(
            actor_id="user-123",
            content="test",
            metadata=metadata,
            namespace="infrastructure",
        )

        assert "content" in captured_data
        assert "actor_id" in captured_data
        assert "timestamp" in captured_data
        assert "namespace" in captured_data

    def test_save_event_firestore_error(self, firestore_client, mock_firestore_db):
        """Test save_event handles Firestore errors."""
        mock_collection_ref = MagicMock()
        mock_collection_ref.document.side_effect = Exception("Firestore error")
        mock_firestore_db.collection.return_value = mock_collection_ref

        with pytest.raises(Exception, match="Firestore error"):
            firestore_client.save_event(
                actor_id="user-123", content="test", metadata={}, namespace="default"
            )


class TestRetrieveMemories:
    """Tests for retrieve_memories method."""

    def test_retrieve_memories_success(self, firestore_client, mock_firestore_db):
        """Test successful memory retrieval."""
        # Setup mock documents
        mock_doc1 = MagicMock()
        mock_doc1.id = "doc-1"
        mock_doc1.to_dict.return_value = {
            "actor_id": "user-123",
            "content": "memory 1",
            "timestamp": datetime.now(timezone.utc),
            "namespace": "preferences",
        }

        mock_doc2 = MagicMock()
        mock_doc2.id = "doc-2"
        mock_doc2.to_dict.return_value = {
            "actor_id": "user-123",
            "content": "memory 2",
            "timestamp": datetime.now(timezone.utc),
            "namespace": "preferences",
        }

        mock_query = MagicMock()
        mock_query.where.return_value = mock_query
        mock_query.order_by.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.stream.return_value = [mock_doc1, mock_doc2]

        mock_collection = MagicMock()
        mock_collection.where.return_value = mock_query

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        memories = firestore_client.retrieve_memories(
            actor_id="user-123",
            query="test query",
            max_results=10,
            namespace="preferences",
        )

        assert len(memories) == 2
        assert memories[0]["doc_id"] == "doc-1"
        assert memories[1]["doc_id"] == "doc-2"
        assert all(m["actor_id"] == "user-123" for m in memories)

    def test_retrieve_memories_empty_actor_id(self, firestore_client):
        """Test retrieve_memories fails with empty actor_id."""
        from sre_agent.memory import InvalidMemoryParameterError

        with pytest.raises(InvalidMemoryParameterError, match="actor_id is required"):
            firestore_client.retrieve_memories(
                actor_id="", query="test", max_results=10, namespace="default"
            )

    def test_retrieve_memories_empty_namespace(self, firestore_client):
        """Test retrieve_memories fails with empty namespace."""
        from sre_agent.memory import InvalidMemoryParameterError

        with pytest.raises(InvalidMemoryParameterError, match="namespace is required"):
            firestore_client.retrieve_memories(
                actor_id="user-123", query="test", max_results=10, namespace=""
            )

    def test_retrieve_memories_default_namespace(
        self, firestore_client, mock_firestore_db
    ):
        """Test retrieve_memories uses default namespace."""
        mock_query = MagicMock()
        mock_query.where.return_value = mock_query
        mock_query.order_by.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.stream.return_value = []

        mock_collection = MagicMock()
        mock_collection.where.return_value = mock_query

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        firestore_client.retrieve_memories(
            actor_id="user-123", query="test query", max_results=10
        )

        mock_collection_ref.document.assert_called_once_with("default")

    def test_retrieve_memories_orders_by_timestamp(
        self, firestore_client, mock_firestore_db
    ):
        """Test that retrieve_memories orders by timestamp descending."""
        mock_query = MagicMock()
        order_by_result = MagicMock()
        order_by_result.limit.return_value = MagicMock(
            stream=MagicMock(return_value=[])
        )

        mock_query.where.return_value = mock_query
        mock_query.order_by.return_value = order_by_result

        mock_collection = MagicMock()
        mock_collection.where.return_value = mock_query

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        firestore_client.retrieve_memories(
            actor_id="user-123", query="test", max_results=5, namespace="infrastructure"
        )

        mock_query.order_by.assert_called_once()
        call_args = mock_query.order_by.call_args
        assert "timestamp" in str(call_args) or call_args[0][0] == "timestamp"

    def test_retrieve_memories_firestore_error(
        self, firestore_client, mock_firestore_db
    ):
        """Test retrieve_memories handles Firestore errors."""
        mock_collection_ref = MagicMock()
        mock_collection_ref.document.side_effect = Exception("Firestore query error")
        mock_firestore_db.collection.return_value = mock_collection_ref

        with pytest.raises(Exception, match="Firestore query error"):
            firestore_client.retrieve_memories(
                actor_id="user-123", query="test", max_results=10, namespace="default"
            )


class TestDeleteMemories:
    """Tests for delete_memories method."""

    def test_delete_memories_success(self, firestore_client, mock_firestore_db):
        """Test successful memory deletion."""
        mock_doc_ref = MagicMock()

        mock_collection = MagicMock()
        mock_collection.document.return_value = mock_doc_ref

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        firestore_client.delete_memories(
            actor_id="user-123", memory_ids=["doc-1", "doc-2"], namespace="preferences"
        )

        assert mock_doc_ref.delete.call_count == 2

    def test_delete_memories_empty_actor_id(self, firestore_client):
        """Test delete_memories fails with empty actor_id."""
        from sre_agent.memory import InvalidMemoryParameterError

        with pytest.raises(InvalidMemoryParameterError, match="actor_id is required"):
            firestore_client.delete_memories(
                actor_id="", memory_ids=["doc-1"], namespace="default"
            )

    def test_delete_memories_empty_ids_list(self, firestore_client):
        """Test delete_memories fails with empty memory_ids list."""
        from sre_agent.memory import InvalidMemoryParameterError

        with pytest.raises(
            InvalidMemoryParameterError, match="memory_ids list cannot be empty"
        ):
            firestore_client.delete_memories(
                actor_id="user-123", memory_ids=[], namespace="default"
            )

    def test_delete_memories_empty_namespace(self, firestore_client):
        """Test delete_memories fails with empty namespace."""
        from sre_agent.memory import InvalidMemoryParameterError

        with pytest.raises(InvalidMemoryParameterError, match="namespace is required"):
            firestore_client.delete_memories(
                actor_id="user-123", memory_ids=["doc-1"], namespace=""
            )

    def test_delete_memories_partial_failure(self, firestore_client, mock_firestore_db):
        """Test delete_memories handles partial failures gracefully."""
        mock_doc_ref1 = MagicMock()
        mock_doc_ref2 = MagicMock()
        mock_doc_ref2.delete.side_effect = Exception("Delete failed")
        mock_doc_ref3 = MagicMock()

        def get_doc_ref(doc_id):
            if doc_id == "doc-1":
                return mock_doc_ref1
            elif doc_id == "doc-2":
                return mock_doc_ref2
            else:
                return mock_doc_ref3

        mock_collection = MagicMock()
        mock_collection.document.side_effect = get_doc_ref

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        # Should not raise, but log warning for failed deletion
        firestore_client.delete_memories(
            actor_id="user-123",
            memory_ids=["doc-1", "doc-2", "doc-3"],
            namespace="investigations",
        )

        assert mock_doc_ref1.delete.called
        assert mock_doc_ref3.delete.called

    def test_delete_memories_default_namespace(
        self, firestore_client, mock_firestore_db
    ):
        """Test delete_memories uses default namespace."""
        mock_doc_ref = MagicMock()
        mock_collection = MagicMock()
        mock_collection.document.return_value = mock_doc_ref

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        firestore_client.delete_memories(actor_id="user-123", memory_ids=["doc-1"])

        mock_collection_ref.document.assert_called_once_with("default")


class TestUtilityMethods:
    """Tests for utility methods like cleanup and count."""

    def test_get_namespace_doc_count(self, firestore_client, mock_firestore_db):
        """Test getting document count for a namespace."""
        mock_doc1 = MagicMock()
        mock_doc2 = MagicMock()

        mock_collection = MagicMock()
        mock_collection.stream.return_value = [mock_doc1, mock_doc2]

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        count = firestore_client.get_namespace_doc_count("preferences")

        assert count == 2

    def test_cleanup_old_memories_invalid_days(self, firestore_client):
        """Test cleanup_old_memories fails with invalid days_retention."""
        from sre_agent.memory import InvalidMemoryParameterError

        with pytest.raises(
            InvalidMemoryParameterError,
            match="days_retention must be a positive integer",
        ):
            firestore_client.cleanup_old_memories("preferences", days_retention=0)

        with pytest.raises(
            InvalidMemoryParameterError,
            match="days_retention must be a positive integer",
        ):
            firestore_client.cleanup_old_memories("preferences", days_retention=-1)

    def test_cleanup_old_memories_success(self, firestore_client, mock_firestore_db):
        """Test successful cleanup of old memories."""
        mock_doc_ref1 = MagicMock()
        mock_doc_ref2 = MagicMock()

        mock_query = MagicMock()
        order_by_result = MagicMock()
        order_by_result.stream.return_value = [mock_doc_ref1, mock_doc_ref2]

        mock_query.where.return_value = mock_query
        mock_query.order_by.return_value = order_by_result

        mock_collection = MagicMock()
        mock_collection.where.return_value = mock_query

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        deleted_count = firestore_client.cleanup_old_memories(
            "infrastructure", days_retention=30
        )

        assert deleted_count == 2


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
    def test_namespace_isolation(self, firestore_client, mock_firestore_db, namespace):
        """Test that different namespaces are properly isolated."""
        mock_doc_ref = MagicMock()
        mock_doc_ref.id = "doc-ns-test"
        mock_collection = MagicMock()
        mock_collection.add.return_value = (None, mock_doc_ref)

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        firestore_client.save_event(
            actor_id="user-123",
            content="test",
            metadata={},
            namespace=namespace,
        )

        mock_collection_ref.document.assert_called_once_with(namespace)

    def test_multiple_actors_in_same_namespace(
        self, firestore_client, mock_firestore_db
    ):
        """Test multiple actors can coexist in the same namespace."""
        mock_query = MagicMock()
        mock_query.where.return_value = mock_query
        mock_query.order_by.return_value = mock_query
        mock_query.limit.return_value = mock_query

        # Create documents for different actors
        mock_doc_actor1 = MagicMock()
        mock_doc_actor1.to_dict.return_value = {
            "actor_id": "user-1",
            "content": "data1",
        }

        mock_doc_actor2 = MagicMock()
        mock_doc_actor2.to_dict.return_value = {
            "actor_id": "user-2",
            "content": "data2",
        }

        mock_query.stream.return_value = [mock_doc_actor1]

        mock_collection = MagicMock()
        mock_collection.where.return_value = mock_query

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        # Retrieve memories for actor1
        memories = firestore_client.retrieve_memories(
            actor_id="user-1", query="test", namespace="infrastructure"
        )

        assert len(memories) == 1
        assert memories[0]["actor_id"] == "user-1"
