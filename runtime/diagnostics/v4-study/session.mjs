// SPDX-License-Identifier: AGPL-3.0-or-later
// Shared helpers of the v4 study: a Maxima session on an owned runtime artifact and one-line reports.
//   RT=<artifact dir with manifest.json and runtime/> STK=<STACK checkout> node <script> ...
import {NodeMaximaSession} from './node-session.mjs';
export async function openSession({divisor, loadTimeout = 900000, callTimeout = 120000} = {}) {
  const session = new NodeMaximaSession('study', {loadTimeout, callTimeout, gcFreeSpaceDivisor: divisor});
  const started = Date.now();
  const identity = await session.start();
  return {session, identity, startMs: Date.now() - started};
}
export async function attempt(session, expression) {
  try { return {ok: true, value: JSON.stringify(await session.evaluate(expression))}; }
  catch (error) { return {ok: false, error: String(error.message || error).slice(0, 400)}; }
}
