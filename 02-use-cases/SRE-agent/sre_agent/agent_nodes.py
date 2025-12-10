#!/usr/bin/env python3

import asyncio
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

import yaml
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import BaseTool
from langgraph.prebuilt import create_react_agent

from .agent_state import AgentState
from .constants import AgentMetadata
from .llm_utils import create_llm_with_error_handling
from .memory import create_conversation_memory_manager
from .memory.client import get_memory_client
from .prompt_loader import prompt_loader

# Logging will be configured by the main entry point
logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _load_agent_config() -> Dict[str, Any]:
    """Load agent configuration from YAML file."""
    config_path = Path(__file__).parent / "config" / "agent_config.yaml"
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


def _create_llm(provider: str = "bedrock", **kwargs):
    """Create LLM instance with improved error handling."""
    return create_llm_with_error_handling(provider, **kwargs)


def _filter_tools_for_agent(
    all_tools: List[BaseTool], agent_name: str, config: Dict[str, Any]
) -> List[BaseTool]:
    """Filter tools based on agent configuration."""
    agent_config = config["agents"].get(agent_name, {})
    allowed_tools = agent_config.get("tools", [])

    # Also include global tools
    global_tools = config.get("global_tools", [])
    allowed_tools.extend(global_tools)

    # Filter tools based on their names
    filtered_tools = []
    for tool in all_tools:
        tool_name = getattr(tool, "name", "")
        # Remove any prefix from tool name for matching
        base_tool_name = tool_name.split("___")[-1] if "___" in tool_name else tool_name

        if base_tool_name in allowed_tools:
            filtered_tools.append(tool)

    logger.info(f"Agent {agent_name} has access to {len(filtered_tools)} tools")

    # Debug: Show which tools are being added to this agent
    logger.info(f"Agent {agent_name} tool names:")
    for tool in filtered_tools:
        tool_name = getattr(tool, "name", "unknown")
        tool_description = getattr(tool, "description", "No description")
        # Extract just the first line of description for cleaner logging
        description_first_line = (
            tool_description.split("\n")[0].strip()
            if tool_description
            else "No description"
        )
        logger.info(f"  - {tool_name}: {description_first_line}")

    # Debug: Show what was allowed vs what was available
    logger.debug(f"Agent {agent_name} allowed tools: {allowed_tools}")
    all_tool_names = [getattr(tool, "name", "unknown") for tool in all_tools]
    logger.debug(f"Agent {agent_name} available tools: {all_tool_names}")

    return filtered_tools


