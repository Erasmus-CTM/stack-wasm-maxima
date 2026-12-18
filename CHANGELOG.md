# Changes

## Unreleased

- **The third-party deployed runtime is no longer a timing comparator.** `maxima-on-wasm.pages.dev` no longer serves the runtime that was hashed on 21 October 2026. The runtime build no longer stages it for timings, and `runtime/build/measure.mjs` measures the frozen owned baseline and the current owned runtime only (8 samples, not 12). Timing reports that still hold `deployed` samples stay readable. The probe comparison with that site stays as a recorded, non-required check. `THIRD-PARTY-NOTICES.md` now says that the published runtime is this project's release `runtime-v4`, built from the sources of Marius Gerbershagen's Emscripten port of Maxima and ECL, not a copy of the files of that site.
