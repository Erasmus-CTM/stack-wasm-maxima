#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Print a short, readable excerpt of the compiler traces when compiler evidence fails.

The raw traces are retained as a build artifact; this excerpt makes the job log enough to see what the evidence code met:
how many commands of each kind were recorded, a couple of full examples of each kind, and every row that names a given file.
"""
import collections
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compiler_evidence import commands  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
LOGS = ROOT / '.cache/runtime-build/logs'
LIMIT = 900


def show(row):
    return ' '.join(row['command'].split())[:LIMIT]


def excerpt(name, needles):
    path = LOGS / name
    print('=== ' + name, flush=True)
    if not path.is_file():
        print('(missing)')
        return
    try:
        rows = commands(path.read_bytes())
    except Exception as error:  # the excerpt is for diagnosis only
        print('(commands() failed: %r)' % (error,))
        return
    kinds = collections.defaultdict(list)
    for row in rows:
        kinds[(row['executable'], row['executed'], row['generatedLisp'])].append(row)
    for key, group in sorted(kinds.items()):
        print('-- %s executed=%s printedLisp=%s: %d rows' % (key[0], key[1], key[2], len(group)))
        for row in group[:2]:
            print('   ' + show(row))
    links = [r for r in rows if r['executable'] in ('emcc', 'em++') and '-c' not in r['tokens'] and '-o' in r['tokens']]
    print('-- %d target link rows (BINARYEN_EXTRA_PASSES settings found on each)' % len(links))
    for row in links[:12]:
        settings = re.findall(r"BINARYEN_EXTRA_PASSES=\S+", row['command'])
        print('   executed=%s printedLisp=%s settings=%s -o %s' % (row['executed'], row['generatedLisp'], settings, row['tokens'][row['tokens'].index('-o') + 1]))
    for needle in needles:
        print('-- rows naming ' + needle)
        for row in [r for r in rows if needle in r['command']][:6]:
            print('   executed=%s printedLisp=%s %s' % (row['executed'], row['generatedLisp'], show(row)))


if __name__ == '__main__':
    needles = sys.argv[1:] or ['maxima-package.c']
    excerpt('ecl-cross-build.log', needles)
    excerpt('maxima-cross-build.log', needles)
    config = LOGS / 'ecl-config.log'
    print('=== ecl-config.log link flag lines')
    if config.is_file():
        for line in config.read_text(errors='replace').splitlines():
            if line.startswith(('LDFLAGS=', 'SHARED_LDFLAGS=', 'BUNDLE_LDFLAGS=', 'PROGRAM_LDFLAGS=', 'CFLAGS=', 'CC=')):
                print(line[:LIMIT])
