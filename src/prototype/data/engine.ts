import type {AgentId, Drift, Message, Outcome, PastId, Session, Store} from './model';
import { tr } from '../i18n';

export const SERVER_AGENT: Record<AgentId,string> = {mint:'naru',purple:'sol',pink:'mio'};
export const UI_AGENT: Record<string,AgentId> = Object.fromEntries(Object.entries(SERVER_AGENT).map(([ui,server])=>[server,ui as AgentId]));
export type ServerMessage = {id:string;speaker:string;text:string;timestamp:number;finished?:boolean};
export type Snapshot = {id:string;topic:string;status:string;mode:'mock'|'compatible';seq:number;agents:{id:string;state:string;typing?:boolean}[];messages:ServerMessage[];awaiting_user?:boolean;waiting_for_start?:boolean;drift?:Drift;outcome?:Outcome|null;outcome_pending?:boolean;end_reason?:string|null;goal?:string;concluded?:string|null};
export type EngineEvent = {type:string;seq:number;session_id:string;agent_id?:string;data:any};
export type Credits = {enabled:boolean;remaining?:number;grant?:number;grant_left?:number;cycle?:'day'|'month';bonus?:number;period?:string;resets_at?:number;per_line?:number;service_full?:boolean;welcome?:{code:string;credits:number}};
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
      waitingForStart:!!snapshot.waiting_for_start,concluded:snapshot.awaiting_user?snapshot.concluded||null:null,agents:snapshot.agents.filter(a=>UI_AGENT[a.id]).map(a=>({id:UI_AGENT[a.id],state:a.state,typing:!!a.typing}))}};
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
  const states:Record<string,string>={session_started:'running',session_paused:'paused',session_resumed:'running',session_reopened:'running',session_ended:'ended'};
  if(states[event.type])engine.status=states[event.type];
  if(event.type==='conversation_idle')engine.awaitingUser=true;
  if(['user_spoke','conversation_continued','session_resumed','session_reopened'].includes(event.type)){engine.awaitingUser=false;engine.concluded=null;}
  if(event.type==='conversation_concluded')engine.concluded=data.cause||'confidence';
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
  return ({login_unavailable:tr('지금은 로그인할 수 없어요. 로그인 없이 계속 쓸 수 있어요.','Sign-in is not available right now. You can keep going without it.'),already_signed_in:tr('이미 로그인되어 있어요. 새로고침해 주세요.','You are already signed in. Please refresh.'),not_signed_in:tr('이미 로그아웃되어 있어요. 새로고침해 주세요.','You are already signed out. Please refresh.'),
    api_key_not_configured:tr('대화 연결 설정을 먼저 확인해 주세요.','Please check the connection settings first.'),session_ended:tr('이미 마친 대화예요. 새 테이블을 열어 주세요.','This chat has ended. Please open a new table.'),
    session_not_found:tr('서버가 다시 시작돼 이 대화는 기록으로 보관돼요.','The server restarted, so this chat was saved to your history.'),active_session_limit:tr('다른 테이블의 대화를 마친 뒤 다시 열어 주세요.','Please finish the chat at another table, then try again.'),share_limit:tr('체험용으로 열 수 있는 테이블을 모두 썼어요. 고마워요!','All the trial tables are used up. Thank you!'),feedback_limit:tr('오늘은 의견을 충분히 보내 주셨어요. 내일 또 들려주세요!','You have sent plenty of feedback today. Tell us more tomorrow!'),feedback_empty:tr('보낼 내용을 적어 주세요.','Please write something to send.'),share_code_required:tr('입장 코드를 다시 입력해 주세요. 새로고침하면 입력 화면이 나와요.','Please enter the access code again. Refresh to see the entry screen.'),
    daily_quota_exhausted:tr('오늘의 모델 사용량을 모두 사용했어요. 대화는 보관돼요.','Today’s model usage is used up. Your chat is saved.'),credit_required:tr('OpenRouter 크레딧을 확인해 주세요. 대화는 일시정지했어요.','Please check your OpenRouter credit. The chat is paused.'),authentication_failed:tr('OpenRouter 키를 확인해 주세요. 대화는 일시정지했어요.','Please check your OpenRouter key. The chat is paused.'),call_budget:tr('이 테이블의 사용 한도에 닿아 친구들이 멈췄어요. 대화는 그대로 남아 있고, 새 테이블에서 이어 갈 수 있어요.','This table reached its usage limit, so the friends stopped. The chat is kept; you can go on in a new table.'),cost_budget:tr('이 테이블의 사용 한도에 닿아 친구들이 멈췄어요. 대화는 그대로 남아 있고, 새 테이블에서 이어 갈 수 있어요.','This table reached its usage limit, so the friends stopped. The chat is kept; you can go on in a new table.'),spend_cap:tr('준비한 AI 대화 예산을 다 써서 친구들이 쉬고 있어요. 대화는 그대로 남아 있고, 예산이 채워지면 이어갈 수 있어요.','The friends are resting: the AI budget for this site is used up. Your chat is kept, and you can go on once it is refilled.'),credits_exhausted:tr('크레딧을 다 썼어요. 쿠폰을 등록하거나 다시 채워지면 이어서 이야기할 수 있어요.','You are out of credits. Redeem a coupon, or wait for the next refill, to keep talking.'),coupon_first_visit_only:tr('처음 온 분만 받을 수 있는 쿠폰이에요.','This coupon is only for first-time visitors.'),welcome_limit:tr('이 네트워크에서는 오늘 첫 방문 쿠폰을 모두 받았어요. 내일 다시 받아 주세요.','First-visit coupons for this network are used up today. Please try again tomorrow.'),too_many_guests:tr('이 네트워크에서 오늘 새로 온 분이 많아요. 구글로 로그인하면 바로 이어서 쓸 수 있어요.','Many new visitors came from this network today. Sign in with Google to keep going.'),too_many_tables:tr('짧은 시간에 테이블을 많이 열었어요. 조금 뒤에 다시 열어 주세요.','Too many tables were opened in a short time. Please try again later.'),too_many_messages:tr('조금만 천천히 보내 주세요. 1분 뒤에 다시 보낼 수 있어요.','A little slower, please. You can send again in a minute.'),too_many_requests:tr('요청이 너무 많아요. 1분 뒤에 다시 해 주세요.','Too many requests. Please try again in a minute.'),credits:tr('크레딧을 다 써서 친구들이 멈췄어요. 대화는 그대로 있어요. 프로필에서 쿠폰을 등록하면 이어가기로 다시 시작해요.','Out of credits, so the friends stopped. The chat is kept. Redeem a coupon in your profile, then press Continue.'),coupon_not_found:tr('없는 쿠폰 코드예요. 다시 확인해 주세요.','That coupon code does not exist. Please check it.'),coupon_expired:tr('기간이 지난 쿠폰이에요.','That coupon has expired.'),coupon_used_up:tr('모두 사용된 쿠폰이에요.','That coupon has been used up.'),coupon_already_used:tr('이미 등록한 쿠폰이에요.','You already redeemed this coupon.'),coupon_too_many_tries:tr('잘못된 코드를 여러 번 입력했어요. 잠시 후 다시 시도해 주세요.','Too many wrong codes. Please try again later.'),credits_not_used:tr('이 기기에서는 크레딧을 쓰지 않아요.','Credits are not used on this device.'),provider_unavailable:tr('모델 연결이 계속 실패해서 잠깐 멈췄어요. 잠시 후 이어가기를 눌러 주세요.','The model kept failing, so the chat paused. Press Continue in a moment.')} as Record<string,string>)[code]||tr('연결하지 못했어요. 입력한 내용은 그대로 두었으니 잠시 후 다시 보내 주세요.','Could not connect. Your text is still there, so please send it again in a moment.');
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
