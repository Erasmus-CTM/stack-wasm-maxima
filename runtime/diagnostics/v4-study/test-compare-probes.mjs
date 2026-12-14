// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {mkdtempSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {parseProbeOutput, compareProbes} from './compare-probes.mjs';

const out = (rows, ready = 'READY\t5.49\t7000ms') => [ready, ...rows.map(([e, v]) => e + '\t' + v)].join('\n') + '\n';
const a = parseProbeOutput(out([['f(1)', '[0.5]'], ['g(2)', '"x"'], ['h(3)', '[]']]));
// Start-up time and version are not compared; identical values are.
assert.deepEqual(compareProbes(a, parseProbeOutput(out([['f(1)', '[0.5]'], ['g(2)', '"x"'], ['h(3)', '[]']], 'READY\t5.50\t5000ms'))).unexplained, []);
// One byte of difference, a missing line and a raised error are each unexplained.
const r = compareProbes(a, parseProbeOutput(out([['f(1)', '[0.5000000000000001]'], ['g(2)', '"x"']])));
assert.deepEqual(r.unexplained.map(x => x.expression), ['f(1)', 'h(3)']);
assert.equal(r.same, 1);
const e = compareProbes(parseProbeOutput(out([['f(1)', 'ERR boom']])), parseProbeOutput(out([['f(1)', 'ERR boom']])));
assert.equal(e.unexplained.length, 1, 'the same error on both sides is still an error');
assert.equal(compareProbes(parseProbeOutput(out([['f(1)', 'ERR boom']])), parseProbeOutput(out([['f(1)', 'ERR boom']])), {}, {identicalErrorsAllowed: true}).unexplained.length, 0);
assert.equal(compareProbes(parseProbeOutput(out([['f(1)', 'ERR boom']])), parseProbeOutput(out([['f(1)', 'ERR bang']])), {}, {identicalErrorsAllowed: true}).unexplained.length, 1);
// A named difference is accepted with its reason, and only for the exact output the entry pins.
const named = compareProbes(a, parseProbeOutput(out([['f(1)', '[0.6]'], ['g(2)', '"y"'], ['h(3)', '[]']])), {'f(1)': {reason: 'rounding of the last digit', v4: '[0.6]'}});
assert.deepEqual(named.accepted.map(x => x.reason), ['rounding of the last digit']);
assert.deepEqual(named.unexplained.map(x => x.expression), ['g(2)']);
// An accepted expression is not a free pass: any other output of it fails, an error and a silent success included.
const pinned = {'f(1)': {reason: 'rounding of the last digit', v4: '[0.6]'}};
for (const other of ['[0.7]', 'ERR boom', '', '[0.5]']) {
  const r2 = compareProbes(a, parseProbeOutput(out([['f(1)', other], ['g(2)', '"x"'], ['h(3)', '[]']])), pinned);
  if (other === '[0.5]') { assert.equal(r2.unexplained.length, 0); continue; }   // identical to the reference is not a difference at all
  assert.deepEqual(r2.unexplained.map(x => x.expression), ['f(1)'], `output ${JSON.stringify(other)} of an accepted expression must fail`);
  assert.equal(r2.accepted.length, 0);
}
// An accepted error is accepted only in its exact words.
const refusal = {'load(d)': {reason: 'the refusal names the share directory', v3: 'ERR refused: /a/3', v4: 'ERR refused: /a/4'}};
const ref = parseProbeOutput(out([['load(d)', 'ERR refused: /a/3']]));
assert.equal(compareProbes(ref, parseProbeOutput(out([['load(d)', 'ERR refused: /a/4']])), refusal).accepted.length, 1);
assert.equal(compareProbes(ref, parseProbeOutput(out([['load(d)', 'ERR something else']])), refusal).unexplained.length, 1);
assert.equal(compareProbes(ref, parseProbeOutput(out([['load(d)', '[]']])), refusal).unexplained.length, 1, 'a load that succeeds must fail');
// The reference output, when pinned, must match as well.
assert.equal(compareProbes(parseProbeOutput(out([['load(d)', 'ERR refused: /a/9']])), parseProbeOutput(out([['load(d)', 'ERR refused: /a/4']])), refusal).unexplained.length, 1);
// The old form (expression -> reason text) and an entry without the pinned output are mistakes, not acceptance.
assert.throws(() => compareProbes(a, a, {'f(1)': 'any difference'}), /must be/);
assert.throws(() => compareProbes(a, a, {'f(1)': {reason: 'x'}}), /must be/);
assert.throws(() => compareProbes(a, a, {'f(1)': {v4: '1'}}), /must be/);
assert.throws(() => compareProbes(a, a, {'f(1)': {reason: '', v4: '1'}}), /must be/);
assert.throws(() => compareProbes(a, a, {'f(1)': {reason: 'x', v4: '1', v3: 5}}), /must be/);
// The command exits 1 on an unexplained difference and 0 on identical output.
const dir = mkdtempSync(join(tmpdir(), 'probes-'));
writeFileSync(join(dir, 'l.txt'), out([['f(1)', '1']])); writeFileSync(join(dir, 'r.txt'), out([['f(1)', '2']])); writeFileSync(join(dir, 'same.txt'), out([['f(1)', '1']]));
const run = (x, y) => spawnSync('node', [new URL('./compare-probes.mjs', import.meta.url).pathname, join(dir, x), 'v3', join(dir, y), 'v4'], {encoding: 'utf8'});
assert.equal(run('l.txt', 'r.txt').status, 1);
assert.equal(run('l.txt', 'same.txt').status, 0);
// Through the command: an accepted entry accepts its output and nothing else.
writeFileSync(join(dir, 'acc.json'), JSON.stringify({'f(1)': {reason: 'one', v4: '2'}}));
writeFileSync(join(dir, 'err.txt'), out([['f(1)', 'ERR boom']]));
const runAccepted = (y) => spawnSync('node', [new URL('./compare-probes.mjs', import.meta.url).pathname, join(dir, 'l.txt'), 'v3', join(dir, y), 'v4', join(dir, 'acc.json')], {encoding: 'utf8'});
assert.equal(runAccepted('r.txt').status, 0);
assert.equal(runAccepted('err.txt').status, 1);
console.log('Probe outputs are compared byte for byte; only the named output of a named difference is accepted');
