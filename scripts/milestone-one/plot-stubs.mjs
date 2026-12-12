// SPDX-License-Identifier: AGPL-3.0-or-later
// The owned runtime has no gnuplot. Every Maxima plotting entry point that STACK authors can reach must stop with the CTM
// message instead of loading anything, returning a noun form or starting a plot. The probes run inside the m1 session of the
// owned runtime (after the STACK library has loaded, before the closing M1META line) and report one marker line each.
export const MESSAGE = 'CTM plotting unavailable; use JSXGraph.';
export const PROBES = Object.freeze({
  plot2d: 'plot2d(sin(x),[x,0,1])',
  plot3d: 'plot3d(x*y,[x,0,1],[y,0,1])',
  draw2d: 'draw2d(explicit(x,x,0,1))',
  contour_plot: 'contour_plot(x*y,[x,0,1],[y,0,1])',
});
const probeLine = (name, call) => `block([ctm_plot_r],ctm_plot_r:errcatch(${call}),m1_print(sconcat("CTMPLOT|${name}|",string(error))))$`;
export function withPlotProbes(batch) {
  const closing = batch.match(/^m1_print\(sconcat\("M1META\|.*$/m);
  if (!closing || batch.split(closing[0]).length !== 2) throw new Error('The m1 batch has no single closing M1META command');
  const lines = Object.entries(PROBES).map(([name, call]) => probeLine(name, call)).join('\n');
  return batch.replace(closing[0], lines + '\n' + closing[0]);
}
export function plotStubs(stdout) {
  const found = {};
  for (const match of stdout.matchAll(/^CTMPLOT\|([a-z0-9_]+)\|(.*)$/gm)) {
    if (Object.hasOwn(found, match[1])) throw new Error('Plot probe reported twice: ' + match[1]);
    found[match[1]] = match[2].replace(/\r$/, '');
  }
  return found;
}
export function checkPlotStubs(stubs) {
  const expected = `["${MESSAGE}"]`;
  const problems = Object.keys(PROBES).filter(name => stubs[name] !== expected);
  if (problems.length || Object.keys(stubs).length !== Object.keys(PROBES).length) {
    throw new Error('Plotting must stop with the CTM message: ' + (problems.map(name => name + ' gave ' + JSON.stringify(stubs[name] ?? null)).join('; ') || 'unexpected probes'));
  }
  return stubs;
}
