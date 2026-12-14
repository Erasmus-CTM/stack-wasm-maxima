# Production selection and historical compiler experiments

The runtime-v3 release registered `ecl-oz-maxima-oz` as production, retaining explicit legacy comparator choices. See [selection results](../../measurements/2026-10-25-maxima-oz-selection/README.md), the [collector repair](../../measurements/2026-10-25-maxima-oz-selection/gc-root-cause/README.md), and [release acceptance](PRODUCTION-ACCEPTANCE.md). The original experimental notes below describe earlier revisions.

# Scoped ECL compiler experiments â€” local draft

This experiment is stacked on [PR9](https://github.com/Erasmus-CTM/stack-wasm-maxima/pull/9),
whose two cold builds and independent artifact review passed in
[run 39926639402](https://github.com/Erasmus-CTM/stack-wasm-maxima/actions/runs/39926639402).
Full compiler-experiment CI and independent review are pending. There is no
measured optimization benefit and no selected replacement runtime.

runtime-v4 carries one declared source change in every profile, the backport of the upstream fix for ECL #860
(`ECL-ROOT-OVERLAY.md`; it concerns the collector's mark stack, not the compiler passes). The pinned ECL already links with
the pass list `flatten,spill-pointers,simplify-locals-notee-nostructure,vacuum,coalesce-locals,reorder-locals,strip-debug`
(`pinnedEclGcPasses` in `compiler-profiles.json`), so the comparison profiles
`baseline`, `ecl-oz` and `ecl-o2` flatten before they spill as well. The compiler evidence
requires that list in the configure output and in the executed Binaryen run. Evidence
recorded for runtime-v3 (plain `--spill-pointers`) does not apply to this pin.

The capability inventory, source pins, mathematical sources, STACK sources,
startup adapter and Lisp optimization policy stay the same for all profiles.
The port's unchanged Makefile's standalone `ecl-emscripten` target receives
`EMCC_CFLAGS` only in its own subprocess. The override is unset before compiling
Maxima main and all eight optional modules. No ECL configure patch is carried.

| Profile | Injected ECL target flags | Actual ECL core C expected | Actual generated ECL Lisp C expected | Actual generated Maxima C expected |
|---|---|---|---|---|
| baseline | none | `-O0` | `-O2` | `-O2` |
| ecl-oz | `-Oz` | `-Oz` | `-Oz` | `-O2` |
| ecl-o2 | `-O2` | `-O2` | `-O2` | `-O2` |

ECL's pinned wasm32 configuration intentionally appends `-O0`: its source
comment says nonzero levels seemed slower with Binaryen's spill-pointers pass.
Both candidates can therefore regress. The injection also affects ECL target
link invocations; this is an ECL target experiment, not a claim that every Wasm
component uses one optimization level. Original configure flags and installed
target-info remain unchanged and are preserved alongside the effective traces.

The experimental `ecl-oz-maxima-oz` profile also sets `gcSpillPasses`. Plain
`--spill-pointers` spills only pointer locals live after a call; a pointer
waiting on the Wasm value stack for an enclosing call stays invisible to the
collector, which caused the source validation failure recorded in
`measurements/2026-10-25-maxima-oz-selection/gc-root-cause/`. The profile's
injected flags add `-sBINARYEN_EXTRA_PASSES=flatten,spill-pointers,...`, which
Emscripten applies after the setting of the pinned ECL port, to the ECL, Maxima and compiled
STACK phases. Compiler evidence requires that exact contiguous sequence, after
the optimization passes and with no other spill pass, in the executed
`wasm-opt` argv of every delivered target. The standard profiles keep the
port's pass unchanged.

`EMCC_VERBOSE=1` records actual clang and wasm-opt subprocess commands without
debug mode's large retained temporary trees. `VERBOSE=1` exposes ECL core make
commands. Separate ECL and Maxima phase logs distinguish raw make/emcc argv
from effective clang flags after Emscripten appends `EMCC_CFLAGS`. Acceptance
derives its claims again from manifested snapshots, checks the installed
target-info bytes, all four named GC link fields, target links' stack/spill
settings, actual spill-pass execution, ECL core/generated-Lisp clang flags and
all observed generated Maxima unit flags. Missing evidence fails the trial.

Every cold profile retains the complete 22 probes at both STACK pins, native
browser 316, independent and same-source native replays with zero unaccepted
results, authored plot build diagnostic, direct plot diagnostics, warm reload
and the 100-call forced-GC/live-object/error-recovery smoke. Failed jobs retain
their logs and artifacts; the matrix does not cancel the other profiles and
never silently substitutes baseline flags.

After all three jobs pass, a separate runner verifies every delivered byte,
current source pins, exact current recipe inventory/bytes, compiler evidence,
acceptance hash binding, same run/attempt/head and exact native workload before
staging any comparison. It then measures all three accepted runtimes on that
same machine using the identical worker, gzip-6 policy, alternating trials and
cold/reload separation. Reports retain actual encodings/transfer bytes and
decoded runtime sizes. OS/process/filesystem warming remains uncontrolled;
two samples per mode are observations, not a statistical claim. Regressions
remain visible and no profile is promoted automatically.

The prior no-gnuplot PR owns its two-cold-build reproducibility report: ten
binaries differed in hash while all file sizes matched; the builds were
behavior equivalent in the tested corpus, not byte reproducible. This
matrix has one fresh build of each compiler profile. An authoritative compiler
comparison requires the same run and attempt for all profiles; rerun the whole
workflow if a retry would mix attempts.

Local validation covers accepted profiles and rejection of wrong/missing
effective flags, leaked Maxima flags, missing generated units, missing named
GC settings/spill execution, altered snapshots and rehashed fabricated claims.
It does not replace Ubuntu compilation, runtime parity or independent review.

Initial run 39936262034 retained a fixture-selection failure: the Oz/O2 jobs
correctly rejected synthetic manifests hard-coded as baseline. Fixtures now
select their matrix profile and still test different/unknown-profile rejection.
This changed no production admission gate or compiler configuration. Sidecar
run 39936262129 selected historical step-1 artifact 12467529817 without a new
successful compiler baseline; exact current pin admission correctly rejected it.

Source review of 8a6c342 found incomplete compiler target/unit coverage and
a missing timing-workload hash binding. The corrected gate associates each
observed target C input/output with raw and actual clang commands, checks all
relevant target units, requires the delivered ECL/main/eight-module links, and
matches every observed link to its own actual spill-pass input/output. The
corrected timing gate binds the timing report hash and rederives the three
programs from the accepted browser report, including all twelve sample records.
Missing-target/pass, wrong-other-unit, workload substitution and stale/missing
report fixtures retain these cases. Run 39936823520 remains pre-fix evidence.

Run 39940086296 completed compilation in all three profiles but failed before
packaging at evidence admission. Autoconf's shell-escaped apostrophes in
`CFLAGS` exposed a parser error; complete assignments are now decoded without
execution. Retained traces also exposed joined/implicit compile outputs and
showed that ECL discards successful subprocess output, hiding generated C and
module-link subprocesses from `EMCC_VERBOSE`. The evidence gate continues to
reject those incomplete traces. Failed artifacts 12498026608 (baseline),
12497945460 (O2), and 12497243950 (Oz) remain diagnostic evidence only.

Both build phases now use `strace` to observe successful compiler/Binaryen
execution argv outside ECL's redirected output. The trace policy records argv
and environment counts, never environment values. Original traces are retained
in logs and appended to the hash-bound phase snapshots for admission. This
observer changes no compiler flags or source files. An actual subprocess test
must pass on Ubuntu before compilation; local Windows checks exercise quoting,
output forms, successful/failed execution, and incomplete/corrupted traces.

Run 39947411410 passed that Ubuntu trace preflight and finished compilation,
then rejected relative SDK sources and an interleaved parallel-make core
command. Its three failed artifacts (12502340947 baseline, 12502415738 Oz,
12501349430 O2) preserve the actual executions. The parser recognizes relative
`system/` sources only with the pinned SDK's paired exact source-root prefix
maps and debug-directory anchor. If a printed core command is corrupted, only
a successful driver execution for an ECL DPP `.o.c` unit with the exact ECL
include root and `DECL_BUILD` can supply its association. All actual target
optimization and per-link spill checks remain mandatory. Relative paths with
different directories cannot match merely by filename suffix. Local replay
of retained compiler evidence is diagnostic validation; runtime parity and
the common-runner timing comparison still require a complete successful run.
