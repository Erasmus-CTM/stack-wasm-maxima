#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The third-party deployed comparison is informational; the owned one is not."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PREPARE = "import json,pathlib;p=pathlib.Path('test-results/milestone-one');p.mkdir(parents=True,exist_ok=True);(p/'prepared.json').write_text('{}')"
RUN = """
import {writeFileSync,mkdirSync} from 'node:fs';
const owned=Boolean(process.env.CTM_MAXIMA_RUNTIME_SOURCE);
const mode=process.env[owned?'STUB_OWNED':'STUB_DEPLOYED']||'ok';
if(mode==='crash')process.exit(1);
mkdirSync('test-results/milestone-one',{recursive:true});
const drift=!owned&&mode==='drift'?[{path:'/share_files.js',pinnedSha256:'a'.repeat(64),observedSha256:'b'.repeat(64)}]:[];
writeFileSync('test-results/milestone-one/browser-aaaaaaa.json',JSON.stringify({ok:true,deployedDrift:drift,optIn:process.env.CTM_DEPLOYED_DRIFT||null}));
"""
COMPARE = """
import json,os,pathlib,sys
owned=bool(os.environ.get('CTM_MAXIMA_RUNTIME_SOURCE'))
mode=os.environ.get('STUB_OWNED' if owned else 'STUB_DEPLOYED','ok')
root=pathlib.Path(os.environ['MILESTONE_ONE_REPORT_ROOT']);root.mkdir(parents=True,exist_ok=True)
status='failed' if mode=='differ' else 'passed'
(root/'latest.json').write_text(json.dumps({'status':status}))
sys.exit(0 if status=='passed' else 1)
"""


class DeployedComparison(unittest.TestCase):
    def run_script(self, **env):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / 'runtime/build').mkdir(parents=True)
            (tmp / 'scripts/milestone-one').mkdir(parents=True)
            for name in ('validate-probes.sh', 'deployed_comparison.py'):
                shutil.copy(ROOT / 'runtime/build' / name, tmp / 'runtime/build' / name)
            (tmp / 'scripts/milestone-one/prepare.py').write_text(PREPARE)
            (tmp / 'scripts/milestone-one/run.mjs').write_text(RUN)
            (tmp / 'scripts/milestone-one/compare.py').write_text(COMPARE)
            (tmp / 'package.json').write_text('{"type":"module"}')
            result = subprocess.run(['bash', str(tmp / 'runtime/build/validate-probes.sh')], cwd=tmp, text=True,
                                    capture_output=True, env={**os.environ, 'CTM_DEPLOYED_DRIFT': '', **env})
            validation = tmp / '.cache/runtime-build/validation'
            status = validation / 'm1-deployed/deployed-status.json'
            record = json.loads(status.read_text()) if status.is_file() else None
            owned = validation / 'm1-owned/comparison.json'
            self.opt_in = {name: json.loads(path.read_text())['optIn'] for name in ('deployed', 'owned')
                           if (path := validation / f'm1-{name}/browser-aaaaaaa.json').is_file()}
            return result, record, owned.is_file()

    def test_all_good(self):
        result, record, owned = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(record['comparisonStatus'], 'passed')
        self.assertEqual(record['problems'], [])
        self.assertTrue(owned)

    def test_drift_is_recorded_and_does_not_fail(self):
        result, record, owned = self.run_script(STUB_DEPLOYED='drift')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([row['path'] for row in record['driftedFiles']], ['/share_files.js'])
        self.assertIn('::warning title=Deployed runtime comparison::/share_files.js drifted', result.stdout)
        self.assertTrue(owned)

    def test_deployed_crash_and_differences_do_not_fail(self):
        for mode in ('crash', 'differ'):
            with self.subTest(mode=mode):
                result, record, owned = self.run_script(STUB_DEPLOYED=mode)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(record['informational'] and record['problems'])
                self.assertIn('::warning title=Deployed runtime comparison::', result.stdout)
                self.assertTrue(owned, 'the owned candidate still runs after a deployed problem')

    def test_owned_candidate_stays_strict(self):
        for mode in ('crash', 'differ'):
            with self.subTest(mode=mode):
                result, record, owned = self.run_script(STUB_OWNED=mode)
                self.assertNotEqual(result.returncode, 0)

    def test_only_the_deployed_run_gets_the_opt_in(self):
        result, record, owned = self.run_script(CTM_DEPLOYED_DRIFT='informational')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.opt_in, {'deployed': 'informational', 'owned': None})


if __name__ == '__main__':
    unittest.main()
