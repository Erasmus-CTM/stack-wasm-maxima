// SPDX-License-Identifier: AGPL-3.0-or-later
// A deep-recursion smoke probe for a packaged runtime: a function that recurses `depth` levels through MAP, each level leaving
// pointers on the shadow stack, and forces a full collection at the bottom. A worker that aborts there (the collector's mark
// stack, or any other abort) fails it. Each depth is run in a session of its own, because an abort ends the session.
// It is NOT a regression check for the ECL #860 backport: it passes on the v4 build with and without the backport (study runs),
// because at these depths the runtime reaches its own stack limit before the collector's mark stack fills. The check that
// fails without the backport is the native job of .github/workflows/ecl-mark-stack.yml.
//   passed    the collection completed and the function returned the expected sum
//   handled   Lisp signalled a stack-depth condition (the runtime's own limit) and the session lived: not a mark-stack abort
//   aborted   the session died or the runtime reported the mark stack: the defect
// usage: RT=... STK=... node mark-stack-probe.mjs 50,100,150,200,300,400
// session.mjs needs the consumer's session files that setup.sh puts beside it, so it is loaded only when the command runs.

export const DEEP = '(progn (defun ctm-deep-probe (n) (if (zerop n) (progn (ext:gc t) 0) (let ((r 0)) (map nil (lambda (x) (setq r (+ (ctm-deep-probe (1- n)) (car x)))) (vector (cons n nil))) r))) ';
export const expressionFor = depth => `eval_string_lisp("${DEEP}(ctm-deep-probe ${depth}))")`;

// The function returns the sum 1 + 2 + ... + depth (each level adds its own n on the way up), so a wrong number means the stack was damaged.
export function classify(outcome, depth) {
  if (outcome.ok) return String(outcome.value).replace(/[^0-9]/g, '') === String(depth * (depth + 1) / 2) ? 'passed' : 'aborted';
  if (/mark stack|abort|unreachable|exit|terminated|died|closed|memory access|RuntimeError|crash/i.test(outcome.error)) return 'aborted';
  if (/stack|depth|overflow|too deep|limit/i.test(outcome.error)) return 'handled';
  return 'aborted';
}

export async function probeDepths(depths, open, run) {
  const rows = [];
  for (const depth of depths) {
    let outcome;
    try {
      const {session} = await open({});
      outcome = await run(session, expressionFor(depth));
      await session.stop().catch(() => {});
    } catch (error) { outcome = {ok: false, error: 'session did not start or died: ' + String(error && error.message || error).slice(0, 200)}; }
    rows.push({depth, verdict: classify(outcome, depth), detail: outcome.ok ? outcome.value : outcome.error});
  }
  return rows;
}

if (process.argv[1] && import.meta.url.endsWith(process.argv[1].split('/').pop())) {
  const depths = (process.argv[2] || '50,100,150,200,300,400').split(',').map(Number);
  const {openSession, attempt} = await import('./session.mjs');
  const rows = await probeDepths(depths, openSession, attempt);
  for (const row of rows) console.log(`depth ${row.depth}\t${row.verdict}\t${String(row.detail).slice(0, 160)}`);
  const aborted = rows.filter(row => row.verdict === 'aborted').length;
  console.log(JSON.stringify({depths: rows.length, passed: rows.filter(r => r.verdict === 'passed').length, handled: rows.filter(r => r.verdict === 'handled').length, aborted}));
  process.exit(aborted ? 1 : 0);
}
