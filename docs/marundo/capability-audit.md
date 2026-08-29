# Initial Open-SWE capability audit

This audit is anchored to Open-SWE commit
`9c426aac7083f6f8a1d6f847e25a993e899ba0a0`. It is an initial routing decision, not a
claim that the Marundo acceptance criteria are already satisfied.

| Requested capability | Initial classification | Upstream seam or Marundo boundary |
| --- | --- | --- |
| LangGraph/Deep Agents coding graph | Reuse unchanged | `agent/server.py`, `deepagents.create_deep_agent` |
| Plan mode and human plan approval | Configure/extend | Upstream plan tools and approval flow; add immutable-spec and plan-invalidation policy |
| Read-only adversarial reviewer | Configure/extend | `agent/reviewer.py` and finding tools; extend inputs and requirement traceability |
| Review-style analyzer | Reuse unchanged | `agent/analyzer.py` and analyzer skills |
| GitHub and Linear triggers/tools | Configure/extend | Existing webhook routes and curated tools; orchestrator owns side effects and idempotency |
| Model/profile selection | Configure/extend | Dashboard options and `agent/utils/model.py`; add capability contracts and role registry |
| Provider-specific translation | Marundo adapter | Provider adapters own tool, streaming, cancellation, retry, and accounting differences |
| LangSmith tracing | Configure/extend | Preserve optional LangSmith views; add an OpenTelemetry-compatible local ledger |
| Sandbox provider abstraction | Configure/extend | `SANDBOX_FACTORIES` and provider integrations; enforce local worktree plus container/VM policy |
| Unisolated local shell backend | Defer for autonomous use | Human-supervised development only; never the autonomous execution boundary |
| Deterministic orchestration state machine | Marundo module | Persisted transitions, approvals, budgets, recovery, idempotency, and terminal outcomes |
| OpenSpec merged-change gate and run manifest | Marundo middleware | Validate issue, spec/base SHAs, permissions, profiles, budgets, and verification profile before planning |
| RoboRev checkpoint review | Marundo adapter | Normalize RoboRev and Open-SWE findings; only the implementer applies fixes |
| Coherent checkpoint commits and provenance | Marundo middleware | Gate commits on completed plan units and record spec, run, role, provider, model, checks, and limitations without chain-of-thought |
| Target-repository verification and evidence | Marundo adapter | Engine-neutral typed contract plus repository-owned profiles |
| Rise of China Raylib verification profile | Target-repository implementation | Repository-owned deterministic scenarios, assertions, screenshots, crash detection, cleanup, and tolerances |
| Bounded adversarial repair loop | Marundo module | Iteration, repeated-finding, time, token, cost, security, and verification stop policies |
| Pause, resume, cancel, hard-kill, retry, and quarantine | Configure/extend | Extend upstream thread and scheduler controls through durable orchestrator transitions and sandbox lifecycle policy |
| Credential broker and least privilege | Marundo adapter | Keep provider, GitHub, Linear, and LangSmith credentials in the control plane and mint bounded sandbox access |
| Prompt-injection, escape, exfiltration, egress, and exhaustion tests | Marundo implementation | Reusable adversarial fixtures and policy-enforcement tests, not prompt-only controls |
| Private operator plane and signed public ingress | Configure/extend | Tailscale-private dashboard plus separately scoped and signature-verified webhook routes |
| Documentation provenance and drift checks | Marundo implementation | Git remains authoritative; derived docs record source SHAs and interface/ADR drift is checked in CI |
| Interruption-safe cleanup and lifecycle synchronization | Marundo module | Idempotent recovery for commits, reviews, PRs, Linear/OpenSpec state, worktrees, sandboxes, and evidence retention |
| MVP scorecard | Marundo implementation | Record quality, reliability, operator effort, duration, tokens, and cost for the dogfood run |
| Automatic production skill mutation | Defer | Governed dataset/evaluation/PR/canary path only |
| Multi-machine execution | Defer | Single-desktop golden path first |

## Core-patch rule

An implementation issue may reclassify a row only with evidence from the pinned
source, an updated ADR, and tests that make the deliberate divergence discoverable.
