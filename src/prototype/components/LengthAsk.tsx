import { useState } from "react";
import { errorText, request } from "../data/engine";
import type { LengthAnswer, Session } from "../data/model";
import { tr } from "../i18n";

const ANSWERS: [LengthAnswer, string, string][] = [
  ["short", "짧았어요", "Too short"],
  ["right", "딱 좋아요", "Just right"],
  ["long", "길었어요", "Too long"],
];

/** How many lines the friends have said: which round of the table an answer belongs to. */
export const friendLines = (session: Session) => session.messages.filter(m => m.speaker !== "user" && m.text.trim()).length;

/** One tap on the end card: was the talk too short, right or too long? Optional, and asked once per table: after an
 *  answer, later rounds do not ask again. While the same round is on screen the answer stays and can be changed. */
export function LengthAsk({ session, onAnswer }: { session: Session; onAnswer: (vote: { answer: LengthAnswer; at: number }) => void }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const at = friendLines(session), vote = session.lengthVote;
  if (!at || !session.engine || (vote && vote.at !== at)) return null;
  const send = async (answer: LengthAnswer) => {
    if (busy || vote?.answer === answer) return;
    setBusy(true); setProblem("");
    try { await request(`/api/sessions/${session.engine!.id}/length`, { answer }); onAnswer({ answer, at }); }
    catch (error) { setProblem(errorText(error)); }
    finally { setBusy(false); }
  };
  return (
    <div className="length-ask">
      <span className="length-ask-q" id="length-ask-q">{tr("대화 길이는 어땠나요?", "How was the length of this talk?")}</span>
      <div className="length-ask-row" role="group" aria-labelledby="length-ask-q">
        {ANSWERS.map(([id, ko, en]) => (
          <button key={id} type="button" aria-pressed={vote?.answer === id} aria-disabled={busy} onClick={() => void send(id)}>{tr(ko, en)}</button>
        ))}
      </div>
      <span className="length-ask-note" role="status">{problem || (vote ? tr("고마워요! 다음 대화 길이를 맞추는 데 쓸게요.", "Thanks! This helps us set how long talks run.") : "")}</span>
    </div>
  );
}
