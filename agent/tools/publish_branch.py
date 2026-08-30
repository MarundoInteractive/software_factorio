"""Publish a committed sandbox branch through the host-only App broker."""

import asyncio
import posixpath
import re
import shlex
import uuid
from contextlib import suppress
from typing import Any

from langgraph.config import get_config

from ..marundo.broker_client import MAX_BUNDLE_BYTES, BrokerClientError, push_branch
from ..marundo.github_policy import (
    app_write_mode_enabled,
    ensure_managed_branch,
    repository_full_name,
    run_role,
)
from ..utils.sandbox_paths import aresolve_repo_dir, aresolve_sandbox_work_dir
from ..utils.sandbox_state import get_sandbox_backend


async def publish_branch(branch: str) -> dict[str, Any]:
    """Validate and push the current committed branch through the Marundo App broker."""
    if not app_write_mode_enabled():
        return {"success": False, "error": "Marundo App-only write mode is not active"}
    config = get_config()
    if run_role(config) != "implementer":
        return {"success": False, "error": "Only the implementer role may publish branches"}
    try:
        branch = ensure_managed_branch(branch)
        repository = repository_full_name(config)
    except RuntimeError as exc:
        return {"success": False, "error": str(exc)}
    configurable = config.get("configurable", {})
    thread_id = configurable.get("thread_id") if isinstance(configurable, dict) else None
    if not isinstance(thread_id, str) or not thread_id:
        return {"success": False, "error": "No thread_id is assigned to this run"}
    run_id = configurable.get("prepare_run_id") or thread_id
    requested_by = configurable.get("github_login")
    if not isinstance(run_id, str) or not re.fullmatch(
        r"[A-Za-z0-9](?:[A-Za-z0-9._:-]{0,126}[A-Za-z0-9])?", run_id
    ):
        return {"success": False, "error": "No valid immutable run ID is assigned"}
    if not isinstance(requested_by, str) or not re.fullmatch(
        r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?", requested_by
    ):
        return {"success": False, "error": "No verified requesting GitHub login is assigned"}
    repo_config = configurable.get("repo")
    repo_name = repo_config.get("name") if isinstance(repo_config, dict) else None
    if not isinstance(repo_name, str) or not repo_name:
        return {"success": False, "error": "No repository name is assigned to this run"}

    backend = await get_sandbox_backend(thread_id)
    work_dir = posixpath.normpath(await aresolve_sandbox_work_dir(backend))
    assigned_repo_dir = posixpath.normpath(await aresolve_repo_dir(backend, repo_name))
    resolved = await backend.aexecute(
        f"git -C {shlex.quote(assigned_repo_dir)} rev-parse --show-toplevel"
    )
    repo_dir = posixpath.normpath(resolved.output.strip()) if resolved.exit_code == 0 else ""
    if repo_dir != assigned_repo_dir or posixpath.commonpath((work_dir, repo_dir)) != work_dir:
        return {"success": False, "error": "Assigned work directory is not a Git repository"}
    local_config = await backend.aexecute(
        f"git -C {shlex.quote(repo_dir)} config --local --get-regexp "
        "'^(credential\\.|url\\..*\\.(insteadof|pushinsteadof)$|core\\.sshcommand$|"
        "http(\\..*)?\\.extraheader$|include(if\\..*)?\\.path$|remote\\..*\\.pushurl$)' "
        ">/dev/null 2>&1"
    )
    if local_config.exit_code == 0:
        return {
            "success": False,
            "error": "Repository-local Git configuration contains a credential or transport override",
        }
    if local_config.exit_code != 1:
        return {"success": False, "error": "Could not inspect repository-local Git configuration"}
    remote = await backend.aexecute(f"git -C {shlex.quote(repo_dir)} remote get-url origin")
    expected_remotes = {
        f"https://github.com/{repository}.git",
        f"https://github.com/{repository}",
    }
    if remote.exit_code != 0 or remote.output.strip() not in expected_remotes:
        return {"success": False, "error": "Repository origin does not match the assigned repo"}

    status = await backend.aexecute(
        f"git -C {shlex.quote(repo_dir)} status --porcelain=v1 --untracked-files=all"
    )
    if status.exit_code != 0 or status.output.strip():
        return {"success": False, "error": "Commit all work before publishing the branch"}
    current = await backend.aexecute(
        f"git -C {shlex.quote(repo_dir)} symbolic-ref --quiet --short HEAD"
    )
    if current.exit_code != 0 or current.output.strip() != branch:
        return {"success": False, "error": "Requested branch is not the current sandbox branch"}
    head = await backend.aexecute(f"git -C {shlex.quote(repo_dir)} rev-parse HEAD")
    commit = head.output.strip() if head.exit_code == 0 else ""
    if len(commit) != 40 or any(char not in "0123456789abcdef" for char in commit):
        return {"success": False, "error": "Current branch does not resolve to a full commit SHA"}

    bundle_path = posixpath.join(work_dir, f".marundo-publish-{uuid.uuid4().hex}.bundle")
    try:
        created = await backend.aexecute(
            f"git -C {shlex.quote(repo_dir)} bundle create {shlex.quote(bundle_path)} HEAD"
        )
        if created.exit_code != 0:
            return {"success": False, "error": "Failed to create the isolated Git bundle"}
        sized = await backend.aexecute(f"stat -c %s -- {shlex.quote(bundle_path)}")
        try:
            size = int(sized.output.strip()) if sized.exit_code == 0 else 0
        except ValueError:
            size = 0
        if size < 1 or size > MAX_BUNDLE_BYTES:
            return {"success": False, "error": "Git bundle is empty or exceeds the broker limit"}
        downloads = await backend.adownload_files([bundle_path])
        bundle = downloads[0].content if downloads and downloads[0] else None
        if not isinstance(bundle, bytes) or len(bundle) != size:
            return {"success": False, "error": "Failed to transfer the Git bundle to the broker"}
        try:
            result = await asyncio.to_thread(
                push_branch,
                repository,
                branch,
                commit,
                bundle,
                run_id=run_id,
                requested_by=requested_by,
            )
        except BrokerClientError as exc:
            return {"success": False, "error": str(exc)}
        return {
            "success": True,
            "repository": repository,
            "branch": branch,
            "commit": commit,
            "introduced_commits": result.get("introduced_commits"),
            "changed_paths": result.get("changed_paths"),
        }
    finally:
        with suppress(Exception):
            await backend.aexecute(f"rm -f -- {shlex.quote(bundle_path)}")
