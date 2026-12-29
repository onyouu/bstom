import {SpriteImage} from './AgentSprite';
import type {SceneNode} from '../data/scene-layout';
import type {Message} from '../data/model';
import { tr } from '../i18n';
export function SceneSpeech({node,name,message,active,busy,paused,onRead}:{node:SceneNode;name:string;message:Message;active:boolean;busy:boolean;paused:boolean;onRead?:()=>void}){
 // The supplied PNG alpha supplies the complete bubble silhouette, including its tail.
 // Its baked English lettering is replaced by accessible HTML without rewriting the PNG.
 return <div className={`assembled-caption ${active?'is-speaking':''}`} data-speaker={node.participant} style={{animationPlayState:paused?'paused':'running'}}>
  <SpriteImage name={node.sprite} silhouette/>
  <button className="caption-text" onClick={onRead} disabled={!onRead} title={message.text} aria-label={`${name}: ${message.text}${onRead?tr(' · 이야기 읽기',' · read'):''}`}>
   <strong>{name}</strong><span className="caption-excerpt">{message.text}</span>{busy&&<span className="caption-mobile-cue" aria-hidden="true">…</span>}
  </button>
  {active&&<span className="sr-only" role="status">{name}: {message.text}</span>}
 </div>;
}
