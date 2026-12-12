#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


def module(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), Path(__file__).with_name(name + '.py'))
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


sampler, comparer = module('sample-keys'), module('compare-measure')
XML = '<quiz>{}</quiz>'
QUESTION = '<question type="stack"><name><text>{}</text></name></question>'


class SampleTests(unittest.TestCase):
    def test_groups_and_stratified_sample(self):
        self.assertEqual(sampler.group_of('ctm-checkers/examples/stack/a.xml'), 'ctm-checkers/top')
        self.assertEqual(sampler.group_of('ctm-checkers/examples/stack/corpus/a.xml'), 'ctm-checkers/corpus')
        self.assertEqual(sampler.group_of('native-questions/a.xml'), 'ctm-stack/native-questions')
        self.assertEqual(sampler.group_of('native-questions/jsxgraph/a.xml'), 'ctm-stack/native-questions/jsxgraph')
        self.assertEqual(sampler.group_of('moodle-qtype_stack/samplequestions/stacklibrary/HELM/x/y.xml'), 'stack-library/HELM')
        self.assertEqual(sampler.group_of('moodle-qtype_stack/samplequestions/stackdemo/y.xml'), 'stack-samplequestions/stackdemo')
        self.assertEqual(sampler.group_of('moodle-qtype_stack/tests/behat/x.xml'), 'stack-tests-fixtures')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            files = []
            for group, count in (('big', 40), ('small', 1), ('mid', 9)):
                path = root / (group + '.xml')
                path.write_text(XML.format(''.join(QUESTION.format(f'{group}-{i}') for i in range(count))) + '')
                files.append({'rel': 'native-questions/' + group + '.xml', 'path': str(path), 'group': group})
            pool, chosen = sampler.sample(files, 20, 1)
            counts = {g: sum(1 for c in chosen if c[0] == g) for g in pool}
            self.assertEqual(counts['small'], 1)
            self.assertGreaterEqual(counts['mid'], 2)
            self.assertGreater(counts['big'], counts['mid'])
            self.assertEqual(len(chosen), len(set(chosen)))
            self.assertEqual(sampler.sample(files, 20, 1)[1], chosen)
            self.assertNotEqual(sampler.sample(files, 20, 2)[1], chosen)

    def test_state_changes_are_listed_in_both_directions(self):
        with tempfile.TemporaryDirectory() as directory:
            def write(name, rows):
                folder = Path(directory) / name
                folder.mkdir()
                (folder / 'requests.jsonl').write_text(''.join(json.dumps(r[0]) + '\n' for r in rows))
                (folder / 'dyn-0.jsonl').write_text(''.join(json.dumps(r[1]) + '\n' for r in rows if r[1]))
                return folder
            ok = lambda k: {'key': k, 'ok': True, 'ms': 10}
            fail = lambda k: {'key': k, 'ok': False, 'error': 'boom', 'ms': 30}
            rows_a = [({'key': ['f', 'p'], 'request': {}}, ok(['f', 'p'])), ({'key': ['f', 'q'], 'request': {}}, ok(['f', 'q'])),
                      ({'key': ['f', 'r'], 'compile_error': 'x'}, None)]
            rows_b = [({'key': ['f', 'p'], 'request': {}}, ok(['f', 'p'])), ({'key': ['f', 'q'], 'request': {}}, fail(['f', 'q'])),
                      ({'key': ['f', 'r'], 'request': {}}, ok(['f', 'r']))]
            a, b = comparer.load(write('a', rows_a)), comparer.load(write('b', rows_b))
            changed = [row for row in comparer.compare(a, b) if row[1] != row[2]]
            self.assertEqual(changed, [(('f', 'q'), 'pass', 'fail-run'), (('f', 'r'), 'no-build', 'pass')])
            self.assertEqual(comparer.detail(('f', 'q'), *b), 'boom')


if __name__ == '__main__':
    unittest.main()
