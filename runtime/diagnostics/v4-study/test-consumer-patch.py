#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
import importlib.util
from pathlib import Path
import shutil
import subprocess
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
            self.assertIn('child.stdout?.pipe(process.stderr', session)
            self.assertNotIn('resume()', session)
            test = (root / 'tests/native/result-channel.test.mjs').read_text()
            self.assertNotIn('gramschmidt', test)
            self.assertEqual(test.count('invert(1)'), 2)
            self.assertEqual(counts['tests/native/result-channel.test.mjs'], 2)
            self.assertEqual((root / 'tests/native/test_learner_faults.py').read_text(), "bad = 'invert(1)'\n")

    def test_nothing_is_written_when_a_later_edit_does_not_apply(self):
        with tempfile.TemporaryDirectory() as folder:
            root = self.tree(folder, test=TEST.replace('gramschmidt', 'other'))
            before = {path: path.read_text() for path in root.rglob('*') if path.is_file()}
            with self.assertRaises(AssertionError):
                module.patch(root)
            self.assertEqual({path: path.read_text() for path in root.rglob('*') if path.is_file()}, before)

    def test_a_changed_consumer_is_an_error(self):
        for session, test in ((SESSION.replace('execArgv', 'argv'), TEST), (SESSION, TEST.replace('gramschmidt', 'other'))):
            with tempfile.TemporaryDirectory() as folder:
                with self.assertRaises(AssertionError):
                    module.patch(self.tree(folder, session, test))

    @unittest.skipUnless(shutil.which('node'), 'needs node')
    def test_a_fatal_message_of_the_worker_reaches_the_parents_standard_error_and_not_its_protocol_stream(self):
        # A real worker thread, started by the patched line. Its console output must arrive on the parent's stderr, and
        # nothing of it on the parent's stdout, which carries the session protocol.
        with tempfile.TemporaryDirectory() as folder:
            root = self.tree(folder)
            module.patch(root)
            line = (root / '_extensions/ctm-stack/native/node-session.mjs').read_text()
            (root / 'worker.mjs').write_text('console.log(";;; Loading #P\\"/maxima-limits.fas\\"");\nconsole.error("FATAL: Unexpected mark stack overflow");\n')
            (root / 'session.mjs').write_text(
                "import { Worker as W } from 'node:worker_threads';\n"
                "const url = new URL('./worker.mjs', import.meta.url);\n" + line.replace('const child = new W', 'const child = new W', 1)
                + "\nawait new Promise(resolve => child.on('exit', resolve));\n")
            done = subprocess.run(['node', str(root / 'session.mjs')], capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(done.stdout, '')
            self.assertIn('FATAL: Unexpected mark stack overflow', done.stderr)
            self.assertIn('Loading #P', done.stderr)

    @unittest.skipUnless(shutil.which('node'), 'needs node')
    def test_discarding_the_streams_would_lose_the_fatal_message(self):
        # The control of the test above: with the streams only resumed, as an earlier version of the patch did, the message is lost.
        with tempfile.TemporaryDirectory() as folder:
            root = self.tree(folder)
            module.patch(root)
            path = root / '_extensions/ctm-stack/native/node-session.mjs'
            line = path.read_text().replace("child.stdout?.pipe(process.stderr, {end: false}); child.stderr?.pipe(process.stderr, {end: false});",
                                            'child.stdout?.resume(); child.stderr?.resume();')
            (root / 'worker.mjs').write_text('console.error("FATAL: lost");\n')
            (root / 'session.mjs').write_text("import { Worker as W } from 'node:worker_threads';\nconst url = new URL('./worker.mjs', import.meta.url);\n" + line
                                              + "\nawait new Promise(resolve => child.on('exit', resolve));\n")
            done = subprocess.run(['node', str(root / 'session.mjs')], capture_output=True, text=True, timeout=60)
            self.assertNotIn('FATAL', done.stderr)


if __name__ == '__main__':
    unittest.main()
