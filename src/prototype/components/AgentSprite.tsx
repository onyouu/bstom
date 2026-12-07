import {useState} from 'react';
import {SPRITES,type Sprite} from '../data/scene-layout';
/** Display whole sprites from original or versioned correction sheets; no limb separation.
 *  Each sprite fades in on its own as soon as its sheet arrives, so the table never waits for the slowest image. */
export function SpriteImage({name,silhouette=false}:{name:string;silhouette?:boolean}){
 const s:Sprite=SPRITES[name], [x,y,w,h]=s.crop;
 const [loaded,setLoaded]=useState(false);
 if(silhouette)return <span className="sprite-silhouette" style={{clipPath:s.clip,maskImage:`url("${s.src}")`,maskSize:`${s.sourceWidth/w*100}% ${s.sourceHeight/h*100}%`,maskPosition:`${x/(s.sourceWidth-w||1)*100}% ${y/(s.sourceHeight-h||1)*100}%`}}/>;
 return <span className={`sprite-window ${loaded?'is-loaded':'is-loading'}`} style={{clipPath:s.clip}}><img alt="" draggable="false" src={s.src}
  ref={img=>{if(img?.complete&&img.naturalWidth&&!loaded)setLoaded(true);}} onLoad={()=>setLoaded(true)}
  style={{width:`${s.sourceWidth/w*100}%`,height:`${s.sourceHeight/h*100}%`,left:`${-x/w*100}%`,top:`${-y/h*100}%`}}/></span>;
}
