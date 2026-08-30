import asyncio
import os
import sys
from typing import Any, cast
from unittest.mock import AsyncMock, Mock

import pytest

import agent.tools.open_pull_request  # noqa: F401
from agent import analyzer, chat, reviewer, scheduler, server
from agent.marundo.github_policy import (
    MARUNDO_BOT_EMAIL,
    MARUNDO_BOT_NAME,
    MarundoGitHubPolicyError,
    app_write_mode_enabled,
    assert_marundo_runtime_ready,
    effective_bot_identity,
    installation_token_scope,
    read_token_scope,
    run_role,
)
from agent.prompt import construct_sender_context, construct_system_prompt
from agent.utils import auth, authorship, github_app, github_token
from agent.utils.authorship import CollaboratorIdentity

open_pull_request = sys.modules["agent.tools.open_pull_request"]


def _config(*, role: str = "implementer", repo: str = "software_factorio") -> dict:
    return {
        "configurable": {
            "source": "linear",
            "github_login": "E-CASE",
            "marundo_role": role,
            "repo": {"owner": "MarundoInteractive", "name": repo},
        }
    }


def _clear_ambient_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "GH_TOKEN",
        "GH_CONFIG_DIR",
        "GITHUB_TOKEN",
        "GIT_ASKPASS",
        "GIT_CONFIG",
        "GIT_CONFIG_COUNT",
        "GIT_CONFIG_GLOBAL",
        "GIT_CONFIG_NOSYSTEM",
        "GIT_CONFIG_PARAMETERS",
        "GIT_CONFIG_SYSTEM",
        "GIT_SSH",
        "GIT_SSH_COMMAND",
        "SSH_ASKPASS",
        "SSH_AUTH_SOCK",
        "XDG_CONFIG_HOME",
    ):
        monkeypatch.delenv(name, raising=False)
    for name in tuple(os.environ):
        if name.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")):
            monkeypatch.delenv(name, raising=False)


def test_policy_is_inert_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MARUNDO_GITHUB_WRITE_MODE", raising=False)

    assert app_write_mode_enabled() is False
    assert effective_bot_identity("upstream", "upstream@example.com").name == "upstream"


