// SPDX-License-Identifier: AGPL-3.0-or-later
// GC reproducer: the exact captured [1,1]-against-[2,2] validation (measurements/2026-10-25-maxima-oz-selection/caught-condition.json)
// repeated under frequent Boehm collections (GC_FREE_SPACE_DIVISOR). A deviation is a result that differs from the first,
// unstressed one, an error, or a session that does not start (a runtime that loses a pointer in a collection can fail while it
// starts). A fresh session replaces a failed one; after 12 deviations the run stops and says so.
// usage: RT=... STK=... node replay-gc.mjs <divisor|none> <iterations> <label> <caught-condition.json>
import {readFileSync} from 'node:fs';
import {openSession, attempt} from './session.mjs';
const [divisorArg, iterationsArg, label, caught] = process.argv.slice(2);
const divisor = divisorArg === 'none' ? undefined : Number(divisorArg), iterations = Number(iterationsArg);
const MAX_DEVIATIONS = 12;
const expression = JSON.parse(readFileSync(caught, 'utf8')).evaluation.expression;
const reference = await attempt((await openSession({})).session, expression);
if (!reference.ok) throw new Error('The unstressed reference run failed: ' + reference.error);
const deviations = [], t0 = Date.now();
let starts = 0, startFailures = 0, current = null, done = 0, stopped = false;
const start = async () => {
  starts++;
  try { current = await openSession({divisor}); }
  catch (error) {
    current = null; startFailures++;
    deviations.push({iteration: done, phase: 'start', outcome: String(error && error.message || error).slice(0, 200)});
  }
};
await start();
while (done < iterations) {
  if (deviations.length >= MAX_DEVIATIONS) { stopped = true; break; }
  if (!current) { await start(); continue; }
  const outcome = await attempt(current.session, expression);
  if (!outcome.ok || outcome.value !== reference.value) {
    deviations.push({iteration: done, phase: 'run', outcome: outcome.ok ? outcome.value.slice(0, 200) : outcome.error.slice(0, 200)});
    await current.session.stop().catch(() => {}); current = null;
  }
  done++;
}
console.log(JSON.stringify({label, divisor: divisorArg, iterations, completed: done, stoppedAfterDeviations: stopped, deviations: deviations.length, startFailures,
  seconds: Math.round((Date.now() - t0) / 1000), sessionStarts: starts, observed: deviations.slice(0, 6), reference: reference.value.slice(0, 120)}));
if (current) await current.session.stop().catch(() => {});
process.exit(0);
