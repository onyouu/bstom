import {test} from 'node:test';
import assert from 'node:assert/strict';
import Module from 'node:module';
import {fileURLToPath} from 'node:url';
import {join} from 'node:path';
import {buildSync} from 'esbuild';
import React from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {webcrypto} from 'node:crypto';
if(!globalThis.crypto)globalThis.crypto=webcrypto;

const root=fileURLToPath(new URL('../../',import.meta.url));
function load(entry){
  const built=buildSync({absWorkingDir:root,entryPoints:[entry],bundle:true,platform:'node',format:'cjs',jsx:'automatic',external:['react','react-dom'],write:false});
  const filename=join(root,'frontend-regression.cjs');
  const module=new Module(filename);module.paths=Module._nodeModulePaths(root);
  module._compile(built.outputFiles[0].text,filename);
  return module.exports;
}
const {fromSnapshot,applyEngineEvent,importHistory,sendUserMessage}=load('src/prototype/data/engine.ts');
const {migrateLegacy,load:loadStore,STORAGE_KEY,dropSessions,dropProject,isBlank,unfileChats}=load('src/prototype/data/model.ts');
const {BrainstormScene}=load('src/prototype/components/BrainstormScene.tsx');
const {TopicPage}=load('src/prototype/pages/Pages.tsx');
const {Header,Sidebar,RightPanel,ProjectPicker}=load('src/prototype/components/Layout.tsx');
const snapshot=()=>({id:'table',topic:'식물 탐구',status:'running',mode:'mock',seq:1,
  agents:[{id:'naru',state:'LISTENING'}],messages:[]});
const event=(type,seq,data)=>({type,session_id:'table',agent_id:'naru',seq,data});
const speech=(text)=>({id:'speech',speaker:'naru',text,timestamp:1});

test('an accepted message stays successful when refreshing its snapshot fails',async()=>{
  const original=globalThis.fetch,requests=[];let warned=0;
  globalThis.fetch=async(url,options)=>{
    requests.push({url,method:options.method});
    if(options.method==='POST')return {ok:true,json:async()=>({ok:true})};
    throw new Error('temporary connection loss');
  };
  try{
    await assert.doesNotReject(sendUserMessage('table','한 번만 전달',()=>assert.fail('No snapshot available'),()=>warned++));
    assert.equal(requests.filter(r=>r.method==='POST').length,1);
    assert.equal(warned,1);
  }finally{globalThis.fetch=original;}
});

test('a rejected message fails without querying or pretending it was accepted',async()=>{
  const original=globalThis.fetch;let calls=0;
  globalThis.fetch=async()=>{calls++;return {ok:false,json:async()=>({detail:'session_ended'})};};
  try{
    await assert.rejects(sendUserMessage('table','원고 유지',()=>assert.fail(),()=>assert.fail()),/session_ended/);
    assert.equal(calls,1);
  }finally{globalThis.fetch=original;}
});

test('a cancelled or failed unpublished speech never creates a transcript entry',()=>{
  for(const kind of ['agent_interrupted','agent_finished']){
    const result=applyEngineEvent(fromSnapshot(snapshot()),event(kind,2,{state:'INTERRUPTED',message:speech('')}));
    assert.deepEqual(result.messages,[]);
    assert.equal(result.engine.agents[0].state,'INTERRUPTED');
  }
});

test('published partial speech survives cancellation and duplicate chunks are ignored',()=>{
  let result=applyEngineEvent(fromSnapshot(snapshot()),event('agent_speaking',2,{state:'SPEAKING',message:speech('')}));
  const chunk=event('speech_chunk',3,{message_id:'speech',text:'이미 공개한 생각'});
  result=applyEngineEvent(result,chunk);result=applyEngineEvent(result,chunk);
  result=applyEngineEvent(result,event('agent_interrupted',4,{message:speech('이미 공개한 생각')}));
  assert.equal(result.messages.length,1);assert.equal(result.messages[0].text,'이미 공개한 생각');
});

