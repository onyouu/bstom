export type AgentId = 'mint' | 'purple' | 'pink';
export type Message = {id:string; speaker:AgentId|'user'; text:string; time:string};
export type EngineState = {id:string; status:string; mode:'mock'|'compatible'; seq:number; awaitingUser:boolean; waitingForStart:boolean; agents:{id:AgentId;state:string;typing:boolean}[]};
export type Session = {id:string; topic:string; project:string; created:string; agents:AgentId[]; theme:string; messages:Message[]; notes:string; step:number; engine?:EngineState};
export type Idea = {id:string; title:string; text:string; tags:string[]; sessionId:string; speaker?:AgentId|'user'; messageId?:string; picked?:boolean; createdAt?:string};
export const ideaTitle=(text:string)=>text.length>30?text.slice(0,30)+'…':text;
export type Store = {version:1; projects:{id:string;name:string}[]; project:string; sessions:Session[]; active:string; ideas:Idea[]; name:string; reduceMotion:boolean;legacyImported?:boolean};
export const asset = (path:string) => `/static/assets/pastel/${path}`;
export const agents:{id:AgentId;name:string;role:string;description:string}[] = [
 {id:'mint',name:'민트',role:'가능성을 여는 탐험가',description:'익숙한 생각에 작은 물음표를 붙여요. 새로운 방향과 의외의 연결을 찾아요.'},
 {id:'purple',name:'보라',role:'생각을 잇는 설계자',description:'흩어진 아이디어를 차근차근 연결해요. 구체적인 방법을 함께 고민해요.'},
 {id:'pink',name:'핑크',role:'마음을 읽는 공감가',description:'사람의 마음에서 출발해요. 작지만 기분 좋은 경험을 찾아요.'},
];
export const themes=[{id:'default',name:'기본 공간',caption:'가볍게 생각을 펼치는 곳'},{id:'forest',name:'숲',caption:'싱그러운 영감의 산책'},{id:'lab',name:'연구실',caption:'호기심이 실험이 되는 곳'},{id:'space',name:'우주',caption:'상상의 경계 너머로'},{id:'cafe',name:'카페',caption:'커피 한 잔, 새로운 생각'},{id:'library',name:'도서관',caption:'차분하게 깊어지는 생각'}];
export const uid=()=>crypto.randomUUID();
export const time=()=>new Date().toLocaleTimeString('ko-KR',{hour:'2-digit',minute:'2-digit',hour12:false});
export function demoText(topic:string,step:number){
 const travel=/부산|여행/.test(topic);
 return travel ? ['바다가 보이는 곳에서 시작하면 어떨까? 해운대 산책하고, 근처 작은 카페도 들르자.','좋아! 첫날은 바다 쪽, 둘째 날은 감천문화마을로 묶으면 이동도 편하겠다.','일정을 꽉 채우기보다, 마음에 드는 곳에 조금 더 머물 시간도 있으면 좋겠어.','비가 오면 갈 수 있는 실내 코스도 하나쯤 골라 두자.','그럼 꼭 가고 싶은 곳 세 개만 먼저 정해 볼까?'][step%5] : [`“${topic}”에서 가장 바꾸고 싶은 한 가지부터 찾아볼까?`,'작게 시작해 보면 좋겠다. 하루 안에 해 볼 수 있는 실험으로 바꿔 보자.','이걸 처음 만나는 사람은 어떤 기분일까? 그 순간부터 상상해 보고 싶어.','당연하게 생각한 조건 하나를 빼 보면, 다른 방법이 보일지도 몰라.','마음에 드는 생각 하나를 골라서 다음 단계까지 이어 볼까?'][step%5];
}
export function createSession(topic:string, project:string, selected:AgentId[],theme='default'):Session {return {id:uid(),topic,project,created:new Date().toISOString(),agents:selected,theme,messages:[{id:uid(),speaker:selected[0],text:demoText(topic,0),time:time()}],notes:'',step:1};}
export function seed():Store {const s=createSession('부산에서 보내는 느긋한 주말','travel',['mint','purple','pink']);s.messages=[...agents.map((a,i)=>({id:uid(),speaker:a.id,text:demoText(s.topic,i),time:`10:0${i+3}`})),{id:uid(),speaker:'user' as const,text:'좋아! 저녁에는 쉬어갈 수 있는 아늑한 곳도 찾아보자.',time:'10:06'}];s.step=3;return {version:1,projects:[{id:'travel',name:'여행의 발견'},{id:'daily',name:'일상 속 아이디어'},{id:'side',name:'나의 사이드 프로젝트'}],project:'travel',sessions:[s],active:s.id,ideas:[{id:'welcome-idea',title:'계획에 빈칸 남기기',text:'꼭 가고 싶은 곳만 정하고, 나머지는 그날의 기분에 맡기는 여행. 우연히 만난 작은 가게도 여행의 일부가 되도록.',tags:['여행','작은 발견'],sessionId:s.id}],name:'나',reduceMotion:false};}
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
