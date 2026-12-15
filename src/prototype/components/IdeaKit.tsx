import { useState } from "react";
import { Check, ClipboardCopy, CornerUpLeft, Download, ListPlus, PencilLine, Plus, Sparkles, Star, Trash2, X } from "lucide-react";
import { speakerName, type Idea, type Outcome, type Session } from "../data/model";
import { errorText, requestOutcome } from "../data/engine";
import { FriendAvatar } from "./FriendAvatar";
import { tr } from '../i18n';

// Research-informed idea/notes tools (see design/research/IDEAS-NOTES-2026-12-04.md):
// capture without leaving the conversation, converge by picking, keep speaker attribution.

export type IdeaActions = {
  onAdd: (text: string) => void;
  onPick: (id: string) => void;
  onEdit: (id: string, text: string) => void;
  onDelete: (id: string) => void;
  onJump?: (idea: Idea) => void;
};



/** Picked ideas first, otherwise keep newest-first storage order. */
export const sortIdeas = (ideas: Idea[]) =>
  [...ideas].sort((a, b) => Number(!!b.picked) - Number(!!a.picked));

export function IdeaQuickAdd({ onAdd, id }: { onAdd: (text: string) => void; id: string }) {
  const [text, setText] = useState("");
  const submit = () => {
    const value = text.trim();
    if (!value) return;
    onAdd(value);
    setText("");
  };
  return (
    <form className="idea-quick-add" onSubmit={(e) => { e.preventDefault(); submit(); }}>
      <label htmlFor={id} className="sr-only">{tr('새 아이디어','New idea')}</label>
      <input id={id} value={text} maxLength={500} placeholder={tr('아이디어 추가','Add an idea')} onChange={(e) => setText(e.target.value)} />
      <button type="submit" className="icon-action" disabled={!text.trim()} aria-label={tr('아이디어 추가','Add an idea')} title={tr('추가','Add')}>
        <Plus size={17} />
      </button>
    </form>
  );
}

export function IdeaItem({ idea, me, actions, context }: { idea: Idea; me: string; actions: IdeaActions; context?: string }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(idea.text);
  const who = idea.speaker ? speakerName(idea.speaker, me) : "";
  const finish = (save: boolean) => {
    if (save && draft.trim() && draft.trim() !== idea.text) actions.onEdit(idea.id, draft.trim());
    if (!save) setDraft(idea.text);
    setEditing(false);
  };
  return (
    <article className={`idea-item ${idea.picked ? "is-picked" : ""}`}>
      {idea.speaker ? <span className="idea-avatar" title={who}><FriendAvatar id={idea.speaker} /></span> : <span className="idea-dot" aria-hidden="true" />}
      <div className="idea-body">
        {context && <small className="idea-context">{context}</small>}
        {editing ? (
          <textarea
            autoFocus
            aria-label={tr('아이디어 수정','Edit idea')}
            value={draft}
            maxLength={2000}
            rows={3}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); finish(true); }
              if (e.key === "Escape") finish(false);
            }}
          />
        ) : (
          <p>{idea.text}</p>
        )}
        <div className="idea-actions">
          {editing ? (
            <>
              <button type="button" className="icon-action" onClick={() => finish(true)} aria-label={tr('수정 저장','Save edit')} title={tr('저장','Save')}><Check size={15} /></button>
              <button type="button" className="icon-action" onClick={() => finish(false)} aria-label={tr('수정 취소','Cancel edit')} title={tr('취소','Cancel')}><X size={15} /></button>
            </>
          ) : (
            <>
              <button type="button" className="icon-action star" aria-pressed={!!idea.picked} onClick={() => actions.onPick(idea.id)}
                aria-label={idea.picked ? tr('고른 아이디어에서 빼기','Unpick this idea') : tr('이 아이디어 고르기','Pick this idea')} title={idea.picked ? tr('고름','Picked') : tr('고르기','Pick')}>
                <Star size={15} />
              </button>
              <button type="button" className="icon-action" onClick={() => { setDraft(idea.text); setEditing(true); }} aria-label={tr('아이디어 수정','Edit idea')} title={tr('수정','Edit')}><PencilLine size={15} /></button>
              {actions.onJump && idea.messageId && (
                <button type="button" className="icon-action" onClick={() => actions.onJump!(idea)} aria-label={tr('원래 대화로 이동','Go to the original chat')} title={tr('원래 대화','Original chat')}><CornerUpLeft size={15} /></button>
              )}
              <button type="button" className="icon-action danger" onClick={() => actions.onDelete(idea.id)} aria-label={tr('아이디어 삭제','Delete idea')} title={tr('삭제','Delete')}><Trash2 size={15} /></button>
            </>
          )}
        </div>
      </div>
    </article>
  );
}

