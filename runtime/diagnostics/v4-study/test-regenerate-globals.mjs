// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from 'node:assert/strict';
import {userName, regenerate, layout} from './regenerate-globals.mjs';

assert.equal(userName('$PERMP'), 'permp');
assert.equal(userName('$permp_lower_symbol'), 'PERMP_LOWER_SYMBOL');
assert.equal(userName('$ATAlgEquiv'), 'ATAlgEquiv');
assert.equal(userName('$%UNION_P'), '%union_p');
assert.equal(userName('$ASK_HIDE_PROMPT'), 'ask_hide_prompt');

const globals = {comment: 'c', maxima: ['a', 'b', 'draw_version'], stack: ['s'], runtime: ['r'], options: ['o'], protectedFunctions: ['%_C'], libraryNames: ['ATEquiv', 'mean', 'old_fn']};
const oldSymbols = {variables: ['$A', '$B', '$DRAW_VERSION'], functions: ['$MEAN', '$OLD_FN', '$ATEquiv']};
const newSymbols = {variables: ['$A', '$B', '$ASK_HIDE_PROMPT', '$S'], functions: ['$MEAN', '$ATEquiv', '$PERMP', '$SINC', '$HAS_KEY']};
const {globals: out, report} = regenerate(globals, oldSymbols, newSymbols);
assert.deepEqual(report.libraryNames.added, ['permp', 'sinc', 'has_key']);
assert.deepEqual(report.libraryNames.removed, ['old_fn']);
assert.deepEqual(out.libraryNames, ['ATEquiv', 'has_key', 'mean', 'permp', 'sinc']);
assert.deepEqual(report.maxima.added, ['ask_hide_prompt']);
assert.ok(out.maxima.includes('ask_hide_prompt') && !out.maxima.includes('draw_version'));
// A name another list already carries is not added twice, and the other keys are untouched.
const twice = regenerate({...globals, runtime: ['ask_hide_prompt']}, oldSymbols, newSymbols).globals;
assert.equal(twice.maxima.includes('ask_hide_prompt'), false);
assert.deepEqual(out.stack, ['s']); assert.deepEqual(out.protectedFunctions, ['%_C']); assert.equal(out.comment, 'c');
// The input is not changed, and the layout is the consumer's (one name per line, nothing indented).
assert.deepEqual(globals.libraryNames, ['ATEquiv', 'mean', 'old_fn']);
assert.equal(layout({comment: 'x', maxima: ['a', 'b']}), '{\n"comment": "x",\n"maxima":[\n"a",\n"b"\n]\n}\n');
console.log('maxima-globals regeneration adds exactly the names the new runtime defines or autoloads, and removes the old runtime\'s');
