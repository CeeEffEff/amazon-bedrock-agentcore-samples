"""Unit tests for graph_builder.py - load_tools_for_agent function."""

import os
from unittest.mock import MagicMock, patch

import pytest

from sre_agent.graph_builder import load_tools_for_agent


class TestLoadToolsForAgent:
    """Tests for load_tools_for_agent function."""

    @patch("sre_agent.graph_builder.create_mcp_agent")
    @patch("sre_agent.graph_builder.get_tools_for_agent")
    @patch("sre_agent.graph_builder.get_backend_config")
    def test_load_tools_vertex_ai_success(
        self, mock_get_backend_config, mock_get_tools, mock_create_agent
    ):
        """Test successful tool loading for vertex-ai provider."""
        # Setup
        os.environ["GOOGLE_CLOUD_PROJECT"] = "test-project"
        os.environ["VERTEX_AI_LOCATION"] = "us-central1"

        mock_backend_config = {
            "kubernetes": {
                "base_url": "http://localhost:8001",
                "spec_path": "backend/openapi_specs/k8s_api.yaml.template",
            }
        }
        mock_get_backend_config.return_value = mock_backend_config

        mock_manager = MagicMock()
        mock_create_agent.return_value = mock_manager

        mock_tools = [MagicMock(name="kubectl_get_pods")]
        mock_get_tools.return_value = mock_tools

        # Execute
        tools = load_tools_for_agent("kubernetes", "vertex-ai")

        # Verify
        assert tools == mock_tools
        mock_create_agent.assert_called_once_with(
            project_id="test-project",
            location="us-central1",
            backend_endpoints=mock_backend_config,
        )
        mock_get_tools.assert_called_once_with(mock_manager, "kubernetes")

        # Cleanup
        del os.environ["GOOGLE_CLOUD_PROJECT"]
        del os.environ["VERTEX_AI_LOCATION"]

    @patch("sre_agent.graph_builder.create_mcp_agent")
    @patch("sre_agent.graph_builder.get_tools_for_agent")
    @patch("sre_agent.graph_builder.get_backend_config")
    def test_load_tools_vertex_ai_all_agent_types(
        self, mock_get_backend_config, mock_get_tools, mock_create_agent
    ):
        """Test tool loading for all agent types (kubernetes, logs, metrics, runbooks)."""
        # Setup
        os.environ["GOOGLE_CLOUD_PROJECT"] = "test-project"
        os.environ["VERTEX_AI_LOCATION"] = "us-central1"

        mock_backend_config = {}
        mock_get_backend_config.return_value = mock_backend_config

        mock_manager = MagicMock()
        mock_create_agent.return_value = mock_manager

        agent_types = ["kubernetes", "logs", "metrics", "runbooks"]

        try:
            for agent_type in agent_types:
                mock_tools = [MagicMock(name=f"{agent_type}_tool")]
                mock_get_tools.return_value = mock_tools

                # Execute
                tools = load_tools_for_agent(agent_type, "vertex-ai")

                # Verify
                assert tools == mock_tools
                assert mock_get_tools.call_count >= 1
                # Verify agent_type was passed correctly
                mock_get_tools.assert_called_with(mock_manager, agent_type)

            # Verify create_mcp_agent was called for each agent type
            assert mock_create_agent.call_count == len(agent_types)

        finally:
            # Cleanup
            del os.environ["GOOGLE_CLOUD_PROJECT"]
            del os.environ["VERTEX_AI_LOCATION"]

    def test_load_tools_vertex_ai_missing_project_id(self):
        """Test that ValueError is raised when GOOGLE_CLOUD_PROJECT is missing."""
        # Setup - ensure env var is not set
        if "GOOGLE_CLOUD_PROJECT" in os.environ:
            del os.environ["GOOGLE_CLOUD_PROJECT"]
        os.environ["VERTEX_AI_LOCATION"] = "us-central1"

        try:
            # Execute and verify
            with pytest.raises(
                ValueError,
                match="GOOGLE_CLOUD_PROJECT environment variable is required",
            ):
                load_tools_for_agent("kubernetes", "vertex-ai")
        finally:
            # Cleanup
            if "VERTEX_AI_LOCATION" in os.environ:
                del os.environ["VERTEX_AI_LOCATION"]

    def test_load_tools_vertex_ai_missing_location(self):
        """Test that ValueError is raised when VERTEX_AI_LOCATION is missing."""
        # Setup
        os.environ["GOOGLE_CLOUD_PROJECT"] = "test-project"
        # Ensure location is not set
        if "VERTEX_AI_LOCATION" in os.environ:
            del os.environ["VERTEX_AI_LOCATION"]

        try:
            # Execute and verify
            with pytest.raises(
                ValueError,
                match="VERTEX_AI_LOCATION environment variable is required",
            ):
                load_tools_for_agent("kubernetes", "vertex-ai")
        finally:
            # Cleanup
            del os.environ["GOOGLE_CLOUD_PROJECT"]

    @patch("sre_agent.graph_builder.create_mcp_agent")
    @patch("sre_agent.graph_builder.get_backend_config")
    def test_load_tools_vertex_ai_create_agent_failure(
        self, mock_get_backend_config, mock_create_agent
    ):
        """Test that exceptions from create_mcp_agent are propagated."""
        # Setup
        os.environ["GOOGLE_CLOUD_PROJECT"] = "test-project"
        os.environ["VERTEX_AI_LOCATION"] = "us-central1"

        mock_backend_config = {}
        mock_get_backend_config.return_value = mock_backend_config

        # Simulate create_mcp_agent failure
        mock_create_agent.side_effect = Exception("Failed to initialize ADK manager")

        try:
            # Execute and verify
            with pytest.raises(Exception, match="Failed to initialize ADK manager"):
                load_tools_for_agent("kubernetes", "vertex-ai")
        finally:
            # Cleanup
            del os.environ["GOOGLE_CLOUD_PROJECT"]
            del os.environ["VERTEX_AI_LOCATION"]

    @patch("sre_agent.graph_builder.create_mcp_agent")
    @patch("sre_agent.graph_builder.get_tools_for_agent")
    @patch("sre_agent.graph_builder.get_backend_config")
    def test_load_tools_vertex_ai_get_tools_failure(
        self, mock_get_backend_config, mock_get_tools, mock_create_agent
    ):
        """Test that exceptions from get_tools_for_agent are propagated."""
        # Setup
        os.environ["GOOGLE_CLOUD_PROJECT"] = "test-project"
        os.environ["VERTEX_AI_LOCATION"] = "us-central1"

        mock_backend_config = {}
        mock_get_backend_config.return_value = mock_backend_config

        mock_manager = MagicMock()
        mock_create_agent.return_value = mock_manager

        # Simulate get_tools_for_agent failure
        mock_get_tools.side_effect = Exception("Backend not loaded")

        try:
            # Execute and verify
            with pytest.raises(Exception, match="Backend not loaded"):
                load_tools_for_agent("kubernetes", "vertex-ai")
        finally:
            # Cleanup
            del os.environ["GOOGLE_CLOUD_PROJECT"]
            del os.environ["VERTEX_AI_LOCATION"]

    def test_load_tools_anthropic_provider(self):
        """Test that anthropic provider returns empty list (tools loaded via MCP)."""
        # Execute
        tools = load_tools_for_agent("kubernetes", "anthropic")

        # Verify
        assert tools == []

    def test_load_tools_bedrock_provider(self):
        """Test that bedrock provider returns empty list (tools loaded via MCP)."""
        # Execute
        tools = load_tools_for_agent("kubernetes", "bedrock")

        # Verify
        assert tools == []

    def test_load_tools_unknown_provider(self):
        """Test that unknown providers return empty list."""
        # Execute
        tools = load_tools_for_agent("kubernetes", "unknown-provider")

        # Verify
        assert tools == []

    @patch("sre_agent.graph_builder.create_mcp_agent")
    @patch("sre_agent.graph_builder.get_tools_for_agent")
    @patch("sre_agent.graph_builder.get_backend_config")
    def test_load_tools_vertex_ai_logs_info_messages(
        self, mock_get_backend_config, mock_get_tools, mock_create_agent, caplog
    ):
        """Test that appropriate log messages are generated."""
        import logging

        # Setup
        os.environ["GOOGLE_CLOUD_PROJECT"] = "test-project"
        os.environ["VERTEX_AI_LOCATION"] = "us-central1"

        mock_backend_config = {}
        mock_get_backend_config.return_value = mock_backend_config

        mock_manager = MagicMock()
        mock_create_agent.return_value = mock_manager

        mock_tools = [MagicMock(), MagicMock()]
        mock_get_tools.return_value = mock_tools

        try:
            # Execute
            with caplog.at_level(logging.INFO):
                load_tools_for_agent("kubernetes", "vertex-ai")

            # Verify log messages
            assert any(
                "Loading tools for kubernetes agent using vertex-ai provider"
                in record.message
                for record in caplog.records
            )
            assert any(
                "Successfully loaded 2 tool(s) for kubernetes agent" in record.message
                for record in caplog.records
            )
        finally:
            # Cleanup
            del os.environ["GOOGLE_CLOUD_PROJECT"]
            del os.environ["VERTEX_AI_LOCATION"]

    @patch("sre_agent.graph_builder.create_mcp_agent")
    @patch("sre_agent.graph_builder.get_backend_config")
    def test_load_tools_vertex_ai_logs_error_messages(
        self, mock_get_backend_config, mock_create_agent, caplog
    ):
        """Test that error messages are logged when tool loading fails."""
        import logging

        # Setup
        os.environ["GOOGLE_CLOUD_PROJECT"] = "test-project"
        os.environ["VERTEX_AI_LOCATION"] = "us-central1"

        mock_backend_config = {}
        mock_get_backend_config.return_value = mock_backend_config

        # Simulate failure
        mock_create_agent.side_effect = Exception("Connection failed")

        try:
            # Execute
            with caplog.at_level(logging.ERROR):
                with pytest.raises(Exception):
                    load_tools_for_agent("kubernetes", "vertex-ai")

            # Verify error was logged
            assert any(
                "Failed to load tools for kubernetes agent using vertex-ai"
                in record.message
                for record in caplog.records
            )
        finally:
            # Cleanup
            del os.environ["GOOGLE_CLOUD_PROJECT"]
            del os.environ["VERTEX_AI_LOCATION"]
