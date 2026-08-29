---
type: integration
title: Dashboard API & Web/Desktop UI
description: Authenticated dashboard boundary between the FastAPI API, TanStack Start web UI, Electron wrapper, GitHub repository authorization, LangGraph threads, PR chat, repository configuration, and schedules.
tags: [dashboard, fastapi, oauth, react, tanstack-router, electron, langgraph, pr-review, authentication]
verified:
  - by: openwiki/0.4.2
    at: 2026-08-29T08:12:22.616Z
sources:
  - id: openwiki-source-328bde9e94017848bb09ba23
    resource: repo://agent/api/app.py
  - id: openwiki-source-412c2c84023da365b8201b9f
    resource: repo://agent/dashboard/__init__.py
  - id: openwiki-source-09b129ff728dd4990ea2f25e
    resource: repo://agent/dashboard/agent_instructions.py
  - id: openwiki-source-5460c3972fe61bb256d07994
    resource: repo://agent/dashboard/oauth.py
  - id: openwiki-source-012c33180803e4ba079e8e01
    resource: repo://agent/dashboard/repo_access.py
  - id: openwiki-source-049148e9c970ff263c957b04
    resource: repo://agent/dashboard/review_chat_api.py
  - id: openwiki-source-acdc56addb3618ddf7d67472
    resource: repo://agent/dashboard/review_styles.py
  - id: openwiki-source-61ace7d4952db9ddb8316aeb
    resource: repo://agent/dashboard/routes.py
  - id: openwiki-source-202e70aa1fb446ab05cc6d99
    resource: repo://agent/dashboard/schedules.py
  - id: openwiki-source-fb23e4421b72cc55be83e96d
    resource: repo://agent/dashboard/skills.py
  - id: openwiki-source-dc33a233b67bb1d08952543c
    resource: repo://agent/dashboard/thread_api.py
  - id: openwiki-source-2f66613e587b7c57d9be522e
    resource: repo://desktop/README.md
  - id: openwiki-source-59fa18cc02f03adafb329bfd
    resource: repo://desktop/src/main.cts
  - id: openwiki-source-cee8c9d42a08db69733a075f
    resource: repo://ui/server/backend-proxy.ts
  - id: openwiki-source-a741d432f952c0dbfb4fb35d
    resource: repo://ui/vite.config.ts
generated: { by: "openwiki/0.4.2", at: "2026-08-29T08:12:22.616Z" }
---

# Dashboard API & Web/Desktop UI

The dashboard is the authenticated human-facing integration surface. The Python API exposes dashboard operations below `/dashboard/api`; the `ui/` TanStack Start application consumes them; and the experimental Electron application bundles the UI while retaining the dashboard as the authorization boundary in front of LangGraph and GitHub.

## Ownership and request boundary

`agent/dashboard/routes.py` creates the one dashboard `APIRouter`, with the `/dashboard/api` prefix. `agent/api/app.py` mounts it into the composed FastAPI app. The package exports that router lazily: importing a focused dashboard module does not import routes and its wider FastAPI/job dependency graph.

The router is the HTTP composition point for authentication, a user profile and credentials, team and admin configuration, enabled review repositories, repository-level review styles and agent instructions, skills, usage, schedules, reviews, PR chat, and agent threads. Put a new dashboard HTTP surface here, but put substantial behavior in a focused module and preserve the appropriate session, admin, repository, and CSRF controls.

```mermaid
sequenceDiagram
    participant Browser
    participant UI as UI server
    participant API as Dashboard API
    participant GitHub
    participant Graph as LangGraph

    Browser->>UI: dashboard request
    UI->>API: proxy request and cookie
    API->>GitHub: OAuth or repository check
    API->>Graph: authorized thread or run operation
    Graph-->>API: result or stream
    API-->>UI: response
    UI-->>Browser: response
```
Diagram: the web request path; the browser reaches the dashboard through its same-origin UI server, while the dashboard mediates external GitHub and LangGraph work.

