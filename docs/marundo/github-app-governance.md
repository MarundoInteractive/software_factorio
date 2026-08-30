# `MarundoInteractive/software_factorio` pull-request and merge governance

Status: proposed repository policy for adoption with an identity-bound required
workflow and secondary `policy/workflow-isolation` reporting status.

## Fixed identities and trust boundaries

* Repository: `MarundoInteractive/software_factorio`, immutable repository ID
  `1350865378`; protected branch: `main`.
* Product: **Agentic Software Factory**.
* Human merge principal at the 2026-08-29 audit: GitHub user `E-CASE`, actor ID
  `57949145`.
* Human authority actor: organization team `human-maintainers`, team ID
  `19238759`. Audit that its members are authorized natural-person maintainers
  before cutover and after every membership change.
* Automation principal: GitHub App `marundo-interactive-agent`, App ID
  `4764556`, rendered login `marundo-interactive-agent[bot]`, bot user ID
  `322608577`.
* Reporting-status producer: the trusted workflow's ephemeral `GITHUB_TOKEN`,
  attributed to `github-actions[bot]` and source-bound to GitHub Actions App ID
  `15368` (reverify at adoption). This shared source is not the sole merge
  attestation.

The Marundo App's private key remains in root-only WSL broker storage. It is
never an Actions secret and is never mounted into a target sandbox. Its
approved permissions include Checks read and Actions read, with no Statuses
permission. `claude` (App ID `1236702`) and `linear-code` (App ID `1658531`)
are legacy integrations, not merge or bypass authorities.

Before activation, verify `human-maintainers` has repository Write/Maintain
access and the App installation has only the broker-required Contents/Workflows
write permissions plus those documented reads, with no Administration or
Statuses permission. Ruleset bypass does not grant underlying repository
access; stop rather than widening either identity silently.

Authorization comes from the authenticated GitHub user, team, or App ID—not
from spoofable commit author text.

## Zero formal GitHub approvals

The classic protection required one approving review at the initial 2026-08-29
audit. It was changed to **0** before the workflow bootstrap while retaining the
pull-request requirement and existing strict CI checks. The maintainer does not
need to submit a GitHub approval review; the manual merge action is the human
authority boundary. Zero reviews does not
waive OpenSpec/plan decisions, deterministic evidence, security disposition, or
release judgment.

The no-bypass merge gates still require:

* an organization/enterprise required-workflow rule bound to repository
  `1350865378`, path `.github/workflows/workflow-isolation.yml`, and trusted
  `main` ref (or reviewed exact SHA);
* exact current-head reporting context `policy/workflow-isolation`, with
  expected source set to the GitHub Actions integration—not “any source”;
* strict/up-to-date repository build, test, review, and security checks;
* resolved review conversations where supported; and
* a current, mergeable head.

CODEOWNERS may route attention but must not require a GitHub approval while the
review count is zero.

## Human-only merge and exact ruleset split

Only an authorized natural-person member of `human-maintainers` may update
`main` by merging a PR. Checks mean “eligible for human decision,” never
“authorized for bot merge.” Disable auto-merge, merge queue, scheduled merge,
and bot-issued merge calls.

Use five separate active rulesets so one bypass cannot skip unrelated controls:

1. **Organization/enterprise no-bypass merge gates
   (`refs/heads/main`)** — target repository ID `1350865378`; require a PR with
   zero approvals, the repository/path/ref-bound workflow, strict/up-to-date
   checks, conversation resolution, and the secondary exact
   Actions-integration-bound reporting context. Configure no bypass actors,
   including administrators. A repository-only status rule is not a substitute.
2. **Human-only main update authority (`refs/heads/main`)** — restrict updates;
   grant only `human-maintainers` a pull-request-only bypass. Because ruleset 1
   has no bypass, this permission cannot skip merge gates. Set
   `update_allows_fetch_and_merge` to `false`; upstream fetch/merge is never an
   exception to the upstream-sync PR process.
3. **No-bypass elevation integrity
   (`refs/heads/workflow-elevation/*`)** — block force pushes with no bypass.
   The single `*` matches the evaluator's one-segment suffix.
4. **Elevation create/update authority
   (`refs/heads/workflow-elevation/*`)** — restrict creations and updates;
   grant always-allow bypass only to `human-maintainers` and App integration
   `marundo-interactive-agent` (`4764556`). The App may use this exception only
   through the root-owned `workflow_push` broker operation. Set the update
   rule's `update_allows_fetch_and_merge` parameter to `false`.
