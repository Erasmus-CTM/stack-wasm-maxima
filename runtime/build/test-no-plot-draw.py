#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every function the Maxima port autoloads from its draw package stops with the CTM plotting message.

The port's draw.lisp begins by loading the plot module, which this runtime does not ship, so an unstubbed draw function would
stop with a file-loading error instead. Set CTM_NATIVE_MAXIMA to a Maxima built from the pinned sources (a native build is enough:
the startup file replaces functions by name, whatever loads them).
"""
import os
import re
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
MESSAGE = 'CTM plotting unavailable; use JSXGraph.'
# Every file name under share/draw of the pinned Maxima (the packages and the two Maxima files that load them).
SHARE_DRAW = ['draw', 'grcommon', 'gnuplot', 'picture', 'vtk', 'wbd', 'drawutils', 'worldmap']
CALLS = {
    'draw2d': 'draw2d(explicit(x^2,x,-1,1))',
    'draw3d': 'draw3d(explicit(x*y,x,-1,1,y,-1,1))',
    'draw': 'draw(gr2d(explicit(x^2,x,-1,1)))',
    'draw_file': 'draw2d(file_name="x",explicit(x^2,x,-1,1))',
    'plot2d': 'plot2d(x^2,[x,-1,1])',
    'plot3d': 'plot3d(x*y,[x,-1,1],[y,-1,1])',
    'contour_plot': 'contour_plot(x*y,[x,-1,1],[y,-1,1])',
}


class DrawStubs(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('CTM_NATIVE_MAXIMA'), 'set CTM_NATIVE_MAXIMA to a Maxima built from the pinned sources')
    def test_draw_and_plot_functions_give_the_ctm_message(self):
        startup = (ROOT / 'runtime/build/no-plot.mac').read_text().strip() + '\n'
        # The Wasm build reads draw.lisp with the emscripten feature, which makes it load the (absent) plot module first.
        lines = [startup, ':lisp (pushnew :emscripten *features*)\n',
                 # descriptive.mac loads the draw package unless draw already has a version; that file starts by loading the absent
                 # plot module, which would leave mean, std, median and the rest of the package undefined. A version put on draw by
                 # the startup file does not last: the library's reset (kill(allbut [functions])) removes it, as it removes every
                 # property a user sets, so the reset runs first here.
                 'kill(allbut [functions])$\n', 'load("descriptive")$\n',
                 'print("LOADDRAW|", string(errcatch(load("draw"))))$\n', 'print("DESCRIPTIVE|", string(errcatch(mean([1,2,3,4]))))$\n',
                 # Every way the package is named reaches the same stub: file name with its extension, a path, a pathname, the
                 # symbol, and the common-code file of the package.
                 'print("LOADFORMS|1", string(errcatch(load("draw.lisp"))))$\n',
                 'print("LOADFORMS|2", string(errcatch(load("/share/maxima/x/share/draw/draw.lisp"))))$\n',
                 'print("LOADFORMS|3", string(errcatch(load("grcommon"))))$\n', 'print("LOADFORMS|4", string(errcatch(load(draw))))$\n',
                 ':lisp (format t "~%LOADPATHNAME|~S~%" (maxima::$load (pathname "/share/draw/draw.lisp")))\n',
                 ':lisp (format t "~%LOADREST|~S~%" (maxima::$load "draw" nil))\n',
                 # A name that is not the draw package reaches the original loader with every argument it was given: the call with a
                 # second argument must meet the loader's own arity check (a wrapper that drops the rest would load or fail on the file instead).
                 'print("LOADOTHER1|", errcatch(load("/ctm-no-such-file.mac")), "|", errormsg())$\n',
                 'print("LOADOTHER2|", errcatch(load("/ctm-no-such-file.mac", 1)), "|", errormsg())$\n']
        # Every file under share/draw is skipped, not only draw and grcommon: picture.lisp would define read_xpm (a file reader) over
        # its stub and gnuplot.lisp the file-writing draw functions, so after each load the stubs must still answer.
        for name in SHARE_DRAW:
            lines.append(f'print("LOADSHARE|{name}|1", string(errcatch(load("{name}"))))$\n')
            lines.append(f'print("LOADSHARE|{name}|2", string(errcatch(load("/share/maxima/x/share/draw/{name}.lisp"))))$\n')
        lines.append('print("STUBSTART|read_xpm")$\n')
        lines.append('print("STUB|read_xpm|", errcatch(read_xpm("/ctm-no-such-file.xpm")), "|", errormsg())$\n')
        lines.append('print("STUBSTART|draw_file")$\n')
        lines.append('print("STUB|draw_file|", errcatch(draw2d(file_name="x",explicit(x^2,x,-1,1))), "|", errormsg())$\n')
        for name, call in CALLS.items():
            lines.append(f'print("CALL|{name}|", errcatch({call}), "|", errormsg())$\n')
        # Every symbol the port autoloads from "draw" must be a stub, not only the entry points above.
        lines.append(':lisp (let ((n 0) (bad 0)) (do-symbols (s :maxima) (when (equal (get s (quote maxima::autoload)) "draw") (incf n) (unless (fboundp s) (incf bad)))) (format t "~%DRAW-AUTOLOADED|~D|UNSTUBBED|~D~%" n bad))\n')
        lines.append('quit()$\n')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'check.mac'
            path.write_text(''.join(lines))
            run = subprocess.run([os.environ['CTM_NATIVE_MAXIMA'], '--very-quiet', '--batch=' + str(path)],
                                 capture_output=True, text=True, timeout=600)
        output = run.stdout + run.stderr
        for name in CALLS:
            line = next((l for l in output.splitlines() if l.startswith(f'CALL|{name}|')), None)
            self.assertIsNotNone(line, output[-2000:])
            self.assertIn(MESSAGE, line + output, name)
            self.assertNotIn('failed to load', output, name)
        self.assertRegex(output, r'DESCRIPTIVE\| \[5/2\]')
        # load("draw") returns without reading the package, so no later call can reach its (absent) plot module.
        self.assertRegex(output, r'LOADDRAW\| \["draw"\]')
        for number, shown in ((1, '["draw.lisp"]'), (2, '["/share/maxima/x/share/draw/draw.lisp"]'), (3, '["grcommon"]'), (4, '[draw]')):
            self.assertIn(f'LOADFORMS|{number} {shown}', output)
        self.assertIn('LOADPATHNAME|#P"/share/draw/draw.lisp"', output)
        self.assertIn('LOADREST|"draw"', output)
        self.assertIn('expected exactly 1 arguments but got 2', output, 'extra arguments must reach the original loader of a name that is not the draw package')
        self.assertIn('/ctm-no-such-file.mac not found', output, 'a missing file that is not the draw package fails as it does without the adapter')
        for name in SHARE_DRAW:
            self.assertIn(f'LOADSHARE|{name}|1 ["{name}"]', output, f'load of {name} must return without reading the file')
            self.assertIn(f'LOADSHARE|{name}|2 ["/share/maxima/x/share/draw/{name}.lisp"]', output, f'load of the path of {name} must return without reading the file')
        for name in ('read_xpm', 'draw_file'):
            # The echoed command and its printed result both contain the markers; the result lines start at the beginning of a line.
            between = re.search(rf'^STUBSTART\|{name} *$(.*?)^STUB\|{name}\|', output, re.S | re.M)
            self.assertIsNotNone(between, output[-2000:])
            self.assertIn(MESSAGE, between.group(1), f'{name} must still be the stub after the share/draw loads')
        self.assertNotIn('failed to load', output)
        self.assertRegex(output, r'DRAW-AUTOLOADED\|(1[5-9]|[2-9][0-9])\|UNSTUBBED\|0\b')

    @unittest.skipUnless(os.environ.get('CTM_NATIVE_MAXIMA'), 'set CTM_NATIVE_MAXIMA to a Maxima built from the pinned sources')
    def test_only_the_draw_package_is_skipped_other_files_still_load(self):
        # The control of the test above: names that merely resemble the package are not skipped and fail as any missing file does.
        startup = (ROOT / 'runtime/build/no-plot.mac').read_text().strip() + '\n'
        lines = [startup, 'print("LOADDRAWING|", string(errcatch(load("drawing"))), string(errcatch(load("xdraw.lisp"))), string(errcatch(load("draw/other"))))$\n',
                 'print("LOADMEAN|", string(errcatch(load("descriptive"))))$\n', 'quit()$\n']
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'check.mac'
            path.write_text(''.join(lines))
            run = subprocess.run([os.environ['CTM_NATIVE_MAXIMA'], '--very-quiet', '--batch=' + str(path)],
                                 capture_output=True, text=True, timeout=600)
        output = run.stdout + run.stderr
        self.assertRegex(output, r'LOADDRAWING\| \[\] \[\] \[\]')
        self.assertNotIn('LOADMEAN| []', output)


if __name__ == '__main__':
    unittest.main()
