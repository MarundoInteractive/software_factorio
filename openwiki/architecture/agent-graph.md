---
type: architecture
title: Agent Graph & get_agent Factory
description: Per-run assembly of the Open SWE main-agent graph. Covers the execution gate, thread-scoped models and sandbox, state-aware plan-mode tools, subagent isolation, and middleware ordering contracts.
tags: [agent-graph, get-agent, deep-agents, langgraph, middleware, subagents, sandbox, tools]
verified:
  - by: openwiki/0.4.2
    at: 2026-08-29T08:12:22.616Z
sources:
  - id: openwiki-source-f26d060fb4408e89b50964a5
    resource: repo://agent/middleware/plan_mode.py
  - id: openwiki-source-856ade03ef31ac38e1347f7c
    resource: repo://agent/server.py
  - id: openwiki-source-fef236c0a2029fbda76955d6
    resource: repo://tests/agent/test_plan_mode.py
generated: { by: "openwiki/0.4.2", at: "2026-08-29T08:12:22.616Z" }
---

# Agent Graph & get_agent Factory

`get_agent(config)` in `agent/server.py` is the main coding agent's per-run composition boundary. It resolves the run's sender and thread settings, starts a thread-bound sandbox proxy, builds models, filesystem routes, tool surfaces and subagents, then hands them to `create_deep_agent`. Safe customizations belong here, but must preserve the execution gate and wrapping boundaries described below.

## Entrypoint and execution gate

`langgraph.json` registers `agent.graphs.agent:traced_agent` as the `agent` graph. `agent/graphs/agent.py` only re-exports the server entrypoints. `traced_agent` comes from `traced_graph_factory(get_agent, AGENT_TRACING_PROJECT)`: it awaits graph construction and yields the graph under LangSmith project `open-swe-agent`.

```mermaid
sequenceDiagram
    participant Runtime as LangGraph runtime
    participant Entry as traced_agent
    participant Factory as get_agent
    participant Sandbox as Sandbox backend
    participant Deep as create_deep_agent

    Runtime->>Entry: invoke with RunnableConfig
    Entry->>Factory: await factory config
    Factory->>Factory: check thread and execution flag
    alt executable thread run
        Factory->>Sandbox: start cached proxy
        Factory->>Factory: resolve settings and graph surface
        Factory->>Deep: assemble full graph
    else non-execution load or no thread
        Factory->>Deep: assemble bare graph
    end
    Deep-->>Factory: configured graph
    Factory-->>Entry: graph
    Entry-->>Runtime: yield under tracing context
```
This sequence shows the cheap graph-load path versus the resource-owning execution path.

The factory always sets `config["recursion_limit"]` to `DEFAULT_RECURSION_LIMIT` (9,999), LangGraph's superstep budget. Full assembly requires both `configurable.thread_id` and a true `configurable.__is_for_execution__`, as read by `graph_loaded_for_execution`. Without either, it returns `create_deep_agent(system_prompt="", tools=[])` with no supplied sandbox or middleware. This prevents graph discovery and schema-oriented loads from provisioning run resources.

## Per-thread assembly

```mermaid
flowchart TD
    Input["RunnableConfig"] --> Gate{"thread id and execution flag"}
    Gate -- no --> Bare["Bare create_deep_agent"]
    Gate -- yes --> Identity["Resolve sender GitHub login"]
    Identity --> Backend["Start cached sandbox proxy"]
    Backend --> Settings["Load thread settings and defaults"]
    Settings --> Models["Resolve main subagent and title models"]
    Models --> Surface["Build tools skills and subagents"]
    Surface --> Stack["Order main middleware"]
    Stack --> Full["create_deep_agent with composite backend"]
```
This flow separates frozen thread choices from per-run identity and execution resources.

### Identity, sandbox, and model ownership

`profile_login` is the GitHub login of the person who initiated this run, resolved from the configuration or triggering identity. It controls authorization and credentialed integrations. The thread, by contrast, owns the frozen model and repository-instruction settings: a later sender does not silently replace them.

