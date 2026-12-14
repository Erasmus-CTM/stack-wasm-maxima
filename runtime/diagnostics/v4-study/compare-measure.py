#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Compare two scripts/measure outputs of the same keys (one per runtime) and list every state change.

usage: compare-measure.py DIR_A LABEL_A DIR_B LABEL_B
A state is no-build, build-unmeasured, pass, fail-test or fail-run, as scripts/measure/compare.py defines them.
"""
import collections
import json
import os
import sys


def load(directory):
    requests = {}
    with open(os.path.join(directory, 'requests.jsonl')) as handle:
        for line in handle:
            row = json.loads(line)
            requests[tuple(row['key'])] = row
    dyn = {}
    for name in sorted(os.listdir(directory)):
        if name.startswith('dyn-') and name.endswith('.jsonl'):
            with open(os.path.join(directory, name)) as handle:
                for line in handle:
                    row = json.loads(line)
                    dyn[tuple(row['key'])] = row
    return requests, dyn


def state(key, requests, dyn):
    if 'request' not in requests.get(key, {}):
        return 'no-build'
    row = dyn.get(key)
    if row is None:
        return 'build-unmeasured'
    if row.get('ok'):
        return 'pass'
    return 'fail-test' if row.get('failedTests') else 'fail-run'


def detail(key, requests, dyn):
    row = dyn.get(key, {})
    return (requests.get(key, {}).get('compile_error') or row.get('error') or json.dumps(row.get('failedTests') or '')) [:240]


def compare(a, b):
    requests_a, dyn_a = a
    requests_b, dyn_b = b
    keys = sorted(set(requests_a) | set(requests_b))
    rows = [(key, state(key, requests_a, dyn_a), state(key, requests_b, dyn_b)) for key in keys]
    return rows


def paired_times(a, b):
    """(ms in a, ms in b) for each question that ran to the end in both."""
    return [(row.get('ms'), b[1][key].get('ms')) for key, row in a[1].items() if key in b[1] and row.get('ms') and b[1][key].get('ms')]


def timing_summary(both, label_a, label_b):
    """Total and per-question ratios. The total is dominated by the few slowest questions and the two runtimes run on different
    machines, so the median and quartiles of the per-question ratios and the total without the five slowest are reported too."""
    left, right = sum(x for x, _ in both), sum(y for _, y in both)
    ratios = sorted(y / x for x, y in both)
    q = lambda p: ratios[min(len(ratios) - 1, int(p * len(ratios)))]
    slowest = sorted(range(len(both)), key=lambda i: -max(both[i]))[:5]
    rest = [pair for i, pair in enumerate(both) if i not in slowest]
    rl, rr = sum(x for x, _ in rest), sum(y for _, y in rest)
    return (f'measured questions {len(both)}: {label_a} {left} ms, {label_b} {right} ms ({right / left:.2f}x); per-question ratio '
            f'{label_b}/{label_a} median {q(0.5):.2f}, quartiles {q(0.25):.2f} to {q(0.75):.2f}; without the five slowest questions '
            f'{rl} ms and {rr} ms ({rr / rl:.2f}x)')


if __name__ == '__main__':
    dir_a, label_a, dir_b, label_b = sys.argv[1:5]
    a, b = load(dir_a), load(dir_b)
    rows = compare(a, b)
    totals = {label: collections.Counter(r[i] for r in rows) for label, i in ((label_a, 1), (label_b, 2))}
    print('questions', len(rows))
    for label, counter in totals.items():
        print(label, dict(sorted(counter.items())))
    changed = [r for r in rows if r[1] != r[2]]
    print('state changes', len(changed), collections.Counter((r[1], r[2]) for r in changed))
    for key, left, right in changed:
        print(f'{left} -> {right}: {key[0]} | {key[1]}')
        print(f'    {label_a}: {detail(key, *a)}')
        print(f'    {label_b}: {detail(key, *b)}')
    # Time per question where both ran to the end.
    both = paired_times(a, b)
    if both:
        print(timing_summary(both, label_a, label_b))
