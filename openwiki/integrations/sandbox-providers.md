---
type: integration reference
title: Sandbox Provider Integrations
description: Reference for selecting and operating Open SWE sandbox providers, with the LangSmith async execution deadline, HTTP fallback, safe retries, and GitHub-proxy boundary.
tags: [sandbox, integrations, providers, langsmith, configuration, extension-point]
verified:
  - by: openwiki/0.4.2
    at: 2026-08-29T08:12:22.616Z
sources:
  - id: openwiki-source-8d388b16e97aa84ceab02561
    resource: repo://agent/integrations/daytona.py
  - id: openwiki-source-ad627c0857d0b3912124ca47
    resource: repo://agent/integrations/e2b.py
  - id: openwiki-source-06c03a92563e32b1726c4a22
    resource: repo://agent/integrations/langsmith.py
  - id: openwiki-source-5f57f8e958e980f50a83f09b
    resource: repo://agent/integrations/local.py
  - id: openwiki-source-6872956f9c811b444d08fdf1
    resource: repo://agent/integrations/modal.py
  - id: openwiki-source-118c6d2c33cb4ec0c0731444
    resource: repo://agent/integrations/runloop.py
  - id: openwiki-source-856ade03ef31ac38e1347f7c
    resource: repo://agent/server.py
  - id: openwiki-source-874c1c524347231b14184f95
    resource: repo://agent/utils/sandbox_retry.py
  - id: openwiki-source-9393f5c0c83356ac7031b652
    resource: repo://agent/utils/sandbox.py
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-8010c6e64af5a375d8d3b70b
    resource: repo://docs/CUSTOMIZATION.md
generated: { by: "openwiki/0.4.2", at: "2026-08-29T08:12:22.616Z" }
---

# Sandbox Provider Integrations

Open SWE creates a sandbox backend for each agent working tree. The runtime selects a provider through `SANDBOX_TYPE`; all registered factories create a new backend or reconnect to one identified by `sandbox_id`. This page covers that selection boundary, provider-specific configuration, and the LangSmith execution and credential behavior. For binding and recovery of a sandbox to a thread, see [Sandbox lifecycle](../architecture/sandbox-lifecycle.md); for the complete configuration surface, see [Configuration](../operations/configuration.md).

## Selection and dispatch

`create_sandbox()` in `agent/utils/sandbox.py` is the async entrypoint. It defaults `SANDBOX_TYPE` to `langsmith`, lazily imports the registered `(module, function)` pair, and returns its backend. Lazy imports avoid loading SDK dependencies for providers that were not selected. An unrecognized selector raises `ValueError` and includes the supported names.

| `SANDBOX_TYPE` | Factory | Required credential | Key optional configuration |
|---|---|---|---|
| `langsmith` (default) | `create_langsmith_sandbox` | `SANDBOX_LANGSMITH_API_KEY`, `LANGSMITH_API_KEY`, or `LANGSMITH_API_KEY_PROD` | `SANDBOX_LANGSMITH_ENDPOINT`, `DEFAULT_SANDBOX_*`, `SANDBOX_CREATE_EXTRA_JSON` |
| `daytona` | `create_daytona_sandbox` | `DAYTONA_API_KEY` | `DAYTONA_SANDBOX_SNAPSHOT` |
| `modal` | `create_modal_sandbox` | Modal SDK-resolved credentials | `MODAL_APP_NAME` |
| `runloop` | `create_runloop_sandbox` | `RUNLOOP_API_KEY` | — |
| `e2b` | `create_e2b_sandbox` | `E2B_API_KEY` | `E2B_TEMPLATE` |
| `local` | `create_local_sandbox` | none | `LOCAL_SANDBOX_ROOT_DIR` |

```mermaid
flowchart TD
    Caller["caller"] --> Create["create_sandbox"]
    Create --> Select{"SANDBOX_TYPE"}
    Select -->|"langsmith"| LangSmith["await LangSmith factory with options"]
    Select -->|"modal"| Modal["await coroutine factory"]
    Select -->|"daytona e2b runloop local"| Thread["run synchronous factory in asyncio.to_thread"]
    Select -->|"unknown"| Failure["raise ValueError"]
    LangSmith --> Backend["sandbox backend"]
    Modal --> Backend
    Thread --> Backend
```
Provider selection and async dispatch in `create_sandbox()`.

