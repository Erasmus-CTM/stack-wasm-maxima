// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from 'node:assert/strict';
import {classify, expressionFor, probeDepths} from './mark-stack-probe.mjs';

assert.equal(classify({ok: true, value: '"465"'}, 30), 'passed');
assert.equal(classify({ok: true, value: '[465]'}, 30), 'passed');
assert.equal(classify({ok: true, value: '"7"'}, 30), 'aborted', 'a wrong result is not a pass');
assert.equal(classify({ok: false, error: 'Aborted(Unexpected mark stack overflow)'}, 30), 'aborted');
assert.equal(classify({ok: false, error: 'RuntimeError: unreachable'}, 30), 'aborted');
assert.equal(classify({ok: false, error: 'worker exited with code 1'}, 30), 'aborted');
assert.equal(classify({ok: false, error: 'Lisp stack overflow. Reset stack'}, 30), 'handled');
assert.equal(classify({ok: false, error: 'Error: Error'}, 30), 'aborted', 'an unexplained error is not accepted');
assert.match(expressionFor(120), /\(ctm-deep-probe 120\)\)"\)$/);
// One session per depth, and a session that cannot start counts as an abort.
let opened = 0;
const rows = await probeDepths([10, 20, 30], async () => { opened++; if (opened === 3) throw new Error('Error: Error'); return {session: {stop: async () => {}}}; },
  async (session, expression) => ({ok: true, value: JSON.stringify(String(Number(expression.match(/probe (\d+)\)/)[1]) * (Number(expression.match(/probe (\d+)\)/)[1]) + 1) / 2))}));
assert.equal(opened, 3);
assert.deepEqual(rows.map(r => r.verdict), ['passed', 'passed', 'aborted']);
console.log('Mark-stack probe: one session per depth; an abort, a wrong result and an unexplained error all fail');
