#!/usr/bin/env python3
"""Unit tests for agent_nodes.py response capture logic."""

import asyncio
import logging
from typing import List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import BaseTool

from sre_agent.agent_nodes import BaseAgentNode
from sre_agent.agent_state import AgentState
from sre_agent.constants import AgentMetadata

# Configure logging for tests
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


@pytest.fixture
def mock_tools():
    """Create mock tools for testing."""
    tool = MagicMock(spec=BaseTool)
    tool.name = "test_tool"
    tool.description = "Test tool description"
    return [tool]


@pytest.fixture
def mock_agent_metadata():
    """Create mock agent metadata."""
    return AgentMetadata(
        display_name="Test Agent",
        description="Test agent for unit testing",
        actor_id="test_actor",
        agent_type="test",
    )


@pytest.fixture
def base_agent_state():
    """Create a basic agent state for testing."""
    return {
        "messages": [HumanMessage(content="Test query")],
        "current_query": "Test query",
        "agent_results": {},
        "agents_invoked": [],
        "metadata": {},
        "user_id": "test_user",
        "session_id": "test_session",
        "auto_approve_plan": True,
    }


class MockAIMessage:
    """Mock AIMessage for testing different content types."""

    def __init__(self, content, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls or []
        self.__class__.__name__ = "AIMessage"


class TestResponseCaptureLogic:
    """Test response capture logic with different content types."""

    @pytest.mark.asyncio
    async def test_string_content_capture(
        self, mock_tools, mock_agent_metadata, base_agent_state
    ):
        """Test that string content is captured correctly."""
        # Create agent
        with patch("sre_agent.agent_nodes._create_llm") as mock_create_llm:
            mock_llm = MagicMock()
            mock_create_llm.return_value = mock_llm

            with patch("sre_agent.agent_nodes.create_react_agent") as mock_create_react:
                # Mock agent that returns string content
                mock_agent = AsyncMock()
                mock_ai_msg = MockAIMessage(content="This is a test response")

                async def mock_astream(*args, **kwargs):
                    yield {"agent": {"messages": [mock_ai_msg]}}

                mock_agent.astream = mock_astream
                mock_create_react.return_value = mock_agent

                agent = BaseAgentNode(
                    name="Test Agent",
                    description="Test description",
                    tools=mock_tools,
                    llm_provider="bedrock",
                    agent_metadata=mock_agent_metadata,
                )

                # Execute agent
                result = await agent(base_agent_state)

                # Verify response was captured
                assert "Test Agent" in result["agent_results"]
                assert (
                    result["agent_results"]["Test Agent"] == "This is a test response"
                )

    @pytest.mark.asyncio
    async def test_list_content_capture_strings(
        self, mock_tools, mock_agent_metadata, base_agent_state
    ):
        """Test that list content with strings is captured correctly."""
        with patch("sre_agent.agent_nodes._create_llm") as mock_create_llm:
            mock_llm = MagicMock()
            mock_create_llm.return_value = mock_llm

            with patch("sre_agent.agent_nodes.create_react_agent") as mock_create_react:
                # Mock agent that returns list content
                mock_agent = AsyncMock()
                mock_ai_msg = MockAIMessage(content=["Part 1", "Part 2", "Part 3"])

                async def mock_astream(*args, **kwargs):
                    yield {"agent": {"messages": [mock_ai_msg]}}

                mock_agent.astream = mock_astream
                mock_create_react.return_value = mock_agent

                agent = BaseAgentNode(
                    name="Test Agent",
                    description="Test description",
                    tools=mock_tools,
                    llm_provider="bedrock",
                    agent_metadata=mock_agent_metadata,
                )

                # Execute agent
                result = await agent(base_agent_state)

                # Verify response was joined correctly
                assert "Test Agent" in result["agent_results"]
                assert result["agent_results"]["Test Agent"] == "Part 1 Part 2 Part 3"

    @pytest.mark.asyncio
    async def test_list_content_capture_dicts(
        self, mock_tools, mock_agent_metadata, base_agent_state
    ):
        """Test that list content with dict items is captured correctly."""
        with patch("sre_agent.agent_nodes._create_llm") as mock_create_llm:
            mock_llm = MagicMock()
            mock_create_llm.return_value = mock_llm

            with patch("sre_agent.agent_nodes.create_react_agent") as mock_create_react:
                # Mock agent that returns list content with dicts
                mock_agent = AsyncMock()
                mock_ai_msg = MockAIMessage(
                    content=[
                        {"text": "Text from dict 1"},
                        {"text": "Text from dict 2"},
                    ]
                )

                async def mock_astream(*args, **kwargs):
                    yield {"agent": {"messages": [mock_ai_msg]}}

                mock_agent.astream = mock_astream
                mock_create_react.return_value = mock_agent

                agent = BaseAgentNode(
                    name="Test Agent",
                    description="Test description",
                    tools=mock_tools,
                    llm_provider="bedrock",
                    agent_metadata=mock_agent_metadata,
                )

                # Execute agent
                result = await agent(base_agent_state)

                # Verify response was extracted correctly
                assert "Test Agent" in result["agent_results"]
                assert (
                    result["agent_results"]["Test Agent"]
                    == "Text from dict 1 Text from dict 2"
                )

    @pytest.mark.asyncio
    async def test_empty_content_fallback(
        self, mock_tools, mock_agent_metadata, base_agent_state
    ):
        """Test that empty content triggers fallback extraction."""
        with patch("sre_agent.agent_nodes._create_llm") as mock_create_llm:
            mock_llm = MagicMock()
            mock_create_llm.return_value = mock_llm

            with patch("sre_agent.agent_nodes.create_react_agent") as mock_create_react:
                # Mock agent that returns empty content initially, then non-empty
                mock_agent = AsyncMock()

                async def mock_astream(*args, **kwargs):
                    # First message with empty content (simulating the issue)
                    yield {"agent": {"messages": [MockAIMessage(content="")]}}
                    # Later message with actual content
                    yield {
                        "agent": {
                            "messages": [MockAIMessage(content="Fallback response")]
                        }
                    }

                mock_agent.astream = mock_astream
                mock_create_react.return_value = mock_agent

                agent = BaseAgentNode(
                    name="Test Agent",
                    description="Test description",
                    tools=mock_tools,
                    llm_provider="bedrock",
                    agent_metadata=mock_agent_metadata,
                )

                # Execute agent
                result = await agent(base_agent_state)

                # Verify fallback captured the response
                assert "Test Agent" in result["agent_results"]
                assert result["agent_results"]["Test Agent"] == "Fallback response"

    @pytest.mark.asyncio
    async def test_none_content_error_message(
        self, mock_tools, mock_agent_metadata, base_agent_state
    ):
        """Test that None content results in error message."""
        with patch("sre_agent.agent_nodes._create_llm") as mock_create_llm:
            mock_llm = MagicMock()
            mock_create_llm.return_value = mock_llm

            with patch("sre_agent.agent_nodes.create_react_agent") as mock_create_react:
                # Mock agent that returns None content
                mock_agent = AsyncMock()

                async def mock_astream(*args, **kwargs):
                    yield {"agent": {"messages": [MockAIMessage(content=None)]}}

                mock_agent.astream = mock_astream
                mock_create_react.return_value = mock_agent

                agent = BaseAgentNode(
                    name="Test Agent",
                    description="Test description",
                    tools=mock_tools,
                    llm_provider="bedrock",
                    agent_metadata=mock_agent_metadata,
                )

                # Execute agent
                result = await agent(base_agent_state)

                # Verify error message is present
                assert "Test Agent" in result["agent_results"]
                assert "Error" in result["agent_results"]["Test Agent"]
                assert (
                    "did not produce a response"
                    in result["agent_results"]["Test Agent"]
                )


class TestContentTypeHandling:
    """Test handling of different content types from Vertex AI."""

    def test_list_with_objects(self):
        """Test extracting text from list with object items."""

        # Simulate an object with .text attribute
        class TextObject:
            def __init__(self, text):
                self.text = text

        content = [
            "String item",
            {"text": "Dict item"},
            TextObject("Object item"),
        ]

        # Simulate the extraction logic
        text_parts = []
        for item in content:
            if isinstance(item, str):
                text_parts.append(item)
            elif isinstance(item, dict) and "text" in item:
                text_parts.append(item["text"])
            elif hasattr(item, "text"):
                text_parts.append(item.text)

        result = " ".join(text_parts)
        assert result == "String item Dict item Object item"

    def test_mixed_content_types(self):
        """Test handling mixed content types in a list."""
        content = [
            "First",
            {"text": "Second"},
            {"other": "Third"},  # Should be ignored
            "Fourth",
        ]

        text_parts = []
        for item in content:
            if isinstance(item, str):
                text_parts.append(item)
            elif isinstance(item, dict) and "text" in item:
                text_parts.append(item["text"])
            elif hasattr(item, "text"):
                text_parts.append(item.text)

        result = " ".join(text_parts)
        assert result == "First Second Fourth"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