/** Markdown recap: highlights (picked) first, then the rest, then free notes. */
export function recapMarkdown(session: Session, ideas: Idea[], me: string) {
  const line = (i: Idea) => `- ${i.text.replace(/\s+/g, " ")}${i.speaker ? ` — ${speakerName(i.speaker, me)}` : ""}`;
  const picked = ideas.filter((i) => i.picked), rest = ideas.filter((i) => !i.picked);
  const parts = [`# ${session.topic}`, `_${new Date(session.created).toLocaleDateString("ko-KR")}_`];
  const outcome = session.outcome?.text?.trim();
  if (outcome && !session.notes.includes(outcome)) parts.push(tr('## 대화 결과','## Chat result'), outcome);
  if (picked.length) parts.push(tr('## 고른 아이디어','## Picked ideas'), picked.map(line).join("\n"));
  if (rest.length) parts.push(tr('## 다른 아이디어','## Other ideas'), rest.map(line).join("\n"));
  if (session.notes.trim()) parts.push(tr('## 메모','## Notes'), session.notes.trim());
  return parts.join("\n\n") + "\n";
}

export function NotesTab({ session, ideas, me, onNote, notify }: {
  session: Session; ideas: Idea[]; me: string; onNote: (v: string) => void; notify: (v: string) => void;
}) {
  const picked = ideas.filter((i) => i.picked);
  const [fetched, setFetched] = useState<Outcome | null>(null);
  const [busy, setBusy] = useState(false);
  const outcome = fetched && (fetched.upto_turn >= (session.outcome?.upto_turn ?? 0)) ? fetched : session.outcome;
  const tableId = session.engine?.id;
  const assemble = async () => {
    if (!tableId) return;
    setBusy(true);
    try { setFetched(await requestOutcome(tableId)); }
    catch (error) { notify(errorText(error)); }
    finally { setBusy(false); }
  };
  const insertOutcome = () => {
    if (!outcome?.text) return;
    onNote((session.notes.trim() ? session.notes.replace(/\s*$/, "\n\n") : "") + outcome.text + "\n");
    notify(tr('대화 결과를 메모에 넣었어요.','Added the chat result to your notes.'));
  };
  const insertPicked = () => {
    const block = picked.map((i) => `- ${i.text.replace(/\s+/g, " ")}`).join("\n");
    onNote((session.notes.trim() ? session.notes.replace(/\s*$/, "\n\n") : "") + block + "\n");
    notify(tr('고른 아이디어를 메모에 넣었어요.','Added the picked ideas to your notes.'));
  };
  const copy = async () => {
    try { await navigator.clipboard.writeText(recapMarkdown(session, ideas, me)); notify(tr('요약을 복사했어요.','Summary copied.')); }
    catch { notify(tr('복사하지 못했어요. 저장 버튼을 사용해 주세요.','Could not copy. Please use the save button.')); }
  };
  const download = () => {
    const url = URL.createObjectURL(new Blob([recapMarkdown(session, ideas, me)], { type: "text/markdown;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `${session.topic.replace(/[\\/:*?"<>|]+/g, " ").trim().slice(0, 60) || "bstom"}.md`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  const working = busy || !!session.outcomePending;
  return (
    <>
      {tableId && (
        <section className="outcome-panel" aria-label={tr('대화 결과','Chat result')} aria-busy={working}>
          <div className="notes-toolbar">
            <strong className="outcome-title">{tr('대화 결과','Chat result')}</strong>
            <button type="button" className="icon-action" disabled={working} onClick={() => void assemble()} aria-label={tr('대화 결과 정리','Write up the result')} title={tr('지금까지의 대화로 결과 정리','Write up a result from the chat so far')}><Sparkles size={17} /></button>
            <button type="button" className="icon-action" disabled={!outcome?.text} onClick={insertOutcome} aria-label={tr('결과를 메모에 넣기','Add result to notes')} title={tr('결과를 메모에 넣기','Add result to notes')}><ListPlus size={17} /></button>
          </div>
          {working ? <p className="outcome-text">{tr('정리하는 중이에요…','Writing it up…')}</p>
            : outcome?.text ? <div className="outcome-text">{outcome.text}</div>
            : <p className="outcome-text muted">{tr('대화가 끝나면 요청한 결과물이 여기에 정리돼요.','When the chat ends, what you asked for is written up here.')}</p>}
        </section>
      )}
      <div className="notes-toolbar" role="toolbar" aria-label={tr('메모 도구','Note tools')}>
        <button type="button" className="icon-action" disabled={!picked.length} onClick={insertPicked} aria-label={tr('고른 아이디어 넣기','Add picked ideas')} title={tr('고른 아이디어 넣기','Add picked ideas')}><ListPlus size={17} /></button>
        <button type="button" className="icon-action" onClick={() => void copy()} aria-label={tr('요약 복사','Copy summary')} title={tr('요약 복사','Copy summary')}><ClipboardCopy size={17} /></button>
        <button type="button" className="icon-action" onClick={download} aria-label={tr('마크다운으로 저장','Save as Markdown')} title={tr('마크다운 저장','Save as Markdown')}><Download size={17} /></button>
      </div>
      <label htmlFor="session-notes" className="sr-only">{tr('메모','Notes')}</label>
      <textarea id="session-notes" className="notes-input" value={session.notes} maxLength={10000} onChange={(e) => onNote(e.target.value)} placeholder={tr('메모','Notes')} />
    </>
  );
}
