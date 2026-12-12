#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Revalidate a packaged artifact's source evidence against the current recipe checkout."""
import argparse
from pathlib import Path
from source_state import verify_packaged

parser = argparse.ArgumentParser()
parser.add_argument('artifact', type=Path)
args = parser.parse_args()
verify_packaged(args.artifact.resolve(), Path(__file__).resolve().parents[2])
print('Packaged source evidence, original archives and native-host evidence verified')
