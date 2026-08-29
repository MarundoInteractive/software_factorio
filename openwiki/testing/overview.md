---
type: developer-guide
title: Testing Guide
description: Route Open SWE changes to the focused Python, dashboard, desktop, or browser test contract that observes them. This guide highlights dashboard-thread proxy and sandbox-state coverage, including capture/offload behavior.
tags: [testing, pytest, vitest, playwright, dashboard, sandbox, desktop, e2e]
verified:
  - by: openwiki/0.4.2
    at: 2026-08-29T08:12:22.616Z
sources:
  - id: openwiki-source-dc33a233b67bb1d08952543c
    resource: repo://agent/dashboard/thread_api.py
  - id: openwiki-source-dda55642ec835b46e8451674
    resource: repo://agent/utils/sandbox_state.py
  - id: openwiki-source-8037e2358a2c4f9b2c722a11
    resource: repo://AGENTS.md
  - id: openwiki-source-24f77a48f966a05631988d08
    resource: repo://desktop/package.json
  - id: openwiki-source-012f2c78e3b1446dfc35803f
    resource: repo://Makefile
  - id: openwiki-source-5b54a58d1b51cd490b0e7162
    resource: repo://package.json
  - id: openwiki-source-05ccef8d4cf1698187f20464
    resource: repo://pyproject.toml
  - id: openwiki-source-8ad5df7d840644498e09c75f
    resource: repo://tests/agent/test_dispatch.py
  - id: openwiki-source-fef236c0a2029fbda76955d6
    resource: repo://tests/agent/test_plan_mode.py
  - id: openwiki-source-f0a6e7dc03522b2682f88655
    resource: repo://tests/conftest.py
  - id: openwiki-source-654bec991273a9eb3ccdf2c1
    resource: repo://tests/dashboard/test_dashboard_thread_api.py
  - id: openwiki-source-069ae2b497200c26ef2dc134
    resource: repo://tests/e2e/fake_llm.py
  - id: openwiki-source-8317f526f4e30c2659c8614e
    resource: repo://tests/e2e/fakes.py
  - id: openwiki-source-c484c171a84d342028bf0794
    resource: repo://tests/e2e/global-setup.ts
  - id: openwiki-source-16e94b1dfd40df68fa54c87f
    resource: repo://tests/e2e/package.json
  - id: openwiki-source-28a3fe2bdb4cd54e328962f0
    resource: repo://tests/e2e/patches.py
  - id: openwiki-source-859f98720585f4648f0f7b2e
    resource: repo://tests/e2e/playwright.config.ts
  - id: openwiki-source-4b944ec14a3d793a6f771403
    resource: repo://tests/e2e/playwright.desktop.config.ts
  - id: openwiki-source-7ef60dc4372e1a33c7728fe6
    resource: repo://tests/e2e/README.md
  - id: openwiki-source-86954185ec7b6e72d7a5a7a7
    resource: repo://tests/e2e/tests/desktop.spec.ts
  - id: openwiki-source-4cedab06aadc98083b348ddb
    resource: repo://tests/e2e/tests/full_flow.spec.ts
  - id: openwiki-source-5dcf3683bb79c4aa3870e0ef
    resource: repo://tests/github/test_github_comment_prompts.py
  - id: openwiki-source-1f69d557379ba22b842a86ff
    resource: repo://tests/github/test_open_pull_request.py
  - id: openwiki-source-21b76dac7c922f46808bae74
    resource: repo://tests/middleware/test_check_message_queue.py
  - id: openwiki-source-d3d9e3e834bc42366300b0ec
    resource: repo://tests/reviewer/test_reviewer.py
  - id: openwiki-source-f05d7497d4c60c3b322628eb
    resource: repo://tests/sandbox/test_sandbox_state.py
  - id: openwiki-source-a9842c19fa28878dfa7fcd61
    resource: repo://tests/webhooks/test_completion_webhook.py
  - id: openwiki-source-440ae1e215cb02721dda855c
    resource: repo://turbo.json
  - id: openwiki-source-436f4179fe22abf615d2f7d0
    resource: repo://ui/package.json
generated: { by: "openwiki/0.4.2", at: "2026-08-29T08:12:22.616Z" }
---

# Testing Guide

Open SWE uses complementary test layers. Start with the narrowest test that observes the contract being changed, then add an end-to-end test only when real runtime wiring is part of that contract.