def test_upstream_startup_ignores_marundo_runtime_requirements(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MARUNDO_GITHUB_WRITE_MODE", raising=False)
    monkeypatch.setenv("SANDBOX_TYPE", "local")
    monkeypatch.setenv("SSH_AUTH_SOCK", "/tmp/upstream-agent.sock")
    monkeypatch.setattr(github_app, "GITHUB_APP_PRIVATE_KEY", "upstream-key")

    github_app.validate_github_app_startup_config()


def test_sandbox_git_identity_is_the_app_bot(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")

    class Sandbox:
        command = ""

        async def aexecute(self, command: str) -> None:
            self.command = command

    sandbox = Sandbox()
    asyncio.run(server._configure_git_identity(cast(Any, sandbox)))

    assert f"user.name '{MARUNDO_BOT_NAME}'" in sandbox.command
    assert f"user.email '{MARUNDO_BOT_EMAIL}'" in sandbox.command


def test_sandbox_credential_hygiene_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")

    class Sandbox:
        command = ""

        async def aexecute(self, command: str) -> Any:
            self.command = command
            return type("Result", (), {"exit_code": 51})()

    sandbox = Sandbox()
    with pytest.raises(RuntimeError, match="ambient GitHub, Git, or SSH"):
        asyncio.run(server._assert_marundo_sandbox_credential_hygiene(cast(Any, sandbox)))

    assert "GITHUB_TOKEN" in sandbox.command
    assert "GH_CONFIG_DIR" in sandbox.command
    assert "XDG_CONFIG_HOME" in sandbox.command
    assert "GIT_CONFIG_PARAMETERS" in sandbox.command
    assert "GIT_CONFIG_COUNT" in sandbox.command
    assert "GIT_CONFIG_(KEY|VALUE)_[0-9]+" in sandbox.command
    assert ".git-credentials" in sandbox.command
    assert ".config/git/credentials" in sandbox.command
    assert "http(\\..*)?\\.extraheader" in sandbox.command
    assert 'find "$HOME/.ssh" -mindepth 1 -maxdepth 1' in sandbox.command


def test_policy_rejects_unknown_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "unexpected")

    with pytest.raises(MarundoGitHubPolicyError):
        app_write_mode_enabled()


def test_runtime_readiness_fails_closed_until_credential_service_attests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    monkeypatch.setenv("SANDBOX_TYPE", "langsmith")
    _clear_ambient_credentials(monkeypatch)

    with pytest.raises(MarundoGitHubPolicyError, match="attested sealed runtime"):
        assert_marundo_runtime_ready(source="linear")


def test_runtime_readiness_requires_explicit_langsmith_sandbox(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    monkeypatch.delenv("SANDBOX_TYPE", raising=False)
    _clear_ambient_credentials(monkeypatch)

    with pytest.raises(MarundoGitHubPolicyError, match="SANDBOX_TYPE=langsmith"):
        assert_marundo_runtime_ready(source="linear", readiness_attestor=lambda: True)


def test_runtime_readiness_accepts_injected_verified_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    monkeypatch.setenv("SANDBOX_TYPE", "langsmith")
    _clear_ambient_credentials(monkeypatch)

    assert_marundo_runtime_ready(source="linear", readiness_attestor=lambda: True)


@pytest.mark.parametrize(
    ("factory", "source"),
    [
        (server.get_agent, "linear"),
        (reviewer.get_reviewer_agent, "github"),
        (chat.get_chat_agent, "review_chat"),
        (analyzer.get_analyzer, "review-style-bootstrap"),
    ],
)
def test_app_graph_entry_fails_before_credential_service_attestation(
    monkeypatch: pytest.MonkeyPatch,
    factory: Any,
    source: str,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    monkeypatch.setenv("SANDBOX_TYPE", "langsmith")
    _clear_ambient_credentials(monkeypatch)
    config = _config(role="reviewer")
    config["configurable"]["source"] = source

    with pytest.raises(MarundoGitHubPolicyError, match="attested sealed runtime"):
        asyncio.run(factory(config))


def test_app_scheduler_entry_fails_before_schema_construction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    monkeypatch.setenv("SANDBOX_TYPE", "langsmith")
    _clear_ambient_credentials(monkeypatch)

    with pytest.raises(MarundoGitHubPolicyError, match="attested sealed runtime"):
        scheduler.get_scheduler({"configurable": {"source": "schedule"}})


@pytest.mark.asyncio
async def test_app_chat_compiles_without_task_or_subagents(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    monkeypatch.setattr(chat, "assert_marundo_runtime_ready", Mock())
    monkeypatch.setattr(
        chat,
        "_resolve_chat_model",
        AsyncMock(return_value=("openai:gpt-5.6-sol", "medium")),
    )
    monkeypatch.setattr(chat, "get_team_fable_enabled", AsyncMock(return_value=False))
    monkeypatch.setattr(chat, "_cached_gateway_enabled", AsyncMock(return_value=False))
    monkeypatch.setattr(chat, "_make_model_or_defer", Mock(return_value=Mock()))

    class DummyAgent:
        def with_config(self, _config: object) -> "DummyAgent":
            return self

    create_agent = Mock(return_value=DummyAgent())
    monkeypatch.setattr(chat, "create_deep_agent", create_agent)
    config: Any = {
        "configurable": {
            "__is_for_execution__": True,
            "thread_id": "chat-thread",
            "source": "review_chat",
        }
    }

    await chat.get_chat_agent(config)

    assert create_agent.call_args.kwargs["subagents"] == []
    middleware = create_agent.call_args.kwargs["middleware"]
    exclusion = next(item for item in middleware if type(item).__name__ == "ExcludeToolsMiddleware")
    assert "task" in exclusion._excluded


@pytest.mark.parametrize(
    ("sandbox_type", "source", "message"),
    [
        ("local", "linear", "SANDBOX_TYPE=langsmith"),
        ("langsmith", "desktop", "cannot run from desktop"),
    ],
)
def test_runtime_readiness_rejects_unsealed_execution_surfaces(
    monkeypatch: pytest.MonkeyPatch,
    sandbox_type: str,
    source: str,
    message: str,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    monkeypatch.setenv("SANDBOX_TYPE", sandbox_type)
    _clear_ambient_credentials(monkeypatch)

    with pytest.raises(MarundoGitHubPolicyError, match=message):
        assert_marundo_runtime_ready(source=source, readiness_attestor=lambda: True)


def test_runtime_readiness_rejects_ambient_ssh_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    monkeypatch.setenv("SANDBOX_TYPE", "langsmith")
    _clear_ambient_credentials(monkeypatch)
    monkeypatch.setenv("SSH_AUTH_SOCK", "/tmp/agent.sock")

    with pytest.raises(MarundoGitHubPolicyError, match="ambient GitHub, Git, and SSH"):
        assert_marundo_runtime_ready(source="linear", readiness_attestor=lambda: True)


@pytest.mark.parametrize("source", [None, "", "unknown", "github_review_reply"])
def test_runtime_readiness_requires_an_exact_allowlisted_source(
    monkeypatch: pytest.MonkeyPatch,
    source: object,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    monkeypatch.setenv("SANDBOX_TYPE", "langsmith")
    _clear_ambient_credentials(monkeypatch)

    with pytest.raises(MarundoGitHubPolicyError, match="explicit allowlisted run source"):
        assert_marundo_runtime_ready(source=source, readiness_attestor=lambda: True)


@pytest.mark.parametrize(
    "name",
    [
        "GIT_CONFIG_PARAMETERS",
        "GIT_CONFIG_COUNT",
        "GIT_CONFIG_KEY_0",
        "GIT_CONFIG_VALUE_0",
        "GH_CONFIG_DIR",
        "XDG_CONFIG_HOME",
    ],
)
def test_runtime_readiness_rejects_ambient_config_injection(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    monkeypatch.setenv("SANDBOX_TYPE", "langsmith")
    _clear_ambient_credentials(monkeypatch)
    monkeypatch.setenv(name, "injected")

    with pytest.raises(MarundoGitHubPolicyError, match="ambient GitHub, Git, and SSH"):
        assert_marundo_runtime_ready(source="linear", readiness_attestor=lambda: True)


@pytest.mark.parametrize("role", ["architect", "reviewer"])
def test_read_only_roles_receive_only_read_permissions(role: str) -> None:
    scope = installation_token_scope(_config(role=role))

    assert scope.repository == "MarundoInteractive/software_factorio"
    assert scope.permissions == {
        "actions": "read",
        "checks": "read",
        "contents": "read",
        "pull_requests": "read",
    }


def test_implementer_sandbox_token_is_read_only() -> None:
    scope = installation_token_scope(_config())

    assert scope.permissions == {"contents": "read"}


def test_operation_scopes_are_repository_bound() -> None:
    assert read_token_scope("MarundoInteractive", "rise_of_china").permissions["contents"] == (
        "read"
    )
    with pytest.raises(MarundoGitHubPolicyError):
        read_token_scope("MarundoInteractive", "unapproved")


def test_marundo_auth_never_resolves_triggering_user_oauth(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    user_lookup = AsyncMock(side_effect=AssertionError("human OAuth must not be resolved"))
    broker_token = Mock(return_value=("bot-token", "2099-01-01T00:00:00Z"))
    monkeypatch.setattr(auth, "_resolve_dashboard_user_token", user_lookup)
    monkeypatch.setattr(auth, "request_read_token", broker_token)
    monkeypatch.setattr(
        auth,
        "_cache_resolved_github_token",
        lambda _thread, token, expires_at=None, **_kwargs: (token, expires_at),
    )

    result = asyncio.run(auth.resolve_github_token(_config(), "thread-1"))

    assert result == ("bot-token", "2099-01-01T00:00:00Z")
    user_lookup.assert_not_awaited()
    broker_token.assert_called_once_with(
        "MarundoInteractive/software_factorio",
        "implementer",
    )


def test_sandbox_proxy_ignores_supplied_human_token_and_uses_broker_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    broker_token = Mock(return_value=("bot-read-token", "2099-01-01T00:00:00Z"))
    monkeypatch.setattr(server, "request_read_token", broker_token)

    result = asyncio.run(
        server._resolve_proxy_token(
            "human-oauth-token",
            marundo_repository="MarundoInteractive/software_factorio",
            marundo_role="implementer",
        )
    )

    assert result == (
        "bot-read-token",
        "2099-01-01T00:00:00Z",
        {"contents": "read"},
    )
    broker_token.assert_called_once_with(
        "MarundoInteractive/software_factorio",
        "implementer",
    )


def test_reviewer_uses_broker_read_token_and_fixed_reviewer_role(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    broker_token = Mock(return_value=("review-token", "2099-01-01T00:00:00Z"))
    sandbox = AsyncMock(return_value=Mock())
    monkeypatch.setattr(reviewer, "request_read_token", broker_token)
    monkeypatch.setattr(reviewer, "ensure_sandbox_for_thread", sandbox)
    monkeypatch.setattr(
        reviewer,
        "get_github_app_installation_token_with_expiry",
        AsyncMock(side_effect=AssertionError("reviewer must not sign App tokens in process")),
    )

    result, token = asyncio.run(
        reviewer._ensure_reviewer_sandbox_for_thread(
            "review-thread",
            {
                "source": "github",
                "repo": {
                    "owner": "MarundoInteractive",
                    "name": "software_factorio",
                },
            },
        )
    )

    assert token == "review-token"
    assert result is sandbox.return_value
    broker_token.assert_called_once_with(
        "MarundoInteractive/software_factorio",
        "reviewer",
    )
    sandbox.assert_awaited_once_with(
        "review-thread",
        github_proxy_token="review-token",
        github_proxy_repositories=["MarundoInteractive/software_factorio"],
        marundo_repository="MarundoInteractive/software_factorio",
        marundo_role="reviewer",
        allow_replacement=True,
    )


def test_pr_creation_uses_broker_instead_of_an_app_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    monkeypatch.setattr(
        open_pull_request,
        "get_github_app_installation_token",
        AsyncMock(side_effect=AssertionError("direct PR token must not be minted")),
    )
    broker = AsyncMock(
        return_value={
            "ok": True,
            "action": "created",
            "url": "https://github.com/MarundoInteractive/software_factorio/pull/2",
            "number": 2,
        }
    )
    monkeypatch.setattr(open_pull_request.asyncio, "to_thread", broker)
    config = _config()
    config["configurable"].update({"thread_id": "thread-1", "prepare_run_id": "run-1"})
    monkeypatch.setattr(open_pull_request, "get_config", lambda: config)
    monkeypatch.setattr(
        open_pull_request,
        "published_head",
        lambda run_id, repository, branch: "a" * 40,
    )

    result = asyncio.run(
        open_pull_request._open_pull_request(
            owner="MarundoInteractive",
            repo="software_factorio",
            head="automation/test",
            base="main",
            title="Test",
            body="Body",
            draft=False,
            expected_head="a" * 40,
        )
    )

    assert result["success"] is True
    assert result["author"] == MARUNDO_BOT_NAME
    assert result["token_kind"] == "marundo-broker"
    broker.assert_awaited_once()


def test_pr_creation_rejects_a_repository_outside_the_assigned_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    broker = AsyncMock(side_effect=AssertionError("rejected PR must not reach the broker"))
    monkeypatch.setattr(open_pull_request.asyncio, "to_thread", broker)
    config = _config()
    config["configurable"].update({"thread_id": "thread-1", "prepare_run_id": "run-1"})
    monkeypatch.setattr(open_pull_request, "get_config", lambda: config)

    result = asyncio.run(
        open_pull_request._open_pull_request(
            owner="MarundoInteractive",
            repo="rise_of_china",
            head="automation/test",
            base="main",
            title="Test",
            body="Body",
            draft=False,
            expected_head="a" * 40,
        )
    )

    assert result["success"] is False
    assert "does not match this run" in result["error"]
    broker.assert_not_awaited()


def test_sender_context_uses_bot_identity_and_human_provenance_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    human = CollaboratorIdentity(
        display_name="Elton",
        commit_name="Elton",
        commit_email="elton@example.com",
        github_login="E-CASE",
    )

    context = construct_sender_context(human)

    assert MARUNDO_BOT_NAME in context
    assert MARUNDO_BOT_EMAIL in context
    assert "Requested-by provenance for this turn: `@E-CASE`" in context
    assert "elton@example.com" not in context
    assert "Never use their Git identities or OAuth credentials" in context


def test_system_prompt_switches_only_in_app_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    marundo_prompt = construct_system_prompt("/workspace", marundo_role="implementer")
    monkeypatch.delenv("MARUNDO_GITHUB_WRITE_MODE")
    upstream_prompt = construct_system_prompt("/workspace")

    assert "Marundo agent writes use the Marundo Interactive Agent GitHub App exclusively" in (
        marundo_prompt
    )
    assert "Never push, force-push, delete, or merge `main`" in marundo_prompt
    assert "Marundo agent writes use" not in upstream_prompt
    assert "so it's attributed to the triggering user" in upstream_prompt


def test_triggering_human_provenance_does_not_come_from_app_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    monkeypatch.setattr(
        authorship,
        "_identity_from_github_token",
        lambda _token: (_ for _ in ()).throw(AssertionError("App token must not define the human")),
    )

    identity = authorship.resolve_triggering_user_identity(_config(), "app-token")

    assert identity is not None
    assert identity.github_login == "E-CASE"


def test_app_mode_requires_explicit_role(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    config = _config()
    del config["configurable"]["marundo_role"]

    with pytest.raises(MarundoGitHubPolicyError, match="explicit run role"):
        run_role(config)


def test_startup_rejects_a_private_key_loaded_before_environment_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    monkeypatch.delenv("GITHUB_APP_PRIVATE_KEY", raising=False)
    monkeypatch.setattr(github_app, "GITHUB_APP_PRIVATE_KEY", "already-loaded-key")

    with pytest.raises(MarundoGitHubPolicyError, match="sole App signer"):
        github_app.validate_github_app_startup_config()


def test_startup_accepts_injected_sealed_runtime_attestation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    monkeypatch.setenv("SANDBOX_TYPE", "langsmith")
    monkeypatch.delenv("GITHUB_APP_PRIVATE_KEY", raising=False)
    monkeypatch.setattr(github_app, "GITHUB_APP_PRIVATE_KEY", "")
    _clear_ambient_credentials(monkeypatch)

    github_app.validate_github_app_startup_config(readiness_attestor=lambda: True)


def test_public_app_token_resolver_rejects_before_delegation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    monkeypatch.delenv("GITHUB_APP_PRIVATE_KEY", raising=False)
    monkeypatch.setattr(github_app, "GITHUB_APP_PRIVATE_KEY", "")
    delegated = AsyncMock(side_effect=AssertionError("resolver must fail before delegation"))
    monkeypatch.setattr(github_app, "get_github_app_installation_token_with_expiry", delegated)

    with pytest.raises(MarundoGitHubPolicyError, match="only through the Marundo host broker"):
        asyncio.run(github_app.get_github_app_installation_token())

    delegated.assert_not_awaited()


def test_public_app_token_resolver_rejects_before_cache_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    monkeypatch.delenv("GITHUB_APP_PRIVATE_KEY", raising=False)
    monkeypatch.setattr(github_app, "GITHUB_APP_PRIVATE_KEY", "")
    cache_lookup = Mock(side_effect=AssertionError("resolver must fail before cache lookup"))
    monkeypatch.setattr(github_app, "_cached_token", cache_lookup)

    with pytest.raises(MarundoGitHubPolicyError, match="only through the Marundo host broker"):
        asyncio.run(
            github_app.get_github_app_installation_token_with_expiry(
                installation_id="123",
                repositories=["software_factorio"],
            )
        )

    cache_lookup.assert_not_called()


def test_app_mode_cache_never_returns_a_human_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    github_token._GITHUB_TOKEN_CACHE.clear()

    github_token.cache_github_token_for_thread(
        "thread-1",
        "human-token",
        principal="login:e-case",
    )
    assert asyncio.run(
        github_token.get_github_token_from_thread("thread-1", principal="login:e-case")
    ) == (None, None)

    github_token.cache_github_token_for_thread(
        "thread-1",
        "bot-token",
        is_bot_token=True,
    )
    assert asyncio.run(
        github_token.get_github_token_from_thread("thread-1", principal="login:e-case")
    ) == ("bot-token", None)
    github_token._GITHUB_TOKEN_CACHE.clear()
