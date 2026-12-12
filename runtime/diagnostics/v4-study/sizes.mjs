// SPDX-License-Identifier: AGPL-3.0-or-later
// Per-file raw / gzip -9 / brotli -11 (lgwin 24) of an owned runtime artifact (manifest.json + runtime/), measured the way scratchpad/dlsize/tools/pkg-sizes.mjs measures a package.
// usage: node sizes.mjs ARTIFACT_DIR OUT.json
import {readFileSync, writeFileSync} from 'node:fs';
import {gzipSync, brotliCompressSync, constants as Z} from 'node:zlib';
import {join} from 'node:path';
const [dir, out] = process.argv.slice(2);
const manifest = JSON.parse(readFileSync(join(dir, 'manifest.json'), 'utf8'));
const rows = [];
for (const a of manifest.runtimeAssets) {
  const raw = readFileSync(join(dir, 'runtime', a.path));
  rows.push({path: 'runtime/' + a.path, kind: 'runtime', raw: raw.length, gzip9: gzipSync(raw, {level: 9}).length,
    br11: brotliCompressSync(raw, {params: {[Z.BROTLI_PARAM_QUALITY]: 11, [Z.BROTLI_PARAM_LGWIN]: 24, [Z.BROTLI_PARAM_SIZE_HINT]: raw.length}}).length});
  process.stderr.write(a.path.slice(-40) + '\n');
}
writeFileSync(out, JSON.stringify({package: dir, rows}, null, 1));
