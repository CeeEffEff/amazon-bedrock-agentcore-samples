"""Integration tests for memory system error handling and custom exceptions.

Tests cover:
- SmartMemoryClient fallback behavior
- Namespace isolation across clients
- Error scenarios and exception handling
- Memory Bank unavailable vs Firestore failures
"""

from unittest.mock import MagicMock, patch

import pytest

from sre_agent.memory import (
    FirestoreError,
    InvalidMemoryParameterError,
    MemoryBankUnavailable,
    MemoryClientError,
    MemoryOperationFailed,
    SmartMemoryClient,
)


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


class TestSmartMemoryClientFallback:
    """Integration tests for SmartMemoryClient fallback behavior."""

    def test_fallback_when_memory_bank_unavailable_on_init(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test automatic fallback to Firestore when Memory Bank unavailable on init."""
        # Memory Bank initialization raises MemoryBankUnavailable
        mock_memory_bank_client.side_effect = MemoryBankUnavailable(
            "Memory Bank service not available"
        )

        # Firestore succeeds
        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        assert client._active_backend == "firestore"
        assert not client._memory_bank_available
        assert client._firestore_client is not None

    def test_fallback_with_mixed_error_types(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test handling of different error types during fallback."""
        # Memory Bank fails with specific error
        mock_mb_instance = MagicMock()
        mock_mb_instance.save_event.side_effect = Exception(
            "Memory Bank: Connection timeout"
        )
        mock_memory_bank_client.return_value = mock_mb_instance

        # Setup Firestore success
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

        # Save event should fall back successfully
        memory_id = client.save_event(
            actor_id="user-123", content="test", metadata={}, namespace="default"
        )

        assert memory_id == "doc-123"
        assert client._active_backend == "firestore"

    def test_fallback_exhausts_retries_before_switching(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test that fallback waits for retries before switching backends."""
        # Memory Bank fails twice (max 1 retry)
        mock_mb_instance = MagicMock()
        mock_mb_instance.save_event.side_effect = [
            Exception("Transient error 1"),
            Exception("Transient error 2"),
        ]
        mock_memory_bank_client.return_value = mock_mb_instance

        # Setup Firestore success
        mock_doc_ref = MagicMock()
        mock_doc_ref.id = "firestore-doc"
        mock_collection = MagicMock()
        mock_collection.add.return_value = (None, mock_doc_ref)

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        # Save event should retry on Memory Bank, then fallback to Firestore
        memory_id = client.save_event(
            actor_id="user-123", content="test", metadata={}, namespace="default"
        )

        assert memory_id == "firestore-doc"
        assert mock_mb_instance.save_event.call_count == 2  # Initial + 1 retry


class TestNamespaceIsolation:
    """Integration tests for namespace isolation across clients."""

    def test_namespace_isolation_firestore(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test that different namespaces are properly isolated when using Firestore."""
        # Force Firestore backend by making Memory Bank fail
        mock_memory_bank_client.side_effect = MemoryBankUnavailable("Not available")

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        # Setup mock for namespace document access
        mock_doc_ref = MagicMock()
        mock_doc_ref.id = "doc-123"
        mock_collection = MagicMock()
        mock_collection.add.return_value = (None, mock_doc_ref)

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        # Save events to different namespaces
        client.save_event(
            actor_id="user-123",
            content="preference-data",
            metadata={},
            namespace="preferences",
        )

        client.save_event(
            actor_id="user-123",
            content="infrastructure-data",
            metadata={},
            namespace="infrastructure",
        )

        # Verify different namespace documents were accessed
        calls = mock_collection_ref.document.call_args_list
        assert len(calls) >= 2
        namespaces = [call[0][0] for call in calls]
        assert "preferences" in namespaces
        assert "infrastructure" in namespaces

    def test_multiple_actors_same_namespace(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test that multiple actors can coexist in the same namespace."""
        # Force Firestore backend to test isolation
        mock_memory_bank_client.side_effect = MemoryBankUnavailable("Not available")

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        # Setup Firestore mock for retrieving different actors
        mock_doc_user1 = MagicMock()
        mock_doc_user1.id = "doc-user1"
        mock_doc_user1.to_dict.return_value = {
            "actor_id": "user-1",
            "content": "user1 data",
        }

        mock_doc_user2 = MagicMock()
        mock_doc_user2.id = "doc-user2"
        mock_doc_user2.to_dict.return_value = {
            "actor_id": "user-2",
            "content": "user2 data",
        }

        mock_query = MagicMock()
        mock_query.where.return_value = mock_query
        mock_query.order_by.return_value = mock_query
        mock_query.limit.return_value = mock_query

        mock_collection = MagicMock()
        mock_collection.where.return_value = mock_query

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        # Setup first retrieval for user-1
        mock_query.stream.return_value = [mock_doc_user1]
        memories_user1 = client.retrieve_memories(
            actor_id="user-1",
            query="test",
            max_results=10,
            namespace="infrastructure",
        )

        # Setup second retrieval for user-2
        mock_query.stream.return_value = [mock_doc_user2]
        memories_user2 = client.retrieve_memories(
            actor_id="user-2",
            query="test",
            max_results=10,
            namespace="infrastructure",
        )

        # Verify correct actor IDs
        assert len(memories_user1) == 1
        assert memories_user1[0]["actor_id"] == "user-1"
        assert len(memories_user2) == 1
        assert memories_user2[0]["actor_id"] == "user-2"


class TestErrorScenarios:
    """Integration tests for error scenarios and exception handling."""

    def test_invalid_parameter_error_on_empty_actor_id(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test InvalidMemoryParameterError raised for empty actor_id."""
        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        with pytest.raises(InvalidMemoryParameterError, match="actor_id is required"):
            client.save_event(actor_id="", content="test", metadata={})

    def test_invalid_parameter_error_on_empty_content(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test InvalidMemoryParameterError raised for empty content."""
        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        with pytest.raises(InvalidMemoryParameterError, match="content is required"):
            client.save_event(actor_id="user-123", content="", metadata={})

    def test_invalid_parameter_error_on_empty_namespace(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test InvalidMemoryParameterError raised for empty namespace."""
        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        with pytest.raises(InvalidMemoryParameterError, match="namespace is required"):
            client.retrieve_memories(actor_id="user-123", query="test", namespace="")

    def test_invalid_parameter_error_on_empty_memory_ids(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test InvalidMemoryParameterError raised for empty memory_ids list."""
        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        with pytest.raises(
            InvalidMemoryParameterError, match="memory_ids list cannot be empty"
        ):
            client.delete_memories(actor_id="user-123", memory_ids=[])

    def test_invalid_parameter_error_on_init_empty_project_id(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test InvalidMemoryParameterError raised during init with empty project_id."""
        with pytest.raises(InvalidMemoryParameterError, match="project_id is required"):
            SmartMemoryClient(project_id="", location="us-central1")

    def test_memory_operation_failed_both_backends_down(self, mock_memory_bank_client):
        """Test MemoryOperationFailed when both backends fail."""
        mock_memory_bank_client.side_effect = MemoryBankUnavailable("Memory Bank down")

        with patch(
            "sre_agent.memory.firestore_client.firestore.Client"
        ) as mock_firestore:
            mock_firestore.side_effect = FirestoreError("Firestore down")

            with pytest.raises(
                MemoryOperationFailed,
                match="Failed to initialize both Memory Bank and Firestore",
            ):
                SmartMemoryClient(project_id="test-project", location="us-central1")

    def test_memory_operation_failed_on_save_both_backends_fail(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test MemoryOperationFailed when save fails on both backends."""
        # Memory Bank fails
        mock_mb_instance = MagicMock()
        mock_mb_instance.save_event.side_effect = Exception("Memory Bank error")
        mock_memory_bank_client.return_value = mock_mb_instance

        # Firestore also fails
        mock_collection_ref = MagicMock()
        mock_collection_ref.document.side_effect = Exception("Firestore error")
        mock_firestore_db.collection.return_value = mock_collection_ref

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        with pytest.raises(MemoryOperationFailed, match="failed on both backends"):
            client.save_event(actor_id="user-123", content="test", metadata={})

    def test_memory_operation_failed_on_retrieve_both_backends_fail(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test MemoryOperationFailed when retrieve fails on both backends."""
        # Memory Bank fails
        mock_mb_instance = MagicMock()
        mock_mb_instance.retrieve_memories.side_effect = Exception("Memory Bank error")
        mock_memory_bank_client.return_value = mock_mb_instance

        # Firestore also fails
        mock_query = MagicMock()
        mock_query.where.return_value = mock_query
        mock_query.order_by.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.stream.side_effect = Exception("Firestore query error")

        mock_collection = MagicMock()
        mock_collection.where.return_value = mock_query

        mock_namespace_ref = MagicMock()
        mock_namespace_ref.collection.return_value = mock_collection

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.return_value = mock_namespace_ref
        mock_firestore_db.collection.return_value = mock_collection_ref

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        with pytest.raises(MemoryOperationFailed, match="failed on both backends"):
            client.retrieve_memories(
                actor_id="user-123", query="test", namespace="default"
            )

    def test_memory_operation_failed_on_delete_both_backends_fail(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test MemoryOperationFailed when delete fails on both backends."""
        # Memory Bank fails
        mock_mb_instance = MagicMock()
        mock_mb_instance.delete_memories.side_effect = Exception("Memory Bank error")
        mock_memory_bank_client.return_value = mock_mb_instance

        # Firestore also fails
        mock_collection_ref = MagicMock()
        mock_collection_ref.document.side_effect = Exception("Firestore error")
        mock_firestore_db.collection.return_value = mock_collection_ref

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        with pytest.raises(MemoryOperationFailed, match="failed on both backends"):
            client.delete_memories(
                actor_id="user-123", memory_ids=["doc-1"], namespace="default"
            )


class TestExceptionHierarchy:
    """Integration tests for exception hierarchy and catching."""

    def test_catch_all_memory_client_errors(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test that all memory errors can be caught as MemoryClientError."""
        mock_memory_bank_client.return_value = MagicMock()

        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        # Test catching InvalidMemoryParameterError
        try:
            client.save_event(actor_id="", content="test", metadata={})
        except MemoryClientError:
            pass  # Expected
        else:
            pytest.fail(
                "Should have caught InvalidMemoryParameterError as MemoryClientError"
            )

        # Test catching MemoryOperationFailed
        mock_mb_instance = MagicMock()
        mock_mb_instance.save_event.side_effect = Exception("Error")
        mock_memory_bank_client.return_value = mock_mb_instance

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.side_effect = Exception("Error")
        mock_firestore_db.collection.return_value = mock_collection_ref

        # Create new client to pick up updated memory bank mock
        client2 = SmartMemoryClient(project_id="test-project", location="us-central1")

        try:
            client2.save_event(actor_id="user-123", content="test", metadata={})
        except MemoryClientError:
            pass  # Expected
        else:
            pytest.fail("Should have caught MemoryOperationFailed as MemoryClientError")

    def test_specific_exception_catching(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test that specific exceptions can be caught separately."""
        # InvalidMemoryParameterError can be caught specifically
        mock_memory_bank_client.return_value = MagicMock()
        client = SmartMemoryClient(project_id="test-project", location="us-central1")

        caught_specific = False
        try:
            client.save_event(actor_id="", content="test", metadata={})
        except InvalidMemoryParameterError:
            caught_specific = True

        assert caught_specific, (
            "Should have caught InvalidMemoryParameterError specifically"
        )

        # MemoryOperationFailed can be caught specifically
        mock_mb_instance = MagicMock()
        mock_mb_instance.save_event.side_effect = Exception("Error")
        mock_memory_bank_client.return_value = mock_mb_instance

        mock_collection_ref = MagicMock()
        mock_collection_ref.document.side_effect = Exception("Error")
        mock_firestore_db.collection.return_value = mock_collection_ref

        # Create new client to pick up updated mocks
        client2 = SmartMemoryClient(project_id="test-project", location="us-central1")

        caught_operation_failed = False
        try:
            client2.save_event(actor_id="user-123", content="test", metadata={})
        except MemoryOperationFailed:
            caught_operation_failed = True

        assert caught_operation_failed, (
            "Should have caught MemoryOperationFailed specifically"
        )


class TestFallbackMetricsAndRecovery:
    """Integration tests for fallback metrics and recovery scenarios."""

    def test_fallback_metrics_track_backend_switches(
        self, mock_firestore_db, mock_memory_bank_client
    ):
        """Test that fallback metrics accurately track backend switches."""
        # Memory Bank fails, Firestore succeeds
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

        # Initial metrics
        metrics = client.get_fallback_metrics()
        assert metrics["fallback_count"] == 0
        assert metrics["active_backend"] == "memory_bank"

        # Perform fallback operation
        client.save_event(actor_id="user-123", content="test", metadata={})

        # Metrics after fallback
        metrics = client.get_fallback_metrics()
        assert metrics["fallback_count"] == 1
        assert metrics["active_backend"] == "firestore"
        assert metrics["memory_bank_available"] is True
        assert metrics["firestore_available"] is True

    def test_fallback_metrics_reset(self, mock_firestore_db, mock_memory_bank_client):
        """Test resetting fallback metrics."""
        mock_mb_instance = MagicMock()
        mock_mb_instance.save_event.side_effect = Exception("Error")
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

        # Trigger fallback
        client.save_event(actor_id="user-123", content="test", metadata={})

        # Verify fallback occurred
        assert client.get_fallback_metrics()["fallback_count"] == 1

        # Reset metrics
        client.reset_fallback_metrics()

        # Verify reset
        assert client.get_fallback_metrics()["fallback_count"] == 0
