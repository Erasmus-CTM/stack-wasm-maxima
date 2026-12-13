// SPDX-License-Identifier: AGPL-3.0-or-later
// Compare what probe.mjs printed for the same expression list on two runtimes, byte for byte, one expression per line.
// A line that differs, a line that only one side has, and a line where either runtime raised (ERR) are all failures, unless
// the expected-differences file names the expression and gives the reason it is accepted (then it is printed and counted).
// IDENTICAL_ERRORS=1 accepts an error that both runtimes raise in the same words (the restricted functions of stacksecure must).
// usage: node compare-probes.mjs left.txt leftLabel right.txt rightLabel [expected-differences.json]   exit 1 on an unexplained difference
import {readFileSync} from 'node:fs';

export function parseProbeOutput(text) {
  const rows = new Map(), order = [];
  for (const line of text.split('\n')) {
    if (!line || line.startsWith('READY\t')) continue;
    const tab = line.indexOf('\t');
    if (tab < 0) continue;     // a warning the runtime printed to the process output
    const expression = line.slice(0, tab);
    if (!rows.has(expression)) order.push(expression);
    rows.set(expression, line.slice(tab + 1));
  }
  return {rows, order};
}

export function compareProbes(left, right, expected = {}, {identicalErrorsAllowed = false} = {}) {
  const result = {total: 0, same: 0, accepted: [], unexplained: []};
  const all = [...new Set([...left.order, ...right.order])];
  for (const expression of all) {
    result.total++;
    const a = left.rows.get(expression), b = right.rows.get(expression);
    const raised = !identicalErrorsAllowed && [a, b].some(value => typeof value === 'string' && value.startsWith('ERR '));
    if (a !== undefined && a === b && !raised) { result.same++; continue; }
    const row = {expression, left: a === undefined ? '(not run)' : a, right: b === undefined ? '(not run)' : b};
    if (Object.hasOwn(expected, expression)) result.accepted.push({...row, reason: expected[expression]});
    else result.unexplained.push(row);
  }
  return result;
}

if (process.argv[1] && import.meta.url.endsWith(process.argv[1].split('/').pop())) {
  const [leftPath, leftLabel, rightPath, rightLabel, expectedPath] = process.argv.slice(2);
  if (!rightLabel) throw new Error('usage: compare-probes.mjs left.txt leftLabel right.txt rightLabel [expected.json]');
  const expected = expectedPath ? JSON.parse(readFileSync(expectedPath, 'utf8')) : {};
  const result = compareProbes(parseProbeOutput(readFileSync(leftPath, 'utf8')), parseProbeOutput(readFileSync(rightPath, 'utf8')), expected, {identicalErrorsAllowed: process.env.IDENTICAL_ERRORS === '1'});
  console.log(`${result.total} expressions: ${result.same} byte-identical on ${leftLabel} and ${rightLabel}, ${result.accepted.length} accepted differences, ${result.unexplained.length} unexplained`);
  for (const row of result.accepted) console.log('ACCEPTED', JSON.stringify({...row, [leftLabel]: row.left, [rightLabel]: row.right, left: undefined, right: undefined}));
  for (const row of result.unexplained) console.log('DIFFERENT', JSON.stringify({expression: row.expression, [leftLabel]: row.left, [rightLabel]: row.right}));
  if (result.unexplained.length || result.total === 0) process.exit(1);
}
