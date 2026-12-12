#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Turn ctm-stack's committed accepted programs into the report shape replay-programs.mjs reads.

usage: accepted-programs.py ACCEPTED_PROGRAMS.json.gz OUT/browser.json
Each program keeps its expression and the result runtime-v3 gave when it was accepted (`expected`); the label is its position.
"""
import gzip
import json
from pathlib import Path
import sys


def convert(source: Path) -> dict:
    programs = json.load(gzip.open(source, 'rt', encoding='utf-8'))['programs']
    if not programs or not all(isinstance(row.get('expression'), str) and 'expected' in row for row in programs):
        raise ValueError('The accepted programs file has no usable programs')
    return {'passed': True, 'source': 'ctm-stack tests/native/accepted-programs.json.gz',
            'programs': [{'operation': 'accepted', 'question': f'#{index}', 'expression': row['expression'], 'result': row['expected']}
                         for index, row in enumerate(programs)]}


if __name__ == '__main__':
    report = convert(Path(sys.argv[1]))
    Path(sys.argv[2]).parent.mkdir(parents=True, exist_ok=True)
    Path(sys.argv[2]).write_text(json.dumps(report))
    print(len(report['programs']), 'programs')