The factory obtains a cached `SandboxBackendProxy` for the thread and starts it. Its reconnect callback builds a `LocalShellBackend` for desktop, otherwise calls `ensure_sandbox_for_thread` with the environment slug. The latter reuses a healthy cached or recorded sandbox, creates one when absent, and does **not** replace an unreachable existing sandbox by default, protecting uncommitted state. The graph therefore holds a reconnectable thread-bound proxy, rather than owning a one-shot sandbox instance.

Model and effort selection cascades from team defaults to dashboard profile overrides, then stored thread settings, then a valid explicit `agent_model_id`/`agent_effort`. The explicit per-run pair is the only input that may move a thread off stored settings. Resolved main and subagent settings, including repository instructions, are persisted on non-desktop runs before Fable gating; deployment-wide Fable eligibility is consequently evaluated each run. Main, subagent, and title models use provider-specific arguments. `_make_model_or_defer` returns a deferred error model when construction fails, allowing the factory to return a graph and surfacing provider setup errors at call time.

A fallback middleware is created only if a configured or derived fallback id differs from the primary model. Its position outside the innermost call-timeout wrapper permits a timed-out primary call to escalate.

## Prompt setup and run state

The factory passes `system_prompt=""` to `create_deep_agent`. `PrepareAgentRunMiddleware` performs run-dependent setup in its before-agent hook; its `_prepare` calls `construct_system_prompt`, which fills `SYSTEM_PROMPT_TEMPLATE` with thread/run context and appends the shared Open SWE base.

The rendered value is stored in state as `rendered_system_prompt`. On every model request, `BasePrepareRunMiddleware.awrap_model_call` prepends it to an existing system message and applies `wrap_system_prompt`. Setup is checkpointed using a fingerprint of middleware class, latest message, and configuration. `run_prepared_for` skips completed setup on a resumed attempt of the same invocation, but `_prepare` must remain idempotent: work can run again if the attempt fails before the checkpoint. A changed message or relevant configuration produces fresh context.

The prompt directs the agent to call a tool on every turn. No component invents a missing call, so a model turn without a tool call is the normal stop condition.

## Filesystem, skills, and tools

The backend passed to the deep agent is a `CompositeBackend` with the sandbox proxy as its default. Read-only routes overlay bundled skills from a virtual `FilesystemBackend`, hosted organization and sender-specific user skills from namespaced `StoreBackend` instances, and desktop user skills from a `StateBackend`. The resulting ordered `skill_sources` list is shared by the parent and general-purpose subagent.

On desktop, `/large_tool_results/` and `/conversation_history/` route to virtual filesystem directories outside the local project. This keeps deep-agent tool-result eviction and history offloading out of the repository and away from `git add -A`. Providing a backend also lets `create_deep_agent` auto-wire its filesystem and summarization behavior.

`static_tools` is a curated parent surface. It is conditionally adjusted for Slack source context, admin-thread capabilities, sandbox-download support, desktop, and stop-summary mode; desktop retains only web request/search operations, while stop summaries use only Slack read/reply tools. Browser tools load only for non-desktop, non-stop-summary runs. Observability, Currents, Notion, and Corridor are lazy `DynamicToolMiddleware` groups, so their MCP or credential handshake waits until the agent requests that group. Reserved static and built-in names prevent dynamic collisions. `ExcludeToolsMiddleware` removes permanently excluded tools, using `DEEP_AGENT_EXCLUDED_TOOLS` normally and the broader stop-summary set in stop-summary mode.

## State-aware plan-mode boundary

`PlanModeMiddleware` is installed unconditionally on every full graph. Its `before_agent` hook resets the tracked `plan_mode` state channel to the current run's `initial` value, which is true only when `configurable.plan_mode is True`. This prevents a prior run's state from silently forcing a later implementation run back into plan mode. The tool `enter_plan_mode` can set `plan_mode` to true during the current run; `approve_plan` sets it false. Because the middleware recomputes the tool list for every model request from request state, the next model turn after either transition receives the correct surface.

