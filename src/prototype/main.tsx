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
} from "./data/model";
import { Header, Sidebar, RightPanel, useRemembered } from "./components/Layout";
import { BrainstormScene } from "./components/BrainstormScene";
import { MessageComposer } from "./components/MessageComposer";
import {SceneLab} from './components/SceneLab';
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
const routes = [
  "brainstorm",
  "topic",
  "agents",
  "themes",
  "ideas",
  "history",
  "profile",
];
const getRoute = () =>
  routes.includes(location.hash.slice(1))
    ? location.hash.slice(1)
    : "topic";
function App() {
  const [store, setStore] = useState<Store>(load),
    [route, setRoute] = useState(getRoute),
    [tab, setTab] = useState("Flow"),
    [topic, setTopic] = useState(""),
    [selected, setSelected] = useState<AgentId[]>(["mint", "purple", "pink"]),
    [theme, setTheme] = useState("default"),
    [previewPaused, setPreviewPaused] = useState(false),
    [config, setConfig] = useState<EngineConfig>(),
    [busy, setBusy] = useState(false),
    [toast, setToast] = useState(""),
    [storageError, setStorageError] = useState(false),
    [modal, setModal] = useState<"project" | "idea" | "topic" | null>(null),
    [topicDraft, setTopicDraft] = useState(''),
    [projectName, setProjectName] = useState(""),
    [ideaTitle, setIdeaTitle] = useState(""),
    [ideaText, setIdeaText] = useState(""),
    [ideaTags, setIdeaTags] = useState("");
  const session =
    store.sessions.find((s) => s.id === store.active) || store.sessions[0];
  const hasTable=route==='brainstorm'&&!!session.engine;
  const [sidebarOpen,setSidebarOpen]=useRemembered('bstom.sidebarOpen',true);
  const showTopic=route==='topic'||route==='brainstorm'&&!session.engine;
  const paused=session.engine ? session.engine.status!=='running' : previewPaused;
  const {visible, motionOff} = useMotionPreference(store.reduceMotion);
  const stage = useDialogueStage(session.id, session.messages, session.agents, paused, visible, route === 'brainstorm',session.engine);
  const pending=useRef(false);
  const onEngineEvent=(event:EngineEvent)=>{
    setStore(old=>({...old,sessions:old.sessions.map(s=>applyEngineEvent(s,event))}));
    if(event.type==='provider_error')setToast(['daily_quota_exhausted','credit_required','authentication_failed'].includes(event.data.code)?errorText(new EngineError(event.data.code)):'연결을 다시 확인하고 있어요.');
  };
  const connection=useEngineConnection(session.engine?.id,onEngineEvent,setToast);
  useEffect(()=>{
    let cancelled=false;
    request<EngineConfig>('/api/config').then(value=>{if(!cancelled)setConfig(value);}).catch(()=>{if(!cancelled)setToast('대화 서버에 연결하지 못했어요. Bstom.cmd로 앱을 열어 주세요.');});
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
  async function newBrainstorm(){
    if(pending.current)return;
    pending.current=true;setBusy(true);
    try{
      if(session.engine?.status==='running'){
        const snapshot=await request<Snapshot>(`/api/sessions/${session.engine.id}/pause`,{});
        onEngineEvent({type:'snapshot',seq:snapshot.seq,session_id:snapshot.id,data:snapshot});
      }
      setTopic('');setTheme('default');setSelected(['mint','purple','pink']);location.hash='topic';
    }catch(error){notify(errorText(error));}
    finally{pending.current=false;setBusy(false);}
  }
  async function chooseSession(id: string) {
    if(id!==session.id&&session.engine?.status==='running'){
      try{const snapshot=await request<Snapshot>(`/api/sessions/${session.engine.id}/pause`,{});onEngineEvent({type:'snapshot',seq:snapshot.seq,session_id:snapshot.id,data:snapshot});}catch(error){notify(errorText(error));return;}
    }
    const s = store.sessions.find((s) => s.id === id);
    if (s) setStore((old) => ({ ...old, active: id, project: s.project }));
    location.hash = "brainstorm";
    setPreviewPaused(false);
  }
  function save(m: Message) {
    if (
      store.ideas.some((i) => i.text === m.text && i.sessionId === session.id)
    ) {
      notify("이미 보관한 생각이에요.");
      return;
    }
    setStore((old) => ({
      ...old,
      ideas: [
        {
          id: uid(),
          title: m.text.length > 30 ? m.text.slice(0, 30) + "…" : m.text,
          text: m.text,
          tags: ["대화에서 발견"],
          sessionId: session.id,
          speaker: m.speaker,
          messageId: m.id,
        },
        ...old.ideas,
      ],
    }));
    notify("아이디어 보관함에 담았어요.");
  }
  async function createTable(title:string,project:string,ids:AgentId[],space:string){
    const available=config||await request<EngineConfig>('/api/config');
    if(available.default_mode==='compatible'&&!available.live_available)throw new EngineError('api_key_not_configured');
    const snapshot=await request<Snapshot>('/api/sessions',{topic:title,mode:available.default_mode,agent_ids:ids.map(id=>SERVER_AGENT[id]),theme:'mint',replace_active:true});
    const s={...fromSnapshot(snapshot,undefined,project),theme:space};
    setStore(old=>({...old,sessions:[s,...old.sessions.map(previous=>previous.engine&&['running','paused'].includes(previous.engine.status)?{...previous,engine:{...previous.engine,status:'ended'}}:previous)],active:s.id}));
    setPreviewPaused(false);return s;
  }
  async function start(){
    if(pending.current)return;
    pending.current=true;setBusy(true);
    try{
      const table=await createTable(topic.trim(),store.project,selected,theme);
      await sendUserMessage(table.engine!.id,topic.trim(),
        snapshot=>onEngineEvent({type:'snapshot',seq:snapshot.seq,session_id:snapshot.id,data:snapshot}),
        ()=>notify('대화 기록에 다시 연결하고 있어요.'));
      location.hash='brainstorm';
    }catch(error){notify(errorText(error));}
    finally{pending.current=false;setBusy(false);}
  }
  async function send(text:string){
    if(pending.current)return false;
    pending.current=true;setBusy(true);
    try{
      let current=session;
      if(!current.engine||['archived','ended'].includes(current.engine.status))current=await createTable(session.topic,session.project,session.agents,session.theme);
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
      }else if(session.engine){await createTable(topicDraft.trim(),session.project,session.agents,session.theme);}
      else updateSession(s=>({...s,topic:topicDraft.trim()}));
      setModal(null);notify('주제를 수정했어요. 이전 대화와 메모도 보관돼요.');
    }catch(error){notify(errorText(error));}
    finally{pending.current=false;setBusy(false);}
  }
  const thinking=session.engine?.agents.filter(a=>a.typing||a.state==='THINKING').map(a=>agents.find(v=>v.id===a.id)?.name).join(', ');
  const statusText=connection==='connecting'?'연결 중':session.engine?.status==='archived'?'보관됨':session.engine?.status==='ended'?'종료됨':paused?'일시정지':session.engine?.waitingForStart?'준비됨':thinking?`${thinking} 입력 중`:'대화 중';
  const sessionIdeas = store.ideas.filter((i) => i.sessionId === session.id);
  return (
    <div className={motionOff ? "app reduce-motion" : "app"}>
      <a className="skip-link" href="#main">
        본문으로 이동
      </a>
      <Header route={route} onNewBrainstorm={()=>void newBrainstorm()} name={store.name} sidebarOpen={sidebarOpen} onToggleSidebar={()=>setSidebarOpen(open=>!open)} />
      <div
        className={`workspace ${hasTable ? 'brainstorm-workspace panel-open' : ''} ${sidebarOpen ? '' : 'sidebar-collapsed'}`}
      >
        <Sidebar
          store={store}
          onNewBrainstorm={()=>void newBrainstorm()}
          onProject={(id) => setStore((old) => ({ ...old, project: id }))}
          onNewProject={() => {
            setModal("project");
          }}
          onSession={chooseSession}
        />
        <main id="main" className="main-content">
          {hasTable ? (
            <>
              <section className="topic-banner">
                <div>
                  <h1>{session.topic}</h1>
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
                  <span className="live-label" title={statusText} aria-label={statusText}>
                    <span className="status-dot" />
                    <span className="sr-only">{statusText}</span>
                  </span>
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
              <BrainstormScene
                preview={!session.engine}
                messages={session.messages}
                selected={session.agents}
                activeMessage={stage.bubbleMessage}
                stateFor={stage.stateFor}
                paused={paused || !visible}
                motionOff={motionOff}
                performanceKey={stage.activeMessage?.id}
                onRead={()=>{setTab('Flow');document.getElementById('right-panel')?.scrollIntoView({block:'nearest',behavior:motionOff?'auto':'smooth'});}}
              />
              {session.engine&&['running','paused'].includes(session.engine.status)&&<div className="scene-bottom">
                <Button
                  variant="ghost"
                  aria-pressed={paused}
                  aria-label={paused||session.engine?.awaitingUser?'대화 이어가기':'대화 일시정지'}
                  title={paused||session.engine?.awaitingUser?'대화 이어가기':'대화 일시정지'}
                  disabled={busy}
                  onClick={() => void control(paused?'resume':session.engine?.awaitingUser?'continue':'pause')}
                >
                  {paused || !session.engine || session.engine.awaitingUser ? (
                    <Play size={14} />
                  ) : (
                    <Pause size={14} />
                  )}{" "}
                </Button>
                <Button variant="ghost" disabled={busy} onClick={()=>void control('end')} aria-label="대화 마치기" title="대화 마치기"><Square size={14}/></Button>
              </div>}
              <MessageComposer onSend={send} disabled={busy} />
            </>
          ) : (
            <>
              {!showTopic&&<a className="back-link" href="#brainstorm" aria-label="테이블로 돌아가기" title="테이블로 돌아가기">
                <ArrowLeft size={16} />
              </a>}
              {showTopic && (
                <TopicPage
                  topic={topic}
                  setTopic={setTopic}
                  selected={selected}
                  onSelected={setSelected}
                  busy={busy}
                  onNext={()=>void start()}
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
                  onDelete={(id) => {
                    setStore((old) => ({
                      ...old,
                      ideas: old.ideas.filter((i) => i.id !== id),
                    }));
                    notify("아이디어를 삭제했어요.");
                  }}
                  onNew={() => setModal("idea")}
                />
              )}
              {route === "history" && (
                <HistoryPage store={store} onSession={chooseSession} />
              )}
              {route === "profile" && (
                <ProfilePage
                  store={store}
                  onSave={(name) => {
                    setStore((old) => ({ ...old, name }));
                    notify("프로필을 저장했어요.");
                  }}
                  onMotion={(reduceMotion) =>
                    setStore((old) => ({ ...old, reduceMotion }))
                  }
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
            onNote={(notes) => updateSession((s) => ({ ...s, notes }))}
            activeMessageId={stage.activeMessage?.id}
          />
        )}
      </div>
      {storageError && (
        <div className="storage-warning" role="alert">
          브라우저 저장 공간을 사용할 수 없어 변경 내용이 이번 화면에만
          유지됩니다.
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
          <input id="topic-edit" autoFocus required maxLength={120} value={topicDraft} onChange={e=>setTopicDraft(e.target.value)} />
          <Button variant="primary">수정 내용 저장</Button>
        </form>
      </Modal>}
      {modal === "project" && (
        <Modal title="새 프로젝트 만들기" onClose={() => setModal(null)}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!projectName.trim()) return;
              const id = uid();
              setStore((old) => ({
                ...old,
                projects: [...old.projects, { id, name: projectName.trim() }],
                project: id,
              }));
              setProjectName("");
              setModal(null);
              notify("새 프로젝트를 만들었어요.");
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
      {modal === "idea" && (
        <Modal title="새로운 생각 담기" onClose={() => setModal(null)}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!ideaTitle.trim() || !ideaText.trim()) return;
              const idea: Idea = {
                id: uid(),
                title: ideaTitle.trim(),
                text: ideaText.trim(),
                tags: ideaTags
                  .split(",")
                  .map((t) => t.trim())
                  .filter(Boolean)
                  .slice(0, 5),
                sessionId: session.id,
              };
              setStore((old) => ({ ...old, ideas: [idea, ...old.ideas] }));
              setIdeaTitle("");
              setIdeaText("");
              setIdeaTags("");
              setModal(null);
              notify("새 아이디어를 담았어요.");
            }}
          >
            <label htmlFor="idea-title">제목</label>
            <input
              id="idea-title"
              required
              maxLength={80}
              value={ideaTitle}
              onChange={(e) => setIdeaTitle(e.target.value)}
            />
            <label htmlFor="idea-text">아이디어</label>
            <textarea
              id="idea-text"
              required
              rows={5}
              maxLength={2000}
              value={ideaText}
              onChange={(e) => setIdeaText(e.target.value)}
            />
            <label htmlFor="idea-tags">태그 · 쉼표로 구분</label>
            <input
              id="idea-tags"
              maxLength={100}
              value={ideaTags}
              onChange={(e) => setIdeaTags(e.target.value)}
              placeholder="여행, 영감"
            />
            <Button variant="primary">아이디어 저장</Button>
          </form>
        </Modal>
      )}
    </div>
  );
}
function Root(){
 const [hash,setHash]=useState(location.hash);
 useEffect(()=>{const fn=()=>setHash(location.hash);window.addEventListener('hashchange',fn);return()=>window.removeEventListener('hashchange',fn)},[]);
 return hash==='#scene-lab'?<SceneLab/>:<App/>;
}
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <Root />
  </React.StrictMode>,
);

