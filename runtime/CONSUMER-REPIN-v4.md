# Moving a consumer from runtime-v3 to runtime-v4

This file is for the maintainers of the repositories that consume the released runtime. It lists, in order, what
releasing `runtime-v4` takes and what each consumer changes. Nothing here has been done to a consumer repository.

## 1. Releasing runtime-v4 (this repository)

1. Merge the runtime v4 pull request and the pull request it builds on, so `main` carries the re-pinned `pins.json`,
   the sidecar packaging and the v4 evidence code. `site.yml` and the milestone-three job stage the released `runtime-v3`
   and refuse the new source pins until the re-pin in step 5, so before the release run `runtime-candidate-site.yml` once
   (inputs: the `runtime-build.yml` run and the `owned-runtime-ecl-oz-maxima-oz-<sha>` artifact of the merge commit). It runs the
   steps of `site.yml` (Quarto site, browser smoke tests, board and MathJax checks, native questions) and of
   `milestone-three.yml` with `--runtime-source` on that candidate instead of the release.
2. Run `runtime-release.yml` once on `main` with `tag = runtime-v4`. It builds the production profile
   (`ecl-oz-maxima-oz`), runs the whole acceptance, packages the runtime, compresses every runtime file once, verifies
   what a consumer decodes, and publishes these assets:
   * `maxima-runtime-v4.tar.gz` (the runtime exactly as `runtime-v3` shipped it: same file set, one tree)
   * `maxima-runtime-v4-sources.tar.gz` (complete corresponding source, licences, build recipe)
   * `maxima-runtime-v4-acceptance.json`
   * `maxima-runtime-v4-compressed.tar` (the `.gz` and `.br` sidecars of every runtime file, plus `sidecars.json`)
   * `maxima-runtime-v4.json` (the release record) and `SHA256SUMS`
3. The record `maxima-runtime-v4.json` carries `runtimeFiles` (each runtime file, its raw sha256 and bytes), and
   `compression` (settings, and for each file the `.gz` and `.br` size and sha256). The raw sha256 values are the
   ones the manifest already holds; the compressed files are only another encoding of the same bytes.