## Authentication is distinct from authorization

GitHub OAuth login signs a `state` containing a nonce hash, stores the nonce in a short-lived state cookie, and redirects to GitHub. On callback, the API verifies the nonce (except for the desktop handoff), exchanges the code, applies the organization login gate, stores the GitHub token, and creates a signed session JWT cookie. HTTPS API configuration produces `Secure; SameSite=None`; local HTTP uses non-secure `SameSite=Lax` cookies.

`require_session` is the baseline authentication gate. `_ADMIN_DEP` is a separate authorization decision based on `is_admin`; selected CI endpoints instead accept Actions OIDC or an administrator's GitHub PAT. Do not treat a session as an admin grant.

The router-wide mutation dependency is also independent of endpoint authorization. It permits safe methods and a bearer-only request, but rejects cookie-authenticated mutation from an origin or referer outside the dashboard allowlist. It applies the same origin check to WebSockets. CORS is configured only when `DASHBOARD_ALLOWED_ORIGINS` is set, disallows `*` with credentials, and permits the dashboard API methods and credentials.

## Repository-scoped review configuration and PR chat

Repository access is checked with the signed-in user's valid GitHub token against `GET /repos/{owner}/{repo}`. A 401 triggers one forced refresh before retry; GitHub 403 and 404 become respectively no-access and not-found responses. This check is not interchangeable with dashboard organization membership.

Review styles and agent instructions are shared records keyed by normalized `owner/repo`, not personal preferences. Their listing endpoints filter records through the repository-access check and each read or write checks access first. A review-style record can retain a custom prompt, analysis summary/sample metadata, background analysis state, and cron identifiers. A custom prompt is intentionally fail-soft when the reviewer builds its system prompt: a store failure removes the supplement rather than failing the review. Repository agent instructions are appended to the main agent system prompt for runs targeting that repository.

Every PR review/detail/comment/chat route checks access to its `{owner}/{repo}` before doing its work. PR chat adds a stronger ownership boundary: chat threads are per login and per PR. Proxy operations require `kind=review_chat`, the caller login, repository, and PR number to match, returning 404 for a mismatched existing thread. A missing chat thread is allowed because it is created lazily on the first `run.start`; initial state and history hydration converts its LangGraph 404 into an empty idle state/list. On a first run, or when the PR head changes, the chat seeds virtual overview, diff, and findings files; a reseed failure for an existing seeded chat retains the prior context, while a new unseeded chat fails.

## Skills and schedules: personal, organization, and admin scopes

`/skills` CRUD is per-session-user storage under that user's namespace. Skill names must be lowercase hyphenated identifiers, descriptions are required, and creates conflict on duplicate names. Organization skills use a separate shared namespace: any authenticated session may list them, but create, update, and delete are admin-only. Organization listing uses a validated opaque cursor and imposes a maximum of 1,000 organization skills.

Schedules are workspace-wide operational objects, not a user-private list: any authenticated user can list them, while every create, update, manual trigger, and deletion route is admin-only. Creation validates a five-field cron expression, checks the creator has a GitHub token, validates an optional repository against that user, persists the record, then creates a LangGraph scheduler cron. If cron creation fails, it removes the stored schedule and returns 502. Updating a changed/enabled schedule creates a replacement cron before deleting the old one; disabling removes its cron. Schedule records and their run-state records are stored separately, so list summaries can include last thread/run/error data without changing the configuration record.

When a scheduled run starts, it rechecks the schedule owner's repository access. Lost ownership/token access records an unauthorized error state rather than running against a repository that is no longer authorized. Scheduled threads carry `source=schedule`, automation metadata, schedule id, owner participant metadata, and optional `admin_thread`; only a schedule created as an admin thread by an admin gains that latter behavior.

## Agent thread visibility, listing, and mutation