- **Python pytest** in `tests/` is the default behavioral suite for the agent, APIs, middleware, sandbox lifecycle, integrations, and tools.
- **Dashboard UI** tests in `ui/` run with Vitest and own React rendering and client-state behavior.
- **Desktop** tests in `desktop/` build the main bundle and use Node's test runner.
- **Playwright e2e** runs the real agent, webhook routes, dashboard or Electron client, local sandbox, and local git remote while replacing the model and remote SaaS HTTP boundaries with deterministic fakes.

Python contracts and e2e wiring are deliberately different evidence. A proxy authorization, configuration-normalization, reconnect, or output-boundary regression belongs in a focused pytest test even if a browser flow also reaches it.

## Route a change

```mermaid
flowchart TD
    Change["Code change"] --> Boundary{"Observed boundary"}
    Boundary -->|"Agent, API, webhook, middleware, sandbox, tool"| Py["Focused pytest module"]
    Boundary -->|"React rendering or client state"| Ui["ui Vitest"]
    Boundary -->|"Electron main process or local client"| Desktop["desktop Node tests"]
    Boundary -->|"Webhook, session, SSR, git, sandbox, or Electron wiring"| E2e["Playwright e2e"]
    Py --> Gates["Run applicable quality gates"]
    Ui --> Gates
    Desktop --> Gates
    E2e --> Gates
```

This diagram routes a change to the fastest suite that can observe its contract.

### Python owners and focused boundaries

`pytest` collects `tests/`. Choose the production owner rather than the symptom:

| Change area | Focused location |
|---|---|
| Agent factory, dispatch, prompts, plan mode, schedules, skills, usage | `tests/agent/` |
| OAuth/authentication, dashboard profiles/settings, thread API, terminal and environments | `tests/auth/` and `tests/dashboard/` |
| GitHub PRs, webhook/comment/CI handling, repository normalization, prompt composition | `tests/github/` |
| Model selection, fallbacks, and provider requests | `tests/models/` |
| Queued messages, dynamic tools, timeout/fallback, sanitization, and middleware ordering | `tests/middleware/` |
| Reviewer graph, findings, publishing, watches, review chat, and auto-review | `tests/reviewer/` |
| Sandbox state/reconnect, recovery, provider integration, proxy/gateway auth, and git identity | `tests/sandbox/` |
| Slack API/context/events/interactivity/code channels and replies | `tests/slack/` |
| Curated tools, HTTP safety, threads, schedules, sandbox URLs, MCP, and observability | `tests/tools/` |
| Completion and Linear webhooks | `tests/webhooks/` |
| Cross-cutting output offloading, titles, and response replay | top-level `tests/test_*.py` modules |

The Python tree is organized by subsystem (including `agent`, `analyzer`, `auth`, `dashboard`, `github`, `middleware`, `models`, `reviewer`, `sandbox`, `slack`, `tools`, `utils`, and `webhooks`). `tests/e2e/` is a separate TypeScript/Python Playwright harness, not a pytest target.

## Pytest environment and isolation

`testpaths = ["tests"]` and `asyncio_mode = "auto"`. Async tests and fixtures can therefore be written directly without a per-test asyncio marker. Install the Python development dependencies with `make install`, which runs `uv sync --extra dev` and provisions pytest, pytest-asyncio, Ruff, basedpyright, and Pygments.

`tests/conftest.py` provides suite-wide invariants that focused tests should retain:

- `fake_store` redirects `agent.store` to an in-memory `FakeStore`, but values still round-trip through the real store serialization and validation path. Seed this fixture instead of replacing storage behavior when persisted state matters.
- An autouse fixture clears the process-global TTL cache before and after every test, preventing cached team settings from leaking between cases.
- Another autouse fixture treats automatic review as enabled because no live Store supplies the dashboard opt-in list. A test of the opt-in gate must override `is_review_repo_enabled` with the restrictive behavior it is asserting.

### Dashboard thread proxy: contracts to preserve

`tests/dashboard/test_dashboard_thread_api.py` is the focused contract suite for the dashboard's thread API/proxy. Extend it when changing request shaping, run lifecycle metadata, proxy access, recovery, or thread presentation; use a UI test for client behavior and e2e for session/SSR/server wiring.

```mermaid
flowchart TD
    Client["Authenticated dashboard client"] --> Api["Dashboard thread API"]
    Api --> Readable{"Thread source is surfaced"}
    Readable -->|"No"| Missing["Return 404"]
    Readable -->|"Yes"| Command{"Operation"}
    Command -->|"Read"| LangGraph["Proxy or read LangGraph thread"]
    Command -->|"Post or run"| Postable{"Admin or automation restricted"}
    Postable -->|"Denied"| Forbidden["Return 403"]
    Postable -->|"Allowed"| Enrich["Normalize and enrich run command"]
    Enrich --> LangGraph
```

