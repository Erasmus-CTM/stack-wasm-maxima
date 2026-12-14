#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('make_opt', Path(__file__).with_name('make-opt-runtime.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def artifact(root: Path) -> Path:
    (root / 'runtime' / 'share').mkdir(parents=True)
    records = []
    for name, data in (('maxima.wasm', b'0123456789'), ('share/x.mac', b'abc')):
        (root / 'runtime' / name).write_bytes(data)
        records.append({'path': name, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()})
    (root / 'manifest.json').write_text(json.dumps({'runtimeAssets': records, 'other': 1}))
    return root


class MakeOptRuntime(unittest.TestCase):
    def test_the_replaced_file_and_its_manifest_record_change_and_the_rest_is_linked(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source = artifact(base / 'a')
            (base / 'new.wasm').write_bytes(b'012')
            changed = module.build(source, base / 'o', {'maxima.wasm': base / 'new.wasm'})
            self.assertEqual(changed, {'maxima.wasm': (10, 3)})
            manifest = json.loads((base / 'o' / 'manifest.json').read_text())
            records = {record['path']: record for record in manifest['runtimeAssets']}
            self.assertEqual(records['maxima.wasm'], {'path': 'maxima.wasm', 'bytes': 3, 'sha256': hashlib.sha256(b'012').hexdigest()})
            self.assertEqual(records['share/x.mac']['bytes'], 3)
            self.assertEqual(manifest['other'], 1)
            self.assertEqual((base / 'o' / 'runtime' / 'maxima.wasm').read_bytes(), b'012')
            self.assertTrue((base / 'o' / 'runtime' / 'share' / 'x.mac').is_symlink())
            self.assertEqual((source / 'runtime' / 'maxima.wasm').read_bytes(), b'0123456789', 'the original is untouched')

    def test_a_name_that_is_not_a_runtime_asset_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source = artifact(base / 'a')
            (base / 'n').write_bytes(b'x')
            with self.assertRaises(AssertionError):
                module.build(source, base / 'o', {'libecl.so': base / 'n'})


if __name__ == '__main__':
    unittest.main()
