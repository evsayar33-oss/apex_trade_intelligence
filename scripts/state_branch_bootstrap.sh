#!/usr/bin/env bash
set -euo pipefail
if [[ -d "$RUNNER_TEMP/apex-state" ]]; then
  mv "$RUNNER_TEMP/apex-state" "$RUNNER_TEMP/apex-state-first"
fi
bash scripts/state_branch.sh research
if [[ -d "$RUNNER_TEMP/apex-state" ]]; then
  mv "$RUNNER_TEMP/apex-state" "$RUNNER_TEMP/apex-state-second"
fi
bash scripts/state_branch.sh archive
