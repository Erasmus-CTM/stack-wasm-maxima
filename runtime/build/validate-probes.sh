#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
cd "$root"
output="$root/.cache/runtime-build/validation"
mkdir -p "$output"
python scripts/milestone-one/prepare.py
for candidate in deployed owned; do
  run_exit=0
  compare_exit=0
  if [[ "$candidate" == owned ]]; then
    export CTM_MAXIMA_RUNTIME_SOURCE="$root/.cache/runtime-build/artifact"
    unset CTM_DEPLOYED_DRIFT
  else
    # The deployed site is third-party and can change at any time. Its files are
    # served as found, the drift is recorded, and nothing here fails the build.
    unset CTM_MAXIMA_RUNTIME_SOURCE
    export CTM_DEPLOYED_DRIFT=informational
  fi
  export MILESTONE_ONE_REPORT_ROOT="$output/m1-$candidate-report"
  if [[ "$candidate" == owned ]]; then
    node scripts/milestone-one/run.mjs
    python scripts/milestone-one/compare.py
  else
    node scripts/milestone-one/run.mjs || run_exit=$?
    python scripts/milestone-one/compare.py || compare_exit=$?
  fi
  mkdir -p "$output/m1-$candidate"
  cp test-results/milestone-one/* "$output/m1-$candidate/"
  if [[ "$candidate" == owned ]]; then
    cp "$MILESTONE_ONE_REPORT_ROOT/latest.json" "$output/m1-$candidate/comparison.json"
  else
    cp "$MILESTONE_ONE_REPORT_ROOT/latest.json" "$output/m1-$candidate/comparison.json" || true
    python runtime/build/deployed_comparison.py "$output/m1-$candidate" "$run_exit" "$compare_exit"
  fi
done
unset CTM_DEPLOYED_DRIFT
