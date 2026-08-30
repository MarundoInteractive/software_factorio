import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import agent.tools.publish_branch  # noqa: F401
from agent.marundo.broker_client import MAX_BUNDLE_BYTES
from agent.tools import publish_branch as publish_branch_export

publish_module = __import__("agent.tools.publish_branch", fromlist=["publish_branch"])


def _config(*, role: str = "implementer") -> dict:
    return {
        "configurable": {
            "source": "linear",
            "thread_id": "thread-1",
            "prepare_run_id": "run-1",
            "github_login": "E-CASE",
            "marundo_role": role,
            "repo": {"owner": "MarundoInteractive", "name": "software_factorio"},
        }
    }


class Sandbox:
    def __init__(
        self,
        bundle: bytes,
        *,
        dirty: bool = False,
        remote: str = "https://github.com/MarundoInteractive/software_factorio.git",
        unsafe_local_config: bool = False,
    ) -> None:
        self.bundle = bundle
        self.dirty = dirty
        self.remote = remote
        self.unsafe_local_config = unsafe_local_config
        self.commands: list[str] = []

    async def aexecute(self, command: str) -> SimpleNamespace:
        self.commands.append(command)
        if "rev-parse --show-toplevel" in command:
            return SimpleNamespace(exit_code=0, output="/workspace/software_factorio\n")
        if "config --local --get-regexp" in command:
            return SimpleNamespace(exit_code=0 if self.unsafe_local_config else 1, output="")
        if "remote get-url origin" in command:
            return SimpleNamespace(
                exit_code=0,
                output=f"{self.remote}\n",
            )
        if "status --porcelain" in command:
            return SimpleNamespace(exit_code=0, output=" M file.py\n" if self.dirty else "")
        if "symbolic-ref" in command:
            return SimpleNamespace(exit_code=0, output="automation/test\n")
        if "rev-parse HEAD" in command:
            return SimpleNamespace(exit_code=0, output=f"{'a' * 40}\n")
        if "bundle create" in command or "rm -f" in command:
            return SimpleNamespace(exit_code=0, output="")
        if "stat -c" in command:
            return SimpleNamespace(exit_code=0, output=f"{len(self.bundle)}\n")
        raise AssertionError(f"unexpected command: {command}")

    async def adownload_files(self, paths: list[str]) -> list[SimpleNamespace]:
        assert len(paths) == 1
        return [SimpleNamespace(content=self.bundle)]


def test_publish_branch_exports_the_broker_guarded_tool() -> None:
    assert publish_branch_export is publish_module.publish_branch
    assert MAX_BUNDLE_BYTES == 32 * 1024 * 1024


