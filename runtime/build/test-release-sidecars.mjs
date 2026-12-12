// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from 'node:assert/strict';
import {mkdtemp,mkdir,readFile,writeFile,rm,symlink} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {dirname,join} from 'node:path';
import {createHash} from 'node:crypto';
import {gunzipSync,gzipSync,brotliDecompressSync} from 'node:zlib';
import {buildSidecars,verifySidecars,settings} from './release-sidecars.mjs';
const sha=body=>createHash('sha256').update(body).digest('hex');
const root=await mkdtemp(join(tmpdir(),'sidecars-'));
const bodies={'maxima.wasm':Buffer.from('wasm '.repeat(5000)),'share/maxima/5.50.0/a.mac':Buffer.from('a:1$\n'),'empty.txt':Buffer.alloc(0),'libecl.so':Buffer.from([0,1,2,3,255,254].concat(Array(400).fill(7)))};
let n=0;
async function fixture(){
 const artifact=join(root,'artifact'+(++n)),output=join(root,'out'+n);
 for(const [path,body] of Object.entries(bodies)){await mkdir(dirname(join(artifact,'runtime',path)),{recursive:true});await writeFile(join(artifact,'runtime',path),body);}
 const runtimeAssets=Object.entries(bodies).map(([path,body])=>({path,bytes:body.length,sha256:sha(body)}));
 await writeFile(join(artifact,'manifest.json'),JSON.stringify({schema:1,runtimeAssets}));
 return {artifact,output,runtimeAssets};
}
try {
 const {artifact,output,runtimeAssets}=await fixture();
 const description=await buildSidecars(artifact,output);
 assert.equal(description.files.length,4);
 assert.deepEqual(description.files.map(row=>row.path),Object.keys(bodies).sort());
 for(const row of description.files){
  const raw=bodies[row.path];
  assert.deepEqual(row.raw,{bytes:raw.length,sha256:sha(raw)});
  assert.deepEqual(gunzipSync(await readFile(join(output,row.gzip.path))),raw);
  assert.deepEqual(brotliDecompressSync(await readFile(join(output,row.br.path))),raw);
 }
 assert.deepEqual(description.codec.brotli,{quality:11,lgwin:24,mode:'generic'});assert.equal(settings.gzip.level,9);
 assert.equal(description.totals.rawBytes,Object.values(bodies).reduce((t,b)=>t+b.length,0));
 await verifySidecars(artifact,output);
 // Deterministic: a second build writes the same bytes and the same record.
 const again=join(root,'again');await buildSidecars(artifact,again);
 assert.equal(await readFile(join(again,'sidecars.json'),'utf8'),await readFile(join(output,'sidecars.json'),'utf8'));
 for(const row of description.files)assert.equal(sha(await readFile(join(again,row.gzip.path))),row.gzip.sha256);
 assert.equal((await readFile(join(output,description.files[0].gzip.path))).readUInt32LE(4),0,'gzip mtime is zero');

 // The raw files are never rewritten and the record names no compressed form as the raw one.
 for(const [path,body] of Object.entries(bodies))assert.deepEqual(await readFile(join(artifact,'runtime',path)),body);

 // Tampering is rejected.
 const flip=async(path)=>{const data=await readFile(path);data[data.length-5]^=1;await writeFile(path,data);};
 const t1=await fixture();await buildSidecars(t1.artifact,t1.output);
 await flip(join(t1.output,'runtime/maxima.wasm.br'));
 await assert.rejects(()=>verifySidecars(t1.artifact,t1.output),'A changed brotli sidecar must be rejected');
 const t2=await fixture();const d2=await buildSidecars(t2.artifact,t2.output);
 await writeFile(join(t2.output,'runtime/libecl.so.gz'),Buffer.from('not gzip'));
 await assert.rejects(()=>verifySidecars(t2.artifact,t2.output),'A forged gzip sidecar must be rejected');
 // A well-formed sidecar that is not the recorded file is rejected: another encoding of the same bytes, and other bytes with a forged record.
 const t2b=await fixture();const d2b=await buildSidecars(t2b.artifact,t2b.output);
 await writeFile(join(t2b.output,'runtime/libecl.so.gz'),gzipSync(bodies['libecl.so'],{level:1}));
 await assert.rejects(()=>verifySidecars(t2b.artifact,t2b.output),'Another gzip encoding of the same bytes is not the recorded file');
 const t2c=await fixture();await buildSidecars(t2c.artifact,t2c.output);
 const other=gzipSync(Buffer.from('other bytes'),{level:9});await writeFile(join(t2c.output,'runtime/libecl.so.gz'),other);
 const forged=JSON.parse(await readFile(join(t2c.output,'sidecars.json')));const row=forged.files.find(r=>r.path==='libecl.so');
 row.gzip.bytes=other.length;row.gzip.sha256=sha(other);forged.totals.gzipBytes=forged.files.reduce((n,r)=>n+r.gzip.bytes,0);
 await writeFile(join(t2c.output,'sidecars.json'),JSON.stringify(forged));
 await assert.rejects(()=>verifySidecars(t2c.artifact,t2c.output),/Decoded/,'A sidecar that decodes to other bytes is rejected even when the record names it');
 const t3=await fixture();await buildSidecars(t3.artifact,t3.output);
 await writeFile(join(t3.output,'runtime/extra.gz'),Buffer.from('x'));
 await assert.rejects(()=>verifySidecars(t3.artifact,t3.output),/holds files the record does not list|deepEqual|Expected/,'An unlisted file must be rejected');
 const t4=await fixture();await buildSidecars(t4.artifact,t4.output);
 await writeFile(join(t4.artifact,'runtime/maxima.wasm'),Buffer.from('wasm '.repeat(5000)+'!'));
 await assert.rejects(()=>verifySidecars(t4.artifact,t4.output),'Raw bytes that differ from the manifest must be rejected');
 const t5=await fixture();await buildSidecars(t5.artifact,t5.output);
 const record=JSON.parse(await readFile(join(t5.output,'sidecars.json')));record.files[0].raw.sha256='0'.repeat(64);
 await writeFile(join(t5.output,'sidecars.json'),JSON.stringify(record));
 await assert.rejects(()=>verifySidecars(t5.artifact,t5.output),'A record that disagrees with the manifest must be rejected');
 const t6=await fixture();await writeFile(join(t6.artifact,'runtime/stray.js'),'x');
 await assert.rejects(()=>buildSidecars(t6.artifact,t6.output),'A runtime file the manifest does not list must be rejected');
 const t7=await fixture();await symlink('/etc/hostname',join(t7.artifact,'runtime/link'));
 await assert.rejects(()=>buildSidecars(t7.artifact,t7.output),/Symbolic link/);
 const t8=await fixture();const m=JSON.parse(await readFile(join(t8.artifact,'manifest.json')));m.runtimeAssets[0].path='../escape';
 await writeFile(join(t8.artifact,'manifest.json'),JSON.stringify(m));
 await assert.rejects(()=>buildSidecars(t8.artifact,t8.output),/Unsafe runtime path/);
 console.log('Release sidecars: deterministic gzip-9 and brotli-11 files decode to the manifest raw bytes; tampering, extra, missing and unsafe files are rejected');
} finally { await rm(root,{recursive:true,force:true}); }
