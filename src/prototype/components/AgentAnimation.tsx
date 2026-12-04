import {useEffect,useRef,type ReactNode} from 'react';
import {REST,type AgentState} from '../hooks/useDialogueStage';
import type {ScenePart} from '../data/scene-layout';
import {MOTION,type Seat} from '../data/scene-layout';
type Props={id:ScenePart;state?:AgentState;paused:boolean;motionOff:boolean;children:ReactNode;anchors:Seat;width:number;height:number;performanceKey?:string;unitScale?:number};
/** One transform for the intact artwork. Compensate rotation at the contact midpoint. */
export function AgentAnimation({id,state=REST,paused,motionOff,children,anchors,width,height,performanceKey,unitScale=1}:Props){
 const ref=useRef<HTMLDivElement>(null),animation=useRef<Animation>();
 const pausedRef=useRef(paused);pausedRef.current=paused;
 const [px,py]=anchors.motionPivot;
 useEffect(()=>{
  const el=ref.current;if(!el)return;const current=getComputedStyle(el).transform;
  if(animation.current){animation.current.onfinish=null;animation.current.cancel();}
  if(motionOff){el.style.transform='none';return;}
  const first=current==='none'?'translate(0px,0px) rotate(0deg)':current;
  const strength=MOTION.strength[id],direction=id==='pink'?-1:1;
  // Rotation is compensated at the midpoint between the seat and hand contacts.
  const mx=((anchors.seatAnchor[0]+anchors.tableContactAnchor[0])/2-px)*width*unitScale;
  const my=((anchors.seatAnchor[1]+anchors.tableContactAnchor[1])/2-py)*height*unitScale;
  const t=(y:number,angle=0)=>{
   const degrees=angle*strength*direction,radians=degrees*Math.PI/180;
   const x=mx-(Math.cos(radians)*mx-Math.sin(radians)*my);
   const dy=my-(Math.sin(radians)*mx+Math.cos(radians)*my)+y*strength*unitScale;
   return `translate(${x}px,${dy}px) rotate(${degrees}deg)`;
  };
  let delay=0;
  let frames:Keyframe[]=[{transform:first},{transform:t(0)}];
  if(state.mode==='speaking')frames=[
   {transform:first,offset:0,easing:'ease-in-out'},
   {transform:t(MOTION.prepareY,-.15),offset:.18,easing:'cubic-bezier(.16,.75,.3,1)'},
   {transform:t(-MOTION.peakY,MOTION.peakAngle),offset:.52,easing:'ease-in-out'},
   {transform:t(-.12,.1),offset:.79,easing:'ease-out'},
   {transform:t(0),offset:1}];
  else if(state.mode==='listening'){
   delay=MOTION.listenerDelay[id];
   frames=[{transform:first,offset:0},{transform:t(.12,(state.facing==='left'?-1:1)*MOTION.listenAngle),offset:.48},{transform:t(0),offset:1}];
  }
  else if(state.mode==='reacting')frames=[{transform:first,offset:0,easing:'ease-in-out'},{transform:t(.2,-.12),offset:.22,easing:'cubic-bezier(.16,.75,.3,1)'},{transform:t(-.5,.4),offset:.53,easing:'ease-in-out'},{transform:t(0),offset:1}];
  else if(state.mode==='thinking')frames=[{transform:first},{transform:t(.12,-.25)},{transform:t(0)}];
  const pulse=el.animate(frames,{duration:MOTION.duration[state.mode],delay,easing:state.mode==='speaking'||state.mode==='reacting'?'linear':'ease-in-out',fill:'both'});
  animation.current=pulse;if(pausedRef.current)pulse.pause();
  if(state.mode==='idle')pulse.onfinish=()=>{
   const breath=el.animate([{transform:t(0)},{transform:t(-MOTION.breathingY)},{transform:t(0)}],{
    duration:MOTION.breathingDuration[id],delay:MOTION.breathingDelay[id],iterations:Infinity,easing:'ease-in-out',fill:'both',
   });
   animation.current=breath;pulse.onfinish=null;pulse.cancel();
   if(pausedRef.current)breath.pause();
  };
 },[id,state.mode,state.facing,motionOff,performanceKey,unitScale,anchors,width,height,px,py]);
 useEffect(()=>()=>{if(animation.current){animation.current.onfinish=null;animation.current.cancel();}},[]);
 useEffect(()=>{if(paused)animation.current?.pause();else if(animation.current?.playState==='paused')animation.current.play();},[paused]);
 return <div ref={ref} className="whole-agent" data-agent={id} data-mode={state.mode} data-active={state.isActive}
  data-seat={anchors.seatAnchor.join(',')} data-contact={anchors.tableContactAnchor.join(',')} data-contact-budget={MOTION.contactBudget}
  style={{transformOrigin:`${px*100}% ${py*100}%`}}>{children}</div>;
}
