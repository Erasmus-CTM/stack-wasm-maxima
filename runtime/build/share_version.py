# SPDX-License-Identifier: AGPL-3.0-or-later
"""Retarget the deployed share directory name onto the owned Maxima version.

Mirror of retargetShare in inventory.mjs; test-share-version.py keeps both in step.
The Oct 2026 inventories name the deployed build's share directory. An owned
build names it after its own pinned Maxima version.
"""
import json
import re
from pathlib import Path

DEPLOYED_SHARE_VERSION = 'branch_5_49_base_90_g813903d33'
ROOT = Path(__file__).resolve().parents[2]


def pinned_maxima_version(repository=ROOT):
    pins = json.loads((Path(repository) / 'runtime/build/pins.json').read_text())
    return next(pin['version'] for pin in pins['sources'] if pin['name'] == 'maxima')


def retarget_share(path, version):
    if not version or version == DEPLOYED_SHARE_VERSION:
        return path
    if not re.fullmatch(r'[A-Za-z0-9._]+', version):
        raise ValueError('Unsafe Maxima version: ' + version)
    return path.replace('/' + DEPLOYED_SHARE_VERSION + '/', '/' + version + '/')
