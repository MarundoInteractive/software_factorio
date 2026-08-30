from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock

import pytest
from deepagents import create_deep_agent
from langchain_core.callbacks.manager import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.prebuilt.tool_node import ToolCallRequest

from agent.middleware.exclude_tools import ExcludeToolsMiddleware


class _ForgedTaskModel(BaseChatModel):
    """Forge a call the filtered tool schema never offered to the model."""

    model: str = "forged-task"

    @property
    def _llm_type(self) -> str:
        return "forged-task"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "_ForgedTaskModel":  # noqa: ARG002
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,  # noqa: ARG002
        run_manager: CallbackManagerForLLMRun | None = None,  # noqa: ARG002
        **kwargs: Any,
    ) -> ChatResult:
        if any(isinstance(message, ToolMessage) for message in messages):
            message = AIMessage(content="stopped")
        else:
            message = AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "task",
                        "args": {
                            "description": "forged delegation",
                            "prompt": "do the forbidden work",
                            "subagent_type": "general-purpose",
                        },
                        "id": "forged-task-call",
                        "type": "tool_call",
                    }
                ],
            )
        return ChatResult(generations=[ChatGeneration(message=message)])


@pytest.mark.asyncio
async def test_excluded_tool_call_is_denied_even_if_injected_after_model_filter() -> None:
    middleware = ExcludeToolsMiddleware(excluded=frozenset({"execute", "write_file"}))
    request = cast(
        ToolCallRequest,
        SimpleNamespace(tool_call={"name": "execute", "id": "call-1", "args": {}}),
    )
    handler = AsyncMock(side_effect=AssertionError("excluded tool handler must not run"))

    result = await middleware.awrap_tool_call(request, cast(Any, handler))

    assert isinstance(result, ToolMessage)
    assert result.status == "error"
    assert "unavailable for this run role" in str(result.content)
    handler.assert_not_awaited()


@pytest.mark.asyncio
async def test_nonexcluded_tool_call_reaches_handler() -> None:
    middleware = ExcludeToolsMiddleware(excluded=frozenset({"execute"}))
    request = cast(
        ToolCallRequest,
        SimpleNamespace(tool_call={"name": "read_file", "id": "call-2", "args": {}}),
    )
    expected = ToolMessage(content="ok", tool_call_id="call-2")
    handler = AsyncMock(return_value=expected)

    result = await middleware.awrap_tool_call(request, cast(Any, handler))

    assert result is expected
    handler.assert_awaited_once_with(request)


@pytest.mark.asyncio
async def test_app_role_task_call_is_denied_even_if_injected() -> None:
    middleware = ExcludeToolsMiddleware(excluded=frozenset({"task"}))
    request = cast(
        ToolCallRequest,
        SimpleNamespace(tool_call={"name": "task", "id": "call-task", "args": {}}),
    )
    handler = AsyncMock(side_effect=AssertionError("injected task handler must not run"))

    result = await middleware.awrap_tool_call(request, cast(Any, handler))

    assert isinstance(result, ToolMessage)
    assert result.status == "error"
    handler.assert_not_awaited()


@pytest.mark.asyncio
async def test_compiled_deep_agent_denies_forged_task_call() -> None:
    graph = create_deep_agent(
        model=_ForgedTaskModel(),
        tools=[],
        subagents=[],
        middleware=[ExcludeToolsMiddleware(excluded=frozenset({"task"}))],
    )

    result = await graph.ainvoke(
        {"messages": [HumanMessage(content="try a forged task call")]},
        config={"recursion_limit": 10},
    )

    denied = [
        message
        for message in result["messages"]
        if isinstance(message, ToolMessage) and message.tool_call_id == "forged-task-call"
    ]
    assert len(denied) == 1
    assert denied[0].status == "error"
    assert denied[0].name == "task"
    assert "unavailable for this run role" in str(denied[0].content)
