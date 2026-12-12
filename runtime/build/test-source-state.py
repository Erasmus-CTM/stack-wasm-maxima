#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Synthetic provenance failure tests; these do not establish collector correctness.

The runtime build modifies no Maxima or ECL source. These tests exercise the
evidence that says so: every tracked input byte, the hash-pinned original
archives, the native host ECL, and the packaged and released copies of them.
"""
import copy
import gzip
import hashlib
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import tarfile
import textwrap
import unittest
from unittest.mock import patch
import source_state as state
from source_state import verify
from recipe_inputs import committed_recipe, recipe_records

ROOT = Path(__file__).resolve().parents[2]
ECL_SOURCE_FILE = 'src/c/collector.d'


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + '\n')


def write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)


def git(root, *args):
    return subprocess.check_output(['git', *args], cwd=root, stderr=subprocess.PIPE).decode().strip()


def commit(root):
    git(root, 'add', '.')
    git(root, '-c', 'user.name=Source fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'synthetic fixture')
    return git(root, 'rev-parse', 'HEAD')




def elf(machine, bits=2):
    """Minimal ELF header for a synthetic provenance fixture, never executed."""
    return b'\x7fELF' + bytes([bits, 1]) + b'\0' * 12 + machine + b'synthetic-native-host'


class SourceEvidence(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='ctm-source-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'recipe'
        self.work = Path(self.temp.name) / 'build'
        self.root.mkdir()
        git(self.root, 'init', '-q')
        pins = {'sources': []}
        for name, files in {
            'ecl': {ECL_SOURCE_FILE: b'/* Synthetic source; not ECL. */\nGC_push_all(start, end);\n',
                    'src/c/other.c': b'unchanged_other_root();\n',
                    'LICENSE': b'Synthetic fixture licence.\n', 'configure': b'generated support\n'},
            'maxima': {'wasm/Makefile': b'original recipe\n', 'wasm/build.lisp': b'(original-builder)\n',
                       'src/maxima.asd': b'(original-asdf)\n', 'src/math.lisp': b'(original-math)\n'}
        }.items():
            source = self.work / 'sources' / name
            source.mkdir(parents=True)
            git(source, 'init', '-q')
            for path, content in files.items():
                write(source / path, content)
            revision = commit(source)
            archive = self.work / 'source-archives' / (name + '.tar')
            archive.parent.mkdir(exist_ok=True)
            git(source, 'archive', '--format=tar', '--prefix=' + name + '/', '--output=' + str(archive), 'HEAD')
            pins['sources'].append({'name': name, 'commit': revision,
                                    'archive': {'format': 'git-archive-tar', 'prefix': name + '/', 'sha256': state.digest(archive.read_bytes())}})
        self.addCleanup(patch.stopall)
        patch.dict(os.environ).start()
        os.environ.pop('GITHUB_SHA', None)
        save(self.root / 'runtime/build/pins.json', pins)
        save(self.root / 'runtime/build/configuration.json', {'plotting': False})
        save(self.root / 'runtime/build/recipe-inputs.json', {'schema': 1, 'directories': ['runtime/build'], 'files': []})
        write(self.root / '.gitignore', b'__pycache__/\n')
        for path in ['runtime/build/source_state.py', 'runtime/build/record-native-host.py', 'runtime/build/build.sh']:
            write(self.root / path, (ROOT / path).read_bytes())
        self.revision = commit(self.root)
        self.before = verify(self.root, self.work, 'before')
        self.host = elf(b'\x3e\x00')
        write(self.work / state.HOST, self.host)
        write((self.work / state.HOST).parent.parent / 'lib/libecl.so', b'synthetic native ECL library')
        write(self.work / 'logs/host-ecl.sha256', (state.digest(self.host) + '  ' + str(self.work / state.HOST) + '\n').encode())

    def record_and_verify(self):
        proof = state.record_host(self.root, self.work)
        after = verify(self.root, self.work, 'after')
        return proof, after, state.integrity(self.root, self.work)

    def package_fixture(self):
        proof, after, integrity = self.record_and_verify()
        artifact = Path(self.temp.name) / 'artifact'
        for source, target in [('logs', 'logs'), ('source-archives', 'sources'), ('build-recipes', 'build-recipes')]:
            shutil.copytree(self.work / source, artifact / target)
        licence = (self.work / 'sources/ecl/LICENSE').read_bytes()
        write(artifact / 'LICENSES/upstream/ecl/LICENSE', licence)
        critical = [r for s in after['sources'] if s['name'] == 'maxima' for r in s['files'] if r['path'] in state.CRITICAL]
        recipe = {'revision': self.revision, 'files': recipe_records(self.root)}
        for row in recipe['files']:
            write(artifact / 'recipe' / row['path'], (self.root / row['path']).read_bytes())
        manifest = {'recipe': recipe, 'sourceIntegrity': integrity,
                    'upstreamRecipe': {'path': 'wasm/Makefile', 'sha256': state.digest((self.work / 'build-recipes/maxima/wasm/Makefile').read_bytes()),
                                       'verifiedInputs': critical, 'verifiedFilesUnmodified': True, 'patches': [],
                                       'scope': 'Only the three pinned Maxima build inputs: synthetic fixture'}}
        save(artifact / 'manifest.json', manifest)
        save(artifact / 'source-manifest.json', manifest)
        state.verify_packaged(artifact, self.root)
        return artifact

    def test_release_rechecks_accepted_bytes_and_packages_complete_source_offer(self):
        # Synthetic source/runtime/compiler fixtures only; no release or real build.
        workflow_path = '.github/workflows/runtime-release.yml'
        workflow = (ROOT / workflow_path).read_text()
        write(self.root / workflow_path, workflow.encode())
        write(self.root / 'runtime/build/compiler-profiles.json',
              (ROOT / 'runtime/build/compiler-profiles.json').read_bytes())
        save(self.root / 'runtime/build/recipe-inputs.json',
             {'schema': 1, 'directories': ['runtime/build'], 'files': [workflow_path]})
        self.revision = commit(self.root)
        artifact = self.package_fixture()
        spec = importlib.util.spec_from_file_location('release_compiler_fixture', ROOT / 'runtime/build/test-compiler-evidence.py')
        compiler_fixture = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(compiler_fixture)
        profile = compiler_fixture.profiles()['profiles']['ecl-oz']
        compiler = Path(self.temp.name) / 'compiler'
        compiler.mkdir()
        compiler_fixture.packaged(compiler, profile)
        shutil.copytree(compiler / 'logs', artifact / 'logs', dirs_exist_ok=True)
        binary = b'Synthetic Wasm fixture; never executed.'
        write(artifact / 'runtime/libecl.so', binary)
        for name in ('BUILD-NOTICES.md', 'SITE-NOTICES-context.md', 'sizes.md'):
            write(artifact / name, b'Synthetic fixture notice.\n')
        manifest = state.read(artifact / 'manifest.json')
        manifest.update(schema=1, compilerProfile=profile,
                        sourcePins=state.read(self.root / 'runtime/build/pins.json'), toolchain={},
                        configuration=state.read(self.root / 'runtime/build/configuration.json'), startupAdapter={})
        save(artifact / 'source-manifest.json', manifest)
        manifest['runtimeAssets'] = [{'path': 'libecl.so', **state.record(binary)}]
        save(artifact / 'manifest.json', manifest)
        target = self.root / 'accepted/.cache/runtime-build'
        shutil.copytree(artifact, target / 'artifact')
        artifact = target / 'artifact'
        write(artifact / 'logs/artifact-manifest.json', b'Ordinary nested fixture evidence.\n')
        acceptance_path = target / 'validation/acceptance.json'
        acceptance = {'passed': True, 'compilerProfile': profile, 'configuration': manifest['configuration'],
                      'artifactManifestSha256': state.digest((artifact / 'manifest.json').read_bytes()),
                      'sourceIntegrity': manifest['sourceIntegrity'],
                      'compilerEvidenceSha256': state.digest((artifact / 'logs/compiler-experiment.json').read_bytes())}
        save(acceptance_path, acceptance)

        def inventory():
            save(artifact / 'artifact-manifest.json', {'schema': 1, 'files': [
                {'path': path.relative_to(artifact).as_posix(), **state.record(path.read_bytes())}
                for path in sorted(artifact.rglob('*')) if path.is_file() and path != artifact / 'artifact-manifest.json']})

        def step(name):
            marker = '      - name: ' + name + '\n'
            self.assertEqual(workflow.count(marker), 1)
            block = workflow.split(marker, 1)[1].split('\n      - name:', 1)[0]
            return textwrap.dedent(block.split('        run: |\n', 1)[1])

        shell = step('Require the accepted artifact of this profile and commit')
        code = shell.split("python3 - <<'EOF'\n", 1)[1].split('\nEOF', 1)[0]
        environment = {'GITHUB_SHA': self.revision, 'PROFILE': 'ecl-oz', 'TAG': 'runtime-v1',
                       'GITHUB_SERVER_URL': 'https://example.invalid', 'GITHUB_REPOSITORY': 'fixture/repository',
                       'GITHUB_RUN_ID': '1'}

        def admit():
            with contextlib.chdir(self.root), patch.dict(os.environ, environment), contextlib.redirect_stdout(io.StringIO()):
                exec(compile(code, workflow_path + ':release-admission', 'exec'), {})

        inventory()
        admit()
        delivery = state.read(artifact / 'artifact-manifest.json')
        delivery['files'] = [r for r in delivery['files'] if r['path'] != 'logs/artifact-manifest.json']
        save(artifact / 'artifact-manifest.json', delivery)
        with self.assertRaises(AssertionError): admit()
        inventory()
        # Recompute delivery hashes after tampering: the acceptance-bound runtime
        # manifest and current committed recipe must still reject these mutations.
        for relative, replacement in [
            ('runtime/libecl.so', b'changed executable'),
            ('runtime/extra.fas', b'undeclared executable'),
            ('recipe/' + workflow_path, b'changed preserved release policy'),
            ('source-manifest.json', json.dumps({**state.read(artifact / 'source-manifest.json'), 'configuration': {}}).encode()),
            ('unpackaged-evidence.txt', b'an omitted future archive member'),
            ('source-overlays/ecl/' + ECL_SOURCE_FILE, b'a derived source file that must not exist'),
        ]:
            with self.subTest(recomputed_delivery=relative):
                path = artifact / relative
                original = path.read_bytes() if path.exists() else None
                write(path, replacement)
                inventory()
                with self.assertRaises(AssertionError): admit()
                if original is None: path.unlink()
                else: path.write_bytes(original)
        inventory()
        for field, value in [('passed', False), ('artifactManifestSha256', '0' * 64),
                             ('compilerEvidenceSha256', '0' * 64), ('sourceIntegrity', {}),
                             ('compilerProfile', compiler_fixture.profiles()['profiles']['baseline'])]:
            with self.subTest(acceptance=field):
                save(acceptance_path, {**acceptance, field: value})
                with self.assertRaises(AssertionError): admit()
        save(acceptance_path, acceptance)
        environment['GITHUB_SHA'] = '0' * 40
        with self.assertRaises(AssertionError): admit()
        environment['GITHUB_SHA'] = self.revision
        admit()
        # The sidecar step runs the repository's own scripts against the fixture artifact.
        sidecar_step = step('Compress every runtime file once and verify what a consumer decodes').replace('runtime/build/', str(ROOT / 'runtime/build') + '/')
        subprocess.run(['bash', '-e', '-c', sidecar_step], cwd=self.root, env={**os.environ, **environment}, check=True, stdout=subprocess.PIPE)
        subprocess.run(['bash', '-e', '-c', step('Package the runtime and the source offer')],
                       cwd=self.root, env={**os.environ, **environment}, check=True, stdout=subprocess.PIPE)
        record = json.loads((self.root / 'release/maxima-runtime-v1.json').read_text())
        sidecar_archive = 'maxima-runtime-v1-compressed.tar'
        self.assertIn(sidecar_archive, record['files'])
        manifest = json.loads((artifact / 'manifest.json').read_text())
        self.assertEqual([row['path'] for row in record['runtimeFiles']], sorted(row['path'] for row in manifest['runtimeAssets']))
        with tarfile.open(self.root / 'release' / sidecar_archive) as archive:
            names = {row.name for row in archive.getmembers() if row.isfile()}
            self.assertEqual(names, {row[kind]['path'] for row in record['runtimeFiles'] for kind in ('gzip', 'br')})
            for row in record['runtimeFiles']:
                raw = (artifact / 'runtime' / row['path']).read_bytes()
                self.assertEqual(row['raw'], {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()})
                self.assertEqual(gzip.decompress(archive.extractfile(row['gzip']['path']).read()), raw)
                self.assertEqual(hashlib.sha256(archive.extractfile(row['br']['path']).read()).hexdigest(), row['br']['sha256'])
        self.assertEqual(record['compression']['gzip'], {'level': 9, 'mtime': 0})
        union = set()
        for name in ('maxima-runtime-v1.tar.gz', 'maxima-runtime-v1-sources.tar.gz'):
            with tarfile.open(self.root / 'release' / name) as archive:
                for row in archive.getmembers():
                    if row.isfile():
                        self.assertNotIn(row.name, union)
                        union.add(row.name)
                        self.assertEqual(archive.extractfile(row).read(), (artifact / row.name).read_bytes())
        self.assertEqual(union, {p.relative_to(artifact).as_posix() for p in artifact.rglob('*') if p.is_file()})
        self.assertFalse([name for name in union if name.startswith('source-overlays/')])
        self.assertIn('logs/native-host.json', union)
        self.assertIn('logs/source-state-before.json', union)
        self.assertIn('sources/ecl.tar', union)
        self.assertIn('logs/artifact-manifest.json', union)
        self.assertIn('recipe/' + workflow_path, union)

    def test_native_host_is_recorded_once_and_sources_stay_original(self):
        proof, after, integrity = self.record_and_verify()
        self.assertEqual((self.work / state.HOST).read_bytes(), self.host)
        self.assertEqual(proof['recipeRevision'], self.revision)
        self.assertEqual(proof['nativeHost']['format'], 'ELF64-x86-64')
        self.assertTrue(after['upstreamUnmodified'])
        self.assertEqual(after['overlays'], [])
        self.assertTrue(integrity['allVerifiedFilesUnmodified'])
        self.assertEqual(integrity['overlays'], [])
        with self.assertRaises(AssertionError):
            state.record_host(self.root, self.work)

    def test_any_changed_tracked_source_byte_fails_before_and_after(self):
        self.record_and_verify()
        for path in ['sources/ecl/' + ECL_SOURCE_FILE, 'sources/ecl/src/c/other.c', 'sources/maxima/src/math.lisp',
                     'sources/maxima/wasm/Makefile', 'sources/maxima/wasm/build.lisp', 'sources/maxima/src/maxima.asd']:
            with self.subTest(path=path):
                file = self.work / path
                original = file.read_bytes()
                file.write_bytes(original + b'tampering\n')
                with self.assertRaises(AssertionError):
                    verify(self.root, self.work, 'after')
                with self.assertRaises(AssertionError):
                    verify(self.root, self.work, 'before')
                file.write_bytes(original)
        # The one change the pinned ECL's own collector fix replaces: a root-scanning edit.
        file = self.work / 'sources/ecl' / ECL_SOURCE_FILE
        file.write_bytes(file.read_bytes().replace(b'GC_push_all(', b'GC_push_all_eager('))
        with self.assertRaises(AssertionError):
            verify(self.root, self.work, 'after')

    def test_native_host_must_be_an_unchanged_x86_64_executable(self):
        host = self.work / state.HOST
        host.unlink()
        with self.assertRaises(FileNotFoundError):
            state.record_host(self.root, self.work)
        for body in [elf(b'\x03\x00', bits=1), elf(b'\x03\x00'), elf(b'\x3e\x00', bits=1), b'not-ELF']:
            host.write_bytes(body)
            with self.assertRaises(AssertionError):
                state.record_host(self.root, self.work)
        host.write_bytes(self.host + b'changed')
        with self.assertRaises(AssertionError):
            state.record_host(self.root, self.work)
        self.assertFalse((self.work / 'logs/native-host.json').exists())

    def test_integrity_requires_the_proof_and_an_unchanged_native_host(self):
        with self.assertRaises(FileNotFoundError):
            state.integrity(self.root, self.work)
        self.record_and_verify()
        write(self.work / state.HOST, self.host + b'changed-after')
        with self.assertRaises(AssertionError):
            state.integrity(self.root, self.work)
        write(self.work / state.HOST, self.host)
        write((self.work / state.HOST).parent.parent / 'lib/libecl.so', b'changed native library')
        with self.assertRaises(AssertionError):
            state.integrity(self.root, self.work)

    def test_unrelated_source_changes_and_missing_coverage_fail_after(self):
        _, after, _ = self.record_and_verify()
        for change in ('omitted', 'changed', 'duplicate', 'overlay-listed', 'overlay-row'):
            bad = copy.deepcopy(after)
            rows = next(s['files'] for s in bad['sources'] if s['name'] == 'maxima')
            if change == 'omitted': rows.pop()
            if change == 'changed': rows[0]['sha256'] = '0' * 64
            if change == 'duplicate': rows.append(copy.deepcopy(rows[0]))
            if change == 'overlay-listed': bad['overlays'] = ['ecl-eager-owned-root-ranges']
            if change == 'overlay-row': rows[0]['overlayId'] = 'ecl-eager-owned-root-ranges'
            with self.subTest(change=change):
                with self.assertRaises(AssertionError):
                    state.validate_transition(self.before, bad)
        path = self.work / 'sources/ecl/src/c/other.c'
        path.write_bytes(b'tampering after the build')
        with self.assertRaises(AssertionError):
            verify(self.root, self.work, 'after')

    def test_generated_build_support_is_excluded_from_the_after_claim(self):
        (self.work / 'sources/ecl/configure').write_bytes(b'generated by bootstrap')
        after = verify(self.root, self.work, 'after')
        self.assertTrue(after['upstreamUnmodified'])
        self.assertFalse(any(r['path'] == 'configure' for s in after['sources'] for r in s['files']))

    def test_committed_recipe_rejects_dirty_or_wrong_head_inputs(self):
        self.assertEqual(committed_recipe(self.root)[0], self.revision)
        untracked = self.root / 'runtime/build/untracked-helper.py'
        untracked.write_bytes(b'unrecorded recipe input')
        with self.assertRaises(AssertionError):
            committed_recipe(self.root)
        untracked.unlink()
        path = self.root / 'runtime/build/source_state.py'
        path.write_bytes(path.read_bytes() + b'\n# changed helper\n')
        with self.assertRaises(AssertionError):
            committed_recipe(self.root)
        os.environ['GITHUB_SHA'] = 'a' * 40
        with self.assertRaises(AssertionError):
            committed_recipe(self.root)

    def test_package_detects_archive_licence_recipe_and_report_tampering(self):
        artifact = self.package_fixture()
        paths = ['sources/ecl.tar', 'sources/maxima.tar', 'LICENSES/upstream/ecl/LICENSE',
                 'recipe/runtime/build/source_state.py', 'recipe/runtime/build/record-native-host.py',
                 'build-recipes/maxima/wasm/Makefile', 'logs/native-host.json',
                 'logs/source-state-before.json', 'logs/source-state-after.json', 'logs/host-ecl.sha256']
        for relative in paths:
            with self.subTest(path=relative):
                path = artifact / relative
                original = path.read_bytes()
                path.write_bytes(b'0' + original[1:] if relative.endswith('.sha256') else original + b'tampered')
                with self.assertRaises((AssertionError, ValueError)):
                    state.verify_packaged(artifact, self.root)
                path.write_bytes(original)
        # An overlay may not be declared in a packaged manifest either.
        manifest = state.read(artifact / 'manifest.json')
        manifest['sourceIntegrity']['overlays'] = [{'id': 'unreviewed'}]
        original = (artifact / 'manifest.json').read_bytes()
        save(artifact / 'manifest.json', manifest)
        with self.assertRaises(AssertionError):
            state.verify_packaged(artifact, self.root)
        (artifact / 'manifest.json').write_bytes(original)
        state.verify_packaged(artifact, self.root)

    def test_consistently_forged_or_removed_source_rows_fail_archive_binding(self):
        artifact = self.package_fixture()
        for mode in ('removed', 'changed'):
            with self.subTest(mode=mode):
                originals = {}
                path = artifact / 'logs/source-state-before.json'
                originals[path] = path.read_bytes()
                report = json.loads(originals[path])
                source = next(s for s in report['sources'] if s['name'] == 'ecl')
                row = next(r for r in source['files'] if r['path'] == 'src/c/other.c')
                if mode == 'removed':
                    source['files'].remove(row)
                else:
                    row.update(gitBlob='a' * 40, bytes=20, sha256='b' * 64)
                save(path, report)
                proof_path = artifact / 'logs/native-host.json'
                originals[proof_path] = proof_path.read_bytes()
                proof = json.loads(originals[proof_path])
                proof['beforeSha256'] = state.digest(path.read_bytes())
                save(proof_path, proof)
                # Recomputing the digests cannot make forged source rows true.
                with self.assertRaises(AssertionError):
                    state.integrity(self.root, artifact, packaged=True)
                for restored, original in originals.items():
                    restored.write_bytes(original)
        for relative, field, value in [('manifest.json', 'sourceIntegrity', {}),
                                       ('logs/native-host.json', 'recipeRevision', 'b' * 40),
                                       ('logs/native-host.json', 'nativeHost', {'path': state.HOST, 'format': 'ELF32-i386', 'sha256': '0' * 64})]:
            with self.subTest(path=relative, field=field):
                path = artifact / relative
                original = path.read_bytes()
                document = json.loads(original); document[field] = value; save(path, document)
                with self.assertRaises(AssertionError):
                    state.verify_packaged(artifact, self.root)
                path.write_bytes(original)


class CurrentPins(unittest.TestCase):
    """The checked-in pins: the port's own sources, no patch, no overlay, no gnuplot."""
    ECL = 'b32625bd4044b14eb73ddd32b01dd05359163f25'
    MAXIMA = '81ab11abad30e2888be76083c4c533f71a7d0752'

    def test_pins_name_the_port_heads_and_no_build_patch(self):
        pins = json.loads((ROOT / 'runtime/build/pins.json').read_text())
        by_name = {p['name']: p for p in pins['sources']}
        self.assertEqual(by_name['ecl']['commit'], self.ECL)
        self.assertEqual(by_name['maxima']['commit'], self.MAXIMA)
        self.assertEqual(by_name['emsdk']['version'], '4.0.10')
        self.assertEqual(by_name['emscripten']['version'], '4.0.10')
        self.assertNotIn('buildPatches', pins)
        self.assertNotIn('gnuplot', by_name)
        self.assertFalse((ROOT / 'runtime/build/patches').exists(), 'the build applies no patch')
        configuration = json.loads((ROOT / 'runtime/build/configuration.json').read_text())
        self.assertNotIn('targetSourceOverlaySha256', configuration)
        self.assertIs(configuration['maximaBuildInputsUnmodified'], True)
        self.assertIs(configuration['plotting'] if 'plotting' in configuration else configuration.get('configuration', {}).get('plotting', False), False)

    def test_removed_overlay_files_stay_removed(self):
        for path in ['runtime/build/source_overlay.py', 'runtime/build/apply-target-overlay.py', 'runtime/build/verify-source-overlay.py',
                     'runtime/build/test-source-overlay.py', 'runtime/build/ECL-ROOT-OVERLAY.md',
                     'runtime/build/patches/ecl-root-scanner.json', 'runtime/build/patches/ecl-root-scanner.patch']:
            self.assertFalse((ROOT / path).exists(), path)


if __name__ == '__main__':
    unittest.main()
