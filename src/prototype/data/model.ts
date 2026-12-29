import { tr } from '../i18n';
export type AgentId = 'mint' | 'purple' | 'pink';
/** Seats drawn in the approved table art. New friends sit in a free seat until their own art exists. */
export type SeatId = 'mint' | 'purple' | 'pink';
export const MAX_FRIENDS = 3;
/** Friends who used to sit at the table: new tables can't pick them, but their old lines stay readable. */
export type PastId = 'lemon' | 'sky' | 'cocoa';
export type Speaker = AgentId | PastId | 'user';
export const pastFriends:Record<PastId,{name:string;color:string;ink:string}> = {
 lemon:{name:tr('레몬','Lemon'),color:'#fddc8a',ink:'#8a5a00'},sky:{name:tr('하늘','Sky'),color:'#a9d6fb',ink:'#1d5a93'},cocoa:{name:tr('코코','Coco'),color:'#e3c3a4',ink:'#6b4325'},
};
export type Message = {id:string; speaker:Speaker; text:string; time:string};
/** How far friends may wander from the topic and the user's questions. */
export type Drift = 'deep' | 'balanced' | 'wild';
/** How fast friends pass lines to each other; a reply to the user never waits. */
export type Speed = 'slow' | 'normal' | 'fast';
export const SPEEDS:{id:Speed;name:string;hint:string}[] = [{id:'slow',name:tr('느리게','Slow'),hint:tr('한 마디마다 17초쯤 쉬어요','About 17 seconds between lines')},{id:'normal',name:tr('보통','Normal'),hint:tr('한 마디마다 6초쯤 쉬어요','About 6 seconds between lines')},{id:'fast',name:tr('빠르게','Fast'),hint:tr('한 마디마다 2초쯤 쉬어요','About 2 seconds between lines')}];
export const DRIFTS:{id:Drift;name:string;caption:string}[] = [
 {id:'deep',name:tr('파고들기','Dig deep'),caption:tr('주제와 내 질문에 붙어서 깊게','Stay close to the topic and my questions')},
 {id:'balanced',name:tr('적당히','Balanced'),caption:tr('가끔 옆길로 새도 다시 돌아와요','Wander a little, then come back')},
 {id:'wild',name:tr('마음껏','Free'),caption:tr('엉뚱한 곳까지 자유롭게 뻗어 가요','Roam freely, even to odd places')},
];
export type EngineState = {id:string; status:string; mode:'mock'|'compatible'; seq:number; awaitingUser:boolean; waitingForStart:boolean; agents:{id:AgentId;state:string;typing:boolean}[];
 /** Why this round of talk ended (confidence / saturated / gathered); the table asks whether to go on. */
 concluded?:string|null};
export type Session = {id:string; topic:string; project:string; created:string; agents:AgentId[]; theme:string; drift?:Drift; messages:Message[]; notes:string; step:number; engine?:EngineState;
 /** Set when the user retitles a closed table locally; the server's archived topic no longer overrides it. */
 renamed?:boolean;
 /** The table's take-away written by the server (see bstom/outcome.py); shown in the Notes tab and the recap. */
 outcome?:Outcome|null; outcomePending?:boolean;
 /** The user chose to finish an ended table (not to go on); the summary card stops asking. Reset when it reopens. */
 settled?:boolean;
 /** What the user said about the talk's length, and after how many friend lines (see LengthAsk). */
 lengthVote?:{answer:LengthAnswer; at:number};
 /** Set while a new table is being opened (before the server answers); drives the start-up progress. */
 launching?:'table'|'message'|'failed';
 /** The shared goal the friends keep in view; set from the user's opening line and revised by the user's lines. */
 goal?:string};
export type LengthAnswer = 'short'|'right'|'long';
export type Outcome = {source:string; status:string; upto_turn:number; end_reason?:string|null; text:string;
 deliverable?:string; open?:string[]; insights?:string[]; next_steps?:string[]; to_verify?:string[]; highlights?:{turn:string;name:string;text:string}[];
 checks?:{constraint:string; outcome:string; scope?:string; evidence:string}[]};
