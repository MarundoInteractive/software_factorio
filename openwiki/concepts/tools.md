---
type: concept
title: Agent Tools (Curated Toolset)
description: Curated tool surfaces are assembled per agent graph and run context, with deferred integrations, admin-only automation management, and plan-mode safety gates.
tags: [tools, agent, automation, administration, integrations, plan-mode, authorization]
verified:
  - by: openwiki/0.4.2
    at: 2026-08-29T08:12:22.616Z
sources:
  - id: openwiki-source-63ebc853556c1b852ed80aff
    resource: repo://agent/analyzer.py
  - id: openwiki-source-921ec88ab63280d28b3dddb5
    resource: repo://agent/chat.py
  - id: openwiki-source-9103280889fa6c4d9c5bb0df
    resource: repo://agent/middleware/dynamic_tools.py
  - id: openwiki-source-f26d060fb4408e89b50964a5
    resource: repo://agent/middleware/plan_mode.py
  - id: openwiki-source-276ab38291eb5741b4c2141c
    resource: repo://agent/reviewer.py
  - id: openwiki-source-856ade03ef31ac38e1347f7c
    resource: repo://agent/server.py
  - id: openwiki-source-a46a7cd7d143369055b05580
    resource: repo://agent/tools/__init__.py
  - id: openwiki-source-9bef6ead94fcf55bf6db8787
    resource: repo://agent/tools/admin_gate.py
  - id: openwiki-source-74fafd9666607114e1ad0431
    resource: repo://agent/tools/automations.py
  - id: openwiki-source-f04e398bd4e627fb9faff701
    resource: repo://agent/tools/threads.py
  - id: openwiki-source-fef236c0a2029fbda76955d6
    resource: repo://tests/agent/test_plan_mode.py
  - id: openwiki-source-e6c824fa5af8dd3cab8891f9
    resource: repo://tests/tools/test_automations.py
  - id: openwiki-source-3b6e8359d52d6e7ed5a50ef0
    resource: repo://tests/tools/test_background_execute.py
  - id: openwiki-source-66160b6a3ab0caa3aa64bf3e
    resource: repo://tests/tools/test_http_security.py
  - id: openwiki-source-749071bb736ba933e244501a
    resource: repo://tests/tools/test_manage_baby_sit.py
  - id: openwiki-source-7416596e0d9fc9b802355ff6
    resource: repo://tests/tools/test_schedule_thread_wakeup.py
  - id: openwiki-source-432efb2a605cb424bc404a25
    resource: repo://tests/tools/test_threads.py
generated: { by: "openwiki/0.4.2", at: "2026-08-29T08:12:22.616Z" }
---

# Agent Tools (Curated Toolset)

Open SWE keeps a deliberately curated first-class tool surface. The sandbox supplies ordinary repository work: use `gh` for GitHub operations and shell search rather than adding a specialized tool for each operation. Curated tools are appropriate when an operation needs application state, dashboard parity, an external integration boundary, or authorization and safety logic that sandbox access cannot supply.

## Composition is graph-specific

`agent/tools/` is a flat collection of tool modules, but importing `agent.tools` does **not** make every export available to every agent. Its lazy facade maps public names to modules, imports and caches an export only when accessed, and prevents an imported same-named submodule from shadowing that public export. One module may provide several public tools, including both background-execution aliases, the environment operations, and the workspace-automation operations.

Each graph factory explicitly passes its curated selection to `create_deep_agent`. Deep Agents then contributes built-ins such as `read_file`, `write_file`, `edit_file`, `delete`, `ls`, `glob`, `grep`, `execute`, and `task`; their reserved names must not be duplicated by curated or dynamic tools. On the main graph, `grep` is hidden by default; stop-summary mode additionally hides `delete`, `edit_file`, `execute`, `task`, and `write_file`.

```mermaid
flowchart TD
    Factory["get_agent factory"] --> Static["static curated tools"]
    Factory --> Builtins["Deep Agents built-ins"]
    Factory --> General["general-purpose subagent"]
    Factory --> Browser["browser subagent when browser tools exist"]
    Static --> Main["main coding graph"]
    Builtins --> Main
    General --> Task["task delegation"]
    Browser --> Task
    Dynamic["deferred integration groups"] --> Loader["load_integration_tools"]
    Loader --> Main
    Admin["verified admin thread"] --> Static
    Context["local stop-summary Slack context"] --> Static
```

