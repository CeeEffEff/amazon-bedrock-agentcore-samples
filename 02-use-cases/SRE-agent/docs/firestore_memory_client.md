# Firestore Memory Client Documentation

## Overview

The `FirestoreMemoryClient` is a fallback memory storage system for the SRE Agent that uses Google Cloud Firestore as a persistent backend. It implements the `BaseMemoryClient` interface and provides reliable memory storage when the primary Bedrock Memory system is unavailable.

## Architecture

### Class Hierarchy

```
BaseMemoryClient (abstract)
├── SREMemoryClient (AWS Bedrock Memory)
└── FirestoreMemoryClient (Google Cloud Firestore) <- Current Implementation
```

### Data Model

The client uses a hierarchical Firestore structure:

```
sre_agent_memories/
├── preferences/
│   └── events/
│       └── [document with event data]
├── infrastructure/
│   └── events/
│       └── [document with event data]
└── investigations/
    └── events/
        └── [document with event data]
```

Each namespace is a top-level document with an `events` subcollection containing the actual memory events.

## Features

### Core CRUD Operations

#### 1. Save Event (`save_event`)

Stores a memory event with timestamp and metadata.

**Method Signature:**
```python
def save_event(
    self,
    actor_id: str,
    content: str,
    metadata: Dict[str, Any],
    namespace: str = "default"
) -> str:
```

**Parameters:**
- `actor_id`: Identifier for the actor (user or agent)
- `content`: Event content/message text
- `metadata`: Additional metadata dictionary
- `namespace`: Namespace for memory organization (preferences, infrastructure, investigations, or custom)

**Returns:**
- Document ID of the saved event

**Example:**
```python
client = FirestoreMemoryClient(project_id="my-gcp-project")
doc_id = client.save_event(
    actor_id="user-123",
    content="Database CPU usage spike detected",
    metadata={"severity": "high", "component": "database"},
    namespace="infrastructure"
)
```

#### 2. Retrieve Memories (`retrieve_memories`)

Queries memories by actor_id in a specific namespace, ordered by timestamp.

**Method Signature:**
```python
def retrieve_memories(
    self,
    actor_id: str,
    query: str,
    max_results: int = 10,
    namespace: str = "default"
) -> List[Dict[str, Any]]:
```

**Parameters:**
- `actor_id`: Identifier for the actor to query
- `query`: Search query string (for logging/future semantic search)
- `max_results`: Maximum number of results (default: 10)
- `namespace`: Namespace to search in (default: "default")

**Returns:**
- List of memory dictionaries, each containing:
  - `actor_id`: The actor who created the memory
  - `content`: The memory content
  - `metadata`: Associated metadata
  - `timestamp`: When the memory was created
  - `namespace`: The namespace it belongs to
  - `doc_id`: Firestore document ID (for deletion)

**Example:**
```python
memories = client.retrieve_memories(
    actor_id="user-123",
    query="recent infrastructure issues",
    max_results=5,
    namespace="infrastructure"
)
for memory in memories:
    print(f"[{memory['timestamp']}] {memory['content']}")
```

#### 3. Delete Memories (`delete_memories`)

Removes specified memories by their document IDs.

**Method Signature:**
```python
def delete_memories(
    self,
    actor_id: str,
    memory_ids: List[str],
    namespace: str = "default"
) -> None:
```

**Parameters:**
- `actor_id`: Identifier for the actor (used for validation)
- `memory_ids`: List of document IDs to delete
- `namespace`: Namespace containing the memories (default: "default")

**Example:**
```python
client.delete_memories(
    actor_id="user-123",
    memory_ids=["doc-1", "doc-2", "doc-3"],
    namespace="infrastructure"
)
```

### Utility Methods

#### Get Namespace Document Count

Retrieves the number of events in a namespace.

**Method Signature:**
```python
def get_namespace_doc_count(self, namespace: str) -> int:
```

**Example:**
```python
count = client.get_namespace_doc_count("preferences")
print(f"Total preferences stored: {count}")
```

#### Cleanup Old Memories

Deletes memories older than the specified retention period.

