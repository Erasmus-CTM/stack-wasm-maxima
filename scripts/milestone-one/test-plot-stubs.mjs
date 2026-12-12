// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from 'node:assert/strict';
import {MESSAGE, PROBES, checkPlotStubs, plotStubs, withPlotProbes} from './plot-stubs.mjs';
const batch = 'm1_print(ex):=1$\nprint(1)$\nm1_print(sconcat("M1META|",stackmaximaversion,"|",MAXIMA_VERSION_STR))$\n';
const probed = withPlotProbes(batch);
const lines = probed.split('\n');
assert.equal(lines.at(-2).startsWith('m1_print(sconcat("M1META|'), true, 'The probes run before the closing command');
for (const name of ['plot2d', 'plot3d', 'draw2d', 'contour_plot']) assert.ok(probed.includes('CTMPLOT|' + name + '|'), name);
assert.throws(() => withPlotProbes('print(1)$'), /no single closing/);
assert.throws(() => withPlotProbes(batch + batch), /no single closing/);
const good = Object.fromEntries(Object.keys(PROBES).map(name => [name, `["${MESSAGE}"]`]));
const stdout = Object.entries(good).map(([name, value]) => `CTMPLOT|${name}|${value}\r\n`).join('');
assert.deepEqual(checkPlotStubs(plotStubs(stdout)), good);
// A function that is undefined, loads a package, or returns normally is not the CTM message.
for (const [name, other] of [['draw2d', '[]'], ['plot2d', '["Undefined function"]'], ['plot3d', `["${MESSAGE} Also"]`], ['contour_plot', '']]) {
  assert.throws(() => checkPlotStubs({...good, [name]: other}), new RegExp(name));
}
for (const name of Object.keys(PROBES)) {
  const {[name]: removed, ...rest} = good;
  assert.throws(() => checkPlotStubs(rest), /CTM message/);
}
assert.throws(() => checkPlotStubs({...good, extra: '[]'}), /unexpected probes/);
assert.throws(() => plotStubs(stdout + stdout), /twice/);
console.log('Plot stubs: plot2d, plot3d, draw2d and contour_plot must each report exactly the CTM message; missing, extra, repeated and other messages are rejected');
