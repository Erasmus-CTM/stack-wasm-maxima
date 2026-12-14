// SPDX-License-Identifier: AGPL-3.0-or-later
import { createServer } from 'node:http';
import { readFile, writeFile, mkdir, stat } from 'node:fs/promises';
import { dirname, resolve, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { chromium } from 'playwright';
import { loadOwnedRuntime } from '../../runtime/build/runtime-source.mjs';
import { retargetShare } from '../../runtime/build/inventory.mjs';
import { withPlotProbes, plotStubs, checkPlotStubs } from './plot-stubs.mjs';
import { requireCompiledEntryReads } from './result.mjs';
import { checkPinned, informationalDrift } from './pinned-drift.mjs';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const out = join(root, 'test-results/milestone-one');
const cache = join(root, '.cache/maxima-runtime');
await mkdir(out, { recursive: true });
await mkdir(cache, { recursive: true });
const lock = JSON.parse(await readFile(join(root, 'measurements/2026-10-21-runtime-assets.json')));
const preparedBytes = await readFile(join(out, 'prepared.json'));
const prepared = JSON.parse(preparedBytes);
const compiledInputs = process.env.CTM_PRECOMPILED_PROBE_INDEX
  ? await (await import('../../runtime/precompiled/probe-inputs.mjs')).compiledProbeInputs(
      process.env.CTM_PRECOMPILED_PROBE_INDEX, preparedBytes) : null;
const supplement = JSON.parse(await readFile(join(root, 'measurements/2026-10-21-runtime-dependencies.json')));
const runtimeURLs = [...lock.groups.maximaCore, ...lock.groups.maximaOptionalModules, ...supplement.assets.map(asset => asset.url)];
const allAssets = [...lock.assets, ...supplement.assets];
const expected = new Map(runtimeURLs.map(url => [new URL(url).pathname, allAssets.find(asset => asset.url === url)]));
const owned = await loadOwnedRuntime(process.env.CTM_MAXIMA_RUNTIME_SOURCE, root);
if (owned) {
  for (const pathname of expected.keys()) if (!owned.records.has(retargetShare(pathname, owned.maximaVersion))&&!owned.omittedRuntimePaths.includes(pathname.slice(1))) throw new Error('Missing required owned runtime file: ' + pathname);
  expected.clear();
  for (const [pathname, record] of owned.records) expected.set(pathname, record);
}
// The owned no-gnuplot runtime carries the plotting stubs; its session must answer every plotting probe with their message.
const stubbed = Boolean(owned?.startup.includes('CTM plotting unavailable; use JSXGraph.'));
const served = new Map();
const declaredPaths = new Set();
const requestedPaths = new Set();
const hash = data => createHash('sha256').update(data).digest('hex');
const errors = [];
const drift = [];
const informational = informationalDrift();
async function resource(pathname) {
  const known = expected.get(pathname);
  if (owned && !known) throw new Error("Owned runtime file lacks a manifest hash: " + pathname);
  if (!known && !declaredPaths.has(pathname)) throw new Error('Unapproved runtime path: ' + pathname);
  if (pathname.includes('..') || pathname.includes('\\')) throw new Error('Unsafe path');
  const path = join(owned ? owned.root : cache, pathname.slice(1));
  let data;
  try { data = await readFile(path); }
  catch (error) {
    if (owned || error.code !== 'ENOENT') throw error;
    const url = new URL(pathname, lock.deployment.maximaBaseURL).href;
    const response = await fetch(url, { signal: AbortSignal.timeout(30000) });
    if (!response.ok) throw new Error(url + ': HTTP ' + response.status);
    data = Buffer.from(await response.arrayBuffer());
    await mkdir(dirname(path), { recursive: true });
    await writeFile(path, data);
  }
  const digest = hash(data);
  const pin = checkPinned({ pathname, known, digest, bytes: data.length, owned: Boolean(owned), informational, drift });
  served.set(pathname, { path: pathname, url: owned ? null : new URL(pathname, lock.deployment.maximaBaseURL).href,
    ...(owned ? {runtimeBuild:owned.provenance.kind} : {}),
    fileBytes: data.length, sha256: digest, pinVerified: pin.pinVerified,
    ...(pin.drift ? { pinnedSha256: pin.drift.pinnedSha256 } : {}) });
  return data;
}
await Promise.all([...expected.keys()].map(resource));
// The pinned upstream share index declares startup files outside share/maxima,
// including share/info/maxima-index.lisp. Admit only its declared resource URLs.
const shareIndexSource = (await resource('/share_files.js')).toString('utf8');
for (const match of shareIndexSource.matchAll(/FS\.createLazyFile\('([^']*)',\s*'([^']*)',\s*'([^']*)'/g)) {
  const target = new URL(match[3], lock.deployment.maximaBaseURL);
  if (target.origin !== new URL(lock.deployment.maximaBaseURL).origin) throw new Error('Foreign share resource');
  declaredPaths.add(target.pathname);
}
if (!declaredPaths.has('/share/info/maxima-index.lisp')) throw new Error('Could not parse pinned share-file declarations');

const client = await readFile(join(root, 'scripts/milestone-one/client.js'));
const worker = await readFile(join(root, 'scripts/milestone-one/worker.js'));
const html = Buffer.from('<!doctype html><meta charset="utf-8"><title>CTM STACK Wasm dependency check</title><pre id="status">Ready to test the backend dependency.</pre><script src="/m1-client.js"></script>');
const server = createServer(async (request, response) => {
  try {
    const path = decodeURIComponent(new URL(request.url, 'http://localhost').pathname);
    if (path === '/favicon.ico') { response.writeHead(204); response.end(); return; }
    if (!['/', '/m1-client.js', '/m1-worker.js'].includes(path)) requestedPaths.add(path);
    let data = path === '/' ? html : path === '/m1-client.js' ? client : path === '/m1-worker.js' ? worker : await resource(path);
    const type = path.endsWith('.wasm') ? 'application/wasm'
      : path.endsWith('.js') ? 'application/javascript'
      : path === '/' ? 'text/html; charset=utf-8' : 'application/octet-stream';
    const headers = { 'Content-Type': type, 'Cross-Origin-Opener-Policy': 'same-origin',
      'Cross-Origin-Embedder-Policy': 'require-corp', 'Cross-Origin-Resource-Policy': 'same-origin',
      'Cache-Control': 'no-store', 'Accept-Ranges': 'bytes' };
    let status = 200;
    if (request.headers.range) {
      const range = /^bytes=(\d+)-(\d*)$/.exec(request.headers.range);
      if (!range) throw new Error('Unsupported byte range');
      const start = Number(range[1]), end = range[2] ? Number(range[2]) : data.length - 1;
      if (start > end || end >= data.length) {
        response.writeHead(416, { ...headers, 'Content-Range': 'bytes */' + data.length }); response.end(); return;
      }
      headers['Content-Range'] = 'bytes ' + start + '-' + end + '/' + data.length;
      data = data.subarray(start, end + 1); status = 206;
    }
    headers['Content-Length'] = data.length;
    response.writeHead(status, headers);
    response.end(request.method === 'HEAD' ? undefined : data);
  } catch (error) {
    errors.push({ path: request.url, error: String(error.stack || error) });
    response.writeHead(500, { 'Content-Type': 'text/plain' }); response.end(String(error));
  }
});
await new Promise(resolveListen => server.listen(0, '127.0.0.1', resolveListen));
const address = 'http://127.0.0.1:' + server.address().port;
let browser;
try {
  browser = await chromium.launch({ headless: true });
  for (const version of prepared.versions) {
    const compiled = compiledInputs?.get(version.stackRevision);
    requestedPaths.clear(); errors.length = 0;
    const context = await browser.newContext();
    const page = await context.newPage();
    const consoleLines = [];
    page.on('console', message => consoleLines.push(message.type() + ': ' + message.text()));
    page.on('pageerror', error => consoleLines.push('pageerror: ' + error.stack));
    let result;
    try {
      await page.goto(address);
      result = await page.evaluate(({ files, batch, served }) => window.runMilestoneOne({ files, batch, served }),
        { files: compiled?.files || version.files, batch: (owned?.startup||'')+(stubbed ? withPlotProbes(version.batch) : version.batch),
          served: owned ? [...expected.keys()] : null });
    } catch (error) { result = { ok: false, error: String(error.stack || error), stdout: '' }; }
    if (owned) result.runtimeBuild = owned.provenance;
    if (stubbed) {
      try { result.plotStubs = checkPlotStubs(plotStubs(result.stdout || '')); }
      catch (error) { result.plotStubs = plotStubs(result.stdout || ''); if (result.ok) { result.ok = false; result.error = String(error.message); } }
    }
    result.browser = browser.version();
    result.stackRevision = version.stackRevision;
    result.sourceRevision = process.env.GITHUB_SHA || execFileSync('git', ['rev-parse', 'HEAD'], { cwd: root, encoding: 'utf8' }).trim();
    result.runtimeAdapters = ['regular-file FIONREAD', 'reuse MEMFS ENOENT error objects', 'separate interrupt control buffer', 'three injected mid-input interrupt checks'];
    result.scope = 'Direct official answer tests in a fresh worker per STACK revision; selected cases share the session';
    result.files = (compiled?.files || version.files).map(({ content, ...record }) => record);
    if (compiled) {
      result.compiledStack = compiled.compiledStack;
      result.compiledManifestSha256 = compiled.manifestSha256;
      requireCompiledEntryReads(result);
    }
    result.servedAssets = [...served.values()].filter(asset => requestedPaths.has(asset.path));
    result.prefetchedAssets = [...served.values()].filter(asset => !requestedPaths.has(asset.path));
    result.serverErrors = [...errors];
    result.deployedDrift = [...drift];
    await writeFile(join(out, 'browser-' + version.stackRevision.slice(0, 7) + '.json'), JSON.stringify(result, null, 2) + '\n');
    await writeFile(join(out, 'console-' + version.stackRevision.slice(0, 7) + '.log'), consoleLines.join('\n') + '\n');
    await page.screenshot({ path: join(out, 'browser-' + version.stackRevision.slice(0, 7) + '.png'), fullPage: false }).catch(() => {});
    console.log(JSON.stringify({ stackRevision: version.stackRevision, ok: result.ok,
      readyMs: result.readyMs, totalMs: result.totalMs, error: result.error }));
    await context.close();
  }
} finally {
  if (browser) await browser.close();
  await new Promise(resolveClose => server.close(resolveClose));
}