test('finishing an empty pending bubble removes it',()=>{
  let result=applyEngineEvent(fromSnapshot(snapshot()),event('agent_speaking',2,{message:speech('')}));
  result=applyEngineEvent(result,event('agent_interrupted',3,{message:speech('')}));
  assert.deepEqual(result.messages,[]);
});

test('server metadata restores migrated history titles without overwriting notes or projects',()=>{
  const store={version:1,projects:[{id:'old',name:'탐구'}],project:'old',sessions:[],active:'table',ideas:[],name:'나',reduceMotion:false};
  const legacy={activeId:'table',notes:{table:'보관한 메모'},sessionProjects:{table:'old'},ideas:[{key:'idea',sessionId:'table',text:'보관한 생각'}]};
  const migrated=migrateLegacy(store,legacy,true);
  const rows=[{id:'table',topic:'원래 식물 탐구 제목',status:'archived',mode:'mock',updated_at:100}];
  const result=importHistory(migrated,rows);
  assert.equal(result.sessions[0].topic,rows[0].topic);
  assert.equal(result.sessions[0].notes,'보관한 메모');assert.equal(result.sessions[0].project,'old');
  assert.equal(result.ideas[0].text,'보관한 생각');
  assert.equal(migrated.sessions[0].topic,'이전 대화');
  assert.equal(importHistory(result,rows).sessions.length,1);
});

test('an older history list cannot rename a conversation already hydrated from its snapshot',()=>{
  const current=fromSnapshot({...snapshot(),seq:20,topic:'방금 수정한 주제'});
  const store={projects:[],project:'old',sessions:[current]};
  const result=importHistory(store,[{id:'table',topic:'이전 주제',status:'running',mode:'mock',updated_at:100}]);
  assert.equal(result.sessions[0].topic,'방금 수정한 주제');
});

test('an empty table shows no placeholder speech bubbles',()=>{
  const props={selected:['mint','purple','pink'],messages:[],stateFor:()=>({mode:'idle',facing:'front',isActive:false,expression:'neutral'}),paused:false,motionOff:true};
  const html=renderToStaticMarkup(React.createElement(BrainstormScene,props));
  for(const filler of ['이야기를 기다리고 있어요.','떠오르는 생각을 편하게 남겨 주세요.','해운대 근처에 머물면 어때?'])assert.ok(!html.includes(filler));
  const spoken=renderToStaticMarkup(React.createElement(BrainstormScene,{...props,messages:[{id:'m1',speaker:'mint',text:'실제 발언',time:''}]}));
  assert.ok(spoken.includes('실제 발언'));
});

test('the start screen has one accessible input and participant controls without the old wizard copy',()=>{
  const markup=renderToStaticMarkup(React.createElement(TopicPage,{topic:'',setTopic:()=>{},onNext:()=>{},selected:['mint','purple','pink'],onSelected:()=>{}}));
  assert.equal((markup.match(/<textarea/g)||[]).length,1);
  assert.equal((markup.match(/aria-pressed="true"/g)||[]).length,3);
  assert.ok(markup.includes('aria-label="브레인스토밍 시작"'));
  assert.match(markup,/<button[^>]+type="submit"[^>]+disabled/);
  for(const text of ['생각의 씨앗','함께 펼치는 생각','함께할 친구 고르기','0 / 500','예: 부산'])assert.ok(!markup.includes(text));
});

test('navigation and tools retain accessible names without workspace toggles or redundant start actions',()=>{
  const store={projects:[{id:'p',name:'내 프로젝트'}],project:'p',sessions:[],active:'',ideas:[],name:'나'};
  const navigation=renderToStaticMarkup(React.createElement(React.Fragment,null,
    React.createElement(Header,{route:'topic',name:'나',onNewBrainstorm:()=>{}}),
    React.createElement(Sidebar,{store,onProject:()=>{},onNewProject:()=>{},onNewBrainstorm:()=>{},onSession:()=>{}})));
  assert.ok(navigation.includes('새 브레인스토밍'));
  for(const text of ['작업 공간 열기','작업 공간 닫기','새 대화 시작'])assert.ok(!navigation.includes(text));
  const panel=renderToStaticMarkup(React.createElement(RightPanel,{tab:'Notes',onTab:()=>{},session:{id:'s',messages:[],notes:'남긴 메모'},ideas:[],name:'나',onSave:()=>{},onNote:()=>{}}));
  assert.ok(panel.includes('aria-label="메모"'));
  assert.ok(panel.includes('남긴 메모'));
  assert.ok(!panel.includes('패널 닫기'));
});

