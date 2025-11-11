"""Tests for memory tool schemas and Vertex AI compatibility."""

import json
from unittest.mock import Mock

import pytest

from sre_agent.memory.client import SREMemoryClient
from sre_agent.memory.tools import (
    RetrieveMemoryInput,
    RetrieveMemoryTool,
    SaveInfrastructureInput,
    SaveInfrastructureTool,
    SaveInvestigationInput,
    SaveInvestigationTool,
    SavePreferenceInput,
    SavePreferenceTool,
    _sanitize_schema_for_vertex_ai,
)


def test_sanitize_removes_anyof_with_null():
    """Test that _sanitize_schema_for_vertex_ai removes anyOf with null pattern."""
    # Input schema with anyOf containing null (Pydantic's optional field pattern)
    schema_with_anyof = {
        "type": "object",
        "properties": {
            "required_field": {"type": "string"},
            "optional_field": {
                "anyOf": [{"type": "string"}, {"type": "null"}],
                "default": None,
            },
        },
    }

    # Sanitize the schema
    sanitized = _sanitize_schema_for_vertex_ai(schema_with_anyof)

    # Check that anyOf with null is converted to just the base type
    assert "anyOf" not in json.dumps(sanitized)
    assert sanitized["properties"]["optional_field"]["type"] == "string"
    assert sanitized["properties"]["optional_field"]["default"] is None


def test_sanitize_removes_additional_properties():
    """Test that _sanitize_schema_for_vertex_ai removes additionalProperties."""
    schema_with_additional = {
        "type": "object",
        "properties": {"dict_field": {"type": "object", "additionalProperties": {}}},
    }

    sanitized = _sanitize_schema_for_vertex_ai(schema_with_additional)

    # Check that additionalProperties is removed
    assert "additionalProperties" not in json.dumps(sanitized)


def test_sanitize_handles_nested_defs():
    """Test that _sanitize_schema_for_vertex_ai handles $defs recursively."""
    schema_with_defs = {
        "type": "object",
        "$defs": {
            "NestedModel": {
                "type": "object",
                "properties": {
                    "optional_field": {
                        "anyOf": [{"type": "number"}, {"type": "null"}],
                        "default": None,
                    }
                },
            }
        },
        "properties": {"nested": {"$ref": "#/$defs/NestedModel"}},
    }

    sanitized = _sanitize_schema_for_vertex_ai(schema_with_defs)

    # Check that anyOf in nested definition is removed
    assert "anyOf" not in json.dumps(sanitized["$defs"]["NestedModel"])
    assert (
        sanitized["$defs"]["NestedModel"]["properties"]["optional_field"]["type"]
        == "number"
    )
    assert (
        sanitized["$defs"]["NestedModel"]["properties"]["optional_field"]["default"]
        is None
    )


def test_save_preference_input_schema_no_null():
    """Test that SavePreferenceInput schema doesn't contain null type."""
    schema = SavePreferenceInput.model_json_schema()
    schema_str = json.dumps(schema)

    # Check no anyOf with null pattern exists
    assert "anyOf" not in schema_str or "null" not in schema_str

    # Check context field in UserPreference is properly typed
    user_pref_def = schema["$defs"]["UserPreference"]
    context_field = user_pref_def["properties"]["context"]
    assert context_field["type"] == "string"
    assert context_field.get("default") is None


def test_save_infrastructure_input_schema_no_null():
    """Test that SaveInfrastructureInput schema doesn't contain null type."""
    schema = SaveInfrastructureInput.model_json_schema()
    schema_str = json.dumps(schema)

    # Check no anyOf with null pattern exists
    assert "anyOf" not in schema_str or "null" not in schema_str

    # Check context field in InfrastructureKnowledge is properly typed
    infra_def = schema["$defs"]["InfrastructureKnowledge"]
    context_field = infra_def["properties"]["context"]
    assert context_field["type"] == "string"
    assert context_field.get("default") is None


def test_save_investigation_input_schema_no_null():
    """Test that SaveInvestigationInput schema doesn't contain null type."""
    schema = SaveInvestigationInput.model_json_schema()
    schema_str = json.dumps(schema)

    # Check no anyOf with null pattern exists
    assert "anyOf" not in schema_str or "null" not in schema_str

    # Check context field in InvestigationSummary is properly typed
    inv_def = schema["$defs"]["InvestigationSummary"]
    context_field = inv_def["properties"]["context"]
    assert context_field["type"] == "string"
    assert context_field.get("default") is None


def test_retrieve_memory_input_schema_no_null():
    """Test that RetrieveMemoryInput schema doesn't contain null type."""
    schema = RetrieveMemoryInput.model_json_schema()
    schema_str = json.dumps(schema)

    # Check no anyOf with null pattern exists
    assert "anyOf" not in schema_str or "null" not in schema_str

    # Check session_id field is properly typed
    session_id_field = schema["properties"]["session_id"]
    assert session_id_field["type"] == "string"
    assert session_id_field.get("default") is None


