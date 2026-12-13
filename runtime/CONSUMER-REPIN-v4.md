# Moving a consumer from runtime-v3 to runtime-v4

This file is for the maintainers of the repositories that consume the released runtime. It lists, in order, what
releasing `runtime-v4` takes and what each consumer changes. Nothing here has been done to a consumer repository.

## 1. Releasing runtime-v4 (this repository)

1. Merge the runtime v4 pull request and the pull request it builds on, so `main` carries the re-pinned `pins.json`,
   the sidecar packaging and the v4 evidence code.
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
4. Re-pin `runtime/release.json` in this repository to the new tag, record name and `recordSha256`
   (`sha256sum maxima-runtime-v4.json`). Until then `site.yml` and the milestone-three job stage the released
   `runtime-v3` against the new source pins and refuse it ("Owned runtime manifest does not identify the exact expected
   source pins"). That window is expected: do the re-pin in the next pull request, immediately after the release.
5. Update the version table in `site/licenses.qmd` and `THIRD-PARTY-NOTICES` (Maxima `5.50.0_88_g81ab11aba`, ECL 26.5.5).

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
  (their comments say stock Maxima 5.46 / runtime-v3). Regenerate both from the v4 runtime
  (`boundp`/`fboundp` symbols of `:maxima` after STACK start-up; this repository's study workflow prints the
  difference between the two runtimes' symbols so a reviewer can see what changed before regenerating).
* The share directory inside the runtime is named after the Maxima version: `share/maxima/5.50.0_88_g81ab11aba/`
  (v3: `branch_5_49_base_90_g813903d33`). A consumer must take paths from the manifest, never a literal.

### What the ctm-stack suites showed on the v4 candidate (study run 49046178763, candidate of 632cd71)

Run against the first v4 build, the ctm-stack native suites on `main` failed for four reasons; three are changes in the consumer
and the fourth was a runtime defect, fixed here.

1. **Consumer, worker output.** The v4 runtime writes one line, `;;; Loading #P"/maxima-limits.fas"`, to its process output while
   it starts: ECL's default is a verbose load, one function of the limits module is called during start-up, and the global is
   switched off only afterwards (after start-up `*load-verbose*` is false, and later loads print nothing; the study shows this
   for integration, solve and limits). No startup file can run earlier, so the runtime cannot suppress the line. A Node
   worker's console output is piped into the parent's standard output, which ctm-stack uses for its protocol, so the first
   reply of every worker began with that line and `json.loads` failed (php-parity, producer-integration, families,
   python-integration, python-budget, render-card, render-python-card, card-browser, default-maxima-staging,
   equiv-build-check). The edit: create the worker with `stdout: true, stderr: true` and call `child.stdout?.resume()` and
   `child.stderr?.resume()` (`native/node-session.mjs`; the optional call keeps the test double of `measure-deadline.test.mjs`, which has no
   output streams, working). `runtime/diagnostics/v4-study/consumer-patch.py` applies it and the
   edit in item 3 to a scratch checkout; the study workflow runs the suites with it.
2. **Consumer, `learner-source`.** `RUNTIME_SHORT_NAMES` in `question-engine.js` lists the names of at most two characters that
   the runtime defines. The v4 runtime no longer defines `cv` and `km`; the list becomes
   `JF at cf dv ed ev gd go is lg ln mi op pi`. (Names that are not defined are harmless to a learner either way; the test
   keeps the list equal to the runtime.)
3. **Consumer, `result-channel` and `test_learner_faults.py`.** The test provokes a Lisp condition with `gramschmidt(matrix([1,0],[0,1]),"error")`. On
   Maxima 5.50 that call no longer raises a condition (native replay: `ctm_classified_errcatch` returns `["ok",...]`). A call that
   still does is `?car(1)` (native replay: `["internal"]`, "In function CAR, the value of the first argument is 1 which is not of
   the expected type LIST"). Change the trigger in `tests/native/result-channel.test.mjs` and in `tests/native/test_learner_faults.py` (two tests of php-parity use
   it); the classification code is unchanged.
4. **Runtime, fixed.** One of 300 sampled questions (HELM 36.2.3.2 task1, which calls `mean`) went from pass to "Maxima could not
   evaluate the question program". `descriptive.mac` of Maxima 5.50 loads the draw package unless draw already has a version, and
   the port's `draw.lisp` begins by loading the plot module this runtime does not ship, so STACK's start-up load of the statistics
   package failed and `mean`, `std`, `median`, `lbfgs` and the inference functions stayed undefined (the symbol comparison of the
   study lists them). The startup adapter now gives draw the version that `draw.lisp` itself sets; draw and plot functions stay
   stubs (`runtime/build/test-no-plot-draw.py`).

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

1. release runtime-v4 here; 2. re-pin `runtime/release.json` here; 3. ctm-stack re-pin pull request (can run its own
`native-questions` workflow against the new release before merging); 4. regenerate the Maxima data files; 5. optional:
sidecar decoding in the consumer; 6. STACK bump.
