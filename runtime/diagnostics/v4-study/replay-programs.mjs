// SPDX-License-Identifier: AGPL-3.0-or-later
// Replay the captured native programs of an acceptance run (test-results/milestone-three/browser.json) in order on one runtime.
// usage: RT=... STK=... node replay-programs.mjs browser.json out.json
import {readFileSync, writeFileSync} from 'node:fs';
import {openSession, attempt} from './session.mjs';
const [reportPath, outPath] = process.argv.slice(2);
const programs = JSON.parse(readFileSync(reportPath, 'utf8')).programs;
let current = await openSession(), restarts = 0;
const rows = [], t0 = Date.now();
for (const [index, program] of programs.entries()) {
  const outcome = await attempt(current.session, program.expression);
  rows.push({index, operation: program.operation, question: program.question, ok: outcome.ok, value: outcome.ok ? outcome.value : null, error: outcome.ok ? null : outcome.error});
  if (!outcome.ok && /could not be restored|Maxima session|timed out|worker exited|stopped/i.test(outcome.error)) {
    await current.session.stop().catch(() => {}); current = await openSession(); restarts++;
  }
}
writeFileSync(outPath, JSON.stringify({programs: rows.length, restarts, seconds: Math.round((Date.now() - t0) / 1000), maximaVersion: current.identity.maximaVersion, rows}));
console.log(JSON.stringify({outPath, programs: rows.length, restarts, seconds: Math.round((Date.now() - t0) / 1000)}));
await current.session.stop().catch(() => {}); process.exit(0);
