import sharp from 'sharp';
import {writeFile} from 'node:fs/promises';

// Read-only raster analysis. Keep source PNG bytes untouched: export display
// clip paths around complete poses, not replacement pixels or separate limbs.
const poses = {
  purple: {source:'purple-angles-a.png', crop:[40,340,570,670]},
  pink: {source:'pink-angles-b.png', crop:[20,285,595,735]},
};
for(const pose of Object.values(poses)) {
  const [left,top,width,height]=pose.crop;
  const {data,info}=await sharp(`static/assets/pastel/reference/${pose.source}`).extract({left,top,width,height}).removeAlpha().raw().toBuffer({resolveWithObject:true});
  const exterior=new Uint8Array(width*height),queue=new Int32Array(width*height);let head=0,tail=0;
  const add=(i)=>{if(exterior[i])return;const n=i*info.channels;if(data[n]>230&&data[n+1]>230&&data[n+2]>230){exterior[i]=1;queue[tail++]=i;}};
  for(let x=0;x<width;x++){add(x);add((height-1)*width+x);}
  for(let y=0;y<height;y++){add(y*width);add(y*width+width-1);}
  while(head<tail){const i=queue[head++],x=i%width,y=Math.floor(i/width);if(x)add(i-1);if(x<width-1)add(i+1);if(y)add(i-width);if(y<height-1)add(i+width);}
  // Keep the largest enclosed connected shape; discard detached floor shadows.
  const seen=new Uint8Array(width*height);let largest=[];
  for(let i=0;i<seen.length;i++)if(!exterior[i]&&!seen[i]){
    const component=[i];seen[i]=1;
    for(let k=0;k<component.length;k++){const n=component[k],x=n%width,y=Math.floor(n/width);for(const j of [x?n-1:-1,x<width-1?n+1:-1,y?n-width:-1,y<height-1?n+width:-1])if(j>=0&&!exterior[j]&&!seen[j]){seen[j]=1;component.push(j);}}
    if(component.length>largest.length)largest=component;
  }
  const foreground=new Uint8Array(width*height);for(const i of largest)foreground[i]=1;
  const spans=[];
  for(let y=0;y<height;y++)for(let x=0;x<width;x++)if(foreground[y*width+x]){const start=x;while(x+1<width&&foreground[y*width+x+1])x++;spans.push(`M${left+start} ${top+y}h${x-start+1}v1h-${x-start+1}Z`);}
  pose.clip=spans.join('');
}
await writeFile('src/prototype/data/whole-artwork.json',JSON.stringify(poses));
console.log('Original pose display masks prepared; source PNGs unchanged.');
