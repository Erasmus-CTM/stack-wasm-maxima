# STACK Wasm Maxima

Maxima in WebAssembly with CTM Assessment's Quarto frontend and STACK grading libraries. The runtime-v3 proposal selects `ecl-oz-maxima-oz` with the complete collector spill pass sequence. See the [selection evidence](measurements/2026-10-25-maxima-oz-selection/README.md), [collector repair](measurements/2026-10-25-maxima-oz-selection/gc-root-cause/README.md) and [production acceptance gates](runtime/build/PRODUCTION-ACCEPTANCE.md). The site release pin is updated separately after AC publishes the accepted runtime.

## Where Maxima and ECL come from

The Maxima and ECL in the runtime are M. Gerbershagen's Emscripten port of them, taken at the exact commits that [`runtime/build/pins.json`](runtime/build/pins.json) records. This repository does not record how the port differs from the official Maxima and ECL sources.

| Source | Repository of the port | Pinned commit | Version |
|---|---|---|---|
| Maxima | `gitlab.com/mgerbershagen/maxima` | `813903d33f5ccca09cbe3086dbfe5e228521da52` | `branch_5_49_base_90_g813903d33` (the port's tag `branch-5_49-base` plus 90 commits; not the 5.49 release) |
| ECL | `gitlab.com/mgerbershagen/ecl` | `e4bdb2e5b1e444e1773032a53650773848f4d6cd` | 26.3.27 |

The runtime is built with Emscripten 4.0.10. [`runtime/build/check-upstream.py`](runtime/build/check-upstream.py) reports drift of the port's branches from the pins and changes nothing: the Maxima port's branch `emscripten-port-deployed` and the ECL port's branch `maxima-emscripten-hacks-wip`. The second is a work-in-progress branch of the port.

The build carries one declared overlay, in ECL: `src/c/alloc_2.d` is changed so that the seven `GC_push_all` calls and the locked-cblock `GC_push_conditional` call in `ecl_mark_env` and `stacks_scanner` use the collector's public `GC_push_all_eager` ([`runtime/build/ECL-ROOT-OVERLAY.md`](runtime/build/ECL-ROOT-OVERLAY.md), descriptor `runtime/build/patches/ecl-root-scanner.json`). The three Maxima build inputs of the port (`wasm/Makefile`, `wasm/build.lisp`, `src/maxima.asd`) are used as they are. The build compiles ECL and Maxima with `-Oz` (profile `ecl-oz-maxima-oz`, see [`runtime/build/PRODUCTION-ACCEPTANCE.md`](runtime/build/PRODUCTION-ACCEPTANCE.md)).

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
