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
  Network,
  Check,
  MoreHorizontal,
  PencilLine,
  Trash2,
  FolderInput,
  SquareTerminal,
} from "lucide-react";
import { FriendAvatar } from "./FriendAvatar";
import { IdeaMap } from "./IdeaMap";
import { startSteps } from "./Progress";
import { IdeaItem, IdeaQuickAdd, NotesTab, sortIdeas, type IdeaActions } from "./IdeaKit";
import {
  asset,
  agents,
  type Store,
  type Session,
  type Message,
  type Idea,
  type AgentId,
  isFriend,
  isBlank,
  speakerName,
  themes,
  themeOf,
} from "../data/model";
import { Button, Tabs } from "./ui";
import { useEffect, useRef, useState, type DragEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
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
  developer = false,
}: {
  route: string;
  onNewBrainstorm: () => void;
  name: string;
  developer?: boolean;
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
          ...(developer ? [{id:"dev",label:"개발자 모드",icon:SquareTerminal}] : []),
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
export type MenuItem = { label: string; icon: ReactNode; onSelect: () => void; danger?: boolean; checked?: boolean; divider?: boolean };
/** A small "more" menu for one row. The list is drawn on document.body above everything (solid, never
 *  covered by later rows or clipped by the scrolling sidebar) and closes on outside click, Escape, scroll or a choice. */
export function RowMenu({ label, items, trigger, className = "", align = "right" }: { label: string; items: MenuItem[]; trigger?: ReactNode; className?: string; align?: "left" | "right" }) {
  const [place, setPlace] = useState<{ top: number; left: number; up: boolean } | null>(null);
  const button = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const open = !!place;
  const toggle = () => {
    if (open) { setPlace(null); return; }
    const box = button.current!.getBoundingClientRect();
    const up = box.bottom + 8 + items.length * 40 + 16 > window.innerHeight;
    const left = align === "left" ? box.left : box.right - 224;
    setPlace({ top: up ? box.top - 4 : box.bottom + 4, left: Math.max(8, Math.min(left, window.innerWidth - 232)), up });
  };
  useEffect(() => {
    if (!open) return;
    const away = (event: MouseEvent) => {
      const target = event.target as Node;
      if (!list.current?.contains(target) && !button.current?.contains(target)) setPlace(null);
    };
    const key = (event: KeyboardEvent) => { if (event.key === "Escape") { setPlace(null); button.current?.focus(); } };
    const close = () => setPlace(null);
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", key);
    window.addEventListener("resize", close);
    window.addEventListener("scroll", close, true);
    list.current?.querySelector<HTMLElement>("button")?.focus();
    return () => {
      document.removeEventListener("mousedown", away); document.removeEventListener("keydown", key);
      window.removeEventListener("resize", close); window.removeEventListener("scroll", close, true);
    };
  }, [open]);
  return (
    <div className={`${trigger ? "picker" : "row-menu"} ${className} ${open ? "is-open" : ""}`}>
      <button ref={button} type="button" className={trigger ? "picker-button" : "row-menu-button"} aria-label={label} title={label} aria-haspopup="menu" aria-expanded={open} onClick={toggle}>
        {trigger || <MoreHorizontal size={16} />}
      </button>
      {place && createPortal(
        <div ref={list} className={`row-menu-list ${place.up ? "is-up" : ""}`} role="menu" aria-label={label}
          style={{ top: place.top, left: place.left }}>
          {items.map(item => (
            <button key={item.label} type="button" role={item.checked === undefined ? "menuitem" : "menuitemradio"} aria-checked={item.checked}
              className={`${item.danger ? "danger" : ""} ${item.divider ? "divided" : ""}`} onClick={() => { setPlace(null); item.onSelect(); }}>
              {item.icon}<span>{item.label}</span>{item.checked && <Check size={15} className="menu-check" />}
            </button>
          ))}
        </div>, document.body)}
    </div>
  );
}
/** Where a table lives: no project (the chat list) or one folder. Used in the start box and the table's title bar. */
export function ProjectPicker({ projects, value, onChange, onNewProject, label = "프로젝트 선택" }: {
  projects: { id: string; name: string }[]; value: string; onChange: (id: string) => void; onNewProject?: () => void; label?: string;
}) {
  const current = projects.find(p => p.id === value);
  return <RowMenu label={label} align="left" className={current ? "has-project" : ""}
    trigger={<>{current ? <Folder size={14} /> : <MessageCircle size={14} />}<span>{current ? current.name : "프로젝트 없음"}</span><ChevronDown size={13} /></>}
    items={[
      { label: "프로젝트 없음", icon: <MessageCircle size={15} />, checked: !current, onSelect: () => onChange("") },
      ...projects.map((p, i) => ({ label: p.name, icon: <Folder size={15} className={`color-${i % 3}`} />, checked: p.id === value, onSelect: () => onChange(p.id) })),
      ...(onNewProject ? [{ label: "새 프로젝트 만들기", icon: <FolderPlus size={15} />, divider: true, onSelect: onNewProject }] : []),
    ]} />;
}
/** The space a new table opens in, chosen right on the start screen. */
export function ThemePicker({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const current = themeOf(value);
  return <RowMenu label="테마" align="left" className="theme-picker"
    trigger={<><img className="theme-thumb" src={asset(`themes/${current.id}.webp`)} alt="" /><span>{current.name}</span><ChevronDown size={13} /></>}
    items={themes.map(t => ({ label: t.name, icon: <img className="theme-thumb" src={asset(`themes/${t.id}.webp`)} alt="" />, checked: t.id === current.id, onSelect: () => onChange(t.id) }))} />;
}
const DRAG_TYPE = "application/x-bstom-session";
function useOpenFolders() {
  const [open, setOpen] = useState<string[]>(() => {
    try { const v = JSON.parse(localStorage.getItem("bstom.openFolders") || "null"); if (Array.isArray(v)) return v.filter((x): x is string => typeof x === "string"); } catch {}
    return [];
  });
  useEffect(() => { try { localStorage.setItem("bstom.openFolders", JSON.stringify(open)); } catch {} }, [open]);
  const toggle = (id: string) => setOpen(list => list.includes(id) ? list.filter(x => x !== id) : [...list, id]);
  return [open, toggle] as const;
}
const FOLDER_PREVIEW = 6;
const CHAT_PREVIEW = 12;
export function Sidebar({
  store,
  onNewBrainstorm,
  onProject,
  onNewProject,
  onSession,
  onNewInProject,
  onRenameProject,
  onDeleteProject,
  onRenameSession,
  onMoveSession,
  onDeleteSession,
  onDropSession,
}: {
  store: Store;
  onNewBrainstorm: () => void;
  onProject: (id: string) => void;
  onNewProject: () => void;
  onSession: (id: string) => void;
  onNewInProject?: (id: string) => void;
  onRenameProject?: (id: string) => void;
  onDeleteProject?: (id: string) => void;
  onRenameSession?: (id: string) => void;
  onMoveSession?: (id: string) => void;
  onDeleteSession?: (id: string) => void;
  /** A chat dragged onto a folder ('' = back to the chat list). */
  onDropSession?: (sessionId: string, projectId: string) => void;
}) {
  const [dropTarget, setDropTarget] = useState<string | null>(null);
  const [dragging, setDragging] = useState<string | null>(null);
  /** Drop-zone props: highlight while a chat hovers, move it on drop. */
  const dropZone = (projectId: string) => onDropSession ? {
    onDragOver: (event: DragEvent) => {
      if (!event.dataTransfer.types.includes(DRAG_TYPE)) return;
      event.preventDefault(); event.dataTransfer.dropEffect = "move";
      if (dropTarget !== projectId) setDropTarget(projectId);
    },
    onDragLeave: (event: DragEvent) => {
      if (!(event.currentTarget as HTMLElement).contains(event.relatedTarget as Node)) setDropTarget(t => t === projectId ? null : t);
    },
    onDrop: (event: DragEvent) => {
      const id = event.dataTransfer.getData(DRAG_TYPE);
      setDropTarget(null); setDragging(null);
      if (!id) return;
      event.preventDefault();
      onDropSession(id, projectId);
    },
  } : {};
  const [projectsOpen, setProjectsOpen] = useRemembered("bstom.projectsOpen", true);
  const [chatsOpen, setChatsOpen] = useRemembered("bstom.chatsOpen", true);
  const [openFolders, toggleFolder] = useOpenFolders();
  const [expanded, setExpanded] = useState<string[]>([]);
  const listed = store.sessions.filter(s => !isBlank(s));
  const filed = (s: Session) => store.projects.some(p => p.id === s.project);
  const chats = listed.filter(s => !filed(s));
  const more = (key: string, total: number, limit: number) => total > limit &&
    <button type="button" className="tree-more" onClick={() => setExpanded(list => list.includes(key) ? list.filter(x => x !== key) : [...list, key])}>
      {expanded.includes(key) ? "접기" : `${total - limit}개 더 보기`}
    </button>;
  const row = (s: Session) => (
    <div key={s.id} className={`tree-row session-row ${store.active === s.id ? "current" : ""} ${dragging === s.id ? "is-dragging" : ""}`}
      draggable={!!onDropSession}
      onDragStart={event => { event.dataTransfer.setData(DRAG_TYPE, s.id); event.dataTransfer.effectAllowed = "move"; setDragging(s.id); }}
      onDragEnd={() => { setDragging(null); setDropTarget(null); }}>
      <button type="button" className="tree-main" aria-current={store.active === s.id ? "page" : undefined} onClick={() => onSession(s.id)}>
        <span title={s.topic}>{s.topic}</span>
      </button>
      {(onRenameSession || onDeleteSession) && <RowMenu label={`${s.topic} 대화 메뉴`} items={[
        ...(onRenameSession ? [{ label: "이름 바꾸기", icon: <PencilLine size={15} />, onSelect: () => onRenameSession(s.id) }] : []),
        ...(onMoveSession && store.projects.length > 0
          ? [{ label: filed(s) ? "프로젝트 옮기기·빼기" : "프로젝트에 넣기", icon: <FolderInput size={15} />, onSelect: () => onMoveSession(s.id) }] : []),
        ...(onDeleteSession ? [{ label: "대화 삭제", icon: <Trash2 size={15} />, danger: true, onSelect: () => onDeleteSession(s.id) }] : []),
      ]} />}
    </div>
  );
  return (
    <>
      <aside id="app-sidebar" className="sidebar" aria-label="프로젝트와 기록">
        <div className="mobile-project-picker">
          <select value={store.project} onChange={event=>onProject(event.target.value)} aria-label="새 브레인스토밍을 넣을 곳">
            <option value="">프로젝트 없이</option>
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
            title="새 프로젝트"
            onClick={onNewProject}
          >
            <Plus size={17} />
          </Button>
        </div>
        <div id="project-list" className={`project-tree ${dragging ? "is-dragging-chat" : ""}`} hidden={!projectsOpen}>
          {!store.projects.length && <button type="button" className="tree-more tree-hint" onClick={onNewProject}><FolderPlus size={15} />프로젝트 만들기</button>}
          {dragging && store.projects.length > 0 && <p className="drag-hint">넣을 프로젝트 위에 놓으세요</p>}
          {store.projects.map((p, i) => {
            const open = openFolders.includes(p.id);
            const inside = listed.filter(s => s.project === p.id);
            const shown = expanded.includes(p.id) ? inside : inside.slice(0, FOLDER_PREVIEW);
            return (
              <div className="tree-folder" key={p.id}>
                <div className={`tree-row folder-row ${dropTarget === p.id ? "is-drop" : ""}`} {...dropZone(p.id)}>
                  <button type="button" className="tree-main" aria-expanded={open} aria-controls={`folder-${p.id}`} onClick={() => toggleFolder(p.id)}>
                    <ChevronRight size={14} className={`tree-chevron ${open ? "is-open" : ""}`} />
                    <Folder size={17} className={`color-${i % 3}`} />
                    <span title={p.name}>{p.name}</span>
                    {inside.length > 0 && <small className="tree-count">{inside.length}</small>}
                  </button>
                  {(onRenameProject || onDeleteProject) && <RowMenu label={`${p.name} 프로젝트 메뉴`} items={[
                    ...(onNewInProject ? [{ label: "이 프로젝트에서 새 브레인스토밍", icon: <Plus size={15} />, onSelect: () => onNewInProject(p.id) }] : []),
                    ...(onRenameProject ? [{ label: "이름 바꾸기", icon: <PencilLine size={15} />, onSelect: () => onRenameProject(p.id) }] : []),
                    ...(onDeleteProject ? [{ label: "프로젝트 삭제", icon: <Trash2 size={15} />, danger: true, onSelect: () => onDeleteProject(p.id) }] : []),
                  ]} />}
                </div>
                {open && <div id={`folder-${p.id}`} className="tree-children">
                  {shown.map(row)}
                  {more(p.id, inside.length, FOLDER_PREVIEW)}
                  {!inside.length && <p className="tree-empty">아직 대화가 없어요</p>}
                </div>}
              </div>
            );
          })}
        </div>
        <div className={`sidebar-label row between chat-drop ${dropTarget === "" ? "is-drop" : ""}`} {...dropZone("")}>
          <h2>
            <button type="button" className="section-toggle" aria-expanded={chatsOpen} aria-controls="chat-list" onClick={() => setChatsOpen(open => !open)}>
              채팅
              <ChevronDown size={15} className={chatsOpen ? "" : "is-collapsed"} />
            </button>
          </h2>
        </div>
        <div id="chat-list" className={`project-tree chat-list ${dropTarget === "" ? "is-drop" : ""}`} hidden={!chatsOpen} {...dropZone("")}>
          {(expanded.includes("chats") ? chats : chats.slice(0, CHAT_PREVIEW)).map(row)}
          {more("chats", chats.length, CHAT_PREVIEW)}
          {!chats.length && <p className="tree-empty">프로젝트 밖의 대화가 여기에 쌓여요</p>}
        </div>
        <a className="all-history tree-link" href="#history">
          <BookOpen size={16} /><span>모든 기록</span>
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
  onJumpTo,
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
  /** Show a line in the 대화 tab (used by the mind map). */
  onJumpTo?: (id: string) => void;
}) {
  useEffect(() => {
    if (!jump || tab !== "Flow") return;
    // Opening another table or its saved lines takes a moment, so look for the line a few times before giving up.
    let tries = 0, timer: ReturnType<typeof setTimeout>;
    const look = () => {
      const el = document.querySelector<HTMLElement>(`[data-message-id="${CSS.escape(jump.id)}"]`);
      if (!el) { if (++tries < 20) timer = setTimeout(look, 100); else notify("원래 메시지를 찾지 못했어요."); return; }
      el.scrollIntoView({ block: "center", behavior: "smooth" });
      el.classList.remove("is-flash"); void el.offsetWidth; el.classList.add("is-flash");
    };
    timer = setTimeout(look, 0);
    return () => clearTimeout(timer);
  }, [jump?.nonce, tab]);
  const savedIds = new Set(ideas.map((i) => i.messageId).filter(Boolean));
  const savedTexts = new Set(ideas.map((i) => i.text));
  const pickedCount = ideas.filter((i) => i.picked).length;
  const lines = session.messages.filter((m) => m.text.trim());
  const waiting = startSteps(session);
  return (
    <aside id="right-panel" className={`right-panel open ${tab === "Map" ? "is-wide" : ""}`} aria-label="대화와 아이디어">
      <div className="right-inner">
        <div className="panel-heading">
          <Tabs
            items={["Flow", "Map", "Ideas", "Notes"]}
            value={tab}
            onChange={onTab}
            labels={{ Flow: "대화", Map: "지도", Ideas: `아이디어 ${ideas.length || ""}`.trim(), Notes: "메모" }}
            icons={{
              Flow: <MessageCircle size={19} />,
              Map: <Network size={19} />,
              Ideas: <span className="tab-icon-count"><Lightbulb size={19} />{ideas.length > 0 && <b aria-hidden="true">{ideas.length}</b>}</span>,
              Notes: <StickyNote size={19} />,
            }}
          />
        </div>
        <section className="panel-content" role="tabpanel" aria-labelledby={`tab-${tab}`}>
          {tab === "Flow" && <>
            {lines.map((m) => {
              const saved = savedIds.has(m.id) || savedTexts.has(m.text);
              return (
                <article className={`flow-message ${m.speaker} ${m.id === activeMessageId ? "is-speaking" : ""}`} key={m.id} data-message-id={m.id}>
                  {m.speaker === "user" || !isFriend(m.speaker) ? <FriendAvatar id={m.speaker} className="flow-avatar" /> : (
                    <button type="button" className="flow-avatar-button" onClick={() => onFriend?.(m.speaker as AgentId)} aria-label={`${speakerName(m.speaker, name)} 소개`} title="소개">
                      <FriendAvatar id={m.speaker} className="flow-avatar" />
                    </button>
                  )}
                  <div>
                    <div className="row between">
                      <strong>{speakerName(m.speaker, name)}</strong>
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
            {waiting && <div className="flow-pending" role="status">
              <span className="typing-dots" aria-hidden="true"><i /><i /><i /></span>
              {(waiting.find(s => !s.done) || waiting[waiting.length - 1]).label}
            </div>}
          </>}
          {tab === "Map" && <IdeaMap engineId={session.engine?.id} messageCount={session.messages.length} me={name}
            activeId={activeMessageId} onJump={id => onJumpTo?.(id)} />}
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
          {tab === "Notes" && <NotesTab key={session.id} session={session} ideas={ideas} me={name} onNote={onNote} notify={notify} />}
        </section>
      </div>
    </aside>
  );
}
