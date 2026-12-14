#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Run ctm-stack's native suites (the steps of its native-questions workflow that need the runtime) against a staged runtime package,
# one after the other, whatever fails. Nothing here changes ctm-stack: this is its own commands with a result line for each.
# usage (working directory: a ctm-stack checkout with ctm-dependencies installed): ctm-suites.sh PACKAGE STACK_SOURCE OUT_DIR [equiv]
# Writes OUT_DIR/suites.tsv (name, exit status, seconds) and OUT_DIR/logs/<name>.log. Exit status 0 even when a suite failed.
set -uo pipefail
package=$(cd "$1" && pwd); stack=$(cd "$2" && pwd); out=$3; equiv=${4:-}
mkdir -p "$out/logs" "$out/evidence"; out=$(cd "$out" && pwd)
: "${CTM_CHECKERS_EXTENSION:?ctm-dependencies sets it}"
: "${CTM_LIBS_EXTENSION:?}" "${CTM_CHECKERS_SOURCE:?}"
: > "$out/suites.tsv"
export CTM_STACK_NATIVE_PACKAGE=$package CTM_STACK_SOURCE=$stack CTM_CHECKERS_FOLDER=$CTM_CHECKERS_EXTENSION
tmp=${RUNNER_TEMP:-/tmp}/ctm-suites; mkdir -p "$tmp"

suite() { # suite NAME COMMAND...  (the command runs in a subshell; a SKIPPED line in its output counts as a failure when SKIPFAIL is set)
  local name=$1; shift
  local started=$SECONDS status=0
  echo "::group::$name"
  ( set -o pipefail; "$@" 2>&1 | tee "$out/logs/$name.log" ) || status=$?
  if [ "$status" = 0 ] && [ -n "${SKIPFAIL:-}" ] && grep -q SKIPPED "$out/logs/$name.log"; then status=99; echo "a test was skipped"; fi
  echo "::endgroup::"
  printf '%s\t%s\t%s\n' "$name" "$status" "$((SECONDS - started))" >> "$out/suites.tsv"
  [ "$status" = 0 ] || echo "::warning::suite $name exited with $status"
}

admission() { # the learner-source and equivalence tests read the checker library's admission files
  python3 - "$1" <<'PY'
import json, os, sys, zipfile
folder = os.environ['CTM_CHECKERS_EXTENSION']
d = json.load(open(folder + '/checkers.json'))
os.makedirs(sys.argv[1], exist_ok=True)
with zipfile.ZipFile(os.path.join(folder, d['parts']['stack']['wheel'])) as z:
    for f in ('admission.js', 'admission-data.json'):
        open(os.path.join(sys.argv[1], f), 'wb').write(z.read('ctm_checkers/stack/' + f))
PY
}

parity_tests="tests/native/test_php_parity_frontend.py tests/native/test_php_parity_engine.py tests/native/test_php_parity_batch3.py tests/native/test_php_parity_choice.py tests/native/test_php_parity_inputs.py tests/native/test_php_parity_allowwords.py tests/native/test_options_oracle.py tests/native/test_native_teacher_code_runtime.py tests/native/test_php_parity_text_inputs.py tests/native/test_php_parity_parsons.py tests/native/test_php_parity_units.py tests/native/test_php_parity_batch9.py tests/native/test_learner_faults.py"
[ -n "$equiv" ] && parity_tests="$parity_tests tests/native/test_php_parity_equiv.py tests/native/test_equiv_input.py tests/native/test_equiv_answertests.py"

SKIPFAIL=1 suite default-maxima-staging python3 -m pytest -q -rs tests/test_stage_native.py tests/test_render.py \
  -k "sympy_approvals or default_maxima or default_is_announced or student_export or failed_staging or tarball or download or archive or deployed_seeds_first"
suite deployed-seeds python3 tests/native/deployed-seeds.py --checkers "$CTM_CHECKERS_EXTENSION" --runtime "$package" --sources "$CTM_CHECKERS_SOURCE/examples/stack" --stack-source "$stack" --seeds 3 --output "$out/evidence/deployed-seeds.json"
SKIPFAIL=1 suite php-parity python3 -m pytest -q -rs $parity_tests
suite compiler-invariants-pytest python3 -m pytest -q tests/native/test_prt_compiler.py tests/native/test_compiler_frontend.py tests/native/test_include_resolver.py tests/native/test_host_sympy.py tests/native/test_deployed_seeds.py
for t in author-compiler measure-deadline pin card-adapter question-engine parsons python-checker; do
  suite "node-$t" node "tests/native/$t.test.mjs"