4. **Verify the released bytes before any re-pin.** `runtime-release.yml` rebuilds from source, so the release is a new build and
   what was measured on an earlier build run does not carry over. Dispatch `runtime-release-verify.yml` with `tag = runtime-v4`.
   It downloads the published assets and fails on any of: a `SHA256SUMS` mismatch; a record that disagrees with the manifest or
   with the runtime files; a sidecar that does not decode to the raw bytes; a manifest that does not name this commit's source
   pins and the declared ECL backport (upstream ECL #860 fix); a stacksecure restricted function that does not raise (STACK 4.15.0) or an answer that differs
   from `runtime-v3`; plot entry points, `mean` and the descriptive functions that answer differently from `runtime-v3`; any byte
   of the numeric, quadpack, slatec, integrate, limit, descriptive and answer-test probes (`probes-numeric.json`) that differs from
   `runtime-v3` unless `probes-numeric-accepted.json` names it with a reason; any of the 327 programs of the ctm-stack
   suites that differs; any deviation of the GC reproducer (1500 iterations at `GC_FREE_SPACE_DIVISOR` 10000); and an abort of the
   deep-recursion smoke probe (`mark-stack-probe.mjs`, depths 40 to 400; it passes with and without the ECL #860 backport, so it is not a
   check of that backport, which `ecl-mark-stack.yml` covers). Only when it is green is the release re-pinned.
5. Re-pin `runtime/release.json` in this repository to the new tag, record name and `recordSha256`
   (`sha256sum maxima-runtime-v4.json`). Until then `site.yml` and the milestone-three job stage the released
   `runtime-v3` against the new source pins and refuse it ("Owned runtime manifest does not identify the exact expected
   source pins"). That window is expected: do the re-pin in the next pull request, immediately after the release.
6. Update the version table in `site/licenses.qmd` and `THIRD-PARTY-NOTICES` (Maxima `5.50.0_88_g81ab11aba`, ECL 26.5.5).

## 2. ctm-stack (consumer of the runtime)

`math-exercise` has no runtime pin of its own; it gets the runtime through `ctm-stack`.

The literal edits below are scripted: `runtime/diagnostics/v4-study/repin-ctm-stack.py CTM_STACK_CHECKOUT RELEASE_FOLDER runtime-v3 runtime-v4`
rewrites the seven files that name the tag and `native/release.json` (it fails when a file no longer names the old tag, so
a changed consumer is reviewed rather than skipped). The study workflow `runtime-v4-ctm.yml` applies it to a scratch checkout
and runs ctm-stack's native suites on the result. Workflows, texts, goldens and the two data files below stay manual.

All places below name `runtime-v3` today and change to `runtime-v4`:

* `_extensions/ctm-stack/native/release.json`: `tag`, `record`, `recordSha256`.
* `_extensions/ctm-stack/stage-native.py`: the asset names (`maxima-runtime-v3.tar.gz`, `...-sources.tar.gz`), the
  check `record['tag'] != 'runtime-v3'`, the SOURCE-OFFER text (release URL, source archive, its sha256) and the
  `runtimeTag` written into the staged spec. The profile check `ecl-oz-maxima-oz` stays.
* `_extensions/ctm-stack/native/node-runtime.mjs`, `browser-package.js`, `browser-worker.js`: the `runtimeTag` check
  (`'runtime-v3'`), and in `node-runtime.mjs` the `stackLibraryVersion` literal. The STACK library version is that of the
  pinned STACK source, so it only changes with a STACK bump.
* `_extensions/ctm-stack/ctm_stack_native.py` (`native/runtime-v3` package path and messages),
  `ctm-stack.lua` and `backends/maxima.js` (the URL directory `runtime-v3/` the page loads the runtime from).
* Workflows `site.yml`, `native-questions.yml`, `native-foundation.yml`: the `gh release download runtime-v3` lines,
  step names, the Pages measurement path `.../runtime-v3/`.
* Texts and tests that say "runtime-v3" or "Maxima 5.49": `docs/*.qmd`, `native/README.md`, `CHANGELOG.md`, goldens.
* Data derived from the stock Maxima of the runtime: `native/maxima-globals.json` and `native/compiler-data.json`
  (their comments say stock Maxima 5.46 / runtime-v3). Regenerate both from the v4 runtime, in the same pull request as the re-pin
  (`boundp`/`fboundp` symbols of `:maxima` after STACK start-up; this repository's study workflow prints the
  difference between the two runtimes' symbols so a reviewer can see what changed before regenerating).
  `maxima-globals.json` lists the names a question may not give an array or an ordering (`libraryNames`: functions, macros and arrays
  the runtime defines) and the variables it binds. The v4 runtime defines or autoloads 23 functions that runtime-v3 did not (the
  permutation functions `perms`, `permp`, `permute`, `perm_*`, `cyclep`, `apply_cycles`, `random_perm`, and `sinc`, `has_key`,
  `at_difference`), and binds two variables (`ask_hide_prompt`, `file_search_ignore_dirs`) that it did not.
  `runtime/diagnostics/v4-study/regenerate-globals.mjs maxima-globals.json old-symbols.json new-symbols.json out.json` adds exactly the
  names that the new runtime defines or autoloads (a symbol that is `fboundp`, or has an autoload or `mfexpr*` property) and removes
  those only the old runtime had, in the file's own layout, and prints what it added and removed; the study workflow runs it on the
  candidate and prints the diff. The comment text of the file, which names runtime-v3, is edited by hand.
* The share directory inside the runtime is named after the Maxima version: `share/maxima/5.50.0_88_g81ab11aba/`
  (v3: `branch_5_49_base_90_g813903d33`). A consumer must take paths from the manifest, never a literal.

### What the ctm-stack suites showed on the v4 candidate (study run 49046178763, candidate of 632cd71)

Run against the first v4 build, the ctm-stack native suites on `main` failed for three reasons; two are changes in the consumer
and the third was a runtime defect, fixed here. (The `learner-source` suite, whose list of the runtime's short names lacked
`cv` and `km` on that build, passes once the statistics package loads again: both names are defined by `descriptive`.)

1. **Consumer, worker output.** The v4 runtime writes one line, `;;; Loading #P"/maxima-limits.fas"`, to its process output while
   it starts: ECL's default is a verbose load, one function of the limits module is called during start-up, and the global is
   switched off only afterwards (after start-up `*load-verbose*` is false, and later loads print nothing; the study shows this
   for integration, solve and limits). No startup file can run earlier, so the runtime cannot suppress the line. A Node
   worker's console output is piped into the parent's standard output, which ctm-stack uses for its protocol, so the first
   reply of every worker began with that line and `json.loads` failed (php-parity, producer-integration, families,
   python-integration, python-budget, render-card, render-python-card, card-browser, default-maxima-staging,
   equiv-build-check). The edit: create the worker with `stdout: true, stderr: true` and pipe both streams to the parent's standard
   error, `child.stdout?.pipe(process.stderr, {end: false})` and the same for `child.stderr` (`native/node-session.mjs`; the optional
   call keeps the test double of `measure-deadline.test.mjs`, which has no output streams, working). The streams are forwarded, not
   discarded with `resume()`, so a fatal message of the worker (an abort, an out-of-memory report) still reaches the parent's
   log; `runtime/diagnostics/v4-study/test-consumer-patch.py` runs a real worker and checks that such a message arrives there and
   that the protocol channel stays empty. `runtime/diagnostics/v4-study/consumer-patch.py` applies it and the
   edit in item 2 to a scratch checkout; the study workflow runs the suites with it.
2. **Consumer, `result-channel` and `test_learner_faults.py`.** The test provokes a Lisp condition with `gramschmidt(matrix([1,0],[0,1]),"error")`. On
   Maxima 5.50 that call no longer raises a condition (native replay: `ctm_classified_errcatch` returns `["ok",...]`). A call that
   still does is `invert(1)` (native replay: `["internal"]`, "In function CAR, the value of the first argument is 1 which is not of
   the expected type LIST"). Change the trigger in `tests/native/result-channel.test.mjs` and in `tests/native/test_learner_faults.py` (two tests of php-parity use
   it); the classification code is unchanged.
3. **Runtime, fixed.** One of 300 sampled questions (HELM 36.2.3.2 task1, which calls `mean`) went from pass to "Maxima could not
   evaluate the question program". `descriptive.mac` of Maxima 5.50 loads the draw package unless draw already has a version, and
   the port's `draw.lisp` begins by loading the plot module this runtime does not ship, so STACK's start-up load of the statistics
   package failed and `mean`, `std`, `median`, `lbfgs` and the inference functions stayed undefined (the symbol comparison of the
   study lists them). The startup adapter now makes `load("draw")`, and the load of every other file under `share/draw` (`grcommon`, `gnuplot`, `picture`, `vtk`, `wbd`, `drawutils`, `worldmap`; `picture` would otherwise redefine the stubbed `read_xpm`, which reads files, and `gnuplot` the file-writing draw functions), return without reading the file (a version put on draw does not last: the
   library's reset, `kill(allbut [functions])`, removes it); draw and plot functions stay stubs (`runtime/build/test-no-plot-draw.py`).

### The one session setting the older STACK pin needs

Maxima 5.50 refuses a declaration that the older STACK pin (`10d3233...`) makes: the noun operators `nounand`, `nounor` and `nouneq` are
declared both left- and right-associative, and 5.50 lists that pair in `*inconsistent-declarations*` (the error "declare: inconsistent
declaration"; 5.49 accepted it). For that pin only, `runtime/precompiled/older_stack_compat.py` makes a session remove the two
associativity pairs from `*inconsistent-declarations*` before STACK loads. This **modifies a Maxima variable at run time**; no Maxima
byte and no STACK byte changes, the newer pin and every runtime shipped to a consumer are untouched, and the test
`runtime/precompiled/test-older-stack-compat.py` (run in `runtime-build.yml` against the native Maxima of the build) shows the declaration
failing without it and loading with it. A consumer that runs the older pin needs the same line.

### What the study compared, and what it did not

The replay of the 316 captured programs compared each program's result on `runtime-v3` and on the candidate byte for byte. The sample
run (300 sampled questions of the HELM corpus, the same sample on both runtimes) compared the state of each question (passed, failed to
run, failed its test, not built) and nothing else: `compare-measure.py` compares states, not scores or feedback text. "No grade changed"
therefore holds for those 316 programs and those 300 states, and for the probes of `probes-numeric.json`; it was not shown for the whole
corpus, and the 2691-question measurement was not run. `runtime-release-verify.yml` repeats the program replay and the probe comparison on
the released bytes.

### `default-maxima-staging` and its exit status 99

In the ctm-stack suite run of the study, `default-maxima-staging` ends with status 99 on `runtime-v3` and on the candidate alike. 99 is not
a test result: `ctm-suites.sh` gives a suite that passed but printed a `SKIPPED` line the status 99 (`SKIPFAIL`). The skipped test is
`tests/test_stage_native.py:46`, which "needs the runtime-v3 release files in .cache/release"; the study stages the runtime it measures
directly and does not download that release into ctm-stack's `.cache`. After the re-pin the test has its release files and is not skipped.

### Using the compressed sidecars (bytes only)

Each runtime file `F` is also published as `F.gz` (gzip -9) and `F.br` (brotli quality 11, window 24) inside
`maxima-runtime-v4-compressed.tar`, beside the unchanged raw file. A page that wants fewer bytes on the wire:

1. serves `F.br` (or `F.gz` where brotli is not wanted) as static files with the decoder in the page, never from a CDN
   at run time (offline exam pages must keep working);
2. decodes with a brotli decoder shipped by the consumer (for example a WebAssembly brotli decoder; the runtime does
   not ship one) or `DecompressionStream('gzip')`;
3. compares the sha256 of the decoded bytes with the raw sha256 in the manifest before use. A mismatch is a hard
   error, not a fallback to something else.

Static hosts that already send `Content-Encoding: br` for the raw files need none of this.

### Native builds of Maxima for the same sources

A stock native Maxima built from the same sources with ECL 26.5.5 compiles translated Maxima code with its C compiler and then
enforces the declared types: a `block([simp], ...)` of translated code fails with "The constant value $SIMP is not a BOOLEAN".
The Wasm runtime has only the bytecodes compiler and is not affected. A consumer that replays programs on a native build of
the same sources must install the bytecodes compiler (`runtime/build/native-init/maxima-init.lisp`); the precompiled STACK
adapter in this repository removes the boolean hints during translation for the same reason. Maxima 5.50 also names the
translator's first-call warning tag `$punt_nil` where 5.49 used `punt-nil`.

## 3. STACK bump (separate)

STACK 4.15.0 is a separate change: `stack-files.json` gains `stacksecure.lisp` (loaded last by `stackmaxima.mac`),
`ntrigloc.mac` and the other new files, and the STACK pin in the consumer moves. See the pull request for the
check that STACK 4.15.0's library starts on the v4 runtime and that its restricted functions raise an error.

## 4. Order

0. before the release, `runtime-candidate-site.yml` on the candidate; 1. release runtime-v4 here; 2. **verify the release**
(`runtime-release-verify.yml`, tag `runtime-v4`, must be green); 3. re-pin `runtime/release.json` here, in a pull request whose
description cites the run id of that green `runtime-release-verify.yml` run (a re-pin without it is not reviewed); 4. one ctm-stack
pull request that carries both the re-pin and the regenerated Maxima data files (`regenerate-globals.mjs`; the data-files item of section 2 is
part of this pull request, not a later one), and that can run its own `native-questions` workflow against the new
release before merging; 5. optional: sidecar decoding in the consumer; 6. STACK bump.

### If verification fails after the tag is published

Do not re-pin anything: `runtime/release.json` and every consumer stay on `runtime-v3`. Withdraw the release, or mark it as a
pre-release so that no consumer picks it up as the latest one. Fix the cause in this repository, and publish the fix as
`runtime-v5` with a fresh run of `runtime-release.yml` and a fresh `runtime-release-verify.yml`. A published tag is never moved,
deleted and re-created, and its assets are never replaced: the tag, its `SHA256SUMS` and the record that consumers pin must keep
naming the same bytes. The version number is skipped rather than reused.
