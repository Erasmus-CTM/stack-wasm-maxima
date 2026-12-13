#!/bin/sh
# SPDX-License-Identifier: AGPL-3.0-or-later
# Like upstream-bundle/run-wasm.sh (same deep-wasm.lisp, one Node process per depth), for a pinned ECL that needs more C stack per level of
# recursion than ECL's default limit of 32 MB allows (the ECL of runtime-v4 overflows it at depth 142, before any mark-stack overflow).
# Usage: run-wasm-deep.sh BUILD_BIN_DIR FIRST LAST STEP [C_STACK_BYTES]
# With C_STACK_BYTES the ECL limit is raised first ((ext:set-limit 'ext:c-stack N)); Node runs with a 195 MB stack.
# Exit 1 if any depth aborted with "Unexpected mark stack overflow", 0 if none did, 2 on any other failure. A depth that reaches the
# C stack limit is reported as "stack limit" and stops the sweep (it is a Lisp condition, not a mark-stack abort); the exit status then
# follows the aborts found below that depth.
set -u
bin=${1:?usage: run-wasm-deep.sh BUILD_BIN_DIR FIRST LAST STEP [C_STACK_BYTES]}
first=${2:?}
last=${3:?}
step=${4:?}
cstack=${5:-}
here=$(cd "$(dirname "$0")" && pwd)
def=$(grep -v '^;' "$here/upstream-bundle/deep-wasm.lisp")
raise=
[ -n "$cstack" ] && raise="(ext:set-limit 'ext:c-stack $cstack)"
log=$(mktemp)
trap 'rm -f "$log"' EXIT
ulimit -s unlimited 2>/dev/null
aborts=0
completed=0
d=$first
while [ "$d" -le "$last" ]; do
  node --stack-size=200000 "$bin/ecl.js" --norc --eval "${raise:-nil}" --eval "$def" \
    --eval "(format t (if (= (deep $d) (/ (* $d (1+ $d)) 2)) \"CTM-OK~%\" \"CTM-WRONG~%\"))" \
    --eval '(ext:quit)' >"$log" 2>&1
  if grep -q 'Unexpected mark stack overflow' "$log"; then
    echo "depth $d: Unexpected mark stack overflow ($(grep CTM-ROOTS "$log" | tail -n 1))"
    [ "$aborts" -eq 0 ] && grep -E '^Unexpected|^RuntimeError|^ +at libecl' "$log" | head -n 12
    aborts=$((aborts + 1))
  elif grep -q CTM-OK "$log"; then
    completed=$((completed + 1))
    echo "depth $d: completed"
  elif grep -q 'STACK-OVERFLOW' "$log"; then
    echo "depth $d: stack limit (C stack, a Lisp condition): $(grep -a 'C-STACK overflow' "$log" | head -n 1)"
    break
  else
    echo "depth $d: did not complete"
    grep -v CTM-ROOTS "$log" | head -n 20
    exit 2
  fi
  d=$((d + step))
done
echo "$aborts aborting depths and $completed completed depths in $first..$last step $step (wasm)"
[ "$aborts" -eq 0 ]