done
suite author-safety node tests/native/author-safety.test.mjs
admission "$tmp/admission"
suite learner-source env CTM_ADMISSION_ROOT="$tmp/admission" node tests/native/learner-source.test.mjs
suite author-scope node tests/native/author-scope.test.mjs
suite author-isolation node tests/native/author-isolation.test.mjs
suite result-channel node tests/native/result-channel.test.mjs
if [ -n "$equiv" ]; then
  suite equiv-session node tests/native/equiv-session.test.mjs
  suite equiv-build-check node tests/native/equiv-build-check.test.mjs
  admission "$tmp/admission-equiv"
  suite equiv-language python3 scripts/make-equiv-language.py --check
  suite equiv-engine env CTM_ADMISSION_ROOT="$tmp/admission-equiv" node tests/native/equiv-engine.test.mjs
  suite equiv-client node tests/native/equiv-client.test.mjs
fi
python3 -c 'import json,runpy; print(json.dumps(runpy.run_path("tests/native/test_prt_compiler.py")["programs"]()))' > "$out/evidence/python-prt-input.json"
suite function-security node tests/native/function-security.mjs "$package" "$out/evidence/function-security.json"
suite exact-replay node tests/native/exact-replay.mjs "$package" "$out/evidence/exact-replay.json"
suite prt-audit node tests/native/prt-audit.mjs "$package" "$out/evidence/python-prt-input.json" "$out/evidence/python-prt-native.json"
suite continuation-input python3 tests/native/continuation-audit.py "$out/evidence/continuation-input.json"
suite continuation-audit node tests/native/continuation-audit.mjs "$package" "$out/evidence/continuation-input.json" "$out/evidence/continuations.json"
suite upstream-adversarial python3 tests/native/oracle/run-adversarial.py --stack-source "$stack" --runtime "$package" --output "$out/evidence/upstream"
suite producer-integration python3 tests/native/producer-integration.py --checkers "$CTM_CHECKERS_EXTENSION" --runtime "$package" --xml "$CTM_CHECKERS_SOURCE/examples/stack/polynomial-expansion.xml" --output "$out/evidence/producer.json"
suite families python3 tests/native/families.py --checkers "$CTM_CHECKERS_EXTENSION" --runtime "$package" --sources "$CTM_CHECKERS_SOURCE/examples/stack" --output "$out/evidence/families.json"
suite python-integration python3 tests/native/python-integration.py --checkers "$CTM_CHECKERS_EXTENSION" --runtime "$package" --sources "$CTM_CHECKERS_SOURCE/examples/stack" --output "$out/evidence/python-integration.json"
suite python-budget python3 tests/native/python-budget.py --checkers "$CTM_CHECKERS_EXTENSION" --runtime "$package" --sources "$CTM_CHECKERS_SOURCE/examples/stack" --output "$out/evidence/python-budget.json"
suite render-card python3 tests/native/render-card.py --libs "$CTM_LIBS_EXTENSION" --checkers "$CTM_CHECKERS_EXTENSION" --runtime "$package" --xml "$CTM_CHECKERS_SOURCE/examples/stack/polynomial-expansion.xml" --output "$tmp/card-project"
suite render-python-card python3 tests/native/render-python-card.py --libs "$CTM_LIBS_EXTENSION" --checkers "$CTM_CHECKERS_EXTENSION" --runtime "$package" --sources "$CTM_CHECKERS_SOURCE/examples/stack" --output "$tmp/python-card-project"
suite card-browser-chromium python3 tests/native/card-browser.py "$tmp/card-project" "$out/evidence/card-chromium.json" --browser chromium
suite python-card-browser-chromium python3 tests/native/python-card-browser.py "$tmp/python-card-project" "$out/evidence/python-card-chromium.json" --browser chromium
echo; column -t -s "$(printf '\t')" "$out/suites.tsv"
exit 0
