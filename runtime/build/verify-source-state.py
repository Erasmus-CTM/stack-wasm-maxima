#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Check that every tracked Maxima and ECL input byte is the original byte."""
import argparse
import json
from pathlib import Path
from source_state import verify

ROOT = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument('phase', choices=('before', 'after'))
args = parser.parse_args()
report = verify(ROOT, ROOT / '.cache/runtime-build', args.phase)
print(json.dumps({'phase': args.phase, 'passed': True, 'upstreamUnmodified': report['upstreamUnmodified'],
                  'files': sum(len(row['files']) for row in report['sources'])}))
