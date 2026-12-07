import { useState, type ReactNode } from "react";
import {
  ArrowRight,
  Check,
  Search,
  Trash2,
  Plus,
  Bookmark,
  MessageCircle,
  CalendarDays,
  Palette,
  ChevronRight,
  Star,
  Info,
  PencilLine,
  FolderInput,
} from "lucide-react";
import {
  agents,
  asset,
  themes,
  type AgentId,
  type Store,
  type Idea,
  type Session,
  MAX_FRIENDS,
  DRIFTS,
  isBlank,
  type Drift,
} from "../data/model";
import { Agent } from "../components/BrainstormScene";
import { Button, Card, Modal } from "../components/ui";
import { RowMenu } from "../components/Layout";
import {InputField} from '../components/InputField';
import { IdeaItem, IdeaQuickAdd, sortIdeas, type IdeaActions } from "../components/IdeaKit";
export function PageHeading({
  eyebrow,
  title,
  description,
}: {
  eyebrow: string;
  title: string;
  description: string;
}) {
  return (
    <div className="page-heading">
      <h1>{title}</h1>
    </div>
  );
}
export function TopicPage({
  topic,
  setTopic,
  onNext,
  selected,
  onSelected,
  busy=false,
  onFriends,
  drift='balanced',
  onDrift,
  projectSlot,
}: {
  topic: string;
  setTopic: (s: string) => void;
  onNext: () => void;
  selected:AgentId[];
  onSelected:(ids:AgentId[])=>void;
  busy?:boolean;
  onFriends?:(id?:AgentId)=>void;
  drift?:Drift;
  onDrift?:(d:Drift)=>void;
  /** The "where does this table go" picker, shown with the other start options. */
  projectSlot?:ReactNode;
}) {
  const full=selected.length>=MAX_FRIENDS;
  return (
    <div className="page topic-page">
      <div className="topic-intro">
        <img className="topic-logo" src={asset("branding/bstom-logo.webp")} alt="BSTOM · Brainstorm Together with AI Agents"
          width={760} height={384} draggable={false} />
        <h1>무엇을 생각해 볼까요?</h1>
      </div>
      <InputField id="topic" className="topic-form" value={topic} onChange={setTopic} onSubmit={onNext}
        label="브레인스토밍 주제" placeholder="주제를 입력하세요" maxLength={500} submitLabel="브레인스토밍 시작"
        disabled={!selected.length||busy} sending={busy}>
        <div className="participant-picker" role="group" aria-label="참여자 선택">
          {agents.map(agent=>{const on=selected.includes(agent.id);return <button type="button" key={agent.id} className={`participant-icon ${agent.id}`}
            aria-label={`${agent.name} 참여`} aria-pressed={on} title={on||!full?agent.name:`${agent.name} · 최대 ${MAX_FRIENDS}명`} disabled={busy||(!on&&full)}
            onClick={()=>onSelected(on?selected.filter(id=>id!==agent.id):[...selected,agent.id])}>
            <Agent id={agent.id}/>{on&&<span className="participant-check"><Check size={9}/></span>}
          </button>;})}
          {onFriends&&<button type="button" className="participant-info icon-action" onClick={()=>onFriends(selected[0])} aria-label="친구 소개" title="친구 소개"><Info size={17}/></button>}
          {onDrift&&<div className="drift-picker" role="radiogroup" aria-label="생각 뻗기">
            {DRIFTS.map(d=><button type="button" role="radio" key={d.id} aria-checked={drift===d.id} title={d.caption} disabled={busy} onClick={()=>onDrift(d.id)}>{d.name}</button>)}
          </div>}
          {projectSlot}
        </div>
      </InputField>
    </div>
  );
}
export function AgentsPage({
  selected,
  onChange,
  onNext,
}: {
  selected: AgentId[];
  onChange: (s: AgentId[]) => void;
  onNext: () => void;
}) {
  return (
    <div className="page">
      <PageHeading
        eyebrow="서로 다른 시선"
        title="참여자"
        description="함께할 친구를 골라 주세요. 한 명부터 세 명까지 함께할 수 있어요."
      />
      <div className="agent-grid">
        {agents.map((a) => (
          <button
            key={a.id}
            className={`agent-card ${a.id} ${selected.includes(a.id) ? "chosen" : ""}`}
            aria-pressed={selected.includes(a.id)}
            onClick={() =>
              onChange(
                selected.includes(a.id)
                  ? selected.filter((v) => v !== a.id)
                  : [...selected, a.id],
              )
            }
          >
            <span className="check-circle">
              {selected.includes(a.id) && <Check size={16} />}
            </span>
            <Agent id={a.id} />
            <h2>{a.name}</h2>
          </button>
        ))}
      </div>
      <div className="page-actions">
        <Button variant="primary" disabled={!selected.length} onClick={onNext} aria-label="참여자 선택 완료" title="완료">
          <Check size={19} />
        </Button>
      </div>
    </div>
  );
}
export function ThemesPage({
  value,
  onChange,
  onDone,
  creating,
}: {
  value: string;
  onChange: (s: string) => void;
  onDone: () => void;
  creating: boolean;
}) {
  return (
    <div className="page">
      <PageHeading
        eyebrow="생각이 머무는 공간"
        title="테마"
        description="마음에 드는 분위기를 골라 보세요. 지금은 기본 공간에서 대화를 시작해요."
      />
      <div className="theme-grid">
        {themes.map((t) => (
          <button
            key={t.id}
            className={`theme-card ${value === t.id ? "chosen" : ""}`}
            aria-pressed={value === t.id}
            onClick={() => onChange(t.id)}
          >
            <div>
              <img
                src={asset(`themes/${t.id}.webp`)}
                alt={`${t.name} 미리보기`}
              />
              {value === t.id && (
                <span className="theme-check">
                  <Check size={18} />
                </span>
              )}
              <span className="theme-status">
                {t.id === "default" ? "기본 공간" : "미리보기"}
              </span>
            </div>
            <h3>{t.name}</h3>
          </button>
        ))}
      </div>
      <div className="page-actions">
        <Button variant="primary" onClick={onDone} aria-label="테마 저장" title="저장">
          <Check size={19} />
        </Button>
      </div>
    </div>
  );
}
export function IdeasPage({
  ideas,
  sessions,
  me,
  actions,
  onSession,
}: {
  ideas: Idea[];
  sessions: Session[];
  me: string;
  actions: IdeaActions;
  /** Opens the chat the ideas came from. */
  onSession?: (id: string) => void;
}) {
  const [search, setSearch] = useState(""),
    [pickedOnly, setPickedOnly] = useState(false);
  const topicOf = (id: string) => sessions.find((s) => s.id === id)?.topic || "";
  const q = search.trim().toLowerCase();
  const found = sortIdeas(ideas).filter(
    (i) => (!pickedOnly || i.picked) && (!q || (i.text + " " + i.tags.join(" ") + " " + topicOf(i.sessionId)).toLowerCase().includes(q)),
  );
  const groups = found.reduce<Map<string, Idea[]>>((map, i) => map.set(i.sessionId, [...(map.get(i.sessionId) || []), i]), new Map());
  return (
    <div className="page ideas-page">
      <PageHeading eyebrow="" title="아이디어 보관함" description="" />
      <div className="ideas-controls">
        <div className="search-box">
          <Search size={19} />
          <input aria-label="아이디어 검색" placeholder="검색" value={search} onChange={(e) => setSearch(e.target.value)} />
          <span>{found.length}</span>
        </div>
        <button type="button" className="icon-action star filter" aria-pressed={pickedOnly} onClick={() => setPickedOnly((v) => !v)}
          aria-label="고른 아이디어만 보기" title="고른 것만">
          <Star size={18} />
        </button>
      </div>
      <IdeaQuickAdd id="page-idea-add" onAdd={actions.onAdd} />
      {[...groups].map(([sessionId, items]) => (
        <section className="idea-group" key={sessionId} aria-label={topicOf(sessionId) || "아이디어"}>
          <h2>{topicOf(sessionId) && onSession
            ? <button type="button" className="idea-group-link" onClick={() => onSession(sessionId)} title="이 대화로 가기">
                <MessageCircle size={15} /> {topicOf(sessionId)} <ChevronRight size={15} className="idea-group-go" aria-hidden="true" />
              </button>
            : <><MessageCircle size={15} /> {topicOf(sessionId) || "직접 쓴 아이디어"}</>}</h2>
          {items.map((i) => <IdeaItem key={i.id} idea={i} me={me} actions={actions} />)}
        </section>
      ))}
      {!found.length && (
        <div className="empty">
          <img src={asset("decorations/books.png")} alt="" />
        </div>
      )}
    </div>
  );
}
export function HistoryPage({
  store,
  onSession,
  onRename,
  onMove,
  onDelete,
}: {
  store: Store;
  onSession: (id: string) => void;
  onRename?: (id: string) => void;
  onMove?: (id: string) => void;
  onDelete?: (id: string) => void;
}) {
  const [search, setSearch] = useState("");
  const q = search.trim().toLowerCase();
  const shown = store.sessions.filter((s) => !isBlank(s) && s.topic.toLowerCase().includes(q));
  const about = (s: Session) => [store.projects.find((p) => p.id === s.project)?.name,
    new Date(s.created).toLocaleDateString("ko-KR"), s.messages.length ? `${s.messages.length}개의 발언` : ""].filter(Boolean).join(" · ");
  return (
    <div className="page">
      <PageHeading
        eyebrow="함께 나눈 이야기"
        title="기록"
        description="함께 나눈 이야기, 언제든 다시 펼쳐 보세요."
      />
      <div className="search-box">
        <Search size={19} />
        <input
          aria-label="기록 검색"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="기록 검색"
        />
      </div>
      <div className="history-list">
        {shown
          .map((s) => (
            <div className="history-item" key={s.id}>
            <button
              className="history-card"
              onClick={() => onSession(s.id)}
            >
              <span className="history-icon">
                <MessageCircle size={23} />
              </span>
              <div>
                <h3>{s.topic}</h3>
                <p>{about(s)}</p>
              </div>
              <span className="history-avatars">
                {s.agents.map((a) => (
                  <Agent key={a} id={a} />
                ))}
              </span>
              <ChevronRight size={20} />
            </button>
            {(onRename || onDelete) && <RowMenu label={`${s.topic} 대화 메뉴`} items={[
              ...(onRename ? [{ label: "이름 바꾸기", icon: <PencilLine size={15} />, onSelect: () => onRename(s.id) }] : []),
              ...(onMove && store.projects.length > 1 ? [{ label: "다른 프로젝트로 옮기기", icon: <FolderInput size={15} />, onSelect: () => onMove(s.id) }] : []),
              ...(onDelete ? [{ label: "대화 삭제", icon: <Trash2 size={15} />, danger: true, onSelect: () => onDelete(s.id) }] : []),
            ]} />}
            </div>
          ))}
      </div>
      {!shown.length && (
        <p className="empty">검색 결과가 없어요.</p>
      )}
    </div>
  );
}
export function ProfilePage({
  store,
  onSave,
  onMotion,
  onNotice,
}: {
  store: Store;
  onSave: (v: string) => void;
  onMotion: (v: boolean) => void;
  onNotice?: () => void;
}) {
  const [name, setName] = useState(store.name);
  const real = store.sessions.filter((s) => !isBlank(s));
  return (
    <div className="page">
      <PageHeading
        eyebrow="나의 자리"
        title="프로필"
        description="차곡차곡 쌓이는 생각과 나다운 브레인스토밍."
      />
      <Card className="profile-summary">
        <Agent id="user-front" />
        <div>
          <h2>{store.name}</h2>
        </div>
      </Card>
      <div className="stats-grid">
        <Card>
          <MessageCircle />
          <strong>{real.length}</strong>
          <span>브레인스토밍</span>
        </Card>
        <Card>
          <Bookmark />
          <strong>{store.ideas.length}</strong>
          <span>보관한 아이디어</span>
        </Card>
        <Card>
          <CalendarDays />
          <strong>
            {new Set(real.map((s) => s.created.slice(0, 10))).size}
          </strong>
          <span>활동일</span>
        </Card>
      </div>
      <div className="profile-grid">
        <Card>
          <h2>프로필 설정</h2>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (name.trim()) onSave(name.trim());
            }}
          >
            <label htmlFor="name">이름 또는 별명</label>
            <input
              id="name"
              maxLength={24}
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <Button variant="primary">변경 저장</Button>
          </form>
          <label className="check-setting">
            <input
              type="checkbox"
              checked={store.reduceMotion}
              onChange={(e) => onMotion(e.target.checked)}
            />
            화면 전환 움직임 줄이기
          </label>
          <a href="#themes" className="text-link">
            <Palette size={17} />
            공간 테마 선택
          </a>
          {onNotice && (
            <button type="button" className="text-link notice-again" onClick={onNotice}>
              <Info size={17} />
              이용 안내 다시 보기
            </button>
          )}
        </Card>
        <Card>
          <h2>최근 활동</h2>
          {real.slice(0, 3).map((s) => (
            <div className="activity" key={s.id}>
              <span className="status-dot" />
              <div>
                <strong>{s.topic}</strong>
                <p>
                  {new Date(s.created).toLocaleDateString("ko-KR")}에 테이블을
                  열었어요.
                </p>
              </div>
            </div>
          ))}
        </Card>
      </div>
    </div>
  );
}
