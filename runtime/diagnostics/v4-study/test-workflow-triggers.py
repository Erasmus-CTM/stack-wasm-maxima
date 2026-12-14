#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The study and verification workflows that start from a committed request file must start only on a study branch.

A request file names builds of one pull request. If its push trigger had no branch filter, merging the pull request to main would
start a study (or a verification, or a site build) of an artifact that no longer matches main. These workflows may therefore run
from a push only on `study/**`; a manual dispatch is the way to start them anywhere else.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REQUEST_DRIVEN = {
    'runtime-v4-study.yml': 'runtime/diagnostics/v4-study/request.json',
    'runtime-v4-ctm.yml': 'runtime/diagnostics/v4-study/ctm-request.json',
    'runtime-release-verify.yml': 'runtime/diagnostics/v4-study/verify-request.json',
    'runtime-candidate-site.yml': 'runtime/diagnostics/v4-study/candidate-request.json',
}


def push_block(text: str) -> str:
    match = re.search(r'^on:\n(.*?)^(?:permissions|env|concurrency|jobs):', text, re.S | re.M)
    assert match, 'no on: block'
    inner = match.group(1)
    push = re.search(r'^  push:\n((?:    .*\n|\n|  #.*\n)*)', inner, re.M)
    assert push, 'no push trigger'
    return push.group(1)


class WorkflowTriggers(unittest.TestCase):
    def test_a_request_file_starts_a_workflow_only_on_a_study_branch(self):
        for name, request in REQUEST_DRIVEN.items():
            block = push_block((ROOT / '.github/workflows' / name).read_text())
            self.assertRegex(block, r"branches:\s*\['study/\*\*'\]", name + ' has no branch filter on its push trigger')
            self.assertIn(request, block, name)
            self.assertEqual(re.findall(r'^      - (.*)$', block.split('paths:')[1], re.M), [request], name + ' starts from more than its request file')

    def test_the_request_files_exist_for_the_workflows_that_read_them(self):
        for request in REQUEST_DRIVEN.values():
            self.assertTrue((ROOT / request).is_file(), request)

    def test_the_filter_check_would_catch_an_unfiltered_trigger(self):
        unfiltered = "name: x\non:\n  push:\n    paths:\n      - a.json\n  workflow_dispatch:\npermissions:\n  contents: read\njobs:\n"
        self.assertNotRegex(push_block(unfiltered), r"branches:\s*\['study/\*\*'\]")


if __name__ == '__main__':
    unittest.main(argv=sys.argv[:1] + ['-v'])
