import {
  BookOpen,
  Lightbulb,
  MessageCircle,
  Plus,
  Folder,
  ChevronRight,
  ChevronDown,
  PanelLeftClose,
  PanelLeftOpen,
  Menu,
  X,
  Palette,
  UserRound,
  Bookmark,
  ArrowUpRight,
  SquarePen,
  FolderPlus,
  StickyNote,
  Quote,
  Star,
  UsersRound,
} from "lucide-react";
import { FriendAvatar } from "./FriendAvatar";
import { IdeaItem, IdeaQuickAdd, NotesTab, sortIdeas, type IdeaActions } from "./IdeaKit";
import {
  asset,
  agents,
  type Store,
  type Session,
  type Message,
  type Idea,
  type AgentId,
} from "../data/model";
import { Button, Tabs } from "./ui";
import { useEffect, useState } from "react";
function remembered(key:string,fallback:boolean){try{const v=localStorage.getItem(key);return v===null?fallback:v==="1";}catch{return fallback;}}
export function useRemembered(key:string,fallback:boolean){
  const [value,setValue]=useState(()=>remembered(key,fallback));
  useEffect(()=>{try{localStorage.setItem(key,value?"1":"0");}catch{}},[key,value]);
  return [value,setValue] as const;
}
import { BrandMark } from './BrandMark';
export function Header({
  route,
  onNewBrainstorm,
  name,
  sidebarOpen,
  onToggleSidebar,
  onFriends,
}: {
  route: string;
  onNewBrainstorm: () => void;
  name: string;
  sidebarOpen: boolean;
  onToggleSidebar: () => void;
  onFriends: () => void;
}) {
  const label = sidebarOpen ? "사이드바 닫기" : "사이드바 열기";
  return (
    <header className="header">
      <div className="brand-side">
        <Button className="sidebar-toggle" variant="ghost" aria-label={label} title={label} aria-expanded={sidebarOpen} aria-controls="app-sidebar" onClick={onToggleSidebar}>
          {sidebarOpen ? <PanelLeftClose size={20}/> : <PanelLeftOpen size={20}/>}
        </Button>
        <a href="#topic" className="brand" aria-label="BSTOM 홈">
          <BrandMark />
        </a>
      </div>
      <nav aria-label="주 메뉴">
        {[
          {id:"brainstorm",label:"브레인스토밍",icon:MessageCircle},
          {id:"ideas",label:"아이디어 보관함",icon:Lightbulb},
          {id:"history",label:"기록",icon:BookOpen},
        ].map(({id,label,icon:Icon}) => (
          <a key={id} aria-label={label} title={label} aria-current={route === id ? 'page' : undefined} className={route === id ? "active" : ""} href={`#${id}`}>
            <Icon size={20}/>
          </a>
        ))}
        <button type="button" className="nav-button" aria-label="친구 소개" title="친구 소개" onClick={onFriends}><UsersRound size={20}/></button>
      </nav>
      <div className="header-right">
        <Button className="mobile-new" variant="ghost" aria-label="새 브레인스토밍" title="새 브레인스토밍" onClick={onNewBrainstorm}><SquarePen size={21}/></Button>
        <a className="avatar" href="#profile" aria-label="프로필">
          <img src={asset("characters/user-front.png")} alt={name} />
        </a>
      </div>
    </header>
  );
}
export function Sidebar({
  store,
  onNewBrainstorm,
  onProject,
  onNewProject,
  onSession,
}: {
  store: Store;
  onNewBrainstorm: () => void;
  onProject: (id: string) => void;
  onNewProject: () => void;
  onSession: (id: string) => void;
}) {
  const sessions = store.sessions.filter((s) => s.project === store.project);
  const visibleSessions = sessions.slice(0,5);
  const recent = store.sessions.filter(s => !visibleSessions.some(v => v.id === s.id)).slice(0,3);
  const [projectsOpen, setProjectsOpen] = useRemembered("bstom.projectsOpen", true);
  return (
    <>
      <aside id="app-sidebar" className="sidebar" aria-label="프로젝트와 기록">
        <div className="mobile-project-picker">
          <select value={store.project} onChange={event=>onProject(event.target.value)} aria-label="프로젝트">
            {store.projects.map(project=><option key={project.id} value={project.id}>{project.name}</option>)}
          </select>
          <Button variant="ghost" aria-label="새 프로젝트" title="새 프로젝트" onClick={onNewProject}><FolderPlus size={19}/></Button>
        </div>
        <button
          className="button primary new-session"
          type="button"
          onClick={onNewBrainstorm}
        >
          <Plus size={18} />새 브레인스토밍
        </button>
        <div className="sidebar-label row between">
          <h2>
            <button type="button" className="section-toggle" aria-expanded={projectsOpen} aria-controls="project-list" onClick={() => setProjectsOpen(open => !open)}>
              프로젝트
              <ChevronDown size={15} className={projectsOpen ? "" : "is-collapsed"} />
            </button>
          </h2>
          <Button
            variant="ghost"
            aria-label="새 프로젝트"
            onClick={onNewProject}
          >
            <Plus size={17} />
          </Button>
        </div>
        <div id="project-list" className="project-list" hidden={!projectsOpen}>
          {store.projects.map((p, i) => (
            <button
              key={p.id}
              className={p.id === store.project ? "selected" : ""}
              aria-pressed={p.id === store.project}
              onClick={() => onProject(p.id)}
            >
              <Folder size={18} className={`color-${i % 3}`} />
              <span>{p.name}</span>
              <ChevronRight size={14} />
            </button>
          ))}
        </div>
        <div className="sidebar-label quiet">
          <h2 className="sr-only">이 프로젝트의 테이블</h2>
        </div>
        <div className="session-list">
          {sessions.length ? (
            visibleSessions.map((s) => (
              <button
                key={s.id}
                className={store.active === s.id ? "current" : ""}
                aria-current={store.active === s.id ? 'page' : undefined}
                onClick={() => {
                  onSession(s.id);
                }}
              >
                <MessageCircle size={16} />
                <span title={s.topic}>{s.topic}</span>
              </button>
            ))
          ) : (
            null
          )}
        </div>
        {recent.length > 0 && <div className="sidebar-label quiet">
          <h2 className="sr-only">최근 브레인스토밍</h2>
        </div>}
        <div className="session-list">
          {recent.map((s) => (
            <button
              key={s.id}
              onClick={() => {
                onSession(s.id);
              }}
            >
              <BookOpen size={16} />
              <span title={s.topic}>{s.topic}</span>
            </button>
          ))}
        </div>
        <a className="all-history" href="#history" aria-label="모든 기록" title="모든 기록">
          <BookOpen size={17} />
        </a>
      </aside>
    </>
  );
}
export function RightPanel({
  tab,
  onTab,
  session,
  ideas,
  name,
  onSave,
  onQuote,
  onNote,
  ideaActions,
  notify,
  activeMessageId,
  jump,
  onFriend,
}: {
  tab: string;
  onTab: (v: string) => void;
  session: Session;
  ideas: Idea[];
  name: string;
  onSave: (m: Message) => void;
  onQuote: (m: Message) => void;
  onNote: (v: string) => void;
  ideaActions: IdeaActions;
  notify: (v: string) => void;
  activeMessageId?: string;
  jump?: { id: string; nonce: number };
  onFriend?: (id: AgentId) => void;
}) {
  useEffect(() => {
    if (!jump || tab !== "Flow") return;
    const frame = requestAnimationFrame(() => {
      const el = document.querySelector<HTMLElement>(`[data-message-id="${CSS.escape(jump.id)}"]`);
      if (!el) { notify("원래 메시지를 찾지 못했어요."); return; }
      el.scrollIntoView({ block: "center", behavior: "smooth" });
      el.classList.remove("is-flash"); void el.offsetWidth; el.classList.add("is-flash");
    });
    return () => cancelAnimationFrame(frame);
  }, [jump?.nonce, tab]);
  const savedIds = new Set(ideas.map((i) => i.messageId).filter(Boolean));
  const savedTexts = new Set(ideas.map((i) => i.text));
  const pickedCount = ideas.filter((i) => i.picked).length;
  return (
    <aside id="right-panel" className="right-panel open" aria-label="대화와 아이디어">
      <div className="right-inner">
        <div className="panel-heading">
          <Tabs
            items={["Flow", "Ideas", "Notes"]}
            value={tab}
            onChange={onTab}
            labels={{ Flow: "대화", Ideas: `아이디어 ${ideas.length || ""}`.trim(), Notes: "메모" }}
            icons={{
              Flow: <MessageCircle size={19} />,
              Ideas: <span className="tab-icon-count"><Lightbulb size={19} />{ideas.length > 0 && <b aria-hidden="true">{ideas.length}</b>}</span>,
              Notes: <StickyNote size={19} />,
            }}
          />
        </div>
        <section className="panel-content" role="tabpanel" aria-labelledby={`tab-${tab}`}>
          {tab === "Flow" &&
            session.messages.filter((m) => m.text.trim()).map((m) => {
              const saved = savedIds.has(m.id) || savedTexts.has(m.text);
              return (
                <article className={`flow-message ${m.speaker} ${m.id === activeMessageId ? "is-speaking" : ""}`} key={m.id} data-message-id={m.id}>
                  {m.speaker === "user" ? <FriendAvatar id="user" className="flow-avatar" /> : (
                    <button type="button" className="flow-avatar-button" onClick={() => onFriend?.(m.speaker as AgentId)} aria-label={`${agents.find((a) => a.id === m.speaker)?.name} 소개`} title="소개">
                      <FriendAvatar id={m.speaker} className="flow-avatar" />
                    </button>
                  )}
                  <div>
                    <div className="row between">
                      <strong>{m.speaker === "user" ? name : agents.find((a) => a.id === m.speaker)?.name}</strong>
                      <time>{m.time}</time>
                    </div>
                    <p>{m.text}</p>
                    <div className="message-actions">
                      <button className="save-message" aria-label={saved ? "아이디어에 담김" : "아이디어로 담기"} title={saved ? "담김" : "아이디어로 담기"} aria-pressed={saved} onClick={() => onSave(m)}>
                        <Lightbulb size={15} />
                      </button>
                      <button className="save-message" aria-label="메모에 인용" title="메모에 인용" onClick={() => onQuote(m)}>
                        <Quote size={15} />
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
          {tab === "Ideas" && (
            <>
              <IdeaQuickAdd id="panel-idea-add" onAdd={ideaActions.onAdd} />
              {pickedCount > 0 && <p className="idea-count" aria-live="polite"><Star size={13} /> {pickedCount}</p>}
              {ideas.length ? (
                sortIdeas(ideas).map((i) => <IdeaItem key={i.id} idea={i} me={name} actions={ideaActions} />)
              ) : (
                <div className="empty-small"><Lightbulb size={32} /></div>
              )}
              <a className="text-link" href="#ideas" aria-label="아이디어 보관함" title="아이디어 보관함"><BookOpen size={19} /></a>
            </>
          )}
          {tab === "Notes" && <NotesTab session={session} ideas={ideas} me={name} onNote={onNote} notify={notify} />}
        </section>
      </div>
    </aside>
  );
}
