# Files

- [Authentication, Authorization & Security Boundaries](auth-and-security.md) - How Open SWE authenticates GitHub in dual-mode (per-user OAuth vs. GitHub App installation token), verifies inbound webhooks, protects dashboard sessions, encrypts credentials at rest, and gates admin/observability/MCP tools against attacker-influenced content.
- [Models, Profiles, Team Defaults & Instructions](models-profiles-instructions.md) - How the agent validates and resolves model and reasoning-effort choices, snapshots them on threads, discovers context windows, and constructs provider-specific chat models. It also describes team and profile settings and the layered scopes of repository and user instructions.
- [Threads, Thread IDs & Persistence](threads-and-state.md) - How Open SWE derives deterministic LangGraph thread ids per surface, persists per-thread state and settings, checkpoints runs durably, and keys Slack code-channel sessions so follow-ups route back to the same run.
- [Agent Tools (Curated Toolset)](tools.md) - Curated tool surfaces are assembled per agent graph and run context, with deferred integrations, admin-only automation management, and plan-mode safety gates.