test('lines and ideas from a friend who left the roster stay in the saved record',()=>{
  const saved={version:1,projects:[{id:'p',name:'탐구'}],project:'p',active:'s',name:'나',reduceMotion:false,
    sessions:[{id:'s',topic:'옛 주제',project:'p',created:'',agents:['mint','lemon'],theme:'default',notes:'',step:2,
      messages:[{id:'m1',speaker:'mint',text:'민트의 말',time:''},{id:'m2',speaker:'lemon',text:'레몬의 말',time:''}]}],
    ideas:[{id:'i',title:'레몬의 말',text:'레몬의 말',tags:[],sessionId:'s',speaker:'lemon',messageId:'m2'}]};
  const items={[STORAGE_KEY]:JSON.stringify(saved)},original=globalThis.localStorage;
  globalThis.localStorage={getItem:k=>items[k]??null,setItem:(k,v)=>{items[k]=v;}};
  try{
    const store=loadStore();
    assert.deepEqual(store.sessions[0].messages.map(m=>m.speaker),['mint','lemon']);
    assert.deepEqual(store.sessions[0].agents,['mint']);
    assert.equal(store.ideas[0].speaker,'lemon');
    const panel=renderToStaticMarkup(React.createElement(RightPanel,{tab:'Flow',onTab:()=>{},session:store.sessions[0],ideas:store.ideas,name:'나',onSave:()=>{},onNote:()=>{}}));
    assert.ok(panel.includes('레몬의 말')&&panel.includes('<strong>레몬</strong>'));
  }finally{globalThis.localStorage=original;}
});

test('an archived snapshot keeps a title the user changed locally',()=>{
  const archived={...snapshot(),status:'archived',topic:'서버에 남은 제목'};
  const renamed={...fromSnapshot(archived),topic:'바꾼 제목',renamed:true};
  assert.equal(fromSnapshot(archived,renamed).topic,'바꾼 제목');
  assert.equal(fromSnapshot(archived).topic,'서버에 남은 제목');
});

test('the start screen offers three drift levels with the chosen one checked',()=>{
  const markup=renderToStaticMarkup(React.createElement(TopicPage,{topic:'',setTopic:()=>{},onNext:()=>{},selected:['mint'],onSelected:()=>{},drift:'deep',onDrift:()=>{}}));
  assert.ok(markup.includes('aria-label="생각 뻗기"'));
  assert.equal((markup.match(/role="radio"/g)||[]).length,3);
  assert.match(markup,/aria-checked="true"[^>]*>파고들기</);
});

