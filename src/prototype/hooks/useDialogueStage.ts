import { useEffect, useRef, useState } from 'react';
import type { AgentId, Message, EngineState } from '../data/model';
import {useSceneClock} from './useSceneClock';

export type Participant = AgentId | 'user';
export type AgentState = {
  mode: 'idle' | 'speaking' | 'listening' | 'thinking' | 'reacting';
  facing: 'left' | 'front' | 'right';
  isActive: boolean;
  expression: 'neutral' | 'happy' | 'curious';
};
export const REST: AgentState = {mode:'idle',facing:'front',isActive:false,expression:'neutral'};

export function useMotionPreference(reduceMotion: boolean) {
  const [visible, setVisible] = useState(!document.hidden);
  const [systemReduced, setSystemReduced] = useState(() => matchMedia('(prefers-reduced-motion: reduce)').matches);
  useEffect(() => {
    const mq = matchMedia('(prefers-reduced-motion: reduce)');
    const motion = () => setSystemReduced(mq.matches);
    const visibility = () => setVisible(!document.hidden);
    mq.addEventListener('change', motion);
    document.addEventListener('visibilitychange', visibility);
    return () => { mq.removeEventListener('change', motion); document.removeEventListener('visibilitychange', visibility); };
  }, []);
  return {visible, motionOff: reduceMotion || systemReduced};
}

/** Conversation records never imply an active performance. Only appended messages do. */
export function useDialogueStage(sessionId: string, messages: Message[], selected: AgentId[], paused: boolean, visible: boolean, enabled: boolean, engine?:EngineState) {
  const [active, setActive] = useState<{sessionId: string; message: Message}>();
  const previous = useRef({sessionId, last: messages[messages.length-1]?.id});
  const activeMessage = active?.sessionId === sessionId && enabled ? messages.find(m=>m.id===active.message.id)||active.message : undefined;
  const elapsed=useSceneClock(activeMessage?.id||'rest',!!activeMessage&&!paused&&visible);
  useEffect(() => {
    const last = messages[messages.length-1];
    const sameSession = previous.current.sessionId === sessionId;
    const fresh = sameSession && last && previous.current.last !== last.id;
    previous.current = {sessionId, last: last?.id};
    if (!sameSession || !enabled || !visible) {setActive(undefined); return;}
    if (fresh && (last.speaker === 'user' || (selected as string[]).includes(last.speaker))) {
      setActive({sessionId, message:last});
    }
  }, [sessionId, messages, enabled, visible, selected]);
  useEffect(() => {
    if(activeMessage&&elapsed>=Math.min(8500,Math.max(4800,activeMessage.text.length*65)))setActive(undefined);
  },[activeMessage,elapsed]);
  const listeners=selected.filter(id=>id!==activeMessage?.speaker);
  // Content-led, repeatable reactions: empathy, planning, then exploration.
  const preferred:AgentId= /좋|마음|쉬|여유|기분/.test(activeMessage?.text||'')?'pink':/계획|일정|방법|구체|코스/.test(activeMessage?.text||'')?'purple':'mint';
  const listener=listeners.includes(preferred)?preferred:listeners[0];
  const reactionAt=listener==='purple'?1850:listener==='pink'?1100:1450;
  function stateFor(id: Participant): AgentState {
    if(paused||!visible||!enabled)return REST;
    const actual=engine?.agents.find(a=>a.id===id);
    if(actual&&(actual.typing||['THINKING','WANTS_TO_SPEAK'].includes(actual.state)))return {...REST,mode:'thinking',expression:'curious'};
    if (!activeMessage) return REST;
    if (id === activeMessage.speaker) return {mode:'speaking',facing:'front',isActive:true,expression:'happy'};
    if (id === 'user') return {mode:elapsed>=2600&&elapsed<3400?'reacting':'listening',facing:'front',isActive:false,expression:'neutral'};
    // The supplied artwork is frontal. Facing is semantic intent, never a fake turn.
    return {mode: id === listener && elapsed>=reactionAt && elapsed<reactionAt+800 ? 'reacting' : 'listening',facing: activeMessage.speaker === 'purple' ? 'left' : activeMessage.speaker === 'pink' ? 'right' : 'front',isActive:false,expression:'curious'};
  }
  return {activeMessage, bubbleMessage: elapsed>=180 || (paused&&activeMessage?.speaker==='user') ? activeMessage : undefined, stateFor};
}
