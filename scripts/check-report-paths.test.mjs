// SPDX-License-Identifier: AGPL-3.0-or-later
import test from 'node:test';
import assert from 'node:assert/strict';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { findLocalPaths, scanTree } from './check-report-paths.mjs';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');

test('committed files under reports/ carry no absolute local paths', () => {
  assert.deepEqual(scanTree(root), []);
});

test('finds macOS, Windows and Linux home folders', () => {
  const found = (text) => findLocalPaths(text).length > 0;
  assert.ok(found('at /Users/someone/work/run.mjs:1:2'));
  assert.ok(found('at file:///C:/Users/someone/work/run.mjs:1:2'));
  assert.ok(found(String.raw`C:\\Users\\someone\\work`));
  assert.ok(found('C:\\Users\\someone\\work'));
  assert.ok(found('open /home/someone/work/x'));
});

test('accepts repo-relative paths and the two service accounts', () => {
  assert.deepEqual(findLocalPaths('at prototype/runtime-callentry/run.mjs:56:22'), []);
  assert.deepEqual(findLocalPaths('/home/runner/work/repo/repo/x'), []);
  assert.deepEqual(findLocalPaths('/home/web_user/.maxima/maxima-init.lisp'), []);
  assert.equal(findLocalPaths('/home/runnerx/work').length, 1);
});
