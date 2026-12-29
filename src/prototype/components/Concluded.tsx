import { useEffect, useRef } from "react";
import { Check, Flag, Lightbulb, Play } from "lucide-react";
import type { LengthAnswer, Session } from "../data/model";
import { LengthAsk } from "./LengthAsk";
import { tr } from "../i18n";

/** Why this round of talk ended. The table stays open; the user decides whether it goes on. */
const CAUSE: Record<string, [string, string]> = {
  confidence: ["친구들이 더 자신 있게 보탤 말이 없대요.", "The friends have nothing more they are sure of adding."],
  saturated: ["같은 이야기를 맴돌아서 여기서 한 번 정리했어요.", "The talk kept circling, so it was wrapped up here."],
  cooled: ["이야기가 식어서, 나온 생각을 목표에 맞게 모았어요.", "The talk cooled down, so the ideas were gathered toward the goal."],
  gathered: ["나온 생각을 목표에 맞게 모았어요.", "The ideas so far were gathered toward the goal."],
  long: ["한참 이야기해서 여기서 한 번 정리했어요.", "The friends talked for a while, so here is a summary."],
};

/** Tables this page has seen talking. Their card is brought into view once, as it appears; opening a table that
 *  ended earlier starts at its top instead of jumping down to the card. */
const talking = new Set<string>();
/** The same tables, kept: only a talk this page watched is asked about its length, not an old one opened again. */
const watched = new Set<string>();
export const markTalking = (id: string) => { talking.add(id); watched.add(id); };
export const justEnded = (id: string) => talking.has(id);

/** The end of one round, the way YES AND's Sage closes a session: what the table found so far, then
 *  "go on?". Going on starts a new round on the same table; finishing ends it. Saying something also goes on.
 *  final: the table has ended; the same summary and insights stay, and the user picks once more: go on at this
 *  table, or finish (settled: the card then just says the talk is over; a message still reopens it). */
export function Concluded({ session, busy = false, motionOff, onContinue, onFinish, onLength, final = false, settled = false }: {
  session: Session; busy?: boolean; motionOff: boolean; onContinue?: () => void; onFinish?: () => void; onLength?: (vote: { answer: LengthAnswer; at: number }) => void; final?: boolean; settled?: boolean;
}) {
  const box = useRef<HTMLElement>(null);
  const outcome = session.outcome;
  const cause = CAUSE[session.engine?.concluded || ""] || CAUSE.confidence;
  const pending = !!session.outcomePending;
  const highlights = (outcome?.highlights || []).slice(0, 3);
  const open = (outcome?.open || []).map(o => o.replace(/^T\d+\s+/, "")).slice(0, 2);
  const steps = (outcome?.next_steps || []).slice(0, 2);
  const insights = (outcome?.insights || []).slice(0, 3);

  useEffect(() => {
    if (!justEnded(session.id)) return;
    const t = setTimeout(() => { talking.delete(session.id); box.current?.scrollIntoView({ block: "nearest", behavior: motionOff ? "auto" : "smooth" }); }, 260);
    return () => clearTimeout(t);
  }, [session.id, motionOff]);

  return (
    <section ref={box} className="concluded" aria-label={final ? tr('오늘 이야기 정리', 'Summary of this talk') : tr('이번 이야기 정리', 'Summary of this round')} aria-busy={pending}>
      {!final && <p className="concluded-cause">{tr(cause[0], cause[1])}</p>}
      <h3>{final ? tr('오늘 이야기 정리', 'What this talk found') : tr('여기까지 정리했어요', 'Here is where the table got to')}</h3>
      {pending ? <p className="concluded-wait">{tr('정리하는 중이에요…', 'Writing the summary…')}</p> : outcome ? (
        <div className="concluded-body">
          {insights.length ? (
            <div className="concluded-insights">
              <p className="concluded-label"><Lightbulb size={15} aria-hidden="true" />{tr('인사이트', 'Insights')}</p>
              <ul>{insights.map((t, i) => <li key={i}>{t}</li>)}</ul>
            </div>
          ) : null}
          {outcome.deliverable ? <p className="concluded-main">{outcome.deliverable}</p> : null}
          {!outcome.deliverable && highlights.length ? (
            <ul>{highlights.map((h, i) => <li key={i}><b>{h.name}</b> {h.text}</li>)}</ul>
          ) : null}
          {steps.length ? <div className="concluded-sub"><b>{tr('다음에 해 볼 것', 'Next')}</b><ul>{steps.map((s, i) => <li key={i}>{s}</li>)}</ul></div> : null}
          {open.length ? <div className="concluded-sub"><b>{tr('아직 정할 것', 'Still open')}</b><ul>{open.map((o, i) => <li key={i}>{o}</li>)}</ul></div> : null}
        </div>
      ) : null}
      {final && !settled && onContinue && <>
        <p className="concluded-ask">{tr('이 대화를 이어서 할까요, 여기서 마칠까요?', 'Go on with this talk, or finish here?')}</p>
        <div className="concluded-actions">
          <button type="button" className="primary" disabled={busy} onClick={onContinue}><Play size={14} />{tr('이어서 대화하기', 'Go on talking')}</button>
          <button type="button" disabled={busy} onClick={onFinish}><Flag size={14} />{tr('마치기', 'Finish')}</button>
        </div>
      </>}
      {final && settled && (
        <p className="concluded-done"><Check size={14} aria-hidden="true" />{tr('대화를 마쳤어요. 메시지를 보내면 언제든 다시 이어갈 수 있어요.', 'This talk is finished. Send a message any time to pick it up again.')}</p>
      )}
      {!final && <>
        <p className="concluded-ask">{tr('더 이어갈까요? 새 방향을 말해도 이어가요.', 'Keep going? You can also just say a new direction.')}</p>
        <div className="concluded-actions">
          <button type="button" className="primary" disabled={busy} onClick={onContinue}><Play size={14} />{tr('더 이어가기', 'Keep going')}</button>
          <button type="button" disabled={busy} onClick={onFinish}><Flag size={14} />{tr('여기서 마무리', 'Finish here')}</button>
        </div>
      </>}
      {onLength && !pending && (!final || watched.has(session.id) || session.lengthVote) && <LengthAsk session={session} onAnswer={onLength} />}
    </section>
  );
}
