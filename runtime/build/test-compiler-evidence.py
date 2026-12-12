#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reject flag claims unsupported by effective commands and manifested snapshots."""
import json
from pathlib import Path
import tempfile
import unittest
import shlex
import shutil
import subprocess
import sys
from compiler_profile import profiles, compiler_profile
from compiler_evidence import derive, digest, verify_packaged, MODULES, commands, config_assignments

REQUIRE_STRACE='--require-strace' in sys.argv
if REQUIRE_STRACE:
    sys.argv.remove('--require-strace')
    assert shutil.which('strace'), 'The build requires OS execution tracing'

PINNED = profiles()['pinnedEclGcPasses']
# The pinned configure writes the list with literal single quotes; config.log shell-quotes the whole value.
GC = f"-sSTACK_SIZE=33554432 --profiling-funcs -sBINARYEN_EXTRA_PASSES='{PINNED}'"
LEGACY_GC = '-sSTACK_SIZE=33554432 -sBINARYEN_EXTRA_PASSES=--spill-pointers'
def config(gc=GC):
    return ("CC='/repo/sources/emsdk/upstream/emscripten/emcc'\nCFLAGS='-O0 -DECL_C_COMPATIBLE_VARIADIC_DISPATCH -O0'\n"+''.join(f"{key}={shlex.quote(gc)}\n" for key in ['LDFLAGS','SHARED_LDFLAGS','BUNDLE_LDFLAGS','PROGRAM_LDFLAGS'])).encode()
CONFIG = config()
TARGET = b'(:cc "emcc" :cflags "-O0")'


def traces(profile):
    cc='/repo/sources/emsdk/upstream/emscripten/emcc'
    clang='/repo/sources/emsdk/upstream/bin/clang'
    def compile(source,output,raw,actual,generated=False):
        return ((';;; ' if generated else '')+f'{cc} {raw} -c {source} -o {output}\n'+
                f' {clang} {actual} -c {source} -o {output}\n')
    gc=profile.get('gcSpillPasses')
    def link(output,wasm):
        side='-sSIDE_MODULE' if output.endswith(('.so','.fas','.fasb')) else ''
        if gc is None:
            # No injected list: the pinned configure's own list is the effective one.
            native=' '.join('--'+name for name in PINNED.split(','))
            return (f';;; {cc} -o {output} {GC} {side} {GC} unit.o\n'
                    f' /sdk/bin/wasm-opt --post-emscripten -Oz --low-memory-unused {native} --no-stack-ir {wasm} -o {wasm}\n')
        # EMCC_CFLAGS reaches only emcc's environment; the upstream setting
        # stays in the printed driver argv and Binaryen shows the effect.
        passes=' '.join('--'+name for name in gc.split(','))
        return (f';;; {cc} -o {output} {GC} {side} {GC} unit.o\n'
                f' /sdk/bin/wasm-opt --post-emscripten -Oz --low-memory-unused {passes} --no-stack-ir {wasm} -o {wasm}\n')
    ecl=compile('main.o.c','main.o.o','-O0',profile['eclCoreOptimization'])
    ecl+=compile('other-core.o.c','other-core.o','-O0',profile['eclCoreOptimization'])
    ecl+=compile('eclinitABC.c','init.o','-O0 -O2',profile['eclGeneratedLispOptimization'],True)
    ecl+=compile('lsp/arraylib.c','lsp/arraylib.o','-O0 -O2',profile['eclGeneratedLispOptimization'],True)
    ecl+=f' {clang} -O2 -c /repo/sources/emsdk/upstream/emscripten/system/lib/sdk.c -o sdk.o\n'
    ecl+=f' {clang} -O2 -c conftest.c -o conftest.o\n'
    ecl+=link('libecl.so','libecl.so')+link('bin/ecl.html','bin/ecl.wasm')
    for auxiliary in ['ecl-cdb.fas','ecl-help.fas','serve-event.fas','package-locks.fas']:
        ecl+=link(auxiliary,auxiliary)
    prefix='/repo/sources/maxima/src/binary-ecl/wasm32-emscripten'
    maxima=compile(prefix+'/maxima/residu.c','residu.o','-O0 -O2',profile['maximaGeneratedOptimization'],True)
    maxima+=compile('/tmp/eclinitMAX.c','init-max.o','-O0 -O2',profile['maximaGeneratedOptimization'],True)
    maxima+=link(prefix+'/maxima.html',prefix+'/maxima.wasm')
    for module in MODULES:
        maxima+=link(prefix+'/maxima/'+module+'.fasb',prefix+'/maxima/'+module+'.fasb')
    maxima+=link(prefix+'/residu-tmpABC.fas',prefix+'/residu-tmpABC.fas')
    return ecl.encode(),maxima.encode()