class BaseAgentNode:
    """Base class for all agent nodes."""

    def __init__(
        self,
        name: str,
        description: str,
        tools: List[BaseTool],
        llm_provider: str = "bedrock",
        agent_metadata: AgentMetadata = None,
        store_messages: bool = False,
        **llm_kwargs,
    ):
        self.memory_bank_id = llm_kwargs.get("agent_engine_id")
        self.store_messages = store_messages
        # Use agent_metadata if provided, otherwise fall back to individual parameters
        if agent_metadata:
            self.name = agent_metadata.display_name
            self.description = agent_metadata.description
            self.actor_id = agent_metadata.actor_id
            self.agent_type = agent_metadata.agent_type
        else:
            # Backward compatibility - use provided name/description
            self.name = name
            self.description = description
            self.actor_id = None  # No actor_id available in legacy mode
            self.agent_type = "unknown"

        self.tools = tools
        self.llm_provider = llm_provider
        self.llm_kwargs = llm_kwargs  # Store for later use in memory client creation

        logger.info(
            f"Initializing {self.name} with LLM provider: {llm_provider}, actor_id: {self.actor_id}, tools: {[tool.name for tool in tools]}"
        )
        self.llm = _create_llm(llm_provider, **llm_kwargs)

        # Create the react agent
        self.agent = create_react_agent(self.llm, self.tools)

    def _get_system_prompt(self) -> str:
        """Get system prompt for this agent using prompt loader."""
        try:
            # Determine agent type based on name
            agent_type = self._get_agent_type()

            # Use prompt loader to get complete prompt
            return prompt_loader.get_agent_prompt(
                agent_type=agent_type,
                agent_name=self.name,
                agent_description=self.description,
            )
        except Exception as e:
            logger.error(f"Error loading prompt for agent {self.name}: {e}")
            # Fallback to basic prompt if loading fails
            return f"You are the {self.name}. {self.description}"

    def _get_agent_type(self) -> str:
        """Determine agent type based on agent metadata or fallback to name parsing."""
        # Use agent_type from metadata if available
        if hasattr(self, "agent_type") and self.agent_type != "unknown":
            return self.agent_type

        # Fallback to name-based detection for backward compatibility
        name_lower = self.name.lower()

        if "kubernetes" in name_lower:
            return "kubernetes"
        elif "logs" in name_lower or "application" in name_lower:
            return "logs"
        elif "metrics" in name_lower or "performance" in name_lower:
            return "metrics"
        elif "runbooks" in name_lower or "operational" in name_lower:
            return "runbooks"
        else:
            logger.warning(f"Unknown agent type for agent: {self.name}")
            return "unknown"

    async def __call__(self, state: AgentState) -> Dict[str, Any]:
        """Process the current state and return updated state."""
        try:
            # Get the last user message
            messages = state["messages"]

            # Create a focused query for this agent
            agent_prompt = (
                f"As the {self.name}, help with: {state.get('current_query', '')}"
            )

            # If auto_approve_plan is set, add instruction to not ask follow-up questions
            if state.get("auto_approve_plan", False):
                agent_prompt += "\n\nIMPORTANT: Provide a complete, actionable response without asking any follow-up questions. Do not ask if the user wants more details or if they would like you to investigate further."

            # We'll collect all messages and the final response
            all_messages = []
            agent_response = ""

            # Initialize conversation memory manager for automatic message tracking
            conversation_manager = None
            user_id = state.get("user_id")
            if not self.store_messages:
                logger.info(
                    f"{self.name} - Skipping conversation memory"
                )
            elif user_id:
                try:
                    # Get region from llm_kwargs if available
                    region = (
                        self.llm_kwargs.get("region_name", "us-east-1")
                        if self.llm_provider == "bedrock"
                        else "europe-west1"
                    )
                    memory_client = get_memory_client(
                        provider="vertex-ai",
                        region=region,
                        memory_bank_id=self.memory_bank_id,
                    )
                    conversation_manager = create_conversation_memory_manager(
                        memory_client
                    )
                    logger.info(
                        f"{self.name} - Initialized conversation memory manager for user: {user_id}"
                    )
                except Exception as e:
                    logger.warning(
                        f"{self.name} - Failed to initialize conversation memory manager: {e}"
                    )
            else:
                logger.info(
                    f"{self.name} - No user_id found in state, skipping conversation memory"
                )

            # Add system prompt and user prompt
            system_message = SystemMessage(content=self._get_system_prompt())
            user_message = HumanMessage(content=agent_prompt)

            # Stream the agent execution to capture tool calls with timeout
            logger.info(f"{self.name} - Starting agent execution")

            # Retry configuration for MALFORMED_FUNCTION_CALL errors
            max_retries = 3
            retry_delay_base = 1.0  # seconds
            timeout_seconds = 120

            for attempt in range(max_retries):
                # Reset state for each retry attempt
                all_messages = []
                agent_response = ""

                try:
                    logger.info(
                        f"{self.name} - Attempt {attempt + 1}/{max_retries}: Executing agent with timeout of {timeout_seconds} seconds"
                    )

                    async def execute_agent():
                        nonlocal agent_response, all_messages
                        chunk_count = 0
                        logger.info(
                            f"{self.name} - Executing agent with {[system_message] + [messages[-1]] + [user_message]}"
                        )
                        async for chunk in self.agent.astream(
                            {"messages": [system_message] + [messages[-1]] + [user_message]}
                        ):
                            chunk_count += 1
                            logger.info(
                                f"{self.name} - Processing chunk #{chunk_count}: {list(chunk.keys())}"
                            )

                            if "agent" in chunk:
                                agent_step = chunk["agent"]
                                if "messages" in agent_step:
                                    for msg in agent_step["messages"]:
                                        all_messages.append(msg)
                                        # Log tool calls being made
                                        if hasattr(msg, "tool_calls") and msg.tool_calls:
                                            logger.info(
                                                f"{self.name} - Agent making {len(msg.tool_calls)} tool calls"
                                            )
                                            for tc in msg.tool_calls:
                                                tool_name = tc.get("name", "unknown")
                                                tool_id = tc.get("id", "unknown")
                                                logger.info(
                                                    f"{self.name} - Tool call: {tool_name} (id: {tool_id})"
                                                )
                                                logger.debug(
                                                    f"{self.name} - Tool args: {tc.get('args', {})}"
                                                )
                                        # Always capture the latest content from AIMessages
                                        if (
                                            hasattr(msg, "content")
                                            and hasattr(msg, "__class__")
                                            and "AIMessage" in str(msg.__class__)
                                        ):
                                            # Log message type and content structure for debugging
                                            logger.info(
                                                f"{self.name} - Found AIMessage, type(content): {type(msg.content)}, content: {repr(msg.content)[:200]}"
                                            )

                                            # Handle different content types from Vertex AI/LangChain
                                            content = msg.content

                                            # Case 1: Content is a list (multimodal response)
                                            if isinstance(content, list):
                                                text_parts = []
                                                for item in content:
                                                    if isinstance(item, str):
                                                        text_parts.append(item)
                                                    elif isinstance(item, dict) and "text" in item:
                                                        text_parts.append(item["text"])
                                                    elif hasattr(item, "text"):
                                                        text_parts.append(item.text)
                                                agent_response = " ".join(text_parts)
                                                logger.info(
                                                    f"{self.name} - Extracted text from list content: {len(text_parts)} parts, total {len(agent_response)} chars"
                                                )

                                            # Case 2: Content is a string
                                            elif isinstance(content, str):
                                                agent_response = content
                                                logger.info(
                                                    f"{self.name} - String content captured: {len(agent_response)} chars"
                                                )

                                            # Case 3: Content is None or other type
                                            else:
                                                logger.warning(
                                                    f"{self.name} - Unexpected content type: {type(content)}, attempting str conversion"
                                                )
                                                agent_response = str(content) if content is not None else ""

                                            # Log the captured response
                                            if agent_response:
                                                preview = agent_response[:100] if len(agent_response) > 100 else agent_response
                                                logger.info(
                                                    f"{self.name} - Agent response captured: {preview}... (total: {len(agent_response)} chars)"
                                                )
                                            else:
                                                logger.warning(
                                                    f"{self.name} - Agent response is empty after processing content"
                                                )

                            elif "tools" in chunk:
                                tools_step = chunk["tools"]
                                logger.info(
                                    f"{self.name} - Tools chunk received, processing {len(tools_step.get('messages', []))} messages"
                                )
                                if "messages" in tools_step:
                                    for msg in tools_step["messages"]:
                                        all_messages.append(msg)
                                        if hasattr(msg, "tool_call_id"):
                                            tool_name = getattr(msg, "name", "unknown")
                                            tool_call_id = getattr(msg, "tool_call_id", "unknown")
                                            content_preview = str(msg.content)[:200] if hasattr(msg, "content") else "No content"
                                            logger.info(
                                                f"{self.name} - Tool response received: {tool_name} (id: {tool_call_id}), content: {content_preview}..."
                                            )
                                            logger.debug(
                                                f"{self.name} - Full tool response: {msg.content if hasattr(msg, 'content') else 'No content'}"
                                            )

                    await asyncio.wait_for(execute_agent(), timeout=timeout_seconds)
                    logger.info(f"{self.name} - Agent execution completed")

                    # Check if we got a valid response
                    if agent_response:
                        logger.info(f"{self.name} - Got valid response on attempt {attempt + 1}")
                        break  # Success! Exit retry loop
                    else:
                        # Empty response - likely MALFORMED_FUNCTION_CALL
                        logger.warning(
                            f"{self.name} - Attempt {attempt + 1}: Empty response received (possible MALFORMED_FUNCTION_CALL)"
                        )
                        if attempt < max_retries - 1:
                            retry_delay = retry_delay_base * (2 ** attempt)
                            logger.info(f"{self.name} - Retrying in {retry_delay} seconds...")
                            await asyncio.sleep(retry_delay)
                        else:
                            logger.error(f"{self.name} - All {max_retries} attempts failed")

                except asyncio.TimeoutError:
                    logger.error(
                        f"{self.name} - Attempt {attempt + 1}: Agent execution timed out after {timeout_seconds} seconds"
                    )
                    if attempt < max_retries - 1:
                        retry_delay = retry_delay_base * (2 ** attempt)
                        logger.info(f"{self.name} - Retrying in {retry_delay} seconds...")
                        await asyncio.sleep(retry_delay)
                    else:
                        agent_response = f"Agent execution timed out after {timeout_seconds} seconds. The agent may be stuck on a tool call or LLM response."

                except Exception as e:
                    logger.error(f"{self.name} - Attempt {attempt + 1}: Agent execution failed: {e}")
                    logger.exception("Full exception details:")
                    if attempt < max_retries - 1:
                        retry_delay = retry_delay_base * (2 ** attempt)
                        logger.info(f"{self.name} - Retrying in {retry_delay} seconds...")
                        await asyncio.sleep(retry_delay)
                    else:
                        agent_response = f"Agent execution failed after {max_retries} attempts: {str(e)}"

            # Debug: Check what we captured after all retries
            logger.info(
                f"{self.name} - Final captured response length: {len(agent_response) if agent_response else 0}"
            )
            if agent_response:
                logger.info(f"{self.name} - Full response: {str(agent_response)}")
            else:
                logger.error(
                    f"{self.name} - No response captured from agent execution after {max_retries} attempts. "
                    f"This may indicate an abnormal LLM completion (e.g., MALFORMED_FUNCTION_CALL from Vertex AI). "
                    f"Total messages processed: {len(all_messages)}"
                )
                # Log all message types received for debugging
                message_types = {}
                for msg in all_messages:
                    msg_type = type(msg).__name__
                    message_types[msg_type] = message_types.get(msg_type, 0) + 1
                logger.error(f"{self.name} - Message type breakdown: {message_types}")

                # Fallback: Try to extract response from last AIMessage in all_messages
                logger.info(
                    f"{self.name} - Attempting fallback response extraction from all_messages"
                )
                for msg in reversed(all_messages):
                    if hasattr(msg, "__class__") and "AIMessage" in str(msg.__class__):
                        if hasattr(msg, "content") and msg.content:
                            logger.info(
                                f"{self.name} - Found AIMessage in fallback: content type={type(msg.content)}"
                            )
                            content = msg.content
                            if isinstance(content, list):
                                text_parts = []
                                for item in content:
                                    if isinstance(item, str):
                                        text_parts.append(item)
                                    elif isinstance(item, dict) and "text" in item:
                                        text_parts.append(item["text"])
                                    elif hasattr(item, "text"):
                                        text_parts.append(item.text)
                                agent_response = " ".join(text_parts)
                            elif isinstance(content, str):
                                agent_response = content
                            else:
                                agent_response = str(content) if content is not None else ""

                            if agent_response:
                                logger.info(
                                    f"{self.name} - Fallback extraction successful: {len(agent_response)} chars"
                                )
                                break
                            else:
                                logger.warning(
                                    f"{self.name} - Fallback extraction found content but it was empty"
                                )

                # If still no response, provide a helpful error message
                if not agent_response:
                    logger.error(
                        f"{self.name} - Fallback extraction failed. Agent may have terminated abnormally."
                    )
                    agent_response = (
                        f"Error: {self.name} did not produce a response after {max_retries} attempts. "
                        f"This may be due to MALFORMED_FUNCTION_CALL from Vertex AI (FinishReason 15). "
                        f"Please check logs for details."
                    )

            # Store conversation messages in memory after agent response
            if conversation_manager and user_id and agent_response:
                try:
                    # Store the user query and agent response as conversation messages
                    messages_to_store = [
                        (agent_prompt, "USER"),
                        (
                            f"[Agent: {self.name}]\n{agent_response}",
                            "ASSISTANT",
                        ),  # Include agent name in message content
                    ]

                    # Also capture tool execution results as TOOL messages
                    tool_names = []
                    for msg in all_messages:
                        if hasattr(msg, "tool_call_id") and hasattr(msg, "content"):
                            tool_content = str(msg.content)[
                                :500
                            ]  # Limit tool message length
                            tool_name = getattr(msg, "name", "unknown")
                            tool_names.append(tool_name)
                            messages_to_store.append(
                                (
                                    f"[Agent: {self.name}] [Tool: {tool_name}]\n{tool_content}",
                                    "TOOL",
                                )
                            )

                    # Count message types
                    user_count = len([m for m in messages_to_store if m[1] == "USER"])
                    assistant_count = len(
                        [m for m in messages_to_store if m[1] == "ASSISTANT"]
                    )
                    tool_count = len([m for m in messages_to_store if m[1] == "TOOL"])

                    # Log message breakdown before storing
                    logger.info(
                        f"{self.name} - Message breakdown: {user_count} USER, {assistant_count} ASSISTANT, {tool_count} TOOL messages"
                    )
                    if tool_names:
                        logger.info(
                            f"{self.name} - Tools called: {', '.join(tool_names)}"
                        )
                    else:
                        logger.info(f"{self.name} - No tools called")

                    # Store the conversation batch
                    success = conversation_manager.store_conversation_batch(
                        messages=messages_to_store,
                        user_id=user_id,
                        session_id=state.get("session_id"),  # Use session_id from state
                        agent_name=self.name,
                    )

                    if success:
                        logger.info(
                            f"{self.name} - Successfully stored {len(messages_to_store)} conversation messages"
                        )
                    else:
                        logger.warning(
                            f"{self.name} - Failed to store conversation messages"
                        )

                except Exception as e:
                    logger.error(
                        f"{self.name} - Error storing conversation messages: {e}",
                        exc_info=True,
                    )

            # Process agent response for pattern extraction and memory capture
            if user_id and agent_response:
                try:
                    # Check if memory hooks are available through the memory client
                    from .memory.hooks import MemoryHookProvider

                    # Use the SREMemoryClient that's already imported at the top
                    # Get region from llm_kwargs if available
                    region = (
                        self.llm_kwargs.get("region_name", "us-east-1")
                        if self.llm_provider == "bedrock"
                        else "us-east-1"
                    )
                    memory_client = get_memory_client(
                        provider="vertex-ai",
                        region=region,
                        memory_bank_id=self.memory_bank_id,
                    )
                    memory_hooks = MemoryHookProvider(memory_client)

                    # Create response object for hooks
                    response_obj = {
                        "content": agent_response,
                        "tool_calls": [
                            {
                                "name": getattr(msg, "name", "unknown"),
                                "content": str(getattr(msg, "content", "")),
                            }
                            for msg in all_messages
                            if hasattr(msg, "tool_call_id")
                        ],
                    }

                    # Call on_agent_response hook to extract patterns
                    memory_hooks.on_agent_response(
                        agent_name=self.name, response=response_obj, state=state
                    )

                    logger.info(
                        f"{self.name} - Processed agent response for memory pattern extraction"
                    )

                except Exception as e:
                    logger.warning(
                        f"{self.name} - Failed to process agent response for memory patterns: {e}"
                    )

            # Update state with streaming info
            return {
                "agent_results": {
                    **state.get("agent_results", {}),
                    self.name: agent_response,
                },
                "agents_invoked": state.get("agents_invoked", []) + [self.name],
                "messages": messages + all_messages,
                "metadata": {
                    **state.get("metadata", {}),
                    f"{self.name.replace(' ', '_')}_trace": all_messages,
                },
            }

        except Exception as e:
            logger.error(f"Error in {self.name}: {e}")
            return {
                "agent_results": {
                    **state.get("agent_results", {}),
                    self.name: f"Error: {str(e)}",
                },
                "agents_invoked": state.get("agents_invoked", []) + [self.name],
            }


