import { useState, type FormEvent } from "react";
import { Bug, Heart, Lightbulb, Send } from "lucide-react";
import { errorText, request } from "../data/engine";
import { asset } from "../data/model";
import { tr } from '../i18n';

const KINDS = [
  { id: "good", label: tr('좋았어요','Liked it'), icon: Heart },
  { id: "idea", label: tr('이랬으면 해요','A wish'), icon: Lightbulb },
  { id: "bug", label: tr('이상해요','Something’s off'), icon: Bug },
] as const;

/** A note to the operator. Saved on the server (data/feedback.jsonl) and read only in developer mode. */
export function FeedbackPage({ notify }: { notify: (v: string) => void }) {
  const [kind, setKind] = useState<string>("idea");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!text.trim() || busy) return;
    setBusy(true);
    try { await request("/api/feedback", { text: text.trim(), kind }); setSent(true); setText(""); }
    catch (error) { notify(errorText(error)); }
    finally { setBusy(false); }
  }
  return (
    <div className="page feedback-page">
      <section className="feedback-card" aria-labelledby="feedback-title">
        <img className="feedback-art" src={asset("branding/bstom-logo.webp")} alt="" />
        <h1 id="feedback-title">{tr('BSTOM에 한마디 남겨 주세요','Leave a note for BSTOM')}</h1>
        <p className="feedback-lead">{tr('좋았던 점, 아쉬웠던 점, 이상하게 움직인 곳 뭐든 괜찮아요. 남겨 주신 말은 운영자가 하나하나 읽고 다음 업데이트에 반영할게요.','What you liked, what fell short, anything that acted oddly. The operator reads every note and uses it in the next update.')}</p>
        {sent ? (
          <div className="feedback-done" role="status">
            <strong>{tr('고마워요! 잘 전달됐어요.','Thank you! It was sent.')}</strong>
            <span>{tr('민트·보라·핑크도 같이 읽어 볼게요.','Mint, Violet and Pink will read it too.')}</span>
            <button type="button" className="feedback-again" onClick={() => setSent(false)}>{tr('하나 더 보내기','Send another')}</button>
          </div>
        ) : (
          <form onSubmit={submit}>
            <div className="feedback-kinds" role="radiogroup" aria-label={tr('의견 종류','Kind of feedback')}>
              {KINDS.map(({ id, label, icon: Icon }) => (
                <button key={id} type="button" role="radio" aria-checked={kind === id} className={`feedback-kind is-${id}`} onClick={() => setKind(id)}>
                  <Icon size={15} />{label}
                </button>
              ))}
            </div>
            <label htmlFor="feedback-text" className="sr-only">{tr('의견','Feedback')}</label>
            <textarea id="feedback-text" className="feedback-text" value={text} maxLength={2000} rows={6}
              onChange={e => setText(e.target.value)}
              placeholder={kind === "bug" ? tr('어디서 무엇을 눌렀을 때 어떻게 됐는지 적어 주시면 금방 찾을 수 있어요.','Tell us where you clicked what and what happened, and we can find it fast.') : kind === "good" ? tr('어떤 순간이 좋았는지 들려주세요.','Tell us which moment you liked.') : tr('이런 기능이 있으면 좋겠다, 이렇게 바뀌면 좋겠다 하는 걸 적어 주세요.','Tell us a feature you’d like or something you’d change.')} />
            <div className="feedback-foot">
              <span>{text.length}/2000 · {tr('이름·연락처 같은 개인정보는 적지 않아도 돼요','No need to include personal details like names or contacts')}</span>
              <button type="submit" className="feedback-send" disabled={busy || !text.trim()}><Send size={15} />{busy ? tr('보내는 중…','Sending…') : tr('보내기','Send')}</button>
            </div>
          </form>
        )}
      </section>
    </div>
  );
}
