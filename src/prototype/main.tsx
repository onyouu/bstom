import React, { useState, useEffect, useCallback, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowLeft,
  Pause,
  Play,
  Plus,
  Check,
  Palette,
  MessageCircle,
  Square,
  PencilLine,
  Folder,
  ChevronRight,
  Gauge,
} from "lucide-react";
import {
  load,
  uid,
  agents,
  themes,
  STORAGE_KEY,
  type Store,
  type Session,
  type AgentId,
  type Message,
  type Idea,
  type Drift,
  type Speed,
  SPEEDS,
  ideaTitle,
  time,
  speakerName,
  isBlank,
  dropSessions,
  dropProject,
} from "./data/model";
import type { IdeaActions } from "./components/IdeaKit";
import { Header, Sidebar, RightPanel, ProjectPicker, useRemembered } from "./components/Layout";
import { BrainstormScene } from "./components/BrainstormScene";
import { MessageComposer } from "./components/MessageComposer";
import { FriendsOverlay } from "./components/FriendsOverlay";
import { Button, Modal } from "./components/ui";
import {
  TopicPage,
  AgentsPage,
  ThemesPage,
  IdeasPage,
  HistoryPage,
  ProfilePage,
} from "./pages/Pages";
import "./styles.css";
import "./quality.css";
import './scene.css';
import './minimal.css';
import { useDialogueStage, useMotionPreference } from './hooks/useDialogueStage';
import {useEngineConnection} from './hooks/useEngineConnection';
import {applyEngineEvent,fromSnapshot,importHistory,request,sendUserMessage,errorText,EngineError,SERVER_AGENT,type EngineConfig,type EngineEvent,type Snapshot} from './data/engine';
import {StartProgress,preloadSceneArt} from './components/Progress';
import {DevPage,isDeveloper} from './pages/DevPage';
import {NoticeDialog,noticeAgreed,rememberNotice} from './components/Notice';
import {WrapUp} from './components/WrapUp';
import {FeedbackPage} from './pages/FeedbackPage';
import {NextTopics} from './components/NextTopics';
import {EndFeedback} from './components/EndFeedback';
/** "이건 어때요?" is switched off for now (kept for later); with it off, no suggestion call is ever made. */
const NEXT_TOPICS=false;
/** The end-of-table wrap-up is still being tried out: it shows only when the app runs on this PC, not on the server. */
const LOCAL_PREVIEW=['localhost','127.0.0.1','[::1]'].includes(location.hostname);
const routes = [
  "brainstorm",
  "topic",
  "agents",
  "themes",
  "ideas",
  "history",
  "profile",
  "dev",
  "feedback",
];
const getRoute = () =>
  routes.includes(location.hash.slice(1))
    ? location.hash.slice(1)
    : "topic";
