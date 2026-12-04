import sharp from 'sharp';
import {mkdir,copyFile,writeFile} from 'node:fs/promises';
import path from 'node:path';
const dest='design/rive/assets';
await mkdir(dest,{recursive:true});
const character='design/rive-source/seated-parts-v2.png';
const furniture='design/rive-source/furniture.png';
await mkdir('design/rive-source',{recursive:true});
const meta={};
async function sprite(name,file,rect) {
  const raw=await sharp(file).extract(rect).ensureAlpha().raw().toBuffer({resolveWithObject:true});
  let x1=raw.info.width,y1=raw.info.height,x2=0,y2=0;
  for(let y=0;y<raw.info.height;y++)for(let x=0;x<raw.info.width;x++)if(raw.data[(y*raw.info.width+x)*4+3]>16){x1=Math.min(x1,x);x2=Math.max(x2,x);y1=Math.min(y1,y);y2=Math.max(y2,y);}
  x1=Math.max(0,x1-2);y1=Math.max(0,y1-2);x2=Math.min(raw.info.width-1,x2+2);y2=Math.min(raw.info.height-1,y2+2);
  const crop={left:rect.left+x1,top:rect.top+y1,width:x2-x1+1,height:y2-y1+1};
  await sharp(file).extract(crop).png().toFile(`${dest}/${name}.png`);
  meta[name]={...crop,source:path.basename(file)};
}
for(const [name,rect] of Object.entries({mint:[0,100,395,500],purple:[410,100,355,500],pink:[780,100,360,500],user:[1150,100,386,500],mintArm0:[35,670,170,200],mintArm1:[220,670,170,200],purpleArm0:[440,680,190,185],purpleArm1:[635,680,140,170],pinkArm0:[790,680,145,170],pinkArm1:[940,680,180,190],userArm0:[1280,660,180,200]}))await sprite(name,character,Object.fromEntries(['left','top','width','height'].map((k,i)=>[k,rect[i]])));
for(const [name,rect] of Object.entries({table:[280,0,970,588],chairMint:[0,590,385,434],chairPurple:[390,590,370,434],chairPink:[780,590,365,434],chairUser:[1170,610,366,414]}))await sprite(name,furniture,Object.fromEntries(['left','top','width','height'].map((k,i)=>[k,rect[i]])));
for(const name of ['map','mug','plant','laptop','books']){await copyFile(`static/assets/pastel/decorations/${name}.png`,`${dest}/${name}.png`);const m=await sharp(`${dest}/${name}.png`).metadata();meta[name]={width:m.width,height:m.height,source:'provided original illustration'};}
for(const [name,rect] of Object.entries({flatMap:[0,0,960,724],tablet:[990,0,550,724],note:[1600,0,572,724]}))await sprite(name,'design/rive-source/table-props-v2.png',Object.fromEntries(['left','top','width','height'].map((k,i)=>[k,rect[i]])));
await writeFile('design/rive/assets.json',JSON.stringify(meta,null,2));
console.log(meta);
