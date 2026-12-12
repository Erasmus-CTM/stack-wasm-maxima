// SPDX-License-Identifier: AGPL-3.0-or-later
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
// The Oct 2026 inventories describe the deployed v1 site, whose Maxima share
// directory carries the deployed version spelling. An owned build names that
// directory after its own pinned Maxima version, so the closure is the same set
// of files with only that one path component retargeted.
export const DEPLOYED_SHARE_VERSION='branch_5_49_base_90_g813903d33';
export function retargetShare(path,version){
 if(!version||version===DEPLOYED_SHARE_VERSION)return path;
 if(!/^[A-Za-z0-9._]+$/.test(version))throw new Error('Unsafe Maxima version: '+version);
 return path.split('/'+DEPLOYED_SHARE_VERSION+'/').join('/'+version+'/');
}
export async function pinnedMaximaVersion(repository){
 const pins=JSON.parse(await readFile(resolve(repository,'runtime/build/pins.json'),'utf8'));
 return pins.sources.find(pin=>pin.name==='maxima').version;
}
export async function expectedRuntimePaths(repository,version){
 version??=await pinnedMaximaVersion(repository);
 const read=async path=>JSON.parse(await readFile(resolve(repository,path),'utf8'));
 const inventory=await read('measurements/2026-10-21-runtime-assets.json');
 const linked=await read('measurements/2026-10-21-runtime-dependencies.json');
 const extra=await read('measurements/2026-10-22-demo-runtime-dependencies.json');
 const observed=await read('reports/milestone-one/browser-3338304.json');
 const config=await read('runtime/build/configuration.json');
 const base='https://maxima-on-wasm.pages.dev/';
 const urls=[...inventory.groups.maximaCore,...inventory.groups.maximaOptionalModules,...linked.assets.map(a=>a.url),...extra.assets.map(a=>a.url),...observed.servedAssets.map(a=>a.url)];
 if(!urls.every(url=>url.startsWith(base)))throw new Error('Unexpected inventory origin');
 return new Set(urls.map(url=>retargetShare(url.slice(base.length),version)).filter(path=>!config.omittedRuntimePaths.includes(path)));
}
