#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Stratified sample of the STACK questions scripts/measure runs.

usage: sample-keys.py CTM_STACK_CHECKOUT CTM_CHECKERS_SOURCE STACK_CHECKOUT OUT_DIR TOTAL [SEED]

The questions come from the same places as the full measurement: ctm-checkers' examples, ctm-stack's native questions,
STACK's sample questions (its library, import tests, demos, JS examples) and STACK's behat fixtures. A stratum is the
source group; each keeps at least MIN_PER_GROUP questions (or all it has) and the rest is shared in proportion to size.
Writes OUT_DIR/keys.jsonl ({"key":[file,question]}), OUT_DIR/FILES.json ([{rel,path,group}]) and OUT_DIR/sample.json.
"""
import json
import math
import random
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

MIN_PER_GROUP = 2


def group_of(rel: str) -> str:
    parts = rel.split('/')
    if parts[0] == 'ctm-checkers':
        return 'ctm-checkers/' + (parts[3] if len(parts) > 4 else 'top')
    if parts[0] == 'native-questions':
        return 'ctm-stack/native-questions' + ('/jsxgraph' if len(parts) > 2 else '')
    if parts[:2] == ['moodle-qtype_stack', 'tests']:
        return 'stack-tests-fixtures'
    if parts[2:3] == ['stacklibrary']:
        return 'stack-library/' + parts[3]
    if len(parts) == 3:
        return 'stack-samplequestions/' + parts[2]
    return 'stack-samplequestions/' + parts[2]


def questions(path: Path):
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return []
    names = []
    for question in root.iter('question'):
        if question.get('type') == 'stack':
            name = question.findtext('name/text')
            if name is not None:
                names.append(name)
    return names


def collect(ctm_stack: Path, checkers: Path, stack: Path):
    sources = [('ctm-checkers/examples/stack', checkers / 'examples/stack'),
               ('native-questions', ctm_stack / 'native-questions'),
               ('moodle-qtype_stack/samplequestions', stack / 'samplequestions'),
               ('moodle-qtype_stack/tests/behat', stack / 'tests/behat')]
    files = []
    for prefix, folder in sources:
        for path in sorted(folder.rglob('*.xml')):
            rel = prefix + '/' + path.relative_to(folder).as_posix()
            files.append({'rel': rel, 'path': str(path), 'group': group_of(rel)})
    return files


def sample(files, total, seed):
    pool = {}
    for row in files:
        for name in questions(Path(row['path'])):
            pool.setdefault(row['group'], []).append((row['rel'], name))
    size = sum(len(items) for items in pool.values())
    chosen = []
    rng = random.Random(seed)
    remaining = max(total - MIN_PER_GROUP * len(pool), 0)
    for group in sorted(pool):
        items = sorted(pool[group])
        want = min(len(items), MIN_PER_GROUP + math.floor(remaining * len(items) / size))
        chosen.extend((group, rel, name) for rel, name in rng.sample(items, want))
    return pool, chosen


if __name__ == '__main__':
    ctm_stack, checkers, stack, out, total = map(str, sys.argv[1:6])
    seed = int(sys.argv[6]) if len(sys.argv) > 6 else 20261212
    files = collect(Path(ctm_stack), Path(checkers), Path(stack))
    pool, chosen = sample(files, int(total), seed)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    used = {rel for _, rel, _ in chosen}
    (out / 'FILES.json').write_text(json.dumps([row for row in files if row['rel'] in used], indent=1))
    (out / 'keys.jsonl').write_text(''.join(json.dumps({'key': [rel, name], 'group': group}) + '\n' for group, rel, name in sorted(chosen)))
    summary = {'seed': seed, 'requested': int(total), 'questions': sum(len(v) for v in pool.values()), 'sampled': len(chosen),
               'groups': {group: {'questions': len(pool[group]), 'sampled': sum(1 for g, _, _ in chosen if g == group)} for group in sorted(pool)}}
    (out / 'sample.json').write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
