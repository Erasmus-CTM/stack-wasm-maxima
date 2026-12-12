#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""v3 vs v4 per-file size table.
usage: compare-sizes.py v3.json v4.json [served.json] > table.md
served.json: the runtime paths one STACK question requests (the servedAssets of a milestone-one run); adds their totals."""
import json, re, sys
a = {r['path']: r for r in json.load(open(sys.argv[1]))['rows'] if r['kind'] == 'runtime'}
b = {r['path']: r for r in json.load(open(sys.argv[2]))['rows'] if r['kind'] == 'runtime'}
norm = lambda p: re.sub(r'share/maxima/[^/]+/', 'share/maxima/<ver>/', p)
na = {norm(k): v for k, v in a.items()}; nb = {norm(k): v for k, v in b.items()}
def fmt(x): return f'{x:,}'
def pct(x, y): return '' if not x else f'{(y - x) * 100 / x:+.1f}%'
big = [k for k in sorted(set(na) | set(nb)) if (na.get(k, {'raw': 0})['raw'] >= 100000 or nb.get(k, {'raw': 0})['raw'] >= 100000)]
print('| file | v3 raw | v4 raw | Δ | v3 gz9 | v4 gz9 | Δ | v3 br11 | v4 br11 | Δ |')
print('|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|')
def row(name, x, y):
    g = lambda r, k: r[k] if r else 0
    print(f"| {name} | {fmt(g(x,'raw'))} | {fmt(g(y,'raw'))} | {pct(g(x,'raw'), g(y,'raw'))} | {fmt(g(x,'gzip9'))} | {fmt(g(y,'gzip9'))} | {pct(g(x,'gzip9'), g(y,'gzip9'))} | {fmt(g(x,'br11'))} | {fmt(g(y,'br11'))} | {pct(g(x,'br11'), g(y,'br11'))} |")
for k in big: row(k, na.get(k), nb.get(k))
rest = [k for k in set(na) | set(nb) if k not in big]
tot = lambda d, ks, m: sum(d[k][m] for k in ks if k in d)
agg = lambda d, ks: {'raw': tot(d, ks, 'raw'), 'gzip9': tot(d, ks, 'gzip9'), 'br11': tot(d, ks, 'br11')}
row(f'{len(rest)} smaller files', agg(na, rest), agg(nb, rest))
row('**all runtime files**', agg(na, na), agg(nb, nb))
if len(sys.argv) > 3:
    served = {norm(p.lstrip('/')) for p in json.load(open(sys.argv[3]))}
    ks = sorted(k.removeprefix('runtime/') for k in served)
    sa = {k for k in na if k.removeprefix('runtime/') in ks}; sb = {k for k in nb if k.removeprefix('runtime/') in ks}
    print('\n**Files one STACK question loads** (' + str(len(ks)) + ' paths requested by the milestone-one run)\n')
    print('| | v3 raw | v4 raw | Δ | v3 gz9 | v4 gz9 | Δ | v3 br11 | v4 br11 | Δ |')
    print('|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|')
    row('startup set', agg(na, sa), agg(nb, sb))
only_a = sorted(set(na) - set(nb)); only_b = sorted(set(nb) - set(na))
print(f'\nOnly in v3: {only_a}\n\nOnly in v4: {only_b}')
