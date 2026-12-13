# SPDX-License-Identifier: AGPL-3.0-or-later
"""Record the third-party "deployed" runtime comparison without gating on it.

maxima-on-wasm.pages.dev is not ours and can be redeployed at any time, so a
build must not fail because its files changed. The comparison is run and kept
as evidence: this module summarises it into ``deployed-status.json`` and prints
one warning per finding. The owned-runtime candidates are not affected: they
stay strict and are checked by ``check-acceptance.py``.
"""
import json
from pathlib import Path


def summarise(directory: Path, run_exit: int, compare_exit: int) -> dict:
    drift, observed, problems = {}, {}, []
    for path in sorted(directory.glob('browser-*.json')):
        row = json.loads(path.read_text())
        observed[path.stem] = {'ok': bool(row.get('ok')), 'error': row.get('error')}
        for item in row.get('deployedDrift') or []:
            drift[item['path']] = item
    comparison = directory / 'comparison.json'
    status = 'not-run'
    if comparison.is_file():
        status = json.loads(comparison.read_text()).get('status', 'unknown')
    if run_exit:
        problems.append(f'probe run exited {run_exit}')
    if compare_exit:
        problems.append(f'comparison exited {compare_exit}')
    if status != 'passed' and not problems:
        problems.append('comparison status ' + status)
    return {'schema': 1, 'informational': True, 'runExit': run_exit, 'compareExit': compare_exit,
            'comparisonStatus': status, 'problems': problems, 'driftedFiles': sorted(drift.values(), key=lambda r: r['path']),
            'browserReports': observed,
            'note': 'The deployed site is third-party. Drift and differences are reported here and never fail the build.'}


def warnings(summary: dict) -> list:
    lines = [f"::warning title=Deployed runtime comparison::{row['path']} drifted from the 21 October record "
             f"({row['pinnedSha256'][:12]} -> {row['observedSha256'][:12]})" for row in summary['driftedFiles']]
    lines += [f'::warning title=Deployed runtime comparison::{problem}' for problem in summary['problems']]
    return lines


def main(argv) -> int:
    directory, run_exit, compare_exit = Path(argv[1]), int(argv[2]), int(argv[3])
    summary = summarise(directory, run_exit, compare_exit)
    (directory / 'deployed-status.json').write_text(json.dumps(summary, indent=2) + '\n')
    for line in warnings(summary):
        print(line)
    print(f"Deployed comparison (informational): {summary['comparisonStatus']}, "
          f"{len(summary['driftedFiles'])} drifted file(s), {len(summary['problems'])} problem(s)")
    return 0


if __name__ == '__main__':
    import sys
    raise SystemExit(main(sys.argv))