The snapshot and resource arguments—`snapshot_id`, `mem_bytes`, `vcpus`, `fs_capacity_bytes`, and `create_params`—are stripped of `None` values and forwarded only on the LangSmith branch. Modal is awaited as a coroutine. Daytona, E2B, Runloop, and local factories run in `asyncio.to_thread`, keeping their synchronous SDK binding or filesystem work off the event loop.

At FastAPI startup, `validate_sandbox_startup_config()` validates the active LangSmith configuration. Other providers validate required credentials when their factory is first invoked. LangSmith startup validation warns rather than fails when no default snapshot is configured, because an admin setting may supply it later; it rejects malformed resource values, negative TTLs, and invalid `SANDBOX_CREATE_EXTRA_JSON`.

## Shared lifecycle boundaries

A factory conventionally accepts `sandbox_id`: an ID reconnects to existing state, while no ID creates a new sandbox. LangSmith maps an SDK `ResourceNotFoundError` during reconnect to `SandboxGoneError`. This is deliberately different from an unreachable sandbox: a deleted sandbox has lost the working tree, so callers should recreate it.

`SandboxProvider` has no delete operation. The sandbox is the agent's working-tree copy, and thread metadata can fail open to no sandbox; deleting from that uncertain state could destroy a live box. LangSmith reclamation instead uses create-time idle TTL and delete-after-stop controls.

## LangSmith provider

### Provisioning and configuration

LangSmith sandbox operations resolve credentials in this order: `SANDBOX_LANGSMITH_API_KEY`, then `LANGSMITH_API_KEY`, then `LANGSMITH_API_KEY_PROD`. The endpoint similarly prefers `SANDBOX_LANGSMITH_ENDPOINT`, then `LANGSMITH_ENDPOINT`, otherwise `https://api.smith.langchain.com`; the SDK endpoint is normalized to end in `/v2/sandboxes`. This separation permits sandbox operations to use a different workspace from tracing.

For a new sandbox, `create_langsmith_sandbox()` resolves a snapshot from the call argument or `DEFAULT_SANDBOX_SNAPSHOT_ID`, then delegates to `LangSmithProvider.get_or_create()`. Defaults are 128 GiB filesystem capacity, 4 vCPUs, 16 GiB memory, a two-hour idle TTL, and a 30-day delete-after-stop interval; the corresponding `DEFAULT_SANDBOX_*` variables override them. Supplying either CPU or memory per call passes both values through as supplied rather than mixing one override with the other default. Creation without a snapshot raises `ValueError`.

Creation retries at most three times with fixed 1-then-3-second delays for selected retryable status codes and transient SDK error classes. `SANDBOX_CREATE_EXTRA_JSON` must be a JSON object. Its fields are merged with `create_params`, with per-call values winning, and injected only into the SDK's `POST /boxes` payload to support fields the SDK does not expose directly.

Provisioning uses `AsyncSandboxClient`; an `AsyncSandbox` is converted with `to_sync()` before it is wrapped in `TimeoutLangSmithSandbox`. The wrapper is **async-only for commands**: calling `execute()` raises `NotImplementedError`; consumers must call `aexecute()`.

### Command execution: deadline, fallback, and retry

The LangSmith SDK normally uses a WebSocket stream. `TimeoutLangSmithSandbox.aexecute()` starts a non-blocking command with `wait=False`, then waits for its result for the requested command timeout plus `SANDBOX_EXECUTE_CLIENT_GRACE_SECONDS` (default 30 seconds). This client-side backstop prevents an agent run from hanging forever if a live dataplane stream emits neither an exit nor an error frame.

```mermaid
flowchart TD
    Start["aexecute command"] --> Retry["bounded transient retry wrapper"]
    Retry --> Run["run with wait false"]
    Run -->|"connection setup failure"| Http["base aexecute HTTP fallback"]
    Run -->|"handle returned"| Wait["wait for result until deadline"]
    Wait -->|"result"| Response["combine stdout and stderr"]
    Wait -->|"server timeout"| ServerTimeout["return exit code 124"]
    Wait -->|"client deadline"| Kill["best effort handle kill"]
    Kill --> ClientTimeout["return exit code 124"]
    Wait -->|"stream failure"| Http
```
LangSmith command behavior after the async wrapper starts a command.

