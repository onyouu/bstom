import { useEffect, useRef, useState, type ReactNode } from "react";
import { CornerDownRight, Footprints, Lightbulb, ListPlus, Network, Scale, Sparkles, Star, Target } from "lucide-react";
import { FriendAvatar } from "./FriendAvatar";
import { justEnded } from "./Concluded";
import { errorText, requestOutcome } from "../data/engine";
import { agents, type Idea, type Outcome, type Session } from "../data/model";
import { tr } from '../i18n';

/** Bold spans in a line of the write-up ("**근거**" and the like); everything else stays plain text. */
function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*)/g).filter(Boolean).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? <strong key={i}>{part.slice(2, -2)}</strong> : part);
}

/** The model's deliverable is light markdown: headings, bullets and bold. Render just those, never raw HTML. */
function Markdown({ text }: { text: string }) {
  const blocks: ReactNode[] = [];
  let list: string[] = [];
  const flush = () => { if (list.length) { blocks.push(<ul key={blocks.length}>{list.map((item, i) => <li key={i}>{inline(item)}</li>)}</ul>); list = []; } };
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    const bullet = line.match(/^(?:[-*•]|\d+[.)])\s+(.*)$/);
    if (bullet) { list.push(bullet[1]); continue; }
    flush();
    if (!line) continue;
    const heading = line.match(/^#{1,6}\s+(.*)$/);
    blocks.push(heading ? <h4 key={blocks.length}>{inline(heading[1])}</h4> : <p key={blocks.length}>{inline(line)}</p>);
  }
  flush();
  return <div className="wrap-md">{blocks}</div>;
}

const friendByName = (name: string) => agents.find(a => a.name === name)?.id;

/** What the user takes away when a table ends: the main proposals, the points still in dispute, what to do
 *  next, and the ideas they kept. Built from the ledger at once (no model call); 정리하기 asks for the written
 *  result with next steps, once, only when the user wants it. */