This depicts the main graph's assembly: package exports are candidates, whereas factory wiring and middleware determine the tools a model can actually call.

## Main coding graph

`agent.server:get_agent` begins with web tools; plan lifecycle and user-configuration tools; background execution; Linear; thread, baby-sit, notification, PR, sandbox, scheduling, and Slack tools. Optional sandbox-download support adds `output_iframe`, `create_sandbox_file_download_url`, and `create_sandbox_service_url`.

Run context then takes precedence over that normal list:

- `local_run` has only `http_request`, `fetch_url`, and `web_search`.
- `stop_summary` has only `slack_read_thread_messages` and `slack_thread_reply` before the Slack-enabled check; disabling Slack can therefore leave it with no Slack tools.
- A verified admin thread adds `ADMIN_TOOLS`: `sandbox_reset`; all environment operations; organization-skill save/delete; and workspace automation list/create/update/trigger/delete.
- Slack tools are removed when Slack is not enabled.

Admin-thread wiring is only the first gate. `_admin_thread` rechecks the current actor against configured admins, and the admin tool implementations recheck that identity again. The automation tools derive the GitHub login and optional email from trusted run configuration, return structured errors rather than raising expected authorization/validation failures, and delegate schedule persistence and test triggering to `dashboard.schedules`. Creation accepts a five-field UTC cron expression, optional repository/model/effort/Slack destination, and an `admin_thread` flag; updates preserve omitted fields and require a separate clear flag for a repository or Slack destination. Deletion is described as requiring user confirmation, so callers should obtain confirmation before invoking it.

### Parent and subagent boundary

The main graph creates a general-purpose subagent with the static selection except `background_execute` and `background_task`. It also removes parent-context-dependent tools: all `slack_` tools, `list_threads`, `get_thread`, `manage_thread`, `manage_code_channel`, `notify_automation_channel`, and `read_user_settings`. Parent middleware does not wrap separately compiled subagent graphs; this boundary prevents a delegate from acting on the parent's source/channel context. A browser subagent is created only when browser tools were loaded.

## Deferred integration tools

Outside local and stop-summary runs, the main graph forms groups for Observability, Currents, and Notion; when configured, Corridor contributes an allowlisted catalog whose MCP loader is deferred. `DynamicToolMiddleware` initially exposes only `load_integration_tools` and the catalog. The model requests exact names (group-prefixed aliases are also normalized), then uses the resolved tools on a later model turn.

The middleware rejects duplicate or reserved names at construction. It builds each group at most once under a per-group lock, caches its resolution, and records successfully requested names in `loaded_integration_tools` state for the run. Load failures or missing tools become error tool messages that instruct the agent to continue without them; direct calls before loading also return a tool error. This avoids an MCP handshake or credential round trip on the initial model-call path.

## Other graph surfaces

| Graph | Curated surface and boundary |
| --- | --- |
| Main | Contextual static tools, Deep Agents built-ins, optional browser delegation, and deferred integration groups described above. |
| Reviewer | `fetch_review_diff`; finding lifecycle tools `add_finding`, `update_finding`, `list_findings`, `publish_review`, `resolve_finding_thread`, and `reply_to_finding_thread`; plus `web_search`, `fetch_url`, and `http_request`. `open_pull_request` is not wired here. |
| Analyzer | Only `save_review_style_prompt` and `read_finding_outcomes`, for maintaining a per-repository review-style prompt. |
| PR chat | `read_repo_file`, `search_repo_code`, `list_review_findings`, `web_search`, and `fetch_url`. It has no sandbox backend; middleware excludes mutating shell/file built-ins, while its delegated subagent is restricted to read-oriented built-ins. |

