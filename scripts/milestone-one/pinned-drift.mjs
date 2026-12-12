// SPDX-License-Identifier: AGPL-3.0-or-later
// Decide what a file's hash means for the third-party "deployed" comparison.
//
// The deployed site (maxima-on-wasm.pages.dev) is not ours: it can be
// redeployed at any time. Its files were hashed once (21 October 2026).
// A candidate that is our own build is always strict. The deployed
// comparison is informational when CTM_DEPLOYED_DRIFT=informational is set:
// a changed file is served as found, recorded with both hashes and
// reported as a warning. Without that setting every mismatch is fatal.
export const informationalDrift = (env = process.env) => env.CTM_DEPLOYED_DRIFT === 'informational';

export function checkPinned({ pathname, known, digest, bytes, owned, informational, drift }) {
  if (!known || known.sha256 === digest) return { pinVerified: Boolean(known) };
  if (owned || !informational) throw new Error('Pinned runtime hash mismatch: ' + pathname);
  const row = { path: pathname, pinnedSha256: known.sha256, pinnedBytes: known.fileBytes ?? null,
    observedSha256: digest, observedBytes: bytes };
  if (!drift.some(item => item.path === pathname)) {
    drift.push(row);
    console.log('::warning title=Deployed runtime drift::' + pathname + ' differs from the 21 October record (pinned '
    + known.sha256.slice(0, 12) + ', observed ' + digest.slice(0, 12) + '). The third-party site changed; informational only.');
  }
  return { pinVerified: false, drift: row };
}