This diagram shows the source-surfacing and write-authorization gates around dashboard access to LangGraph threads.

The focused tests cover these observable behaviors:

- Model choice resolves request override before profile override before team default; deprecated choices fall back, and image input is rejected for a non-vision model. A run with images can select the vision fallback.
- `run.start` for a new dashboard thread stamps dashboard/origin/category/participant/repository metadata, turns a repository string into owner/name configuration, adds sender attribution and a preparation ID, and excludes dashboard-only creation hints from agent configuration. Client-supplied identity, source, and repository fields are allowlisted rather than trusted.
- A Slack-originated continuation receives an explicit web-handoff message, retains the actual sender identity, updates the Slack trace reply, records the run as pending, and begins TTFT observation. The observer records the first assistant text event.
- Summary and state contracts include PR/diff data, sandbox ID, plan/resolution status, and current run status. The `__creating__` sandbox sentinel is hidden and cannot be used for a terminal; Slack source links are exposed only for private repositories.
- The recovery-patch path requires an authorized dashboard thread and a sandbox, downloads a generated patch, rejects an empty patch, and enforces its size limit.
- Only surfaced sources are readable. Authenticated organization members can read surfaced threads, while writes to admin or automation threads require a configured admin; malformed proxy/history bodies and unsurfaced threads fail rather than reaching LangGraph.

### Sandbox state and capture/offload proxy

Changes to stable per-thread sandbox handles belong in `tests/sandbox/test_sandbox_state.py`, not only in provider-specific tests. `SandboxBackendProxy` is a `BaseSandbox` deliberately: FilesystemMiddleware recognizes that base type as capture-at-source capable. That preserves the path that caps command output inside the sandbox instead of pulling full stdout into the worker.

The state tests prove that the proxy delegates `aexecute_with_offload` to a capable live backend with its capture path, byte bounds, and timeout intact. A protocol-only backend remains usable: the proxy executes normally and returns `offloaded=False`. They also cover the per-thread cache and reconnect lifecycle: concurrent callers share one startup/reconnect, a registered reconnect wins over metadata fallback, caller cancellation does not cancel shared startup, a failed startup can be retried, and ordinary async operations wait for lazy readiness. Metadata lookup uses inline run metadata first and then the live LangGraph thread.

When changing output storage rather than the backend proxy, use `tests/test_tool_output_offloading.py`: it checks lossless JSONL chunking within line limits, writing to the current thread sandbox, and web-search behavior that returns an output path instead of exposing the full result. Its no-sandbox fallback is explicitly bounded.

### Plan-mode contracts

`tests/agent/test_plan_mode.py` covers the prompt, tool availability, dashboard handoff, and approval state transition together. It verifies that plan mode is explicit rather than inferred from task complexity, mutating tools are excluded while plan/read/file/execute tools remain available, dashboard `run.start` passes `plan_mode` only when enabled, and the summary reports it. It also verifies that entering mode sets graph state and that approval exits it while persisting the current configurable identity as approver. Route plan-mode changes here first.

## Commands and quality gates

### Python

```bash
make install
make test
make test TEST_FILE=tests/dashboard/test_dashboard_thread_api.py
uv run pytest -vvv tests/sandbox/test_sandbox_state.py::test_sandbox_proxy_delegates_offload_to_live_backend
make lint
make typecheck
```

`make test` (also `make tests`) runs `uv run pytest -vvv $(TEST_FILE)` and defaults `TEST_FILE` to `tests/`. The make recipe only invokes pytest when the path exists; a missing target prints a skip message. `make integration_tests` likewise only runs `tests/integration_tests/` if it exists, so it currently skips rather than representing a separate default integration suite.

Linting and typing are separate gates: `make lint` runs `ruff check` plus `ruff format --diff`, `make format` fixes both formatting and lint findings, and `make typecheck` runs basedpyright for `agent/` and `tests/`.

Prompt tests should assert a rendered/composed/precedence contract or what reaches the model, not duplicate static prompt text. `tests/github/test_github_comment_prompts.py` uses a capturing model for that purpose.

### Dashboard and desktop units

```bash
pnpm install --frozen-lockfile
pnpm --filter open-swe-dashboard run test
pnpm --dir desktop run test
pnpm test
```

The dashboard command is `vitest run`. The desktop `test` command builds the Electron main bundle then executes `node --test test/*.test.cjs`; its `check` script adds desktop type checking and a dashboard build. Root `pnpm test` delegates to Turbo's workspace `test` task. Prefer the package command while iterating.

