import {useEffect,useRef,useState} from 'react';
import {request,errorText,type Snapshot,type EngineEvent} from '../data/engine';

export function useEngineConnection(id:string|undefined,onEvent:(event:EngineEvent)=>void,onError:(text:string)=>void){
  const callbacks=useRef({onEvent,onError});callbacks.current={onEvent,onError};
  const [connection,setConnection]=useState('idle');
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
        socket.onopen=()=>{if(!stopped){attempt=0;setConnection('connected');}};
        socket.onmessage=message=>{if(stopped)return;try{callbacks.current.onEvent(JSON.parse(message.data));}catch{callbacks.current.onError('대화 상태를 다시 확인하고 있어요.');socket?.close();}};
        socket.onclose=()=>{if(!stopped){setConnection('connecting');timer=setTimeout(connect,Math.min(10000,500*2**attempt++));}};
        socket.onerror=()=>socket?.close();
      }catch(error){
        if(stopped)return;
        setConnection('offline');callbacks.current.onError(errorText(error));
        timer=setTimeout(connect,Math.min(10000,1000*2**attempt++));
      }
    }
    void connect();
    return()=>{stopped=true;clearTimeout(timer);socket?.close();};
  },[id]);
  return connection;
}
