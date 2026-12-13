#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Apply, in a scratch ctm-stack checkout, the consumer edits that runtime-v4 needs beyond the tag literals.

usage: consumer-patch.py CTM_STACK_CHECKOUT

1. The Node session keeps a worker's console output off the protocol stream. The v4 runtime writes one line
   (`;;; Loading #P"/maxima-limits.fas"`) to its process output while it starts, before any startup file can run.
   (A test double that has no output streams is allowed for.)
2. The result-channel test and the learner-fault test need a call that still raises a Lisp condition on Maxima 5.50 (`invert(1)`); the old trigger no longer does.
Each edit must apply exactly once, so a consumer that changed is reviewed instead of skipped. Nothing is committed.
"""
import sys
from pathlib import Path

EDITS = [
    ('_extensions/ctm-stack/native/node-session.mjs',
     "execArgv: process.execArgv.filter(value => !value.startsWith('--input-type'))});",
     "execArgv: process.execArgv.filter(value => !value.startsWith('--input-type')), stdout: true, stderr: true});\n"
     "    child.stdout?.resume(); child.stderr?.resume();", 1),
    ('tests/native/result-channel.test.mjs', 'gramschmidt(matrix([1,0],[0,1]),"error")', 'invert(1)', None),
    ('tests/native/test_learner_faults.py', 'gramschmidt(matrix([1,0],[0,1]),"error")', 'invert(1)', None),
]


def patch(checkout: Path) -> dict:
    counts = {}
    for name, old, new, expected in EDITS:
        path = checkout / name
        text = path.read_text(encoding='utf-8')
        found = text.count(old)
        assert found and (expected is None or found == expected), f'{name}: expected text found {found} times; the consumer changed, review it'
        path.write_text(text.replace(old, new), encoding='utf-8')
        counts[name] = found
    return counts


if __name__ == '__main__':
    print(patch(Path(sys.argv[1])))
