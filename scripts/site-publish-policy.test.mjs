// SPDX-License-Identifier: AGPL-3.0-or-later
// Only a run for main may publish the reviewer site, and it does so with the Actions deploy of GitHub
// Pages (no push to a gh-pages branch). Every site of the organisation shares one browser origin, so a
// page published from another branch could read what the real sites save in the browser. Branches and
// pull requests build and test the site and publish nothing.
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
// The entries of a block: the lines after `header`, indented by exactly `indent` spaces.
function block(text, header, indent) {
  const lines = text.split('\n');
  const start = lines.indexOf(header);
  assert.notEqual(start, -1, `${header.trim()} exists`);
  const keys = [];
  for (const line of lines.slice(start + 1)) {
    if (!line.startsWith(' '.repeat(indent)) || line[indent] === ' ') break;
    keys.push(line.slice(indent).trim());
  }
  return keys;
}
const jobNames = (text) => [...text.slice(text.indexOf('\njobs:')).matchAll(/^ {2}([\w-]+):\s*$/gm)].map((m) => m[1]);

test('the deploy job runs only for a push to main; it alone can write Pages', () => {
  assert.match(site, /^permissions:\n {2}contents: read\n/m);
  assert.ok(jobNames(site).includes('deploy'));
  for (const name of jobNames(site)) {
    const text = job(site, name);
    const permissions = text.match(/^ {4}permissions:(.*)$/m);
    if (permissions) assert.equal(permissions[1].trim(), '', `permissions of ${name} is a mapping`);
    if (name !== 'deploy') assert.doesNotMatch(text, /(pages|id-token|contents): write/, name);
  }
  const deploy = job(site, 'deploy');
  const condition = deploy.match(/^ {4}if: (.*)$/m);
  assert.ok(condition, 'the deploy job has a condition');
  assert.ok(condition[1].startsWith("github.event_name == 'push' && github.ref == 'refs/heads/main'"), condition[1]);
  assert.doesNotMatch(condition[1], /\|\|/);
  assert.deepEqual(block(deploy, '    permissions:', 6), ['pages: write', 'id-token: write']);
  assert.deepEqual(block(deploy, '    environment:', 6).slice(0, 1), ['name: github-pages']);
  assert.match(deploy, /uses: actions\/deploy-pages@/);
  assert.doesNotMatch(deploy, /actions\/checkout/);
});

test('the Pages artifact is the tested site, made only for a push to main, named by the attempt', () => {
  const lines = site.split('\n');
  const upload = lines.findIndex((line) => line.includes('actions/upload-pages-artifact@'));
  assert.notEqual(upload, -1);
  let start = upload;
  while (!lines[start].startsWith('      - ')) start--;
  let end = upload + 1;
  while (end < lines.length && !lines[end].startsWith('      - ') && !/^ {0,2}\S/.test(lines[end])) end++;
  const step = lines.slice(start, end).join('\n');
  assert.match(step, /if: .*github\.event_name == 'push' && github\.ref == 'refs\/heads\/main'/);
  assert.match(step, /if: \$\{\{ success\(\) && /, 'the upload follows only a successful job');
  assert.doesNotMatch(step, /!cancelled\(\)/);
  const name = step.match(/^ {10}name: (.*)$/m);
  assert.ok(job(site, 'site').includes(`outputs:\n      site: ${name[1]}`));
  assert.ok(name && name[1].includes('${{ github.run_attempt }}'), 'the artifact name carries the attempt');
  assert.ok(deployStep().includes('artifact_name: ${{ needs.site.outputs.site }}'), 'deploy-pages reads the same artifact name');
  assert.equal(site.split('upload-pages-artifact').length - 1, 1);
  assert.match(step, /upload-pages-artifact@v5/);
});

function deployStep() {
  const deploy = job(site, 'deploy');
  const at = deploy.indexOf('actions/deploy-pages@');
  assert.notEqual(at, -1);
  assert.match(deploy.slice(at, at + 30), /^actions\/deploy-pages@v5/);
  return deploy.slice(at);
}

test('a deploy of an older commit is skipped: the head check is the first step and guards the deploy', () => {
  const deploy = job(site, 'deploy');
  const steps = deploy.slice(deploy.indexOf('\n    steps:\n') + 12).replace(/^ {6}#.*\n/gm, '').split(/\n(?=      - )/);
  assert.match(steps[0], /git ls-remote "https:\/\/github\.com\/\$\{GITHUB_REPOSITORY\}" refs\/heads\/main/);
  assert.match(steps[0], /GITHUB_SHA/);
  // a head that cannot be read fails the job; it must not look like "main moved on"
  assert.ok(steps[0].includes('test -n "$head" || { echo "::error::could not read the head of main"; exit 1; }'));
  assert.ok(steps[0].indexOf('test -n "$head"') < steps[0].indexOf('if [ "$head" = "$GITHUB_SHA" ]'));
  assert.doesNotMatch(steps[0], /secrets|token/i);
  for (const step of steps.slice(1)) assert.match(step, /if: steps\.head\.outputs\.current == 'true'/);
  assert.match(job(site, 'verify'), /if: needs\.deploy\.outputs\.page_url != ''/);
});

test('no workflow pushes to a gh-pages branch or reads one, and no branch folder is published', () => {
  for (const file of readdirSync(workflows)) {
    const text = read(file);
    assert.doesNotMatch(text, /peaceiris\/actions-gh-pages|publish_branch|keep_files|gh-pages/, file);
    if (file !== 'site.yml') assert.doesNotMatch(text, /deploy-pages|upload-pages-artifact|pages: write|id-token: write/, file);
  }
  assert.doesNotMatch(site, /previews|github\.head_ref|github\.ref_name|requestPagesBuild|build_type/);
});

test('the policy test and the workflows start the site workflow when they change', () => {
  const filters = [...site.matchAll(/^ {4}paths:\n((?: {6}- .*\n)+)/gm)].map((m) => m[1]);
  assert.equal(filters.length, 2, 'push and pull_request both filter paths');
  for (const filter of filters) {
    assert.match(filter, /- '\.github\/workflows\/\*\*'/);
    assert.match(filter, /- 'scripts\/site-publish-policy\.test\.mjs'/);
  }
});
