#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Record the native host ECL right after it is built and before it is used."""
import json
from pathlib import Path
from source_state import record_host

ROOT = Path(__file__).resolve().parents[2]
print(json.dumps(record_host(ROOT, ROOT / '.cache/runtime-build')))
