#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Measure the committed question sample (measure-sample.json) with ctm-stack's own scripts/measure on one staged runtime package.
# usage (working directory: a ctm-stack checkout with ctm-dependencies installed): ctm-measure.sh SAMPLE.json PACKAGE STACK_SOURCE OUT_DIR
# OUT_DIR gets requests.jsonl and dyn-0.jsonl, dyn-1.jsonl in the layout scripts/measure/compare.py and compare-measure.py read.
set -euo pipefail
sample=$1; package=$(cd "$2" && pwd); stack=$(cd "$3" && pwd); out=$4
here=$(cd "$(dirname "$0")" && pwd)
: "${CTM_CHECKERS_EXTENSION:?}" "${CTM_CHECKERS_SOURCE:?}"
export CTM_STACK_NATIVE_PACKAGE=$package
python3 "$here/sample-keys.py" layout "$sample" "$out" --stack "$stack" --checkers "$CTM_CHECKERS_SOURCE" --ctm-stack .
out=$(cd "$out" && pwd)
python3 scripts/measure/mkrequests.py _extensions/ctm-stack/native "$CTM_CHECKERS_EXTENSION" "$out" "$out/FILES.json"
python3 - "$out" <<'PY'
import json, sys
out = sys.argv[1]
with open(out + '/requests.jsonl') as src, open(out + '/run.jsonl', 'w') as dst:
    for line in src:
        if 'request' in json.loads(line):
            dst.write(line)
PY
wc -l "$out/requests.jsonl" "$out/run.jsonl"
node scripts/measure/dyn.mjs "$out/run.jsonl" "$out/dyn-0.jsonl" 0 2 > "$out/dyn-0.log" 2>&1 &
first=$!
node scripts/measure/dyn.mjs "$out/run.jsonl" "$out/dyn-1.jsonl" 1 2 > "$out/dyn-1.log" 2>&1 &
second=$!
status=0
wait "$first" || status=$?
wait "$second" || status=$?
for log in "$out/dyn-0.log" "$out/dyn-1.log"; do tail -n 3 "$log"; done
cat "$out"/dyn-*.jsonl | wc -l
exit "$status"
