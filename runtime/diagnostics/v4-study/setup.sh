#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# usage: setup.sh <ctm-stack checkout> <work dir>
# Puts ctm-stack's unchanged native session files and this folder's loader and scripts side by side.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
native="$1/_extensions/ctm-stack/native"
mkdir -p "$2"
for f in direct-runtime.js node-session.mjs node-worker.mjs startup.mjs units-maximalocal.mac classified-errcatch.lisp; do cp "$native/$f" "$2/$f"; done
for f in node-runtime.mjs session.mjs probe.mjs replay-gc.mjs replay-programs.mjs compare-programs.mjs compare-probes.mjs mark-stack-probe.mjs; do cp "$here/$f" "$2/$f"; done