/** The build this tab is running, read from its own script tag (index.html stamps every deploy with ?v=…). */
const BUILD = (document.querySelector('script[src*="prototype/app.js"]') as HTMLScriptElement | null)?.src.match(/[?&]v=([\w.-]+)/)?.[1];
/** A tab left open across a deploy keeps the old code; notice the new build and offer a reload. */
function useNewBuild() {
  const [fresh, setFresh] = useState(false);
  useEffect(() => {
    if (!BUILD) return;
    const check = async () => {
      if (document.hidden) return;
      try {
        const page = await (await fetch('/', { cache: 'no-store' })).text();
        const live = page.match(/prototype\/app\.js\?v=([\w.-]+)/)?.[1];
        if (live && live !== BUILD) setFresh(true);
      } catch { /* offline or restarting: try again later */ }
    };
    const timer = setInterval(check, 5 * 60_000);
    document.addEventListener('visibilitychange', check);
    void check();
    return () => { clearInterval(timer); document.removeEventListener('visibilitychange', check); };
  }, []);
  return fresh;
}
function App() {
  const newBuild = useNewBuild();
  const [store, setStore] = useState<Store>(load),
    [route, setRoute] = useState(getRoute),
    [tab, setTab] = useState("Flow"),
    [topic, setTopic] = useState(""),
    [selected, setSelected] = useState<AgentId[]>(["mint", "purple", "pink"]),
    [theme, setTheme] = useState("default"),
    [drift, setDrift] = useState<Drift>(()=>{try{const v=localStorage.getItem('bstom.drift');return v==='deep'||v==='wild'?v:'balanced';}catch{return 'balanced';}}),
    [speed, setSpeed] = useState<Speed>(()=>{try{const v=localStorage.getItem('bstom.speed');return v==='slow'||v==='fast'?v:'normal';}catch{return 'normal';}}),
    [previewPaused, setPreviewPaused] = useState(false),
    [config, setConfig] = useState<EngineConfig>(),
    [busy, setBusy] = useState(false),
    [toast, setToast] = useState(""),
    [notice, setNotice] = useState<'first'|'again'|null>(()=>noticeAgreed()?null:'first'),
    [storageError, setStorageError] = useState(false),
    [modal, setModal] = useState<"project" | "topic" | null>(null),
    [topicDraft, setTopicDraft] = useState(''),
    [projectName, setProjectName] = useState(""),
    [jump, setJump] = useState<{id:string;nonce:number}>(),
    /** Where a project made from a picker goes: the next table ('start') or the open table ('session'). */
    [newProjectFor, setNewProjectFor] = useState<'start'|'session'|null>(null),
    [friends, setFriends] = useState<{initial?:AgentId}|null>(null),
    [manage, setManage] = useState<{kind:"renameProject"|"deleteProject"|"renameSession"|"moveSession"|"deleteSession";id:string}|null>(null),
    [manageDraft, setManageDraft] = useState("");
  const session =
    store.sessions.find((s) => s.id === store.active) || store.sessions[0];
  const hasTable=route==='brainstorm'&&(!!session.engine||!!session.launching);
  const [sidebarOpen,setSidebarOpen]=useRemembered('bstom.sidebarOpen',true);
  const showTopic=route==='topic'||route==='brainstorm'&&!session.engine&&!session.launching;
  const paused=session.engine ? session.engine.status!=='running' : previewPaused;
  const {visible, motionOff} = useMotionPreference(store.reduceMotion);
  const stage = useDialogueStage(session.id, session.messages, session.agents, paused, visible, route === 'brainstorm',session.engine);
  const pending=useRef(false);
  const onEngineEvent=(event:EngineEvent)=>{
    setStore(old=>({...old,sessions:old.sessions.map(s=>applyEngineEvent(s,event))}));
    if(event.type==='provider_error')setToast(['daily_quota_exhausted','credit_required','authentication_failed'].includes(event.data.code)?errorText(new EngineError(event.data.code)):'연결을 다시 확인하고 있어요.');
  };
  const {connection,sendTyping}=useEngineConnection(session.engine?.id,onEngineEvent,setToast);
  // Fetch the table art while the user is still typing a topic, so the scene is ready when it opens.
  useEffect(()=>{preloadSceneArt();},[]);
  useEffect(()=>{
    let cancelled=false;
    request<EngineConfig>('/api/config').then(value=>{if(!cancelled)setConfig(value);}).catch(()=>{if(!cancelled)setToast(['localhost','127.0.0.1','[::1]'].includes(location.hostname)?'대화 서버에 연결하지 못했어요. Bstom.cmd로 앱을 열어 주세요.':'대화 서버에 연결하지 못했어요. 잠시 후 새로고침해 주세요.');});
    request<Parameters<typeof importHistory>[1]>('/api/sessions').then(rows=>{if(!cancelled)setStore(old=>importHistory(old,rows));}).catch(()=>{});
    return()=>{cancelled=true;};
  },[]);
  useEffect(() => {
    if (route === "themes") setTheme(session.theme);
  }, [route, session.theme]);
  const notify = (v: string) => setToast(v);
  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(store));
      setStorageError(false);
    } catch {
      setStorageError(true);
    }
  }, [store]);
  useEffect(() => {
    const fn = () => {
      setRoute(getRoute());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", fn);
    return () => window.removeEventListener("hashchange", fn);
  }, []);
  useEffect(() => {
    if (!toast) return;
    const id = setTimeout(() => setToast(""), 3500);
    return () => clearTimeout(id);
  }, [toast]);
  const updateSession = useCallback(
    (change: (s: Session) => Session) =>
      setStore((old) => ({
        ...old,
        sessions: old.sessions.map((s) =>
          s.id === old.active ? change(s) : s,
        ),
      })),
    [],
  );
  async function newBrainstorm(project=''){
    if(pending.current)return;
    pending.current=true;setBusy(true);
    try{
      if(session.engine?.status==='running'){
        const snapshot=await request<Snapshot>(`/api/sessions/${session.engine.id}/pause`,{});
        onEngineEvent({type:'snapshot',seq:snapshot.seq,session_id:snapshot.id,data:snapshot});
      }
      setTopic('');setTheme('default');setSelected(['mint','purple','pink']);setStore(old=>({...old,project}));location.hash='topic';
    }catch(error){notify(errorText(error));}
    finally{pending.current=false;setBusy(false);}
  }
  async function chooseSession(id: string) {
    if(id!==session.id&&session.engine?.status==='running'){
      try{const snapshot=await request<Snapshot>(`/api/sessions/${session.engine.id}/pause`,{});onEngineEvent({type:'snapshot',seq:snapshot.seq,session_id:snapshot.id,data:snapshot});}catch(error){notify(errorText(error));return;}
    }
    const s = store.sessions.find((s) => s.id === id);
    if (s) setStore((old) => ({ ...old, active: id }));
    location.hash = "brainstorm";
    setPreviewPaused(false);
  }
  function addIdea(text:string,sessionId=session.id,speaker:Idea['speaker']='user',messageId?:string){
    setStore(old=>({...old,ideas:[{id:uid(),title:ideaTitle(text),text,tags:[],sessionId,speaker,messageId,createdAt:new Date().toISOString()},...old.ideas]}));
  }
  function save(m: Message) {
    const existing=store.ideas.find(i=>i.sessionId===session.id&&(i.messageId===m.id||i.text===m.text));
    if(existing){
      setStore(old=>({...old,ideas:old.ideas.filter(i=>i.id!==existing.id)}));
      notify("아이디어에서 뺐어요.");
      return;
    }
    addIdea(m.text,session.id,m.speaker,m.id);
    notify("아이디어로 담았어요.");
  }
  function quote(m: Message){
    const who=speakerName(m.speaker,store.name);
    updateSession(s=>({...s,notes:(s.notes.trim()?s.notes.replace(/\s*$/,'\n\n'):'')+`> ${m.text.replace(/\s+/g,' ')} — ${who}\n`}));
    notify("메모에 인용했어요.");
  }
  const changeIdea=(id:string,change:(i:Idea)=>Idea)=>setStore(old=>({...old,ideas:old.ideas.map(i=>i.id===id?change(i):i)}));
  function jumpToIdea(idea:Idea){
    if(!idea.messageId)return;
    if(idea.sessionId!==session.id)void chooseSession(idea.sessionId);
    else location.hash='brainstorm';
    setTab('Flow');
    setJump({id:idea.messageId,nonce:Date.now()});
  }
  const ideaActions=(sessionId:string):IdeaActions=>({
    onAdd:text=>{addIdea(text,sessionId);notify("아이디어를 추가했어요.");},
    onPick:id=>changeIdea(id,i=>({...i,picked:!i.picked})),
    onEdit:(id,text)=>changeIdea(id,i=>({...i,text,title:ideaTitle(text)})),
    onDelete:id=>{setStore(old=>({...old,ideas:old.ideas.filter(i=>i.id!==id)}));notify("아이디어를 삭제했어요.");},
    onJump:jumpToIdea,
  });
  useEffect(()=>{try{localStorage.setItem('bstom.drift',drift);}catch{}},[drift]);
  useEffect(()=>{try{localStorage.setItem('bstom.speed',speed);}catch{}},[speed]);
  /** The speed is the user's own preference: it applies to the open table at once and to every new one. */
  async function changeSpeed(next:Speed){
    if(next===speed)return;
    const previous=speed;setSpeed(next);
    const id=session.engine&&['running','paused'].includes(session.engine.status)?session.engine.id:'';
    if(!id)return;
    try{await request(`/api/sessions/${id}/speed`,{speed:next});}
    catch(error){setSpeed(previous);notify(errorText(error));}
  }
  async function createTable(title:string,project:string,ids:AgentId[],space:string,spread:Drift=drift,placeholder?:string){
    const available=config||await request<EngineConfig>('/api/config');
    if(available.default_mode==='compatible'&&!available.live_available)throw new EngineError('api_key_not_configured');
    const snapshot=await request<Snapshot>('/api/sessions',{topic:title,mode:available.default_mode,agent_ids:ids.map(id=>SERVER_AGENT[id]),theme:'mint',replace_active:true,drift:spread,speed,user_name:store.name.trim().slice(0,24)});
    const s={...fromSnapshot(snapshot,undefined,project),theme:space,id:placeholder||snapshot.id};
    setStore(old=>{
      const prev=placeholder?old.sessions.find(x=>x.id===placeholder):undefined;
      // The opening line stays on screen until the server has it, so the start never looks empty.
      const next={...fromSnapshot(snapshot,prev,project),theme:space,...(prev&&!snapshot.messages.length?{messages:prev.messages,launching:'message' as const}:{})};
      const rest=old.sessions.filter(previous=>previous.id!==placeholder&&!isBlank(previous)).map(previous=>previous.engine&&['running','paused'].includes(previous.engine.status)?{...previous,engine:{...previous.engine,status:'ended'}}:previous);
      return {...old,sessions:[next,...rest],active:next.id};
    });
    setPreviewPaused(false);return s;
  }
  /** `next` starts a table on a suggested topic ("이건 어때요?") instead of what is in the topic box. */
  async function start(next?:string){
    const title=(next??topic).trim();
    if(pending.current||!title)return;
    pending.current=true;setBusy(true);
    // Show the table at once with the user's line, like a chat app; the server catches up behind it.
    const localId=uid(),project=store.projects.some(p=>p.id===store.project)?store.project:'';
    const placeholder:Session={id:localId,topic:title,project,created:new Date().toISOString(),agents:selected,theme,drift,
      messages:[{id:`launch-${localId}`,speaker:'user',text:title,time:time()}],notes:'',step:0,launching:'table'};
    setStore(old=>({...old,project:'',sessions:[placeholder,...old.sessions.filter(s=>!isBlank(s))],active:localId}));
    setTab('Flow');location.hash='brainstorm';
    try{
      const table=await createTable(title,project,selected,theme,drift,localId);
      await sendUserMessage(table.engine!.id,title,
        snapshot=>onEngineEvent({type:'snapshot',seq:snapshot.seq,session_id:snapshot.id,data:snapshot}),
        ()=>notify('대화 기록에 다시 연결하고 있어요.'));
      if(next===undefined)setTopic('');
    }catch(error){
      // Nothing reached the server (or it refused): back to the topic box with the text kept.
      setStore(old=>{const s=old.sessions.find(x=>x.id===localId);return s?.engine&&!s.engine.waitingForStart?old:dropSessions(old,[localId]);});
      if(next!==undefined)setTopic(next);
      location.hash='topic';notify(errorText(error));
    }
    finally{pending.current=false;setBusy(false);}
  }
  async function send(text:string){
    if(pending.current||session.launching)return false;
    pending.current=true;setBusy(true);
    try{
      let current=session;
      if(!current.engine||['archived','ended'].includes(current.engine.status)){current=await createTable(session.topic,session.project,session.agents,session.theme,session.drift);if(session.engine)notify('지난 대화는 기록에 두고, 같은 주제로 새 테이블을 열었어요.');}
      await sendUserMessage(current.engine!.id,text,
        snapshot=>onEngineEvent({type:'snapshot',seq:snapshot.seq,session_id:snapshot.id,data:snapshot}),
        ()=>notify('메시지는 전달됐어요. 대화 기록을 다시 연결하고 있어요.'));
      return true;
    }catch(error){notify(errorText(error));return false;}
    finally{pending.current=false;setBusy(false);}
  }
  async function control(action:'pause'|'resume'|'continue'|'end'){
    if(!session.engine||['archived','ended'].includes(session.engine.status)){
      return;
    }
    if(pending.current)return;
    pending.current=true;setBusy(true);
    try{const snapshot=await request<Snapshot>(`/api/sessions/${session.engine.id}/${action}`,{});onEngineEvent({type:'snapshot',seq:snapshot.seq,session_id:snapshot.id,data:snapshot});}
    catch(error){notify(errorText(error));}
    finally{pending.current=false;setBusy(false);}
  }
  async function editTopic(){
    if(!topicDraft.trim()||pending.current)return;
    pending.current=true;setBusy(true);
    try{
      if(session.engine&&['running','paused'].includes(session.engine.status)){
        const snapshot=await request<Snapshot>(`/api/sessions/${session.engine.id}`,{topic:topicDraft.trim()},'PATCH');
        onEngineEvent({type:'snapshot',seq:snapshot.seq,session_id:snapshot.id,data:snapshot});
      }
      // A closed table only gets a new title here; starting a table would end whatever runs in another tab.
      else updateSession(s=>({...s,topic:topicDraft.trim(),renamed:true}));
      setModal(null);notify('주제를 수정했어요.');
    }catch(error){notify(errorText(error));}
    finally{pending.current=false;setBusy(false);}
  }
  const openManage=(kind:NonNullable<typeof manage>['kind'],id:string)=>{
    setManageDraft(kind==='renameProject'?store.projects.find(p=>p.id===id)?.name||'':kind==='renameSession'?store.sessions.find(s=>s.id===id)?.topic||'':kind==='moveSession'?store.projects.find(p=>p.id!==store.sessions.find(s=>s.id===id)?.project)?.id||'':'');
    setManage({kind,id});
  };
  /** Server copies move to data/trash/; a table the server no longer knows is removed locally only. */
  async function forgetOnServer(s:Session){
    if(!s.engine)return;
    try{await request(`/api/sessions/${s.engine.id}`,undefined,'DELETE');}
    catch(error){if(!(error instanceof EngineError&&error.code==='session_not_found'))throw error;}
  }
  async function removeSessions(targets:Session[],after:(old:Store,done:string[])=>Store,message:string){
    if(pending.current)return;
    pending.current=true;setBusy(true);
    const done:string[]=[];
    try{
      for(const s of targets){await forgetOnServer(s);done.push(s.id);}
      setStore(old=>after(old,done));
      if(done.includes(session.id))location.hash='topic';
      setManage(null);notify(message);
    }catch(error){
      if(done.length)setStore(old=>dropSessions(old,done));
      notify(errorText(error));
    }
    finally{pending.current=false;setBusy(false);}
  }
  async function renameSession(id:string,title:string){
    const target=store.sessions.find(s=>s.id===id);
    if(!target||!title.trim()||pending.current)return;
    pending.current=true;setBusy(true);
    try{
      if(target.engine&&['running','paused'].includes(target.engine.status)){
        const snapshot=await request<Snapshot>(`/api/sessions/${target.engine.id}`,{topic:title.trim()},'PATCH');
        onEngineEvent({type:'snapshot',seq:snapshot.seq,session_id:snapshot.id,data:snapshot});
      }
      else setStore(old=>({...old,sessions:old.sessions.map(s=>s.id===id?{...s,topic:title.trim(),renamed:true}:s)}));
      setManage(null);notify('대화 이름을 바꿨어요.');
    }catch(error){notify(errorText(error));}
    finally{pending.current=false;setBusy(false);}
  }
  function moveSession(id:string,project:string){
    const name=store.projects.find(p=>p.id===project)?.name;
    if(project&&!name)return;
    setStore(old=>({...old,sessions:old.sessions.map(s=>s.id===id?{...s,project}:s)}));
    setManage(null);notify(name?`‘${name}’ 프로젝트로 옮겼어요.`:'채팅 목록으로 뺐어요.');
  }
  function submitManage(){
    if(!manage)return;
    const {kind,id}=manage,draft=manageDraft.trim();
    if(kind==='renameProject'){
      if(!draft)return;
      setStore(old=>({...old,projects:old.projects.map(p=>p.id===id?{...p,name:draft}:p)}));
      setManage(null);notify('프로젝트 이름을 바꿨어요.');
    }else if(kind==='renameSession')void renameSession(id,draft);
    else if(kind==='moveSession')moveSession(id,draft);
    else if(kind==='deleteSession'){
      const target=store.sessions.find(s=>s.id===id);
      if(target)void removeSessions([target],(old,done)=>dropSessions(old,done),'대화를 삭제했어요.');
    }else if(kind==='deleteProject'){
      const moved=store.sessions.some(s=>s.project===id&&!isBlank(s));
      setStore(old=>dropProject(old,id));
      setManage(null);notify(moved?'프로젝트를 삭제했어요. 안의 대화는 채팅 목록으로 옮겼어요.':'프로젝트를 삭제했어요.');
    }
  }
  const thinking=session.engine?.agents.filter(a=>a.typing||a.state==='THINKING').map(a=>agents.find(v=>v.id===a.id)?.name).join(', ');
  const statusText=connection==='connecting'?'연결 중':session.engine?.status==='archived'?'보관됨':session.engine?.status==='ended'?'종료됨':paused?'일시정지':session.engine?.waitingForStart?'준비됨':thinking?`${thinking} 입력 중`:'대화 중';
  const closed=!!session.engine&&['archived','ended'].includes(session.engine.status);
  const statusKind=connection==='connecting'?'connecting':closed?'closed':paused?'paused':thinking?'thinking':'live';
  const sessionIdeas = store.ideas.filter((i) => i.sessionId === session.id);
  return (
    <div className={motionOff ? "app reduce-motion" : "app"}>
      <a className="skip-link" href="#main">
        본문으로 이동
      </a>
      <Header route={route} onNewBrainstorm={()=>void newBrainstorm()} name={store.name} developer={isDeveloper(store.name)} sidebarOpen={sidebarOpen} onToggleSidebar={()=>setSidebarOpen(open=>!open)} onFriends={()=>setFriends({})} />
      <div
        className={`workspace ${hasTable ? 'brainstorm-workspace panel-open' : ''} ${sidebarOpen ? '' : 'sidebar-collapsed'}`}
      >
        <Sidebar
          store={store}
          onNewBrainstorm={()=>void newBrainstorm()}
          onProject={(id) => setStore((old) => ({ ...old, project: id }))}
          onNewProject={() => {
            setNewProjectFor(null);setModal("project");
          }}
          onSession={chooseSession}
          onRenameProject={id=>openManage('renameProject',id)}
          onDeleteProject={id=>openManage('deleteProject',id)}
          onNewInProject={id=>void newBrainstorm(id)}
          onRenameSession={id=>openManage('renameSession',id)}
          onMoveSession={id=>openManage('moveSession',id)}
          onDeleteSession={id=>openManage('deleteSession',id)}
          onDropSession={(id,project)=>{if(store.sessions.find(s=>s.id===id)?.project!==project)moveSession(id,project);}}
        />
        <main id="main" className="main-content">
          {hasTable ? (
            <>
              <section className="topic-banner">
                <div>
                  <h1>{session.topic}</h1>
                  {session.goal && session.goal !== session.topic ? <p className="goal-line" title="세 친구가 함께 보는 목표예요. 말을 걸면 목표가 바뀔 수 있어요."><span>목표</span>{session.goal}</p> : null}
                </div>
                <Button
                  className="button ghost"
                  onClick={() => {setTopicDraft(session.topic); setModal('topic');}}
                  aria-label="주제 수정"
                  title="주제 수정"
                >
                  <PencilLine size={18}/>
                </Button>
              </section>
              <div className="scene-toolbar">
                <div className="row">
                  <span className="live-label" data-state={statusKind} title={statusText} role="status">
                    <span className="status-dot" aria-hidden="true" />
                    <span className={statusKind==='thinking'||statusKind==='closed'||statusKind==='paused'?'live-text':'sr-only'}>{statusText}</span>
                  </span>
                  {session.engine&&['running','paused'].includes(session.engine.status)&&<div className="table-controls" role="group" aria-label="대화 조절">
                    <Button variant="ghost" className={`table-control ${paused||session.engine.awaitingUser?'is-resume':''}`} aria-pressed={paused} disabled={busy}
                      title={paused||session.engine.awaitingUser?'대화 이어가기':'대화 잠깐 멈추기'}
                      onClick={() => void control(paused?'resume':session.engine?.awaitingUser?'continue':'pause')}>
                      {paused||session.engine.awaitingUser?<><Play size={13}/>이어가기</>:<><Pause size={13}/>멈추기</>}
                    </Button>
                    <Button variant="ghost" className="table-control" disabled={busy} onClick={()=>void control('end')} title="대화 마치기"><Square size={12}/>마치기</Button>
                  </div>}
                  {session.engine&&['running','paused'].includes(session.engine.status)&&<div className="speed-picker" role="radiogroup" aria-label="대화 속도" title="친구들이 말을 주고받는 속도예요. 내 말에는 언제나 바로 답해요.">
                    <Gauge size={14} aria-hidden="true"/>
                    {SPEEDS.map(s=><button type="button" role="radio" key={s.id} aria-checked={speed===s.id} title={s.hint} onClick={()=>void changeSpeed(s.id)}>{s.name}</button>)}
                  </div>}
                  <ProjectPicker projects={store.projects} value={store.projects.some(p=>p.id===session.project)?session.project:''} label="이 대화의 프로젝트"
                    onChange={id=>{if(id!==session.project)moveSession(session.id,id);}} onNewProject={()=>{setNewProjectFor('session');setModal('project');}} />
                </div>
                <a
                  href="#themes"
                  aria-label="테마"
                  title="테마"
                  onClick={() => {
                    setTheme(session.theme);
                  }}
                >
                  <Palette size={15} />
                </a>
              </div>
              <StartProgress session={session} connection={connection} motionOff={motionOff} />
              <BrainstormScene
                messages={session.messages}
                selected={session.agents}
                activeMessage={stage.bubbleMessage}
                stateFor={stage.stateFor}
                paused={paused || !visible}
                motionOff={motionOff}
                performanceKey={stage.activeMessage?.id}
                onRead={(id)=>{setTab('Flow');if(id)setJump({id,nonce:Date.now()});document.getElementById('right-panel')?.scrollIntoView({block:'nearest',behavior:motionOff?'auto':'smooth'});}}
              />
              {closed&&LOCAL_PREVIEW&&<WrapUp session={session} ideas={sessionIdeas} notify={notify} motionOff={motionOff}
                onOutcome={outcome=>updateSession(s=>({...s,outcome,outcomePending:false}))}
                onNote={notes=>updateSession(s=>({...s,notes}))}
                onMap={()=>{setTab('Map');document.getElementById('right-panel')?.scrollIntoView({block:'nearest',behavior:motionOff?'auto':'smooth'});}}
                onJump={id=>{setTab('Flow');setJump({id,nonce:Date.now()});}} />}
              {closed&&<EndFeedback session={session} />}
              {closed&&NEXT_TOPICS&&<NextTopics session={session} busy={busy} onStart={title=>void start(title)}
                onMap={()=>{setTab('Map');document.getElementById('right-panel')?.scrollIntoView({block:'nearest',behavior:motionOff?'auto':'smooth'});}} />}
              <MessageComposer onSend={send} disabled={busy||!!session.launching}
                onTyping={session.engine?.status==='running'&&!session.engine.waitingForStart&&connection==='connected'?sendTyping:undefined}
                placeholder={closed?'메시지를 보내면 같은 주제로 새 테이블을 열어요':undefined} />
            </>
          ) : (
            <>
              {!showTopic&&<a className="back-link" href="#brainstorm" aria-label="테이블로 돌아가기" title="테이블로 돌아가기">
                <ArrowLeft size={16} />
              </a>}
              {showTopic && (
                <TopicPage
                  projectSlot={<ProjectPicker projects={store.projects} value={store.projects.some(p=>p.id===store.project)?store.project:''} label="저장할 프로젝트"
                    onChange={id=>setStore(old=>({...old,project:id}))} onNewProject={()=>{setNewProjectFor('start');setModal('project');}} />}
                  topic={topic}
                  setTopic={setTopic}
                  selected={selected}
                  onSelected={setSelected}
                  busy={busy}
                  onNext={()=>void start()}
                  onFriends={(id)=>setFriends({initial:id})}
                  drift={drift}
                  onDrift={setDrift}
                />
              )}
              {route === "agents" && (
                <AgentsPage
                  selected={selected}
                  onChange={setSelected}
                  onNext={() => {
                    location.hash = 'topic';
                  }}
                />
              )}
              {route === "themes" && (
                <ThemesPage
                  value={theme}
                  onChange={setTheme}
                  creating={false}
                  onDone={() => {
                      updateSession((s) => ({ ...s, theme }));
                      location.hash = "brainstorm";
                  }}
                />
              )}
              {route === "ideas" && (
                <IdeasPage
                  ideas={store.ideas}
                  sessions={store.sessions}
                  me={store.name}
                  actions={ideaActions(session.id)}
                  onSession={id=>{setTab('Flow');void chooseSession(id);}}
                />
              )}
              {route === "feedback" && <FeedbackPage notify={notify} />}
              {route === "history" && (
                <HistoryPage store={store} onSession={chooseSession} onRename={id=>openManage("renameSession",id)} onMove={id=>openManage("moveSession",id)} onDelete={id=>openManage("deleteSession",id)} />
              )}
              {route === "dev" && (isDeveloper(store.name) ? <DevPage /> : (
                <div className="page"><p>개발자 모드는 프로필 이름이 '개발자'일 때만 열려요.</p></div>
              ))}
              {route === "profile" && (
                <ProfilePage
                  store={store}
                  onSave={(name) => {
                    setStore((old) => ({ ...old, name }));
                    notify(isDeveloper(name)?"개발자 모드가 켜졌어요. 위쪽 메뉴에서 열 수 있어요.":"프로필을 저장했어요.");
                  }}
                  onMotion={(reduceMotion) =>
                    setStore((old) => ({ ...old, reduceMotion }))
                  }
                  onNotice={() => setNotice('again')}
                />
              )}
            </>
          )}
        </main>
        {hasTable && (
          <RightPanel
            tab={tab}
            onTab={setTab}
            session={session}
            ideas={sessionIdeas}
            name={store.name}
            onSave={save}
            onQuote={quote}
            onNote={(notes) => updateSession((s) => ({ ...s, notes }))}
            ideaActions={ideaActions(session.id)}
            notify={notify}
            activeMessageId={stage.activeMessage?.id}
            jump={jump}
            onFriend={(id)=>setFriends({initial:id})}
            onJumpTo={(id)=>{setTab('Flow');setJump({id,nonce:Date.now()});}}
          />
        )}
      </div>
      {storageError && (
        <div className="storage-warning" role="alert">
          브라우저 저장 공간을 사용할 수 없어 변경 내용이 이번 화면에만
          유지됩니다.
        </div>
      )}
      {friends && (
        <FriendsOverlay initial={friends.initial} onClose={()=>setFriends(null)}
          {...(!hasTable&&showTopic?{selected,onSelected:setSelected}:{})} />
      )}
      {notice==='first'&&<NoticeDialog onAgree={()=>{rememberNotice();setNotice(null);}}/>}
      {notice==='again'&&<NoticeDialog onClose={()=>setNotice(null)}/>}
      {newBuild && (
        <div className="update-bar" role="status">
          <span>새 버전이 나왔어요</span>
          <button type="button" onClick={() => location.reload()}>새로고침</button>
        </div>
      )}
      {toast && (
        <div className="toast" role="status">
          <Check size={17} />
          {toast}
        </div>
      )}
      {modal === 'topic' && <Modal title="주제 수정" onClose={()=>setModal(null)}>
        <form onSubmit={e=>{e.preventDefault();void editTopic();}}>
          <label htmlFor="topic-edit">함께 나눌 주제</label>
          <input id="topic-edit" autoFocus required maxLength={500} value={topicDraft} onChange={e=>setTopicDraft(e.target.value)} />
          <Button variant="primary">수정 내용 저장</Button>
        </form>
      </Modal>}
      {manage && (()=>{
        const project=store.projects.find(p=>p.id===manage.id),target=store.sessions.find(s=>s.id===manage.id);
        const close=()=>setManage(null);
        const submit=(e:React.FormEvent)=>{e.preventDefault();submitManage();};
        if(manage.kind==='renameProject'||manage.kind==='renameSession'){
          const isProject=manage.kind==='renameProject';
          return <Modal title={isProject?'프로젝트 이름 바꾸기':'대화 이름 바꾸기'} onClose={close}>
            <form onSubmit={submit}>
              <label htmlFor="manage-name">{isProject?'프로젝트 이름':'대화 이름'}</label>
              <input id="manage-name" autoFocus required maxLength={isProject?40:120} value={manageDraft} onChange={e=>setManageDraft(e.target.value)} />
              <Button variant="primary" disabled={busy}>저장</Button>
            </form>
          </Modal>;
        }
        if(manage.kind==='moveSession')return <Modal title={target?.project?'프로젝트 옮기기':'프로젝트에 넣기'} onClose={close}>
          <p className="modal-lead"><strong>{target?.topic}</strong> 대화를 둘 곳을 고르세요.</p>
          <div className="move-list" role="list">
            {target?.project&&<button type="button" role="listitem" className="move-option" onClick={()=>moveSession(manage.id,'')}>
              <MessageCircle size={17} /><span>프로젝트에서 빼기 (채팅 목록)</span><ChevronRight size={15} />
            </button>}
            {store.projects.filter(p=>p.id!==target?.project).map(p=>(
              <button key={p.id} type="button" role="listitem" className="move-option" onClick={()=>moveSession(manage.id,p.id)}>
                <Folder size={17} className={`color-${store.projects.indexOf(p)%3}`} /><span>{p.name}</span><ChevronRight size={15} />
              </button>
            ))}
          </div>
        </Modal>;
        if(manage.kind==='deleteProject'){
          const inside=store.sessions.filter(s=>s.project===manage.id&&!isBlank(s)).length;
          return <Modal title="프로젝트 삭제" onClose={close}>
            <form onSubmit={submit} className="confirm-form">
              <p><strong>{project?.name}</strong> 프로젝트를 삭제할까요?</p>
              <p className="confirm-note">{inside?`안의 대화 ${inside}개는 지우지 않고 채팅 목록으로 옮겨요.`:'비어 있는 프로젝트예요.'}</p>
              <div className="confirm-actions">
                <Button type="button" variant="ghost" onClick={close}>취소</Button>
                <Button variant="primary" className="danger" autoFocus>삭제</Button>
              </div>
            </form>
          </Modal>;
        }
        const sessionsInside=target?[target]:[];
        const ideaCount=store.ideas.filter(i=>sessionsInside.some(s=>s.id===i.sessionId)).length;
        return <Modal title="대화 삭제" onClose={close}>
          <form onSubmit={submit} className="confirm-form">
            <p>
              <strong>{target?.topic}</strong> 대화를 삭제할까요?
              {ideaCount>0&&<> 여기서 담은 아이디어 {ideaCount}개도 함께 지워져요.</>}
            </p>
            <p className="confirm-note">기록 파일은 지우지 않고 이 PC의 data/trash 폴더에 보관해요.</p>
            <div className="confirm-actions">
              <Button type="button" variant="ghost" onClick={close}>취소</Button>
              <Button variant="primary" className="danger" disabled={busy} autoFocus>삭제</Button>
            </div>
          </form>
        </Modal>;
      })()}
      {modal === "project" && (
        <Modal title="새 프로젝트 만들기" onClose={() => setModal(null)}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!projectName.trim()) return;
              const id = uid();
              const name = projectName.trim(), target = newProjectFor === 'session' ? session.id : null;
              setStore((old) => ({
                ...old,
                projects: [...old.projects, { id, name }],
                project: newProjectFor === 'start' ? id : old.project,
                sessions: target ? old.sessions.map(s => s.id === target ? { ...s, project: id } : s) : old.sessions,
              }));
              setProjectName("");
              setModal(null);setNewProjectFor(null);
              notify(target ? `‘${name}’ 프로젝트를 만들고 이 대화를 넣었어요.` : "새 프로젝트를 만들었어요.");
            }}
          >
            <label htmlFor="project-name">프로젝트 이름</label>
            <input
              id="project-name"
              required
              autoFocus
              maxLength={40}
              value={projectName}
              onChange={(e) => setProjectName(e.target.value)}
              placeholder="예: 다음 여행의 작은 발견"
            />
            <Button variant="primary">프로젝트 만들기</Button>
          </form>
        </Modal>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);

