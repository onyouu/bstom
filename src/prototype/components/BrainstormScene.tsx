import {useEffect,useRef,useState} from 'react';
import {friendOf,asset,themeOf,type AgentId,type Message} from '../data/model';
import type {CSSProperties} from 'react';
import {FriendAvatar} from './FriendAvatar';
import {SCENE,INITIAL_LAYOUT,ANCHORS,nodeSize,type ScenePart} from '../data/scene-layout';
import {SpriteImage} from './AgentSprite';
import {AgentAnimation} from './AgentAnimation';
import {SceneSpeech} from './SceneSpeech';
import {MessagesSquare} from 'lucide-react';
import {SeatedOcclusion} from './SeatedOcclusion';
import type {AgentState,Participant} from '../hooks/useDialogueStage';

export function Agent({id,className=''}:{id:AgentId|'user-front';className?:string}){
 return <FriendAvatar id={id==='user-front'?'user':id} className={`agent-art ${className}`}/>;
}

type Props={selected:AgentId[];activeMessage?:Message;messages?:Message[];stateFor:(id:Participant)=>AgentState;paused:boolean;motionOff:boolean;performanceKey?:string;onRead?:(messageId?:string)=>void;theme?:string};

/** The round table: each friend has a fixed seat, so a node is shown only when its friend joined. */
export function BrainstormScene({selected,activeMessage,messages=[],stateFor,paused,motionOff,performanceKey,onRead,theme}:Props){
 const space=themeOf(theme);
 const host=useRef<HTMLDivElement>(null),[unitScale,setScale]=useState(1);
 const [reading,setReading]=useState<Participant>();
 useEffect(()=>setReading(undefined),[activeMessage?.id]);
 // The newest friend line gets a "새 말" mark until it is opened or another line takes its place.
 const [opened,setOpened]=useState<string>();
 const newest=activeMessage&&activeMessage.speaker!=='user'?activeMessage:[...messages].reverse().find(m=>m.speaker!=='user'&&m.text);
 useEffect(()=>{const el=host.current;if(!el)return;const resize=()=>setScale(el.clientWidth/SCENE.width);resize();const o=new ResizeObserver(resize);o.observe(el);return()=>o.disconnect();},[]);
 const seated=(p:ScenePart)=>p==='user'||selected.includes(p);
 const nameOf=(p:Participant)=>p==='user'?'나':friendOf(p)?.name||'';
 const lastOf=(p:Participant)=>activeMessage?.speaker===p?activeMessage:[...messages].reverse().find(m=>m.speaker===p);
 const nodes=INITIAL_LAYOUT.filter(n=>!n.participant||seated(n.participant));
 const table=nodes.find(n=>n.id==='tabletop');
 const compact=()=>!!host.current&&host.current.clientWidth<=550;
 const live=activeMessage?.speaker,readId:Participant=reading&&seated(reading)?reading:live&&seated(live as ScenePart)?live as Participant:'user';
 const readMessage=lastOf(readId);
 return <section className="scene-presentation assembled-presentation" aria-label="착석한 친구들과 함께하는 원탁">
  <div ref={host} className="assembled-scene" data-theme={space.id}
   style={{aspectRatio:`${SCENE.width}/${SCENE.height}`,'--theme-tone':space.tone,'--theme-bg':`url(${asset(`themes/${space.id}.webp`)})`} as CSSProperties}>
   {nodes.map(n=>{
    const size=nodeSize(n),who=n.participant;
    const style={left:`${n.x/SCENE.width*100}%`,top:`${n.y/SCENE.height*100}%`,width:`${size.width/SCENE.width*100}%`,height:`${size.height/SCENE.height*100}%`,zIndex:n.z};
    let body;
    if(who&&n.id===who){
     const character=<AgentAnimation id={who} state={stateFor(who)} paused={paused} motionOff={motionOff} anchors={ANCHORS[who]} width={size.width} height={size.height} performanceKey={performanceKey} unitScale={unitScale}><SpriteImage name={n.sprite}/></AgentAnimation>;
     body=table&&(who==='purple'||who==='pink')?<SeatedOcclusion node={n} table={table}>{character}</SeatedOcclusion>:character;
    }else if(n.kind==='bubble'&&who){
     const message=lastOf(who);
     if(!message)return null;
     // Narrow screens open the full line in the reading card; wide ones jump to that line in the log.
     const open=onRead||unitScale*SCENE.width<=550?()=>{setOpened(message.id);if(compact())setReading(who);else onRead?.(message.id);}:undefined;
     const isNewest=message.id===newest?.id;
     // Keyed by the line, so a new line remounts the bubble and plays its arrival once.
     body=<SceneSpeech key={message.id} node={n} name={nameOf(who)} message={message} active={activeMessage?.speaker===who} paused={paused} onRead={open}
      fresh={isNewest&&who!=='user'&&opened!==message.id} older={!!newest&&!isNewest&&who!=='user'}/>;
    }else body=<SpriteImage name={n.sprite}/>;
    return <div key={n.id} className={`scene-node node-${n.id} ${n.kind==='shadow'?'ground-art':''}`} data-node={n.id} data-occupant={who} style={style}>{body}</div>;
   })}
  </div>
  <div className="scene-reading-card" data-friend={readId}>
   <div className="scene-reading-heading"><strong>{nameOf(readId)}{activeMessage?.speaker===readId&&<span className='reading-live' role='img' aria-label='지금 이야기 중' title='지금 이야기 중'/>}</strong>{onRead&&<button onClick={()=>onRead(readMessage?.id)} aria-label='전체 대화 보기' title='전체 대화'><MessagesSquare size={16} aria-hidden='true'/></button>}</div>
   <p>{readMessage?.text||''}</p>
  </div>
 </section>;
}