export type Idea = {id:string; title:string; text:string; tags:string[]; sessionId:string; speaker?:Speaker; messageId?:string; picked?:boolean; createdAt?:string};
export const ideaTitle=(text:string)=>text.length>30?text.slice(0,30)+'…':text;
/** `project` is where the next new table goes: '' (the default) keeps it out of any project, in the chat list. */
export type Store = {version:1; projects:{id:string;name:string}[]; project:string; sessions:Session[]; active:string; ideas:Idea[]; name:string; reduceMotion:boolean;legacyImported?:boolean;unfiledChats?:boolean;sampleRemoved?:boolean};
export const asset = (path:string) => `/static/assets/pastel/${path}`;
export type Friend = {
 id:AgentId; name:string; role:string; description:string;
 traits:string[]; voice:string; sample:string; color:string; ink:string;
};
export const agents:Friend[] = [
 {id:'mint',name:tr('민트','Mint'),role:tr('가능성을 여는 탐험가','The explorer who opens possibilities'),description:tr('익숙한 생각에 작은 물음표를 붙여요. 평범한 장면에서 이상한 점을 찾아 새 방향으로 살짝 틀어요.','Puts a small question mark on familiar ideas. Spots the odd thing in an ordinary scene and nudges the talk somewhere new.'),
  traits:tr('호기심|의외의 연결|방향 전환','Curiosity|Unexpected links|Changing direction').split('|'),voice:tr('잘 들뜨고 빠른 말투','Quick and easily excited'),sample:tr('근데 그거 말고, 반대로 해 보면 어때?','Wait, what if we flipped it around?'),color:'#9fe6c3',ink:'#1f6b47'},
 {id:'purple',name:tr('보라','Violet'),role:tr('생각을 잇는 설계자','The builder who connects ideas'),description:tr('흩어진 아이디어를 오늘 바로 해볼 수 있는 작은 실험으로 바꿔요.','Turns scattered ideas into a small experiment you can try today.'),
  traits:tr('차분함|손이 먼저|구체적인 방법','Calm|Hands-on|Concrete steps').split('|'),voice:tr('짧고 또박또박한 말투','Short and clear'),sample:tr('일단 종이컵 세 개로 먼저 해 보자.','Let\'s try it with three paper cups first.'),color:'#d7c6f7',ink:'#5a3f8c'},
 {id:'pink',name:tr('핑크','Pink'),role:tr('마음을 읽는 공감가','The friend who reads feelings'),description:tr('그 순간 사람이 어떤 기분일지 상상하고, 엉뚱하지만 와닿는 비유로 말해요.','Imagines how people feel in the moment and says it with odd but fitting comparisons.'),
  traits:tr('다정함|감정 상상|엉뚱한 비유','Warm|Imagining feelings|Playful comparisons').split('|'),voice:tr('따뜻하고 표현이 풍부한 말투','Warm and expressive'),sample:tr('그거 비 오는 날 우산 빌려준 기분일 것 같아.','That feels like lending someone an umbrella on a rainy day.'),color:'#ffbfcb',ink:'#9b2f48'},
];
export const friendOf=(id:string)=>agents.find(a=>a.id===id);
export const isFriend=(id:string):id is AgentId=>agents.some(a=>a.id===id);
/** Display name for any speaker, including friends who have since left the roster. */
/** The profile name as shown: the untouched default '나' reads as 'Me' in English. */
export const displayName=(name:string)=>name==='나'?tr('나','Me'):name;
export const speakerName=(id:string,me:string)=>id==='user'?displayName(me):friendOf(id)?.name||pastFriends[id as PastId]?.name||tr('이전 친구','Former friend');
/** Original friends keep their own seat; new friends fill the remaining seats left → right → back. */
export const themes=[{id:'default',name:tr('기본 공간','Default'),caption:tr('가볍게 생각을 펼치는 곳','A light place to spread ideas')},{id:'forest',name:tr('숲','Forest'),caption:tr('싱그러운 영감의 산책','A fresh walk for inspiration')},{id:'lab',name:tr('연구실','Lab'),caption:tr('호기심이 실험이 되는 곳','Where curiosity becomes experiments')},{id:'space',name:tr('우주','Space'),caption:tr('상상의 경계 너머로','Beyond the edge of imagination')},{id:'cafe',name:tr('카페','Cafe'),caption:tr('커피 한 잔, 새로운 생각','A cup of coffee, a new idea')},{id:'library',name:tr('도서관','Library'),caption:tr('차분하게 깊어지는 생각','Calm, deepening thoughts')}];
export const uid=()=>crypto.randomUUID();
export const time=()=>new Date().toLocaleTimeString(tr('ko-KR','en-US'),{hour:'2-digit',minute:'2-digit',hour12:false});
/** A first visit starts empty: no example table or idea, so nothing in the sidebar looks like someone else's chat. */
export function seed():Store {const s=blankSession('');return {version:1,projects:[],project:'',unfiledChats:true,sampleRemoved:true,sessions:[s],active:s.id,ideas:[],name:tr('나','Me'),reduceMotion:false};}
/** Older builds seeded every new browser with an example table ("부산에서 보내는 느긋한 주말") and an example idea.
 *  They were never real conversations (no server table), so they are removed once; a table the user really had
 *  under that title has a server engine or lines of their own and stays. */
