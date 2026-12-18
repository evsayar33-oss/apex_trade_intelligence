#!/usr/bin/env bash
# Single workflow/concurrency group; recover overdue modes after a real trigger.
# A successful GitHub step is not a successful data observation.
set -euo pipefail
primary="${1:?mode}"
bash scripts/state_branch.sh "$primary"
for mode in market research archive; do
  [[ "$mode" == "$primary" ]] && continue
  due="$(python -m apex.operations --action due --state "$RUNNER_TEMP/apex-state" --mode "$mode")"
  if [[ "$due" == yes ]]; then
    # Previous state already committed with CAS lease; use a fresh checkout for each write.
    rm -rf "$RUNNER_TEMP/apex-state"
    bash scripts/state_branch.sh "$mode"
  fi
done
