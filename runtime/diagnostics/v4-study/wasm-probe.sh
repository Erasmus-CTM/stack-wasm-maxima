#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# What would another binaryen pass buy in TRANSFERRED bytes? Section sizes of a wasm, then wasm-opt -Oz on it, with raw/gzip-9/brotli-11 before and after.
#   tools/wasm-probe.sh FILE.wasm OUT_DIR [WASM_OPT]
# WASM_OPT defaults to the npm binaryen@123 in scratchpad/dlsize/bin (pure-wasm build: about 7 minutes for a 20 MB module on 2 cores).
# For v4 prefer the binaryen of the v4 build's emscripten (same version as the flatten pass).
set -euo pipefail
F=$(realpath "$1"); OUT=$2; HERE=$(cd "$(dirname "$0")" && pwd)
WO=${3:-$HERE/../bin/node_modules/binaryen/bin/wasm-opt}
mkdir -p "$OUT"
node "$HERE/wasm-sections.mjs" "$F" | tee "$OUT/sections.txt"
"$WO" -Oz --all-features --strip-debug --strip-producers "$F" -o "$OUT/opt-Oz.wasm"
node -e '
const z=require("zlib"),fs=require("fs");
const row=(n,f)=>{const b=fs.readFileSync(f);return n.padEnd(10)+String(b.length).padStart(10)+String(z.gzipSync(b,{level:9}).length).padStart(10)+String(z.brotliCompressSync(b,{params:{[z.constants.BROTLI_PARAM_QUALITY]:11,[z.constants.BROTLI_PARAM_LGWIN]:24,[z.constants.BROTLI_PARAM_SIZE_HINT]:b.length}}).length).padStart(10)};
console.log("variant".padEnd(10)+"raw".padStart(10)+"gzip-9".padStart(10)+"br-11".padStart(10));
console.log(row("input",process.argv[1]));console.log(row("wasm-opt",process.argv[2]))' "$F" "$OUT/opt-Oz.wasm" | tee "$OUT/sizes.txt"
