// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from 'node:assert/strict';
import {parseSymbols, compareSymbols} from './symbols-summary.mjs';

const raw = (extra) => [...extra, 'READY\t5.50.0_88_g81ab11aba\t5569ms',
  'eval_string_lisp("v")\t"$A,$B,$C"', 'eval_string_lisp("f")\t"$SIN,$COS"'].join('\n') + '\n';
for (const noise of [[], ['warning: something the runtime printed'], ['one', 'two']]) {
  const parsed = parseSymbols(raw(noise));
  assert.deepEqual(parsed.variables, ['$A', '$B', '$C']);
  assert.deepEqual(parsed.functions, ['$SIN', '$COS']);
  assert.equal(parsed.maxima, '5.50.0_88_g81ab11aba');
}
assert.deepEqual(parseSymbols(['eval_string_lisp("v")\t["$A,$B"]', 'eval_string_lisp("f")\t["$F"]'].join('\n')).variables, ['$A', '$B']);
assert.throws(() => parseSymbols('READY\tx\t1ms\n'), /two symbol answers/);
assert.throws(() => parseSymbols(['eval_string_lisp("v")\t1', 'eval_string_lisp("f")\t"$X"'].join('\n')), /not a string/);
const text = compareSymbols({variables: ['$A', '$B'], functions: ['$F']}, 'v3', {variables: ['$B', '$C'], functions: ['$F', '$G']}, 'v4');
assert.match(text, /variables: v3 2, v4 2, only v3 1, only v4 1/);
assert.match(text, /only v3: \$A/);
assert.match(text, /functions: v3 1, v4 2, only v3 0, only v4 1/);
console.log('Symbol answers are found by their expression, not by position; differences are listed both ways');