test('the table result arrives by event, survives snapshots and leads the recap',()=>{
  const {NotesTab,recapMarkdown}=load('src/prototype/components/IdeaKit.tsx');
  let session=fromSnapshot(snapshot());
  assert.equal(session.outcome,null);
  session=applyEngineEvent(session,event('outcome_started',2,{upto_turn:3}));
  assert.equal(session.outcomePending,true);
  const outcome={source:'model',status:'complete',upto_turn:3,text:'이번 연결: 지도 4칸, 편지 2칸, 사진 4칸.'};
  session=applyEngineEvent(session,event('outcome_ready',3,{outcome}));
  assert.deepEqual([session.outcome.text,session.outcomePending],[outcome.text,false]);
  assert.equal(fromSnapshot({...snapshot(),seq:4},session).outcome.text,outcome.text);
  assert.match(recapMarkdown(session,[],'나'),/## 대화 결과\n\n이번 연결/);
  assert.doesNotMatch(recapMarkdown({...session,notes:outcome.text},[],'나'),/## 대화 결과/);
  const markup=renderToStaticMarkup(React.createElement(NotesTab,{session,ideas:[],me:'나',onNote:()=>{},notify:()=>{}}));
  assert.ok(markup.includes('aria-label="대화 결과"')&&markup.includes('지도 4칸'));
});

test('deleting tables keeps a valid store and drops their ideas; deleting a folder moves its tables to chats',()=>{
  const s=(id,project)=>({id,topic:id,project,created:'',agents:['mint'],theme:'default',messages:[{id:'m',speaker:'mint',text:'x',time:''}],notes:'',step:1});
  const store={version:1,projects:[{id:'a',name:'A'},{id:'b',name:'B'}],project:'a',sessions:[s('s1','a'),s('s2','b')],active:'s1',
    ideas:[{id:'i1',sessionId:'s1'},{id:'i2',sessionId:'s2'}],name:'나',reduceMotion:false};
  const one=dropSessions(store,['s1']);
  assert.deepEqual(one.sessions.map(x=>x.id),['s2']);
  assert.equal(one.active,'s2');
  assert.deepEqual(one.ideas.map(i=>i.id),['i2']);
  const none=dropSessions(one,['s2']);
  assert.equal(none.sessions.length,1);
  assert.ok(isBlank(none.sessions[0]));
  const folder=dropProject(store,'a');
  assert.deepEqual(folder.projects.map(p=>p.id),['b']);
  assert.equal(folder.project,'');
  assert.deepEqual(folder.sessions.map(x=>[x.id,x.project]),[['s1',''],['s2','b']]);
  assert.equal(folder.ideas.length,2);
  assert.deepEqual(dropProject(folder,'b').projects,[]);
});

test('the sample travel folder is removed once and its tables become unfiled chats',()=>{
  const s=(id,project)=>({id,topic:id,project,created:'',agents:['mint'],theme:'default',messages:[],notes:'',step:1});
  const store={version:1,projects:[{id:'travel',name:'여행의 발견'},{id:'mine',name:'내 폴더'}],project:'mine',sessions:[s('t','travel'),s('m','mine')],active:'t',ideas:[],name:'나',reduceMotion:false};
  const next=unfileChats(store);
  assert.deepEqual(next.projects.map(p=>p.id),['mine']);
  assert.deepEqual(next.sessions.map(x=>x.project),['','mine']);
  assert.equal(next.project,'');
  const later={...next,projects:[...next.projects,{id:'travel',name:'여행의 발견'}]};
  assert.equal(unfileChats(later),later);
});

test('the sidebar lists unfiled chats apart from folders, with row menus, and hides the blank placeholder',()=>{
  const s=(id,project,messages=1)=>({id,topic:`주제 ${id}`,project,created:'',agents:['mint'],theme:'default',messages:Array.from({length:messages},()=>({id:'m',speaker:'mint',text:'x',time:''})),notes:'',step:1});
  const store={projects:[{id:'a',name:'폴더 A'}],project:'',sessions:[s('s1',''),s('blank','',0),s('s2','a'),s('lost','gone')],active:'s1',ideas:[],name:'나'};
  const noop=()=>{};
  const markup=renderToStaticMarkup(React.createElement(Sidebar,{store,onProject:noop,onNewProject:noop,onNewBrainstorm:noop,onSession:noop,
    onNewInProject:noop,onRenameProject:noop,onDeleteProject:noop,onRenameSession:noop,onMoveSession:noop,onDeleteSession:noop}));
  const chats=markup.slice(markup.indexOf('id="chat-list"'));
  assert.ok(chats.includes('주제 s1') && chats.includes('주제 lost'));
  assert.ok(!markup.includes('주제 blank'));
  assert.ok(!chats.includes('주제 s2'));
  assert.ok(markup.includes('aria-label="폴더 A 프로젝트 메뉴"'));
  assert.ok(markup.includes('aria-label="주제 s1 대화 메뉴"'));
  assert.match(markup,/aria-expanded="false"[^>]*aria-controls="folder-a"/);
});

test('the project picker names the chosen folder or "no project", and chats can be dragged when moving is wired',()=>{
  const noop=()=>{};
  const none=renderToStaticMarkup(React.createElement(ProjectPicker,{projects:[{id:'a',name:'폴더 A'}],value:'',onChange:noop}));
  assert.ok(none.includes('프로젝트 없음') && none.includes('aria-haspopup="menu"'));
  const chosen=renderToStaticMarkup(React.createElement(ProjectPicker,{projects:[{id:'a',name:'폴더 A'}],value:'a',onChange:noop}));
  assert.ok(chosen.includes('폴더 A') && chosen.includes('has-project'));
  const store={projects:[{id:'a',name:'폴더 A'}],project:'',sessions:[{id:'s',topic:'끌 대화',project:'',created:'',agents:['mint'],theme:'default',messages:[{id:'m',speaker:'mint',text:'x',time:''}],notes:'',step:1}],active:'s',ideas:[],name:'나'};
  const base={store,onProject:noop,onNewProject:noop,onNewBrainstorm:noop,onSession:noop};
  assert.ok(renderToStaticMarkup(React.createElement(Sidebar,{...base,onDropSession:noop})).includes('draggable="true"'));
  assert.ok(!renderToStaticMarkup(React.createElement(Sidebar,base)).includes('draggable="true"'));
});

test('the idea map folds the opening line into the centre and spreads subtrees by size',()=>{
  const {foldOpening,layout}=load('src/prototype/components/IdeaMap.tsx');
  const node=(id,kind,parent,extra={})=>({id,kind,label:id,parent,relation:null,lines:[{id:`m-${id}`,turn:1,speaker:kind==='question'?'user':'naru',name:'',text:id}],weight:1,speakers:[],children:0,branch:false,...extra});
  const graph={topic:'동네 카페',links:[],nodes:[node('root','root',null,{lines:[]}),node('q1','question','root',{lines:[{id:'u1',turn:1,speaker:'user',name:'나',text:'동네 카페!'}]}),
    node('a','idea','q1'),node('b','idea','a'),node('c','idea','a'),node('d','idea','q1'),node('q9','question','root')]};
  const folded=foldOpening(graph);
  assert.ok(!folded.some(n=>n.id==='q1'));
  assert.equal(folded.find(n=>n.id==='a').parent,'root');
  assert.equal(folded.find(n=>n.id==='root').lines[0].id,'u1');
  const placed=layout(folded),at=Object.fromEntries(placed.map(n=>[n.id,n]));
  assert.deepEqual([at.root.x,at.root.y],[0,0]);
  assert.ok(Math.abs(at.b.x)>Math.abs(at.a.x)&&Math.sign(at.b.x)===Math.sign(at.a.x));
  assert.ok(placed.some(n=>n.x>0)&&placed.some(n=>n.x<0));
  const spacing=new Set(placed.map(n=>`${Math.round(n.x)},${Math.round(n.y)}`));
  assert.equal(spacing.size,placed.length);
  const {RightPanel:Panel}=load('src/prototype/components/Layout.tsx');
  const markup=renderToStaticMarkup(React.createElement(Panel,{tab:'Map',onTab:()=>{},session:{id:'s',messages:[],notes:''},ideas:[],name:'나',onSave:()=>{},onNote:()=>{}}));
  assert.ok(markup.includes('aria-label="지도"')&&markup.includes('right-panel open is-wide'));
  assert.ok(markup.includes('가지를 뻗는 모양'));
});

test('a first visit has no example table, and the old example table is removed once',()=>{
  const items={},original=globalThis.localStorage;
  globalThis.localStorage={getItem:k=>items[k]??null,setItem:(k,v)=>{items[k]=v;}};
  try{
    const fresh=loadStore();
    assert.equal(fresh.sessions.length,1);
    assert.ok(isBlank(fresh.sessions[0])&&!fresh.ideas.length);
    const sample={id:'busan',topic:'부산에서 보내는 느긋한 주말',project:'',created:'',agents:['mint','purple','pink'],theme:'default',notes:'',step:3,
      messages:[{id:'a',speaker:'mint',text:'바다',time:''},{id:'u',speaker:'user',text:'좋아! 저녁에는 쉬어갈 수 있는 아늑한 곳도 찾아보자.',time:''}]};
    const mine={...sample,id:'mine',engine:{id:'mine',status:'ended',mode:'mock',seq:4,awaitingUser:false,waitingForStart:false,agents:[]}};
    items[STORAGE_KEY]=JSON.stringify({version:1,projects:[],project:'',unfiledChats:true,active:'busan',name:'나',reduceMotion:false,legacyImported:true,
      sessions:[sample,mine],ideas:[{id:'welcome-idea',title:'',text:'예시',tags:[],sessionId:'busan'}]});
    const cleaned=loadStore();
    assert.deepEqual(cleaned.sessions.map(s=>s.id),['mine']);
    assert.equal(cleaned.active,'mine');
    assert.ok(!cleaned.ideas.length&&cleaned.sampleRemoved);
  }finally{globalThis.localStorage=original;}
});

test('start-up steps follow real server state and stop at the first friend line',()=>{
  const {startSteps}=load('src/prototype/components/Progress.tsx');
  const launching={id:'l',topic:'카페',agents:['mint','purple'],messages:[{id:'launch-l',speaker:'user',text:'카페',time:''}],launching:'table'};
  assert.deepEqual(startSteps(launching).map(s=>s.done),[false,false,false,false]);
  let table=fromSnapshot({...snapshot(),waiting_for_start:true},launching);
  table={...table,messages:launching.messages,launching:'message'};
  assert.deepEqual(startSteps(table).map(s=>s.done),[true,false,false,false]);
  table=applyEngineEvent(table,{type:'user_spoke',session_id:'table',agent_id:'user',seq:2,data:{message:{id:'u1',speaker:'user',text:'카페',timestamp:1}}});
  assert.deepEqual(table.messages.map(m=>m.id),['u1']);
  table={...table,launching:undefined};
  assert.deepEqual(startSteps(table).map(s=>s.done),[true,true,false,false]);
  table=applyEngineEvent(table,event('agent_typing',3,{state:'THINKING',typing:true}));
  assert.deepEqual(startSteps(table).map(s=>s.done),[true,true,true,false]);
  assert.match(startSteps(table)[3].label,/민트/);
  table=applyEngineEvent(table,event('agent_finished',4,{state:'LISTENING',message:speech('첫 이야기')}));
  assert.equal(startSteps(table),null);
  assert.equal(startSteps({id:'old',messages:[],agents:[]}),null);
});

test('a table the server no longer has becomes a record instead of polling again',()=>{
  let table=fromSnapshot(snapshot());
  table=applyEngineEvent(table,{type:'session_gone',seq:0,session_id:'table',data:{}});
  assert.equal(table.engine.status,'archived');
});

test('the flow has no catch-up cards, likes or ask picker; the start screen has no length picker',()=>{
  const {RightPanel:Panel}=load('src/prototype/components/Layout.tsx');
  const {MessageComposer}=load('src/prototype/components/MessageComposer.tsx');
  const session=fromSnapshot({...snapshot(),messages:[speech('창가에 화분을 두자'),{id:'later',speaker:'sol',text:'좋아',timestamp:2}]});
  const markup=renderToStaticMarkup(React.createElement(Panel,{tab:'Flow',onTab:()=>{},session,ideas:[],name:'나',onSave:()=>{},onQuote:()=>{},onNote:()=>{}}));
  assert.ok(markup.includes('창가에 화분을 두자')&&markup.includes('<p>좋아</p>'));
  assert.ok(!markup.includes('중간 정리')&&!markup.includes('좋아요')&&!markup.includes('이 이야기 더'));
  const composer=renderToStaticMarkup(React.createElement(MessageComposer,{onSend:()=>true}));
  assert.ok(!composer.includes('누구에게 말할까요'));
  const start=renderToStaticMarkup(React.createElement(TopicPage,{topic:'',setTopic:()=>{},onNext:()=>{},selected:['mint'],onSelected:()=>{}}));
  assert.ok(!start.includes('대화 길이'));
});

test('the start screen offers ready topics that open a table in one click, and none while one is opening',()=>{
  const picked=[],props={topic:'',setTopic:()=>{},onNext:()=>{},selected:['mint'],onSelected:()=>{},onStarter:title=>picked.push(title)};
  const starters=html=>html.match(/<div class="starters".*?<\/div>/s)?.[0]||'';
  const ready=starters(renderToStaticMarkup(React.createElement(TopicPage,props)));
  assert.equal((ready.match(/<button/g)||[]).length,4);
  assert.ok(ready.includes('삼겹살과 최고의 조합')&&!ready.includes('disabled'));
  assert.equal((starters(renderToStaticMarkup(React.createElement(TopicPage,{...props,busy:true}))).match(/disabled/g)||[]).length,4);
  assert.equal(starters(renderToStaticMarkup(React.createElement(TopicPage,{...props,onStarter:undefined}))),'');
});

test('the wrap-up shows proposals, disputed points, next steps and kept ideas when a table ends',()=>{
  const {WrapUp}=load('src/prototype/components/WrapUp.tsx');
  const messages=[{id:'u',speaker:'user',text:'잔반 줄이기'},{id:'m1',speaker:'mint',text:'식판 눈금'},{id:'m2',speaker:'purple',text:'세척하면 떨어져'}];
  const outcome={source:'model',status:'partial',upto_turn:3,text:'- 식판 칸에 눈금 새기기',deliverable:'## 제안\n- 식판 칸에 **눈금** 새기기',
    open:['T3 보라: 세척 과정에서 떨어질 수 있음'],next_steps:['한 반에서 일주일 시험하기'],to_verify:['세척기 온도']};
  const session={id:'s',topic:'잔반',agents:['mint','purple','pink'],messages,notes:'',outcome,engine:{id:'e',status:'ended'}};
  const ideas=[{id:'i1',text:'반별 잔반 무게 공개',picked:true,sessionId:'s',tags:[],title:''}];
  const html=renderToStaticMarkup(React.createElement(WrapUp,{session,ideas,onOutcome:()=>{},onNote:()=>{},onMap:()=>{},onJump:()=>{},notify:()=>{},motionOff:true}));
  for(const part of ['오늘 테이블 정리','핵심 제안','<strong>눈금</strong>','아직 갈리는 점','보라: 세척 과정','다음 행동','한 반에서 일주일','확인: 세척기 온도','반별 잔반 무게 공개','다시 정리'])assert.ok(html.includes(part),part);
  assert.ok(!html.includes('<script'));
  // A table where no friend spoke has nothing to sum up.
  assert.equal(renderToStaticMarkup(React.createElement(WrapUp,{session:{...session,messages:messages.slice(0,1)},ideas:[],onOutcome:()=>{},onNote:()=>{},onMap:()=>{},onJump:()=>{},notify:()=>{},motionOff:true})),'');
});

test('the end card asks about length once per table, and never for an old table opened again',()=>{
  const {Concluded,markTalking}=load('src/prototype/components/Concluded.tsx');
  const messages=[{id:'u',speaker:'user',text:'부스'},{id:'m1',speaker:'mint',text:'달고나'},{id:'m2',speaker:'pink',text:'퀴즈'}];
  const session={id:'s1',topic:'부스',agents:['mint'],messages,outcome:{open:[]},engine:{id:'e',status:'running',concluded:'cooled'}};
  const show=(more,props={})=>renderToStaticMarkup(React.createElement(Concluded,{session:{...session,...more},motionOff:true,onLength:()=>{},...props}));
  const asks='대화 길이는 어땠나요?';
  const first=show({});
  assert.ok(first.includes(asks)&&['짧았어요','딱 좋아요','길었어요'].every(x=>first.includes(x))&&!first.includes('aria-pressed="true"'));
  assert.ok(!show({outcomePending:true}).includes(asks));
  const voted=show({lengthVote:{answer:'right',at:2}});
  assert.ok(voted.includes('aria-pressed="true"')&&voted.includes('고마워요'));
  assert.ok(!show({lengthVote:{answer:'right',at:1}}).includes(asks));       // answered in an earlier round
  assert.ok(!show({},{final:true}).includes(asks));                           // an old table opened again
  markTalking('s1');
  assert.ok(show({},{final:true}).includes(asks));                            // this page watched it end
});

test('signing in moves a guest\'s notes and ideas to the account, and accounts never mix in one browser',()=>{
  const original=globalThis.localStorage,box=new Map();
  globalThis.localStorage={getItem:k=>box.has(k)?box.get(k):null,setItem:(k,v)=>box.set(k,String(v)),removeItem:k=>box.delete(k)};
  const A='a'.repeat(12),B='b'.repeat(12),account=space=>({available:true,signed_in:!!space,email:'',space,tables:0});
  // Every change reloads the page, so each step reads the modules afresh, as a new page would.
  const page=()=>({...load('src/prototype/data/account.ts'),...load('src/prototype/data/model.ts')});
  try{
    let p=page();
    const guest={...p.load(),name:'미나',ideas:[{id:'i1',title:'t',text:'손님 생각',tags:[],sessionId:'s1'}],
      sessions:[{id:'s1',topic:'손님 테이블',project:'',created:'',agents:['mint'],theme:'default',messages:[],notes:'내 메모',step:1,engine:{id:'s1',status:'ended',mode:'mock',seq:1,agents:[]}}]};
    localStorage.setItem(p.STORE_KEY,JSON.stringify(guest));
    assert.equal(p.switchSpace(account(''),false),false,'still a guest: no reload');
    assert.equal(p.switchSpace(account(A),true),true);
    p=page();
    assert.equal(p.load().ideas[0].text,'손님 생각');
    assert.equal(p.load().sessions.find(s=>s.id==='s1').notes,'내 메모');
    assert.equal(p.switchSpace(account(A)),false,'same account: no reload');
    assert.equal(p.switchSpace(account('')),true);           // signed out
    p=page();
    assert.equal(p.load().ideas.length,0,'the next person at this browser sees none of it');
    assert.equal(p.switchSpace(account(B),false),true);      // someone else, chats not brought along
    p=page();
    assert.equal(p.load().ideas.length,0);
    p.switchSpace(account(''));p=page();p.switchSpace(account(A));p=page();
    assert.equal(p.load().ideas[0].text,'손님 생각');
    assert.equal(p.switchSpace(account(''),true),true);      // the Google link is removed: everything stays here
    p=page();
    assert.equal(p.load().ideas[0].text,'손님 생각');
    assert.equal(localStorage.getItem(p.STORAGE_KEY+'.'+A),null);
    const merged=p.mergeStores(p.load(),{...guest,ideas:[...guest.ideas,{id:'i2',title:'',text:'새',tags:[],sessionId:'s1'}]});
    assert.deepEqual(merged.ideas.map(i=>i.id),['i1','i2']);
    assert.equal(merged.sessions.filter(s=>s.id==='s1').length,1);
  }finally{globalThis.localStorage=original;}
});

test('the sign-in button shows only where sign-in works and nobody is signed in',()=>{
  const header=account=>renderToStaticMarkup(React.createElement(Header,{route:'topic',onNewBrainstorm(){},name:'나',sidebarOpen:true,onToggleSidebar(){},onFriends(){},onSignIn(){},account}));
  const base={available:true,signed_in:false,email:'',space:'',tables:0};
  assert.match(header(base),/signin-chip/);
  assert.doesNotMatch(header({...base,available:false}),/signin-chip/);
  assert.doesNotMatch(header({...base,signed_in:true}),/signin-chip/);
  assert.doesNotMatch(header(undefined),/signin-chip/);
});
