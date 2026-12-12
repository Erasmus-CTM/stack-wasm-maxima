#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The older STACK pin's associativity setting reaches only the older pin's sessions."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLDER, NEWER = '10d323311b7f39fb7b092dd10ce75f7d8632f525', '33383047af39c204bf4442802a058f8b918b2b1b'


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


compat = load(HERE / 'older_stack_compat.py', 'older_stack_compat')
reference = load(ROOT / 'scripts/milestone-three/native-reference.py', 'native_reference')


class OlderStackCompat(unittest.TestCase):
    def test_only_the_older_pin_gets_the_setting(self):
        self.assertIn('*inconsistent-declarations*', compat.lisp_form(OLDER))
        self.assertEqual(compat.lisp_form(NEWER), '')
        self.assertEqual(compat.lisp_form('0' * 40), '')
        self.assertEqual(compat.batch_line(NEWER), '')
        self.assertTrue(compat.batch_line(OLDER).startswith(':lisp (setq ') and compat.batch_line(OLDER).endswith('\n'))

    def test_the_setting_names_exactly_the_two_associativity_pairs(self):
        # Removing anything else from Maxima's list would hide a real inconsistency.
        form = compat.lisp_form(OLDER)
        self.assertEqual(form.count('$lassociative'), 1)
        self.assertEqual(form.count('$rassociative'), 1)
        self.assertNotIn('$integer', form)
        self.assertNotIn('$increasing', form)

    def test_the_batch_starts_with_the_preface_only_when_given_one(self):
        with tempfile.TemporaryDirectory() as directory:
            texts = []
            for index, preface in enumerate(('', compat.batch_line(OLDER))):
                home = Path(directory) / str(index)
                home.mkdir()
                texts.append(reference.make_batch(Path(directory), home, [], preface))
            plain, prefaced = texts
            self.assertTrue(plain.startswith('display2d:false$'))
            self.assertTrue(prefaced.startswith(compat.batch_line(OLDER) + 'display2d:false$'))
            self.assertEqual(prefaced[len(compat.batch_line(OLDER)):].replace(str(Path(directory) / '1'), '?'),
                             plain.replace(str(Path(directory) / '0'), '?'))

    @unittest.skipUnless(os.environ.get('CTM_NATIVE_MAXIMA'), 'set CTM_NATIVE_MAXIMA to a Maxima 5.50 executable')
    def test_maxima_rejects_the_pair_unless_the_setting_is_applied(self):
        maxima = os.environ['CTM_NATIVE_MAXIMA']
        declarations = 'nary("nounand",65)$\ndeclare("nounand",lassociative)$\ndeclare("nounand",rassociative)$\nprint("DONE")$\nquit()$\n'
        with tempfile.TemporaryDirectory() as directory:
            results = []
            for name, preface in (('control', ''), ('compat', compat.batch_line(OLDER))):
                path = Path(directory) / (name + '.mac')
                path.write_text(preface + declarations)
                run = subprocess.run([maxima, '--very-quiet', '--quit-on-error', '--batch=' + str(path)],
                                     capture_output=True, text=True, timeout=300)
                results.append((run.returncode, run.stdout + run.stderr))
            self.assertNotEqual(results[0][0], 0)
            self.assertIn('declare: inconsistent declaration', results[0][1])
            self.assertEqual(results[1][0], 0)
            self.assertIn('DONE', results[1][1])


if __name__ == '__main__':
    unittest.main()
