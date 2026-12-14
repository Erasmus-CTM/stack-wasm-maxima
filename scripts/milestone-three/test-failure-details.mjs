// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from 'node:assert/strict';
import {authoredTestFailureLines} from './failure-details.mjs';

assert.deepEqual(authoredTestFailureLines('q', {passed: true, results: [{passed: true}]}), []);
assert.deepEqual(authoredTestFailureLines('q', undefined), []);
const lines = authoredTestFailureLines('native-collections', {passed: false, results: [
  {testcase: 1, passed: true, inputs: {}},
  {testcase: 2, passed: false, inputs: {sequence: '[a,2*x]'}, actual: {status: 'invalid'}, checks: [{prt: 'p', passed: true}, {prt: 'q', passed: false, expected: 1}]}]});
assert.equal(lines.length, 1);
assert.ok(lines[0].startsWith('AUTHORED-TEST-FAILED|native-collections|'));
const body = JSON.parse(lines[0].slice(lines[0].indexOf('|', 'AUTHORED-TEST-FAILED|'.length) + 1));
assert.equal(body.testcase, 2);
assert.deepEqual(body.inputs, {sequence: '[a,2*x]'});
assert.deepEqual(body.checks, [{prt: 'q', passed: false, expected: 1}]);
assert.ok(authoredTestFailureLines('q', {results: [{passed: false, actual: 'x'.repeat(9000)}]})[0].length < 3100);
console.log('Authored-test failure lines name the question, the failing test case, its inputs and its failing checks');
