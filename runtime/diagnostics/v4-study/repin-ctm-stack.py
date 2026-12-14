#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Re-pin a ctm-stack checkout from runtime-v3 to a runtime release folder, in a scratch checkout.

usage: repin-ctm-stack.py CTM_STACK_CHECKOUT RELEASE_FOLDER OLD_TAG NEW_TAG

RELEASE_FOLDER holds maxima-<NEW_TAG>.json (the release record). The edits are the ones runtime/CONSUMER-REPIN-v4.md lists for the
extension: the tag literals of the staging script, the loaders and the page backend, and native/release.json. A file
that no longer names the old tag is an error, so a changed consumer cannot be re-pinned silently, and then no file is
changed. Nothing is committed.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

LITERAL_FILES = [
    '_extensions/ctm-stack/stage-native.py',
    '_extensions/ctm-stack/ctm_stack_native.py',
    '_extensions/ctm-stack/ctm-stack.lua',
    '_extensions/ctm-stack/backends/maxima.js',
    '_extensions/ctm-stack/native/node-runtime.mjs',
    '_extensions/ctm-stack/native/browser-package.js',
    '_extensions/ctm-stack/native/browser-worker.js',
]


def repin(checkout: Path, release: Path, old: str, new: str) -> dict:
    """Check every file first and write only when all of them can be re-pinned."""
    for tag in (old, new):
        assert re.fullmatch(r'runtime-v[0-9]+', tag), tag
    record = release / f'maxima-{new}.json'
    assert record.is_file(), 'Missing release record ' + str(record)
    counts, texts = {}, {}
    for name in LITERAL_FILES:
        text = (checkout / name).read_text(encoding='utf-8')
        found = text.count(old)
        assert found, name + ' no longer names ' + old + ': the consumer changed, review it'
        # Sentence-initial "Runtime-v3" (the source offer in stage-native.py) is the same tag.
        found += text.count(old.capitalize())
        texts[name] = text.replace(old, new).replace(old.capitalize(), new.capitalize())
        counts[name] = found
    pin_path = checkout / '_extensions/ctm-stack/native/release.json'
    pin = json.loads(pin_path.read_text(encoding='utf-8'))
    assert pin['tag'] == old and pin['record'] == f'maxima-{old}.json', pin
    pin.update(tag=new, record=record.name, recordSha256=hashlib.sha256(record.read_bytes()).hexdigest())
    for name, text in texts.items():
        (checkout / name).write_text(text, encoding='utf-8')
    pin_path.write_text(json.dumps(pin, indent=2) + '\n', encoding='utf-8')
    return {'replaced': counts, 'pin': pin}


if __name__ == '__main__':
    checkout, release, old, new = sys.argv[1:5]
    print(json.dumps(repin(Path(checkout), Path(release), old, new), indent=1))
