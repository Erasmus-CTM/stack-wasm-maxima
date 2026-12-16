// SPDX-License-Identifier: AGPL-3.0-or-later
// Raw HTTPS keeps encoded body counts; fetch() would transparently decode them.
import https from 'node:https';
import {gunzipSync,brotliDecompressSync} from 'node:zlib';
import {createHash} from 'node:crypto';
import {mkdir,writeFile,readFile} from 'node:fs/promises';
// The runtime folder that GitHub Pages serves for main (PAGES_RUNTIME_BASE names another one). The decoded
// bodies are compared with the released runtime pinned in runtime/release.json: its record is fetched from the
// release and checked against the pinned hash. A difference is reported (matchesPinnedRelease), not fatal: a
// pull request that re-pins the release is built before main serves it.
const base=process.env.PAGES_RUNTIME_BASE||'https://erasmus-ctm.github.io/stack-wasm-maxima/maxima-runtime/';
const hash=body=>createHash('sha256').update(body).digest('hex');
const report={schema:1,base,measuredAt:new Date().toISOString(),passed:false,assets:[],
 toolchain:{node:process.version,zlib:process.versions.zlib,platform:process.platform,arch:process.arch},
 scope:'Read-only observation of the public GitHub Pages runtime folder. These response headers/body counts do not establish deployment of CTM gzip/Brotli sidecars. The tested sidecar negotiation is for servers/offline hosting under our control.'};
const request=(url,redirects=0)=>new Promise((resolve,reject)=>{
 const req=https.get(url,{headers:{'Accept-Encoding':'br, gzip','User-Agent':'CTM-runtime-encoding-measurement'}},res=>{
  const chunks=[];let length=0;
  res.on('data',chunk=>{length+=chunk.length;if(length>64*1024*1024){req.destroy(new Error('Public asset exceeds measurement bound'));return;}chunks.push(chunk);});
  if(res.statusCode>=300&&res.statusCode<400&&res.headers.location){res.resume();if(redirects>=5)return reject(new Error('Too many redirects'));return resolve(request(new URL(res.headers.location,url).href,redirects+1));}
  res.on('end',()=>resolve({status:res.statusCode,headers:res.headers,body:Buffer.concat(chunks)}));res.on('error',reject);
 });req.setTimeout(120000,()=>req.destroy(new Error('Public Pages request timeout')));req.on('error',reject);
});
try{
 const pin=JSON.parse(await readFile('runtime/release.json','utf8'));
 const recordUrl=`https://github.com/${pin.repository}/releases/download/${pin.tag}/${pin.record}`;
 const {status:recordStatus,body:recordBody}=await request(recordUrl);
 if(recordStatus!==200)throw new Error('release record: HTTP '+recordStatus);
 if(hash(recordBody)!==pin.recordSha256)throw new Error('release record differs from runtime/release.json');
 report.release={tag:pin.tag,record:pin.record,recordSha256:pin.recordSha256};
 const expected=new Map(JSON.parse(recordBody.toString('utf8')).runtimeFiles.map(row=>[row.path,row.raw.sha256]));
 for(const path of ['maxima.wasm','libecl.so','maxima-solve.fas']){
  const url=new URL(path,base).href,{body,headers,status}=await request(url);
  const encoding=headers['content-encoding']||'identity';
  const decoded=encoding==='gzip'?gunzipSync(body):encoding==='br'?brotliDecompressSync(body):body;
  report.assets.push({path,url,status,encoding,encodedBodyBytes:body.length,decodedBytes:decoded.length,
   encodedSha256:hash(body),decodedSha256:hash(decoded),matchesPinnedRelease:hash(decoded)===expected.get(path),headers});
  if(status!==200)throw new Error(path+': HTTP '+status);
 }
 report.passed=true;
}catch(error){report.failure=String(error);}
await mkdir('.cache/runtime-build/validation',{recursive:true});
await writeFile('.cache/runtime-build/validation/public-pages-encoding.json',JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify(report));
if(!report.passed)process.exitCode=1;