Agent thread endpoints proxy LangGraph after dashboard authorization. A thread is readable only when its metadata source is a surfaced dashboard source; otherwise the API returns 404. This is intentionally organization-wide read access for surfaced threads: dashboard login is organization-gated so teammates can follow shared Slack links. Posting is stricter: `admin_thread` and automation threads require an administrator. `all=true` on the list/sidebar/page endpoints is also admin-only.

The normal list/page and sidebar searches use participant metadata for the logged-in user (rather than `all=true`). The sidebar keeps active and resolved buckets separately, can omit automations, loads readable pinned threads, and refreshes recent run state with bounded concurrency before it summarizes the results. Thread detail likewise returns a normalized summary and marks a non-running thread viewed; the frontend SDK, rather than this endpoint, loads transcript messages through `GET .../state`.

Streaming, commands, history, and state are a thin authorized LangGraph proxy. The events stream preflights authorization and JSON content type before starting `text/event-stream`, which preserves ordinary HTTP failures instead of discovering them after an SSE response starts. Status normalization favors `interrupted` over a temporarily busy thread because cancellation is asynchronous.

Cloud terminal access is separate from generic thread reads: `POST /threads/{id}/terminal/connect` returns a WebSocket URL, subprotocol, and short-lived signed ticket, then the WebSocket route requires a LangSmith sandbox, is limited by a semaphore, and bridges the browser to its PTY shell.

## Web application and proxy deployment

`ui/` uses TanStack Start file-based routes. The key application areas are agents and nested thread/local/environment/instruction/sandbox pages, review and pull-request pages, admin/evals, usage, cloud agents, settings, and login. `integrations` redirects to `my-settings`; feature code is grouped as agents, automations, reviews, and settings.

Browser calls use the relative `/dashboard/api/*` origin, allowing the session cookie to remain same-origin. In production the Nitro handler in `ui/server/backend-proxy.ts` proxies `/dashboard/api/**` and `/webhooks/**` to the per-request `DASHBOARD_API_URL` and uses `redirect: "manual"` so OAuth redirects remain browser navigations. Missing that production variable is an error, not a localhost fallback. Development route rules proxy to `DASHBOARD_API_URL` or local port 2024. During SSR, `dashboard-fetch.ts` directs calls to `DASHBOARD_API_URL` and explicitly forwards the incoming cookie header because server-side `credentials: "include"` cannot do that.

## Electron and local runs

The experimental Electron package serves the compiled UI from `open-swe://app` and proxies `/dashboard/api` to a configured backend. It retains API mediation so renderer code does not receive LangSmith credentials or call raw LangGraph. Desktop OAuth is a PKCE-bound handoff: browser OAuth returns a one-time handoff to Electron, which redeems it at `POST /auth/desktop/exchange` for the signed session rather than receiving the browser cookie.

For **This Mac**, Electron supervises a loopback LangGraph server configured by `langgraph.desktop.json`. `agent/desktop.py` only resolves allowlisted local project paths and constructs a `LocalShellBackend` rooted at that project. Local runs use the same graph/tool/streaming model as cloud runs, with the local filesystem backend and unavailable cloud integrations as the deliberate differences.

## Focused verification and safe changes

`tests/dashboard/test_dashboard_thread_api.py` is the focused regression suite for agent-thread boundary behavior. It checks image-capable model validation, request/profile/team model precedence, run-start metadata and config enrichment, status behavior, and other proxy/thread invariants. When changing a protected boundary, add tests around the failure mode: inaccessible repository, non-admin mutation, bad origin, hidden/non-surfaced thread, mismatched PR chat ownership, or a failed LangGraph cron operation.

Agent/UI parity remains a product principle: a dashboard action should generally have a curated agent-tool counterpart under the same authorization and safety constraints. See also [authentication and security](../concepts/auth-and-security.md), [models, profiles, and instructions](../concepts/models-profiles-instructions.md), [tools](../concepts/tools.md), [PR review](../workflows/pr-review.md), [scheduling and baby-sit](../workflows/scheduling-and-baby-sit.md), and [testing overview](../testing/overview.md).
