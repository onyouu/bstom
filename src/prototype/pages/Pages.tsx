import { useEffect, useState, type ReactNode } from "react";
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
  Sparkles,
  PencilLine,
  FolderInput,
  Languages,
  Coins,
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
  displayName,
} from "../data/model";
import { Agent } from "../components/BrainstormScene";
import { Button, Card, Modal } from "../components/ui";
import { RowMenu } from "../components/Layout";
import {InputField} from '../components/InputField';
import { IdeaItem, IdeaQuickAdd, sortIdeas, type IdeaActions } from "../components/IdeaKit";
import { tr, lang, setLang, LANGS, type Lang } from '../i18n';
import { CreditCard } from '../components/Credits';
import { AccountCard } from '../components/Account';
import type { Account } from '../data/account';
import type { Credits } from '../data/engine';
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
let introShown = false;
/** Topics to start with in one click, for someone who does not know yet what to type. They go to the table as the
 *  person's own words, like any other topic. */
const STARTERS:[string,string][]=[
  ['삼겹살과 최고의 조합','Best pizza combo'],
  ['돈 안 드는 깜짝 생일 파티','Free surprise party'],
  ['학교 축제 부스 아이디어','School fair booth'],
  ['무인도에 챙길 세 가지','Desert island picks'],
];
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
  credits,
  onNotice,
  onStarter,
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
  /** Shown under the form so the cost of a table is known before it starts. */
  credits?:Credits;
  /** Opens the full notice; its one-line version stays under the form, since nothing else tells a new visitor. */
  onNotice?:()=>void;
  /** Opens a table on one of the ready topics at once. */
  onStarter?:(topic:string)=>void;
}) {
  const full=selected.length>=MAX_FRIENDS;
  const [intro]=useState(()=>!introShown);
  useEffect(()=>{introShown=true;},[]);
  return (
    <div className={`page topic-page ${intro?'has-intro':''}`}>
      <div className="topic-intro">
        <img className="topic-logo" src={asset("branding/bstom-logo.webp")} alt="BSTOM · Brainstorm Together with AI Agents"
          width={760} height={384} draggable={false} />
        <h1>{tr('무엇을 생각해 볼까요?','What shall we think about?')}</h1>
      </div>
      <InputField id="topic" className="topic-form" value={topic} onChange={setTopic} onSubmit={onNext}
        label={tr('브레인스토밍 주제','Brainstorm topic')} placeholder={tr('주제를 입력하세요','Enter a topic')} maxLength={500} submitLabel={tr('브레인스토밍 시작','Start brainstorming')}
        disabled={!selected.length||busy} sending={busy}>
        <div className="participant-picker" role="group" aria-label={tr('참여자 선택','Choose who joins')}>
          {agents.map(agent=>{const on=selected.includes(agent.id);return <button type="button" key={agent.id} className={`participant-icon ${agent.id}`}
            aria-label={tr(`${agent.name} 참여`,`${agent.name} joins`)} aria-pressed={on} title={on||!full?agent.name:tr(`${agent.name} · 최대 ${MAX_FRIENDS}명`,`${agent.name} · up to ${MAX_FRIENDS}`)} disabled={busy||(!on&&full)}
            onClick={()=>onSelected(on?selected.filter(id=>id!==agent.id):[...selected,agent.id])}>
            <Agent id={agent.id}/>{on&&<span className="participant-check"><Check size={9}/></span>}
          </button>;})}
          {onFriends&&<button type="button" className="participant-info icon-action" onClick={()=>onFriends(selected[0])} aria-label={tr('친구 소개','Meet the friends')} title={tr('친구 소개','Meet the friends')}><Info size={17}/></button>}
          {onDrift&&<div className="drift-picker" role="radiogroup" aria-label={tr('생각 뻗기','How far ideas roam')}>
            {DRIFTS.map(d=><button type="button" role="radio" key={d.id} aria-checked={drift===d.id} title={d.caption} disabled={busy} onClick={()=>onDrift(d.id)}>{d.name}</button>)}
          </div>}
          {projectSlot}
        </div>
      </InputField>
      {onStarter && <div className="starters" role="group" aria-labelledby="starters-label">
        <p id="starters-label">{tr('눌러서 바로 시작해도 돼요','Or start with one of these')}</p>
        {STARTERS.map(text=>{const title=tr(...text);return <button type="button" key={text[0]} disabled={busy||!selected.length} onClick={()=>onStarter(title)}>{title}</button>;})}
      </div>}
      {credits?.enabled && <p className="credit-hint">
        <Coins size={14} aria-hidden="true" />
        {tr(`친구가 한 마디 할 때마다 ${credits.per_line ?? 1} 크레딧을 써요. 내 말은 무료예요. 지금 ${(credits.remaining ?? 0).toLocaleString()} 크레딧 남음`,
          `Each line a friend says uses ${credits.per_line ?? 1} credit. Your own lines are free. ${(credits.remaining ?? 0).toLocaleString()} credits left`)}
      </p>}
      {credits?.enabled && credits.service_full && <p className="credit-hint">
        {tr('준비한 AI 대화 예산을 다 써서 친구들이 쉬고 있어요. 예산이 채워지면 다시 시작할 수 있어요.',
          'The AI budget for this site is used up, so the friends are resting. New chats can start once it is refilled.')}
      </p>}
      {onNotice && <p className="credit-hint notice-line">
        <span>{tr('대화는 서버에 저장되고 운영자가 볼 수 있어요. 개인정보는 적지 마세요.','Chats are stored and the operator can read them. Please leave out personal details.')}</span>
        <button type="button" className="text-link" onClick={onNotice}>{tr('자세히','Details')}</button>
      </p>}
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
        eyebrow={tr('서로 다른 시선','Different views')}
        title={tr('참여자','Participants')}
        description={tr('함께할 친구를 골라 주세요. 한 명부터 세 명까지 함께할 수 있어요.','Pick the friends to join. One to three can join.')}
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
        <Button variant="primary" disabled={!selected.length} onClick={onNext} aria-label={tr('참여자 선택 완료','Done choosing')} title={tr('완료','Done')}>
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
        eyebrow={tr('생각이 머무는 공간','Where ideas stay')}
        title={tr('테마','Theme')}
        description={tr('마음에 드는 분위기를 골라 보세요. 지금은 기본 공간에서 대화를 시작해요.','Pick a mood you like. For now, chats start in the default space.')}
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
                alt={tr(`${t.name} 미리보기`,`${t.name} preview`)}
              />
              {value === t.id && (
                <span className="theme-check">
                  <Check size={18} />
                </span>
              )}
              <span className="theme-status">
                {t.id === "default" ? tr('기본 공간','Default') : tr('미리보기','Preview')}
              </span>
            </div>
            <h3>{t.name}</h3>
          </button>
        ))}
      </div>
      <div className="page-actions">
        <Button variant="primary" onClick={onDone} ><Check size={18} aria-hidden="true" />{tr('테마 저장','Save theme')}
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
      <PageHeading eyebrow="" title={tr('아이디어 보관함','Idea box')} description="" />
      <div className="ideas-controls">
        <div className="search-box">
          <Search size={19} />
          <input aria-label={tr('아이디어 검색','Search ideas')} placeholder={tr('검색','Search')} value={search} onChange={(e) => setSearch(e.target.value)} />
          <span>{found.length}</span>
        </div>
        <button type="button" className="icon-action star filter" aria-pressed={pickedOnly} onClick={() => setPickedOnly((v) => !v)}
          aria-label={tr('고른 아이디어만 보기','Show picked ideas only')} title={tr('고른 것만','Picked only')}>
          <Star size={18} />
        </button>
      </div>
      <IdeaQuickAdd id="page-idea-add" onAdd={actions.onAdd} />
      {[...groups].map(([sessionId, items]) => (
        <section className="idea-group" key={sessionId} aria-label={topicOf(sessionId) || tr('아이디어','Ideas')}>
          <h2>{topicOf(sessionId) && onSession
            ? <button type="button" className="idea-group-link" onClick={() => onSession(sessionId)} title={tr('이 대화로 가기','Go to this chat')}>
                <MessageCircle size={15} /> {topicOf(sessionId)} <ChevronRight size={15} className="idea-group-go" aria-hidden="true" />
              </button>
            : <><MessageCircle size={15} /> {topicOf(sessionId) || tr('직접 쓴 아이디어','Ideas you wrote')}</>}</h2>
          {items.map((i) => <IdeaItem key={i.id} idea={i} me={me} actions={actions} />)}
        </section>
      ))}
      {!found.length && (
        <div className="empty">
          <img src={asset("decorations/books.png")} alt="" />
          {ideas.length
            ? <p>{tr('찾는 아이디어가 없어요.','No ideas match.')}</p>
            : <>
                <h2>{tr('아직 담은 아이디어가 없어요','No ideas yet')}</h2>
                <p>{tr('대화에서 마음에 드는 말 옆의 전구를 누르거나, 위 칸에 직접 써서 모아 두세요. 별을 누른 아이디어는 맨 위에 모여요.','Tap the bulb next to a line you like in a chat, or write one in the box above. Starred ideas stay on top.')}</p>
              </>}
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
    new Date(s.created).toLocaleDateString(tr('ko-KR','en-US')), s.messages.length ? tr(`${s.messages.length}개의 발언`,`${s.messages.length} lines`) : ""].filter(Boolean).join(" · ");
  return (
    <div className="page">
      <PageHeading
        eyebrow={tr('함께 나눈 이야기','Talks we shared')}
        title={tr('기록','History')}
        description={tr('함께 나눈 이야기, 언제든 다시 펼쳐 보세요.','Open the talks you shared any time.')}
      />
      <div className="search-box">
        <Search size={19} />
        <input
          aria-label={tr('기록 검색','Search history')}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder={tr('기록 검색','Search history')}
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
            {(onRename || onDelete) && <RowMenu label={tr(`${s.topic} 대화 메뉴`,`Menu for ${s.topic}`)} items={[
              ...(onRename ? [{ label: tr('이름 바꾸기','Rename'), icon: <PencilLine size={15} />, onSelect: () => onRename(s.id) }] : []),
              ...(onMove && store.projects.length > 1 ? [{ label: tr('다른 프로젝트로 옮기기','Move to another project'), icon: <FolderInput size={15} />, onSelect: () => onMove(s.id) }] : []),
              ...(onDelete ? [{ label: tr('대화 삭제','Delete chat'), icon: <Trash2 size={15} />, danger: true, onSelect: () => onDelete(s.id) }] : []),
            ]} />}
            </div>
          ))}
      </div>
      {!shown.length && (
        <p className="empty">{tr('검색 결과가 없어요.','No results.')}</p>
      )}
    </div>
  );
}
export function ProfilePage({
  store,
  onSave,
  onMotion,
  onNotice,
  onPatchNotes,
  credits,
  onCredits,
  notify,
  account,
  onSignIn,
  onAccount,
}: {
  account?: Account;
  onSignIn?: () => void;
  onAccount?: (kept: boolean) => void;
  store: Store;
  onSave: (v: string) => void;
  onMotion: (v: boolean) => void;
  onNotice?: () => void;
  onPatchNotes?: () => void;
  credits?: Credits;
  onCredits?: (c: Credits) => void;
  notify?: (v: string) => void;
}) {
  const [name, setName] = useState(displayName(store.name));
  const real = store.sessions.filter((s) => !isBlank(s));
  return (
    <div className="page">
      <PageHeading
        eyebrow={tr('나의 자리','My place')}
        title={tr('프로필','Profile')}
        description={tr('차곡차곡 쌓이는 생각과 나다운 브레인스토밍.','Your ideas, piling up, and brainstorming your way.')}
      />
      <Card className="profile-summary">
        <Agent id="user-front" />
        <div>
          <h2>{displayName(store.name)}</h2>
        </div>
      </Card>
      <div className="stats-grid">
        <Card>
          <MessageCircle />
          <strong>{real.length}</strong>
          <span>{tr('브레인스토밍','Brainstorms')}</span>
        </Card>
        <Card>
          <Bookmark />
          <strong>{store.ideas.length}</strong>
          <span>{tr('보관한 아이디어','Saved ideas')}</span>
        </Card>
        <Card>
          <CalendarDays />
          <strong>
            {new Set(real.map((s) => s.created.slice(0, 10))).size}
          </strong>
          <span>{tr('활동일','Active days')}</span>
        </Card>
      </div>
      {onSignIn && onAccount && notify && <AccountCard account={account} onSignIn={onSignIn} onChanged={onAccount} notify={notify} />}
      {onCredits && notify && <CreditCard credits={credits} onChange={onCredits} notify={notify} />}
      <div className="profile-grid">
        <Card>
          <h2>{tr('프로필 설정','Profile settings')}</h2>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (name.trim()) onSave(name.trim());
            }}
          >
            <label htmlFor="name">{tr('이름 또는 별명','Name or nickname')}</label>
            <input
              id="name"
              maxLength={24}
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <Button variant="primary">{tr('변경 저장','Save changes')}</Button>
          </form>
          <label className="check-setting">
            <input
              type="checkbox"
              checked={store.reduceMotion}
              onChange={(e) => onMotion(e.target.checked)}
            />
            {tr('화면 전환 움직임 줄이기','Reduce motion')}
          </label>
          <label className="lang-setting">
            <Languages size={17} aria-hidden="true" />
            <span>{tr('언어','Language')}</span>
            <select value={lang} onChange={(e) => setLang(e.target.value as Lang)}>
              {LANGS.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
            </select>
          </label>
          <a href="#themes" className="text-link">
            <Palette size={17} />
            {tr('공간 테마 선택','Choose a theme')}
          </a>
          {onNotice && (
            <button type="button" className="text-link notice-again" onClick={onNotice}>
              <Info size={17} />
              {tr('이용 안내 다시 보기','Read the notice again')}
            </button>
          )}
          {onPatchNotes && (
            <button type="button" className="text-link notice-again" onClick={onPatchNotes}>
              <Sparkles size={17} />
              {tr('새로워진 점 보기','What’s new')}
            </button>
          )}
        </Card>
        <Card>
          <h2>{tr('최근 활동','Recent activity')}</h2>
          {real.slice(0, 3).map((s) => (
            <div className="activity" key={s.id}>
              <span className="status-dot" />
              <div>
                <strong>{s.topic}</strong>
                <p>
                  {tr(`${new Date(s.created).toLocaleDateString('ko-KR')}에 테이블을 열었어요.`,`Opened a table on ${new Date(s.created).toLocaleDateString('en-US')}.`)}
                </p>
              </div>
            </div>
          ))}
        </Card>
      </div>
    </div>
  );
}
