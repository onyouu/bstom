import {SPRITES,type Sprite} from '../data/scene-layout';
/** Display whole sprites from original or versioned correction sheets; no limb separation. */
export function SpriteImage({name,silhouette=false}:{name:string;silhouette?:boolean}){
 const s:Sprite=SPRITES[name], [x,y,w,h]=s.crop;
 if(silhouette)return <span className="sprite-silhouette" style={{clipPath:s.clip,maskImage:`url("${s.src}")`,maskSize:`${s.sourceWidth/w*100}% ${s.sourceHeight/h*100}%`,maskPosition:`${x/(s.sourceWidth-w||1)*100}% ${y/(s.sourceHeight-h||1)*100}%`}}/>;
 return <span className="sprite-window" style={{clipPath:s.clip}}><img alt="" draggable="false" src={s.src} style={{width:`${s.sourceWidth/w*100}%`,height:`${s.sourceHeight/h*100}%`,left:`${-x/w*100}%`,top:`${-y/h*100}%`}}/></span>;
}
