#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A copy of an owned runtime artifact in which some files are replaced, with the manifest's sizes and sha256 updated.

usage: make-opt-runtime.py ARTIFACT_DIR OUT_DIR NAME=REPLACEMENT [NAME=REPLACEMENT ...]
NAME is a path from manifest runtimeAssets (maxima.wasm); REPLACEMENT the file that takes its place. Every other file is a symbolic
link to the original. The study uses it to run wasm-opt -Oz'd binaries through the same harness as the shipped ones."""
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path


def build(artifact: Path, out: Path, replacements: dict) -> dict:
    manifest = json.loads((artifact / 'manifest.json').read_text())
    known = {record['path'] for record in manifest['runtimeAssets']}
    unknown = sorted(set(replacements) - known)
    assert not unknown, f'not runtime assets: {unknown}'
    if out.exists():
        shutil.rmtree(out)
    changed = {}
    for record in manifest['runtimeAssets']:
        target = out / 'runtime' / record['path']
        target.parent.mkdir(parents=True, exist_ok=True)
        if record['path'] in replacements:
            data = Path(replacements[record['path']]).read_bytes()
            target.write_bytes(data)
            changed[record['path']] = (record['bytes'], len(data))
            record['bytes'] = len(data)
            record['sha256'] = hashlib.sha256(data).hexdigest()
        else:
            os.symlink((artifact / 'runtime' / record['path']).resolve(), target)
    (out / 'manifest.json').write_text(json.dumps(manifest))
    return changed


if __name__ == '__main__':
    artifact, out, *pairs = sys.argv[1:]
    print(build(Path(artifact), Path(out), dict(pair.split('=', 1) for pair in pairs)))
