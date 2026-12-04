import {useState,type CSSProperties} from 'react';
import {BrainstormScene} from './BrainstormScene';
import {REST,useMotionPreference,type Participant,type AgentState} from '../hooks/useDialogueStage';
import {useSceneClock} from '../hooks/useSceneClock';
import {INITIAL_LAYOUT,PARTICIPANTS,NAMES,SCENE_WORDS,exportLayout,nodeSize,updateLayout,type SceneNode} from '../data/scene-layout';
import type {Message} from '../data/model';
export function SceneLab(){
 const [layout,setLayout]=useState<SceneNode[]>(()=>structuredClone(INITIAL_LAYOUT)),[selected,setSelected]=useState('mint');
 const [overlay,setOverlay]=useState(0),[bounds,setBounds]=useState(false),[anchors,setAnchors]=useState(false),[original,setOriginal]=useState(false),[zoom,setZoom]=useState(800),[output,setOutput]=useState('');
 const [run,setRun]=useState(0),[paused,setPaused]=useState(false),[test,setTest]=useState<{id:Participant;mode:AgentState['mode']}|null>(null),[sequence,setSequence]=useState(false);
 const [motionTarget,setMotionTarget]=useState<Participant>('mint');
 const [editing,setEditing]=useState(false);
 const modeNames={idle:'대기',speaking:'발언',listening:'경청',reacting:'반응',thinking:'생각 중'};
 const {visible,motionOff}=useMotionPreference(false),elapsed=useSceneClock(String(run),sequence&&!paused&&visible,12000);
 let speaker:Participant|undefined,reactor:Participant|undefined;
 if(sequence){if(elapsed>=2000&&elapsed<5000)speaker='mint';if(elapsed>=7000&&elapsed<10000)speaker='purple';if(elapsed>=10300&&elapsed<11100)reactor='pink';}else if(test?.mode==='speaking')speaker=test.id;
 const since=speaker==='mint'?elapsed-2000:elapsed-7000;
 const message:Message|undefined=speaker&&(!sequence||since>=180)?{id:`lab-${run}-${speaker}`,speaker,text:SCENE_WORDS[speaker as 'mint'],time:''}:undefined;
 function stateFor(id:Participant):AgentState{
  if(!sequence&&test)return id===test.id?{...REST,mode:test.mode,isActive:test.mode==='speaking'}:test.mode==='speaking'?{...REST,mode:'listening'}:REST;
  if(id===speaker)return {...REST,mode:'speaking',isActive:true};if(id===reactor)return {...REST,mode:'reacting'};
  return speaker?{...REST,mode:'listening',facing:speaker==='purple'?'left':'front'}:REST;
 }
 const chosen=layout.find(n=>n.id===selected)!;
 const change=(patch:Partial<SceneNode>)=>setLayout(old=>updateLayout(old,selected,patch));
 const manual=(id:Participant,mode:AgentState['mode'])=>{setSequence(false);setTest({id,mode});setPaused(false);setRun(v=>v+1);};
 const save=()=>{const text=exportLayout(layout);setOutput(text);const url=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download='scene-layout.export.ts';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
 return <main className="assembly-lab"><header><div><span className="lab-eyebrow">BSTOM · SCENE STUDIO</span><h1>작은 움직임, 함께하는 원탁</h1><p>친구를 고르고 반응을 살펴보세요. 편안하게 앉은 자세에서 작게 움직입니다.</p></div><a href="#brainstorm">원탁으로 돌아가기 <span aria-hidden="true">↗</span></a></header>
  <div className="assembly-lab-grid"><aside className="assembly-tools">
   <div className="lab-section-heading"><h2>장면 살펴보기</h2><p>기준 이미지와 나란히 맞춰 보세요.</p></div>
   <label>기준 이미지 겹침 <input aria-label="기준 이미지 겹침" type="range" min="0" max="1" step=".05" value={overlay} onChange={e=>setOverlay(+e.target.value)}/><output>{Math.round(overlay*100)}%</output></label>
   <label><input type="checkbox" checked={bounds} onChange={e=>setBounds(e.target.checked)}/>자산 경계 표시</label>
   <label><input type="checkbox" checked={anchors} onChange={e=>setAnchors(e.target.checked)}/>앵커 표시</label>
   <label><input type="checkbox" checked={original} onChange={e=>setOriginal(e.target.checked)}/>원본 영문 말풍선</label>
   <label>장면 표시 폭 <input aria-label="장면 표시 폭" type="range" min="480" max="1100" step="10" value={zoom} onChange={e=>setZoom(+e.target.value)}/><output>{zoom}px</output></label>
   <details className="layout-details"><summary>배치 미세 조정</summary><div className="layout-detail-content">
   <label className="edit-toggle"><input type="checkbox" checked={editing} onChange={e=>setEditing(e.target.checked)}/>장면에서 직접 끌어 옮기기</label>
   <p className="geometry-readout">캐릭터를 옮기면 의자와 말풍선도 함께 이동합니다. 변경은 이 화면에만 적용됩니다.</p>
   <label>조절할 요소<select aria-label="조절할 요소" value={selected} onChange={e=>setSelected(e.target.value)}>{layout.map(n=><option key={n.id} value={n.id}>{n.label} · z{n.z}</option>)}</select></label>
   <div className="geometry-fields">{(['x','y','width','scale','z'] as const).map(k=><label key={k}>{k}<input aria-label={`요소 ${k}`} type="number" step={k==='scale'?.01:1} min={k==='width'?10:k==='scale'?.1:undefined} value={chosen[k]} onChange={e=>{const v=e.target.valueAsNumber;if(Number.isFinite(v))change({[k]:k==='width'?Math.max(10,v):k==='scale'?Math.max(.1,v):v});}}/></label>)}</div>
   <p className="geometry-readout">표시 크기 {nodeSize(chosen).width.toFixed(1)} × {nodeSize(chosen).height.toFixed(1)} · 원본 비율 고정</p>
   <p className="anchor-key">초록: 좌석 · 주황: 상판 접촉<br/>보라: 동작 중심 · 파랑: 말풍선 방향</p>
   <button onClick={save}>레이아웃 TS 내보내기</button><button onClick={()=>{setLayout(structuredClone(INITIAL_LAYOUT));setOutput('');}}>기준 배치로 되돌리기</button>
   {output&&<textarea aria-label="내보낸 좌표" readOnly value={output} rows={8}/>}
   </div></details>
   <p className="lab-tool-note">원본 파일과 대화 기록은 바뀌지 않아요.</p>
  </aside><div className="assembly-preview" style={{'--lab-width':`${zoom}px`} as CSSProperties}>
   <BrainstormScene selected={['mint','purple','pink']} layout={layout} activeMessage={message} stateFor={stateFor} paused={paused||!visible} motionOff={motionOff} performanceKey={String(run)} overlay={overlay} bounds={bounds} anchors={anchors} selectedNode={bounds?selected:undefined} onSelect={setSelected} onMove={editing?(id,x,y)=>setLayout(old=>updateLayout(old,id,{x,y})):undefined} originalBubbles={original}/>
   <section className="lab-motion-panel" aria-label="캐릭터 움직임 확인">
    <fieldset className="motion-state-test"><legend>친구의 반응 살펴보기</legend>
     <label>모션 대상<select aria-label="모션 대상" value={motionTarget} onChange={e=>setMotionTarget(e.target.value as Participant)}>{PARTICIPANTS.map(id=><option key={id} value={id}>{NAMES[id]}</option>)}</select></label>
     <div className="lab-controls mode-buttons">{(['idle','speaking','listening','reacting'] as const).map(mode=><button key={mode} aria-label={`선택 캐릭터 ${mode}`} aria-pressed={stateFor(motionTarget).mode===mode} onClick={()=>manual(motionTarget,mode)}>{modeNames[mode]}</button>)}</div>
    </fieldset>
    <div className="lab-playback"><output className="sequence-clock" data-testid="sequence-clock" data-elapsed={Math.min(elapsed,12000)}>{motionOff?'움직임 줄이기 적용 중':paused?'잠시 멈춰 있어요':sequence?`${(elapsed/1000).toFixed(1)} / 12.0초 · 대화 재생`:'작은 움직임을 확인해 보세요'}</output>
     <div className="lab-controls"><button onClick={()=>{setSequence(false);setTest(null);setPaused(false);setRun(v=>v+1);}}>전체 대기</button><button aria-pressed={paused} onClick={()=>setPaused(v=>!v)}>{paused?'이어서 재생':'일시정지'}</button><button className="lab-play" onClick={()=>{setTest(null);setSequence(true);setPaused(false);setRun(v=>v+1);}}>12초 다시 재생</button></div>
    </div>
    <div className="lab-states">{PARTICIPANTS.map(id=><span key={id} data-friend={id} data-active={stateFor(id).mode!=='idle'}><i aria-hidden="true"/>{NAMES[id]} <b>{modeNames[stateFor(id).mode]}</b></span>)}</div>
   </section>
  </div></div>
 </main>;
}

