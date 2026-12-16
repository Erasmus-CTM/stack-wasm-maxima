// SPDX-License-Identifier: AGPL-3.0-or-later
// Only a run for main may publish the reviewer site. Every site of the organisation shares one
// browser origin, so a page published from another branch could read what the real sites save in
// the browser. Branches and pull requests build and test the site and publish nothing.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const workflows = join(root, '.github', 'workflows');
const read = (file) => readFileSync(join(workflows, file), 'utf8').replace(/\r\n/g, '\n');
const site = read('site.yml');

// The text of one top-level job (from "  name:" to the next two-space key).
function job(text, name) {
  const lines = text.split('\n');
  const start = lines.findIndex((line) => line === `  ${name}:`);
  assert.notEqual(start, -1, `job ${name} exists`);
  let end = lines.length;
  for (let i = start + 1; i < lines.length; i++) {
    if (/^ {2}\S/.test(lines[i]) || /^\S/.test(lines[i])) { end = i; break; }
  }
  return lines.slice(start, end).join('\n');
}

test('the publish job runs only for a push to main, and only the publish job can write', () => {
  assert.match(site, /^permissions:\n {2}contents: read\n/m);
  const jobNames = [...site.slice(site.indexOf('\njobs:')).matchAll(/^ {2}([\w-]+):\s*$/gm)].map(m => m[1]);
  assert.ok(jobNames.includes('publish'));
  for (const name of jobNames) {
    const permissions = job(site, name).match(/^ {4}permissions:(.*)$/m);
    if (permissions) assert.equal(permissions[1].trim(), '', `permissions of ${name} is a mapping`);
  }
  const publish = job(site, 'publish');
  const condition = publish.match(/^ {4}if: (.*)$/m);
  assert.ok(condition, 'the publish job has a condition');
  assert.ok(condition[1].startsWith("github.event_name == 'push' && github.ref == 'refs/heads/main'"), condition[1]);
  assert.doesNotMatch(condition[1], /\|\|/);
});

test('the policy test and the workflows start the site workflow when they change', () => {
  const filters = [...site.matchAll(/^ {4}paths:\n((?: {6}- .*\n)+)/gm)].map(m => m[1]);
  assert.equal(filters.length, 2, 'push and pull_request both filter paths');
  for (const filter of filters) {
    assert.match(filter, /- '\.github\/workflows\/\*\*'/);
    assert.match(filter, /- 'scripts\/site-publish-policy\.test\.mjs'/);
  }
});

test('the publish job writes the whole site at the root, never into a branch folder', () => {
  const publish = job(site, 'publish');
  assert.match(publish, /destination_dir: \.\s*$/m);
  assert.doesNotMatch(publish, /previews/);
  assert.doesNotMatch(publish, /github\.ref_name|github\.head_ref/);
});

test('no other workflow publishes to gh-pages and contents: write is for the publish job only', () => {
  for (const file of readdirSync(workflows)) {
    if (file === 'site.yml') continue;
    const text = read(file);
    assert.doesNotMatch(text, /peaceiris\/actions-gh-pages|publish_branch/, file);
  }
  const others = site.replace(job(site, 'publish'), '');
  assert.doesNotMatch(others, /contents: write/);
});