**Method Signature:**
```python
def cleanup_old_memories(self, namespace: str, days_retention: int) -> int:
```

**Parameters:**
- `namespace`: Namespace to clean up
- `days_retention`: Keep only memories created within this many days

**Returns:**
- Number of documents deleted

**Example:**
```python
deleted = client.cleanup_old_memories(
    namespace="infrastructure",
    days_retention=30
)
print(f"Deleted {deleted} old infrastructure memories")
```

## Namespace Support

The client supports multiple namespaces for organizing different types of memories:

### Standard Namespaces

1. **preferences** - User preference data
   - Stores user settings, escalation policies, notification preferences
   - Example: `FirestoreMemoryClient.save_event(..., namespace="preferences")`

2. **infrastructure** - Infrastructure knowledge
   - Stores infrastructure patterns, dependencies, configurations
   - Example: `FirestoreMemoryClient.save_event(..., namespace="infrastructure")`

3. **investigations** - Investigation findings
   - Stores investigation summaries, timelines, root cause analysis
   - Example: `FirestoreMemoryClient.save_event(..., namespace="investigations")`

### Custom Namespaces

You can also use custom namespace names for specialized use cases:

```python
client.save_event(
    actor_id="agent-1",
    content="Custom analysis result",
    metadata={"type": "analysis"},
    namespace="custom_analysis"
)
```

## Error Handling

The client implements comprehensive error handling:

### Input Validation

All methods validate required parameters and raise `ValueError` for invalid inputs:

```python
# Raises ValueError: "actor_id is required to save event"
client.save_event(actor_id="", content="test", metadata={})

# Raises ValueError: "content is required to save event"
client.save_event(actor_id="user-1", content="", metadata={})

# Raises ValueError: "memory_ids list cannot be empty"
client.delete_memories(actor_id="user-1", memory_ids=[])
```

### Firestore Errors

Connection and query errors are caught and logged, with exceptions re-raised for caller handling:

```python
try:
    client.save_event(actor_id="user-1", content="test", metadata={})
except Exception as e:
    logger.error(f"Failed to save event: {e}")
    # Handle gracefully in your application
```

### Partial Failure Handling

For batch operations like `delete_memories`, partial failures are handled gracefully:

```python
# If deleting doc-2 fails, doc-1 and doc-3 are still deleted
# A warning is logged for the failed deletion
client.delete_memories(
    actor_id="user-1",
    memory_ids=["doc-1", "doc-2", "doc-3"],
    namespace="default"
)
```

## Usage Examples

### Example 1: Basic Memory Storage

```python
from sre_agent.memory import FirestoreMemoryClient

# Initialize client
client = FirestoreMemoryClient(project_id="my-gcp-project")

# Save a preference
doc_id = client.save_event(
    actor_id="on-call-engineer",
    content="Escalate database issues to DBA team",
    metadata={"escalation_level": 2, "team": "DBA"},
    namespace="preferences"
)

# Retrieve preferences later
preferences = client.retrieve_memories(
    actor_id="on-call-engineer",
    query="escalation preferences",
    namespace="preferences"
)
```

### Example 2: Infrastructure Knowledge

```python
# Save infrastructure knowledge
client.save_event(
    actor_id="platform-team",
    content="Database cluster has 3 replicas with read-only endpoints",
    metadata={
        "component": "database",
        "replicas": 3,
        "ha": True
    },
    namespace="infrastructure"
)

# Retrieve infrastructure knowledge
infra_data = client.retrieve_memories(
    actor_id="platform-team",
    query="database configuration",
    max_results=10,
    namespace="infrastructure"
)
```

### Example 3: Investigation Summaries

```python
# Save investigation findings
doc_id = client.save_event(
    actor_id="incident-123",
    content="Root cause: Memory leak in cache layer. Fixed by cache eviction policy update.",
    metadata={
        "severity": "critical",
        "duration_minutes": 45,
        "mttr": True
    },
    namespace="investigations"
)

# Retrieve investigation history
investigations = client.retrieve_memories(
    actor_id="incident-123",
    query="root cause",
    namespace="investigations"
)

# Clean up old investigations after 60 days
deleted = client.cleanup_old_memories(
    namespace="investigations",
    days_retention=60
)
```