def create_kubernetes_agent(
    tools: List[BaseTool], agent_metadata: AgentMetadata = None, **kwargs
) -> BaseAgentNode:
    """Create Kubernetes infrastructure agent."""
    config = _load_agent_config()
    filtered_tools = _filter_tools_for_agent(tools, "kubernetes_agent", config)

    return BaseAgentNode(
        name="Kubernetes Infrastructure Agent",  # Fallback for backward compatibility
        description="Manages Kubernetes cluster operations and monitoring",  # Fallback
        tools=filtered_tools,
        agent_metadata=agent_metadata,
        **kwargs,
    )


def create_logs_agent(
    tools: List[BaseTool], agent_metadata: AgentMetadata = None, **kwargs
) -> BaseAgentNode:
    """Create application logs agent."""
    config = _load_agent_config()
    filtered_tools = _filter_tools_for_agent(tools, "logs_agent", config)

    return BaseAgentNode(
        name="Application Logs Agent",  # Fallback for backward compatibility
        description="Handles application log analysis and searching",  # Fallback
        tools=filtered_tools,
        agent_metadata=agent_metadata,
        **kwargs,
    )


def create_metrics_agent(
    tools: List[BaseTool], agent_metadata: AgentMetadata = None, **kwargs
) -> BaseAgentNode:
    """Create performance metrics agent."""
    config = _load_agent_config()
    filtered_tools = _filter_tools_for_agent(tools, "metrics_agent", config)

    return BaseAgentNode(
        name="Performance Metrics Agent",  # Fallback for backward compatibility
        description="Provides application performance and resource metrics",  # Fallback
        tools=filtered_tools,
        agent_metadata=agent_metadata,
        **kwargs,
    )


def create_runbooks_agent(
    tools: List[BaseTool], agent_metadata: AgentMetadata = None, **kwargs
) -> BaseAgentNode:
    """Create operational runbooks agent."""
    config = _load_agent_config()
    filtered_tools = _filter_tools_for_agent(tools, "runbooks_agent", config)

    return BaseAgentNode(
        name="Operational Runbooks Agent",  # Fallback for backward compatibility
        description="Provides operational procedures and troubleshooting guides",  # Fallback
        tools=filtered_tools,
        agent_metadata=agent_metadata,
        **kwargs,
    )
