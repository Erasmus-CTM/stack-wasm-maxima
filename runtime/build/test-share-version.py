#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The deployed inventories name the deployed share directory; an owned build names its own."""
import importlib.util
import json
import subprocess
import unittest
from pathlib import Path

from package import records
from share_version import DEPLOYED_SHARE_VERSION, pinned_maxima_version, retarget_share

ROOT = Path(__file__).resolve().parents[2]


class ShareVersion(unittest.TestCase):
    def test_retargets_only_the_share_directory_component(self):
        moved = retarget_share('share/maxima/' + DEPLOYED_SHARE_VERSION + '/share/a.mac', '5.50.0_1_gabc')
        self.assertEqual(moved, 'share/maxima/5.50.0_1_gabc/share/a.mac')
        self.assertEqual(retarget_share('libecl.so', '5.50.0_1_gabc'), 'libecl.so')
        self.assertEqual(retarget_share('share/maxima/other/a', '5.50.0_1_gabc'), 'share/maxima/other/a')
        # Only the whole directory component is the deployed name, never a part of another name.
        for kept in ('share/maxima/x' + DEPLOYED_SHARE_VERSION + '/a', 'share/' + DEPLOYED_SHARE_VERSION + '.mac',
                     'share/maxima/' + DEPLOYED_SHARE_VERSION + 'x/a'):
            self.assertEqual(retarget_share(kept, '5.50.0_1_gabc'), kept)
        self.assertEqual(retarget_share('share/maxima/' + DEPLOYED_SHARE_VERSION + '/a', DEPLOYED_SHARE_VERSION),
                         'share/maxima/' + DEPLOYED_SHARE_VERSION + '/a')

    def test_rejects_a_version_that_could_escape_the_directory(self):
        for bad in ('../x', 'a/b', 'a b', 'a\\b'):
            with self.assertRaises(ValueError):
                retarget_share('share/maxima/' + DEPLOYED_SHARE_VERSION + '/a', bad)

    def test_package_closure_uses_the_pinned_maxima_version(self):
        version = pinned_maxima_version(ROOT)
        self.assertNotEqual(version, DEPLOYED_SHARE_VERSION)
        paths = set(records())
        self.assertTrue(any(p.startswith('share/maxima/' + version + '/') for p in paths))
        self.assertFalse(any(DEPLOYED_SHARE_VERSION in p for p in paths))
        deployed = set(records(DEPLOYED_SHARE_VERSION))
        self.assertEqual(len(deployed), len(paths))
        self.assertEqual({retarget_share(p, version) for p in deployed}, paths)

    def test_python_and_node_agree_on_the_closure(self):
        script = ("import {expectedRuntimePaths} from './runtime/build/inventory.mjs';"
                  "console.log(JSON.stringify([...await expectedRuntimePaths('.')].sort()))")
        out = subprocess.check_output(['node', '--input-type=module', '-e', script], cwd=ROOT, text=True)
        config = json.loads((ROOT / 'runtime/build/configuration.json').read_text())
        self.assertEqual(json.loads(out), sorted(set(records()) - set(config['omittedRuntimePaths'])))


if __name__ == '__main__':
    unittest.main()
