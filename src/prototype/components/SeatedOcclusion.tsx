import {useId,type ReactNode} from 'react';
import {nodeSize,type SceneNode} from '../data/scene-layout';

/** The tabletop hides the lap; the intact hand silhouette stays above it.
 * This is a stationary visibility mask, never a separate arm rig.
 */
export function SeatedOcclusion({node,table,children}:{node:SceneNode;table:SceneNode;children:ReactNode}){
 const id=`seat-${useId().replace(/:/g,'')}`;
 const s=nodeSize(node),t=nodeSize(table);
 const cx=(table.x+t.width*.5-node.x)/s.width;
 const cy=(table.y+t.height*.5-node.y)/s.height;
 const rx=t.width*.498/s.width,ry=t.height*.494/s.height;
 // Trace just the lower edge of the resting hand. Everything below that edge
 // belongs behind the table; outside the table, the seated body stays visible.
 const upper=node.id==='purple'
  ?'M-2 -2 H3 V.73 H.68 C.68 .76 .68 .79 .666 .81 C.66 .85 .60 .864 .55 .864 C.45 .864 .36 .824 .334 .768 H-2 Z'
  :'M-2 -2 H3 V3 L1.05 1.08 L.68 .79 Q.64 .875 .51 .875 Q.345 .885 .344 .815 Q.344 .77 .40 .74 H-2 Z';
 return <div className="seated-occlusion" data-occlusion="lap-under-table" style={{position:'absolute',inset:0,maskImage:`url(#${id})`}}>
  <svg width="0" height="0" aria-hidden="true" style={{position:'absolute'}}><defs>
   <mask id={id} maskUnits="objectBoundingBox" maskContentUnits="objectBoundingBox" x="0" y="0" width="1" height="1" style={{maskType:'luminance'}}>
    <rect width="1" height="1" fill="white"/>
    <ellipse cx={cx} cy={cy} rx={rx} ry={ry} fill="black"/>
    <path d={upper} fill="white"/>
   </mask>
  </defs></svg>
  {children}
 </div>;
}
