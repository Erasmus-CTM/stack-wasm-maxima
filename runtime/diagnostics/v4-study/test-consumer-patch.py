#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('consumer_patch', Path(__file__).with_name('consumer-patch.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

SESSION = "const child = new W(url, {\n      workerData: {}, execArgv: process.execArgv.filter(value => !value.startsWith('--input-type'))});\n"
TEST = "const a = 'block([],' + print(FAKE) + ',gramschmidt(matrix([1,0],[0,1]),\"error\"))';\nconst b = 'ctm_classified_errcatch(gramschmidt(matrix([1,0],[0,1]),\"error\"))';\n"
PY = "bad = 'gramschmidt(matrix([1,0],[0,1]),\"error\")'\n"


class ConsumerPatch(unittest.TestCase):
    def tree(self, folder, session=SESSION, test=TEST):
        root = Path(folder)
        (root / '_extensions/ctm-stack/native').mkdir(parents=True)
        (root / 'tests/native').mkdir(parents=True)
        (root / '_extensions/ctm-stack/native/node-session.mjs').write_text(session)
        (root / 'tests/native/result-channel.test.mjs').write_text(test)
        (root / 'tests/native/test_learner_faults.py').write_text(PY)
        return root

    def test_both_edits_apply(self):
        with tempfile.TemporaryDirectory() as folder:
            root = self.tree(folder)
            counts = module.patch(root)
            session = (root / '_extensions/ctm-stack/native/node-session.mjs').read_text()
            self.assertIn('stdout: true, stderr: true', session)
            self.assertIn('child.stdout?.resume()', session)
            test = (root / 'tests/native/result-channel.test.mjs').read_text()
            self.assertNotIn('gramschmidt', test)
            self.assertEqual(test.count('invert(1)'), 2)
            self.assertEqual(counts['tests/native/result-channel.test.mjs'], 2)
            self.assertEqual((root / 'tests/native/test_learner_faults.py').read_text(), "bad = 'invert(1)'\n")

    def test_a_changed_consumer_is_an_error(self):
        for session, test in ((SESSION.replace('execArgv', 'argv'), TEST), (SESSION, TEST.replace('gramschmidt', 'other'))):
            with tempfile.TemporaryDirectory() as folder:
                with self.assertRaises(AssertionError):
                    module.patch(self.tree(folder, session, test))


if __name__ == '__main__':
    unittest.main()
