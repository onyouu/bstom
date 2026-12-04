import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {normalizeSaved} from '../../static/state/storage.js';
import {agentStates,Agent} from '../../static/components/agent-state.js';
test('approved v03 artwork remains byte-identical to the supplied design',()=>{
  const image=readFileSync(new URL('../../static/assets/scene-v03/scene_approved_reference.jpg',import.meta.url));
  assert.equal(createHash('sha256').update(image).digest('hex'),'bd40e563ec3ea603bd0a8b0aa2a018fc30fd7693b2633794587c3420b9d7c51a');
});
test('existing browser records survive the additive v04 migration',()=>{
  const item={key:'s:m',sessionId:'s',text:'실제 보관한 생각',savedAt:10,name:'나'};
  const saved=normalizeSaved({ideas:[item],name:'기존 이름',activeId:'s'});
  assert.deepEqual(saved.ideas,[item]);assert.equal(saved.name,'기존 이름');assert.equal(saved.activeId,'s');
  assert.equal(saved.activeProject,'default');assert.deepEqual(saved.notes,{});
  assert.deepEqual(normalizeSaved(saved),saved);
});
test('project mapping, note drafts and panel state survive reload',()=>{
  const saved=normalizeSaved({projects:[{id:'p',name:'탐구'}],activeProject:'p',sessionProjects:{s:'p',bad:'missing'},notes:{s:'메모',bad:5},inspectorTab:'notes',inspectorOpen:false});
  assert.deepEqual(saved.sessionProjects,{s:'p'});assert.deepEqual(saved.notes,{s:'메모'});
  assert.deepEqual(normalizeSaved(JSON.parse(JSON.stringify(saved))),saved);
});
test('speaker handoff gives independent listener gaze and one reaction pulse',()=>{
  const session={status:'running',waiting_for_start:false,agents:[{id:'naru',state:'SPEAKING'},{id:'sol',state:'LISTENING'},{id:'mio',state:'THINKING'}],messages:[{speaker:'naru',text:'내 생각'}]};
  const states=agentStates(session,['naru','sol','mio'],'user');
  assert.equal(states.naru.mode,'speaking');assert.equal(states.naru.talking,true);
  assert.equal(states.sol.mode,'listening');assert.ok(states.sol.lookX>0);assert.equal(states.sol.react,true);
  assert.equal(states.mio.mode,'thinking');assert.equal(states.mio.expression,'curious');
  assert.equal(agentStates(session,['naru','sol','mio'],'naru').sol.react,false);
  session.messages.push({speaker:'sol',text:'이어받기'});session.agents[0].state='LISTENING';session.agents[1].state='SPEAKING';
  const next=agentStates(session,['naru','sol','mio'],'naru');assert.equal(next.sol.talking,true);assert.ok(next.naru.lookX<0);
  session.status='paused';assert.ok(Object.values(agentStates(session,['naru'])).every(s=>s.mode==='idle'&&!s.talking));
});
test('optional Rive adapter gets copied state and is disposed on replacement',()=>{
  const node={dataset:{}},agent=new Agent(node,'naru');let disposed=0,received;
  agent.update({mode:'listening',lookX:1,talking:false,expression:'neutral',react:false});
  agent.connect({update:s=>{received=s;s.lookX=-1;},dispose:()=>disposed++});
  assert.equal(agent.state.lookX,1);assert.equal(received.mode,'listening');
  agent.connect(null);assert.equal(disposed,1);assert.equal(node.dataset.mode,'listening');
});