const SAMPLE_TOPIC='부산에서 보내는 느긋한 주말',SAMPLE_USER_LINE='좋아! 저녁에는 쉬어갈 수 있는 아늑한 곳도 찾아보자.';
export const isSample=(s:Session)=>!s.engine&&s.topic===SAMPLE_TOPIC&&s.messages.filter(m=>m.speaker==='user').every(m=>m.text===SAMPLE_USER_LINE)&&s.messages.length<=4;
export function removeSamples(store:Store):Store{
 if(store.sampleRemoved)return store;
 const gone=store.sessions.filter(isSample).map(s=>s.id);
 const cleaned={...store,ideas:store.ideas.filter(i=>i.id!=='welcome-idea')};
 return {...(gone.length?dropSessions(cleaned,gone):cleaned),sampleRemoved:true};
}
/** A placeholder that keeps the store valid once every table is deleted; never listed. */
export const blankSession=(project:string):Session=>({id:uid(),topic:tr('새 브레인스토밍','New brainstorm'),project,created:new Date().toISOString(),agents:agents.map(a=>a.id),theme:'default',messages:[],notes:'',step:0});
export const isBlank=(s:Session)=>!s.engine&&!s.messages.length;
/** Drop tables (and the ideas saved from them) while keeping at least one session and a valid active one. */
export function dropSessions(store:Store,ids:string[]):Store{
 const gone=new Set(ids);
 let sessions=store.sessions.filter(s=>!gone.has(s.id));
 if(!sessions.length)sessions=[blankSession(store.project)];
 const active=sessions.some(s=>s.id===store.active)?store.active:(sessions.find(s=>s.project===store.project&&!isBlank(s))||sessions.find(s=>!isBlank(s))||sessions[0]).id;
 return {...store,sessions,active,ideas:store.ideas.filter(i=>!gone.has(i.sessionId))};
}
/** Remove a project folder; its tables move out to the chat list (nothing is deleted). */
export function dropProject(store:Store,id:string):Store{
 return {...store,projects:store.projects.filter(p=>p.id!==id),project:store.project===id?'':store.project,
  sessions:store.sessions.map(s=>s.project===id?{...s,project:''}:s)};
}
/** One-time move to unfiled chats: new tables stop landing in whichever folder was last picked, and the
 *  sample "여행의 발견" folder goes away with its tables moved out to the chat list. */
export function unfileChats(store:Store):Store{
 if(store.unfiledChats)return store;
 const sample=store.projects.find(p=>p.id==='travel'&&p.name==='여행의 발견');
 const next=sample?dropProject(store,sample.id):store;
 return {...next,project:'',unfiledChats:true};
}
export const STORAGE_KEY='bstom.pastel.prototype.v1';
/** The account this browser last showed ('' for a guest). Read once: a change always reloads the page, so a guest's
 *  and an account's chats, notes and ideas are never written into each other. */