export function WrapUp({ session, ideas, onOutcome, onNote, onMap, onJump, notify, motionOff }: {
  session: Session; ideas: Idea[]; onOutcome: (o: Outcome) => void; onNote: (v: string) => void;
  onMap: () => void; onJump: (id: string) => void; notify: (v: string) => void; motionOff: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLElement>(null);
  const tableId = session.engine?.id;
  const outcome = session.outcome;
  const written = outcome?.source === "model" && !!outcome.deliverable;
  const working = busy || !!session.outcomePending;
  const lines = session.messages.filter(m => m.text.trim());
  const said = lines.filter(m => m.speaker !== "user").length;
  // The ledger counts turns over lines with text, from 1; that is how "T5" finds its message again.
  const messageAt = (turn: string) => lines[Number(turn.replace(/\D/g, "")) - 1]?.id;
  const kept = [...ideas].sort((a, b) => Number(!!b.picked) - Number(!!a.picked)).slice(0, 5);
  const highlights = outcome?.highlights || [];
  const open = (outcome?.open || []).map(o => o.replace(/^T\d+\s+/, ""));
  const steps = outcome?.next_steps || [];
  const verify = outcome?.to_verify || [];

  // The card appears as the table ends: bring it into view once, gently.
  useEffect(() => {
    if (!justEnded(session.id)) return;
    const t = setTimeout(() => box.current?.scrollIntoView({ block: "nearest", behavior: motionOff ? "auto" : "smooth" }), 250);
    return () => clearTimeout(t);
  }, [session.id]);

  // A saved table's summary may predate the wrap-up's parts; the server rebuilds it from the record (no model call).
  const archived = session.engine?.status === "archived";
  useEffect(() => {
    if (!tableId || !archived || outcome?.source === "model" || outcome?.highlights) return;
    let gone = false;
    requestOutcome(tableId).then(result => { if (!gone) onOutcome(result); }).catch(() => {});
    return () => { gone = true; };
  }, [tableId, archived]);

  const write = async () => {
    if (!tableId || working) return;
    setBusy(true);
    try {
      const result = await requestOutcome(tableId);
      onOutcome(result);
    }
    catch (error) { notify(errorText(error)); }
    finally { setBusy(false); }
  };
  const toNotes = () => {
    const parts: string[] = [];
    if (outcome?.text) parts.push(outcome.text.trim());
    if (kept.length) parts.push(tr('**담아 둔 아이디어**','**Saved ideas**') + "\n" + kept.map(i => `- ${i.text.replace(/\s+/g, " ")}`).join("\n"));
    if (!parts.length) return;
    onNote((session.notes.trim() ? session.notes.replace(/\s*$/, "\n\n") : "") + parts.join("\n\n") + "\n");
    notify(tr('오늘의 정리를 메모에 넣었어요.','Added today’s wrap-up to your notes.'));
  };

  if (!said) return null;
  return (
    <section ref={box} className={`wrap-up ${motionOff ? "" : "is-animated"}`} aria-label={tr('오늘 테이블 정리','Today’s table wrap-up')} aria-busy={working}>
      <header className="wrap-up-head">
        <span className="wrap-up-faces" aria-hidden="true">
          {session.agents.map(id => <FriendAvatar key={id} id={id} className="wrap-up-face" />)}
        </span>
        <div className="wrap-up-heading">
          <strong>{tr('오늘 테이블 정리','Today’s table wrap-up')}</strong>
          <span>{tr(`친구 발언 ${said}개 · 담은 아이디어 ${ideas.length}개`,`${said} friend lines · ${ideas.length} saved ideas`)}</span>
        </div>
        {tableId && !archived && <button type="button" className="wrap-up-write" disabled={working} onClick={() => void write()}>
          <Sparkles size={15} />{working ? tr('정리하는 중…','Writing…') : written ? tr('다시 정리','Write again') : tr('정리하기','Write up')}
        </button>}
      </header>

      <div className="wrap-up-grid">
        <article className="wrap-card tone-mint">
          <h3><Target size={15} />{tr('핵심 제안','Key proposals')}</h3>
          {working && !written ? <p className="wrap-muted"><span className="typing-dots" aria-hidden="true"><i /><i /><i /></span> {tr('친구들의 말을 모아 정리하고 있어요','Gathering what the friends said')}</p>
            : written ? <Markdown text={outcome!.deliverable!} />
            : highlights.length ? <ul className="wrap-lines">{highlights.map(h => {
                const id = messageAt(h.turn), friend = friendByName(h.name);
                return <li key={h.turn}>
                  {friend && <FriendAvatar id={friend} className="wrap-avatar" />}
                  <div><p>{h.text}</p>
                    {id && <button type="button" className="wrap-jump" onClick={() => onJump(id)}><CornerDownRight size={12} />{tr('대화에서 보기','See in chat')}</button>}</div>
                </li>;
              })}</ul>
            : <p className="wrap-muted">{archived ? tr('여러 번 이어진 안이 없었어요.','No idea was built on several times.') : tr('여러 번 이어진 안은 아직 없어요. 정리하기를 누르면 대화 전체에서 쓸 만한 안을 골라 드려요.','No idea has been built on several times yet. Press Write up to pick usable ideas from the whole chat.')}</p>}
        </article>

        <article className="wrap-card tone-pink">
          <h3><Scale size={15} />{tr('아직 갈리는 점','Still open')}</h3>
          {open.length ? <ul className="wrap-bullets">{open.slice(0, 4).map((o, i) => <li key={i}>{o}</li>)}</ul>
            : <p className="wrap-muted">{tr('크게 부딪힌 반론 없이 끝났어요.','It ended without a major disagreement.')}</p>}
        </article>

        <article className="wrap-card tone-purple">
          <h3><Footprints size={15} />{tr('다음 행동','Next steps')}</h3>
          {steps.length || verify.length ? <ul className="wrap-bullets">
              {steps.map((s, i) => <li key={`s${i}`}>{s}</li>)}
              {verify.slice(0, 3).map((v, i) => <li key={`v${i}`} className="is-check">{tr('확인: ','Check: ')}{v}</li>)}
            </ul>
            : <p className="wrap-muted">{working ? tr('다음에 해 볼 일을 고르는 중이에요.','Picking what to try next.') : archived ? tr('저장된 기록이라 다음 행동은 따로 정리하지 않았어요. 같은 주제로 새 테이블을 열어 이어 가 보세요.','This is a saved record, so no next steps were written. Open a new table on the same topic to continue.') : tr('정리하기를 누르면 대화에 나온 안으로 바로 해 볼 일을 골라 드려요.','Press Write up to pick things to try from the chat.')}</p>}
        </article>

        <article className="wrap-card tone-user">
          <h3><Lightbulb size={15} />{tr('담아 둔 아이디어','Saved ideas')}</h3>
          {kept.length ? <ul className="wrap-bullets is-ideas">
              {kept.map(i => <li key={i.id}>{i.picked && <Star size={12} className="wrap-star" aria-label={tr('고른 아이디어','Picked idea')} />}{i.text}</li>)}
              {ideas.length > kept.length && <li className="wrap-more">{tr(`외 ${ideas.length - kept.length}개는 아이디어 탭에 있어요`,`${ideas.length - kept.length} more in the Ideas tab`)}</li>}
            </ul>
            : <p className="wrap-muted">{tr('대화의 전구 버튼으로 마음에 드는 말을 담아 두면 여기 모여요.','Save lines you like with the bulb button and they gather here.')}</p>}
        </article>
      </div>

      <footer className="wrap-up-actions">
        <button type="button" onClick={toNotes} disabled={!outcome?.text && !kept.length}><ListPlus size={15} />{tr('메모에 넣기','Add to notes')}</button>
        <button type="button" onClick={onMap}><Network size={15} />{tr('지도로 보기','See the map')}</button>
        <span className="wrap-up-hint">{tr('메시지를 보내면 이 대화를 이어가요','Send a message to go on with this chat')}</span>
      </footer>
    </section>
  );
}
