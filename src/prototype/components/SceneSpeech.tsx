import {SpriteImage} from './AgentSprite';
import {NAMES,type SceneNode} from '../data/scene-layout';
import type {Message} from '../data/model';
export function SceneSpeech({node,message,active,paused,onRead,original=false}:{node:SceneNode;message:Message;active:boolean;paused:boolean;onRead?:()=>void;original?:boolean}){
 // The supplied PNG alpha supplies the complete bubble silhouette, including its tail.
 // Its baked English lettering is replaced by accessible HTML without rewriting the PNG.
 return <div className={`assembled-caption ${active?'is-speaking':''} ${original?'original-caption':''}`} data-speaker={node.participant} style={{animationPlayState:paused?'paused':'running'}}>
  <SpriteImage name={node.sprite} silhouette={!original}/>
  {!original&&<button className="caption-text" onClick={onRead} disabled={!onRead} title={message.text} aria-label={`${NAMES[node.participant!]}: ${message.text}${onRead?' · 이야기 읽기':''}`}>
   <strong>{NAMES[node.participant!]}</strong><span className="caption-excerpt">{message.text}</span><span className="caption-mobile-cue">이야기 보기</span>
  </button>}
  {active&&<span className="sr-only" role="status">{NAMES[node.participant!]}: {message.text}</span>}
 </div>;
}
