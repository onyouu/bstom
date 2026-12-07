import { useEffect, useState } from "react";
import { ArrowRight, Network, Sprout, Telescope, Wrench } from "lucide-react";
import { FriendAvatar } from "./FriendAvatar";
import { request, UI_AGENT } from "../data/engine";
import type { AgentId, Session, Speaker } from "../data/model";

type Source = { turn: number; speaker: string; name: string; text: string };
type Topic = { topic: string; kind?: "deepen" | "resolve" | "widen"; hook?: string; why?: string; source?: Source | null };

/** Which way each suggestion goes from the table that just ended, in the friends' colours. */
const KIND = {
  deepen: { label: "더 깊게", icon: Sprout, tone: "mint" },
  resolve: { label: "막힌 곳 풀기", icon: Wrench, tone: "pink" },
  widen: { label: "넓혀 보기", icon: Telescope, tone: "purple" },
} as const;

/** "이건 어때요?": after a table ends, three topics grown out of what was said. A click opens a new table on it.
 *  The server writes them once per table (one model call) and keeps them, so reopening costs nothing. Each card
 *  quotes the real line it grew from; the model only names which line. */
export function NextTopics({ session, busy, onStart, onMap }: {
  session: Session; busy: boolean; onStart: (topic: string) => void; onMap: () => void;
}) {
  const tableId = session.engine?.id;
  const said = session.messages.filter(m => m.speaker !== "user" && m.text.trim()).length;
  const [topics, setTopics] = useState<Topic[] | null>(null);
  useEffect(() => {
    setTopics(null);
    if (!tableId || said < 3) return;
    let gone = false;
    request<{ topics: Topic[] }>(`/api/sessions/${tableId}/next-topics`, {})
      .then(data => { if (!gone) setTopics(Array.isArray(data.topics) ? data.topics.slice(0, 3) : []); })
      .catch(() => { if (!gone) setTopics([]); });
    return () => { gone = true; };
  }, [tableId, said >= 3]);
  if (!tableId || said < 3 || (topics && !topics.length)) return null;
  const host = (session.agents[0] || "mint") as AgentId;
  const face = (speaker: string) => (speaker === "user" ? "user" : UI_AGENT[speaker] || speaker) as Speaker;
  return (
    <section className="next-topics" aria-label="다음 브레인스토밍 추천" aria-busy={!topics}>
      <div className="next-topics-head">
        <FriendAvatar id={host} className="next-topics-face" />
        <p className="next-topics-bubble"><strong>이건 어때요?</strong> 오늘 나온 얘기에서 한 걸음 더 가 볼 만한 주제예요.</p>
        <button type="button" className="next-topics-map" onClick={onMap} aria-label="지도 보러 가기" title="지도 보러 가기"><Network size={18} /></button>
      </div>
      {topics ? (
        <div className="next-topics-list">
          {topics.map((t, i) => {
            const kind = KIND[t.kind || "deepen"] || KIND.deepen;
            const Icon = kind.icon;
            return (
              <button key={t.topic} type="button" className={`next-topic tone-${kind.tone}`} disabled={busy} onClick={() => onStart(t.topic)}
                title="이 주제로 새 브레인스토밍 시작" aria-label={`${kind.label}: ${t.topic}. 새로 시작`}>
                <span className="next-topic-kind"><Icon size={13} />{kind.label}</span>
                <span className="next-topic-text">{t.topic}</span>
                {(t.hook || t.why) && <span className="next-topic-hook">{t.hook || t.why}</span>}
                {t.source && <span className="next-topic-source">
                  <FriendAvatar id={face(t.source.speaker)} className="next-topic-avatar" />
                  <span><b>{t.source.name}</b> “{t.source.text}”</span>
                </span>}
                <span className="next-topic-go">이 주제로 시작<ArrowRight size={14} /></span>
              </button>
            );
          })}
        </div>
      ) : (
        <p className="next-topics-wait" role="status">오늘 대화를 다시 읽으면서 이어 갈 만한 주제를 고르고 있어요.</p>
      )}
    </section>
  );
}
