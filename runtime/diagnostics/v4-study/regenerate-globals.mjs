// SPDX-License-Identifier: AGPL-3.0-or-later
// The consumer's native/maxima-globals.json lists the names the runtime already defines (libraryNames: functions, macros, arrays)
// and the variables it binds (maxima). A name the new Maxima defines but the list lacks would let a question put an array or an
// ordering on a library symbol. This script takes the symbol dumps of the two runtimes (symbols-summary.mjs parse) and moves the
// list from the old runtime to the new one: every function that is defined or has an autoload property on the new runtime and not
// on the old one is added to libraryNames, every variable bound only on the new one is added to maxima, and what only the old
// one had is removed. It prints the names it added and removed, and writes nothing else.
//   node regenerate-globals.mjs maxima-globals.json old-symbols.json new-symbols.json out.json
import {readFileSync, writeFileSync} from 'node:fs';

// The name a user types for a Maxima symbol: the leading $ goes, and a name that is all upper case or all lower case swaps case.
export function userName(symbol) {
  const name = symbol.replace(/^\$/, '');
  if (name !== name.toLowerCase() && name === name.toUpperCase()) return name.toLowerCase();
  if (name !== name.toUpperCase() && name === name.toLowerCase()) return name.toUpperCase();
  return name;
}

// The consumer's layout: one key per line, a list's names one per line, nothing indented (so a regeneration diffs as added lines only).
export const layout = globals => '{\n' + Object.entries(globals).map(([key, value]) => Array.isArray(value)
  ? JSON.stringify(key) + ':[\n' + value.map(name => JSON.stringify(name)).join(',\n') + '\n]'
  : JSON.stringify(key) + ': ' + JSON.stringify(value)).join(',\n') + '\n}\n';

const bytewise = (a, b) => (a < b ? -1 : a > b ? 1 : 0);

export function regenerate(globals, oldSymbols, newSymbols) {
  const out = JSON.parse(JSON.stringify(globals));
  const report = {};
  const move = (key, kind, lists) => {
    const was = new Set(oldSymbols[kind]), is = new Set(newSymbols[kind]);
    const removed = oldSymbols[kind].filter(s => !is.has(s)).map(userName).filter(name => lists.some(list => out[list].includes(name)));
    for (const list of lists) out[list] = out[list].filter(name => !removed.includes(name));
    // A name that one of the lists already carries stays where it is and is not added again.
    const added = newSymbols[kind].filter(s => !was.has(s)).map(userName).filter(name => !lists.some(list => out[list].includes(name)));
    out[key] = [...out[key], ...added].sort(bytewise);
    report[key] = {added, removed};
  };
  move('libraryNames', 'functions', ['libraryNames']);
  move('maxima', 'variables', ['maxima', 'stack', 'runtime', 'options']);
  return {globals: out, report};
}

if (process.argv[1] && import.meta.url.endsWith(process.argv[1].split('/').pop())) {
  const [globalsPath, oldPath, newPath, outPath] = process.argv.slice(2);
  if (!outPath) throw new Error('usage: regenerate-globals.mjs maxima-globals.json old-symbols.json new-symbols.json out.json');
  const {globals, report} = regenerate(JSON.parse(readFileSync(globalsPath, 'utf8')), JSON.parse(readFileSync(oldPath, 'utf8')), JSON.parse(readFileSync(newPath, 'utf8')));
  writeFileSync(outPath, layout(globals));
  for (const [key, {added, removed}] of Object.entries(report)) {
    console.log(`${key}: added ${added.length}: ${added.join(' ')}`);
    console.log(`${key}: removed ${removed.length}: ${removed.join(' ')}`);
  }
}