## Playwright end-to-end harness

```bash
pnpm install --frozen-lockfile
pnpm run test:e2e:install
pnpm run test:e2e
pnpm run test:e2e:desktop
```

`test:e2e:install` runs `playwright install --with-deps chromium` and is needed before the first browser run. The browser configuration is serial (`workers: 1`), ignores `desktop.spec.ts`, runs against real `langgraph dev`, and has a 90-second test timeout. The desktop configuration selects only `desktop.spec.ts`, with 180-second test and 120-second expectation timeouts.

```mermaid
sequenceDiagram
    participant PW as Playwright
    participant Slack as Mock Slack UI
    participant App as Real web application
    participant Graph as Real LangGraph agent
    participant Sandbox as Local sandbox and git remote
    participant GitHub as Fake GitHub API and UI
    participant Dashboard as Real dashboard UI
    PW->>Slack: Send request in thread
    Slack->>App: Signed webhook
    App->>Graph: Dispatch run
    Graph->>Sandbox: Edit commit and push branch
    Graph->>GitHub: Create pull request
    Graph->>Slack: Reply with pull request link
    PW->>Dashboard: Open dashboard thread
    Dashboard->>App: Session authenticated API calls
```

This sequence shows the browser harness happy path across real application components and local substitutes for remote services.

The e2e harness executes the real Slack webhook, graph/deepagents loop, tools, middleware, prompts, local sandbox, git push, PR tool, and reply tool. The model is scripted in `fake_llm.py`; monkeypatches redirect external GitHub/Slack APIs, token/identity lookup, OAuth credential storage, and the snapshot service. In-memory Slack and PR stores plus a seeded local bare remote drive the mock UIs, making their assertions observations of real agent output.

The dashboard is not mocked. Global setup builds `ui/` with API bases directed at the harness, starts the app's Nitro server, and the harness serves it same-origin. Browser specs therefore exercise SSR, session gate/redirect/hydration, and `/dashboard/api/*` with a genuine signed session cookie. Set `E2E_FORCE_UI_BUILD=1` after UI or port changes to rebuild it.

The Electron spec launches the real app with isolated local state, injects a harness session cookie, sends a local-agent request through the shared fakes, and verifies both the local project change and fake-GitHub PR. It is the focused cross-boundary test for Electron, IPC/local execution, and desktop-to-agent wiring.

### E2E scope and diagnostics

The browser spec set also exercises dashboard and workspace views, SSR, dispatched-run events, environments, plan review, output iframe behavior, ownerless threads, sandbox IDs, thread tools, and Slack code-channel/debounce/deduplication/move-thread/untagged-reply/usage-footer behavior. Add e2e coverage when a change depends on those real boundaries; keep deterministic behavior in fakes instead of replacing the component under test.

Browser runs record trace and video locally and take screenshots on failure; CI records trace/video on the first retry. Artifacts appear under `test-results/` and `playwright-report/`:

```bash
pnpm exec playwright show-report
pnpm exec playwright show-trace test-results/<test>/trace.zip
```

The desktop configuration turns Playwright's automatic trace/video/screenshot settings off, while `desktop.spec.ts` explicitly records an Electron trace and key screenshots. Use `E2E_KEEP_TMP=1` only to retain temporary desktop state for diagnosis; use `SLOW_MO=700 pnpm exec playwright test --headed` for interactive browser debugging.

## Change checklist

1. Run the focused test owned by the changed observable contract.
2. For dashboard proxy changes, cover malformed input, source visibility, write authorization, normalized configuration, and metadata/run-state behavior as applicable.
3. For sandbox proxy changes, preserve capture/offload capability, fallback behavior, and shared reconnect semantics.
4. Run Python lint/type checks or the appropriate package check/type scripts.
5. Add or extend Playwright only for real webhook, session/SSR, local git/sandbox, external-boundary fake, or Electron wiring.
6. Inspect trace/report artifacts before widening timeouts or weakening an e2e assertion.

## Related pages

- [Agent graph](/openwiki/architecture/agent-graph.md)
- [Middleware stack](/openwiki/architecture/middleware-stack.md)
- [Sandbox lifecycle](/openwiki/architecture/sandbox-lifecycle.md)
- [Dashboard UI](/openwiki/integrations/dashboard-ui.md)
- [Sandbox providers](/openwiki/integrations/sandbox-providers.md)
- [Invocation workflow](/openwiki/workflows/invocation.md)
