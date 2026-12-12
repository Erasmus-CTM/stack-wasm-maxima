// SPDX-License-Identifier: AGPL-3.0-or-later
// Section sizes of a wasm binary: raw and gzip-9 per section. usage: node wasm-sections.mjs FILE.wasm
import {readFileSync} from 'node:fs'; import {gzipSync} from 'node:zlib';
const b = readFileSync(process.argv[2]); let p = 8;
const names = {0:'custom',1:'type',2:'import',3:'function',4:'table',5:'memory',6:'global',7:'export',8:'start',9:'element',10:'code',11:'data',12:'datacount',13:'tag'};
const leb = () => { let r = 0, s = 0, x; do { x = b[p++]; r |= (x & 127) << s; s += 7; } while (x & 128); return r >>> 0; };
const rows = [];
while (p < b.length) { const id = b[p++]; const size = leb(); const start = p; let name = names[id];
  if (id === 0) { const save = p; const n = leb(); name = 'custom:' + b.slice(p, p + n).toString(); p = save; }
  const body = b.subarray(start, start + size); rows.push({name, raw: size, gz9: gzipSync(body, {level: 9}).length}); p = start + size; }
for (const r of rows.sort((x, y) => y.raw - x.raw)) console.log(r.name.padEnd(28), String(r.raw).padStart(10), String(r.gz9).padStart(10));
