// SPDX-License-Identifier: AGPL-3.0-or-later
// Read what probe.mjs printed for probes-symbols.json, and compare the symbols of two runtimes.
//   node symbols-summary.mjs parse raw.txt out.json
//   node symbols-summary.mjs compare a.json labelA b.json labelB
import {readFileSync, writeFileSync} from 'node:fs';

// Lines other than the two answers (a warning the runtime printed, the READY line) are never counted on by position.
export function parseSymbols(text) {
  const lines = text.split('\n').filter(Boolean);
  const answers = lines.map((line, index) => ({line, index})).filter(row => row.line.startsWith('eval_string_lisp('));
  if (answers.length !== 2) throw new Error('Expected two symbol answers, found ' + answers.length);
  const names = row => {
    let value = JSON.parse(row.line.slice(row.line.indexOf('\t') + 1));
    // The harness may return the Lisp string itself or a one-element list holding it.
    if (Array.isArray(value) && value.length === 1) value = value[0];
    if (typeof value !== 'string') throw new Error('A symbol answer is not a string: ' + row.line.slice(0, 200));
    return value.split(',').filter(Boolean);
  };
  const ready = lines.slice(0, answers[0].index).reverse().find(line => /\d/.test(line) && line.includes('ms'));
  return {maxima: ready ? ready.split('\t').slice(-2)[0] : null, variables: names(answers[0]), functions: names(answers[1])};
}

export function compareSymbols(a, labelA, b, labelB) {
  const out = [];
  for (const kind of ['variables', 'functions']) {
    const x = new Set(a[kind]), y = new Set(b[kind]);
    const gone = a[kind].filter(name => !y.has(name)), added = b[kind].filter(name => !x.has(name));
    out.push(`${kind}: ${labelA} ${a[kind].length}, ${labelB} ${b[kind].length}, only ${labelA} ${gone.length}, only ${labelB} ${added.length}`);
    out.push(`  only ${labelA}: ${gone.join(' ')}`, `  only ${labelB}: ${added.join(' ')}`);
  }
  return out.join('\n');
}

if (process.argv[1] && import.meta.url.endsWith(process.argv[1].split('/').pop())) {
  const [command, ...args] = process.argv.slice(2);
  if (command === 'parse') writeFileSync(args[1], JSON.stringify(parseSymbols(readFileSync(args[0], 'utf8'))));
  else if (command === 'compare') console.log(compareSymbols(JSON.parse(readFileSync(args[0], 'utf8')), args[1], JSON.parse(readFileSync(args[2], 'utf8')), args[3]));
  else throw new Error('usage: parse raw out | compare a labelA b labelB');
}
