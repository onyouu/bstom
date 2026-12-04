import {mkdir,cp,copyFile,writeFile,readFile,readdir} from 'node:fs/promises';
import {resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {buildPortable,frontendAssets} from './build-portable-frontend.mjs';

const root=resolve(dirname(fileURLToPath(import.meta.url)),'..');
const releaseDate=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
const name=process.argv[2]||`BSTOM-frontend-${releaseDate.replaceAll('-','')}`;
if(!/^[a-zA-Z0-9_-]+$/.test(name))throw Error('Use a simple export name');
const base=resolve(root,'output/downloads'),dest=resolve(base,name),source=resolve(dest,'source');
await mkdir(dest,{recursive:false});
const info=await buildPortable(root,resolve(dest,'index.html'));
await mkdir(source,{recursive:true});
await cp(resolve(root,'src/prototype'),resolve(source,'src/prototype'),{recursive:true});
await copyFile(resolve(root,'tsconfig.prototype.json'),resolve(source,'tsconfig.prototype.json'));
await mkdir(resolve(source,'scripts'),{recursive:true});
await copyFile(resolve(root,'scripts/build-portable-frontend.mjs'),resolve(source,'scripts/build-portable-frontend.mjs'));
for(const path of await frontendAssets(root)){await mkdir(dirname(resolve(source,path)),{recursive:true});await copyFile(resolve(root,path),resolve(source,path));}
await mkdir(resolve(dest,'licenses'),{recursive:true});
for(const dep of ['react','react-dom','scheduler','lucide-react']){
 const folder=resolve(root,'node_modules',dep);const license=(await readdir(folder)).find(f=>/^license(\.txt|\.md)?$/i.test(f));
 if(!license)throw Error('Missing license: '+dep);await copyFile(resolve(folder,license),resolve(dest,'licenses',dep+'.txt'));
}
await copyFile(resolve(root,'static/assets/pastel/branding/FONT-NOTICE.txt'),resolve(dest,'licenses/FONT-NOTICE.txt'));
const versions=async names=>Object.fromEntries(await Promise.all(names.map(async name=>[name,JSON.parse(await readFile(resolve(root,'node_modules',name,'package.json'),'utf8')).version])));
const dependencies=await versions(['react','react-dom','lucide-react']);
const devDependencies=await versions(['esbuild','typescript','@types/react','@types/react-dom']);
await writeFile(resolve(source,'package.json'),JSON.stringify({name:'bstom-frontend',version:'0.4.0',private:true,type:'module',scripts:{build:'node scripts/build-portable-frontend.mjs',check:'tsc -p tsconfig.prototype.json'},dependencies,devDependencies},null,2)+'\n');
await writeFile(resolve(dest,'실행하기.cmd'),'@echo off\r\nstart "" "%~dp0index.html"\r\n');
await writeFile(resolve(dest,'읽어주세요.txt'),`BSTOM 프론트엔드 — ${releaseDate}\n\n실행 방법\n1. ZIP을 원하는 폴더에 모두 압축 해제합니다.\n2. index.html을 Chrome 또는 Edge로 열거나, 실행하기.cmd를 더블클릭합니다.\n3. 설치나 인터넷 연결 없이 화면, 이미지, 글꼴, 작은 캐릭터 동작을 사용할 수 있습니다.\n\n포함 기능\n브레인스토밍 데모, 주제/참여 친구 선택, 아이디어 보관함, 메모, 기록, 프로필, 움직임 줄이기, 장면 조정 화면(#scene-lab).\n\n데이터\n이 패키지는 예시 대화로 시작합니다. 새로 만든 기록은 실행한 브라우저의 로컬 저장소에 저장됩니다. 기존 프로젝트의 실제 기록과 개인 설정은 ZIP에 포함하지 않았습니다. 파일의 위치를 옮기거나 다른 브라우저로 열면 저장 기록의 접근 범위가 달라질 수 있습니다.\n\n대화 범위\n실제 AI 서버나 음성 서비스 연결 없이 작동하는 프론트엔드 데모입니다.\n\n소스 수정\nsource 폴더에서 Node.js 20 이상을 사용해 npm ci, npm run check, npm run build를 실행합니다. 빌드하면 상위 폴더의 index.html이 다시 생성됩니다. 일반 실행에는 Node.js가 필요 없습니다. 이미지 원본은 source/static/assets에 있습니다. 빌드할 때 해당 파일은 변경하지 않습니다.\n\nlicenses 폴더에 사용 라이브러리 및 글꼴 고지가 있습니다.\n`);
const manifest=[];
async function inventory(dir,prefix=''){
 for(const item of await readdir(dir,{withFileTypes:true})){const path=prefix+item.name;if(item.isDirectory())await inventory(resolve(dir,item.name),path+'/');else{const data=await readFile(resolve(dir,item.name));manifest.push({path,bytes:data.length,sha256:createHash('sha256').update(data).digest('hex')});}}
}
await inventory(dest);
if(manifest.some(f=>/(^|\/)(data|node_modules|\.git|\.env[^/]*)(\/|$)/i.test(f.path)&&!f.path.startsWith('source/src/prototype/data/')))throw Error('Private/runtime path in export');
await writeFile(resolve(dest,'files.json'),JSON.stringify({version:'seated-contact-v6',files:manifest},null,2));
await copyFile(resolve(dest,'index.html'),resolve(base,name+'.html'));
console.log(JSON.stringify({folder:dest,html:resolve(base,name+'.html'),...info,files:manifest.length}));
