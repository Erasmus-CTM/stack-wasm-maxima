# The upstream fix for ECL issue 860, backported

runtime-v4 builds the ECL of the Emscripten port's branch (`maxima-emscripten-hacks-wip`, commit
`b32625bd4044b14eb73ddd32b01dd05359163f25`, ECL 26.5.5) with **one declared source change, and it is not ours**: two
commits of upstream ECL, applied unchanged to `src/c/alloc_2.d` as `patches/ecl-root-scanner.patch`.

| upstream commit | subject |
|---|---|
| `d834d6a90a6c6437118c55985013159d47c7390a` (Daniel Kochmanski, 2026-10-28) | stacks-scanner: replace GC_push_conditional with GC_push_all |
| `5953cb05b5780a93fc3c8242b85f84b5a28e5e68` (Daniel Kochmanski, 2026-10-28) | stacks-scanner: use GC_push_all_eager on single-threaded builds; "Fixes #860", reported and fix suggested by Andrey Chesnokov |

Upstream issue: <https://gitlab.com/embeddable-common-lisp/ecl/-/work_items/860>; collector side:
<https://github.com/bdwgc/bdwgc/issues/997> and <https://github.com/bdwgc/bdwgc/pull/1000>. Both commits reached ECL `develop`
with the merge `f335fb41` (branch `fix-860`, 2026-11-20). The port's branch was rebased on `develop` `f2795231` of 2026-11-12,
before that merge, so it still has the lazy pushes. **This is the upstream fix for ECL #860, backported until the port's branch
picks up ECL develop after 20 November; drop it (and this file, `patches/`, and the overlay mechanism below) when the port rebases.**

## What it fixes, and what it does not

On a build without threads (the wasm32 build has none) the collector scans the C stack before it pushes other roots. A deep stack
can fill the collector's mark stack, and the lazy `GC_push_all` of the ECL-owned root ranges then aborts with "Unexpected mark
stack overflow". `GC_push_all_eager` scans the range at once and lets the collector grow its mark stack. With the two commits,
`ecl_mark_env` and `stacks_scanner` push through the macro `ECL_push_all`, which is `GC_push_all_eager` without `ECL_THREADS`
and `GC_push_all` with it.

This is a different defect from the one that `flatten` before `spill-pointers` repairs (live pointers kept in the spilled shadow
stack; ECL issue 861, upstream `90073e8a`). The pinned ECL already links every wasm target with `flatten,spill-pointers,...`,
and runtime-v3's production profile applied `flatten` through its own `gcSpillPasses`; that part is unchanged.

Evidence (`ecl-mark-stack.yml`): the pinned ECL built natively with `--disable-threads` aborts in the compiled deep-recursion
sweep without the patch and not with it; the results of the run, including the WebAssembly sweep, are in the pull request. The
patch applies cleanly to the pinned `alloc_2.d` (git blob `4fa5e22860faea85e951866a40aace0fd3ef25a9`) and gives exactly upstream's
file at `5953cb05` (git blob `513f4b34c6a95b8cb319e7f722048779c764d955`); `test-source-overlay.py` checks the commit list, the
nine pushes, and, when the original file is at hand, the resulting blob.

The descriptor `patches/ecl-root-scanner.json` binds the ECL commit, the original and derived blob and SHA-256, the patch SHA-256
and the two upstream commits; `pins.json` and the runtime configuration bind the descriptor itself. ECL's original notices and
licence apply to the changed file (the file is LGPL-2.1-or-later, as ECL).

## The mechanism that applies it

`build.sh` first checks all original tracked Maxima/ECL source bytes and builds
the native x86-64 host ECL (runtime-v3: ECL32) using the unchanged upstream recipe. It records and tests
that executable before the applicator runs. The applicator checks the original
source again, records a host source checkpoint and inventories the installed
native host files, then changes exactly `src/c/alloc_2.d`. The upstream target
recipe removes the native ECL build directory before target configuration and
compilation. Its native-host target has no source prerequisites; the installed
native host remains unchanged, verified again after building and packaging.

Source verification admits the overlay only with `after --target-overlay` and
the recorded application and native-host evidence. Before and host reports
contain original bytes. Target after rows contain the actual derived hash and
Git blob plus a separate original Git blob. All other paths in the existing
after scope must match their original rows. That scope remains the tracked
`.lisp`, `.lsp`, `.mac`, `.asd`, `.c`, `.h`, `.d` files plus the three Maxima build
inputs; generated configuration/build support is still excluded explicitly.
There is no general dirty-source allowance or arbitrary patch list.

Native-only fixture and translation modes still demand original source.
Reused native fixtures and browser cross compilation explicitly check the
target overlay while verifying that their native host remains unchanged.
`wasm/Makefile`, `wasm/build.lisp` and `src/maxima.asd` are preserved exactly.
The `upstreamRecipe.verifiedFilesUnmodified` claim applies only to those three
Maxima inputs. The separate `sourceIntegrity.allVerifiedFilesUnmodified` value
is false and lists the exact ECL derivation.

Packaging rechecks source bytes, the installed native host and committed recipe
inputs. The application revision must equal the actual checkout HEAD and the
packaged recipe revision. Untracked or uncommitted overlay helpers, patch or
descriptor cannot be labelled with an existing commit. Every original ECL and
Maxima source row is reconstructed independently from the hash-pinned canonical
archives, so jointly changing or deleting report rows is rejected. The only
archive-to-Git conversion is CRLF to LF for the four named pinned libffi Visual
Studio files whose `.gitattributes` requires CRLF archive output.

Original archives remain unchanged in `sources/`. `source-overlays/ecl/`
contains the descriptor, patch, derived source, unchanged ECL licence and a
reproduction notice. The complete recipe includes the helper and verifier code.
Acceptance, cold-build admission and compression replay the complete archive,
report and patch checks. Runtime preparation checks the current overlay identity
in addition to pins/configuration; that preparation gate does not replace full
acceptance. Historical comparator admission remains an explicit separate path.

`test-source-overlay.py` covers original native mode, the explicit target
transition, host executable and library changes, missing application evidence,
descriptor/patch/source tampering, unrelated source edits, omitted coverage,
stale recipe revisions, original archive/notice tampering and consistent forged
source reports. Both runtime-reader fixtures reject unchanged older artifacts
and manifests relabelled with current pins/configuration but lacking the current
source-integrity identity. These are provenance tests, not collector correctness
or browser parity tests.

The canonical archives are reproducible from anonymous exact-pin GitLab fetches.
Their existing hash pins cover all 5,062 Maxima and 2,600 ECL original source
records. Patch replay must reproduce the descriptor's exact derived bytes.
These checks establish source provenance; browser correctness and performance
require their separate runtime evidence.
