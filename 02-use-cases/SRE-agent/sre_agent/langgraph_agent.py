# Copyright 2025 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import logging
from typing import AsyncGenerator, Union

from google.adk.agents.base_agent import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events.event import Event
from google.genai import types
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables.config import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from pydantic import ConfigDict
from typing_extensions import override

from sre_agent.agent_state import AgentState

logger = logging.getLogger(__name__)


def _get_last_human_messages(events: list[Event]) -> list[HumanMessage]:
    """Extracts last human messages from given list of events.

    Args:
      events: the list of events

    Returns:
      list of last human messages
    """
    messages = []
    for event in reversed(events):
        if messages and event.author != "user":
            break
        if event.author == "user" and event.content and event.content.parts:
            messages.append(HumanMessage(content=event.content.parts[0].text))
    return list(reversed(messages))


def _create_initial_state(ctx: InvocationContext) -> AgentState:
    """Creates initial state for first-time session initialization.

    Args:
      ctx: the invocation context containing session and user information

    Returns:
      initialized AgentState dictionary with default values
    """
    return {
        "messages": [],
        "next": "supervisor",
        "agent_results": {},
        "current_query": ctx.user_content.parts[0].text,
        "metadata": {},
        "requires_collaboration": False,
        "agents_invoked": [],
        "final_response": None,
        "auto_approve_plan": True,  # Auto-approve in adk web mode
        "user_id": ctx.user_id,
        "actor_id": ctx.user_id,
        "session_id": ctx.session.id,
        "session_name": ctx.session.id,
    }


class LangGraphAgent(BaseAgent):
    """Currently a concept implementation, supports single and multi-turn."""

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
    )
    """The pydantic model config."""

    graph: CompiledStateGraph

    instruction: str = ""

    @override
    async def _run_async_impl(
        self,
        ctx: InvocationContext,
    ) -> AsyncGenerator[Event, None]:
        # ctx.session_service: BaseSessionService
        # memory_service: Optional[BaseMemoryService] = None
        # TODO - add backend that creates the agentengine etc
        # TODO - change impl to get session and memory services from context / state instead of create them

        # TODO - utitlise config and thread id more
        # TODO utitlise state from more standard langgraph runner
        # Needed for langgraph checkpointer (for subsequent invocations; multi-turn)
        config: RunnableConfig = {"configurable": {"thread_id": ctx.session.id}}
        # Add instruction as SystemMessage if graph state is empty
        graph: CompiledStateGraph = self.graph
        try:
            current_graph_state = graph.get_state(config)
            graph_messages = (
                current_graph_state.values.get("messages", [])
                if current_graph_state.values
                else []
            )
        except ValueError as e:
            logger.info(
                "No existing state found for thread_id '%s', initializing new session: %s",
                ctx.session.id,
                str(e),
            )
            current_graph_state = _create_initial_state(ctx)
            graph_messages = []

        messages = (
            [SystemMessage(content=self.instruction)]
            if self.instruction and not graph_messages
            else []
        )
        # Add events to messages (evaluating the memory used; parent agent vs checkpointer)
        messages += _get_last_human_messages(ctx.session.events)
        # messages += self._get_messages(ctx.session.events)
        current_graph_state["messages"] = messages

        # Guard against empty messages list
        if not messages:
            raise ValueError("No user messages found in session events")

        current_graph_state["current_query"] = messages[-1].content

        # Stream with updates mode to get per-node outputs
        # Track the final state during streaming instead of calling get_state() later
        final_state_values = None
        async for chunk in self.graph.astream(
            current_graph_state, config, stream_mode="updates"
        ):
            # chunk = {node_name: state_update}
            for node_name, state_update in chunk.items():
                # Capture the latest state update
                final_state_values = state_update

                # Yield ADK event for this node
                node_output = self._format_node_output(node_name, state_update)
                yield Event(
                    invocation_id=ctx.invocation_id,
                    author=node_name,
                    branch=ctx.branch,
                    content=types.Content(
                        role="model",
                        parts=[types.Part.from_text(text=node_output)],
                    ),
                )

        # Extract result from the final state captured during streaming
        # Guard against no state updates or empty messages
        if not final_state_values or not final_state_values.get("messages"):
            result = "No response generated"
        else:
            result = final_state_values["messages"][-1].content

        # Yield final result event
        result_event = Event(
            invocation_id=ctx.invocation_id,
            author=self.name,
            branch=ctx.branch,
            content=types.Content(
                role="model",
                parts=[types.Part.from_text(text=result)],
            ),
        )
        yield result_event

    def _format_node_output(self, node_name: str, state_update: dict) -> str:
        """Formats node output for display in ADK events.

        Extracts meaningful content from the state update. If state_update contains
        "messages", extracts the last message content. Otherwise, provides a summary
        of node completion.

        Args:
            node_name: The name of the LangGraph node that executed
            state_update: The state update dictionary from the node execution

        Returns:
            Formatted string describing the node output
        """
        # Check if state_update contains messages
        if "messages" in state_update and state_update["messages"]:
            messages = state_update["messages"]
            # Get the last message content
            if isinstance(messages, list) and len(messages) > 0:
                last_message = messages[-1]
                if hasattr(last_message, "content"):
                    return f"[{node_name}] {last_message.content}"
                else:
                    return f"[{node_name}] {str(last_message)}"

        # Check for final_response in state_update
        if "final_response" in state_update and state_update["final_response"]:
            return f"[{node_name}] {state_update['final_response']}"

        # Default: just indicate node completed
        return f"[{node_name}] completed"

    def _get_messages(
        self, events: list[Event]
    ) -> list[Union[HumanMessage, AIMessage]]:
        """Extracts messages from given list of events.

        If the developer provides their own memory within langgraph, we return the
        last user messages only. Otherwise, we return all messages between the user
        and the agent.

        Args:
          events: the list of events

        Returns:
          list of messages
        """
        if self.graph.checkpointer:
            return _get_last_human_messages(events)
        else:
            return self._get_conversation_with_agent(events)

    def _get_conversation_with_agent(
        self, events: list[Event]
    ) -> list[Union[HumanMessage, AIMessage]]:
        """Extracts messages from given list of events.

        Args:
          events: the list of events

        Returns:
          list of messages
        """

        messages = []
        for event in events:
            if not event.content or not event.content.parts:
                continue
            if event.author == "user":
                messages.append(HumanMessage(content=event.content.parts[0].text))
            elif event.author == self.name:
                messages.append(AIMessage(content=event.content.parts[0].text))
        return messages