5. **Human-only elevation deletion
   (`refs/heads/workflow-elevation/*`)** — restrict deletions; grant always-allow
   bypass only to `human-maintainers`.

The App is absent from every bypass list except ruleset 4. It has no `main`
update, merge-gate bypass, force-push, deletion, status-writing, repository
administration, or merge authority. `claude`, `linear-code`, GitHub Actions, and
all CI identities are absent from every bypass list.

Cut over under a merge freeze. The live organization query reports GitHub Team,
which supports organization required-workflow rules but not evaluate mode. The
classic protection is already PR-only with zero approvals and the existing nine
strict CI contexts. Before the first `workflow-elevation/*` push, create and
activate Rulesets 3-5 so that the bootstrap branch already has no-force,
App-or-human-only update, and human-only deletion enforcement. The human
maintainer can then merge the workflow-only bootstrap PR after the existing
checks pass. Rule 1 alone must wait until the controller exists on `main`.
Create Ruleset 1 disabled after GitHub can resolve its workflow source, and
activate and verify Ruleset 2 before any active Rule 1 smoke test. Briefly
activate Rule 1 under the merge freeze to exercise the identity-bound workflow;
an organization admin may disable a misconfigured Rule 1 but may not bypass a
merge, and Rule 2 remains active throughout. Validate one real reporting status
too. Do not reintroduce the old one-approval requirement.
Classic protections, repository rulesets, and organization rulesets layer; the
most restrictive result wins. Leaving the old approval count or a wildcard push
restriction in place can strand `E-CASE` or block the broker App on elevation
refs. Inspect the effective rules before ending the freeze.

## Required-workflow and reporting-status constraint

The controller's bound workflow exit result is the merge attestation. It also
writes the reporting status with only its ephemeral `GITHUB_TOKEN`; no new App
or credential is introduced. A same-repository unmerged workflow can share the
Actions source and spoof a context string, so the reporting status must never
replace the no-bypass organization/enterprise required-workflow rule.

Because all Actions workflows share the same expected-source integration,
activation also requires a repository- and organization-wide producer audit so
the displayed status remains meaningful:

* repository Actions default token permissions are read-only;
* on trusted refs, only `.github/workflows/workflow-isolation.yml` can obtain
  `statuses: write`;
* no existing branch, pull-request merge workflow, selectable-ref manual workflow,
  reusable workflow, or organization-required workflow uses `write-all`,
  inherited status-write permission, or the commit-status endpoint;
* no PR- or matrix-controlled workflow/job name can resolve to an automatic
  check or status whose case-insensitive name/context is
  `policy/workflow-isolation`;
* no still-rerunnable historical workflow definition/run can write that
  context; delete/disable risky runs or wait for their retention expiry; and
* every future `.github/workflows/**` change remains workflow-isolated and
  human-merged, while recognizing that unmerged same-repository workflow YAML
  can still spoof the secondary reporting status.

Reverify GitHub Actions App ID `15368` after the controller first posts the
context. Stop adoption rather than selecting “any source” or accepting another
Actions status writer. Stop adoption entirely if the identity-bound
required-workflow rule is unavailable; a status-only configuration is unsafe.

The inherited `openwiki-update.yml`, `desktop-release.yml`, and
`promote_main_to_prod.yml` workflows currently contain GitHub Actions or
personal-token write paths. Before activating Marundo App write mode, a human
must either quarantine those jobs through a workflow-only PR or migrate their
mutations behind the reviewed broker. Do not silently disable a release or
promotion path, but do not claim App-only agent writes while any autonomous
legacy writer remains enabled.

## Bot identity and workflow elevation

Agent-authored GitHub mutations use `marundo-interactive-agent[bot]`. Personal
human credentials are not mounted into autonomous runs. The App may update
ordinary assigned branches and PRs. Workflow bytes may be pushed only through
the root broker's `workflow_push` operation to a same-repository branch named
`workflow-elevation/<single-segment-purpose>`; a second slash is invalid.
Before that push, a natural-person member of `human-maintainers` must inspect
the complete workflow-only diff and authorize one exact repository, branch,
head SHA, and canonical bundle digest. The broker consumes that short-lived
authorization once and rejects substitutions, retries with different bytes,
or approval inferred only from a shared service UID. This pre-push approval is
required because same-repository workflow YAML can execute on a branch or PR
event before the eventual human merge decision.

