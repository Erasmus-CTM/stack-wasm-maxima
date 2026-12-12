# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pinned Maxima and ECL sources: every tracked input byte is the original byte.

The build modifies no Maxima or ECL source. This module proves it: it records
every tracked file of both pinned trees before the build and checks the same
coverage again afterwards, roots the "before" rows in the hash-pinned original
archives, and identifies the native host ECL that was built and used for
cross-compilation so that it can be shown to be unchanged.
"""
import hashlib
import json
import os
import re
import subprocess
import tarfile
from pathlib import Path

HOST = 'sources/maxima/wasm/ecl-host/bin/ecl'
CRITICAL = {'wasm/Makefile', 'wasm/build.lisp', 'src/maxima.asd'}
SUFFIXES = {'.lisp', '.lsp', '.mac', '.asd', '.c', '.h', '.d'}
SCOPE = ('Before: every tracked Maxima/ECL input byte is original. After: tracked .lisp/.lsp/.mac/.asd/.c/.h/.d '
         'files and the three Maxima build inputs are still original. Generated configuration/build support is '
         'excluded from the after claim; the build modifies no source.')


def digest(body):
    return hashlib.sha256(body).hexdigest()


def record(body):
    return {'bytes': len(body), 'sha256': digest(body)}


def blob(body):
    return hashlib.sha1(b'blob ' + str(len(body)).encode() + b'\0' + body).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def checked_after(name, path):
    return Path(path).suffix in SUFFIXES or (name == 'maxima' and path in CRITICAL)


def archive_rows(archive, pin):
    """Root every original row in an independently hash-pinned full archive."""
    assert digest(archive.read_bytes()) == pin['archive']['sha256']
    result = {}
    with tarfile.open(archive) as tar:
        for member in tar:
            if member.isdir():
                continue
            prefix = pin['archive']['prefix']
            assert member.name.startswith(prefix)
            path = member.name[len(prefix):]
            assert path and path not in result
            assert member.isfile() or member.issym(), 'Unexpected original archive member type'
            body = member.linkname.encode() if member.issym() else tar.extractfile(member).read()
            result[path] = {'path': path, 'gitBlob': blob(body), **record(body)}
    return result


def validate_transition(before, after):
    """Require complete existing after coverage with every row unchanged."""
    assert before['schema'] == after['schema'] == 1
    assert before['passed'] is True and after['passed'] is True
    assert before['phase'] == 'before' and after['phase'] == 'after'
    assert before['upstreamUnmodified'] is True and after['upstreamUnmodified'] is True
    assert before['overlays'] == [] and after['overlays'] == []
    old_sources = {s['name']: s for s in before['sources']}
    new_sources = {s['name']: s for s in after['sources']}
    assert len(old_sources) == len(before['sources']) == 2
    assert len(new_sources) == len(after['sources']) == 2
    assert old_sources.keys() == new_sources.keys() == {'ecl', 'maxima'}
    for name, old in old_sources.items():
        new = new_sources[name]
        assert new['revision'] == old['revision']
        assert len({r['path'] for r in old['files']}) == len(old['files']), 'Duplicate original source rows'
        expected = {r['path']: r for r in old['files'] if checked_after(name, r['path'])}
        actual = {r['path']: r for r in new['files']}
        assert len(expected) > 0 and len(actual) == len(new['files'])
        assert actual.keys() == expected.keys(), 'After report lost checked source paths'
        for path, row in actual.items():
            assert row == expected[path], name + '/' + path


def host_identity(work):
    """The native host ECL: an x86-64 ELF executable and every file installed beside it."""
    body = (work / HOST).read_bytes()
    # ELFCLASS64, little-endian, EM_X86_64.
    assert body[:6] == b'\x7fELF\x02\x01' and body[18:20] == b'\x3e\x00', 'The native host ECL must be an x86-64 ELF executable'
    logged = (work / 'logs/host-ecl.sha256').read_text().splitlines()
    assert len(logged) == 1 and logged[0].split()[0] == digest(body)
    install = (work / HOST).parent.parent
    files = []
    for path in sorted(install.rglob('*')):
        if path.is_symlink():
            files.append({'path': path.relative_to(install).as_posix(), 'kind': 'symlink',
                          **record(os.fsencode(os.readlink(path)))})
        elif path.is_file():
            files.append({'path': path.relative_to(install).as_posix(), 'kind': 'file',
                          **record(path.read_bytes())})
    return {'path': HOST, **record(body), 'format': 'ELF64-x86-64', 'installationFiles': files}


def record_host(repository, work):
    """Record the freshly built native host before any target build uses it."""
    from recipe_inputs import committed_recipe
    revision, _ = committed_recipe(repository)
    output = work / 'logs/native-host.json'
    assert not output.exists(), 'The native host must be recorded once, in a fresh build'
    before = work / 'logs/source-state-before.json'
    proof = {'schema': 1, 'recipeRevision': revision, 'nativeHost': host_identity(work),
             'beforeSha256': digest(before.read_bytes())}
    output.write_text(json.dumps(proof, indent=2) + '\n')
    return proof


def verify(repository, work, phase):
    assert phase in ('before', 'after')
    pins = json.loads((repository / 'runtime/build/pins.json').read_bytes())
    observed = []
    for pin in pins['sources']:
        if pin['name'] not in ('maxima', 'ecl'):
            continue
        source = work / 'sources' / pin['name']
        revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=source, text=True).strip()
        assert revision == pin['commit']
        tree = subprocess.check_output(['git', 'ls-tree', '-r', '-z', 'HEAD'], cwd=source)
        checked = []
        for entry in tree.split(b'\0'):
            if not entry:
                continue
            metadata, raw_path = entry.split(b'\t', 1)
            mode, kind, upstream_blob = metadata.decode().split()
            assert kind == 'blob', 'Unexpected submodule source input'
            path = raw_path.decode()
            if phase != 'before' and not checked_after(pin['name'], path):
                continue
            file = source / path
            if mode != '120000':
                assert not file.is_symlink(), 'Tracked regular source replaced by symlink'
            body = os.fsencode(os.readlink(file)) if mode == '120000' else file.read_bytes()
            row = {'path': path, 'gitBlob': blob(body), **record(body)}
            assert row['gitBlob'] == upstream_blob, pin['name'] + '/' + path
            if pin['name'] == 'maxima' and path in CRITICAL:
                target = work / 'build-recipes/maxima' / path
                if phase == 'before':
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(body)
                assert target.read_bytes() == body
            checked.append(row)
        assert checked
        observed.append({'name': pin['name'], 'revision': revision, 'files': checked})
    report = {'schema': 1, 'phase': phase, 'passed': True, 'sources': observed,
              'upstreamUnmodified': True, 'overlays': [], 'scope': SCOPE}
    if phase == 'after':
        before = json.loads((work / 'logs/source-state-before.json').read_bytes())
        validate_transition(before, report)
    output = work / 'logs' / ('source-state-' + phase + '.json')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + '\n')
    return report


def integrity(repository, root, packaged=False):
    """Recheck the recorded source states, the original archives and the native host."""
    before = read(root / 'logs/source-state-before.json')
    after = read(root / 'logs/source-state-after.json')
    assert after['phase'] == 'after'
    validate_transition(before, after)
    pins = read(repository / 'runtime/build/pins.json')
    assert {s['name']: s['revision'] for s in before['sources']} == {
        p['name']: p['commit'] for p in pins['sources'] if p['name'] in ('maxima', 'ecl')}
    archive_root = root / ('sources' if packaged else 'source-archives')
    originals = []
    for pin in pins['sources']:
        if pin['name'] not in ('ecl', 'maxima'):
            continue
        archive = archive_root / (pin['name'] + '.tar')
        rows = archive_rows(archive, pin)
        source = next(s for s in before['sources'] if s['name'] == pin['name'])
        assert {r['path']: r for r in source['files']} == rows, 'Original source report differs from pinned ' + pin['name'] + ' archive'
        originals.append({'path': 'sources/' + archive.name, 'sha256': pin['archive']['sha256']})
    ecl = next(p for p in pins['sources'] if p['name'] == 'ecl')
    with tarfile.open(archive_root / 'ecl.tar') as tar:
        licence = tar.extractfile(ecl['archive']['prefix'] + 'LICENSE').read()
    if packaged:
        assert (root / 'LICENSES/upstream/ecl/LICENSE').read_bytes() == licence
    else:
        assert (root / 'sources/ecl/LICENSE').read_bytes() == licence
    proof_path = root / 'logs/native-host.json'
    proof = read(proof_path)
    assert proof['schema'] == 1
    assert proof['beforeSha256'] == digest((root / 'logs/source-state-before.json').read_bytes())
    assert proof['nativeHost']['path'] == HOST and proof['nativeHost']['format'] == 'ELF64-x86-64'
    assert proof['nativeHost']['sha256'] == (root / 'logs/host-ecl.sha256').read_text().split()[0]
    if not packaged:
        assert proof['nativeHost'] == host_identity(root)
    return {'schema': 1, 'allVerifiedFilesUnmodified': True, 'scope': after['scope'], 'overlays': [],
            'beforeSha256': proof['beforeSha256'],
            'afterSha256': digest((root / 'logs/source-state-after.json').read_bytes()),
            'nativeHostSha256': digest(proof_path.read_bytes()),
            'originalArchives': originals}


def verify_manifest_identity(manifest, repository):
    """Preparation gate; archive/report replay remains mandatory for acceptance."""
    integrity_value = manifest.get('sourceIntegrity')
    assert isinstance(integrity_value, dict)
    assert integrity_value.get('schema') == 1 and integrity_value.get('allVerifiedFilesUnmodified') is True
    assert integrity_value.get('overlays') == []
    pins = read(repository / 'runtime/build/pins.json')
    assert integrity_value.get('originalArchives') == [
        {'path': 'sources/' + pin['name'] + '.tar', 'sha256': pin['archive']['sha256']}
        for pin in pins['sources'] if pin['name'] in ('maxima', 'ecl')]
    for key in ('beforeSha256', 'afterSha256', 'nativeHostSha256'):
        assert isinstance(integrity_value.get(key), str) and re.fullmatch('[0-9a-f]{64}', integrity_value[key])


def verify_packaged(artifact, repository):
    manifest = read(artifact / 'manifest.json')
    verify_manifest_identity(manifest, repository)
    expected = integrity(repository, artifact, packaged=True)
    assert manifest['sourceIntegrity'] == expected
    assert read(artifact / 'source-manifest.json')['sourceIntegrity'] == expected
    critical = [r for s in read(artifact / 'logs/source-state-after.json')['sources']
                if s['name'] == 'maxima' for r in s['files'] if r['path'] in CRITICAL]
    assert len(critical) == 3
    recipe = manifest['upstreamRecipe']
    assert recipe['verifiedInputs'] == critical and recipe['verifiedFilesUnmodified'] is True
    assert recipe['patches'] == [] and recipe['scope'].startswith('Only the three pinned Maxima build inputs:')
    assert recipe['path'] == 'wasm/Makefile'
    for row in critical:
        body = (artifact / 'build-recipes/maxima' / row['path']).read_bytes()
        assert row == {'path': row['path'], 'gitBlob': blob(body), **record(body)}
    assert recipe['sha256'] == digest((artifact / 'build-recipes/maxima/wasm/Makefile').read_bytes())
    assert read(artifact / 'source-manifest.json')['upstreamRecipe'] == recipe
    proof = read(artifact / 'logs/native-host.json')
    assert proof['recipeRevision'] == manifest['recipe']['revision']
    recipe_rows = {r['path']: r for r in manifest['recipe']['files']}
    for path in ('runtime/build/source_state.py', 'runtime/build/record-native-host.py', 'runtime/build/build.sh'):
        current = (repository / path).read_bytes()
        assert recipe_rows[path] == {'path': path, **record(current)}
        assert (artifact / 'recipe' / path).read_bytes() == current
    return expected
