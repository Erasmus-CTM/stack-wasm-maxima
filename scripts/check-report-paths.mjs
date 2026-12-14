// SPDX-License-Identifier: AGPL-3.0-or-later
// Fails when a committed file under reports/ contains a developer's absolute
// local path (macOS or Windows home folders, or a Linux home folder other than
// the two service accounts listed below). Run: node scripts/check-report-paths.mjs
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

// Home folders that are not a person's machine: the GitHub Actions runner and
// the Emscripten virtual file system's user.
export const ALLOWED_LINUX_HOMES = ['runner', 'web_user'];

// A backslash in JSON text is written as two characters, so every pattern that
// can contain one accepts one or two.
const SEP = String.raw`(?:/|\\{1,2})`;
export const PATTERNS = [
  { name: 'macOS home folder', re: /\/Users\/[^\s"'\\/]+/g },
  { name: 'Windows home folder', re: new RegExp(String.raw`[A-Za-z]:${SEP}Users${SEP}[^\s"'\\/]+`, 'g') },
  {
    name: 'Linux home folder',
    re: new RegExp(String.raw`/home/(?!(?:${ALLOWED_LINUX_HOMES.join('|')})(?![A-Za-z0-9_.-]))[A-Za-z0-9_.-]+/`, 'g'),
  },
];

export function findLocalPaths(text) {
  const hits = [];
  for (const { name, re } of PATTERNS) {
    for (const m of text.matchAll(re)) hits.push({ kind: name, match: m[0] });
  }
  return hits;
}

export function scanTree(root) {
  const files = execFileSync('git', ['ls-files', '-z', '--', 'reports'], { cwd: root })
    .toString('utf8').split('\0').filter(Boolean);
  const problems = [];
  for (const file of files) {
    let buf;
    try { buf = readFileSync(join(root, file)); } catch { continue; }
    if (buf.includes(0)) continue; // binary
    for (const hit of findLocalPaths(buf.toString('utf8'))) problems.push({ file, ...hit });
  }
  return problems;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const root = join(dirname(fileURLToPath(import.meta.url)), '..');
  const problems = scanTree(root);
  for (const p of problems) console.error(`${p.file}: ${p.kind}: ${p.match}`);
  if (problems.length) {
    console.error(`${problems.length} absolute local path(s) under reports/. Use repo-relative paths.`);
    process.exit(1);
  }
  console.log('reports/: no absolute local paths');
}