A client-deadline expiry performs a best-effort `handle.kill()` and reports exit code `124`; a server-side `CommandTimeoutError` also reports `124`, without killing again. WebSocket setup failures, mid-stream connection failures, server reloads, not-ready failures, and selected local errors fall back to the base `aexecute()` path, whose HTTP fallback has its own request deadline.

The outer retry is intentionally narrower: it retries only `SandboxRetryableConnectionError`, up to four attempts with exponential backoff and jitter. The SDK identifies that error as a gateway rejection during WebSocket upgrade, before the execute frame was sent; retrying cannot double-run the command. Terminal command and sandbox errors are not retried.

### GitHub proxy is a LangSmith-only server workflow

For the normal new-sandbox workflow, `agent/server.py` creates the backend through `create_sandbox()` and then, **only when `SANDBOX_TYPE == "langsmith"`**, obtains a GitHub App installation token and calls `_configure_github_proxy()`. The LangSmith factory also supports an optional direct `github_token` for a newly created sandbox, but reconnects never perform this setup.

The proxy configuration adds Basic authorization for `github.com` and `*.github.com` git traffic and Bearer authorization for `api.github.com`. It sets a placeholder `GH_TOKEN` because `gh` requires an environment token while the proxy injects the real credential on the wire. This keeps the installation token out of sandbox files. Custom persisted proxy rules are preserved and optional Stagehand model rules can be appended.

If the proxy update receives the designated not-ready HTTP response, Open SWE starts the sandbox best-effort and retries the update. Other proxy-update transport or retryable HTTP failures get bounded retries; the final HTTP error is enriched with a bounded response body when available.

Do not generalize this behavior to other providers: Daytona, Modal, Runloop, E2B, and local do not receive a GitHub proxy token from this workflow and do not have LangSmith proxy rules installed. Their image, provider setup, or host environment owns any GitHub credential handling.

## Other providers

- **Daytona:** requires `DAYTONA_API_KEY`; reconnects by ID or creates from `DAYTONA_SANDBOX_SNAPSHOT`, whose default is `daytonaio/sandbox:0.6.0` and which cannot be empty.
- **Modal:** asynchronously reattaches with `modal.Sandbox.from_id.aio()` or looks up `MODAL_APP_NAME` (default `open-swe`) and creates a sandbox in that app.
- **Runloop:** requires `RUNLOOP_API_KEY`; retrieves a devbox by ID or creates one.
- **E2B:** requires `E2B_API_KEY`; connects by ID or creates a sandbox, optionally from non-empty `E2B_TEMPLATE`, with a one-hour timeout.
- **Local:** is development-only and has no isolation. It ignores `sandbox_id`, executes on the host under `LOCAL_SANDBOX_ROOT_DIR` (default current directory), removes listed provider/model credentials from its inherited environment, and directs global Git configuration to `.gitconfig-sandbox`. That file includes the host config when it exists, preserving credential helpers and aliases without allowing bot identity writes to overwrite the developer's `~/.gitconfig`.

## Extending and verifying providers

To add a provider, create `agent/integrations/<name>.py` with `create_<name>_sandbox(sandbox_id=None)` returning a `SandboxBackendProtocol`, then register its module and factory name in `SANDBOX_FACTORIES`. The factory may be synchronous or async; selector dispatch detects coroutine factories. A custom backend can extend `deepagents.backends.sandbox.BaseSandbox`, which derives file operations from `execute()`, leaving shell execution and an `id` property to implement.

Focused tests protect the high-risk LangSmith boundaries: `tests/sandbox/test_langsmith_sandbox_timeout.py` exercises async-only execution, kill-on-client-timeout, stream fallback, and safe retry; `test_sandbox_retry.py` checks retry eligibility and bounds; `test_langsmith_sandbox_config.py` checks configuration, payload injection, creation retry, and missing-sandbox semantics. Provider and proxy coverage lives alongside them in `tests/sandbox/`.
