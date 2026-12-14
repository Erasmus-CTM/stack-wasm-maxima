# STACK Wasm Maxima

Maxima in WebAssembly with CTM Assessment's Quarto frontend and STACK grading libraries. The runtime-v3 release selected `ecl-oz-maxima-oz` with the complete collector spill pass sequence; runtime-v4, the runtime the site serves (`runtime/release.json`), keeps that profile on the port's current sources. See the [selection evidence](measurements/2026-10-25-maxima-oz-selection/README.md), [collector repair](measurements/2026-10-25-maxima-oz-selection/gc-root-cause/README.md) and [production acceptance gates](runtime/build/PRODUCTION-ACCEPTANCE.md). The site release pin is updated in a separate pull request after AC publishes the accepted runtime and the release verification is green.

## Where Maxima and ECL come from

The Maxima and ECL in the runtime are M. Gerbershagen's Emscripten port of them, taken at the exact commits that [`runtime/build/pins.json`](runtime/build/pins.json) records. This repository does not record how the port differs from the official Maxima and ECL sources.

| Source | Repository of the port | Pinned commit | Version |
|---|---|---|---|
| Maxima | `gitlab.com/mgerbershagen/maxima` | `81ab11abad30e2888be76083c4c533f71a7d0752` | `5.50.0_88_g81ab11aba` (`git describe`: 88 commits after the tag `5.50.0`; Maxima 5.50 development, not a release) |
| ECL | `gitlab.com/mgerbershagen/ecl` | `b32625bd4044b14eb73ddd32b01dd05359163f25` | 26.5.5 |

The runtime is built with Emscripten 4.0.10. [`runtime/build/check-upstream.py`](runtime/build/check-upstream.py) reports drift of the port's branches from the pins and changes nothing: the Maxima port's branch `emscripten-port-deployed` and the ECL port's branch `maxima-emscripten-hacks-wip`. The second is a work-in-progress branch of the port.

The build carries one declared ECL source change, the upstream fix for ECL issue 860 backported: two commits of upstream ECL (`d834d6a9`, `5953cb05`, Daniel Kochmanski, crediting Andrey Chesnokov) that make `ecl_mark_env` and `stacks_scanner` use `GC_push_all_eager` on a build without threads ([`runtime/build/ECL-ROOT-OVERLAY.md`](runtime/build/ECL-ROOT-OVERLAY.md)). It repairs the collector's "Unexpected mark stack overflow" abort, which the pinned ECL still has because the port's branch was rebased on ECL develop before upstream merged the fix on 20 November 2026; it can be dropped when the port's branch picks that merge up. It is a different defect from the one that `flatten` before `spill-pointers` repairs: the pinned ECL itself links every wasm target with `-sBINARYEN_EXTRA_PASSES=flatten,spill-pointers,…`, and runtime-v3's production profile already applied `flatten` through its own pass list, so flatten is unchanged. The patch is declared, hash-checked and replayed from the original archive ([`runtime/build/source_overlay.py`](runtime/build/source_overlay.py)); no other Maxima or ECL source byte changes. The three Maxima build inputs of the port (`wasm/Makefile`, `wasm/build.lisp`, `src/maxima.asd`) are used as they are, and the port's Makefile builds a native x86-64 host ECL from original source. The build compiles ECL and Maxima with `-Oz` (profile `ecl-oz-maxima-oz`, see [`runtime/build/PRODUCTION-ACCEPTANCE.md`](runtime/build/PRODUCTION-ACCEPTANCE.md)). Maxima 5.50 is a development version that STACK does not list as supported; the runtime-v3 Maxima was a development build as well.

The STACK Maxima library is unchanged at the STACK commits `10d323311b7f39fb7b092dd10ce75f7d8632f525` and `33383047af39c204bf4442802a058f8b918b2b1b` of `maths/moodle-qtype_stack`.

Milestone 1 runs unmodified STACK answer-test libraries in browser Wasm Maxima. At both tested STACK revisions, all 22 selected official fixture probes matched the native reference. See the [execution report](reports/milestone-one/latest.md).

Milestone 2 passes in [browser CI](https://github.com/Erasmus-CTM/stack-wasm-maxima/actions/runs/39721228518): the same 19 documentation questions, 27 frozen variants and six PythonChecker cards run through the existing CTM frontend with SymPy and hybrid Maxima backends. Both pass all 121 authored test rows with zero structured-result differences. See the [completion report and timings](reports/milestone-two/2026-10-22-completion.md) and [build guide](prototype/README.md).

The [interactive backend comparison](https://erasmus-ctm.github.io/stack-wasm-maxima/previews/research/2026-10-runtime-feasibility/maxima/examples.html) places a SymPy copy and a Maxima copy of each of the 18 worked questions on one page. Enter answers, validate, grade, change variants, reset, or run the authored tests in either copy. Its ordinary [QMD source](site/maxima/examples.qmd) is rendered, tested and published by [GitHub Actions](.github/workflows/site.yml).

- [Prototype plan and milestones](plans/2026-10-prototype.md)
- [Milestone 3 acceptance plan](plans/2026-10-milestone-three.md)
- [Native and graphical question page source](site/maxima/native.qmd)
- [Matched demo source inventory](demos/manifest.json)
- [Runtime sizes, integration, and tradeoffs](reports/2026-10-21-runtime-size-and-integration.md)
- [Selectable backend API proposal](reports/2026-10-21-selectable-backends.md)
- [Recorded asset measurements](measurements/2026-10-21-runtime-assets.json)
- [Reproducible measurement script](scripts/measure-runtime-assets.mjs)

Run the asset measurement with Node.js 20 or later:

```sh
node scripts/measure-runtime-assets.mjs measurements/local-runtime-assets.json
```

The course configuration uses Pyodide 0.28.3, SymPy 1.13.3 and mpmath 1.3.0. The hybrid comparison retains those Python resources. The native question path loads Python only for a visited PythonChecker node. Original four-file Maxima estimates omit dynamically loaded libraries and modules; use the dependency supplement and execution reports for the measured closure.

New code in this repository is licensed under AGPL-3.0-or-later; see [LICENSE](LICENSE). No third-party runtime binaries or third-party source code are committed here.