```mermaid
stateDiagram-v2
    [*] --> Initial: before agent
    Initial --> Implementing: initial false
    Initial --> Planning: initial true
    Implementing --> Planning: enter_plan_mode command
    Planning --> Implementing: approve_plan command
    Planning: excluded tools removed per model call
    Implementing: full allowed tool surface
```
This state model distinguishes a run's configured starting mode from transitions made by plan tools during that run.

When active, plan mode excludes `task`, background execution, PR and sandbox mutation, external mutating HTTP, selected skill/thread/Slack/Linear mutations, and environment/automation management. Excluding `task` matters: subagents compile separately and do not inherit the parent's plan filter, so delegation would bypass the boundary. `save_plan` and `approve_plan` remain available. Filesystem editing and `execute` are also intentionally not removed so the agent can develop the plan under `/workspace/plans/`; their read-only discipline is prompt-enforced rather than mechanically enforced. Do not describe plan mode as a universal write barrier.

## Subagents and isolation

The general-purpose subagent is always supplied. `_general_purpose_subagent` retains Deep Agents' name and task-mechanics prompt, prefixes the Open SWE shared base, shares ordered skill routes, and removes background execution and parent-context-sensitive Slack, thread, notification, and user-settings tools. It can receive the same lazy dynamic integrations. A browser subagent is appended only when browser tools were loaded.

Subagents compile into separate graphs; parent middleware does not wrap their model calls. Every subagent therefore receives `SanitizeOpenAIResponsesMiddleware` and `ModelCallTimeoutMiddleware` itself. The general-purpose subagent additionally receives dynamic tools when available and `ExcludeToolsMiddleware`. Parent-only guards and especially the parent plan-mode filter must not be assumed to protect delegated execution.

## Main middleware ordering contract

The factory passes middleware **outermost to innermost** in this effective order:

1. `PrepareAgentRunMiddleware`, then optional `DynamicToolMiddleware`.
2. Tool-input sanitization, `ModelCallLimitMiddleware(run_limit=5000, exit_behavior="end")`, tool-error conversion, exclusion, subdirectory reads, and `task` retry (at most two retries).
3. PR-creation guard except on desktop, workflow-push guard, GitHub-proxy refresh, and message-queue checking except for stop summaries.
4. Timeout wrap-up and step-limit notification, optional fallback, then state-aware plan-mode filtering.
5. Fireworks/OpenAI/thinking-block sanitizers, stable tool-result order, and innermost `ModelCallTimeoutMiddleware`.

The innermost timeout measures the provider call and propagates outward to fallback. The separate 5,000-call limit ends the run at its ceiling. Tool errors become tool messages; the explicit retry policy handles retryable `task` failures. The factory does not add a custom orphaned-tool-call repair middleware because `create_deep_agent` supplies `PatchToolCallsMiddleware`.

## Safe changes and focused tests

Use `get_agent` to replace the sandbox provider, model policy, parent tool surface, subagent definitions, or middleware. Preserve the execution gate, the thread-versus-sender ownership split, and order: moving middleware changes what it wraps, while adding a parent-only guard leaves compiled subagents unprotected.

Focused regression coverage includes:

- `tests/agent/test_agent_assembly_context.py`: backend and skills, desktop artifact routes, parent-only tools, conditionally available tools, and middleware composition/order.
- `tests/agent/test_plan_mode.py`: initial prompt behavior, explicit entry guidance, plan exclusions, `enter_plan_mode` state updates, and `approve_plan` resetting state and persisted plan status.
- `tests/middleware/test_prepare_run_middleware.py`: preparation fingerprints and system-prompt wrapping.
- `tests/agent/test_factory_tool_loading.py`: concurrent hosted integration loading.

See [Middleware Stack](middleware-stack.md) for component semantics, [Sandbox Lifecycle](sandbox-lifecycle.md) for provisioning, [Models & Profiles](../concepts/models-profiles-instructions.md) for model policy, [Tools](../concepts/tools.md) for tool contracts, and [Context Engineering](../workflows/context-engineering.md) for injected context.
