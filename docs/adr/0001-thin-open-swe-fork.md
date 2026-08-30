# ADR 0001: Maintain a thin Open-SWE fork

- Status: Accepted
- Date: 2026-08-29
- Linear: MAR-66

## Context

The software factory needs Marundo-specific orchestration, policy, verification, and
integration behavior while continuing to receive fixes and features from Open-SWE. A
copy or broad rewrite would hide provenance and make upstream upgrades progressively
harder.

## Decision

`MarundoInteractive/software_factorio` is a GitHub fork of
`langchain-ai/open-swe`. The default branch stays close to `upstream/main`.

The accepted upstream revision is recorded in
`.marundo/upstream-baseline`. In developer clones:

- `origin` fetches from and pushes to the Marundo fork.
- `upstream` fetches from LangChain's Open-SWE repository.
- pushes to `upstream` are disabled in local setup instructions.

Every requested capability is handled in this order:

1. Reuse the upstream behavior unchanged.
2. Configure or extend an existing public seam.
3. Implement a Marundo-owned adapter, middleware component, skill, or module.
4. Patch upstream core only when the first three options cannot meet a documented
   requirement.
5. Defer work that is not needed for the validated golden path.

Marundo-owned modules use an explicit `marundo` namespace or a clearly named adapter
boundary. A core patch requires a follow-up ADR that identifies the upstream files,
explains why an extension seam is insufficient, adds regression coverage, and records
an upstream contribution or retirement plan.

Factory-owned code may contain orchestration, provider adapters, sandbox policy, run
state, observability, scheduling, and generic tools and skills. Target repositories
continue to own their OpenSpec artifacts, ADRs, architecture documentation,
repository instructions, target-specific skills, and verification profiles.

Upstream updates arrive through scheduled or manually triggered pull requests. Each
update uses an explicit merge commit, updates the pinned baseline, runs the complete
CI workflow, and requires a deliberate human merge action. No approving review is
required for a solo maintainer. The automation never approves or merges its own pull
request and never rewrites `main`.

## Consequences

- Deliberate divergence remains visible and reviewable.
- Upstream changes can expose conflicts at a stable ownership boundary.
- Some Marundo requirements need adapters instead of the shortest possible direct
  edit.
- Maintainers must keep the capability audit and baseline current when sync pull
  requests are accepted.

## Rejected alternatives

- **Copy Open-SWE into a new unrelated repository:** loses GitHub fork provenance and
  makes upstream comparison harder.
- **Build only a wrapper package:** cannot safely cover all lifecycle and policy seams
  needed by the local factory without awkward duplication.
- **Patch upstream files opportunistically:** minimizes initial effort but creates an
  unowned and untestable divergence surface.
