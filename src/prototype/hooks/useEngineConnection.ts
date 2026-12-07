import {useCallback,useEffect,useRef,useState} from 'react';
import {request,errorText,EngineError,type Snapshot,type EngineEvent} from '../data/engine';

export function useEngineConnection(id:string|undefined,onEvent:(event:EngineEvent)=>void,onError:(text:string)=>void){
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
        socket=new WebSocket(`${location.protocol==='https:'?'wss:':'ws:'}//${location.host}/ws/${id}`);
        socket.onopen=()=>{if(!stopped){attempt=0;live.current=socket;setConnection('connected');}};
        socket.onmessage=message=>{if(stopped)return;try{callbacks.current.onEvent(JSON.parse(message.data));}catch{callbacks.current.onError('대화 상태를 다시 확인하고 있어요.');socket?.close();}};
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
    return()=>{stopped=true;clearTimeout(timer);live.current=undefined;socket?.close();};
  },[id]);
  /** Tell the table the user is (or stopped) typing; friends start no new line meanwhile. Dropped when offline. */
  const sendTyping=useCallback((on:boolean)=>{
    const socket=live.current;
    if(socket&&socket.readyState===WebSocket.OPEN)socket.send(JSON.stringify({type:'typing',on}));
  },[]);
  return {connection,sendTyping};
}
