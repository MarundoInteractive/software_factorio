# Upstream maintenance policy

## Repository wiring

The canonical repositories are:

- Marundo fork: `git@github.com:MarundoInteractive/software_factorio.git`
- Open-SWE upstream: `git@github.com:langchain-ai/open-swe.git`

Configure a developer clone with:

```bash
git remote set-url origin git@github.com:MarundoInteractive/software_factorio.git
git remote add upstream git@github.com:langchain-ai/open-swe.git
git remote set-url --push upstream DISABLED
git fetch --prune origin
git fetch --prune upstream
```

If `upstream` already exists, use `git remote set-url upstream ...` instead of adding
it again.

The SHA in `.marundo/upstream-baseline` is the upstream revision accepted into `main`.
Changing that file outside an upstream-sync pull request requires an explicit rationale.

Repository settings must keep auto-merge disabled, require pull requests for `main`,
block force-pushes and deletion, and require resolved conversations. The Actions token
defaults to read-only; the sync workflow requests write access only for its controller
job. The repository setting that lets Actions create and approve pull requests remains
disabled. The controller therefore publishes a compare link for a human to create the
pull request. A future narrowly scoped GitHub App may automate PR creation without
granting the workflow approval authority.

## Automated sync

`.github/workflows/upstream-sync.yml` runs weekly and can be started manually from
GitHub Actions. When `upstream/main` contains commits not incorporated by `origin/main`,
the workflow:

1. creates one deterministic `automation/upstream-sync/<full-sha>` branch;
2. merges `upstream/main` with `--no-ff` and no history rewrite;
3. updates `.marundo/upstream-baseline` in the merge commit;
4. pushes the branch and publishes a compare link for a human to open the pull request;
5. dispatches the full existing `ci.yml` workflow on that branch when the candidate
   does not change workflow definitions.

The workflow stops and reports conflicting paths if Git cannot form the merge commit.
It never resolves conflicts, approves a pull request, or merges one.

Only one managed sync pull request may be open. Re-running after a partial failure
reconciles the same branch, proposal link, and CI run for the exact head SHA. A closed,
unmerged proposal is treated as a human disposition and is not silently recreated for
the same upstream SHA. The workflow rejects dispatches from anything other than the
default branch and fails if the recorded baseline is stale, missing, rewritten, or
outside either repository history.

Workflow-file changes are a security boundary. The automation publishes the sync
proposal but withholds automated CI dispatch when the candidate changes
`.github/workflows/`; a human must review those definitions before manually running
the complete suite. This prevents an unreviewed upstream workflow from expanding its
own token or secret access.

Run a manual check with:

```bash
gh workflow run upstream-sync.yml --repo MarundoInteractive/software_factorio
```

## Review and acceptance

Before merging an upstream-sync pull request, a human maintainer verifies:

- the merge base and proposed upstream SHA;
- the generated divergence report and changed upstream files;
- all `ci.yml` jobs, including workflow-dispatch E2E jobs, completed successfully;
- Marundo adapters and core-patch tests still pass;
- changes to interfaces, security boundaries, provider behavior, and migrations are
  reflected in the capability audit and ADRs;
- no unexpected credentials, traces, generated state, or reviewer working data enter
  the repository.

Do not enable auto-merge for upstream-sync pull requests.

## Divergence report

From a configured clone, run:

```bash
scripts/upstream-divergence.sh
```

The report identifies the pinned and fetched upstream revisions, pending upstream and
Marundo-only commits, changed Marundo files, and the verification state. CI results on
the pull request remain the authoritative test evidence.

## Conflict handling

When automation reports a conflict:

1. create a fresh worktree and branch from the current `origin/main`;
2. merge the reported upstream SHA with `--no-ff --no-commit`;
3. resolve only the named conflicts and explain each resolution in the pull request;
4. update `.marundo/upstream-baseline`, commit the merge, and run the complete suite;
5. request human review. Never force-push or rewrite `main`.

## Rollback

Do not reset or force-push the protected default branch. Revert the accepted upstream
merge commit in a new pull request, run the complete suite, and merge the revert only
after human review. The revert must restore `.marundo/upstream-baseline` to the last
accepted upstream SHA and document any state or data migration rollback.
