import {test} from 'node:test';
import assert from 'node:assert/strict';
import Module from 'node:module';
import {fileURLToPath} from 'node:url';
import {join} from 'node:path';
import {buildSync} from 'esbuild';
import React from 'react';
import {renderToStaticMarkup} from 'react-dom/server';

const root=fileURLToPath(new URL('../../',import.meta.url));
function load(entry){
  const built=buildSync({absWorkingDir:root,entryPoints:[entry],bundle:true,platform:'node',format:'cjs',jsx:'automatic',external:['react','react-dom'],write:false});
  const filename=join(root,'frontend-regression.cjs');
  const module=new Module(filename);module.paths=Module._nodeModulePaths(root);
  module._compile(built.outputFiles[0].text,filename);
  return module.exports;
}
const {fromSnapshot,applyEngineEvent,importHistory,sendUserMessage}=load('src/prototype/data/engine.ts');
const {migrateLegacy}=load('src/prototype/data/model.ts');
const {BrainstormScene}=load('src/prototype/components/BrainstormScene.tsx');
const {TopicPage}=load('src/prototype/pages/Pages.tsx');
const {Header,Sidebar,RightPanel}=load('src/prototype/components/Layout.tsx');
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
  for(const preview of [false,true]){
    const html=renderToStaticMarkup(React.createElement(BrainstormScene,{...props,preview}));
    for(const filler of ['이야기를 기다리고 있어요.','떠오르는 생각을 편하게 남겨 주세요.','해운대 근처에 머물면 어때?'])assert.ok(!html.includes(filler));
  }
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
