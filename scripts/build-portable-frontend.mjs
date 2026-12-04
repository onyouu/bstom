import {build} from 'esbuild';
import {readFile,writeFile,mkdir,readdir} from 'node:fs/promises';
import {resolve,dirname,relative} from 'node:path';
import {fileURLToPath} from 'node:url';

export async function frontendAssets(root){
 const assembled=['shadow.png','tabletop.png','rim.png','chairs.png','mugs.png','papers.png','plant.png','bubbles.png','reference.png','friends-soft-v2.png','user-soft-v2.png','friends-seated-body-v6.png'];
 const paths=assembled.map(name=>`static/assets/assembled-v1/${name}`);
 for(const folder of ['branding','characters','themes'])for(const name of await readdir(resolve(root,'static/assets/pastel',folder)))if(/\.(png|webp|woff2?)$/.test(name))paths.push(`static/assets/pastel/${folder}/${name}`);
 paths.push('static/assets/pastel/decorations/books.png');
 return paths;
}
const mime=path=>path.endsWith('.woff')?'font/woff':path.endsWith('.woff2')?'font/woff2':path.endsWith('.webp')?'image/webp':'image/png';

/** Build the existing React screen into one offline HTML. Source artwork is read unchanged. */
export async function buildPortable(root,out){
 const paths=await frontendAssets(root),embedded={};
 for(const path of paths)embedded[`/${path}`]=`data:${mime(path)};base64,${(await readFile(resolve(root,path))).toString('base64')}`;
 const imageMap=Object.fromEntries(Object.entries(embedded).filter(([path])=>!path.endsWith('.woff')&&!path.endsWith('.woff2')));
 let modelPatched=false,scenePatched=false;
 const result=await build({absWorkingDir:root,entryPoints:['src/prototype/main.tsx'],bundle:true,jsx:'automatic',format:'iife',minify:true,write:false,outfile:'portable.js',legalComments:'inline',define:{'process.env.NODE_ENV':'"production"'},
  banner:{js:`const __bstomAsset=(path)=>{const assets=${JSON.stringify(imageMap)};if(!assets[path])throw Error('Missing packaged artwork: '+path);return assets[path];};`},
  plugins:[{name:'offline-artwork',setup(b){
   b.onLoad({filter:/[\\/]data[\\/]model\.ts$/},async({path})=>{
    const original=await readFile(path,'utf8');
    const contents=original.replace('=> `/static/assets/pastel/${path}`','=> __bstomAsset(`/static/assets/pastel/${path}`)').replace("'bstom.pastel.prototype.v1'","'bstom.frontend.portable.v1'");
    if(contents===original||!contents.includes('__bstomAsset'))throw Error('Portable model adapter did not match source');modelPatched=true;
    return {contents,loader:'ts',resolveDir:dirname(path)};
   });
   b.onLoad({filter:/[\\/]data[\\/]scene-layout\.ts$/},async({path})=>{
    const original=await readFile(path,'utf8');
    const contents=original.replace(/src:\s*(`[^`]*`|'[^']*'|"[^"]*")/g,(all,value)=>value.includes('/static/assets/')?`src:__bstomAsset(${value})`:all);
    if(contents===original)throw Error('Portable scene adapter did not match source');scenePatched=true;
    return {contents,loader:'ts',resolveDir:dirname(path)};
   });
   b.onLoad({filter:/\.css$/},async({path})=>{
    const contents=(await readFile(path,'utf8')).replace(/url\(["']?(\/static\/assets\/[^"')]+)["']?\)/g,(_,url)=>{if(!embedded[url])throw Error('Missing packaged CSS artwork: '+url);return `url("${embedded[url]}")`;});
    return {contents,loader:'css',resolveDir:dirname(path)};
   });
  }}]});
 if(!modelPatched||!scenePatched)throw Error('Portable adapters incomplete');
 const js=result.outputFiles.find(f=>f.path.endsWith('.js')).text.replace(/<\/script/gi,'<\\/script');
 const css=result.outputFiles.find(f=>f.path.endsWith('.css')).text.replace(/<\/style/gi,'<\\/style');
 const html=`<!doctype html>\n<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#faf9f7"><meta name="description" content="BSTOM 오프라인 프론트엔드 데모"><title>BSTOM · 생각이 자라는 원탁</title><link rel="icon" href="${embedded['/static/assets/pastel/characters/mint.png']}"><style>${css}</style></head><body><div id="root"></div><noscript>JavaScript를 활성화해 주세요.</noscript><script>${js}</script></body></html>\n`;
 await mkdir(dirname(out),{recursive:true});await writeFile(out,html);
 return {output:relative(root,out),bytes:Buffer.byteLength(html),assets:paths.length};
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const root=resolve(dirname(fileURLToPath(import.meta.url)),'..');
 console.log(await buildPortable(root,resolve(root,process.argv[2]||'../index.html')));
}
