"""Custom exceptions for SRE agent memory system.

This module defines domain-specific exceptions for the memory system,
providing clear error types for different failure scenarios.
"""


class MemoryClientError(Exception):
    """Base exception for all memory client errors.

    Parent class for all memory-related exceptions. Use this for catching
    any memory system errors or when the specific error type is not needed.

    Examples:
        try:
            client.save_event(actor_id, content, {})
        except MemoryClientError as e:
            logger.error(f"Memory operation failed: {e}")
    """

    pass


class MemoryBankUnavailableError(MemoryClientError):
    """Exception raised when Vertex AI Memory Bank is unavailable.

    This exception is raised when:
    - Memory Bank service is in maintenance
    - Google Cloud Aiplatform library is not installed
    - Memory Bank initialization fails
    - All retry attempts exhausted

    Typically indicates fallback to Firestore should occur or that
    both backends are unavailable.

    Examples:
        try:
            memory_id = client.save_event(actor_id, content, {})
        except MemoryBankUnavailableError as e:
            logger.warning(f"Memory Bank unavailable: {e}. Using Firestore.")
    """

    pass


# Alias for backwards compatibility
MemoryBankUnavailable = MemoryBankUnavailableError


class FirestoreError(MemoryClientError):
    """Exception raised when Firestore operations fail.

    This exception is raised when:
    - Firestore client cannot be initialized
    - Google Cloud library is not properly configured
    - Firestore read/write operations fail
    - Network connectivity issues occur

    When this is raised during fallback, indicates that both backends
    have failed and the operation cannot proceed.

    Examples:
        try:
            memories = client.retrieve_memories(actor_id, "query")
        except FirestoreError as e:
            logger.error(f"Firestore operation failed: {e}")
            return []  # Return empty results as fallback
    """

    pass


class InvalidMemoryParameterError(MemoryClientError):
    """Exception raised for invalid input parameters.

    This exception is raised when:
    - Required parameters are missing or empty (actor_id, content, namespace)
    - Parameter types are incorrect
    - Parameter values are out of acceptable range

    These errors indicate caller mistakes and should be fixed before retrying.

    Examples:
        try:
            client.save_event("", content, {})  # Empty actor_id
        except InvalidMemoryParameterError as e:
            logger.error(f"Invalid parameter: {e}")
    """

    pass


class MemoryOperationFailed(MemoryClientError):
    """Exception raised when a memory operation fails on both backends.

    This exception is raised when:
    - Both Memory Bank and Firestore fail during fallback
    - All retry attempts are exhausted
    - The operation cannot be completed by any available backend

    This represents a critical failure requiring manual intervention
    or operation retry after service recovery.

    Examples:
        try:
            client.save_event(actor_id, content, {})
        except MemoryOperationFailed as e:
            logger.error(f"Critical failure - both backends down: {e}")
            # Alert operations team
    """

    pass
