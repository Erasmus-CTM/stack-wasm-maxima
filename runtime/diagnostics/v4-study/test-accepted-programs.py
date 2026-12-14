#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
import gzip
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('accepted_programs', Path(__file__).with_name('accepted-programs.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class AcceptedPrograms(unittest.TestCase):
    def write(self, directory, body):
        path = Path(directory) / 'accepted.json.gz'
        with gzip.open(path, 'wt', encoding='utf-8') as handle:
            json.dump(body, handle)
        return path

    def test_programs_keep_expression_and_accepted_result_in_order(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.write(directory, {'programs': [{'expression': 'a', 'expected': [True, 1]}, {'expression': 'b', 'expected': {'k': 2}}]})
            report = module.convert(path)
        self.assertEqual([(p['question'], p['expression'], p['result']) for p in report['programs']],
                         [('#0', 'a', [True, 1]), ('#1', 'b', {'k': 2})])

    def test_an_empty_or_malformed_file_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            for body in ({'programs': []}, {'programs': [{'expression': 'a'}]}, {'programs': [{'expected': 1}]}):
                with self.assertRaises(ValueError):
                    module.convert(self.write(directory, body))


if __name__ == '__main__':
    unittest.main()
