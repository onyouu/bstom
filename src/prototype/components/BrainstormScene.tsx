import {useEffect,useRef,useState} from 'react';
import {friendOf,seatPlan,type AgentId,type Message,type SeatId} from '../data/model';
import {FriendAvatar,CapsuleFriend} from './FriendAvatar';
import {SCENE,INITIAL_LAYOUT,ANCHORS,nodeSize,anchorPoint,type SceneNode,type Seat,type ScenePart} from '../data/scene-layout';
import {SpriteImage} from './AgentSprite';
import {AgentAnimation} from './AgentAnimation';
import {SceneSpeech} from './SceneSpeech';
import {MessagesSquare} from 'lucide-react';
import {SeatedOcclusion} from './SeatedOcclusion';
import type {AgentState,Participant} from '../hooks/useDialogueStage';
export function Agent({id,className=''}:{id:AgentId|'user-back'|'user-front';className?:string}){return id.startsWith('user')?<FriendAvatar id='user' className={`agent-art ${className}`}/>:<FriendAvatar id={id as AgentId} className={`agent-art ${className}`}/>;}
type Props={selected:AgentId[];activeMessage?:Message;messages?:Message[];stateFor:(id:Participant)=>AgentState;paused:boolean;motionOff:boolean;performanceKey?:string;onRead?:()=>void;layout?:SceneNode[];overlay?:number;bounds?:boolean;anchors?:boolean;selectedNode?:string;onSelect?:(id:string)=>void;onMove?:(id:string,x:number,y:number)=>void;originalBubbles?:boolean;preview?:boolean};
export function BrainstormScene({selected,activeMessage,messages=[],stateFor,paused,motionOff,performanceKey,onRead,layout=INITIAL_LAYOUT,overlay=0,bounds=false,anchors=false,selectedNode,onSelect,onMove,originalBubbles=false,preview=true}:Props){
 const host=useRef<HTMLDivElement>(null),[unitScale,setScale]=useState(1);
 const [reading,setReading]=useState<Participant>();
 useEffect(()=>setReading(undefined),[activeMessage?.id]);
 useEffect(()=>{const el=host.current;if(!el)return;const resize=()=>setScale(el.clientWidth/SCENE.width);resize();const o=new ResizeObserver(resize);o.observe(el);return()=>o.disconnect();},[]);
 const plan=seatPlan(selected);
 const occupant=(p:ScenePart):Participant|undefined=>p==='user'?'user':plan[p as SeatId];
 const nameOf=(p:Participant)=>p==='user'?'나':friendOf(p)?.name||'';
 const nodes=layout.filter(n=>!n.participant||!!occupant(n.participant));
 const ref=SCENE.reference,[rx,ry,rw,rh]=ref.crop;
 const readId:Participant=reading&&(reading==='user'||selected.includes(reading as AgentId))?reading:activeMessage?.speaker||'user';
 const readMessage=activeMessage?.speaker===readId?activeMessage:[...messages].reverse().find(m=>m.speaker===readId);
  return <section className="scene-presentation assembled-presentation" aria-label="착석한 친구들과 함께하는 원탁">
  <div ref={host} className={`assembled-scene ${bounds?'show-bounds':''} ${onMove?'is-editing':''}`} style={{aspectRatio:`${SCENE.width}/${SCENE.height}`}}>
   {nodes.map(n=>{const size=nodeSize(n),isAgent=n.id===n.participant;
    const table=nodes.find(item=>item.id==='tabletop');
    const who=n.participant?occupant(n.participant)!:undefined;
    const native=who===n.participant;
    const character=isAgent?<AgentAnimation id={n.participant!} state={stateFor(who!)} paused={paused} motionOff={motionOff} anchors={ANCHORS[n.participant!]} width={size.width} height={size.height} performanceKey={performanceKey} unitScale={unitScale}>{native?<SpriteImage name={n.sprite}/>:<span className='seat-stand-in'><CapsuleFriend id={who as AgentId}/></span>}</AgentAnimation>:null;
    const message=activeMessage&&activeMessage.speaker===who?activeMessage:[...messages].reverse().find(m=>m.speaker===who);
    if(n.kind==='bubble'&&!message)return null;
    return <div key={n.id} className={`scene-node node-${n.id} ${n.kind==='shadow'?'ground-art':''} ${selectedNode===n.id?'is-selected':''}`} data-node={n.id} data-occupant={who} data-layer={n.z} data-label={`${n.label} · z${n.z}`} style={{left:`${n.x/SCENE.width*100}%`,top:`${n.y/SCENE.height*100}%`,width:`${size.width/SCENE.width*100}%`,height:`${size.height/SCENE.height*100}%`,zIndex:n.z}}
     onPointerDown={e=>{if(!onMove)return;e.preventDefault();onSelect?.(n.id);e.currentTarget.setPointerCapture(e.pointerId);const sx=e.clientX,sy=e.clientY,target=e.currentTarget;
      const move=(event:PointerEvent)=>onMove(n.id,Math.round(n.x+(event.clientX-sx)/unitScale),Math.round(n.y+(event.clientY-sy)/unitScale));
      const end=()=>{target.removeEventListener('pointermove',move);target.removeEventListener('pointerup',end);target.removeEventListener('pointercancel',end);};target.addEventListener('pointermove',move);target.addEventListener('pointerup',end);target.addEventListener('pointercancel',end);
     }}>
     {isAgent?(table&&(n.id==='purple'||n.id==='pink')?<SeatedOcclusion node={n} table={table}>{character}</SeatedOcclusion>:character):n.kind==='bubble'?<SceneSpeech node={n} name={nameOf(who!)} message={message!} active={activeMessage?.speaker===who} paused={paused} onRead={onRead||unitScale*SCENE.width<=550?()=>{if(host.current&&host.current.clientWidth<=550)setReading(who);else onRead?.();}:undefined} original={originalBubbles}/>:<SpriteImage name={n.sprite}/>}
    </div>;
   })}
   {overlay>0&&<div className="reference-overlay" style={{opacity:overlay}} aria-hidden="true"><img src={ref.src} alt="" style={{width:`${ref.width/rw*100}%`,height:`${ref.height/rh*100}%`,left:`${-rx/rw*100}%`,top:`${-ry/rh*100}%`}}/></div>}
   {anchors&&<svg className="anchor-overlay" viewBox={`0 0 ${SCENE.width} ${SCENE.height}`} aria-hidden="true">{nodes.filter(n=>n.id===n.participant).flatMap(n=>(Object.keys(ANCHORS[n.participant!]) as (keyof Seat)[]).map((k,i)=>{const [x,y]=anchorPoint(n,k);return <g key={`${n.id}-${k}`}><circle cx={x} cy={y} r={5} fill={['#14795c','#c85b3d','#75549f','#2769af'][i]}/><text x={x+8} y={y-7}>{n.id} · {k}</text></g>;}))}</svg>}
  </div>
  <div className="scene-reading-card" data-friend={readId}>
   <div className="scene-reading-heading"><strong>{nameOf(readId)}{activeMessage?.speaker===readId&&<span className='reading-live' role='img' aria-label='지금 이야기 중' title='지금 이야기 중'/>}</strong>{onRead&&<button onClick={onRead} aria-label='전체 대화 보기' title='전체 대화'><MessagesSquare size={16} aria-hidden='true'/></button>}</div>
   <p>{readMessage?.text||''}</p>
  </div>
 </section>;
}

