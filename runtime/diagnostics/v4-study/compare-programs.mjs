// SPDX-License-Identifier: AGPL-3.0-or-later
// Compare the replay of the same programs on two runtimes (and each against the result captured in the browser run).
// Every difference is printed with the program, both outputs and a first classification:
//   formatting-only      equal once whitespace is removed
//   error-or-timeout     one side raised
//   grade-field          a validity, score, correctness or answer-note field differs
//   other-difference     needs a reading: different-but-equal form, changed simplification, or changed answer
// usage: node compare-programs.mjs browser.json left.json leftLabel right.json rightLabel
import {readFileSync} from 'node:fs';
const [reportPath, leftPath, leftLabel, rightPath, rightLabel] = process.argv.slice(2);
const captured = JSON.parse(readFileSync(reportPath, 'utf8')).programs;
const left = JSON.parse(readFileSync(leftPath, 'utf8')).rows, right = JSON.parse(readFileSync(rightPath, 'utf8')).rows;
if (left.length !== right.length || left.length !== captured.length) throw new Error('The replays cover different programs');
const GRADE = /"(?:valid|score|correct|state|answernote|answer_note|status|cas_valid|feedback)"/;
const classify = (a, b) => {
  if (!a.ok || !b.ok) return 'error-or-timeout';
  if (a.value.replace(/\s+/g, '') === b.value.replace(/\s+/g, '')) return 'formatting-only';
  const fields = value => { try { return JSON.stringify(Object.fromEntries(Object.entries(JSON.parse(value)).filter(([k]) => GRADE.test('"' + k + '"')))); } catch { return null; } };
  const flat = value => { try { const find = (x, out = []) => { if (x && typeof x === 'object') for (const [k, v] of Object.entries(x)) { if (GRADE.test('"' + k + '"')) out.push([k, v]); find(v, out); } return out; }; return JSON.stringify(find(JSON.parse(value))); } catch { return null; } };
  return flat(a.value) !== flat(b.value) ? 'grade-field' : 'other-difference';
};
const counts = {same: 0, 'formatting-only': 0, 'error-or-timeout': 0, 'grade-field': 0, 'other-difference': 0};
const printed = [];
left.forEach((a, i) => {
  const b = right[i];
  if (a.ok && b.ok && a.value === b.value) { counts.same++; return; }
  const kind = classify(a, b);
  counts[kind]++;
  printed.push({index: i, operation: captured[i].operation, question: captured[i].question, kind, [leftLabel]: a.ok ? a.value : 'ERR ' + a.error, [rightLabel]: b.ok ? b.value : 'ERR ' + b.error});
});
const browser = right.filter((b, i) => b.ok && b.value === JSON.stringify(captured[i].result)).length;
console.log(JSON.stringify({programs: left.length, ...counts, [rightLabel + 'EqualsBrowserCapture']: browser}));
for (const row of printed) console.log(JSON.stringify(row));
