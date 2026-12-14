#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('repin', Path(__file__).with_name('repin-ctm-stack.py'))
repin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repin)


def tree(root: Path, skip=None):
    for name in repin.LITERAL_FILES:
        if name == skip:
            continue
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("x = 'runtime-v3'\nname = 'maxima-runtime-v3.tar.gz'\noffer = 'Runtime-v3 source archives'\n")
    pin = root / '_extensions/ctm-stack/native/release.json'
    pin.parent.mkdir(parents=True, exist_ok=True)
    pin.write_text(json.dumps({'schema': 1, 'tag': 'runtime-v3', 'record': 'maxima-runtime-v3.json', 'recordSha256': '0' * 64}))


class RepinTests(unittest.TestCase):
    def test_every_literal_and_the_pin_move_to_the_new_release(self):
        with tempfile.TemporaryDirectory() as directory:
            root, release = Path(directory) / 'c', Path(directory) / 'r'
            release.mkdir()
            tree(root)
            body = b'{"tag": "runtime-v4"}'
            (release / 'maxima-runtime-v4.json').write_bytes(body)
            result = repin.repin(root, release, 'runtime-v3', 'runtime-v4')
            self.assertEqual(set(result['replaced']), set(repin.LITERAL_FILES))
            for name in repin.LITERAL_FILES:
                self.assertEqual((root / name).read_text(),
                                 "x = 'runtime-v4'\nname = 'maxima-runtime-v4.tar.gz'\noffer = 'Runtime-v4 source archives'\n")
            pin = json.loads((root / '_extensions/ctm-stack/native/release.json').read_text())
            self.assertEqual(pin, {'schema': 1, 'tag': 'runtime-v4', 'record': 'maxima-runtime-v4.json',
                                   'recordSha256': hashlib.sha256(body).hexdigest()})

    def test_a_consumer_file_that_no_longer_names_the_old_tag_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root, release = Path(directory) / 'c', Path(directory) / 'r'
            release.mkdir()
            tree(root)
            (root / repin.LITERAL_FILES[0]).write_text('nothing here\n')
            (release / 'maxima-runtime-v4.json').write_text('{}')
            with self.assertRaisesRegex(AssertionError, 'no longer names runtime-v3'):
                repin.repin(root, release, 'runtime-v3', 'runtime-v4')

    def test_nothing_is_written_when_a_later_file_or_the_pin_is_refused(self):
        for broken in ('file', 'pin'):
            with tempfile.TemporaryDirectory() as directory:
                root, release = Path(directory) / 'c', Path(directory) / 'r'
                release.mkdir()
                tree(root)
                (release / 'maxima-runtime-v4.json').write_text('{}')
                if broken == 'file':
                    (root / repin.LITERAL_FILES[-1]).write_text('nothing here\n')
                else:
                    (root / '_extensions/ctm-stack/native/release.json').write_text(json.dumps({'tag': 'runtime-v2', 'record': 'maxima-runtime-v2.json'}))
                before = {path: path.read_text() for path in root.rglob('*') if path.is_file()}
                with self.assertRaises(AssertionError):
                    repin.repin(root, release, 'runtime-v3', 'runtime-v4')
                self.assertEqual({path: path.read_text() for path in root.rglob('*') if path.is_file()}, before, broken)

    def test_a_missing_record_and_a_wrong_current_pin_are_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root, release = Path(directory) / 'c', Path(directory) / 'r'
            release.mkdir()
            tree(root)
            with self.assertRaises(AssertionError):
                repin.repin(root, release, 'runtime-v3', 'runtime-v4')
            (release / 'maxima-runtime-v4.json').write_text('{}')
            (root / '_extensions/ctm-stack/native/release.json').write_text(json.dumps({'tag': 'runtime-v2', 'record': 'maxima-runtime-v2.json'}))
            with self.assertRaises(AssertionError):
                repin.repin(root, release, 'runtime-v3', 'runtime-v4')


if __name__ == '__main__':
    unittest.main()
