import {readFile,writeFile,readdir,copyFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
const root=resolve(dirname(fileURLToPath(import.meta.url)),'..');
const name=process.argv[2];if(!name||!/^[a-zA-Z0-9_-]+$/.test(name))throw Error('Supply export folder name');
const base=resolve(root,'output/downloads'),folder=resolve(base,name),files=[];
async function walk(dir,prefix=''){
 for(const item of await readdir(dir,{withFileTypes:true})){
  const path=prefix+item.name;if(path==='files.json')continue;
  if(item.isSymbolicLink()||/(^|\/)(\.env[^/]*|node_modules|\.git|\.venv|__pycache__)(\/|$)/i.test(path)||/\.(db|sqlite3?|pem|key)$/i.test(path))throw Error('Excluded path: '+path);
  if(item.isDirectory())await walk(resolve(dir,item.name),path+'/');
  else{const bytes=await readFile(resolve(dir,item.name));files.push({path,bytes:bytes.length,sha256:createHash('sha256').update(bytes).digest('hex')});}
 }
}
await walk(folder);
if(!files.some(f=>f.path==='source/package-lock.json'))throw Error('Missing reproducible dependency lockfile');
for(const file of files.filter(f=>/\.(ts|tsx|mjs|json|html|txt)$/i.test(f.path))){
 const text=await readFile(resolve(folder,file.path),'utf8');
 if(/sk-(?:proj-)?[A-Za-z0-9_-]{25,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----/.test(text))throw Error('Potential credential: '+file.path);
}
await writeFile(resolve(folder,'files.json'),JSON.stringify({version:'seated-contact-v6',files},null,2));
await copyFile(resolve(folder,'index.html'),resolve(base,name+'.html'));
console.log(JSON.stringify({files:files.length,totalBytes:files.reduce((n,f)=>n+f.bytes,0),htmlBytes:files.find(f=>f.path==='index.html').bytes}));
