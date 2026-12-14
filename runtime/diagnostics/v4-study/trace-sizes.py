#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which runtime files a STACK question opens, with their sizes.

usage: trace-sizes.py sizes.json trace.txt [trace.txt ...]
sizes.json: the rows of sizes.mjs (path 'runtime/<file>', raw, gzip9, br11).
trace.txt: one path per line, the files the runtime opened (node-runtime.mjs with STUDY_TRACE_OPENS).
The five files the page always loads (maxima.js, maxima_thread.js, maxima.wasm, libecl.so, share_files.js) are not opened through the
runtime's file system and are always counted. Prints a markdown table of the files and their totals; an opened path that is
not a runtime file (STACK's own files, directories, the user's directory) is ignored."""
import json
import sys

ALWAYS = ('maxima.js', 'maxima_thread.js', 'maxima.wasm', 'libecl.so', 'share_files.js')


def touched(rows, lines):
    files = {row['path'].removeprefix('runtime/'): row for row in rows if row.get('kind') == 'runtime'}
    names = {name for name in ALWAYS if name in files}
    for line in lines:
        name = line.strip().lstrip('/')
        if name in files:
            names.add(name)
    return sorted(names), files


def render(names, files, label=''):
    out = [f'| file{label} | raw | gzip -9 | brotli -11 |', '|---|--:|--:|--:|']
    total = {'raw': 0, 'gzip9': 0, 'br11': 0}
    for name in names:
        row = files[name]
        out.append(f"| {name} | {row['raw']:,} | {row['gzip9']:,} | {row['br11']:,} |")
        for key in total:
            total[key] += row[key]
    out.append(f"| **{len(names)} files** | {total['raw']:,} | {total['gzip9']:,} | {total['br11']:,} |")
    return '\n'.join(out), total


if __name__ == '__main__':
    rows = json.load(open(sys.argv[1]))['rows']
    lines = [line for path in sys.argv[2:] for line in open(path, encoding='utf-8')]
    names, files = touched(rows, lines)
    print(render(names, files)[0])
