// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from 'node:assert/strict';
import { checkPinned, informationalDrift } from './pinned-drift.mjs';

const known = { sha256: 'a'.repeat(64), fileBytes: 10 };
const call = (overrides = {}) => {
  const drift = [];
  const args = { pathname: '/share_files.js', known, digest: 'b'.repeat(64), bytes: 12, owned: false, informational: false, drift, ...overrides };
  return { drift, run: () => checkPinned(args) };
};

// A matching or unpinned file never drifts, in any mode.
for (const informational of [false, true]) {
  assert.deepEqual(call({ digest: known.sha256, informational }).run(), { pinVerified: true });
  assert.deepEqual(call({ known: undefined, informational }).run(), { pinVerified: false });
}
// Default and owned-runtime behaviour: a changed file is fatal.
assert.throws(call().run, /Pinned runtime hash mismatch: \/share_files\.js/);
assert.throws(call({ owned: true, informational: true }).run, /Pinned runtime hash mismatch/);
// The deployed comparison with the opt-in: served as found, recorded, not fatal.
{
  const logged = [];
  const log = console.log; console.log = line => logged.push(line);
  try {
    const c = call({ informational: true });
    const result = c.run();
    c.run();
    assert.equal(result.pinVerified, false);
    assert.deepEqual(c.drift, [{ path: '/share_files.js', pinnedSha256: known.sha256, pinnedBytes: 10,
      observedSha256: 'b'.repeat(64), observedBytes: 12 }]);
    assert.equal(logged.length, 1, 'one warning per drifted file');
    assert.match(logged[0], /^::warning title=Deployed runtime drift::\/share_files\.js /);
  } finally { console.log = log; }
}
// Only the exact opt-in value turns the mode on.
assert.equal(informationalDrift({}), false);
assert.equal(informationalDrift({ CTM_DEPLOYED_DRIFT: '1' }), false);
assert.equal(informationalDrift({ CTM_DEPLOYED_DRIFT: 'informational' }), true);
console.log('pinned drift policy ok');
