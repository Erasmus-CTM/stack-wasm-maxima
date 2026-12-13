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
// A named difference is accepted with its reason, and only that one.
const named = compareProbes(a, parseProbeOutput(out([['f(1)', '[0.6]'], ['g(2)', '"y"'], ['h(3)', '[]']])), {'f(1)': 'rounding of the last digit'});
assert.deepEqual(named.accepted.map(x => x.reason), ['rounding of the last digit']);
assert.deepEqual(named.unexplained.map(x => x.expression), ['g(2)']);
// The command exits 1 on an unexplained difference and 0 on identical output.
const dir = mkdtempSync(join(tmpdir(), 'probes-'));
writeFileSync(join(dir, 'l.txt'), out([['f(1)', '1']])); writeFileSync(join(dir, 'r.txt'), out([['f(1)', '2']])); writeFileSync(join(dir, 'same.txt'), out([['f(1)', '1']]));
const run = (x, y) => spawnSync('node', [new URL('./compare-probes.mjs', import.meta.url).pathname, join(dir, x), 'v3', join(dir, y), 'v4'], {encoding: 'utf8'});
assert.equal(run('l.txt', 'r.txt').status, 1);
assert.equal(run('l.txt', 'same.txt').status, 0);
console.log('Probe outputs are compared byte for byte; only a named difference is accepted');