### Example 4: Memory Management

```python
# Monitor namespace size
count = client.get_namespace_doc_count("preferences")
print(f"Total preferences: {count}")

# Perform maintenance cleanup
deleted_prefs = client.cleanup_old_memories("preferences", days_retention=90)
deleted_infra = client.cleanup_old_memories("infrastructure", days_retention=30)
deleted_invs = client.cleanup_old_memories("investigations", days_retention=60)

print(f"Cleaned up {deleted_prefs + deleted_infra + deleted_invs} total memories")
```

## Integration with SRE Agent

The `FirestoreMemoryClient` can be used as a fallback when the primary Bedrock Memory system is unavailable:

```python
from sre_agent.memory import FirestoreMemoryClient, SREMemoryClient

# Try primary system first, fall back to Firestore
try:
    memory_client = SREMemoryClient()
except Exception:
    logger.warning("Bedrock Memory unavailable, using Firestore fallback")
    memory_client = FirestoreMemoryClient(project_id="my-gcp-project")

# Use the client the same way regardless of backend
doc_id = memory_client.save_event(
    actor_id="user-123",
    content="Infrastructure update",
    metadata={"version": "1.2.3"}
)
```

## Testing

The implementation includes comprehensive unit tests covering:

- Initialization and configuration
- All CRUD operations
- Namespace isolation
- Error handling
- Partial failure scenarios
- Utility methods

Run tests with:

```bash
pytest tests/unit/memory/test_firestore_client.py -v
```

## Configuration

### Firestore Setup

Before using the client, ensure:

1. **Google Cloud Project**: Create a project or use an existing one
2. **Firestore Database**: Enable Firestore in your GCP project
3. **Authentication**: Set up credentials (service account or default application credentials)
4. **Permissions**: Ensure the service account has Firestore read/write permissions

### Initialize Client

```python
client = FirestoreMemoryClient(
    project_id="your-gcp-project-id",
    collection_name="sre_agent_memories"  # Optional, defaults to "sre_agent_memories"
)
```

## Performance Considerations

### Query Performance

- Queries are indexed by `actor_id` and `timestamp`
- Results are ordered by timestamp descending for most recent first
- Use `max_results` parameter to limit result size for large datasets

### Cleanup Strategy

- Run `cleanup_old_memories` periodically to maintain storage efficiency
- Adjust `days_retention` based on memory requirements
- Consider running cleanup during off-peak hours

### Cost Optimization

- Firestore charges per read/write/delete operation
- Batch operations when possible
- Use namespaces to organize and manage data retention separately

## Limitations and Future Work

### Current Limitations

1. **No Semantic Search**: Unlike Bedrock Memory's semantic strategy, Firestore queries are exact matches
2. **Manual Retention**: No automatic expiry; cleanup must be scheduled manually
3. **No Summary Generation**: Unlike Bedrock Memory's summary strategy, summaries must be provided in content

### Future Enhancements (TODOs)

- TODO: Implement full-text search for more sophisticated queries
- TODO: Add vector embeddings for semantic similarity search
- TODO: Implement automatic TTL (Time To Live) for documents
- TODO: Add metrics/monitoring for Firestore operations
- TODO: Support for cross-namespace queries

## Troubleshooting

### Connection Issues

```
Exception: "PERMISSION_DENIED: 7 PERMISSION_DENIED"
```

**Solution**: Verify Google Cloud credentials and Firestore permissions

### Project Not Found

```
Exception: "Project not found: invalid-project-id"
```

**Solution**: Check that `project_id` parameter matches your actual GCP project ID

### Collection Not Found

This is normal - Firestore creates collections on first write. Ensure you have write permissions.

## Related Documentation

- [Google Cloud Firestore Documentation](https://cloud.google.com/firestore/docs)
- [SRE Agent Memory System](./memory-system.md)
- [BaseMemoryClient Interface](../sre_agent/memory/base.py)
