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
  STORE_KEY,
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
import {applyEngineEvent,fromSnapshot,importHistory,request,sendUserMessage,errorText,EngineError,SERVER_AGENT,type Credits,type EngineConfig,type EngineEvent,type Snapshot} from './data/engine';
import {StartProgress,preloadSceneArt} from './components/Progress';
import {DevPage} from './pages/DevPage';
import {WelcomeDialog,welcomeUnseen,rememberWelcome} from './components/Welcome';
import {DEV_KEEP,keepForDev} from './components/DevInsight';
import {NoticeDialog,noticeAgreed,rememberNotice} from './components/Notice';
import {WrapUp} from './components/WrapUp';
import {Concluded,markTalking} from './components/Concluded';
import {PatchNotesDialog} from './components/PatchNotes';
import {patchUnseen,rememberPatch} from './data/patchNotes';
import {FeedbackPage} from './pages/FeedbackPage';
import {NextTopics} from './components/NextTopics';
import {EndFeedback} from './components/EndFeedback';
import {SignInDialog} from './components/Account';
import {fetchAccount,switchSpace,loginResult,loginMessage,type Account} from './data/account';
import { tr, lang } from './i18n';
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
    [credits, setCredits] = useState<Credits>(),
    [busy, setBusy] = useState(false),
    [toast, setToast] = useState(startToast),
    [account, setAccount] = useState<Account>(),
    [signIn, setSignIn] = useState(false),
    [notice, setNotice] = useState<'first'|'again'|null>(()=>noticeAgreed()?null:'first'),
    // What changed: opens once after an update for anyone who has agreed to the notice before (new visitors skip it).
    [welcome, setWelcome] = useState(welcomeUnseen),
    [patch, setPatch] = useState(()=>{try{return patchUnseen()&&localStorage.getItem('bstom.notice')!==null;}catch{return false;}}),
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
  // Developer mode: the table's internal events, per engine table (kept in memory only, for the 개발 tab).
  const [devLog,setDevLog]=useState<Record<string,EngineEvent[]>>({});
  const developer=!!account?.developer;  // the server decides: this PC, or the operator's Google account
  const devOn=useRef(developer);devOn.current=developer;
  const onEngineEvent=(event:EngineEvent)=>{
    if(devOn.current&&event.session_id&&keepForDev(event))
      setDevLog(old=>({...old,[event.session_id]:[...(old[event.session_id]||[]),event].slice(-DEV_KEEP)}));
    setStore(old=>({...old,sessions:old.sessions.map(s=>applyEngineEvent(s,event))}));
    if(event.type==='provider_error')setToast(['daily_quota_exhausted','credit_required','authentication_failed','provider_unavailable'].includes(event.data.code)?errorText(new EngineError(event.data.code)):tr('연결을 다시 확인하고 있어요.','Checking the connection again.'));
    // Safety limits pause a table or make the friends wait; say why, since nothing else on screen does.
    if(event.type==='budget_reached'&&(event.data.scope==='hard'||event.data.scope==='credits'||event.data.scope==='spend_cap'))setToast(errorText(new EngineError(event.data.reason)));
    // One friend line on screen = one credit; the server sends what is left after each line and after a coupon.
    if(event.type==='credits')setCredits(old=>({welcome:old?.welcome,...event.data,enabled:true}));
    if(event.type==='budget_reached'&&event.data.credits)setCredits(old=>({welcome:old?.welcome,...event.data.credits,enabled:true}));
    // Phase 2: a table may also go quiet because it needs the user's answer or kept circling one point.
    // A concluded round shows its own card (Concluded) instead of a toast.
    if(event.type==='conversation_idle'&&event.data?.reason!=='concluded')setToast(event.data?.reason==='needs_more'
      ?tr('친구들이 더 보탤 게 없대요. 조건이나 방향을 하나 더 알려 주면 이어서 이야기해요.','The friends have nothing more to add. Tell them one more condition or direction and they will carry on.')
      :event.data?.reason==='needs_user'
      ?tr('친구들이 네 답을 기다리고 있어요. 물어본 것에 답해 주면 이어서 이야기해요.','The friends are waiting for your answer. Reply and they will carry on.')
      :['stalled','saturated'].includes(event.data?.reason)
      ?tr('지금은 더 보탤 생각이 없어서 테이블이 잠시 조용해요. 지금까지 나온 생각은 그대로 있어요. 새 방향을 말하거나 이어가기를 누르면 다시 시작해요.','Nothing new to add right now, so the table went quiet. Everything so far is kept. Suggest a direction or press Continue to go on.')
      :tr('친구들이 한참 이야기해서 잠깐 기다리고 있어요. 말을 걸거나 이어가기를 누르면 다시 시작해요.','The friends talked for a while and are waiting. Say something or press Continue to go on.'));
  };
  const [reopened,setReopened]=useState(0);
  const {connection,sendTyping}=useEngineConnection(session.engine?.id,onEngineEvent,setToast,reopened);
  // Fetch the table art while the user is still typing a topic, so the scene is ready when it opens.
  useEffect(()=>{preloadSceneArt();},[]);
  useEffect(()=>{if(session.engine?.status==='running'&&!session.engine.concluded)markTalking(session.id);},[session.id,session.engine?.status,session.engine?.concluded]);
  useEffect(()=>{
    let cancelled=false;
    request<EngineConfig>('/api/config').then(value=>{if(!cancelled)setConfig(value);}).catch(()=>{if(!cancelled)setToast(['localhost','127.0.0.1','[::1]'].includes(location.hostname)?tr('대화 서버에 연결하지 못했어요. Bstom.cmd로 앱을 열어 주세요.','Could not reach the chat server. Please open the app with Bstom.cmd.'):tr('대화 서버에 연결하지 못했어요. 잠시 후 새로고침해 주세요.','Could not reach the chat server. Please refresh in a moment.'));});
    request<Credits>('/api/credits').then(value=>{if(!cancelled)setCredits(value);}).catch(()=>{});
    request<Parameters<typeof importHistory>[1]>('/api/sessions').then(rows=>{if(!cancelled)setStore(old=>importHistory(old,rows));}).catch(()=>{});
    return()=>{cancelled=true;};
  },[]);
  // Signed in or out in another tab (or the cookie is gone): show the right person's chats.
  useEffect(()=>{
    let cancelled=false;
    const check=()=>{
      if(document.hidden)return;
      fetchAccount().then(value=>{if(cancelled)return;if(switchSpace(value))location.reload();else setAccount(value);}).catch(()=>{});
    };
    check();
    document.addEventListener('visibilitychange',check);
    return()=>{cancelled=true;document.removeEventListener('visibilitychange',check);};
  },[]);
  async function openSignIn(){
    // The number of chats that would move is asked again: tables may have been opened since the page loaded.
    try{setAccount(await fetchAccount());}catch(error){notify(errorText(error));return;}
    setSignIn(true);
  }
  function accountChanged(kept:boolean){
    fetchAccount().then(value=>{switchSpace(value,kept);location.reload();}).catch(()=>location.reload());
  }
  useEffect(() => {
    if (route === "themes") setTheme(session.theme);
  }, [route, session.theme]);
  const notify = (v: string) => setToast(v);
  useEffect(() => {
    try {
      localStorage.setItem(STORE_KEY, JSON.stringify(store));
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
      notify(tr('아이디어에서 뺐어요.','Removed from ideas.'));
      return;
    }
    addIdea(m.text,session.id,m.speaker,m.id);
    notify(tr('아이디어로 담았어요. 아이디어 보관함에서 다시 볼 수 있어요.','Saved as an idea. Find it in the idea box.'));
  }
  function quote(m: Message){
    const who=speakerName(m.speaker,store.name);
    updateSession(s=>({...s,notes:(s.notes.trim()?s.notes.replace(/\s*$/,'\n\n'):'')+`> ${m.text.replace(/\s+/g,' ')} — ${who}\n`}));
    notify(tr('메모에 인용했어요.','Quoted in your notes.'));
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
    onAdd:text=>{addIdea(text,sessionId);notify(tr('아이디어를 추가했어요.','Idea added.'));},
    onPick:id=>changeIdea(id,i=>({...i,picked:!i.picked})),
    onEdit:(id,text)=>changeIdea(id,i=>({...i,text,title:ideaTitle(text)})),
    onDelete:id=>{setStore(old=>({...old,ideas:old.ideas.filter(i=>i.id!==id)}));notify(tr('아이디어를 삭제했어요.','Idea deleted.'));},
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
    const snapshot=await request<Snapshot>('/api/sessions',{topic:title,mode:available.default_mode,agent_ids:ids.map(id=>SERVER_AGENT[id]),theme:'mint',replace_active:true,drift:spread,speed,language:lang,user_name:(store.name==='나'?tr('나','Me'):store.name).trim().slice(0,24)});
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
        ()=>notify(tr('대화 기록에 다시 연결하고 있어요.','Reconnecting to the chat history.')));
      if(next===undefined)setTopic('');
    }catch(error){
      // Nothing reached the server (or it refused): back to the topic box with the text kept.
      setStore(old=>{const s=old.sessions.find(x=>x.id===localId);return s?.engine&&!s.engine.waitingForStart?old:dropSessions(old,[localId]);});
      if(next!==undefined)setTopic(next);
      location.hash='topic';notify(errorText(error));
    }
    finally{pending.current=false;setBusy(false);}
  }
  /** Pick an ended table up again (same lines, same friends). False when the server no longer has it. */
  async function reopenTable(id:string){
    try{
      const snapshot=await request<Snapshot>(`/api/sessions/${id}/reopen`,{});
      onEngineEvent({type:'snapshot',seq:snapshot.seq,session_id:snapshot.id,data:snapshot});
      updateSession(s=>({...s,settled:false}));
      setReopened(n=>n+1);
      return true;
    }catch(error){
      if(error instanceof EngineError&&error.code==='session_not_found')return false;
      throw error;
    }
  }
  async function continueEnded(){
    if(pending.current||!session.engine)return;
    pending.current=true;setBusy(true);
    try{if(!await reopenTable(session.engine.id))notify(tr('이 대화는 더 이어갈 수 없어요. 메시지를 보내면 같은 주제로 새 테이블을 열어요.','This chat can no longer go on. Send a message to open a new table on the same topic.'));}
    catch(error){notify(errorText(error));}
    finally{pending.current=false;setBusy(false);}
  }
  async function send(text:string){
    if(pending.current||session.launching)return false;
    pending.current=true;setBusy(true);
    try{
      let current=session;
      // An ended table goes on where it stopped; only one the server no longer has opens a new table.
      if(current.engine&&['archived','ended'].includes(current.engine.status)&&await reopenTable(current.engine.id)){}
      else if(!current.engine||['archived','ended'].includes(current.engine.status)){current=await createTable(session.topic,session.project,session.agents,session.theme,session.drift);if(session.engine)notify(tr('지난 대화는 기록에 두고, 같은 주제로 새 테이블을 열었어요.','The last chat stays in history; a new table opened on the same topic.'));}
      await sendUserMessage(current.engine!.id,text,
        snapshot=>onEngineEvent({type:'snapshot',seq:snapshot.seq,session_id:snapshot.id,data:snapshot}),
        ()=>notify(tr('메시지는 전달됐어요. 대화 기록을 다시 연결하고 있어요.','Message sent. Reconnecting to the chat history.')));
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
      setModal(null);notify(tr('주제를 수정했어요.','Topic updated.'));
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
      setManage(null);notify(tr('대화 이름을 바꿨어요.','Chat renamed.'));
    }catch(error){notify(errorText(error));}
    finally{pending.current=false;setBusy(false);}
  }
  function moveSession(id:string,project:string){
    const name=store.projects.find(p=>p.id===project)?.name;
    if(project&&!name)return;
    setStore(old=>({...old,sessions:old.sessions.map(s=>s.id===id?{...s,project}:s)}));
    setManage(null);notify(name?tr(`‘${name}’ 프로젝트로 옮겼어요.`,`Moved to ‘${name}’.`):tr('채팅 목록으로 뺐어요.','Moved to the chat list.'));
  }
  function submitManage(){
    if(!manage)return;
    const {kind,id}=manage,draft=manageDraft.trim();
    if(kind==='renameProject'){
      if(!draft)return;
      setStore(old=>({...old,projects:old.projects.map(p=>p.id===id?{...p,name:draft}:p)}));
      setManage(null);notify(tr('프로젝트 이름을 바꿨어요.','Project renamed.'));
    }else if(kind==='renameSession')void renameSession(id,draft);
    else if(kind==='moveSession')moveSession(id,draft);
    else if(kind==='deleteSession'){
      const target=store.sessions.find(s=>s.id===id);
      if(target)void removeSessions([target],(old,done)=>dropSessions(old,done),tr('대화를 삭제했어요.','Chat deleted.'));
    }else if(kind==='deleteProject'){
      const moved=store.sessions.some(s=>s.project===id&&!isBlank(s));
      setStore(old=>dropProject(old,id));
      setManage(null);notify(moved?tr('프로젝트를 삭제했어요. 안의 대화는 채팅 목록으로 옮겼어요.','Project deleted. Its chats moved to the chat list.'):tr('프로젝트를 삭제했어요.','Project deleted.'));
    }
  }
  const thinking=session.engine?.agents.filter(a=>a.typing||a.state==='THINKING').map(a=>agents.find(v=>v.id===a.id)?.name).join(', ');
  const statusText=connection==='connecting'?tr('연결 중','Connecting'):session.engine?.status==='archived'?tr('보관됨','Archived'):session.engine?.status==='ended'?tr('종료됨','Ended'):paused?tr('일시정지','Paused'):session.engine?.waitingForStart?tr('준비됨','Ready'):thinking?tr(`${thinking} 입력 중`,`${thinking} is typing`):session.engine?.awaitingUser?tr('내 차례예요','Your turn'):tr('대화 중','Chatting');
  const closed=!!session.engine&&['archived','ended'].includes(session.engine.status);
  const statusKind=connection==='connecting'?'connecting':closed?'closed':paused?'paused':thinking?'thinking':session.engine?.awaitingUser?'waiting':'live';
  const sessionIdeas = store.ideas.filter((i) => i.sessionId === session.id);
  return (
    <div className={motionOff ? "app reduce-motion" : "app"}>
      <a className="skip-link" href="#main">
        {tr('본문으로 이동','Skip to content')}
      </a>
      <Header route={route} onNewBrainstorm={()=>void newBrainstorm()} name={store.name} developer={developer} sidebarOpen={sidebarOpen} onToggleSidebar={()=>setSidebarOpen(open=>!open)} onFriends={()=>setFriends({})} credits={credits} account={account} onSignIn={()=>void openSignIn()} />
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
                  {session.goal && session.goal !== session.topic ? <p className="goal-line" title={tr('세 친구가 함께 보는 목표예요. 말을 걸면 목표가 바뀔 수 있어요.','The goal the three friends keep in view. It can change when you speak.')}><span>{tr('목표','Goal')}</span>{session.goal}</p> : null}
                </div>
                <Button
                  className="button ghost"
                  onClick={() => {setTopicDraft(session.topic); setModal('topic');}}
                  aria-label={tr('주제 수정','Edit topic')}
                  title={tr('주제 수정','Edit topic')}
                >
                  <PencilLine size={18}/>
                </Button>
              </section>
              <div className="scene-toolbar">
                <div className="row">
                  <span className="live-label" data-state={statusKind} title={statusText} role="status">
                    <span className="status-dot" aria-hidden="true" />
                    <span className="live-text">{statusText}</span>
                  </span>
                  {session.engine&&['running','paused'].includes(session.engine.status)&&<div className="table-controls" role="group" aria-label={tr('대화 조절','Chat controls')}>
                    <Button variant="ghost" className={`table-control ${paused||session.engine.awaitingUser?'is-resume':''}`} aria-pressed={paused} disabled={busy}
                      title={paused||session.engine.awaitingUser?tr('대화 이어가기','Continue the chat'):tr('대화 잠깐 멈추기','Pause the chat')}
                      onClick={() => void control(paused?'resume':session.engine?.awaitingUser?'continue':'pause')}>
                      {paused||session.engine.awaitingUser?<><Play size={13}/>{tr('이어가기','Continue')}</>:<><Pause size={13}/>{tr('멈추기','Pause')}</>}
                    </Button>
                    <Button variant="ghost" className="table-control" disabled={busy} onClick={()=>void control('end')} title={tr('대화 마치기','End the chat')}><Square size={12}/>{tr('마치기','End')}</Button>
                  </div>}
                  {session.engine&&['running','paused'].includes(session.engine.status)&&<div className="speed-picker" role="radiogroup" aria-label={tr('대화 속도','Chat speed')} title={tr('친구들이 말을 주고받는 속도예요. 내 말에는 언제나 바로 답해요.','How fast the friends pass lines. They always answer you right away.')}>
                    <Gauge size={14} aria-hidden="true"/>
                    {SPEEDS.map(s=><button type="button" role="radio" key={s.id} aria-checked={speed===s.id} title={s.hint} onClick={()=>void changeSpeed(s.id)}>{s.name}</button>)}
                  </div>}
                  <ProjectPicker projects={store.projects} value={store.projects.some(p=>p.id===session.project)?session.project:''} label={tr('이 대화의 프로젝트','Project for this chat')}
                    onChange={id=>{if(id!==session.project)moveSession(session.id,id);}} onNewProject={()=>{setNewProjectFor('session');setModal('project');}} />
                </div>
                <a
                  href="#themes"
                  aria-label={tr('테마','Theme')}
                  title={tr('테마','Theme')}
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
              {!closed&&session.engine?.status==='running'&&session.engine.awaitingUser&&session.engine.concluded&&
                <Concluded session={session} busy={busy} motionOff={motionOff} onLength={lengthVote=>updateSession(s=>({...s,lengthVote}))} onContinue={()=>void control('continue')} onFinish={()=>{updateSession(s=>({...s,settled:true}));void control('end');}} />}
              {closed&&LOCAL_PREVIEW&&<WrapUp session={session} ideas={sessionIdeas} notify={notify} motionOff={motionOff}
                onOutcome={outcome=>updateSession(s=>({...s,outcome,outcomePending:false}))}
                onNote={notes=>updateSession(s=>({...s,notes}))}
                onMap={()=>{setTab('Map');document.getElementById('right-panel')?.scrollIntoView({block:'nearest',behavior:motionOff?'auto':'smooth'});}}
                onJump={id=>{setTab('Flow');setJump({id,nonce:Date.now()});}} />}
              {closed&&(session.outcomePending||session.outcome)&&session.messages.some(m=>m.speaker!=='user'&&m.text.trim())&&
                <Concluded session={session} motionOff={motionOff} final busy={busy} settled={!!session.settled} onLength={lengthVote=>updateSession(s=>({...s,lengthVote}))}
                  onContinue={()=>void continueEnded()} onFinish={()=>updateSession(s=>({...s,settled:true}))} />}
              {closed&&<EndFeedback session={session} />}
              {closed&&NEXT_TOPICS&&<NextTopics session={session} busy={busy} onStart={title=>void start(title)}
                onMap={()=>{setTab('Map');document.getElementById('right-panel')?.scrollIntoView({block:'nearest',behavior:motionOff?'auto':'smooth'});}} />}
              <MessageComposer onSend={send} disabled={busy||!!session.launching}
                onTyping={session.engine?.status==='running'&&!session.engine.waitingForStart&&connection==='connected'?sendTyping:undefined}
                placeholder={closed?tr('메시지를 보내면 이 대화를 이어가요','Send a message to go on with this chat'):undefined} />
            </>
          ) : (
            <>
              {!showTopic&&<a className="back-link" href="#brainstorm" aria-label={tr('테이블로 돌아가기','Back to the table')} title={tr('테이블로 돌아가기','Back to the table')}>
                <ArrowLeft size={16} />
              </a>}
              {showTopic && (
                <TopicPage
                  projectSlot={<ProjectPicker projects={store.projects} value={store.projects.some(p=>p.id===store.project)?store.project:''} label={tr('저장할 프로젝트','Save to project')}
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
                  credits={credits}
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
              {route === "dev" && (developer ? <DevPage /> : account && (
                <div className="page"><p>{tr("이 페이지는 운영자만 볼 수 있어요.","Only the operator can open this page.")}</p></div>
              ))}
              {route === "profile" && (
                <ProfilePage
                  store={store}
                  onSave={(name) => {
                    setStore((old) => ({ ...old, name }));
                    notify(tr('프로필을 저장했어요.','Profile saved.'));
                  }}
                  onMotion={(reduceMotion) =>
                    setStore((old) => ({ ...old, reduceMotion }))
                  }
                  onNotice={() => setNotice('again')}
                  onPatchNotes={() => setPatch(true)}
                  credits={credits}
                  onCredits={setCredits}
                  notify={notify}
                  account={account}
                  onSignIn={() => void openSignIn()}
                  onAccount={accountChanged}
                />
              )}
            </>
          )}
        </main>
        {hasTable && (
          <RightPanel
            tab={tab==='Dev'&&!developer?'Flow':tab}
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
            devEvents={developer?(devLog[session.engine?.id||'']||[]):undefined}
          />
        )}
      </div>
      {storageError && (
        <div className="storage-warning" role="alert">
          {tr('브라우저 저장 공간을 사용할 수 없어 변경 내용이 이번 화면에만 유지됩니다.','Browser storage is unavailable, so changes last only on this screen.')}
        </div>
      )}
      {friends && (
        <FriendsOverlay initial={friends.initial} onClose={()=>setFriends(null)}
          {...(!hasTable&&showTopic?{selected,onSelected:setSelected}:{})} />
      )}
      {notice==='first'&&<NoticeDialog onAgree={()=>{rememberNotice();if(!patch)rememberPatch();setNotice(null);}}/>}
      {patch&&notice===null&&<PatchNotesDialog onClose={()=>{rememberPatch();setPatch(false);}}/>}
      {welcome&&notice===null&&!patch&&!signIn&&credits?.welcome&&<WelcomeDialog offer={credits.welcome} onCredits={setCredits} notify={notify} onClose={()=>{rememberWelcome();setWelcome(false);}}/>}
      {notice==='again'&&<NoticeDialog onClose={()=>setNotice(null)}/>}
      {signIn&&account&&notice===null&&<SignInDialog account={account} onClose={()=>setSignIn(false)} notify={notify}/>}
      {newBuild && (
        <div className="update-bar" role="status">
          <span>{tr('새 버전이 나왔어요. 새로고침하면 바뀐 점을 보여 드려요','A new version is out. Refresh to see what changed')}</span>
          <button type="button" onClick={() => location.reload()}>{tr('새로고침','Refresh')}</button>
        </div>
      )}
      {toast && (
        <div className="toast" role="status">
          <Check size={17} />
          {toast}
        </div>
      )}
      {modal === 'topic' && <Modal title={tr('주제 수정','Edit topic')} onClose={()=>setModal(null)}>
        <form onSubmit={e=>{e.preventDefault();void editTopic();}}>
          <label htmlFor="topic-edit">{tr('함께 나눌 주제','Topic to talk about')}</label>
          <input id="topic-edit" autoFocus required maxLength={500} value={topicDraft} onChange={e=>setTopicDraft(e.target.value)} />
          <Button variant="primary">{tr('수정 내용 저장','Save changes')}</Button>
        </form>
      </Modal>}
      {manage && (()=>{
        const project=store.projects.find(p=>p.id===manage.id),target=store.sessions.find(s=>s.id===manage.id);
        const close=()=>setManage(null);
        const submit=(e:React.FormEvent)=>{e.preventDefault();submitManage();};
        if(manage.kind==='renameProject'||manage.kind==='renameSession'){
          const isProject=manage.kind==='renameProject';
          return <Modal title={isProject?tr('프로젝트 이름 바꾸기','Rename project'):tr('대화 이름 바꾸기','Rename chat')} onClose={close}>
            <form onSubmit={submit}>
              <label htmlFor="manage-name">{isProject?tr('프로젝트 이름','Project name'):tr('대화 이름','Chat name')}</label>
              <input id="manage-name" autoFocus required maxLength={isProject?40:120} value={manageDraft} onChange={e=>setManageDraft(e.target.value)} />
              <Button variant="primary" disabled={busy}>{tr('저장','Save')}</Button>
            </form>
          </Modal>;
        }
        if(manage.kind==='moveSession')return <Modal title={target?.project?tr('프로젝트 옮기기','Move project'):tr('프로젝트에 넣기','Add to project')} onClose={close}>
          <p className="modal-lead">{tr('','Choose where to put ')}<strong>{target?.topic}</strong>{tr(' 대화를 둘 곳을 고르세요.','.')}</p>
          <div className="move-list" role="list">
            {target?.project&&<button type="button" role="listitem" className="move-option" onClick={()=>moveSession(manage.id,'')}>
              <MessageCircle size={17} /><span>{tr('프로젝트에서 빼기 (채팅 목록)','Remove from project (chat list)')}</span><ChevronRight size={15} />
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
          return <Modal title={tr('프로젝트 삭제','Delete project')} onClose={close}>
            <form onSubmit={submit} className="confirm-form">
              <p>{tr('','Delete the project ')}<strong>{project?.name}</strong>{tr(' 프로젝트를 삭제할까요?','?')}</p>
              <p className="confirm-note">{inside?tr(`안의 대화 ${inside}개는 지우지 않고 채팅 목록으로 옮겨요.`,`Its ${inside} chat(s) will not be deleted; they move to the chat list.`):tr('비어 있는 프로젝트예요.','This project is empty.')}</p>
              <div className="confirm-actions">
                <Button type="button" variant="ghost" onClick={close}>{tr('취소','Cancel')}</Button>
                <Button variant="primary" className="danger" autoFocus>{tr('삭제','Delete')}</Button>
              </div>
            </form>
          </Modal>;
        }
        const sessionsInside=target?[target]:[];
        const ideaCount=store.ideas.filter(i=>sessionsInside.some(s=>s.id===i.sessionId)).length;
        return <Modal title={tr('대화 삭제','Delete chat')} onClose={close}>
          <form onSubmit={submit} className="confirm-form">
            <p>
              {tr('','Delete the chat ')}<strong>{target?.topic}</strong>{tr(' 대화를 삭제할까요?','?')}
              {ideaCount>0&&<>{tr(` 여기서 담은 아이디어 ${ideaCount}개도 함께 지워져요.`,` The ${ideaCount} idea(s) saved from it will be deleted too.`)}</>}
            </p>
            <p className="confirm-note">{tr('기록 파일은 지우지 않고 이 PC의 data/trash 폴더에 보관해요.','The record file is not erased; it is kept in data/trash on this PC.')}</p>
            <div className="confirm-actions">
              <Button type="button" variant="ghost" onClick={close}>{tr('취소','Cancel')}</Button>
              <Button variant="primary" className="danger" disabled={busy} autoFocus>{tr('삭제','Delete')}</Button>
            </div>
          </form>
        </Modal>;
      })()}
      {modal === "project" && (
        <Modal title={tr('새 프로젝트 만들기','New project')} onClose={() => setModal(null)}>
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
              notify(target ? tr(`‘${name}’ 프로젝트를 만들고 이 대화를 넣었어요.`,`Created ‘${name}’ and added this chat.`) : tr('새 프로젝트를 만들었어요.','New project created.'));
            }}
          >
            <label htmlFor="project-name">{tr('프로젝트 이름','Project name')}</label>
            <input
              id="project-name"
              required
              autoFocus
              maxLength={40}
              value={projectName}
              onChange={(e) => setProjectName(e.target.value)}
              placeholder={tr('예: 다음 여행의 작은 발견','e.g. Small finds for my next trip')}
            />
            <Button variant="primary">{tr('프로젝트 만들기','Create project')}</Button>
          </form>
        </Modal>
      )}
    </div>
  );
}
const LOGIN_TOAST='bstom.loginToast';
let startToast='';
/** Back from Google: move to the account's storage before anything of the guest's is drawn or saved. */
async function boot(){
  const result=loginResult();
  if(result==='kept'||result==='ok'){
    try{
      if(switchSpace(await fetchAccount(),result==='kept')){
        try{sessionStorage.setItem(LOGIN_TOAST,result);}catch{}
        location.reload();
        return;
      }
    }catch{ /* offline: the page asks again once it runs */ }
  }
  try{startToast=loginMessage(result||sessionStorage.getItem(LOGIN_TOAST)||'');sessionStorage.removeItem(LOGIN_TOAST);}catch{}
  createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
      <App />
    </React.StrictMode>,
  );
}
void boot();

