import {mkdir,copyFile,readFile,writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import sharp from 'sharp';
const input='C:/Users/PC/Downloads/',out='static/assets/assembled-v1/';
const files={shadow:'03-1',tabletop:'05-2',rim:'17-3',chairs:'21-4',friends:'24-5',user:'26-6',mugs:'28-7',papers:'36-8',plant:'46-9',bubbles:'51-10'};
function hull(points){
 points.sort((a,b)=>a[0]-b[0]||a[1]-b[1]);const cross=(o,a,b)=>(a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0]);
 const half=ps=>{const h=[];for(const p of ps){while(h.length>1&&cross(h.at(-2),h.at(-1),p)<=0)h.pop();h.push(p);}return h;};
 return [...half(points).slice(0,-1),...half([...points].reverse()).slice(0,-1)];
}
await mkdir(out,{recursive:true});const manifest={};
for(const [name,suffix] of Object.entries(files)){
 const original=`ChatGPT 이미지 2026년 10월 17일 오전 09_54_${suffix}.png`;
 const bytes=await readFile(input+original);await copyFile(input+original,out+name+'.png');
 const meta=await sharp(bytes).metadata();
 manifest[name]={original,file:name+'.png',width:meta.width,height:meta.height,alpha:meta.hasAlpha,sha256:createHash('sha256').update(bytes).digest('hex')};
 if(!meta.hasAlpha)continue;
 // Read-only component inventory. No raster pixels are rewritten.
 const {data,info}=await sharp(bytes).ensureAlpha().raw().toBuffer({resolveWithObject:true});
 const w=info.width,h=info.height,seen=new Uint8Array(w*h),queue=new Int32Array(w*h),parts=[];
 for(let i=0;i<w*h;i++)if(!seen[i]&&data[i*4+3]>100){
  let head=0,tail=1,left=w,right=0,top=h,bottom=0;queue[0]=i;seen[i]=1;
  while(head<tail){const n=queue[head++],x=n%w,y=Math.floor(n/w);left=Math.min(left,x);right=Math.max(right,x);top=Math.min(top,y);bottom=Math.max(bottom,y);
   for(const j of [x?n-1:-1,x<w-1?n+1:-1,y?n-w:-1,y<h-1?n+w:-1])if(j>=0&&!seen[j]&&data[j*4+3]>100){seen[j]=1;queue[tail++]=j;}
  }
  if(tail>5000){
   const edges=[],rowLeft=new Int32Array(h).fill(w),rowRight=new Int32Array(h).fill(-1);
   for(let k=0;k<tail;k++){const n=queue[k],y=Math.floor(n/w),x=n%w;rowLeft[y]=Math.min(rowLeft[y],x);rowRight[y]=Math.max(rowRight[y],x);}
   for(let y=top;y<=bottom;y++)if(rowRight[y]>=0)edges.push([rowLeft[y],y],[rowRight[y],y]);
   const box=[Math.max(0,left-6),Math.max(0,top-6),Math.min(w-left+6,right-left+13),Math.min(h-top+6,bottom-top+13)];
   const cx=(left+right)/2,cy=(top+bottom)/2;
   const clip=hull(edges).map(([x,y])=>`${(((x-cx)*1.025+cx-box[0])/box[2]*100).toFixed(3)}% ${(((y-cy)*1.025+cy-box[1])/box[3]*100).toFixed(3)}%`).join(',');
   parts.push({pixels:tail,box,clip:`polygon(${clip})`});
  }
 }
 manifest[name].components=parts.sort((a,b)=>b.pixels-a.pixels);console.log(name,JSON.stringify(parts.map(p=>p.box)));
}
const ref='부산 여행 브레인스토밍 UI Mockup (1).png';await copyFile(input+ref,out+'reference.png');
manifest.reference={original:ref,file:'reference.png',width:1536,height:1024,sha256:createHash('sha256').update(await readFile(input+ref)).digest('hex')};
await writeFile(out+'manifest.json',JSON.stringify(manifest,null,2));
await writeFile('src/prototype/data/assembled-manifest.json',JSON.stringify(manifest,null,2));