A workflow-elevation PR must satisfy all of these conditions:

1. Every current and previous filename is beneath `.github/workflows/**`.
   Product code, documentation, locks, and generated output use a separate PR.
2. The trusted current-`main` controller rejects forks, validates the immutable
   repository/head/base/diff snapshot, and revalidates that snapshot plus the
   trusted controller/policy blobs before reporting its job result and exact
   head status. The organization ruleset binds the required result to this
   repository/path/ref, rather than to a spoofable shared check name.
3. Before the branch is pushed, the natural-person authorizer inspects
   triggers, permissions, secrets, runners, third-party action pins, artifact
   handling, and PR-controlled inputs, then authorizes the exact bundle and
   resulting head. The merger rechecks that the PR still has that exact head.
4. Only the natural person merges. No formal GitHub approval review is required
   or implied.

The guard itself remains `pull_request_target`, does not check out or execute PR
code, and imports its helper only from current `main`.

## Grandfathering and cutover

The audit found open PR `#1` at head
`609b9926914633ccf1a5d0a9bb481b603b9d44b4`, authored by `E-CASE` before the
bot-identity cutover. This is a candidate, not an automatic exception. Recheck
its current head/base/diff at adoption.

* Retrigger the identity-bound required workflow for every already-open
  ordinary `main` PR by pushing a new commit or closing/reopening the PR. Also
  seed its secondary reporting status with the current-default-branch
  `repository_dispatch` event `workflow-isolation-evaluate`. Dispatch does not
  satisfy the required-workflow rule. Never add a selectable-ref
  `workflow_dispatch` to this privileged controller.
* Never grandfather a workflow-touching PR around isolation. Split/recreate it
  as an exact `.github/workflows/**`-only elevation PR.
* A legacy identity exception records the PR number and exact frozen head SHA;
  any push ends it.
* No exception permits bot merge, `main`/merge-gate bypass, force-push,
  auto-merge, or stale-head status reuse. The App's only standing bypass is
  ruleset 4 for brokered elevation create/update.

Commit statuses are SHA-scoped, not PR/base-scoped. Main-only/`edited`
evaluation, immutable IDs, final snapshot revalidation, and strict up-to-date
checks reduce reuse. The mandatory organization required-workflow rule supplies
the identity-bound merge result; the status is secondary. An older status
success on the same SHA can survive a later token-write failure. Before merge,
require a fresh bound workflow run for the exact PR/frozen head and have the
natural-person merger verify its run URL and summary. A repository dispatch may
refresh reporting but does not satisfy the required-workflow rule.

The required-workflow rule protects merge eligibility, not every pre-review
side effect. Same-repository branch workflow YAML may execute before merge.
The exact-digest pre-push authorization above is therefore mandatory. Also
activate and validate GitHub workflow-execution protection where available, or
use a fork/staging design with write tokens disabled; restricted default token
permissions alone are not a ceiling.

Adoption record:

| Field | Value at adoption |
| --- | --- |
| UTC timestamp | Fill in at cutover |
| Bootstrap commit SHA | Fill in at cutover |
| Human GitHub actor | `E-CASE` / `57949145` |
| Human authority team | `human-maintainers` / `19238759`; record audited membership |
| Automation App | `marundo-interactive-agent` / App `4764556` / bot `322608577` |
| Status producer | GitHub Actions App `15368`; reverify against live status |
| Required workflow | Repository `1350865378`; `.github/workflows/workflow-isolation.yml`; `main` or recorded exact SHA |
| Frozen legacy PR heads | Candidate `#1` / `609b9926914633ccf1a5d0a9bb481b603b9d44b4`; recheck |

## Required pull-request split

1. The workflow-elevation PR contains only paths beneath `.github/workflows/**`:
   the isolation controller and policy package, its unprivileged contract-test
   workflow, and the read-only upstream audit. Any explicitly authorized legacy
   workflow quarantine belongs in this same workflow-only proposal.
2. After the guard is on `main`, a separate ordinary governance PR integrates
   this text into durable repository documentation and contains no workflow
   path.
3. Team, ruleset, Actions-default, and classic-protection changes are
   human-administered settings outside both PRs. No new App, Actions secret, or
   repository variable is required.