The review-chat proxy seeds private PR context as virtual `/pr/overview.md`, `/pr/diff.patch`, and `/pr/findings.md` files, and verifies each supplied chat thread belongs to the requesting login and the same repository/PR. `PrepareChatRunMiddleware` obtains an installation token as `chat_github_token`; `read_repo_file` and `search_repo_code` use it against GitHub Contents and code-search APIs. Code search is default-branch indexed, so it is useful to locate symbols but not to search an arbitrary PR ref.

## Important operational behaviors

- **Thread tools:** `list_threads`, `get_thread`, and `manage_thread` derive the actor from trusted configuration (with current state identity taking precedence), enforce allowed-organization membership, and retain dashboard owner/participant/admin authorization. Cross-user listing and `admin_cancel` require an admin; thread deletion requires `confirm=true`.
- **HTTP and background work:** `http_request` uses URL-safe redirect handling and offloads oversized serialized responses to the sandbox instead of inlining them; it directs GitHub API work to `gh`. `background_execute`/`background_task` run non-blocking sandbox commands with four active tasks, 1 MiB output, timeout limits, and task state beneath `TASK_ROOT`.
- **PR and review artifacts:** `open_pull_request` prefers the triggering user's OAuth token for dashboard, Slack, and Linear work, falls back to the GitHub App token, and returns an existing branch PR rather than duplicating it. `fetch_review_diff` writes the review range to the reviewer sandbox and returns bounded metadata so the agent reads the artifact locally.
- **Wakeups and CI watching:** `schedule_thread_wakeup` schedules bounded future LangGraph invocations and caps consecutive system wakeups. `manage_baby_sit` validates repository, executable thread, open PR/head, GitHub authentication, and App installation before starting a watch.

## Plan mode is a stateful tool gate

`enter_plan_mode` attempts to persist planning status and returns a LangGraph `Command` that sets `plan_mode=True`. `approve_plan` verifies active mode and rejects shared content, persists approval and approver identity, then returns a command setting it false. `PlanModeMiddleware` is installed for every main-agent run. It resets state to that run's configured initial value before execution, recomputes tool availability for every model call, and therefore also gates the next turn after a mid-run `enter_plan_mode` call.

`PLAN_MODE_EXCLUDED_TOOLS` removes `task`, background execution, `create_sandbox_service_url`, `http_request`, baby-sit, thread mutation, PR actions, sandbox reset/recreation, user-skill mutation, Slack moves/new threads, mutating Linear actions, environment mutations, and all workspace-automation mutations. `list_automations` is not excluded, so an admin can inspect configuration while planning. Read-only thread lookups, `approve_plan`, and built-ins including `read_file`, `write_file`, `edit_file`, and `execute` remain available.

This is deliberately not a complete technical no-write sandbox: prompt guidance confines filesystem edits to plan artifacts outside cloned repositories and prohibits mutating shell commands. `task` is excluded specifically because its separately compiled subagent would otherwise not inherit the parent plan-mode gate. Safe changes to plan mode must preserve both its exclusion list and the prompt-level discipline.

## Extending and testing the surface

For a new curated tool, add an async implementation under `agent/tools/`, add the lazy-export mapping and type-checking import in `agent/tools/__init__.py`, and wire it into the intended graph factory. Then decide whether it is conditional, parent-only, admin-only, plan-mode-excluded, or dynamically loaded, and avoid Deep Agent or existing dynamic names. Do not assume `get_agent` is the correct target: reviewer, analyzer, and chat intentionally have narrower surfaces.

Focused tests cover the critical boundaries: `tests/agent/test_plan_mode.py` checks exclusions and transitions; `tests/tools/test_automations.py` checks trusted admin identity and per-call admin rechecks; other `tests/tools` modules cover HTTP redirect safety, background limits, thread authorization, wakeup budgets, baby-sit validation, and integration loaders.

## Related pages

- [Agent graph](../architecture/agent-graph.md) — graph factories and runtime assembly.
- [Middleware stack](../architecture/middleware-stack.md) — enforcement order and graph middleware.
- [Authorization and security](auth-and-security.md) — identity and organization boundaries.
- [Observability and MCP](../integrations/observability-and-mcp.md) — optional integration configuration.
- [Scheduling and baby-sit](../workflows/scheduling-and-baby-sit.md) — wakeups, watches, and scheduled work.
