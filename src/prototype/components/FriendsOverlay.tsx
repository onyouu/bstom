import { useEffect, useRef, useState } from "react";
import { Check, Plus, X } from "lucide-react";
import { agents, friendOf, MAX_FRIENDS, type AgentId } from "../data/model";
import { FriendAvatar } from "./FriendAvatar";

/** Light overlay: pick a friend on the left, read who they are on the right. */
export function FriendsOverlay({ initial, onClose, selected, onSelected }: {
  initial?: AgentId;
  onClose: () => void;
  selected?: AgentId[];
  onSelected?: (ids: AgentId[]) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [current, setCurrent] = useState<AgentId>(initial || agents[0].id);
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    ref.current?.showModal();
    return () => previous?.focus();
  }, []);
  const f = friendOf(current)!;
  const seated = selected?.includes(current);
  const full = !!selected && !seated && selected.length >= MAX_FRIENDS;
  return (
    <dialog ref={ref} className="friends-overlay" aria-label="친구 소개" onCancel={onClose}
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="friends-sheet" style={{ ["--friend" as string]: f.color, ["--friend-ink" as string]: f.ink }}>
        <button type="button" className="icon-action friends-close" onClick={onClose} aria-label="닫기" title="닫기"><X size={18} /></button>
        <nav className="friends-roster" aria-label="친구 목록">
          {agents.map((a) => (
            <button key={a.id} type="button" className="friends-pick" aria-current={a.id === current} onClick={() => setCurrent(a.id)} title={a.name}>
              <FriendAvatar id={a.id} />
              <span>{a.name}</span>
              {selected?.includes(a.id) && <i className="friends-seated" aria-label="참여 중"><Check size={9} /></i>}
            </button>
          ))}
        </nav>
        <article className="friends-detail" aria-live="polite">
          <div className="friends-hero">
            <FriendAvatar id={f.id} className="friends-portrait" />
            <div>
              <h2>{f.name}</h2>
              <p className="friends-role">{f.role}</p>
            </div>
          </div>
          <p className="friends-desc">{f.description}</p>
          <ul className="friends-traits">{f.traits.map((t) => <li key={t}>{t}</li>)}</ul>
          <blockquote className="friends-sample"><span className="sr-only">{f.voice} 예시: </span>“{f.sample}”</blockquote>
          <p className="friends-voice">{f.voice}</p>
          {selected && onSelected && (
            <button type="button" className={`friends-seat ${seated ? "is-seated" : ""}`} disabled={full}
              onClick={() => onSelected(seated ? selected.filter((id) => id !== current) : [...selected, current])}
              title={full ? `한 테이블에 ${MAX_FRIENDS}명까지` : undefined}>
              {seated ? <><Check size={16} /> 참여 중</> : <><Plus size={16} /> {full ? `최대 ${MAX_FRIENDS}명` : "테이블에 초대"}</>}
            </button>
          )}
        </article>
      </div>
    </dialog>
  );
}
