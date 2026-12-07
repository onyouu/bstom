import {SpriteImage} from './AgentSprite';
import type {SceneNode} from '../data/scene-layout';
import type {Message} from '../data/model';
/** fresh: the newest friend line on the table that the user has not opened yet; older: any other line. */
export function SceneSpeech({node,name,message,active,paused,onRead,fresh=false,older=false}:{node:SceneNode;name:string;message:Message;active:boolean;paused:boolean;onRead?:()=>void;fresh?:boolean;older?:boolean}){
 // The supplied PNG alpha supplies the complete bubble silhouette, including its tail.
 // Its baked English lettering is replaced by accessible HTML without rewriting the PNG.
 return <div className={`assembled-caption ${active?'is-speaking':''} ${fresh?'is-fresh':''} ${older?'is-older':''}`} data-speaker={node.participant} style={{animationPlayState:paused?'paused':'running'}}>
  <SpriteImage name={node.sprite} silhouette/>
  <button className="caption-text" onClick={onRead} disabled={!onRead} title={message.text} aria-label={`${name}${fresh?' (새 이야기)':''}: ${message.text}${onRead?' · 이야기 읽기':''}`}>
   <strong>{name}</strong><span className="caption-excerpt">{message.text}</span><span className="caption-mobile-cue" aria-hidden="true">…</span>
  </button>
  {fresh&&<span className="caption-new" aria-hidden="true"/>}
  {active&&<span className="sr-only" role="status">{name}: {message.text}</span>}
 </div>;
}
