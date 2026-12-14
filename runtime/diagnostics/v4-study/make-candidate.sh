#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Package an accepted build artifact the way runtime-release.yml does, without publishing anything.
# usage: make-candidate.sh ARTIFACT_DIR(.cache/runtime-build/artifact) VALIDATION_ACCEPTANCE_JSON TAG OUT_DIR
# Needs the repository root as the working directory (runtime/build/release-sidecars.mjs) and GITHUB_SHA, GITHUB_SERVER_URL,
# GITHUB_REPOSITORY, GITHUB_RUN_ID, PROFILE in the environment.
set -euo pipefail
art=$(cd "$1" && pwd); acceptance=$2; tag=$3; out=$4
mkdir -p "$out" side
node runtime/build/release-sidecars.mjs build "$art" side
node runtime/build/release-sidecars.mjs verify "$art" side
base="maxima-$tag"
tar -C side --sort=name --owner=0 --group=0 --numeric-owner --mtime='2000-01-01 00:00Z' -cf "$out/$base-compressed.tar" runtime
tar -C "$art" --sort=name --owner=0 --group=0 --numeric-owner --mtime='2000-01-01 00:00Z' -czf "$out/$base.tar.gz" \
  runtime manifest.json artifact-manifest.json BUILD-NOTICES.md SITE-NOTICES-context.md LICENSES sizes.md
tar -C "$art" --sort=name --owner=0 --group=0 --numeric-owner --mtime='2000-01-01 00:00Z' -czf "$out/$base-sources.tar.gz" \
  sources recipe build-recipes source-manifest.json logs
if [ -f "$acceptance" ]; then
  cp "$acceptance" "$out/$base-acceptance.json"
else
  # A study of a build whose acceptance did not finish: say so in the file instead of leaving it out.
  printf '{"passed":false,"note":"study candidate; no acceptance record was produced by the build"}\n' > "$out/$base-acceptance.json"
fi
ART="$art" OUT="$out" TAG="$tag" python3 - <<'PY'
import hashlib, json, os
from pathlib import Path
tag, art, out = os.environ['TAG'], Path(os.environ['ART']), Path(os.environ['OUT'])
files = sorted(p for p in out.iterdir() if p.is_file())
manifest_bytes = (art / 'manifest.json').read_bytes()
manifest = json.loads(manifest_bytes)
side = json.loads(Path('side/sidecars.json').read_text())
record = {'schema': 1, 'tag': tag, 'commit': os.environ['GITHUB_SHA'], 'compilerProfile': os.environ['PROFILE'],
          'runtimeManifestSha256': hashlib.sha256(manifest_bytes).hexdigest(), 'sourcePins': manifest['sourcePins'],
          'files': {p.name: {'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'bytes': p.stat().st_size} for p in files},
          'runtimeFiles': side['files'], 'compression': side['codec'],
          'buildRun': f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}"}
(out / f'maxima-{tag}.json').write_text(json.dumps(record, indent=2) + '\n')
PY
ls -la "$out"
