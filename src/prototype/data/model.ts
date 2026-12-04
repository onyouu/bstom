export type AgentId = 'mint' | 'purple' | 'pink' | 'lemon' | 'sky' | 'cocoa';
/** Seats drawn in the approved table art. New friends sit in a free seat until their own art exists. */
export type SeatId = 'mint' | 'purple' | 'pink';
export const SEATS: SeatId[] = ['mint','purple','pink'];
export const MAX_FRIENDS = 3;
export type Message = {id:string; speaker:AgentId|'user'; text:string; time:string};
export type EngineState = {id:string; status:string; mode:'mock'|'compatible'; seq:number; awaitingUser:boolean; waitingForStart:boolean; agents:{id:AgentId;state:string;typing:boolean}[]};
export type Session = {id:string; topic:string; project:string; created:string; agents:AgentId[]; theme:string; messages:Message[]; notes:string; step:number; engine?:EngineState};
export type Idea = {id:string; title:string; text:string; tags:string[]; sessionId:string; speaker?:AgentId|'user'; messageId?:string; picked?:boolean; createdAt?:string};
export const ideaTitle=(text:string)=>text.length>30?text.slice(0,30)+'…':text;
export type Store = {version:1; projects:{id:string;name:string}[]; project:string; sessions:Session[]; active:string; ideas:Idea[]; name:string; reduceMotion:boolean;legacyImported?:boolean};
export const asset = (path:string) => `/static/assets/pastel/${path}`;
export type Friend = {
 id:AgentId; name:string; role:string; description:string;
 traits:string[]; voice:string; sample:string; color:string; ink:string; hasArt:boolean;
};
export const agents:Friend[] = [
 {id:'mint',name:'민트',role:'가능성을 여는 탐험가',description:'익숙한 생각에 작은 물음표를 붙여요. 평범한 장면에서 이상한 점을 찾아 새 방향으로 살짝 틀어요.',
  traits:['호기심','의외의 연결','방향 전환'],voice:'잘 들뜨고 빠른 말투',sample:'근데 그거 말고, 반대로 해 보면 어때?',color:'#9fe6c3',ink:'#1f6b47',hasArt:true},
 {id:'purple',name:'보라',role:'생각을 잇는 설계자',description:'흩어진 아이디어를 오늘 바로 해볼 수 있는 작은 실험으로 바꿔요.',
  traits:['차분함','손이 먼저','구체적인 방법'],voice:'짧고 또박또박한 말투',sample:'일단 종이컵 세 개로 먼저 해 보자.',color:'#d7c6f7',ink:'#5a3f8c',hasArt:true},
 {id:'pink',name:'핑크',role:'마음을 읽는 공감가',description:'그 순간 사람이 어떤 기분일지 상상하고, 엉뚱하지만 와닿는 비유로 말해요.',
  traits:['다정함','감정 상상','엉뚱한 비유'],voice:'따뜻하고 표현이 풍부한 말투',sample:'그거 비 오는 날 우산 빌려준 기분일 것 같아.',color:'#ffbfcb',ink:'#9b2f48',hasArt:true},
 {id:'lemon',name:'레몬',role:'현실을 챙기는 점검러',description:'시간·돈·귀찮음 같은 걸림돌을 짚되, 막지 않고 "그럼 이렇게 하면 되지"로 살려 내요.',
  traits:['솔직함','현실 조건','해결 방법'],voice:'씩씩하고 시원한 말투',sample:'좋은데 만 원 넘으면 아무도 안 해. 반값으로 줄여 보자.',color:'#fddc8a',ink:'#8a5a00',hasArt:false},
 {id:'sky',name:'하늘',role:'만약을 던지는 몽상가',description:'"만약에 ~라면?"으로 조건 하나를 끝까지 밀어 보고, 엉뚱한 상상에서 쓸 만한 조각을 건져요.',
  traits:['느긋함','큰 상상','만약에'],voice:'느릿하고 몽글몽글한 말투',sample:'만약에 중력이 반만 있으면, 이 의자는 어떻게 생겼을까?',color:'#a9d6fb',ink:'#1d5a93',hasArt:false},
 {id:'cocoa',name:'코코',role:'이야기를 모으는 수집가',description:'책·영화·다른 나라 풍습 속 비슷한 이야기를 끌어와 생각에 살을 붙여요.',
  traits:['포근함','비슷한 사례','이야기'],voice:'포근하고 수다스러운 말투',sample:'어디서 봤는데, 북유럽엔 이런 걸 같이 하는 날이 있대.',color:'#e3c3a4',ink:'#6b4325',hasArt:false},
];
export const friendOf=(id:string)=>agents.find(a=>a.id===id);
/** Original friends keep their own seat; new friends fill the remaining seats left → right → back. */
export function seatPlan(selected:AgentId[]):Partial<Record<SeatId,AgentId>>{
 const plan:Partial<Record<SeatId,AgentId>>={};
 for(const id of selected)if((SEATS as string[]).includes(id))plan[id as SeatId]=id;
 const free=(['purple','pink','mint'] as SeatId[]).filter(s=>!plan[s]);
 for(const id of selected)if(!(SEATS as string[]).includes(id)&&free.length)plan[free.shift()!]=id;
 return plan;
}
export const themes=[{id:'default',name:'기본 공간',caption:'가볍게 생각을 펼치는 곳'},{id:'forest',name:'숲',caption:'싱그러운 영감의 산책'},{id:'lab',name:'연구실',caption:'호기심이 실험이 되는 곳'},{id:'space',name:'우주',caption:'상상의 경계 너머로'},{id:'cafe',name:'카페',caption:'커피 한 잔, 새로운 생각'},{id:'library',name:'도서관',caption:'차분하게 깊어지는 생각'}];
export const uid=()=>crypto.randomUUID();
export const time=()=>new Date().toLocaleTimeString('ko-KR',{hour:'2-digit',minute:'2-digit',hour12:false});
export function demoText(topic:string,step:number){
 const travel=/부산|여행/.test(topic);
 return travel ? ['바다가 보이는 곳에서 시작하면 어떨까? 해운대 산책하고, 근처 작은 카페도 들르자.','좋아! 첫날은 바다 쪽, 둘째 날은 감천문화마을로 묶으면 이동도 편하겠다.','일정을 꽉 채우기보다, 마음에 드는 곳에 조금 더 머물 시간도 있으면 좋겠어.','비가 오면 갈 수 있는 실내 코스도 하나쯤 골라 두자.','그럼 꼭 가고 싶은 곳 세 개만 먼저 정해 볼까?'][step%5] : [`“${topic}”에서 가장 바꾸고 싶은 한 가지부터 찾아볼까?`,'작게 시작해 보면 좋겠다. 하루 안에 해 볼 수 있는 실험으로 바꿔 보자.','이걸 처음 만나는 사람은 어떤 기분일까? 그 순간부터 상상해 보고 싶어.','당연하게 생각한 조건 하나를 빼 보면, 다른 방법이 보일지도 몰라.','마음에 드는 생각 하나를 골라서 다음 단계까지 이어 볼까?'][step%5];
}
export function createSession(topic:string, project:string, selected:AgentId[],theme='default'):Session {return {id:uid(),topic,project,created:new Date().toISOString(),agents:selected,theme,messages:[{id:uid(),speaker:selected[0],text:demoText(topic,0),time:time()}],notes:'',step:1};}
export function seed():Store {const s=createSession('부산에서 보내는 느긋한 주말','travel',['mint','purple','pink']);s.messages=[...agents.slice(0,3).map((a,i)=>({id:uid(),speaker:a.id,text:demoText(s.topic,i),time:`10:0${i+3}`})),{id:uid(),speaker:'user' as const,text:'좋아! 저녁에는 쉬어갈 수 있는 아늑한 곳도 찾아보자.',time:'10:06'}];s.step=3;return {version:1,projects:[{id:'travel',name:'여행의 발견'},{id:'daily',name:'일상 속 아이디어'},{id:'side',name:'나의 사이드 프로젝트'}],project:'travel',sessions:[s],active:s.id,ideas:[{id:'welcome-idea',title:'계획에 빈칸 남기기',text:'꼭 가고 싶은 곳만 정하고, 나머지는 그날의 기분에 맡기는 여행. 우연히 만난 작은 가게도 여행의 일부가 되도록.',tags:['여행','작은 발견'],sessionId:s.id}],name:'나',reduceMotion:false};}
export const STORAGE_KEY='bstom.pastel.prototype.v1';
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
export function load():Store {
 let saved:Store|undefined,legacy:any;
 try{const value=JSON.parse(localStorage.getItem(STORAGE_KEY)||'null');if(value?.version===1&&Array.isArray(value.sessions)&&value.sessions.length&&Array.isArray(value.projects)&&value.projects.length&&Array.isArray(value.ideas)&&value.sessions.every((s:Session)=>Array.isArray(s.messages)&&Array.isArray(s.agents)&&s.agents.length&&s.agents.every(a=>agents.some(b=>b.id===a))))saved=value;}catch{}
 try{legacy=JSON.parse(localStorage.getItem('bstom.ui.v1')||'null');}catch{}
 return migrateLegacy(saved||seed(),legacy,!saved);
}
