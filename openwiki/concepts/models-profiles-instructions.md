---
type: concept
title: Models, Profiles, Team Defaults & Instructions
description: How the agent validates and resolves model and reasoning-effort choices, snapshots them on threads, discovers context windows, and constructs provider-specific chat models. It also describes team and profile settings and the layered scopes of repository and user instructions.
tags: [models, reasoning-effort, profiles, team-defaults, instructions, model-selection, gateway, fable]
sources:
  - id: openwiki-source-09b129ff728dd4990ea2f25e
    resource: repo://agent/dashboard/agent_instructions.py
  - id: openwiki-source-bd55a0c7231ffb3eb9e8ded0
    resource: repo://agent/dashboard/agent_overrides.py
  - id: openwiki-source-abba304194f5a40187cffde3
    resource: repo://agent/dashboard/options.py
  - id: openwiki-source-d9f679c15adbf4b3f612d406
    resource: repo://agent/dashboard/profiles.py
  - id: openwiki-source-23002b87792ed6949edb723b
    resource: repo://agent/dashboard/team_settings.py
  - id: openwiki-source-dc33a233b67bb1d08952543c
    resource: repo://agent/dashboard/thread_api.py
  - id: openwiki-source-9bf84d0c3d7e3b3001405497
    resource: repo://agent/dashboard/user_instructions.py
  - id: openwiki-source-10938886c8b24d0cdc72ad9e
    resource: repo://agent/prompt.py
  - id: openwiki-source-856ade03ef31ac38e1347f7c
    resource: repo://agent/server.py
  - id: openwiki-source-f0db445078d7a8158aa93724
    resource: repo://agent/utils/gateway.py
  - id: openwiki-source-56ade344fdbe7d47c84f008f
    resource: repo://agent/utils/model.py
  - id: openwiki-source-bd05fb2fcc2066f4d449df18
    resource: repo://agent/utils/thread_settings.py
  - id: openwiki-source-654bec991273a9eb3ccdf2c1
    resource: repo://tests/dashboard/test_dashboard_thread_api.py
  - id: openwiki-source-72fb34b832807b302aeea76e
    resource: repo://tests/models/test_model_fallback_resolution.py
verified:
  - by: openwiki/0.4.2
    at: 2026-08-29T08:12:22.616Z
generated: { by: "openwiki/0.4.2", at: "2026-08-29T08:12:22.616Z" }
---

# Models, Profiles, Team Defaults & Instructions

A run ultimately needs a supported `(model_id, reasoning_effort)` pair, but it also needs stable thread behavior when participants and profile settings change. The registry and resolvers make the choice safe; the factory snapshots the effective main/subagent pair and repository instructions on a thread. Sender identity, personal instructions, and PR preferences remain message-specific.

Related: [agent graph / server](../architecture/agent-graph.md), [middleware stack](../architecture/middleware-stack.md), [dashboard UI](../integrations/dashboard-ui.md), and [context engineering](../workflows/context-engineering.md).

## Registry, validation, and context windows

`agent/dashboard/options.py` is the selectable-model registry. Each `SUPPORTED_MODELS` entry contains a provider-prefixed ID, label, accepted `efforts`, `default_effort`, and image capability; `SUPPORTED_MODEL_IDS` is derived from that list. Effort is deliberately model-specific: for example Kimi K3 accepts only `low`, `high`, and `max`, while image support is independently declared. `model_supports_effort` and `model_supports_images` should be used instead of assuming a provider-wide capability.

`default_model_pair()` supplies the hardcoded fallback, `DEFAULT_MODEL_ID` / `DEFAULT_MODEL_EFFORT`. It defensively uses the first registry entry if that configured pair is itself no longer valid. Image-bearing dashboard messages have a separate `default_vision_model_pair()` fallback; the dashboard rejects image input for a selected text-only model rather than silently changing the requested message model.

Context-window data is not hardcoded in registry records. `model_profile_context_window()` first uses the explicit 272k Codex overrides, then asks the relevant LangChain partner package's models.dev profile for `max_input_tokens`, then applies a small fallback map for models whose profile is unavailable. `models_with_profile_context_windows()` returns enriched copies for presentation. Construction only injects a LangChain `profile` for the Codex overrides, preventing an undercount there without claiming a canonical replacement profile for other models.

### Three kinds of non-current choice

Do not conflate these paths:

* **Valid user/request choice:** a model ID in `SUPPORTED_MODEL_IDS` and an effort admitted by that model is accepted by `normalize_model_choice` and can override lower-priority choices.
* **Explicitly deprecated selection:** IDs in `DEPRECATED_MODEL_IDS` are not selectable. There is currently no implemented canonical replacement: `DEPRECATED_MODEL_REPLACEMENTS` contains empty placeholders and `canonical_model_pair()` returns `None`. Profile and response normalization remove/defer these selections; the dashboard request resolver deliberately ignores both a deprecated request and its profile, using the team default. Team-setting validation clears a deprecated pair before validating it.
* **Unsupported stale selection:** an ID not in the registry but not explicitly deprecated can use `provider_fallback_pair()`. It selects the first supported model on the same provider, preferring the same Claude family, preserves a compatible effort (including Gemini `none` to `minimal`), otherwise uses that option's default effort. Unknown or malformed providers have no such fallback and defer to the global default at team-default resolution.

This distinction is important when retiring a model: adding an ID to `DEPRECATED_MODEL_IDS` means it must defer, not that it is automatically migrated. Add a real mapping and implementation before documenting a canonical replacement.

## Resolution and thread lifecycle

