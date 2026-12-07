import type {AgentId, Drift, Message, Outcome, PastId, Session, Store} from './model';

export const SERVER_AGENT: Record<AgentId,string> = {mint:'naru',purple:'sol',pink:'mio'};
export const UI_AGENT: Record<string,AgentId> = Object.fromEntries(Object.entries(SERVER_AGENT).map(([ui,server])=>[server,ui as AgentId]));
export type ServerMessage = {id:string;speaker:string;text:string;timestamp:number;finished?:boolean};
export type Snapshot = {id:string;topic:string;status:string;mode:'mock'|'compatible';seq:number;agents:{id:string;state:string;typing?:boolean}[];messages:ServerMessage[];awaiting_user?:boolean;waiting_for_start?:boolean;drift?:Drift;outcome?:Outcome|null;outcome_pending?:boolean;end_reason?:string|null;goal?:string};
export type EngineEvent = {type:string;seq:number;session_id:string;agent_id?:string;data:any};
export type EngineConfig = {name:string;workspace_id:string;default_mode:'mock'|'compatible';live_available:boolean;provider_name:string};
// Archived server tables may hold lines from friends who have since left; they keep their old ids.
const PAST_SPEAKERS = new Set<string>(['lemon','sky','cocoa']);
const message = (m:ServerMessage):Message | undefined => {
  const speaker = m.speaker==='user'?'user':UI_AGENT[m.speaker]||(PAST_SPEAKERS.has(m.speaker)?m.speaker as PastId:undefined);
  return speaker ? {id:m.id,speaker,text:m.text,time:new Date(m.timestamp*1000).toLocaleTimeString('ko-KR',{hour:'2-digit',minute:'2-digit',hour12:false})} : undefined;
};
export function fromSnapshot(snapshot:Snapshot, existing?:Session, project='default'):Session {
  const agents=snapshot.agents.map(a=>UI_AGENT[a.id]).filter((id):id is AgentId=>!!id);
  return {...existing,id:existing?.id||snapshot.id,topic:existing?.renamed?existing.topic:snapshot.topic,project:existing?.project||project,
    created:existing?.created||new Date((snapshot.messages[0]?.timestamp||Date.now()/1000)*1000).toISOString(),
    agents:agents.length?agents:existing?.agents||['mint','purple','pink'],theme:existing?.theme||'default',drift:snapshot.drift||existing?.drift,
    messages:snapshot.messages.map(message).filter((m):m is Message=>!!m),notes:existing?.notes||'',step:snapshot.messages.length,
    outcome:snapshot.outcome??existing?.outcome??null,launching:undefined,outcomePending:!!snapshot.outcome_pending,goal:snapshot.goal||existing?.goal||'',
    engine:{id:snapshot.id,status:snapshot.status,mode:snapshot.mode,seq:snapshot.seq,awaitingUser:!!snapshot.awaiting_user,
      waitingForStart:!!snapshot.waiting_for_start,agents:snapshot.agents.filter(a=>UI_AGENT[a.id]).map(a=>({id:UI_AGENT[a.id],state:a.state,typing:!!a.typing}))}};
}
export function applyEngineEvent(session:Session,event:EngineEvent):Session {
  if(!session.engine||event.session_id!==session.engine.id)return session;
  if(event.type==='session_gone')return {...session,engine:{...session.engine,status:'archived',awaitingUser:false,agents:session.engine.agents.map(a=>({...a,typing:false,state:'IDLE'}))}};
  if(event.type==='snapshot')return event.data.status!=='archived'&&event.data.seq<session.engine.seq?session:fromSnapshot(event.data,session);
  if(event.seq<=session.engine.seq)return session;
  const engine={...session.engine,seq:event.seq,agents:session.engine.agents.map(a=>({...a}))};
  const data=event.data||{};
  const actor=engine.agents.find(a=>a.id===UI_AGENT[event.agent_id||'']);
  if(actor&&data.state){actor.state=data.state;actor.typing=!!data.typing;}
  const states:Record<string,string>={session_started:'running',session_paused:'paused',session_resumed:'running',session_ended:'ended'};
  if(states[event.type])engine.status=states[event.type];
  if(event.type==='conversation_idle')engine.awaitingUser=true;
  if(['user_spoke','conversation_continued','session_resumed'].includes(event.type))engine.awaitingUser=false;
  if(event.type==='user_spoke')engine.waitingForStart=false;
  if(['paused','ended'].includes(engine.status))engine.agents.forEach(a=>{a.typing=false;a.state='IDLE';});
  // The opening line shown while the table was being opened gives way to the server's copy.
  let messages=event.type==='user_spoke'?session.messages.filter(m=>!m.id.startsWith('launch-')):[...session.messages];
  if(data.message&&['agent_speaking','agent_finished','agent_interrupted','user_spoke'].includes(event.type)){
    const m=message(data.message);
    if(m){
      if(event.type==='agent_speaking')m.text=''; // The following speech_chunk owns these bytes.
      const index=messages.findIndex(x=>x.id===m.id);
      if(index<0){if(m.text.trim()||event.type==='agent_speaking')messages.push(m);}
      else if(event.type!=='agent_speaking'){
        if(m.text.trim())messages[index]=m;
        else if(!messages[index].text.trim())messages.splice(index,1);
      }
    }
  }
  if(event.type==='speech_chunk'){
    const index=messages.findIndex(m=>m.id===data.message_id);
    if(index>=0)messages[index]={...messages[index],text:messages[index].text+data.text};
  }
  const outcome=event.type==='outcome_ready'?data.outcome:session.outcome;
  const outcomePending=event.type==='outcome_started'?true:event.type==='outcome_ready'?false:session.outcomePending;
  const goal=event.type==='goal_updated'&&typeof data.goal==='string'?data.goal:session.goal;
  return {...session,engine,messages,outcome,outcomePending,goal,topic:event.type==='session_updated'?data.topic:session.topic};
}
export class EngineError extends Error {
  constructor(public code:string){super(code);}
}
export const errorText=(error:unknown) => {
  const code=error instanceof EngineError?error.code:'';
  return ({api_key_not_configured:'대화 연결 설정을 먼저 확인해 주세요.',session_ended:'이미 마친 대화예요. 새 테이블을 열어 주세요.',
    session_not_found:'서버가 다시 시작돼 이 대화는 기록으로 보관돼요.',active_session_limit:'다른 테이블의 대화를 마친 뒤 다시 열어 주세요.',share_limit:'체험용으로 열 수 있는 테이블을 모두 썼어요. 고마워요!',feedback_limit:'오늘은 의견을 충분히 보내 주셨어요. 내일 또 들려주세요!',feedback_empty:'보낼 내용을 적어 주세요.',share_code_required:'입장 코드를 다시 입력해 주세요. 새로고침하면 입력 화면이 나와요.',
    daily_quota_exhausted:'오늘의 모델 사용량을 모두 사용했어요. 대화는 보관돼요.',credit_required:'OpenRouter 크레딧을 확인해 주세요. 대화는 일시정지했어요.',authentication_failed:'OpenRouter 키를 확인해 주세요. 대화는 일시정지했어요.'} as Record<string,string>)[code]||'연결하지 못했어요. 입력한 내용은 그대로 두었으니 잠시 후 다시 보내 주세요.';
};
export async function request<T>(path:string,body?:unknown,method?:string):Promise<T>{
  const response=await fetch(path,{method:method||(body===undefined?'GET':'POST'),headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
  if(!response.ok){let code='connection_failed';try{const data=await response.json();if(typeof data.detail==='string')code=data.detail;}catch{}throw new EngineError(code);}
  return response.json();
}
/** Ask the server to (re)write the table's result; it never adds dialogue. */
export const requestOutcome=(id:string)=>request<Outcome>(`/api/sessions/${id}/result`,{});
export async function sendUserMessage(id:string,text:string,onSnapshot:(snapshot:Snapshot)=>void,onSyncError:()=>void){
  await request(`/api/sessions/${id}/message`,{text});
  // Acceptance is final even when refreshing the transcript temporarily fails.
  try{onSnapshot(await request<Snapshot>(`/api/sessions/${id}`));}
  catch{onSyncError();}
}
export function importHistory(store:Store,rows:{id:string;topic:string;status:string;mode:'mock'|'compatible';updated_at:number}[]):Store{
  const sessions=[...store.sessions];
  for(const row of rows){
    const index=sessions.findIndex(s=>(s.engine?.id||s.id)===row.id);
    if(index>=0){
      const existing=sessions[index];
      if(existing.engine){
        const placeholder=existing.engine.seq===0;
        sessions[index]={...existing,...(placeholder?{topic:row.topic,created:new Date((row.updated_at||Date.now()/1000)*1000).toISOString()}:{}),
          engine:{...existing.engine,...(placeholder?{status:row.status,mode:row.mode}:row.status==='archived'?{status:row.status}:{})}};
      }
      continue;
    }
    sessions.push({id:row.id,topic:row.topic,project:'',created:new Date((row.updated_at||Date.now()/1000)*1000).toISOString(),
      agents:['mint','purple','pink'],theme:'default',messages:[],notes:'',step:0,
      engine:{id:row.id,status:row.status,mode:row.mode,seq:0,awaitingUser:false,waitingForStart:false,agents:[]}});
  }
  return {...store,sessions};
}
