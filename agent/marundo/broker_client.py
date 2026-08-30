"""Unix-socket client for the host-only Marundo GitHub App broker."""

import base64
import json
import os
import socket
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_SOCKET = Path(
    os.environ.get("MARUNDO_GITHUB_BROKER_SOCKET", "/run/marundo-github-app-broker.sock")
)
MAX_BUNDLE_BYTES = 32 * 1024 * 1024
MAX_RESPONSE_BYTES = 64 * 1024


@dataclass(frozen=True)
class PublishedHead:
    commit: str
    capability: str
    requested_by: str


_PUBLISHED_HEADS: dict[tuple[str, str, str], PublishedHead] = {}


class BrokerClientError(RuntimeError):
    """Raised when the host broker is unavailable or rejects a request."""


def request_read_token(repository: str, role: str) -> tuple[str, str]:
    """Request one repository- and role-scoped read token from the sole signer."""
    response = _call(
        {
            "operation": "read_token",
            "repository": repository,
            "role": role,
        }
    )
    if response.get("ok") is not True:
        raise BrokerClientError(str(response.get("message") or "broker rejected read token"))
    token = response.get("token")
    expires_at = response.get("expires_at")
    if not isinstance(token, str) or not 20 <= len(token) <= 512:
        raise BrokerClientError("broker returned an invalid read token")
    if not isinstance(expires_at, str) or not expires_at:
        raise BrokerClientError("broker returned an invalid read-token expiry")
    return token, expires_at


def _call(request: dict[str, Any], *, socket_path: Path = DEFAULT_SOCKET) -> dict[str, Any]:
    encoded = json.dumps(request, separators=(",", ":")).encode("utf-8") + b"\n"
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        connection.settimeout(120)
        connection.connect(os.fspath(socket_path))
        connection.sendall(encoded)
        stream = connection.makefile("rb")
        line = stream.readline(MAX_RESPONSE_BYTES + 1)
    except OSError as exc:
        raise BrokerClientError("Marundo GitHub broker request failed") from exc
    finally:
        connection.close()
    if not line or len(line) > MAX_RESPONSE_BYTES or not line.endswith(b"\n"):
        raise BrokerClientError("Marundo GitHub broker returned an invalid response")
    try:
        response = json.loads(line.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise BrokerClientError("Marundo GitHub broker returned invalid JSON") from exc
    if not isinstance(response, dict):
        raise BrokerClientError("Marundo GitHub broker returned an invalid response")
    return response


def push_branch(
    repository: str,
    branch: str,
    commit: str,
    bundle: bytes,
    *,
    workflow: bool = False,
    run_id: str,
    requested_by: str,
) -> dict[str, Any]:
    """Ask the broker to validate and push one bundled commit graph."""
    if not bundle or len(bundle) > MAX_BUNDLE_BYTES:
        raise BrokerClientError("Git bundle is empty or exceeds the broker size limit")
    response = _call(
        {
            "operation": "workflow_push" if workflow else "normal_push",
            "repository": repository,
            "commit": commit,
            "destination_branch": branch,
            "bundle_b64": base64.b64encode(bundle).decode("ascii"),
            "run_id": run_id,
            "requested_by": requested_by,
        }
    )
    if response.get("ok") is not True:
        raise BrokerClientError(str(response.get("message") or "broker rejected branch push"))
    pushed_commit = response.get("commit")
    if pushed_commit != commit:
        raise BrokerClientError("broker returned an unexpected pushed commit")
    capability = response.get("publication_capability")
    if not isinstance(capability, str) or not 32 <= len(capability) <= 512:
        raise BrokerClientError("broker did not return a valid publication capability")
    _PUBLISHED_HEADS[(run_id, repository, branch)] = PublishedHead(
        commit,
        capability,
        requested_by,
    )
    return {key: value for key, value in response.items() if key != "publication_capability"}


def published_head(run_id: str, repository: str, branch: str) -> str | None:
    publication = _PUBLISHED_HEADS.get((run_id, repository, branch))
    return publication.commit if publication is not None else None


def upsert_pull_request(
    repository: str,
    branch: str,
    expected_head: str,
    title: str,
    body: str,
    *,
    run_id: str,
) -> dict[str, Any]:
    """Create or update a main-targeted PR for a broker-proven branch."""
    publication = _PUBLISHED_HEADS.get((run_id, repository, branch))
    if publication is None or publication.commit != expected_head:
        raise BrokerClientError("this run has no broker-proven publication for the requested head")
    response = _call(
        {
            "operation": "pr_upsert",
            "repository": repository,
            "head_branch": branch,
            "expected_head": expected_head,
            "publication_capability": publication.capability,
            "run_id": run_id,
            "requested_by": publication.requested_by,
            "title": title,
            "body": body,
        }
    )
    if response.get("ok") is not True:
        raise BrokerClientError(str(response.get("message") or "broker rejected pull request"))
    _PUBLISHED_HEADS.pop((run_id, repository, branch), None)
    return response