def test_all_memory_tools_schemas_vertex_compatible():
    """Test that all memory tool schemas are Vertex AI compatible."""
    tool_input_models = [
        SavePreferenceInput,
        SaveInfrastructureInput,
        SaveInvestigationInput,
        RetrieveMemoryInput,
    ]

    for model_class in tool_input_models:
        schema = model_class.model_json_schema()
        schema_str = json.dumps(schema)

        # No NULL enum values (the error we're fixing)
        assert '"type": "null"' not in schema_str, (
            f"{model_class.__name__} contains null type"
        )

        # No additionalProperties (Vertex AI incompatibility)
        assert "additionalProperties" not in schema_str, (
            f"{model_class.__name__} contains additionalProperties"
        )

        # All properties have types defined
        def check_properties_have_types(obj, path=""):
            if isinstance(obj, dict):
                if "properties" in obj:
                    for prop_name, prop_schema in obj["properties"].items():
                        # Skip $ref since they reference other schemas
                        if "$ref" not in prop_schema:
                            assert (
                                "type" in prop_schema
                                or "anyOf" in prop_schema
                                or "allOf" in prop_schema
                            ), (
                                f"{model_class.__name__}: Property {path}.{prop_name} missing type"
                            )
                for key, value in obj.items():
                    check_properties_have_types(value, f"{path}.{key}")
            elif isinstance(obj, list):
                for i, item in enumerate(obj):
                    check_properties_have_types(item, f"{path}[{i}]")

        check_properties_have_types(schema)


@pytest.fixture
def mock_memory_client():
    """Create a mock memory client for tool instantiation."""
    return Mock(spec=SREMemoryClient)


def test_save_preference_tool_call_schema_no_null(mock_memory_client):
    """Test SavePreferenceTool.tool_call_schema has no null types in anyOf."""
    tool = SavePreferenceTool(mock_memory_client)
    schema = tool.tool_call_schema.model_json_schema()

    # Check no anyOf with null in top-level properties
    for prop_name, prop_schema in schema.get("properties", {}).items():
        assert "anyOf" not in prop_schema or not any(
            item.get("type") == "null" for item in prop_schema["anyOf"]
        ), f"Found anyOf with null in {prop_name}"

    # Check no anyOf with null in $defs
    for def_name, def_schema in schema.get("$defs", {}).items():
        for prop_name, prop_schema in def_schema.get("properties", {}).items():
            assert "anyOf" not in prop_schema or not any(
                item.get("type") == "null" for item in prop_schema["anyOf"]
            ), f"Found anyOf with null in $defs.{def_name}.{prop_name}"


def test_save_infrastructure_tool_call_schema_no_null(mock_memory_client):
    """Test SaveInfrastructureTool.tool_call_schema has no null types in anyOf."""
    tool = SaveInfrastructureTool(mock_memory_client)
    schema = tool.tool_call_schema.model_json_schema()

    # Check no anyOf with null in $defs
    for def_name, def_schema in schema.get("$defs", {}).items():
        for prop_name, prop_schema in def_schema.get("properties", {}).items():
            assert "anyOf" not in prop_schema or not any(
                item.get("type") == "null" for item in prop_schema["anyOf"]
            ), f"Found anyOf with null in $defs.{def_name}.{prop_name}"


def test_save_investigation_tool_call_schema_no_null(mock_memory_client):
    """Test SaveInvestigationTool.tool_call_schema has no null types in anyOf."""
    tool = SaveInvestigationTool(mock_memory_client)
    schema = tool.tool_call_schema.model_json_schema()

    # Check no anyOf with null in $defs
    for def_name, def_schema in schema.get("$defs", {}).items():
        for prop_name, prop_schema in def_schema.get("properties", {}).items():
            assert "anyOf" not in prop_schema or not any(
                item.get("type") == "null" for item in prop_schema["anyOf"]
            ), f"Found anyOf with null in $defs.{def_name}.{prop_name}"


def test_retrieve_memory_tool_call_schema_no_null(mock_memory_client):
    """Test RetrieveMemoryTool.tool_call_schema has no null types in anyOf."""
    tool = RetrieveMemoryTool(mock_memory_client)
    schema = tool.tool_call_schema.model_json_schema()

    # Check no anyOf with null in top-level properties
    for prop_name, prop_schema in schema.get("properties", {}).items():
        assert "anyOf" not in prop_schema or not any(
            item.get("type") == "null" for item in prop_schema["anyOf"]
        ), f"Found anyOf with null in {prop_name}"
