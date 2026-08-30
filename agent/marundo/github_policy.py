"""Marundo GitHub identity and least-privilege policy.

The policy is inert unless ``MARUNDO_GITHUB_WRITE_MODE=app``.  That keeps the
upstream Open-SWE authentication and attribution behavior unchanged by default.
"""

import os
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

MARUNDO_APP_SLUG = "marundo-interactive-agent"
MARUNDO_APP_BOT_ID = 322608577
MARUNDO_BOT_NAME = f"{MARUNDO_APP_SLUG}[bot]"
MARUNDO_BOT_EMAIL = f"{MARUNDO_APP_BOT_ID}+{MARUNDO_APP_SLUG}[bot]@users.noreply.github.com"
MARUNDO_ALLOWED_REPOSITORIES = frozenset(
    {
        "MarundoInteractive/software_factorio",
        "MarundoInteractive/rise_of_china",
    }
)
_MANAGED_BRANCH_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._/-]{0,198}[A-Za-z0-9])?$")

RunRole = Literal["architect", "implementer", "reviewer"]
MARUNDO_READ_ONLY_DEEP_AGENT_TOOLS = frozenset(
    {"delete", "edit_file", "execute", "task", "write_file"}
)
MARUNDO_ALL_ROLE_DEEP_AGENT_TOOLS = frozenset({"task"})

MARUNDO_AGENT_RUN_SOURCES = frozenset({"dashboard", "github", "linear", "schedule", "slack"})
MARUNDO_REVIEWER_RUN_SOURCES = frozenset(
    {"dashboard", "github", "github_push", "github_review_comment", "slack"}
)
MARUNDO_CHAT_RUN_SOURCES = frozenset({"review_chat"})
MARUNDO_SCHEDULER_RUN_SOURCES = frozenset({"schedule"})
MARUNDO_ANALYZER_RUN_SOURCES = frozenset({"review-style-bootstrap", "review-style-continual"})
MARUNDO_ALL_RUN_SOURCES = frozenset().union(
    MARUNDO_AGENT_RUN_SOURCES,
    MARUNDO_REVIEWER_RUN_SOURCES,
    MARUNDO_CHAT_RUN_SOURCES,
    MARUNDO_SCHEDULER_RUN_SOURCES,
    MARUNDO_ANALYZER_RUN_SOURCES,
)
_SOURCE_UNSET = object()

_AMBIENT_GITHUB_CREDENTIAL_ENV = (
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
)
_AMBIENT_GIT_CONFIG_PREFIXES = ("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")


class MarundoGitHubPolicyError(RuntimeError):
    """Raised when a Marundo run requests an unsupported GitHub capability."""


@dataclass(frozen=True)
class GitIdentity:
    name: str
    email: str


@dataclass(frozen=True)
class InstallationTokenScope:
    repository: str
    permissions: Mapping[str, str]


def app_write_mode_enabled() -> bool:
    """Whether Marundo's App-only write policy is active for this deployment."""
    value = os.environ.get("MARUNDO_GITHUB_WRITE_MODE", "").strip().lower()
    if value in {"", "upstream", "triggering-user"}:
        return False
    if value == "app":
        return True
    raise MarundoGitHubPolicyError(
        "MARUNDO_GITHUB_WRITE_MODE must be app, upstream, triggering-user, or unset"
    )


def assert_broker_key_custody(*, loaded_private_key: str | None = None) -> None:
    """Fail if App-only mode can sign installation tokens in this process.

    ``loaded_private_key`` closes the case where a module captured the secret at
    import time and the environment variable was removed afterwards.
    """
    environment_key = os.environ.get("GITHUB_APP_PRIVATE_KEY", "")
    if app_write_mode_enabled() and (
        environment_key.strip()
        or (isinstance(loaded_private_key, str) and loaded_private_key.strip())
    ):
        raise MarundoGitHubPolicyError(
            "GITHUB_APP_PRIVATE_KEY must be absent in Marundo App-only mode; "
            "the host broker is the sole App signer"
        )


def sealed_runtime_scope_available() -> bool:
    """Whether the credential service attested a sealed Marundo runtime scope.

    The credential service is not integrated yet, so production fails closed.
    Its eventual verifier replaces this seam; tests may inject a verifier into
    :func:`assert_marundo_runtime_ready` without adding an environment bypass.
    """
    return False