export const SPACE_KEY='bstom.space';
export const SPACE=(()=>{try{const v=globalThis.localStorage?.getItem(SPACE_KEY)||'';return /^[0-9a-f]{12}$/.test(v)?v:'';}catch{return '';}})();
export const STORE_KEY=SPACE?`${STORAGE_KEY}.${SPACE}`:STORAGE_KEY;
/** A guest's chats, folders and ideas added to what the account already had in this browser. */
export function mergeStores(mine:Store,guest:Store):Store{
 const add=<T extends {id:string}>(a:T[],b:T[])=>[...a,...b.filter(x=>!a.some(y=>y.id===x.id))];
 const sessions=add(mine.sessions,guest.sessions.filter(s=>!isBlank(s)));
 return {...mine,sessions,projects:add(mine.projects,guest.projects),ideas:add(mine.ideas,guest.ideas),
  name:['나','Me'].includes(mine.name)?guest.name:mine.name};
}
export function migrateLegacy(store:Store,raw:any,preferLegacy=false):Store {
 if(store.legacyImported)return store;
 const result={...store,legacyImported:true,projects:[...store.projects],sessions:[...store.sessions],ideas:[...store.ideas]};
 if(!raw||typeof raw!=='object')return result;
 for(const p of [{id:'default',name:'내 테이블'},...(Array.isArray(raw.projects)?raw.projects:[])])if(typeof p?.id==='string'&&typeof p?.name==='string'&&!result.projects.some(v=>v.id===p.id))result.projects.push({id:p.id,name:p.name});
 if(preferLegacy&&result.projects.some(p=>p.id===raw.activeProject))result.project=raw.activeProject;
 if(typeof raw.name==='string'&&(preferLegacy||result.name==='나'))result.name=raw.name;
 const ensure=(id:string)=>{
  let s=result.sessions.find(v=>v.id===id||v.engine?.id===id);
  if(!s){s={id,topic:'이전 대화',project:result.projects.some(p=>p.id===raw.sessionProjects?.[id])?raw.sessionProjects[id]:result.project,created:new Date().toISOString(),agents:['mint','purple','pink'],theme:'default',messages:[],notes:'',step:0,engine:{id,status:'archived',mode:'compatible',seq:0,awaitingUser:false,waitingForStart:false,agents:[]}};result.sessions.push(s);}
  return s;
 };
 if(typeof raw.activeId==='string'){ensure(raw.activeId);if(preferLegacy)result.active=raw.activeId;}
 for(const [id,note] of Object.entries(raw.notes||{}))if(typeof note==='string'){
  const s=ensure(id);if(!s.notes)result.sessions[result.sessions.indexOf(s)]={...s,notes:note};
 }
 for(const item of Array.isArray(raw.ideas)?raw.ideas:[])if(typeof item?.sessionId==='string'&&typeof item?.text==='string'&&typeof item?.key==='string'){
  const id=`legacy:${item.key}`;ensure(item.sessionId);
  if(!result.ideas.some(i=>i.id===id))result.ideas.push({id,title:item.text.slice(0,30),text:item.text,tags:['이전 보관함'],sessionId:item.sessionId});
 }
 return result;
}
const seatable=(id:unknown)=>typeof id==='string'&&isFriend(id);
/** Friends removed from the roster leave their seats, but what they said (and ideas credited to them) stays in the record. */
function prune(value:any){
 if(!value||!Array.isArray(value.sessions))return value;
 for(const s of value.sessions){
  if(Array.isArray(s.agents)){s.agents=s.agents.filter(seatable);if(!s.agents.length)s.agents=agents.map(a=>a.id);}
  if(Array.isArray(s.engine?.agents))s.engine.agents=s.engine.agents.filter((a:{id:unknown})=>seatable(a.id));
 }
 return value;
}
export function load():Store {
 let saved:Store|undefined,legacy:any;
 try{const value=prune(JSON.parse(localStorage.getItem(STORE_KEY)||'null'));if(value?.version===1&&Array.isArray(value.sessions)&&value.sessions.length&&Array.isArray(value.projects)&&Array.isArray(value.ideas)&&value.sessions.every((s:Session)=>Array.isArray(s.messages)&&Array.isArray(s.agents)&&s.agents.length&&s.agents.every(a=>agents.some(b=>b.id===a))))saved=value;}catch{}
 if(!SPACE)try{legacy=JSON.parse(localStorage.getItem('bstom.ui.v1')||'null');}catch{}
 return removeSamples(unfileChats(migrateLegacy(saved||seed(),legacy,!saved)));
}
