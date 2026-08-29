#!/usr/bin/env bash
# shellcheck disable=SC2016
set -euo pipefail

repo_root="$(git rev-parse --show-toplevel)"
cd "$repo_root"

baseline_file=".marundo/upstream-baseline"
upstream_ref="${1:-upstream/main}"
marundo_ref="${2:-origin/main}"

if [[ ! -f "$baseline_file" ]]; then
  printf 'Missing baseline file: %s\n' "$baseline_file" >&2
  exit 1
fi

baseline="$(tr -d '[:space:]' < "$baseline_file")"
if [[ ! "$baseline" =~ ^[0-9a-f]{40}$ ]]; then
  printf 'Invalid pinned upstream SHA in %s: %s\n' "$baseline_file" "$baseline" >&2
  exit 1
fi
git rev-parse --verify "${baseline}^{commit}" >/dev/null
git rev-parse --verify "${upstream_ref}^{commit}" >/dev/null
git rev-parse --verify "${marundo_ref}^{commit}" >/dev/null
git merge-base --is-ancestor "$baseline" "$upstream_ref"
git merge-base --is-ancestor "$baseline" "$marundo_ref"

upstream_sha="$(git rev-parse "$upstream_ref")"
marundo_sha="$(git rev-parse "$marundo_ref")"

printf '# Upstream divergence report\n\n'
printf -- '- Pinned upstream baseline: `%s`\n' "$baseline"
printf -- '- Fetched upstream reference: `%s` (`%s`)\n' "$upstream_ref" "$upstream_sha"
printf -- '- Marundo reference: `%s` (`%s`)\n' "$marundo_ref" "$marundo_sha"
printf -- '- Test status: not executed by this read-only report; pull-request CI is authoritative.\n'
printf -- '- Known conflicts: evaluated by the upstream-sync merge step; none are inferred here.\n\n'

printf '## Pending upstream commits\n\n'
pending_upstream="$(git log --format='- `%h` %s' "${marundo_ref}..${upstream_ref}")"
if [[ -n "$pending_upstream" ]]; then
  printf '%s\n' "$pending_upstream"
else
  printf '_None._\n'
fi

printf '\n## Marundo-only commits\n\n'
marundo_only="$(git log --format='- `%h` %s' "${upstream_ref}..${marundo_ref}")"
if [[ -n "$marundo_only" ]]; then
  printf '%s\n' "$marundo_only"
else
  printf '_None._\n'
fi

printf '\n## Files deliberately changed from upstream\n\n'
changed_files="$(git diff --name-status "${upstream_ref}...${marundo_ref}")"
if [[ -n "$changed_files" ]]; then
  printf '%s\n' "$changed_files" | sed 's/^/- `/' | sed 's/$/`/'
else
  printf '_None._\n'
fi
