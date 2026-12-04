import {useEffect,useRef,useState} from 'react';
/** A single monotonic clock; pausing preserves elapsed time, including delayed cues. */
export function useSceneClock(key:string,running:boolean,limit=Infinity){
 const time=useRef({key,elapsed:0}),[frame,setFrame]=useState({key,elapsed:0});
 useEffect(()=>{
  if(time.current.key!==key){time.current={key,elapsed:0};setFrame({key,elapsed:0});}
  if(!running)return;
  let raf=0,last=performance.now(),published=last;
  const tick=(now:number)=>{time.current.elapsed=Math.min(limit,time.current.elapsed+now-last);last=now;if(now-published>=32||time.current.elapsed===limit){setFrame({...time.current});published=now;}if(time.current.elapsed<limit)raf=requestAnimationFrame(tick);};
  raf=requestAnimationFrame(tick);return()=>cancelAnimationFrame(raf);
 },[key,running,limit]);
 return frame.key===key?frame.elapsed:0;
}
