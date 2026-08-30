"""Deny raw GitHub write commands in Marundo App-only runs."""

import re
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from langchain.agents.middleware.types import AgentMiddleware, AgentState
from langchain_core.messages import ToolMessage
from langgraph.prebuilt.tool_node import ToolCallRequest
from langgraph.types import Command

_DIRECT_GIT_PUSH = re.compile(r"(?is)(?<![\w.-])git\b[^\n;&|]*\bpush(?:\s|$)")
_GH_PR_MERGE = re.compile(r"(?is)(?<![\w.-])gh\b[^\n;&|]*\bpr\s+merge(?:\s|$)")
_GH_API = re.compile(r"(?is)(?<![\w.-])gh\b[^\n;&|]*\bapi(?:\s|$)")
_GITHUB_MUTATING_CURL = re.compile(
    r"(?is)(?<![\w.-])curl\b(?=[^\n;&|]*\b(?:api\.)?github\.com\b)"
    r"(?=[^\n;&|]*(?:\s-X\s*(?:POST|PUT|PATCH|DELETE)\b|\s--request(?:=|\s+)"
    r"(?:POST|PUT|PATCH|DELETE)\b))"
)


def _tool_name(request: ToolCallRequest) -> str | None:
    tool_call = getattr(request, "tool_call", None)
    if not isinstance(tool_call, Mapping):
        return None
    name = tool_call.get("name")
    return name if isinstance(name, str) else None


def _command(request: ToolCallRequest) -> str | None:
    tool_call = getattr(request, "tool_call", None)
    args = tool_call.get("args") if isinstance(tool_call, Mapping) else None
    command = args.get("command") if isinstance(args, Mapping) else None
    return command if isinstance(command, str) else None


def _direct_github_write(command: str) -> bool:
    return any(
        pattern.search(command) is not None
        for pattern in (_DIRECT_GIT_PUSH, _GH_PR_MERGE, _GH_API, _GITHUB_MUTATING_CURL)
    )


class MarundoDirectPushGuardMiddleware(AgentMiddleware):
    """Block shell-mediated GitHub writes; App writes must use broker tools."""

    state_schema = AgentState

    async def awrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command]],
    ) -> ToolMessage | Command:
        command = _command(request)
        if (
            _tool_name(request) in {"execute", "background_execute"}
            and command is not None
            and _direct_github_write(command)
        ):
            tool_call = getattr(request, "tool_call", None)
            call_id: Any = tool_call.get("id") if isinstance(tool_call, Mapping) else None
            return ToolMessage(
                content=(
                    "Direct GitHub writes are unavailable in Marundo App-only mode; "
                    "use publish_branch and open_pull_request so the host broker can "
                    "enforce repository, branch, identity, and operation scope."
                ),
                tool_call_id=call_id if isinstance(call_id, str) else "",
                name=_tool_name(request),
                status="error",
            )
        return await handler(request)
