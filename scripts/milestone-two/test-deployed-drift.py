#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
import hashlib
import importlib.util
import os
import unittest
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location('prepare_runtime', Path(__file__).with_name('prepare-runtime.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

BODY = b'redeployed bytes'
PINNED = {'sha256': 'a' * 64, 'fileBytes': 7}
URL = module.BASE + 'share_files.js'


class DeployedDrift(unittest.TestCase):
    def check(self, env, owned=False, body=BODY, expected=PINNED):
        drift = []
        with mock.patch.dict(os.environ):
            os.environ.pop('CTM_DEPLOYED_DRIFT', None)
            os.environ.update(env)
            digest = module.check_pinned(URL, body, expected, owned, drift)
        return digest, drift

    def test_matching_file_is_accepted_in_every_mode(self):
        good = {'sha256': hashlib.sha256(BODY).hexdigest(), 'fileBytes': len(BODY)}
        for env in ({}, {'CTM_DEPLOYED_DRIFT': 'informational'}):
            self.assertEqual(self.check(env, expected=good)[1], [])

    def test_mismatch_is_fatal_by_default_and_for_owned_runtimes(self):
        with self.assertRaisesRegex(ValueError, 'Pinned runtime hash mismatch'):
            self.check({})
        with self.assertRaisesRegex(ValueError, 'Pinned runtime hash mismatch'):
            self.check({'CTM_DEPLOYED_DRIFT': 'informational'}, owned=True)

    def test_informational_mismatch_is_recorded_with_the_observed_hash(self):
        digest, drift = self.check({'CTM_DEPLOYED_DRIFT': 'informational'})
        self.assertEqual(digest, hashlib.sha256(BODY).hexdigest())
        self.assertEqual(drift[0]['pinnedSha256'], 'a' * 64)
        self.assertEqual(drift[0]['observedBytes'], len(BODY))


if __name__ == '__main__':
    unittest.main()
