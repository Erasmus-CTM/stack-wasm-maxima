#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('trace_sizes', Path(__file__).with_name('trace-sizes.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

ROWS = [{'path': 'runtime/' + name, 'kind': 'runtime', 'raw': raw, 'gzip9': raw // 4, 'br11': raw // 5} for name, raw in (
    ('maxima.js', 100), ('maxima.wasm', 1000), ('libecl.so', 500), ('share_files.js', 50), ('maxima-limits.fas', 400),
    ('maxima-quadpack.fas', 900), ('share/maxima/1/share/stringproc/stringproc.mac', 40), ('share/maxima/1/share/draw/draw.lisp', 80))]


class TraceSizes(unittest.TestCase):
    def test_the_always_loaded_files_and_the_opened_runtime_files_are_counted(self):
        names, files = module.touched(ROWS, ['/maxima-limits.fas\n', '/share/maxima/1/share/stringproc/stringproc.mac\n'])
        self.assertEqual(names, ['libecl.so', 'maxima-limits.fas', 'maxima.js', 'maxima.wasm', 'share/maxima/1/share/stringproc/stringproc.mac', 'share_files.js'])
        text, total = module.render(names, files)
        self.assertEqual(total, {'raw': 2090, 'gzip9': 522, 'br11': 418})
        self.assertIn('| **6 files** | 2,090 |', text)

    def test_paths_that_are_not_runtime_files_are_ignored(self):
        names, _ = module.touched(ROWS, ['/ctm/stack/maxima/x.mac', '/share/maxima/1/share/', '/share/maxima/1/share/draw/draw.lisp.bak', '\n'])
        self.assertEqual(names, ['libecl.so', 'maxima.js', 'maxima.wasm', 'share_files.js'])

    def test_a_file_that_is_not_opened_is_not_counted(self):
        names, _ = module.touched(ROWS, ['/maxima-limits.fas'])
        self.assertNotIn('maxima-quadpack.fas', names)
        self.assertNotIn('share/maxima/1/share/draw/draw.lisp', names)


if __name__ == '__main__':
    unittest.main()
