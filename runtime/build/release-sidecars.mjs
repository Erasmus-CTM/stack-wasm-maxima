// SPDX-License-Identifier: AGPL-3.0-or-later
// Pre-compressed sidecars of the released runtime files: <path>.gz (gzip -9, mtime 0) and <path>.br (brotli 11)
// beside nothing: the raw files stay exactly where they are in the runtime archive. A consumer decodes a sidecar and
// checks the decoded bytes against the raw SHA-256 of the release record; the sidecar hashes only identify the files.
//   node release-sidecars.mjs build  <artifact-dir> <output-dir>   writes <output-dir>/runtime/<path>.{gz,br} and <output-dir>/sidecars.json
//   node release-sidecars.mjs verify <artifact-dir> <output-dir>   decodes every sidecar and compares it to the manifest
import assert from 'node:assert/strict';
import {mkdir,readFile,readdir,writeFile,stat} from 'node:fs/promises';
import {dirname,join,relative,resolve} from 'node:path';
import {brotliCompressSync,brotliDecompressSync,gunzipSync,gzipSync,constants} from 'node:zlib';
import {hash} from '../compression/codec.mjs';
// gzip -9 with a zero mtime, and brotli quality 11 with the largest window the browser decoders accept in a worker (lgwin 24).
export const settings=Object.freeze({gzip:{level:9,mtime:0},brotli:{quality:11,lgwin:24,mode:'generic'}});
export function encode(body){
 const gzip=gzipSync(body,{level:settings.gzip.level});
 assert.equal(gzip.readUInt32LE(4),0,'Deterministic gzip header must have mtime zero');
 const br=brotliCompressSync(body,{params:{[constants.BROTLI_PARAM_QUALITY]:settings.brotli.quality,[constants.BROTLI_PARAM_LGWIN]:settings.brotli.lgwin,
  [constants.BROTLI_PARAM_MODE]:constants.BROTLI_MODE_GENERIC,[constants.BROTLI_PARAM_SIZE_HINT]:body.length}});
 assert.deepEqual(gunzipSync(gzip),body);assert.deepEqual(brotliDecompressSync(br),body);
 return {gzip,br};
}
const SCHEMA=1;
const safe=path=>typeof path==='string'&&path&&!path.includes('\\')&&!path.startsWith('/')&&!path.includes(':')&&path.split('/').every(part=>part&&part!=='.'&&part!=='..');
async function walk(directory){
 const found=[];
 for(const entry of await readdir(directory,{withFileTypes:true})){
  const path=join(directory,entry.name);
  assert.ok(!entry.isSymbolicLink(),'Symbolic link in the runtime: '+path);
  if(entry.isDirectory())found.push(...await walk(path));else if(entry.isFile())found.push(path);
 }
 return found;
}
async function manifestAssets(artifact){
 const manifest=JSON.parse(await readFile(join(artifact,'manifest.json')));
 assert.ok(Array.isArray(manifest.runtimeAssets)&&manifest.runtimeAssets.length>0,'The manifest lists no runtime files');
 const paths=new Set();
 for(const record of manifest.runtimeAssets){
  assert.ok(safe(record.path),'Unsafe runtime path: '+record.path);
  assert.ok(!paths.has(record.path),'Duplicate runtime path: '+record.path);paths.add(record.path);
  assert.match(record.sha256,/^[0-9a-f]{64}$/);assert.ok(Number.isSafeInteger(record.bytes)&&record.bytes>=0);
 }
 const present=(await walk(join(artifact,'runtime'))).map(path=>relative(join(artifact,'runtime'),path).split('\\').join('/'));
 assert.deepEqual(new Set(present),paths,'The runtime directory and the manifest list different files');
 return manifest.runtimeAssets;
}
export async function buildSidecars(artifact,output){
 const rows=[];
 for(const record of (await manifestAssets(artifact)).slice().sort((a,b)=>a.path<b.path?-1:1)){
  const body=await readFile(join(artifact,'runtime',record.path));
  assert.equal(body.length,record.bytes,record.path);assert.equal(hash(body),record.sha256,record.path);
  const {gzip,br}=encode(body);
  const row={path:record.path,raw:{bytes:body.length,sha256:record.sha256}};
  for(const [name,suffix,data] of [['gzip','.gz',gzip],['br','.br',br]]){
   const target=join(output,'runtime',record.path+suffix);
   await mkdir(dirname(target),{recursive:true});await writeFile(target,data);
   row[name]={path:'runtime/'+record.path+suffix,bytes:data.length,sha256:hash(data)};
  }
  rows.push(row);
 }
 const sum=key=>rows.reduce((total,row)=>total+row[key].bytes,0);
 const description={schema:SCHEMA,
  codec:{gzip:{level:settings.gzip.level,mtime:settings.gzip.mtime},brotli:{quality:settings.brotli.quality,lgwin:settings.brotli.lgwin,mode:settings.brotli.mode},
   producedWith:{node:process.version,zlib:process.versions.zlib,brotli:process.versions.brotli}},
  totals:{files:rows.length,rawBytes:sum('raw'),gzipBytes:sum('gzip'),brotliBytes:sum('br')},files:rows};
 await writeFile(join(output,'sidecars.json'),JSON.stringify(description,null,2)+'\n');
 return description;
}
export async function verifySidecars(artifact,output){
 const description=JSON.parse(await readFile(join(output,'sidecars.json')));
 assert.equal(description.schema,SCHEMA);
 const assets=await manifestAssets(artifact);
 assert.deepEqual(description.files.map(row=>row.path),assets.map(row=>row.path).sort(),'Sidecars must cover exactly the runtime files');
 const expected=new Map(assets.map(row=>[row.path,row]));
 const listed=new Set();
 for(const row of description.files){
  const record=expected.get(row.path);
  assert.deepEqual(row.raw,{bytes:record.bytes,sha256:record.sha256},row.path);
  const raw=await readFile(join(artifact,'runtime',row.path));
  assert.equal(raw.length,record.bytes,'Raw size differs from the manifest: '+row.path);assert.equal(hash(raw),record.sha256,'Raw bytes differ from the manifest: '+row.path);
  for(const [name,suffix,decode] of [['gzip','.gz',gunzipSync],['br','.br',brotliDecompressSync]]){
   assert.equal(row[name].path,'runtime/'+row.path+suffix);listed.add(row[name].path);
   const data=await readFile(join(output,row[name].path));
   assert.equal(data.length,row[name].bytes,row[name].path);assert.equal(hash(data),row[name].sha256,row[name].path);
   const decoded=decode(data);
   assert.equal(decoded.length,record.bytes,'Decoded size differs: '+row[name].path);assert.equal(hash(decoded),record.sha256,'Decoded bytes differ: '+row[name].path);
  }
 }
 const onDisk=(await walk(join(output,'runtime'))).map(path=>relative(output,path).split('\\').join('/'));
 assert.deepEqual(new Set(onDisk),listed,'The sidecar directory holds files the record does not list');
 const sum=key=>description.files.reduce((total,row)=>total+row[key].bytes,0);
 assert.deepEqual(description.totals,{files:description.files.length,rawBytes:sum('raw'),gzipBytes:sum('gzip'),brotliBytes:sum('br')});
 return description;
}
if(process.argv[1]&&resolve(process.argv[1])===resolve(new URL(import.meta.url).pathname)){
 const [command,artifact,output]=process.argv.slice(2);
 assert.ok(['build','verify'].includes(command)&&artifact&&output,'usage: release-sidecars.mjs build|verify <artifact-dir> <output-dir>');
 const description=command==='build'?await buildSidecars(resolve(artifact),resolve(output)):await verifySidecars(resolve(artifact),resolve(output));
 console.log(command,JSON.stringify(description.totals));
}