def packaged(root, profile):
    ecl,maxima = traces(profile)
    record = {'schema':1,'passed':True,'profile':profile,'observed':derive(CONFIG,TARGET,ecl,maxima,profile)}
    bodies = {'compiler-experiment.json':json.dumps(record).encode(),'ecl-config.log':CONFIG,
              'target-info.lsp':TARGET,'ecl-cross-build.log':ecl,'maxima-cross-build.log':maxima}
    logs = root/'logs';logs.mkdir()
    for name,body in bodies.items():
        (logs/name).write_bytes(body)
    inventory = [{'path':'logs/'+name,'bytes':len(body),'sha256':digest(body)} for name,body in bodies.items()]
    (root/'artifact-manifest.json').write_text(json.dumps({'files':inventory}))
    return record


class CompilerEvidence(unittest.TestCase):
    def test_explicit_maxima_oz_does_not_expand_the_standard_comparison(self):
        catalog=profiles()
        self.assertEqual(set(catalog['profiles']), {'baseline','ecl-oz','ecl-o2','ecl-oz-maxima-oz'})
        self.assertNotIn('ecl-oz-maxima-oz', catalog.get('experimentalProfiles', {}))
        self.assertEqual(catalog['production'], 'ecl-oz-maxima-oz')
        for name in ('baseline','ecl-oz','ecl-o2'):
            profile=catalog['profiles'][name]
            self.assertNotIn('maximaInjectedEmccFlags',profile)
            self.assertEqual(profile['maximaGeneratedOptimization'],'-O2')
        profile=compiler_profile('ecl-oz-maxima-oz')
        ecl,maxima=traces(profile)
        result=derive(CONFIG,TARGET,ecl,maxima,profile)
        self.assertTrue(all(row['optimization']=='-Oz' for row in result['maximaGeneratedUnits']))
        for wrong in ['-O0','-O2','-O3']:
            with self.assertRaises(AssertionError):
                derive(CONFIG,TARGET,ecl,maxima.replace(b'-Oz',wrong.encode()),profile)
        with self.assertRaises(AssertionError):
            derive(CONFIG,TARGET,ecl,maxima,compiler_profile('ecl-oz'))

    def test_maxima_oz_requires_flatten_immediately_before_every_spill(self):
        # Plain --spill-pointers misses pointers on the Wasm value stack across
        # nested calls; only the complete sequence is admitted for this profile.
        profile=compiler_profile('ecl-oz-maxima-oz')
        self.assertEqual(profile['gcSpillPasses'].split(',')[:2],['flatten','spill-pointers'])
        ecl,maxima=traces(profile)
        result=derive(CONFIG,TARGET,ecl,maxima,profile)
        self.assertEqual(result['gcSpillPasses'],profile['gcSpillPasses'].split(','))
        self.assertEqual(len(result['maximaLinks']['targetLinks']),len(MODULES)+2)
        sequence=' '.join('--'+name for name in profile['gcSpillPasses'].split(','))
        for name,body in [('ecl',ecl),('maxima',maxima)]:
            def replaced(old,new):
                return (body.replace(old.encode(),new.encode()),maxima) if name=='ecl' else (ecl,body.replace(old.encode(),new.encode()))
            cases=[replaced('--flatten --spill-pointers','--spill-pointers'),
                   replaced('--flatten --spill-pointers','--spill-pointers --flatten'),
                   replaced(sequence,'--spill-pointers'),
                   replaced(sequence,sequence+' -Oz'),
                   replaced(sequence,sequence+' --spill-pointers'),
                   replaced('--reorder-locals --no-stack-ir','--reorder-locals -O2 --no-stack-ir')]
            for left,right in cases:
                with self.assertRaises(AssertionError):derive(CONFIG,TARGET,left,right,profile)
        # A single target with the plain upstream pass also fails.
        lines=maxima.decode().splitlines()
        index=next(i for i,line in enumerate(lines) if 'wasm-opt' in line and 'solve.fasb' in line)
        lines[index]=lines[index].replace(sequence,'--spill-pointers')
        with self.assertRaises(AssertionError):derive(CONFIG,TARGET,ecl,('\n'.join(lines)+'\n').encode(),profile)
        # Standard profiles keep exactly the upstream pass and setting.
        for name in ('baseline','ecl-oz','ecl-o2'):
            standard=profiles()['profiles'][name]
            self.assertNotIn('gcSpillPasses',standard)

    def test_a_link_repeats_the_pinned_list_but_never_a_different_one(self):
        """ECL links with SHARED_LDFLAGS then LDFLAGS, so the pinned list is on the command twice."""
        import compiler_evidence as module
        pinned=PINNED.split(',')
        once=f"-shared -sBINARYEN_EXTRA_PASSES='{PINNED}'"
        self.assertEqual(module.configured_gc_passes(once),pinned)
        self.assertEqual(module.configured_gc_passes(once+' '+once),pinned)
        self.assertIsNone(module.configured_gc_passes('-shared'))
        self.assertIsNone(module.configured_gc_passes(once+" -sBINARYEN_EXTRA_PASSES='--spill-pointers'"))
        profile=compiler_profile('ecl-oz-maxima-oz')
        ecl,maxima=traces(profile)
        different=ecl.replace(f"-o libecl.so {GC} -sSIDE_MODULE {GC}".encode(),f"-o libecl.so {GC} -sSIDE_MODULE -sSTACK_SIZE=33554432 -sBINARYEN_EXTRA_PASSES=--spill-pointers".encode())
        self.assertNotEqual(different,ecl)
        with self.assertRaises(AssertionError):
            derive(CONFIG,TARGET,different,maxima,profile)

    def test_plain_spill_control_is_diagnostic_only_and_must_show_the_plain_pass(self):
        # The negative control of the GC reproducer matrix links with plain --spill-pointers on purpose.
        import compiler_profile as module
        control=compiler_profile('gc-control-plain-spill')
        self.assertTrue(control['controlOnly'])
        self.assertNotIn('gc-control-plain-spill',profiles()['profiles'])
        self.assertEqual(module.spill_passes_setting(control),'-sBINARYEN_EXTRA_PASSES=spill-pointers')
        ecl,maxima=traces(control)
        self.assertEqual(derive(CONFIG,TARGET,ecl,maxima,control)['gcSpillPasses'],['spill-pointers'])
        # The control cannot stand in for the production profile, nor production's flatten list for the control.
        with self.assertRaises(AssertionError):derive(CONFIG,TARGET,ecl,maxima,compiler_profile('ecl-oz-maxima-oz'))
        production=compiler_profile('ecl-oz-maxima-oz')
        pecl,pmaxima=traces(production)
        with self.assertRaises(AssertionError):derive(CONFIG,TARGET,pecl,pmaxima,control)
        # Only the control may select plain spilling; a release-style profile may not.
        for passes in ('spill-pointers','spill-pointers,vacuum'):
            with self.assertRaises(AssertionError):module.spill_passes_setting({**production,'gcSpillPasses':passes})
        with self.assertRaises(AssertionError):module.spill_passes_setting({**control,'gcSpillPasses':'flatten,spill-pointers'})
        # Release names only profiles that are listed as releasable.
        self.assertNotEqual(module.production_name(),'gc-control-plain-spill')

    def test_maxima_units_without_a_printed_command_use_their_executed_emcc_driver(self):
        # The Maxima cross compiler of ECL 26.5.5 prints no C compiler command; the executed driver is the raw argv.
        def executed(body):
            lines=[]
            for line in body.decode().splitlines():
                if line.startswith(';;; ') and ' -c ' in line and '/emcc ' in line:
                    argv=shlex.split(line.removeprefix(';;;').lstrip())
                    lines.append('123 execve('+json.dumps(argv[0])+', '+json.dumps(argv)+', 0x123 /* 50 vars */) = 0')
                elif '/clang ' in line or '/wasm-opt ' in line:
                    argv=shlex.split(line)
                    lines.append('123 execve('+json.dumps(argv[0])+', '+json.dumps(argv)+', 0x123 /* 50 vars */) = 0')
                else:lines.append(line)
            return ('\n'.join(lines)+'\n').encode()
        for profile in profiles()['profiles'].values():
            ecl,maxima=traces(profile)
            result=derive(CONFIG,TARGET,ecl,executed(maxima),profile)
            self.assertTrue(result['maximaGeneratedUnits'])
            self.assertTrue(all('executed emcc driver' in row['sourceClassEvidence'] for row in result['maximaGeneratedUnits']))
            # A unit with no raw command of either kind is still rejected,
            lines=executed(maxima).decode().splitlines()
            index=next(i for i,line in enumerate(lines) if line.startswith('123 execve') and '/emcc' in line and 'residu.c' in line)
            with self.assertRaises(AssertionError):derive(CONFIG,TARGET,ecl,('\n'.join(lines[:index]+lines[index+1:])+'\n').encode(),profile)
            # as is a driver for another output,
            lines[index]=lines[index].replace('residu.o','another.o')
            with self.assertRaises(AssertionError):derive(CONFIG,TARGET,ecl,('\n'.join(lines)+'\n').encode(),profile)
        # and the fallback never admits a C file outside the generated Lisp locations: a second unit, hand-written, that has
        # the same executed driver and the same actual clang compile as a real one.
        profile=compiler_profile('ecl-oz')
        ecl,maxima=traces(profile)
        lines=executed(maxima).decode().splitlines()
        copies=[line.replace('/binary-ecl/wasm32-emscripten/maxima/residu.c','/hand-written.c').replace('residu.o','hw.o') for line in lines if 'residu.c' in line]
        self.assertEqual(len(copies),2)
        derive(CONFIG,TARGET,ecl,('\n'.join(lines)+'\n').encode(),profile)
        with self.assertRaises(AssertionError):derive(CONFIG,TARGET,ecl,('\n'.join(lines+copies)+'\n').encode(),profile)
        # The same extra unit under the generated Lisp directory is admitted, so the refusal above is about its location.
        inside=[line.replace('residu.c','extra.c').replace('residu.o','extra.o') for line in lines if 'residu.c' in line]
        derive(CONFIG,TARGET,ecl,('\n'.join(lines+inside)+'\n').encode(),profile)

    def test_relative_sdk_source_requires_both_exact_root_anchors(self):
        anchors=['-ffile-prefix-map=/repo/sources/emsdk/upstream/emscripten=/emsdk/emscripten',
                 '-ffile-prefix-map=../../..=/emsdk/emscripten','-fdebug-compilation-dir=/emsdk/emscripten']
        source='../../../system/lib/gl/webgl2.c'
        for profile in profiles()['profiles'].values():
            ecl,maxima=traces(profile)
            def sdk_compile(flags=anchors,input_path=source):
                return (' /repo/sources/emsdk/upstream/bin/clang -O2 -c '+input_path+' '+' '.join(flags)+'\n').encode()
            result=derive(CONFIG,TARGET,ecl+sdk_compile(),maxima,profile)
            excluded=result['excludedNonTargetCompiles']['ecl']
            self.assertTrue(any(row.get('canonicalSource')=='/repo/sources/emsdk/upstream/emscripten/system/lib/gl/webgl2.c' for row in excluded))
            for bad in [sdk_compile(anchors[:i]+anchors[i+1:]) for i in range(len(anchors))]+[
                    sdk_compile([a.replace('/repo/sources/emsdk/','/unrelated/emsdk/') for a in anchors]),
                    sdk_compile(input_path='../../../../system/lib/gl/webgl2.c'),
                    sdk_compile(input_path='../../../system/../../sources/ecl/src/c/main.o.c')]:
                with self.assertRaises(AssertionError):derive(CONFIG,TARGET,ecl+bad,maxima,profile)

    def test_deeper_sdk_cache_directory_needs_the_matching_prefix_map(self):
        # emsdk 6.0.11 builds system libraries two directories deeper than 4.0.10.
        deep=['-ffile-prefix-map=/repo/sources/emsdk/upstream/emscripten=/emsdk/emscripten',
              '-ffile-prefix-map=../../../../..=/emsdk/emscripten','-fdebug-compilation-dir=/emsdk/emscripten']
        shallow=deep[:1]+['-ffile-prefix-map=../../..=/emsdk/emscripten']+deep[2:]
        source='../../../../../system/lib/gl/webgl2.c'
        for profile in profiles()['profiles'].values():
            ecl,maxima=traces(profile)
            def sdk_compile(flags):
                return (' /repo/sources/emsdk/upstream/bin/clang -O2 -c '+source+' '+' '.join(flags)+'\n').encode()
            excluded=derive(CONFIG,TARGET,ecl+sdk_compile(deep),maxima,profile)['excludedNonTargetCompiles']['ecl']
            self.assertTrue(any(row.get('canonicalSource')=='/repo/sources/emsdk/upstream/emscripten/system/lib/gl/webgl2.c' for row in excluded))
            with self.assertRaises(AssertionError):derive(CONFIG,TARGET,ecl+sdk_compile(shallow),maxima,profile)

    def test_corrupted_parallel_core_print_uses_only_verified_executed_dpp_driver(self):
        for profile in profiles()['profiles'].values():
            ecl,maxima=traces(profile);lines=[]
            for line in ecl.decode().splitlines():
                if 'other-core.o.c' not in line:lines.append(line);continue
                tokens=shlex.split(line)+['-DECL_BUILD','-I/repo/sources/ecl/src/c']
                if tokens[0].endswith('/emcc'):
                    lines.append(' 362 | ecl'+shlex.join(tokens))
                    lines.append('123 execve('+json.dumps(tokens[0])+', '+json.dumps(tokens)+', 0x123 /* 50 vars */) = 0')
                else:lines.append(shlex.join(tokens))
            recovered=('\n'.join(lines)+'\n').encode()
            result=derive(CONFIG,TARGET,recovered,maxima,profile)
            self.assertTrue(any(row.get('sourceClassEvidence') for row in result['eclCore']))
            for bad in [recovered.replace(b'"-DECL_BUILD"',b'"-DOTHER"'),
                        recovered.replace(b'"-I/repo/sources/ecl/src/c"',b'"-I/unrelated/src/c"'),
                        recovered.replace(b'other-core.o.c',b'other-core.c'),
                        recovered.replace(b') = 0',b') = -1 ENOENT')]:
                with self.assertRaises(AssertionError):derive(CONFIG,TARGET,bad,maxima,profile)
            wrong_flag=recovered.replace((profile['eclCoreOptimization']+' -c other-core.o.c').encode(),b'-Ofast -c other-core.o.c')
            with self.assertRaises(AssertionError):derive(CONFIG,TARGET,wrong_flag,maxima,profile)

    def test_autoconf_shell_quote_transitions(self):
        value="-O0 -DECLDIR='' -Wno-macro-redefined -DECL_C_COMPATIBLE_VARIADIC_DISPATCH -O0 -fPIC "
        assignment="CFLAGS='"+value.replace("'","'\\''")+"'"
        self.assertEqual(config_assignments(assignment,{'CFLAGS'})['CFLAGS'],value)
        config=CONFIG.replace("CFLAGS='-O0 -DECL_C_COMPATIBLE_VARIADIC_DISPATCH -O0'".encode(),assignment.encode())
        for profile in profiles()['profiles'].values():
            ecl,maxima=traces(profile)
            self.assertEqual(derive(config,TARGET,ecl,maxima,profile)['rawConfigureCFlags'],value)
            for bad in [config.replace(b"-fPIC '",b"-fPIC -Oz '"),config+b"CFLAGS='-O0'\n",config.replace(b"-fPIC '",b'-fPIC '),config.replace(b"-fPIC '",b"-fPIC ' extra")]:
                with self.assertRaises(AssertionError):derive(bad,TARGET,ecl,maxima,profile)

    def test_joined_and_implicit_compile_outputs(self):
        for profile in profiles()['profiles'].values():
            ecl,maxima=traces(profile)
            ecl=ecl.replace(b' -o main.o.o',b'').replace(b' -o other-core.o',b' -oother-core.o')
            derive(CONFIG,TARGET,ecl,maxima,profile)
            with self.assertRaises(AssertionError):
                derive(CONFIG,TARGET,ecl.replace(b'-oother-core.o',b'-owrong.o',1),maxima,profile)

    def test_os_execution_trace_and_corruptions(self):
        def os_trace(body):
            lines=[]
            for line in body.decode().splitlines():
                if '/clang ' in line or '/wasm-opt ' in line:
                    argv=shlex.split(line)
                    lines.append('123 execve('+json.dumps(argv[0])+', '+json.dumps(argv)+', 0x123 /* 50 vars */) = 0')
                else:lines.append(line)
            return ('\n'.join(lines)+'\n').encode()
        for profile in profiles()['profiles'].values():
            ecl,maxima=map(os_trace,traces(profile))
            derive(CONFIG,TARGET,ecl,maxima,profile)
            with self.assertRaises(AssertionError):derive(CONFIG,TARGET,ecl,maxima.replace(b') = 0',b') = -1 ENOENT'),profile)
        complete=b'123 execve("/sdk/clang", ["clang", "-O0"], 0x123 /* 50 vars */) = 0\n'
        resumed=complete.replace(b'], 0x123',b'] <unfinished ...>\n123 <... execve resumed>, 0x123')
        self.assertEqual(commands(complete),commands(resumed))
        for bad in [complete.replace(b'["clang", "-O0"]',b'["clang", ...]'),resumed.splitlines()[0]+b'\n']:
            with self.assertRaises((AssertionError,ValueError,SyntaxError)):commands(bad)

    @unittest.skipUnless(shutil.which('strace'),'OS tracing integration runs on the Ubuntu builder')
    def test_actual_strace_output(self):
        fixture_root=Path(__file__).resolve().parents[2]/'.cache/compiler-fixtures'
        fixture_root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=fixture_root) as tmp:
            root=Path(tmp).resolve();launcher=root/'clang';launcher.symlink_to(sys.executable)
            trace=root/'exec.log'
            subprocess.run(['strace','-f','-qq','-e','trace=execve','-e','signal=none','-s','1048576','-o',str(trace),sys.executable,'-c',f'import subprocess; subprocess.run([{str(launcher)!r}, "-c", "pass"], check=True)'],check=True)
            rows=commands(trace.read_bytes())
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['tokens'],[str(launcher),'-c','pass'])

    @unittest.skipUnless(shutil.which('strace'),'OS tracing integration runs on the Ubuntu builder')
    def test_recursive_parallel_make_output_sync_preserves_compile_association(self):
        self.assertTrue(shutil.which('make'),'The build requires GNU make')
        fixture_root=Path(__file__).resolve().parents[2]/'.cache/compiler-fixtures'
        fixture_root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=fixture_root) as tmp:
            root=Path(tmp).resolve();sdk=root/'sources/emsdk/upstream/emscripten'
            source=root/'sources/ecl/src/c/unicode/ucd.c'
            anchors=['-DECL_BUILD','-I'+str(root/'sources/ecl/src/c'),'-I'+str(root/'sources/ecl/build')]
            driver=[str(sdk/'emcc'),*anchors,'-O0','-c',str(source),'-o','unicode/ucd.o']
            compiler=[str(sdk.parent/'bin/clang'),*anchors,'-c',str(source),'-ounicode/ucd.o','-Oz']
            # These executable fixtures record real execve argv, not actual C
            # compilation. File barriers force the observed cross-target race
            # without depending on captured output, which is buffered in sync mode.
            common='''import json, os, shlex, subprocess, sys, time
from pathlib import Path
def wait_for(name):
    deadline=time.monotonic()+5
    while not Path(name).exists():
        if time.monotonic()>deadline: raise RuntimeError('fixture barrier timeout: '+name)
        time.sleep(0.005)
'''
            for path,body in [
                (sdk/'emcc',common+f"Path('driver-argv.json').write_text(json.dumps(sys.argv))\nPath('makeflags.txt').write_text(os.environ.get('MAKEFLAGS',''))\nPath('compiler-start').touch()\nargv={compiler!r}\nprint(' '+shlex.join(argv),flush=True)\nsubprocess.run(argv,check=True)\n"),
                (sdk.parent/'bin/clang',common+"Path('compiler-argv.json').write_text(json.dumps(sys.argv))\n")]:
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text('#!'+sys.executable+'\n'+body);path.chmod(0o755)
            helper=root/'coordinate.py'
            helper.write_text(common+'''if sys.argv[1]=='warning':
    sys.stderr.write('  962 | deferred_finalizer(');sys.stderr.flush()
    Path('warning-start').touch();wait_for('compiler-start')
    sys.stderr.write('cl_object* x)\\n');sys.stderr.flush()
else: wait_for('warning-start')
''')
            observations={};profile=profiles()['profiles']['ecl-oz']
            ecl,maxima=traces(profile);replace=lambda body:body.replace(b'/repo',str(root).encode())
            for sync in [False,True]:
                case=root/('sync' if sync else 'unsynced');case.mkdir()
                # Match the pinned upstream's explicit MAKEFLAGS recursion.
                (case/'Makefile').write_text('.PHONY: all\nall:\n\t+$(MAKE) $(MAKEFLAGS) -f child.mk all\n')
                python=shlex.quote(sys.executable);script=shlex.quote(str(helper))
                (case/'child.mk').write_text('.PHONY: all warning compile\nall: warning compile\nwarning:\n\t@'+python+' '+script+' warning\ncompile:\n\t@'+python+' '+script+' wait\n\t'+shlex.join(driver)+'\n')
                trace=case/'exec.log'
                command=['strace','-f','-qq','-e','trace=execve','-e','signal=none','-s','1048576','-o',str(trace),'make','-j2']
                if sync:command.append('--output-sync=target')
                run=subprocess.run(command,cwd=case,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=True,timeout=20)
                actual=commands(trace.read_bytes())
                self.assertEqual([r['tokens'] for r in actual],[driver,compiler])
                self.assertTrue(all(r['executed'] for r in actual))
                self.assertEqual(json.loads((case/'driver-argv.json').read_text()),driver)
                self.assertEqual(json.loads((case/'compiler-argv.json').read_text()),compiler)
                flags=shlex.split((case/'makeflags.txt').read_text())
                self.assertIn('-j2',flags);self.assertEqual('-Otarget' in flags,sync)
                evidence=replace(ecl)+run.stdout+trace.read_bytes()
                if sync:
                    result=derive(replace(CONFIG),TARGET,evidence,replace(maxima),profile)
                    ucd=[r for r in result['eclCore'] if r['input']==str(source)]
                    self.assertEqual([r['executed'] for r in ucd],[False,True])
                    self.assertTrue(all(r['optimization']=='-Oz' for r in ucd))
                    self.assertNotIn(b'deferred_finalizer('+str(sdk/'emcc').encode(),run.stdout)
                else:
                    self.assertIn(b'deferred_finalizer('+shlex.join(driver).encode(),run.stdout)
                    with self.assertRaisesRegex(AssertionError,'Missing raw target compile association: .*unicode/ucd.c'):
                        derive(replace(CONFIG),TARGET,evidence,replace(maxima),profile)
                observations[sync]=[r['tokens'] for r in actual]
            self.assertEqual(observations[False],observations[True])

    def test_all_profiles_and_real_effective_flags(self):
        for profile in profiles()['profiles'].values():
            ecl,maxima = traces(profile)
            observed = derive(CONFIG,TARGET,ecl,maxima,profile)
            self.assertEqual(observed['rawConfigureOptimization'],'-O0')
            self.assertEqual(observed['eclCore'][0]['optimization'],profile['eclCoreOptimization'])
            self.assertEqual(observed['maximaGeneratedUnits'][0]['optimization'],profile['maximaGeneratedOptimization'])

    def test_missing_wrong_and_leaked_effective_flags(self):
        profile = profiles()['profiles']['ecl-oz'];ecl,maxima = traces(profile)
        cases = [(ecl.replace(b'/upstream/bin/clang',b'/upstream/bin/emcc'),maxima),
                 (ecl.replace(b'-Oz',b'-O0'),maxima),
                 (ecl,maxima.replace(b'-O2',b'-Oz')),
                 (ecl.replace(b'-Oz -c other-core.o.c',b'-O0 -c other-core.o.c'),maxima),
                 (ecl.replace(b'-Oz -c lsp/arraylib.c',b'-O0 -c lsp/arraylib.c'),maxima),
                 (ecl,maxima.replace(b'-O2 -c /tmp/eclinitMAX.c',b'-Oz -c /tmp/eclinitMAX.c')),
                 (ecl.replace(b'--spill-pointers',b'--strip-debug'),maxima),
                 (ecl,maxima.replace(b'--spill-pointers',b'--strip-debug'))]
        for left,right in cases:
            with self.assertRaises(AssertionError):derive(CONFIG,TARGET,left,right,profile)
        with self.assertRaises(AssertionError):derive(CONFIG.replace(b'PROGRAM_LDFLAGS=',b'OTHER='),TARGET,ecl,maxima,profile)
        with self.assertRaises(AssertionError):derive(CONFIG.replace(b'-O0',b'-Oz'),TARGET,ecl,maxima,profile)
        with self.assertRaises(AssertionError):derive(CONFIG.replace(b"CC=",b"OTHER="),TARGET,ecl,maxima,profile)

    def test_every_profile_requires_the_pinned_flatten_before_spill_list(self):
        # Without an injected list the pinned ECL's own list is the evidence: an
        # ECL that links with plain --spill-pointers (the runtime-v3 pin) is refused.
        pinned=profiles()['pinnedEclGcPasses'].split(',')
        self.assertEqual(pinned[:2],['flatten','spill-pointers'])
        for name,profile in profiles()['profiles'].items():
            ecl,maxima=traces(profile)
            self.assertEqual(derive(CONFIG,TARGET,ecl,maxima,profile)['gcSpillPasses'],
                             (profile.get('gcSpillPasses') or ','.join(pinned)).split(','))
            with self.subTest(profile=name,case='legacy configure'):
                with self.assertRaises(AssertionError):derive(config(LEGACY_GC),TARGET,ecl,maxima,profile)
            for case,bad in [('no flatten',GC.replace('flatten,','')),('different order',GC.replace('flatten,spill-pointers','spill-pointers,flatten')),
                             ('no strip-debug',GC.replace(',strip-debug','')),('no stack size',GC.replace('-sSTACK_SIZE=33554432 ',''))]:
                with self.subTest(profile=name,case=case):
                    with self.assertRaises(AssertionError):derive(config(bad),TARGET,ecl,maxima,profile)
            if profile.get('gcSpillPasses') is None:
                native=' '.join('--'+n for n in pinned)
                for case,replacement in [('plain spill','--spill-pointers --strip-debug'),('spill before flatten','--spill-pointers --flatten'),
                                         ('optimization after',native+' -Oz'),('second spill',native+' --spill-pointers')]:
                    with self.subTest(profile=name,case=case):
                        with self.assertRaises(AssertionError):derive(CONFIG,TARGET,ecl.replace(native.encode(),replacement.encode()),maxima,profile)
                        with self.assertRaises(AssertionError):derive(CONFIG,TARGET,ecl,maxima.replace(native.encode(),replacement.encode()),profile)

    def test_each_delivered_target_requires_its_own_spill_execution(self):
        profile=profiles()['profiles']['baseline'];ecl,maxima=traces(profile)
        for target in ['maxima.wasm']+['maxima/'+module+'.fasb' for module in MODULES]:
            lines=maxima.decode().splitlines()
            without_pass=('\n'.join(line for line in lines if not ('wasm-opt' in line and '/'+target+' ' in line))+'\n').encode()
            with self.assertRaises(AssertionError):derive(CONFIG,TARGET,ecl,without_pass,profile)
            target_output='maxima.html' if target=='maxima.wasm' else target
            without_link=('\n'.join(line for line in lines if not ('/emcc -o ' in line and '/'+target_output+' ' in line))+'\n').encode()
            with self.assertRaises(AssertionError):derive(CONFIG,TARGET,ecl,without_link,profile)
        wrong_ecl=ecl.replace(b'--no-stack-ir libecl.so -o libecl.so',b'--no-stack-ir /unrelated/libecl.so -o /unrelated/libecl.so')
        with self.assertRaises(AssertionError):derive(CONFIG,TARGET,wrong_ecl,maxima,profile)
        wrong_output=ecl.replace(b'--no-stack-ir libecl.so -o libecl.so',b'--no-stack-ir libecl.so -o other.so')
        with self.assertRaises(AssertionError):derive(CONFIG,TARGET,wrong_output,maxima,profile)
        # Deleting actual execution while leaving a raw compile also fails.
        missing_clang=('\n'.join(line for line in ecl.decode().splitlines() if not ('/clang ' in line and 'other-core.o.c' in line))+'\n').encode()
        with self.assertRaises(AssertionError):derive(CONFIG,TARGET,missing_clang,maxima,profile)

    def test_artifact_byte_binding_and_rehashed_fabricated_claim(self):
        profile = profiles()['profiles']['baseline']
        fixture_root=Path(__file__).resolve().parents[2]/'.cache/compiler-fixtures'
        fixture_root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=fixture_root) as tmp:
            root = Path(tmp);record = packaged(root,profile)
            verify_packaged(root,profile)
            record['observed']['eclCore'][0]['optimization']='-Oz'
            (root/'logs/compiler-experiment.json').write_text(json.dumps(record))
            with self.assertRaises(AssertionError):verify_packaged(root,profile)
            with self.assertRaises(AssertionError):verify_packaged(root,profiles()['profiles']['ecl-oz'])
            rows = json.loads((root/'artifact-manifest.json').read_bytes())
            body = (root/'logs/compiler-experiment.json').read_bytes()
            row = next(r for r in rows['files'] if r['path']=='logs/compiler-experiment.json')
            row.update(bytes=len(body),sha256=digest(body))
            (root/'artifact-manifest.json').write_text(json.dumps(rows))
            with self.assertRaises(AssertionError):verify_packaged(root,profile)


if __name__=='__main__':unittest.main()