Team defaults are one LangGraph Store record, key `"default"` in `["team_settings"]`. Reads merge it over hardcoded settings and fail soft on Store errors. Defaults are separately resolved for agent, reviewer, and chat; chat inherits the agent setting when unset, grouping inherits reviewer-subagent when unset, and title generation has its own default. `_resolve_default_pair` guarantees a valid team-derived pair through valid pair → same-provider stale fallback → global fallback.

Profiles are records in `["profiles"]`, keyed by GitHub login. They include main and optional subagent model pairs plus repository and PR preferences. Profile reads used while starting a run are fail-soft; dashboard CRUD reads surface Store failures. OAuth credentials intentionally live in `["oauth_tokens"]`, so a profile write cannot overwrite a concurrent encrypted-token refresh.

```mermaid
flowchart TD
  Team["Team main and subagent defaults"] --> Profile{"Thread has model snapshot"}
  Profile -- "no" --> ApplyProfile["Apply sender profile pair if valid"]
  ApplyProfile --> Request{"Valid explicit request pair"}
  Profile -- "yes" --> Stored["Use stored thread pair"]
  Stored --> Request
  Request -- "yes" --> Requested["Use requested pair"]
  Request -- "no" --> Resolved["Keep selected pair"]
  Requested --> Persist["Persist thread settings"]
  Resolved --> Persist
  Persist --> Gate["Apply Fable gate"]
  Gate --> Build["Build main and subagent models"]
```

The resolution path for an execution run. A thread snapshot takes precedence over a profile; a valid explicit request is the only normal way to replace it.

In `get_agent`, a new non-local thread starts from team main/subagent defaults and applies the triggering sender's valid profile pair (a main override also seeds the subagent unless an explicit profile subagent pair exists). Once a thread has `model_id`, the factory does not load a profile for model selection and uses its stored main/subagent settings. A valid `configurable.agent_model_id` plus `agent_effort` overrides either state, then the factory persists the resolved settings. The snapshot also contains repo instructions; this makes multi-party, long-lived threads stable while retaining sender-specific context per message. Store read/write failures for thread settings are fail-soft.

The smaller helpers are not interchangeable with that full lifecycle. `resolve_agent_model_id` resolves an ID in per-thread → profile → team order for callers without the stored full pair. The dashboard new-thread resolver uses request → profile → team precedence, applies the Fable gate, and treats a deprecated request as a request to use the team default rather than the profile.

## Construction, gateway, and runtime fallback

`provider_model_kwargs` converts the resolved abstract effort into provider API arguments: OpenAI gets `reasoning` (with `summary: "auto"` except `none`), Anthropic gets adaptive summarized thinking and `effort`, Gemini 3 gets `thinking_level`, Fireworks gets `model_kwargs.reasoning_effort`, and Baseten accepts `reasoning_effort` for `low`, `high`, or `max`.

`make_model()` applies six retries and a 600-second request timeout for each shipped provider prefix, then caches the constructed model by model, gateway mode, max tokens, frozen kwargs, and event-loop identity. `close_cached_models()` clears and closes that cache. OpenAI uses the Responses API with `store: false`, `output_version: "responses/v1"`, and encrypted reasoning content; when direct OpenAI has no API key, desktop OAuth can supply the model. Direct Baseten is OpenAI-compatible but requires `BASETEN_API_KEY` and its base URL.

Gateway routing is tri-state: an explicit team boolean wins, while `None` inherits `LANGSMITH_GATEWAY_ENABLED`. When routable and credentialed, gateway overrides replace direct `base_url`, API key, and OpenAI Responses-API selection; unavailable gateway routing logs and continues directly. Separately, `ModelFallbackMiddleware` receives `LLM_FALLBACK_MODEL_ID` if set, otherwise an Anthropic/OpenAI cross-provider counterpart. Google and other nonconfigured providers do not silently cross-route.

Fable is a workspace-wide ZDR gate, not a registry filter. When `fable_enabled` is false, `gate_fable_model` changes a Fable selection to a supported non-Fable Anthropic pair while preserving compatible effort. Team-setting validation also rewrites Fable defaults when disabling the toggle. The factory gates main, subagent, and title models after saving the ungated thread selection, so toggling the policy applies to existing threads too; the dashboard selection path gates as well.

## Instruction stores and authority

Repository custom instructions are admin-authored records in `["agent_instructions"]`, keyed by `owner/name`. On a new thread the factory resolves them for the effective repository and snapshots them with the thread; `construct_system_prompt` renders them as **Repository-specific Custom Instructions**, giving them shared system-prompt scope for the thread.

Personal instructions are separate `["user_instructions"]` records keyed by GitHub login and capped at 20,000 characters. They have their own store because both the Profile UI and `save_user_instructions` can write them without clobbering profile fields. During preparation, the factory retrieves the triggering user's text and passes it to `construct_sender_context`; the rendered sender-context message scopes it to that sender and that turn only.

The prompt states the conflict order: `AGENTS.md` > repository custom instructions > user-level sender instructions. Environment instructions are also system-prompt material but explicitly yield to repository instructions and `AGENTS.md`. `AGENTS.md` must be read after checkout before other work, and sender context must never be carried to another participant's turn.

## Focused regression coverage

`tests/models/test_model_fallback_resolution.py` covers registry membership, deprecated deferral, same-provider stale resolution, context-window discovery/enrichment, profile/team normalization, and Fable gating. `tests/dashboard/test_dashboard_thread_api.py` covers request/profile/team precedence, deprecated-request behavior, and image capability enforcement. These are the most relevant tests when changing options or selection behavior.