def assert_marundo_runtime_ready(
    *,
    source: object = _SOURCE_UNSET,
    allowed_sources: frozenset[str] | None = None,
    readiness_attestor: Callable[[], bool] | None = None,
) -> None:
    """Require the sealed cloud runtime before any App-mode graph can load."""
    if not app_write_mode_enabled():
        return
    if os.environ.get("SANDBOX_TYPE", "").strip().lower() != "langsmith":
        raise MarundoGitHubPolicyError("Marundo App-only mode requires SANDBOX_TYPE=langsmith")
    if source is not _SOURCE_UNSET:
        if source == "desktop":
            raise MarundoGitHubPolicyError("Marundo App-only mode cannot run from desktop")
        permitted_sources = MARUNDO_ALL_RUN_SOURCES if allowed_sources is None else allowed_sources
        if not isinstance(source, str) or source not in permitted_sources:
            raise MarundoGitHubPolicyError(
                "Marundo App-only mode requires an explicit allowlisted run source"
            )
    present = [name for name in _AMBIENT_GITHUB_CREDENTIAL_ENV if os.environ.get(name)]
    present.extend(
        name
        for name, value in os.environ.items()
        if value and name.startswith(_AMBIENT_GIT_CONFIG_PREFIXES)
    )
    if present:
        raise MarundoGitHubPolicyError(
            "Marundo App-only mode rejects ambient GitHub, Git, and SSH credentials"
        )
    attestor = readiness_attestor or sealed_runtime_scope_available
    try:
        ready = attestor()
    except Exception as exc:
        raise MarundoGitHubPolicyError(
            "Marundo sealed runtime readiness attestation failed"
        ) from exc
    if ready is not True:
        raise MarundoGitHubPolicyError(
            "Marundo App-only mode requires an attested sealed runtime scope"
        )


def effective_bot_identity(default_name: str, default_email: str) -> GitIdentity:
    """Return the configured agent commit identity without mutating global Git config."""
    if not app_write_mode_enabled():
        return GitIdentity(default_name, default_email)
    return GitIdentity(MARUNDO_BOT_NAME, MARUNDO_BOT_EMAIL)


def _configurable(config: Mapping[str, Any]) -> Mapping[str, Any]:
    configurable = config.get("configurable")
    if not isinstance(configurable, Mapping):
        raise MarundoGitHubPolicyError("Marundo GitHub policy requires configurable state")
    return configurable


def repository_full_name(config: Mapping[str, Any]) -> str:
    """Resolve and allowlist the one repository assigned to a run."""
    repo = _configurable(config).get("repo")
    if not isinstance(repo, Mapping):
        raise MarundoGitHubPolicyError("Marundo GitHub policy requires an assigned repository")
    owner = repo.get("owner")
    name = repo.get("name")
    if not isinstance(owner, str) or not isinstance(name, str):
        raise MarundoGitHubPolicyError("Marundo repository owner and name must be strings")
    full_name = f"{owner.strip()}/{name.strip()}"
    if full_name not in MARUNDO_ALLOWED_REPOSITORIES:
        raise MarundoGitHubPolicyError("repository is outside the Marundo agent allowlist")
    return full_name


def ensure_allowed_repository(owner: str, repo: str) -> str:
    full_name = f"{owner.strip()}/{repo.strip()}"
    if full_name not in MARUNDO_ALLOWED_REPOSITORIES:
        raise MarundoGitHubPolicyError("repository is outside the Marundo agent allowlist")
    return full_name


def ensure_managed_branch(branch: str) -> str:
    """Allow only broker-managed, non-main branch names."""
    normalized = branch.strip() if isinstance(branch, str) else ""
    if not normalized.startswith(("automation/", "codex/")):
        raise MarundoGitHubPolicyError("branch must use an automation/ or codex/ prefix")
    if not _MANAGED_BRANCH_RE.fullmatch(normalized):
        raise MarundoGitHubPolicyError("branch syntax is not allowed")
    if (
        ".." in normalized
        or "@{" in normalized
        or "//" in normalized
        or normalized.endswith(".lock")
        or any(part.startswith(".") or part.endswith(".") for part in normalized.split("/"))
    ):
        raise MarundoGitHubPolicyError("branch syntax is not allowed")
    return normalized


def run_role(config: Mapping[str, Any]) -> RunRole:
    """Return the orchestrator-assigned privilege role for this run."""
    raw = _configurable(config).get("marundo_role")
    if raw is None:
        raise MarundoGitHubPolicyError("Marundo App-only mode requires an explicit run role")
    if raw not in {"architect", "implementer", "reviewer"}:
        raise MarundoGitHubPolicyError("unsupported Marundo run role")
    return raw


def installation_token_scope(config: Mapping[str, Any]) -> InstallationTokenScope:
    """Return the narrow App token scope for the assigned run role.

    Workflow write is deliberately absent.  It exists only as the broker's
    separately elevated, root-peer operation and cannot be enabled through run
    configuration or model input.
    """
    full_name = repository_full_name(config)
    role = run_role(config)
    if role in {"architect", "reviewer"}:
        permissions = {
            "actions": "read",
            "checks": "read",
            "contents": "read",
            "pull_requests": "read",
        }
    else:
        permissions = {"contents": "read"}
    return InstallationTokenScope(
        repository=full_name,
        permissions=permissions,
    )


def read_token_scope(owner: str, repo: str) -> InstallationTokenScope:
    """Return the repository-scoped token used by read-only roles."""
    ensure_allowed_repository(owner, repo)
    return InstallationTokenScope(
        repository=f"{owner.strip()}/{repo.strip()}",
        permissions={
            "actions": "read",
            "checks": "read",
            "contents": "read",
            "pull_requests": "read",
        },
    )


def requested_by_label(identity: Any) -> str:
    """Render concise human provenance without making the human a Git author."""
    login = getattr(identity, "github_login", "")
    display_name = getattr(identity, "display_name", "")
    if isinstance(login, str) and login.strip():
        return f"@{login.strip()}"
    if isinstance(display_name, str) and display_name.strip():
        return display_name.strip()
    return "the triggering human"
