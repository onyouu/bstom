import {useEffect,useRef,useState} from 'react';
import {InputField} from './InputField';
import { tr } from '../i18n';
/** How often a held "typing" signal is refreshed, and how long a still, unsent draft keeps the friends waiting. */
const REFRESH_MS=2000, IDLE_MS=20000;
export function MessageComposer({
  onSend,
  disabled=false,
  placeholder=tr('메시지 입력','Type a message'),
  onTyping,
}: {
  onSend: (text: string) => void|boolean|Promise<boolean>;
  disabled?:boolean;
  placeholder?:string;
  /** Called with true while the user is writing (refreshed every few seconds) and false when they stop. */
  onTyping?:(on:boolean)=>void;
}) {
  const [text, setText] = useState("");
  const [sending,setSending]=useState(false);
  const [holding,setHolding]=useState(false);
  const tell=useRef(onTyping);tell.current=onTyping;
  const draft=useRef(''),focused=useRef(false),lastKey=useRef(0),lastSent=useRef(0),on=useRef(false);
  function signal(value:boolean){
    if(value){
      if(!tell.current)return;
      if(!on.current||Date.now()-lastSent.current>=REFRESH_MS){tell.current(true);lastSent.current=Date.now();}
      on.current=true;setHolding(true);
    }else if(on.current){
      tell.current?.(false);on.current=false;setHolding(false);
    }
  }
  // Typing = the box holds text, has focus and was touched recently; a draft left alone lets the talk go on.
  useEffect(()=>{
    const id=setInterval(()=>{
      const writing=focused.current&&!!draft.current.trim()&&Date.now()-lastKey.current<IDLE_MS;
      signal(writing&&!!tell.current);
    },REFRESH_MS);
    return()=>{clearInterval(id);signal(false);};
  },[]);
  useEffect(()=>{if(!onTyping){on.current=false;setHolding(false);}},[onTyping]);
  function change(value:string){
    setText(value);draft.current=value;lastKey.current=Date.now();
    signal(!!value.trim());
  }
  async function send() {
    if (!text.trim()||sending||disabled) return;
    const sent=text.trim();setSending(true);signal(false);
    try{if(await onSend(sent)!==false)setText(current=>{const next=current.trim()===sent?'':current;draft.current=next;return next;});}
    finally{setSending(false);}
  }
  return (
    <div className="composer-area"
      onFocus={()=>{focused.current=true;}}
      onBlur={event=>{if(!event.currentTarget.contains(event.relatedTarget as Node|null)){focused.current=false;signal(false);}}}>
      {holding&&<p className="typing-hold" role="status">{tr('친구들이 내 말을 기다리는 중','The friends are waiting for you')}<span className="dots" aria-hidden="true"/></p>}
      <InputField id="message-input" value={text} onChange={change} onSubmit={()=>void send()}
        label={tr('내 생각 입력','Your thought')} placeholder={placeholder} maxLength={2000} submitLabel={tr('메시지 보내기','Send message')} disabled={disabled} sending={sending}/>
    </div>
  );
}
