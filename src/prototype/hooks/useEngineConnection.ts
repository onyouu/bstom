import {useCallback,useEffect,useRef,useState} from 'react';
import {request,errorText,EngineError,type Snapshot,type EngineEvent} from '../data/engine';
import { tr } from '../i18n';

/** `again` changes when an ended table is reopened: the socket is opened anew for the same table. */
export function useEngineConnection(id:string|undefined,onEvent:(event:EngineEvent)=>void,onError:(text:string)=>void,again=0){
  const callbacks=useRef({onEvent,onError});callbacks.current={onEvent,onError};
  const [connection,setConnection]=useState('idle');
  const live=useRef<WebSocket>();
  useEffect(()=>{
    if(!id){setConnection('idle');return;}
    let stopped=false,socket:WebSocket|undefined,timer:ReturnType<typeof setTimeout>,attempt=0;
    async function connect(){
      setConnection('connecting');
      try{
        const snapshot=await request<Snapshot>(`/api/sessions/${id}`);
        if(stopped)return;
        callbacks.current.onEvent({type:'snapshot',seq:snapshot.seq,session_id:id!,data:snapshot});
        if(!['running','paused'].includes(snapshot.status)){setConnection('archived');return;}
        // The server pauses a table nobody can see; a background tab says so from the start.
        socket=new WebSocket(`${location.protocol==='https:'?'wss:':'ws:'}//${location.host}/ws/${id}?visible=${document.hidden?0:1}`);
        socket.onopen=()=>{if(!stopped){attempt=0;live.current=socket;setConnection('connected');}};
        socket.onmessage=message=>{if(stopped)return;try{callbacks.current.onEvent(JSON.parse(message.data));}catch{callbacks.current.onError(tr('대화 상태를 다시 확인하고 있어요.','Checking the chat state again.'));socket?.close();}};
        socket.onclose=()=>{if(!stopped){setConnection('connecting');timer=setTimeout(connect,Math.min(10000,500*2**attempt++));}};
        socket.onerror=()=>socket?.close();
      }catch(error){
        if(stopped)return;
        // The server no longer has this table (restart or deletion): stop asking, keep what is on screen as a record.
        if(error instanceof EngineError&&error.code==='session_not_found'){
          setConnection('archived');
          callbacks.current.onEvent({type:'session_gone',seq:0,session_id:id!,data:{}});
          return;
        }
        setConnection('offline');callbacks.current.onError(errorText(error));
        timer=setTimeout(connect,Math.min(10000,1000*2**attempt++));
      }
    }
    void connect();
    // Hiding or showing the tab is reported at once; reading without typing still counts as watching.
    const presence=()=>{if(socket&&socket.readyState===WebSocket.OPEN)socket.send(JSON.stringify({type:'presence',visible:!document.hidden}));};
    document.addEventListener('visibilitychange',presence);
    return()=>{stopped=true;clearTimeout(timer);document.removeEventListener('visibilitychange',presence);live.current=undefined;socket?.close();};
  },[id,again]);
  /** Tell the table the user is (or stopped) typing; friends start no new line meanwhile. Dropped when offline. */
  const sendTyping=useCallback((on:boolean)=>{
    const socket=live.current;
    if(socket&&socket.readyState===WebSocket.OPEN)socket.send(JSON.stringify({type:'typing',on}));
  },[]);
  return {connection,sendTyping};
}
