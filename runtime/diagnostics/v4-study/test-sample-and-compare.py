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
    def test_choose_is_stratified_deterministic_and_keeps_some_failing_questions(self):
        files = [{'rel': f'{g}/a.xml', 'path': '', 'group': g} for g in ('big', 'small', 'mid')]
        questions = [[f'{g}/a.xml', f'{g}-{i}', True, True, True, ''] for g, n in (('big', 40), ('small', 1), ('mid', 9)) for i in range(n)]
        questions += [['mid/a.xml', f'mid-bad-{i}', False, False, False, 'x'] for i in range(5)]
        sample = sampler.choose(questions, files, 20, 3, 1)
        self.assertEqual(len(sample), 20)
        count = lambda group, before: sum(1 for r in sample if r['group'] == group and r['before'] == before)
        self.assertEqual(count('small', 'pass'), 1)
        self.assertGreaterEqual(count('mid', 'pass'), 2)
        self.assertGreater(count('big', 'pass'), count('mid', 'pass'))
        self.assertEqual(sum(1 for r in sample if r['before'] != 'pass'), 3)
        self.assertEqual(sampler.choose(questions, files, 20, 3, 1), sample)
        self.assertNotEqual(sampler.choose(questions, files, 20, 3, 2), sample)

    def test_layout_finds_each_source_in_its_checkout(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for rel in ('stack/samplequestions/x.xml', 'chk/examples/stack/y.xml', 'cs/native-questions/z.xml'):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text('<quiz/>')
            sample = [{'group': 'g', 'rel': 'moodle-qtype_stack/samplequestions/x.xml', 'question': 'a', 'before': 'pass'},
                      {'group': 'g', 'rel': 'ctm-checkers/examples/stack/y.xml', 'question': 'b', 'before': 'pass'},
                      {'group': 'h', 'rel': 'native-questions/z.xml', 'question': 'c', 'before': 'pass'},
                      {'group': 'h', 'rel': 'native-questions/z.xml', 'question': 'd', 'before': 'pass'}]
            self.assertEqual(sampler.layout(sample, root / 'out', root / 'stack', root / 'chk', root / 'cs'), (4, 3))
            files = json.load(open(root / 'out/FILES.json'))
            self.assertEqual(files[2]['path'], str(root / 'cs/native-questions/z.xml'))
            self.assertEqual(len((root / 'out/keys.jsonl').read_text().splitlines()), 4)
            with self.assertRaises(ValueError):
                sampler.resolve('elsewhere/q.xml', root, root, root)
            sample[0]['rel'] = 'moodle-qtype_stack/samplequestions/missing.xml'
            with self.assertRaises(FileNotFoundError):
                sampler.layout(sample, root / 'out2', root / 'stack', root / 'chk', root / 'cs')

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

    def test_timing_summary_reports_ratios_that_one_slow_question_does_not_decide(self):
        pairs = [(10, 11)] * 20 + [(1000, 3000)]
        line = comparer.timing_summary(pairs, 'v3', 'v4')
        self.assertIn('measured questions 21: v3 1200 ms, v4 3220 ms (2.68x)', line)
        self.assertIn('median 1.10, quartiles 1.10 to 1.10', line)
        self.assertIn('without the five slowest questions 160 ms and 176 ms (1.10x)', line)


if __name__ == '__main__':
    unittest.main()
