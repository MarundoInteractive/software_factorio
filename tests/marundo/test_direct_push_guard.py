from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock

import pytest
from langchain_core.messages import ToolMessage
from langgraph.prebuilt.tool_node import ToolCallRequest

from agent.middleware.marundo_direct_push_guard import MarundoDirectPushGuardMiddleware


def _request(command: str, *, tool_name: str = "execute") -> ToolCallRequest:
    return cast(
        ToolCallRequest,
        SimpleNamespace(
            tool_call={
                "name": tool_name,
                "id": "call-1",
                "args": {"command": command},
            }
        ),
    )


@pytest.mark.parametrize(
    "command",
    [
        "git push origin HEAD:refs/heads/automation/test",
        "git -C /workspace/repo push origin HEAD",
        "gh pr merge 7 --auto --squash",
        "gh --repo MarundoInteractive/software_factorio api repos/x/y/pulls/7/merge",
        "curl -X DELETE https://api.github.com/repos/x/y/git/refs/heads/main",
    ],
)
async def test_direct_github_write_never_reaches_raw_handler(command: str) -> None:
    handler = AsyncMock(side_effect=AssertionError("legacy/raw handler must not run"))

    result = await MarundoDirectPushGuardMiddleware().awrap_tool_call(
        _request(command), cast(Any, handler)
    )

    assert isinstance(result, ToolMessage)
    assert result.status == "error"
    assert "host broker" in str(result.content)
    handler.assert_not_awaited()


async def test_nonwrite_command_reaches_execution_handler() -> None:
    expected = ToolMessage(content="ok", tool_call_id="call-1")
    handler = AsyncMock(return_value=expected)
    request = _request("git status --short")

    result = await MarundoDirectPushGuardMiddleware().awrap_tool_call(request, cast(Any, handler))

    assert result is expected
    handler.assert_awaited_once_with(request)
