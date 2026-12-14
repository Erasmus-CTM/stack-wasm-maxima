#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The stratified question sample of the v4 study: choose it once, then lay it out for scripts/measure.

choose  QUESTIONS.json FILES.json TOTAL FAILING OUT.json [SEED]
    QUESTIONS.json is an earlier scripts/measure listing ([file, question, build, run, pass, first error] per question),
    FILES.json its [{rel,path,group}] file list. The sample takes TOTAL-FAILING questions that passed (shared over the groups
    in proportion to their size, at least MIN_PER_GROUP each, or all of a small group) and up to FAILING that did not pass, so that a
    question that now passes shows up as a change as well as one that no longer does. OUT.json is committed with the study.
layout  SAMPLE.json OUT_DIR  --stack DIR --checkers DIR --ctm-stack DIR
    Writes OUT_DIR/keys.jsonl ({"key":[file,question],"group":..}) and OUT_DIR/FILES.json for the chosen questions, with the
    sources found in the three checkouts: moodle-qtype_stack/ is STACK at the pin, ctm-checkers/examples/stack/ the checker
    examples, native-questions/ ctm-stack's own.
"""
import argparse
import json
import math
import random
from pathlib import Path

MIN_PER_GROUP = 2


def choose(questions, files, total, failing, seed):
    group = {row['rel']: row['group'] for row in files}
    passed, other = {}, []
    for rel, name, _build, _run, ok, _error in questions:
        if ok:
            passed.setdefault(group[rel], []).append((rel, name))
        else:
            other.append((group[rel], rel, name))
    rng = random.Random(seed)
    wanted = total - min(failing, len(other))
    size = sum(len(items) for items in passed.values())
    spare = max(wanted - MIN_PER_GROUP * len(passed), 0)
    chosen, left = [], []
    for name in sorted(passed):
        items = sorted(passed[name])
        count = min(len(items), MIN_PER_GROUP + math.floor(spare * len(items) / size))
        picked = rng.sample(items, count)
        chosen.extend({'group': name, 'rel': rel, 'question': question, 'before': 'pass'} for rel, question in picked)
        left.extend((name, rel, question) for rel, question in items if (rel, question) not in picked)
    # Rounding down and small groups leave a few places over: fill them from what is left, whatever the group.
    short = wanted - len(chosen)
    for name, rel, question in rng.sample(left, max(min(short, len(left)), 0)):
        chosen.append({'group': name, 'rel': rel, 'question': question, 'before': 'pass'})
    for name, rel, question in rng.sample(sorted(other), min(failing, len(other))):
        chosen.append({'group': name, 'rel': rel, 'question': question, 'before': 'not-passing'})
    return sorted(chosen, key=lambda row: (row['group'], row['rel'], row['question']))


def resolve(rel, stack, checkers, ctm_stack):
    for prefix, root in (('moodle-qtype_stack/', stack), ('ctm-checkers/examples/stack/', checkers / 'examples/stack'),
                         ('native-questions/', ctm_stack / 'native-questions')):
        if rel.startswith(prefix):
            return root / rel[len(prefix):]
    raise ValueError('no checkout for ' + rel)


def layout(sample, out, stack, checkers, ctm_stack):
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for row in sample:
        path = resolve(row['rel'], stack, checkers, ctm_stack)
        if not path.is_file():
            raise FileNotFoundError(path)
        files[row['rel']] = {'rel': row['rel'], 'path': str(path), 'group': row['group']}
    (out / 'FILES.json').write_text(json.dumps(list(files.values()), indent=1))
    (out / 'keys.jsonl').write_text(''.join(json.dumps({'key': [row['rel'], row['question']], 'group': row['group']}) + '\n' for row in sample))
    return len(sample), len(files)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)
    pick = sub.add_parser('choose')
    pick.add_argument('questions'), pick.add_argument('files'), pick.add_argument('total', type=int)
    pick.add_argument('failing', type=int), pick.add_argument('out'), pick.add_argument('seed', type=int, nargs='?', default=20261212)
    lay = sub.add_parser('layout')
    lay.add_argument('sample'), lay.add_argument('out')
    for name in ('stack', 'checkers', 'ctm_stack'):
        lay.add_argument('--' + name.replace('_', '-'), required=True)
    args = parser.parse_args()
    if args.command == 'choose':
        sample = choose(json.load(open(args.questions)), json.load(open(args.files)), args.total, args.failing, args.seed)
        Path(args.out).write_text(json.dumps(sample, indent=1, ensure_ascii=False) + '\n')
        counts = {}
        for row in sample:
            counts.setdefault(row['group'], [0, 0])[row['before'] != 'pass'] += 1
        print(len(sample), 'questions', json.dumps(counts, indent=1))
    else:
        print('questions, files:', *layout(json.load(open(args.sample)), Path(args.out), Path(args.stack), Path(args.checkers), Path(args.ctm_stack)))


if __name__ == '__main__':
    main()
