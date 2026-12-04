import { useState } from "react";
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
} from "lucide-react";
import {
  agents,
  asset,
  themes,
  type AgentId,
  type Store,
  type Idea,
} from "../data/model";
import { Agent } from "../components/BrainstormScene";
import { Button, Card, Modal } from "../components/ui";
import {InputField} from '../components/InputField';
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
}: {
  topic: string;
  setTopic: (s: string) => void;
  onNext: () => void;
  selected:AgentId[];
  onSelected:(ids:AgentId[])=>void;
  busy?:boolean;
}) {
  return (
    <div className="page topic-page">
      <h1>무엇을 생각해 볼까요?</h1>
      <InputField id="topic" className="topic-form" value={topic} onChange={setTopic} onSubmit={onNext}
        label="브레인스토밍 주제" placeholder="주제를 입력하세요" maxLength={500} submitLabel="브레인스토밍 시작"
        disabled={!selected.length||busy} sending={busy}>
        <div className="participant-picker" role="group" aria-label="참여자 선택">
          {agents.map(agent=><button type="button" key={agent.id} className={`participant-icon ${agent.id}`}
            aria-label={`${agent.name} 참여`} aria-pressed={selected.includes(agent.id)} title={agent.name} disabled={busy}
            onClick={()=>onSelected(selected.includes(agent.id)?selected.filter(id=>id!==agent.id):[...selected,agent.id])}>
            <Agent id={agent.id}/>{selected.includes(agent.id)&&<span className="participant-check"><Check size={9}/></span>}
          </button>)}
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
  onDelete,
  onNew,
}: {
  ideas: Idea[];
  onDelete: (id: string) => void;
  onNew: () => void;
}) {
  const [search, setSearch] = useState(""),
    [detail, setDetail] = useState<Idea | null>(null);
  const found = ideas.filter((i) =>
    (i.title + i.text + i.tags.join()).includes(search),
  );
  return (
    <div className="page">
      <div className="row between wrap">
        <PageHeading
          eyebrow="놓치고 싶지 않은 생각"
          title="아이디어 보관함"
          description="대화 속 작은 반짝임을 모아 두었어요."
        />
        <Button variant="primary" onClick={onNew}>
          <Plus size={17} />
          아이디어 작성
        </Button>
      </div>
      <div className="search-box">
        <Search size={19} />
        <input
          aria-label="아이디어 검색"
          placeholder="제목, 내용, 태그로 찾아보세요"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <span>{found.length}</span>
      </div>
      <div className="ideas-grid">
        {found.map((i, n) => (
          <Card key={i.id} className={`idea-card shade-${n % 3}`}>
            <div className="row between">
              <Bookmark size={20} />
              <Button
                variant="ghost"
                aria-label={`${i.title} 삭제`}
                onClick={() => onDelete(i.id)}
              >
                <Trash2 size={16} />
              </Button>
            </div>
            <button className="idea-detail" onClick={() => setDetail(i)}>
              <h2>{i.title}</h2>
              <p>{i.text}</p>
            </button>
            <div className="tags">
              {i.tags.map((t) => (
                <span key={t}>#{t}</span>
              ))}
            </div>
            <button className="text-link" aria-label={`${i.title} 자세히 보기`} title="자세히 보기" onClick={() => setDetail(i)}>
              <Search size={17} />
            </button>
          </Card>
        ))}
      </div>
      {!found.length && (
        <div className="empty">
          <img src={asset("decorations/books.png")} alt="" />
          <h2>보관한 아이디어가 없어요.</h2>
        </div>
      )}
      {detail && (
        <Modal title={detail.title} onClose={() => setDetail(null)}>
          <p className="detail-text">{detail.text}</p>
          <div className="tags">
            {detail.tags.map((t) => (
              <span key={t}>#{t}</span>
            ))}
          </div>
        </Modal>
      )}
    </div>
  );
}
export function HistoryPage({
  store,
  onSession,
}: {
  store: Store;
  onSession: (id: string) => void;
}) {
  const [search, setSearch] = useState("");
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
        {store.sessions
          .filter((s) => s.topic.includes(search))
          .map((s) => (
            <button
              className="history-card"
              key={s.id}
              onClick={() => onSession(s.id)}
            >
              <span className="history-icon">
                <MessageCircle size={23} />
              </span>
              <div>
                <h3>{s.topic}</h3>
                <p>
                  {store.projects.find((p) => p.id === s.project)?.name} ·{" "}
                  {new Date(s.created).toLocaleDateString("ko-KR")} ·{" "}
                  {s.messages.length}개의 발언
                </p>
              </div>
              <span className="history-avatars">
                {s.agents.map((a) => (
                  <Agent key={a} id={a} />
                ))}
              </span>
              <ChevronRight size={20} />
            </button>
          ))}
      </div>
      {!store.sessions.some((s) => s.topic.includes(search)) && (
        <p className="empty">검색 결과가 없어요.</p>
      )}
    </div>
  );
}
export function ProfilePage({
  store,
  onSave,
  onMotion,
}: {
  store: Store;
  onSave: (v: string) => void;
  onMotion: (v: boolean) => void;
}) {
  const [name, setName] = useState(store.name);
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
          <strong>{store.sessions.length}</strong>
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
            {new Set(store.sessions.map((s) => s.created.slice(0, 10))).size}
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
        </Card>
        <Card>
          <h2>최근 활동</h2>
          {store.sessions.slice(0, 3).map((s) => (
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
