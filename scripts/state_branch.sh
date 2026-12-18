#!/usr/bin/env bash
# Single-writer state branch: code stays in main; only a verified compact projection
# is replaced. Every research receipt is inside the new snapshot or verified cold archive.
set -euo pipefail
mode="${1:?mode}"
# GitHub metadata is an approximate repository-size measurement in KiB.
# Do not delete evidence or silently exceed the operational guard.
repo_kib="$(gh api "repos/$GITHUB_REPOSITORY" --jq .size)"
if [[ ! "$repo_kib" =~ ^[0-9]+$ ]]; then echo "Unverified repository size"; exit 1; fi
if (( repo_kib >= 786432 )); then echo "Repository exceeds 768 MiB guard; archive/GC review required"; exit 1; fi
dir="$RUNNER_TEMP/apex-state"
mkdir -p "$dir"
old="$(git ls-remote origin refs/heads/state | cut -f1)"
if [[ -n "$old" ]]; then
  git fetch --depth=1 origin "$old"
  git archive FETCH_HEAD | tar -x -C "$dir"
fi
python scripts/compact.py --state "$dir"
case "$mode" in
  market) python -m apex.run --mode market --state "$dir" ;;
  research) python -m apex.run --mode research --state "$dir" --cells 3 --trials 48 ;;
  archive) python -m apex.backfill --state "$dir" ;;
  *) exit 2 ;;
esac
python -m apex.operations --action record --state "$dir" --mode "$mode"
python scripts/compact.py --state "$dir"
python scripts/verify_state.py "$dir"
remote="$(git remote get-url origin)"
# checkout action injects auth header in repository-local config. Copy header
# without echoing; never store it in project state or a tracked file.
auth="$(git config --local --get-all http.https://github.com/.extraheader || true)"
git -C "$dir" init -q
git -C "$dir" config user.name "apex-state[bot]"
git -C "$dir" config user.email "apex-state[bot]@users.noreply.github.com"
git -C "$dir" add -A
git -C "$dir" commit -qm "APEX state snapshot $(date -u +%FT%TZ)"
# An explicit lease on the previous state branch prevents lost updates.
if [[ -n "$auth" ]]; then
  git -C "$dir" -c "http.https://github.com/.extraheader=$auth" push "$remote" HEAD:refs/heads/state --force-with-lease="refs/heads/state:$old"
else
  git -C "$dir" push "$remote" HEAD:refs/heads/state --force-with-lease="refs/heads/state:$old"
fi
