// SPDX-License-Identifier: AGPL-3.0-or-later
// GC reproducer: the exact captured [1,1]-against-[2,2] validation (measurements/2026-10-25-maxima-oz-selection/caught-condition.json)
// repeated under frequent Boehm collections (GC_FREE_SPACE_DIVISOR). A deviation is a result that differs from the first,
// unstressed one, or an error. A fresh session replaces a failed one.
// usage: RT=... STK=... node replay-gc.mjs <divisor|none> <iterations> <label> <caught-condition.json>
import {readFileSync} from 'node:fs';
import {openSession, attempt} from './session.mjs';
const [divisorArg, iterationsArg, label, caught] = process.argv.slice(2);
const divisor = divisorArg === 'none' ? undefined : Number(divisorArg), iterations = Number(iterationsArg);
const expression = JSON.parse(readFileSync(caught, 'utf8')).evaluation.expression;
let current = await openSession({divisor}), starts = 1;
const reference = await attempt((await openSession({})).session, expression);
if (!reference.ok) throw new Error('The unstressed reference run failed: ' + reference.error);
const deviations = [], t0 = Date.now();
for (let i = 0; i < iterations; i++) {
  const outcome = await attempt(current.session, expression);
  if (!outcome.ok || outcome.value !== reference.value) {
    deviations.push({iteration: i, outcome: outcome.ok ? outcome.value.slice(0, 200) : outcome.error.slice(0, 200)});
    await current.session.stop().catch(() => {});
    current = await openSession({divisor}); starts++;
  }
}
console.log(JSON.stringify({label, divisor: divisorArg, iterations, deviations: deviations.length, seconds: Math.round((Date.now() - t0) / 1000), sessionStarts: starts, observed: deviations.slice(0, 6), reference: reference.value.slice(0, 120)}));
await current.session.stop().catch(() => {}); process.exit(0);
