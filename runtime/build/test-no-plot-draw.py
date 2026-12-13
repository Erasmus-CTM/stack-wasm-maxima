#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every function the Maxima port autoloads from its draw package stops with the CTM plotting message.

The port's draw.lisp begins by loading the plot module, which this runtime does not ship, so an unstubbed draw function would
stop with a file-loading error instead. Set CTM_NATIVE_MAXIMA to a Maxima built from the pinned sources (a native build is enough:
the startup file replaces functions by name, whatever loads them).
"""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
MESSAGE = 'CTM plotting unavailable; use JSXGraph.'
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
        # ECL's own default is a verbose load, which prints a line to the process output for every file a program loads.
        lines = [':lisp (setf *load-verbose* t)\n', startup, ':lisp (pushnew :emscripten *features*)\n',
                 'load("opsubst")$\n', ':lisp (format t "~%LOAD-VERBOSE|~S~%" *load-verbose*)\n',
                 # descriptive.mac loads the draw package unless draw already has a version; that file starts by loading the absent
                 # plot module, which would leave mean, std, median and the rest of the package undefined.
                 'load("descriptive")$\n', 'print("DESCRIPTIVE|", string(errcatch(mean([1,2,3,4]))))$\n']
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
        self.assertIn('LOAD-VERBOSE|NIL', output)
        self.assertRegex(output, r'DESCRIPTIVE\| \[5/2\]')
        self.assertNotIn('failed to load', output)
        loaded = output.split('load("opsubst")', 1)[1].split('LOAD-VERBOSE|', 1)[0]
        self.assertNotIn(';;; Loading', loaded)
        self.assertRegex(output, r'DRAW-AUTOLOADED\|(1[5-9]|[2-9][0-9])\|UNSTUBBED\|0\b')


if __name__ == '__main__':
    unittest.main()
