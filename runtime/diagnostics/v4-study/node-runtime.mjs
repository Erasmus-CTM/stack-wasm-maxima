// SPDX-License-Identifier: AGPL-3.0-or-later
// Replacement for ctm-stack's native/node-runtime.mjs in the v4 study. The ctm-stack loader admits only its own pinned runtime-v3
// package; this one opens any owned runtime artifact (manifest.json + runtime/) with any STACK source tree, and verifies the
// manifest hashes. Everything else (direct-runtime.js, node-session.mjs, node-worker.mjs, startup.mjs) is ctm-stack's, unchanged.
//   RT  directory with manifest.json and runtime/
//   STK directory with stack/maxima/ (a STACK checkout)
import fs from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {isMainThread} from 'node:worker_threads';
import vm from 'node:vm';
import {startup} from './startup.mjs';
import './direct-runtime.js';

export const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');
async function checkedFile(root, record) {
  const name = record.path;
  if (!name || name.includes('\\') || name.startsWith('/') || name.split('/').some(p => !p || p === '.' || p === '..')) throw new Error('Unsafe runtime path');
  const bytes = await fs.readFile(path.join(root, name));
  if (bytes.length !== record.bytes || sha256(bytes) !== record.sha256) throw new Error('Runtime hash mismatch: ' + name);
  return new Uint8Array(bytes);
}
export async function loadPackage(_root) {
  const rt = process.env.RT, stk = process.env.STK;
  const manifest = JSON.parse(await fs.readFile(path.join(rt, 'manifest.json')));
  const bytes = new Map();
  for (const record of manifest.runtimeAssets) bytes.set(record.path, await checkedFile(path.join(rt, 'runtime'), record));
  const stackFiles = [];
  const walk = async dir => {
    for (const entry of await fs.readdir(path.join(stk, dir), {withFileTypes: true})) {
      const rel = dir + '/' + entry.name;
      if (entry.isDirectory()) await walk(rel);
      else if (/\.(mac|lisp)$/.test(entry.name)) stackFiles.push({path: rel, bytes: new Uint8Array(await fs.readFile(path.join(stk, rel)))});
    }
  };
  await walk('stack/maxima');
  stackFiles.sort((a, b) => a.path < b.path ? -1 : 1);
  const classified = await fs.readFile(new URL('./classified-errcatch.lisp', import.meta.url), 'utf8');
  const version = /stackmaximaversion:(\d+)/.exec(await fs.readFile(path.join(stk, 'stack/maxima/stackmaxima.mac'), 'utf8'))[1];
  const spec = {runtimeAssets: manifest.runtimeAssets, startup: startup(manifest.startupAdapter.content, classified),
    manifest: {stackRevision: process.env.STKREV || 'study', stackLibraryVersion: version, runtimeAssets: manifest.runtimeAssets}};
  return {spec, bytes, stackFiles, packageHash: 'study'};
}

// From here on: ctm-stack native/node-runtime.mjs, unchanged.
let opened = false;
export async function openNode(root, {onOutput, gcFreeSpaceDivisor} = {}) {
  if (isMainThread || opened) throw new Error('Each Maxima runtime requires a fresh dedicated Node worker');
  opened = true;
  const loaded = await loadPackage(root);
  const {spec, bytes, stackFiles} = loaded;
  const coreHash = sha256(await fs.readFile(new URL('./direct-runtime.js', import.meta.url)));
  // A worker is the lifetime/deadline boundary. A vm context is not a sandbox
  // for trusted author code and adds costly crossings at Emscripten imports.
  const context = globalThis;
  // Study only: STUDY_TRACE_OPENS=<file> appends the path of every file the runtime reads for the first time (one path per line).
  // The runtime's file system is the Emscripten one: the browser fetches a lazily mounted file when it is first read, not when it is opened.
  if (process.env.STUDY_TRACE_OPENS) {
    const seen = new Set();
    let held;
    Object.defineProperty(globalThis, 'FS', {configurable: true, get: () => held, set(value) {
      held = value;
      if (value && typeof value.read === 'function' && !value.read.traced) {
        const original = value.read;
        value.read = function (stream, ...rest) {
          const name = stream && stream.path;
          if (typeof name === 'string' && !seen.has(name)) { seen.add(name); fs.appendFile(process.env.STUDY_TRACE_OPENS, name + '\n').catch(() => {}); }
          return original.call(this, stream, ...rest);
        };
        value.read.traced = true;
      }
    }});
  }
  Object.assign(context, {
    // The upstream loader's Node branch needs only readFileSync. Every read is
    // served from the verified inventory, including dynamic module reads.
    __dirname: '/', __filename: '/maxima.js', module: {exports: {}},
    require(name) {
      if (name !== 'fs') throw new Error('Unexpected runtime import: ' + name);
      return {readFileSync(filename, encoding) {
        const key = String(filename).replace(/^\//, '');
        const value = bytes.get(key);
        if (!value) throw new Error('Runtime read outside verified inventory: ' + key);
        return encoding ? new TextDecoder().decode(value) : value;
      }};
    }});
  context.self = context;
  context.location = {origin: '', href: '/maxima.js'};
  const execute = name => {
    if (!['maxima_thread.js', 'maxima.js', 'share_files.js'].includes(name) || !bytes.has(name)) throw new Error('Unexpected runtime script: ' + name);
    vm.runInThisContext(new TextDecoder().decode(bytes.get(name)), {filename: name});
  };
  const session = await globalThis.CTMMaximaDirect.open({scope: context, execute, bytes,
    manifest: spec.manifest, stackFiles, startup: spec.startup, onOutput, gcFreeSpaceDivisor});
  session.packageHash = loaded.packageHash;
  session.adapterHash = coreHash;
  session.heapBytes = () => context.HEAPU8.buffer.byteLength;
  return session;
}

// No CLI and no Lisp endpoint. The supervised runner is the process boundary.