def test_publish_branch_transfers_bundle_to_broker(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    sandbox = Sandbox(b"bundle-data")
    get_backend = AsyncMock(return_value=sandbox)
    push = AsyncMock(return_value={"ok": True, "introduced_commits": 1, "changed_paths": 2})
    monkeypatch.setattr(publish_module, "get_config", lambda: _config())
    monkeypatch.setattr(publish_module, "get_sandbox_backend", get_backend)
    monkeypatch.setattr(
        publish_module,
        "aresolve_sandbox_work_dir",
        AsyncMock(return_value="/workspace"),
    )
    monkeypatch.setattr(
        publish_module,
        "aresolve_repo_dir",
        AsyncMock(return_value="/workspace/software_factorio"),
    )
    monkeypatch.setattr(publish_module.asyncio, "to_thread", push)

    result = asyncio.run(publish_module.publish_branch("automation/test"))

    assert result == {
        "success": True,
        "repository": "MarundoInteractive/software_factorio",
        "branch": "automation/test",
        "commit": "a" * 40,
        "introduced_commits": 1,
        "changed_paths": 2,
    }
    push.assert_awaited_once()
    assert any("bundle create" in command for command in sandbox.commands)
    assert any("rm -f" in command for command in sandbox.commands)
    assert any("http(\\..*)?\\.extraheader" in command for command in sandbox.commands)


def test_publish_branch_rejects_read_only_role_before_sandbox_access(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    get_backend = AsyncMock(side_effect=AssertionError("read-only role must not access sandbox"))
    monkeypatch.setattr(publish_module, "get_config", lambda: _config(role="reviewer"))
    monkeypatch.setattr(publish_module, "get_sandbox_backend", get_backend)

    result = asyncio.run(publish_module.publish_branch("automation/test"))

    assert result["success"] is False
    assert "implementer" in result["error"]
    get_backend.assert_not_awaited()


def test_publish_branch_rejects_dirty_worktree(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    sandbox = Sandbox(b"bundle-data", dirty=True)
    monkeypatch.setattr(publish_module, "get_config", lambda: _config())
    monkeypatch.setattr(
        publish_module,
        "get_sandbox_backend",
        AsyncMock(return_value=sandbox),
    )
    monkeypatch.setattr(
        publish_module,
        "aresolve_sandbox_work_dir",
        AsyncMock(return_value="/workspace"),
    )
    monkeypatch.setattr(
        publish_module,
        "aresolve_repo_dir",
        AsyncMock(return_value="/workspace/software_factorio"),
    )

    result = asyncio.run(publish_module.publish_branch("automation/test"))

    assert result["success"] is False
    assert "Commit all work" in result["error"]
    assert not any("bundle create" in command for command in sandbox.commands)


def test_publish_branch_rejects_a_different_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    sandbox = Sandbox(b"bundle-data", remote="https://github.com/attacker/decoy.git")
    monkeypatch.setattr(publish_module, "get_config", lambda: _config())
    monkeypatch.setattr(
        publish_module,
        "get_sandbox_backend",
        AsyncMock(return_value=sandbox),
    )
    monkeypatch.setattr(
        publish_module,
        "aresolve_sandbox_work_dir",
        AsyncMock(return_value="/workspace"),
    )
    monkeypatch.setattr(
        publish_module,
        "aresolve_repo_dir",
        AsyncMock(return_value="/workspace/software_factorio"),
    )

    result = asyncio.run(publish_module.publish_branch("automation/test"))

    assert result["success"] is False
    assert "origin does not match" in result["error"]
    assert not any("bundle create" in command for command in sandbox.commands)


def test_publish_branch_rejects_repository_local_transport_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    sandbox = Sandbox(b"bundle-data", unsafe_local_config=True)
    monkeypatch.setattr(publish_module, "get_config", lambda: _config())
    monkeypatch.setattr(
        publish_module,
        "get_sandbox_backend",
        AsyncMock(return_value=sandbox),
    )
    monkeypatch.setattr(
        publish_module,
        "aresolve_sandbox_work_dir",
        AsyncMock(return_value="/workspace"),
    )
    monkeypatch.setattr(
        publish_module,
        "aresolve_repo_dir",
        AsyncMock(return_value="/workspace/software_factorio"),
    )

    result = asyncio.run(publish_module.publish_branch("automation/test"))

    assert result["success"] is False
    assert "credential or transport override" in result["error"]
    assert not any("remote get-url" in command for command in sandbox.commands)
    assert not any("bundle create" in command for command in sandbox.commands)


def test_publish_branch_rejects_matching_ssh_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    sandbox = Sandbox(
        b"bundle-data",
        remote="git@github.com:MarundoInteractive/software_factorio.git",
    )
    monkeypatch.setattr(publish_module, "get_config", lambda: _config())
    monkeypatch.setattr(
        publish_module,
        "get_sandbox_backend",
        AsyncMock(return_value=sandbox),
    )
    monkeypatch.setattr(
        publish_module,
        "aresolve_sandbox_work_dir",
        AsyncMock(return_value="/workspace"),
    )
    monkeypatch.setattr(
        publish_module,
        "aresolve_repo_dir",
        AsyncMock(return_value="/workspace/software_factorio"),
    )

    result = asyncio.run(publish_module.publish_branch("automation/test"))

    assert result["success"] is False
    assert "origin does not match" in result["error"]
    assert not any("bundle create" in command for command in sandbox.commands)


def test_publish_branch_requires_verified_human_provenance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARUNDO_GITHUB_WRITE_MODE", "app")
    config = _config()
    del config["configurable"]["github_login"]
    get_backend = AsyncMock(side_effect=AssertionError("invalid run must not access sandbox"))
    monkeypatch.setattr(publish_module, "get_config", lambda: config)
    monkeypatch.setattr(publish_module, "get_sandbox_backend", get_backend)

    result = asyncio.run(publish_module.publish_branch("automation/test"))

    assert result["success"] is False
    assert "verified requesting GitHub login" in result["error"]
    get_backend.assert_not_awaited()
