// Author the seated raster artwork as skinned Rive meshes. No runtime scripts.
import {readFile,writeFile,mkdir,copyFile} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import path from 'node:path';
const meta=JSON.parse(await readFile('design/rive/assets.json','utf8'));
const layout=JSON.parse(await readFile('src/prototype/data/scene-layout.json','utf8'));
let next=100;const id=()=>`0:${next++}`;const n=x=>Number(x.toFixed(4));
const assets=Object.fromEntries(Object.keys(meta).map(k=>[k,id()]));
const vm=id(),vmi=id(),machine=id(),artboard=id(),artStyle=id();
const props={};const properties=[],defaults=[];
function property(name,value=0){const p=id();props[name]=p;properties.push(`<ViewModelPropertyNumber name="${name}" id="${p}"/>`);defaults.push(`<ViewModelInstanceNumber propertyValue="${value}" viewModelPropertyId="${p}"/>`);return p;}
const bind=(name,key)=>`<DataBindContext sourcePathIds="${vm}-${props[name]}" propertyKey="${key}"/>`;
const condition=(name,value)=>`<TransitionViewModelCondition opValue="equal"><TransitionPropertyViewModelComparator><BindablePropertyNumber><DataBindContext sourcePathIds="${vm}-${props[name]}" propertyKey="636"/></BindablePropertyNumber></TransitionPropertyViewModelComparator><TransitionValueNumberComparator value="${value}"/></TransitionViewModelCondition>`;
const actors=layout.actors;
const timelines=[],layers=[],bones=[];
function track(object,key,frames){return `<KeyedObject objectId="${object}"><KeyedProperty propertyKey="${key}">${frames.map(([frame,value])=>`<KeyFrameDouble frame="${frame}" value="${n(value)}" interpolationType="cubic"><CubicEaseInterpolator x1="0.35" y1="0" x2="0.65" y2="1"/></KeyFrameDouble>`).join('')}</KeyedProperty></KeyedObject>`;}
function timeline(name,duration,tracks){const a=id();const loop=/_React$|_Gesture$|userArm_2$/.test(name)?'oneShot':'loop';timelines.push(`<LinearAnimation name="${name}" id="${a}" fps="60" duration="${duration}" loopValue="${loop}">${tracks.join('')}</LinearAnimation>`);return a;}
function layer(name,animations,prop){const states=animations.map(()=>id());layers.push(`<StateMachineLayer name="${name}" id="${id()}"><EntryState x="0" y="0"><StateTransition stateToId="${states[0]}"/></EntryState><AnyState x="0" y="-180">${prop?states.map((s,i)=>`<StateTransition stateToId="${s}" duration="180">${condition(prop,i)}</StateTransition>`).join(''):''}</AnyState><ExitState x="900" y="-180"/>${states.map((s,i)=>`<AnimationState id="${s}" x="${180+i*190}" y="${i%2*160}" animationId="${animations[i]}" reset="true"/>`).join('')}</StateMachineLayer>`);}
function varint(v){const b=[];while(v>127){b.push((v&127)|128);v>>>=7;}b.push(v);return b;}
function mesh(name,verts,triangles,boneList){const used=[...new Set(triangles.flat())],map=new Map(used.map((v,i)=>[v,i]));const bytes=Buffer.from(triangles.flatMap(t=>t.flatMap(v=>varint(map.get(v))))).toString('base64');
 return `<Image name="${name}" assetId="${assets[name.split('_')[0]]}" originX="0" originY="0" id="${id()}"><Mesh name="${name}Mesh" triangleIndexBytes="${bytes}" id="${id()}">${used.map(v=>{const p=verts[v];return `<MeshVertex x="${n(p.x)}" y="${n(p.y)}" u="${n(p.u)}" v="${n(p.v)}"><Weight values="${p.values}" indices="${p.indices}"/></MeshVertex>`;}).join('')}<Skin tx="0" ty="0" name="${name}Skin">${boneList.map(b=>`<Tendon boneId="${b.id}" tx="${n(b.x)}" ty="${n(b.y)}" name="${b.name}"/>`).join('')}</Skin></Mesh></Image>`;
}
const actorLayers={};const manifest={width:900,height:650,actors:{},assets:meta};
for(const [name,a] of Object.entries(actors)){
 const m=meta[name],scale=a.w/m.width,h=m.height*scale;
 const point=([x,y])=>[a.x+(x-m.left)*scale,a.y+(y-m.top)*scale];
 const pivot=[a.x+a.w*.5,a.y+h];
 const body={id:id(),x:pivot[0],y:pivot[1],name:`${name}Body`,role:'body'};
 const features=[...a.eyes.map((p,i)=>({role:`eye${i}`,p,r:[17,26]})),...(a.mouth?[{role:'mouth',p:a.mouth,r:[27,23]}]:[]),...(a.leaf?[{role:'leaf',p:a.leaf,r:[72,73]}]:[])].map(f=>{const [x,y]=point(f.p);return {...f,id:id(),x,y,name:`${name}_${f.role}`,rx:f.r[0]*scale,ry:f.r[1]*scale};});
 const all=[body,...features];
 property(`${name}Mode`);property(`${name}React`);property(`${name}Visible`,1);property(`${name}Look`);
 const children=features.map(f=>{
  const extra=f.role.startsWith('eye')?(()=>{const cv=id();bones.push(`<DataConverterRangeMapper minInput="-1" maxInput="1" minOutput="${n(f.x-body.x-1.5)}" maxOutput="${n(f.x-body.x+1.5)}" name="${f.name}Gaze" id="${cv}"/>`);return `<DataBindContext sourcePathIds="${vm}-${props[`${name}Look`]}" propertyKey="90" converterId="${cv}"/>`;})():'';
  return `<RootBone name="${f.name}" id="${f.id}" x="${n(f.x-body.x)}" y="${n(f.y-body.y)}" length="0">${extra}</RootBone>`;
 }).join('');
 bones.push(`<RootBone name="${body.name}" id="${body.id}" x="${n(body.x)}" y="${n(body.y)}" length="0">${children}</RootBone>`);
 const divisions=48,verts=[];
 for(let row=0;row<=divisions;row++)for(let col=0;col<=divisions;col++){
  const u=col/divisions,v=row/divisions,x=a.x+u*a.w,y=a.y+v*h;
  const weights=features.map((f,i)=>({i:i+2,w:Math.max(0,1-Math.pow(((x-f.x)/f.rx)**2+((y-f.y)/f.ry)**2,1.3))})).filter(f=>f.w>0).sort((a,b)=>b.w-a.w).slice(0,2);
  const sum=weights.reduce((s,w)=>s+w.w,0);if(sum>1)for(const w of weights)w.w/=sum;
  const featureWeights=weights.map(w=>({...w,value:Math.round(w.w*255)}));
  let left=255-featureWeights.reduce((s,w)=>s+w.value,0);if(left<0){featureWeights[0].value+=left;left=0;}
  const ws=[{i:1,value:left},...featureWeights].filter(w=>w.value>0);
  let values=0,indices=0;ws.forEach((w,i)=>{values+=w.value*2**(8*i);indices+=w.i*2**(8*i);});
  verts.push({x,y,u,v,values,indices});
 }
 const parts={back:[],front:[]};
 for(let row=0;row<divisions;row++)for(let col=0;col<divisions;col++){
  const i=row*(divisions+1)+col;for(const t of [[i,i+1,i+divisions+2],[i,i+divisions+2,i+divisions+1]]){
   const x=t.reduce((s,j)=>s+verts[j].x,0)/3,y=t.reduce((s,j)=>s+verts[j].y,0)/3;
   parts[row>=Math.round((a.contact-a.y)/h*divisions)?'back':'front'].push(t);
  }
 }
 actorLayers[name]={};for(const [part,tris] of Object.entries(parts))if(tris.length)actorLayers[name][part]=`<Node name="${name}_${part}" id="${id()}">${bind(`${name}Visible`,18)}${mesh(`${name}_${part}`,verts,tris,all)}</Node>`;
 const mouth=features.find(f=>f.role==='mouth'),leaf=features.find(f=>f.role==='leaf');
 const modes=[];
 for(let mode=0;mode<5;mode++){
  const dur=mode===2?100:mode===4?120:240;
  const amount=mode===2?.009:mode===1?.005:mode===3?-.008:0;
  const tracks=[track(body.id,15,[[0,0],[dur*.25,amount],[dur*.6,-amount*.35],[dur,0]]),track(body.id,17,[[0,1],[dur*.5,mode===2?1.006:1.003],[dur,1]])];
  if(mouth)tracks.push(track(mouth.id,17,mode===2?[[0,.75],[10,1.13],[21,.8],[30,1.1],[44,.8],[58,1.12],[74,.75],[86,1.08],[100,1]]:[[0,1],[dur,1]]));
  modes.push(timeline(`${name}_${['Idle','Listening','Speaking','Thinking','Writing'][mode]}`,dur,tracks));
 }
 layer(`${name} posture`,modes,`${name}Mode`);
 if(a.eyes.length){const dur=252+Object.keys(actors).indexOf(name)*41,blink=features.filter(f=>f.role.startsWith('eye')).map(f=>track(f.id,17,[[0,1],[dur-17,1],[dur-12,.045],[dur-8,.045],[dur-2,1],[dur,1]]));layer(`${name} blink`,[timeline(`${name}_Blink`,dur,blink)]);}
 if(leaf)layer(`${name} expression`,[timeline(`${name}_Rest`,110,[track(leaf.id,15,[[0,0],[110,0]])]),timeline(`${name}_React`,110,[track(leaf.id,15,[[0,0],[22,-.05],[44,.06],[78,0],[110,0]])])],`${name}React`);
 manifest.actors[name]={x:a.x,y:a.y,width:a.w,height:h,bones:all.map(b=>b.name),layers:Object.keys(actorLayers[name]),modes:['idle','listening','speaking','thinking','writing']};
}
function image(name,x,y,w,h,rotation=0){const m=meta[name];return `<Image assetId="${assets[name]}" name="${name}" id="${id()}" x="${x}" y="${y}" originX="0" originY="0" scaleX="${w/m.width}" scaleY="${(h??w*m.height/m.width)/m.height}" rotation="${rotation}"/>`;}
// One owner per arm rotation: separate painted pieces rotate rigidly at the shoulder.
// Contact arms stay fixed; the white user's single arm belongs only to its mode layer.
const sceneLayers=layout.layers.map(item=>{
 if(item.kind)return actorLayers[item.name][item.kind]||'';
 const {name,x,y,w,owner}=item;
 if(!item.pivot)return owner?`<Node name="${name} visibility">${bind(`${owner}Visible`,18)}${image(name,x,y,w)}</Node>`:image(name,x,y,w);
 const h=w*meta[name].height/meta[name].width,px=w*item.pivot[0],py=h*item.pivot[1],node=id();
 if(owner==='user'){
  const animations=[0,1,2,3,4].map(mode=>timeline(`userArm_${mode}`,120,[track(node,15,mode===4?[[0,0],[18,-.025],[36,.018],[54,-.025],[78,.018],[100,0],[120,0]]:mode===2?[[0,0],[30,-.12],[60,-.08],[95,0],[120,0]]:[[0,0],[120,0]])]));
  layer('user arm sole owner',animations,'userMode');
 }else if(name.endsWith('Arm1')&&owner!=='mint'){
  const direction=owner==='pink'?1:-1;
  layer(`${name} sole owner`,[timeline(`${name}_Contact`,110,[track(node,15,[[0,0],[110,0]])]),timeline(`${name}_Gesture`,110,[track(node,15,[[0,0],[30,.07*direction],[58,.035*direction],[84,0],[110,0]])])],`${owner}React`);
 }
 return `<Node name="${name} shoulder" id="${node}" x="${x+px}" y="${y+py}">${bind(`${owner}Visible`,18)}${image(name,-px,-py,w)}</Node>`;
}).reverse().join('\n');
const source=`<Rive version="1" kind="fragment">
${Object.entries(assets).map(([name,aid])=>`<ImageAsset name="${name}" file="assets/${name}.png" id="${aid}"/>`).join('\n')}
${bones.filter(s=>s.startsWith('<DataConverter')).join('\n')}
<ViewModel name="BSTOMScene" id="${vm}" defaultInstanceId="${vmi}">${properties.join('')}<ViewModelInstance name="Default" exports="true" id="${vmi}">${defaults.join('')}</ViewModelInstance></ViewModel>
<Artboard name="BSTOM Roundtable" id="${artboard}" styleId="${artStyle}" width="900" height="650" defaultStateMachineId="${machine}" viewModelId="${vm}" viewModelInstanceId="${vmi}">
<LayoutComponentStyle name="Fixed illustration coordinates" id="${artStyle}"/>
<Fill name="White background"><SolidColor colorValue="FFFFFFFF"/></Fill>
${sceneLayers}
<Shape name="Floor shadow" x="506" y="485"><Ellipse width="710" height="240"/><Fill><SolidColor colorValue="12B5A1C2"/></Fill></Shape>
${bones.filter(s=>s.startsWith('<RootBone')).join('\n')}
<StateMachine name="Conversation" id="${machine}">${layers.join('\n')}</StateMachine>
${timelines.join('\n')}
</Artboard></Rive>`;
await writeFile('design/rive/scene.rml',source);
await writeFile('design/rive/rive.yaml','name: bstom-roundtable\nmain: BSTOM Roundtable\n');
await writeFile('design/rive/rig-manifest.json',JSON.stringify(manifest,null,2));
await writeFile('src/prototype/data/scene-assets.json',JSON.stringify(meta,null,2));
const exe=process.env.RIVE_CLI||path.join(process.env.USERPROFILE,'.rive/versions/1.5.1/rive.exe');
for(const args of [['design/rive','--verify'],['inspect','design/rive','--summary'],['design/rive','--once']]){const r=spawnSync(exe,args,{encoding:'utf8'});console.log(r.stdout,r.stderr);if(r.status!==0)process.exit(r.status||1);}
await mkdir('static/assets/rive',{recursive:true});
await copyFile('design/rive/build/bstom-roundtable.riv','static/assets/rive/bstom-roundtable.riv');
await copyFile('node_modules/@rive-app/canvas/rive.wasm','static/assets/rive/rive.wasm');
for(const name of Object.keys(meta))await copyFile(`design/rive/assets/${name}.png`,`static/assets/rive/${name}.png`);
console.log('Real Rive asset built and copied to static/assets/rive.');
