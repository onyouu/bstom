import {useId} from 'react';
import poses from '../data/whole-artwork.json';
import {asset, type AgentId} from '../data/model';

export function WholeArtwork({id,x,y,width,height}:{id:AgentId|'user';x:number;y:number;width:number;height:number}) {
  const clip=useId().replace(/:/g,'');
  if(id==='mint'||id==='user')return <image href={asset(`characters/${id==='user'?'user-back':id}.png`)} x={x} y={y} width={width} height={height}/>;
  const pose=poses[id];
  return <svg x={x} y={y} width={width} height={height} viewBox={pose.crop.join(' ')}>
    <defs><clipPath id={clip}><path d={pose.clip}/></clipPath></defs>
    <image href={asset(`reference/${pose.source}`)} width="1122" height="1402" clipPath={`url(#${clip})`}/>
  </svg>;
}
