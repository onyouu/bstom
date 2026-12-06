"""Apply the v21 result-assembly change to a BSTOM checkout (idempotent, keeps CRLF/LF as found).

    python tools/apply_v21.py <repo root>
"""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")


def edit(rel, old, new, count=1):
    path = ROOT / rel
    raw = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    if new in text:
        return  # already applied
    if text.count(old) != count:
        raise SystemExit(f"{rel}: expected {count} match(es) for:\n{old[:200]}")
    text = text.replace(old, new)
    path.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))


# ---------------------------------------------------------------- config
edit("bstom/config.py", 'APP_REVISION = "minimal-openrouter-v20"', 'APP_REVISION = "minimal-openrouter-v21"')
edit("bstom/config.py", """    max_output_tokens: int = Field(256, ge=64, le=2048)
""", """    max_output_tokens: int = Field(256, ge=64, le=2048)
    # A capped line finishes its first sentence (up to max_speech_chars) instead of ending in "…".
    speech_finish_sentence: bool = True
    # One extra model call when the table ends on its message/time limit writes the user's result.
    result_on_end: bool = True
    result_max_output_tokens: int = Field(1500, ge=256, le=8192)
""")

# ---------------------------------------------------------------- variety
edit("bstom/variety.py", '''def tidy_cut(text, minimum=8):''', '''def has_sentence_end(text, minimum=8):
    return any(m.end() >= minimum for m in _END.finditer(text.rstrip()))


def tidy_cut(text, minimum=8):''')

# ---------------------------------------------------------------- engine
edit("bstom/engine.py", "from .variety import DRIFT, drift_fit, tidy_cut, turn_shape",
     "from .variety import DRIFT, drift_fit, has_sentence_end, tidy_cut, turn_shape\n"
     "from .outcome import Ledger, assemble_messages, fallback_outcome, finish_outcome, task_view")
edit("bstom/engine.py", """        self.started = time.monotonic()
        self.paused_at = None
        directory""", """        self.started = time.monotonic()
        self.paused_at = None
        self.end_reason = None
        self.outcome = None
        self.outcome_task = None
        self.outcome_lock = asyncio.Lock()
        self._ledger_key, self._ledger = None, None
        directory""")
edit("bstom/engine.py", """                "call_limit": self.settings.session_max_calls,
""", """                "call_limit": self.settings.session_max_calls,
                "end_reason": self.end_reason,
                "outcome": self.outcome,
                "outcome_pending": bool(self.outcome_task and not self.outcome_task.done()),
""")
edit("bstom/engine.py", """                "user_questions": self.user_questions(),
                "message_count": len(self.messages),""", """                "user_questions": self.user_questions(),
                "task": task_view(self.ledger()),
                "message_count": len(self.messages),""")
edit("bstom/engine.py", """    def user_questions(self, limit=8):""", """    def ledger(self):
        \"\"\"Request, explicit conditions and line links, recomputed from published lines (no model call).\"\"\"
        lines = [m for m in self.messages if m.text]
        key = (len(lines), len(lines[-1].text) if lines else 0, self.topic)
        if key != self._ledger_key:
            self._ledger = Ledger([{"speaker": m.speaker, "name": m.name, "text": m.text} for m in lines], topic=self.topic)
            self._ledger_key = key
        return self._ledger

    async def assemble_result(self):
        \"\"\"Write what the user can take away from the table. One model call at most; never adds dialogue.\"\"\"
        async with self.outcome_lock:
            ledger = self.ledger()
            upto = ledger.lines[-1]["turn"] if ledger.lines else 0
            if self.outcome and self.outcome.get("source") == "model" and self.outcome.get("upto_turn") == upto:
                return self.outcome
            reason = self.end_reason or ""
            if not hasattr(self.provider, "complete"):
                outcome = fallback_outcome(ledger, reason)
            else:
                self.emit("outcome_started", upto_turn=upto)
                try:
                    raw = await self.provider.complete(assemble_messages(ledger, reason), self, kind="result",
                                                       max_tokens=self.settings.result_max_output_tokens)
                    outcome = finish_outcome(ledger, raw, reason)
                except asyncio.CancelledError:
                    raise
                except BudgetExceeded:
                    outcome = fallback_outcome(ledger, reason, "호출 한도에 닿아 대화에서 바로 찾은 내용만 보여요.")
                except Exception:
                    outcome = fallback_outcome(ledger, reason, "결과 정리를 만들지 못해 대화에서 바로 찾은 내용만 보여요.")
            self.outcome = outcome
            self.emit("outcome_ready", outcome=outcome)
            self.save()
            return outcome

    def user_questions(self, limit=8):""")
edit("bstom/engine.py", """            limit = min(self.settings.max_speech_chars, shape["cap"])
""", """            limit = min(self.settings.max_speech_chars, shape["cap"])
            # Past the shape's length a line may only finish the sentence it is in, never start another.
            hard = max(limit, self.settings.max_speech_chars) if self.settings.speech_finish_sentence else limit
""")
edit("bstom/engine.py", """                        chunk = chunk[:max(0, limit - len(message.text))]""",
     """                        chunk = chunk[:max(0, hard - len(message.text))]""")
edit("bstom/engine.py", """                        if len(message.text) >= limit:
                            capped = True
                            break""", """                        if len(message.text) >= limit and (len(message.text) >= hard or has_sentence_end(message.text)):
                            capped = True
                            break""")
edit("bstom/engine.py", """            self.interrupt_reason = reason
            self.status = "ended"
            self.epoch += 1
            await self.cancel_loops()
            await self.cancel_speech("end")
            for agent in self.agents:
                self.state(agent, State.IDLE)
            self.emit("session_ended", reason=reason, calls=self.calls)
            self.save()""", """            self.interrupt_reason = reason
            self.status = "ended"
            self.end_reason = reason
            self.epoch += 1
            await self.cancel_loops()
            await self.cancel_speech("end")
            for agent in self.agents:
                self.state(agent, State.IDLE)
            self.emit("session_ended", reason=reason, calls=self.calls)
            # What is already on the table is kept even if no model call follows.
            self.outcome = fallback_outcome(self.ledger(), reason)
            if self.settings.result_on_end and reason in ("message_budget", "time_budget") and hasattr(self.provider, "complete"):
                self.outcome_task = asyncio.create_task(self.assemble_result(), name=f"{self.id}:outcome")
            self.save()""")

# ---------------------------------------------------------------- providers
edit("bstom/llm.py", """    async def stream(self, agent, view, decision, session):
        try:
            messages = speech_messages(agent, view, decision)
            async with self.gate.call(session, self.estimate(messages)) as reservation:
                async with self.client.stream("POST", self.settings.llm_base_url.rstrip("/") + "/chat/completions",""",
     """    async def complete(self, messages, session, kind="result", max_tokens=None):
        \"\"\"One non-streaming JSON answer for the table's result; not used for dialogue.\"\"\"
        if hasattr(session, "call_counts"):
            session.call_counts.setdefault(kind, 0)
        body = self.payload(messages, decision=True)
        for key in ("max_completion_tokens", "max_tokens"):
            if key in body and max_tokens:
                body[key] = max_tokens
        body["temperature"] = 0.4
        try:
            async with self.gate.call(session, self.estimate(messages), kind=kind) as reservation:
                response = await self.client.post(self.settings.llm_base_url.rstrip("/") + "/chat/completions",
                                                  headers=self.headers(), json=body, timeout=90)
                self.check(response)
                result = response.json()
                usage = result.get("usage", {}).get("total_tokens")
                if isinstance(usage, int) and usage >= 0:
                    reservation[1] = usage
                report_usage(session, None, kind, result.get("usage"))
                return result["choices"][0]["message"]["content"]
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError("invalid_response" if not isinstance(exc, httpx.HTTPError) else "network_error") from None

    async def stream(self, agent, view, decision, session):
        try:
            messages = speech_messages(agent, view, decision)
            async with self.gate.call(session, self.estimate(messages)) as reservation:
                async with self.client.stream("POST", self.settings.llm_base_url.rstrip("/") + "/chat/completions",""")
edit("bstom/llm.py", """    async def decide(self, agent, view, session):
        try:
            messages = decision_messages(agent, view)
            async with self.gate.call(session, self.estimate(messages), kind="decision") as reservation:
                response = await self.client.post(self.endpoint("generateContent"), headers=self.headers(),""",
     """    async def complete(self, messages, session, kind="result", max_tokens=None):
        if hasattr(session, "call_counts"):
            session.call_counts.setdefault(kind, 0)
        body = self.payload(messages)
        body["generationConfig"].update(responseMimeType="application/json", temperature=0.4)
        if max_tokens:
            body["generationConfig"]["maxOutputTokens"] = max_tokens
        try:
            async with self.gate.call(session, self.estimate(messages), kind=kind) as reservation:
                response = await self.client.post(self.endpoint("generateContent"), headers=self.headers(),
                                                  json=body, timeout=90)
                self.check(response)
                return self.content(response.json(), reservation)
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError("network_error" if isinstance(exc, httpx.HTTPError) else "invalid_response") from None

    async def decide(self, agent, view, session):
        try:
            messages = decision_messages(agent, view)
            async with self.gate.call(session, self.estimate(messages), kind="decision") as reservation:
                response = await self.client.post(self.endpoint("generateContent"), headers=self.headers(),""")
edit("bstom/jev.py", """    async def stream(self, agent, view, decision, session):
        async for chunk in self.speech.stream(agent, view, decision, session):
            yield chunk""", """    async def stream(self, agent, view, decision, session):
        async for chunk in self.speech.stream(agent, view, decision, session):
            yield chunk

    async def complete(self, messages, session, **kwargs):
        return await self.speech.complete(messages, session, **kwargs)""")

# ---------------------------------------------------------------- prompts
edit("bstom/prompts.py", """    parts.append(f"이제 {agent.name}(ID: {agent.id})의 말만 한 번 이어줘. 이름표·인용·해설 없이 실제로 할 말만.")""",
     """    task = view.get("task") or {}
    hints = []
    if task.get("conditions"):
        hints.append("지켜야 할 조건: " + " / ".join(task["conditions"])
                     + ". 작품을 쓰는 중이면 다음 문장을 실제로 쓰고, 조건 위반을 짚을 땐 어긴 단어를 정확히 짚어.")
    if task.get("earlier_ideas"):
        hints.append("task.earlier_ideas에 쓸 만한 부분이 있으면 구체적으로 바꿔 써도 돼. 이미 반박된 안을 다시 꺼낼 땐 무엇이 달라졌는지 밝혀.")
    if task.get("unverified_numbers"):
        hints.append("확인하지 못한 시각·날짜·수치는 사실처럼 말하지 말고, 무엇을 확인하면 되는지 말해.")
    if hints:
        parts.append("이번 요청에서:\\n" + "\\n".join(f"- {line}" for line in hints))
    parts.append(f"이제 {agent.name}(ID: {agent.id})의 말만 한 번 이어줘. 이름표·인용·해설 없이 실제로 할 말만.")""")

# ---------------------------------------------------------------- API
edit("bstom/app.py", """@app.post("/api/sessions/{session_id}/{action}")""", """@app.post("/api/sessions/{session_id}/result")
async def result(session_id: str, request: Request):
    \"\"\"The user's take-away for this table; assembled once per new line, never adds dialogue.\"\"\"
    if session_id in sessions or visitor(request) != "local":
        return await get_session(session_id, visitor(request)).assemble_result()
    saved = await history(session_id, request)
    if saved.get("outcome"):
        return saved["outcome"]
    from .outcome import Ledger, fallback_outcome
    lines = [{"speaker": m["speaker"], "name": m["name"], "text": m["text"]} for m in saved.get("messages", []) if m.get("text")]
    return fallback_outcome(Ledger(lines, topic=saved.get("topic", "")), saved.get("end_reason") or "archived")


@app.post("/api/sessions/{session_id}/{action}")""")

# ---------------------------------------------------------------- evaluation runs keep the visible result
edit("tools/evalloop.py", """        else:
            snap = c.post(f"/api/sessions/{sid}/end", json={}).raise_for_status().json()
    lines = [{"speaker": m["speaker"], "text": m["text"]} for m in snap["messages"]]
    return sid, snap.get("end_reason") or snap.get("status"), lines""", """        else:
            c.post(f"/api/sessions/{sid}/end", json={}).raise_for_status()
            snap = c.get(f"/api/sessions/{sid}").raise_for_status().json()
        settle = time.monotonic() + 120  # the result call starts when the table ends on its limit
        while snap.get("outcome_pending") and time.monotonic() < settle:
            time.sleep(3)
            snap = c.get(f"/api/sessions/{sid}").raise_for_status().json()
    lines = [{"speaker": m["speaker"], "text": m["text"]} for m in snap["messages"]]
    return sid, snap.get("end_reason") or snap.get("status"), lines, snap.get("outcome")""")
edit("tools/evalloop.py", """        sid, reason, lines = play(args, item["prompt"])""", """        sid, reason, lines, outcome = play(args, item["prompt"])""")
edit("tools/evalloop.py", """    record = {"label": args.label, "item": item, "session_id": sid, "settings": setup, "ended": reason, "lines": lines}""",
     """    record = {"label": args.label, "item": item, "session_id": sid, "settings": setup, "ended": reason, "lines": lines,
              "outcome": outcome}""")
edit("tools/evalloop.py", """            f"> 성공 지표: {item['indicators']['success']}\\n>\\n> 실패 지표: {item['indicators']['failure']}\\n\\n{talk}\\n")""",
     """            f"> 성공 지표: {item['indicators']['success']}\\n>\\n> 실패 지표: {item['indicators']['failure']}\\n\\n{talk}\\n"
            + (f"\\n**결과 화면** (`{d['outcome'].get('source')}`)\\n\\n{d['outcome'].get('text', '')}\\n" if d.get("outcome") else ""))""")
# ---------------------------------------------------------------- browser: show the result in the existing Notes tab
edit("src/prototype/data/model.ts", """ renamed?:boolean};""", """ renamed?:boolean;
 /** The table's take-away written by the server (see bstom/outcome.py); shown in the Notes tab and the recap. */
 outcome?:Outcome|null; outcomePending?:boolean};
export type Outcome = {source:string; status:string; upto_turn:number; end_reason?:string|null; text:string;
 checks?:{constraint:string; outcome:string; scope?:string; evidence:string}[]};""")
edit("src/prototype/data/engine.ts", "import type {AgentId, Drift, Message, PastId, Session, Store} from './model';",
     "import type {AgentId, Drift, Message, Outcome, PastId, Session, Store} from './model';")
edit("src/prototype/data/engine.ts", "awaiting_user?:boolean;waiting_for_start?:boolean;drift?:Drift};",
     "awaiting_user?:boolean;waiting_for_start?:boolean;drift?:Drift;outcome?:Outcome|null;outcome_pending?:boolean;end_reason?:string|null};")
edit("src/prototype/data/engine.ts", """    messages:snapshot.messages.map(message).filter((m):m is Message=>!!m),notes:existing?.notes||'',step:snapshot.messages.length,""",
     """    messages:snapshot.messages.map(message).filter((m):m is Message=>!!m),notes:existing?.notes||'',step:snapshot.messages.length,
    outcome:snapshot.outcome??existing?.outcome??null,outcomePending:!!snapshot.outcome_pending,""")
edit("src/prototype/data/engine.ts", """  return {...session,engine,messages,topic:event.type==='session_updated'?data.topic:session.topic};""",
     """  const outcome=event.type==='outcome_ready'?data.outcome:session.outcome;
  const outcomePending=event.type==='outcome_started'?true:event.type==='outcome_ready'?false:session.outcomePending;
  return {...session,engine,messages,outcome,outcomePending,topic:event.type==='session_updated'?data.topic:session.topic};""")
edit("src/prototype/data/engine.ts", """export async function sendUserMessage(""", """/** Ask the server to (re)write the table's result; it never adds dialogue. */
export const requestOutcome=(id:string)=>request<Outcome>(`/api/sessions/${id}/result`,{});
export async function sendUserMessage(""")
edit("src/prototype/components/IdeaKit.tsx", """import { Check, ClipboardCopy, CornerUpLeft, Download, ListPlus, PencilLine, Plus, Star, Trash2, X } from "lucide-react";
import { speakerName, type Idea, type Session } from "../data/model";""", """import { Check, ClipboardCopy, CornerUpLeft, Download, ListPlus, PencilLine, Plus, Sparkles, Star, Trash2, X } from "lucide-react";
import { speakerName, type Idea, type Outcome, type Session } from "../data/model";
import { errorText, requestOutcome } from "../data/engine";""")
edit("src/prototype/components/IdeaKit.tsx", """  const parts = [`# ${session.topic}`, `_${new Date(session.created).toLocaleDateString("ko-KR")}_`];
""", """  const parts = [`# ${session.topic}`, `_${new Date(session.created).toLocaleDateString("ko-KR")}_`];
  const outcome = session.outcome?.text?.trim();
  if (outcome && !session.notes.includes(outcome)) parts.push("## 대화 결과", outcome);
""")
edit("src/prototype/components/IdeaKit.tsx", """  const picked = ideas.filter((i) => i.picked);
  const insertPicked = () => {""", """  const picked = ideas.filter((i) => i.picked);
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
    onNote((session.notes.trim() ? session.notes.replace(/\\s*$/, "\\n\\n") : "") + outcome.text + "\\n");
    notify("대화 결과를 메모에 넣었어요.");
  };
  const insertPicked = () => {""")
edit("src/prototype/components/IdeaKit.tsx", """  return (
    <>
      <div className="notes-toolbar" role="toolbar" aria-label="메모 도구">""", """  const working = busy || !!session.outcomePending;
  return (
    <>
      {tableId && (
        <section className="outcome-panel" aria-label="대화 결과" aria-busy={working}>
          <div className="notes-toolbar">
            <strong className="outcome-title">대화 결과</strong>
            <button type="button" className="icon-action" disabled={working} onClick={() => void assemble()} aria-label="대화 결과 정리" title="지금까지의 대화로 결과 정리"><Sparkles size={17} /></button>
            <button type="button" className="icon-action" disabled={!outcome?.text} onClick={insertOutcome} aria-label="결과를 메모에 넣기" title="결과를 메모에 넣기"><ListPlus size={17} /></button>
          </div>
          {working ? <p className="outcome-text">정리하는 중이에요…</p>
            : outcome?.text ? <div className="outcome-text">{outcome.text}</div>
            : <p className="outcome-text muted">대화가 끝나면 요청한 결과물이 여기에 정리돼요.</p>}
        </section>
      )}
      <div className="notes-toolbar" role="toolbar" aria-label="메모 도구">""")
edit("src/prototype/minimal.css", """.notes-toolbar {display:flex;gap:4px;justify-content:flex-end;margin-bottom:6px;}""",
     """.notes-toolbar {display:flex;gap:4px;justify-content:flex-end;margin-bottom:6px;}
.outcome-panel {margin-bottom:12px;padding-bottom:10px;border-bottom:1px solid rgba(0,0,0,.08);}
.outcome-panel .notes-toolbar {align-items:center;}
.outcome-title {margin-right:auto;font-size:14px;}
.outcome-text {white-space:pre-wrap;font-size:14px;line-height:1.7;max-height:320px;overflow:auto;margin:0;}
.outcome-text.muted {opacity:.6;}""")
edit("tests/frontend/engine.test.mjs", """  assert.match(markup,/aria-checked="true"[^>]*>파고들기</);
});""", """  assert.match(markup,/aria-checked="true"[^>]*>파고들기</);
});

test('the table result arrives by event, survives snapshots and leads the recap',()=>{
  const {NotesTab,recapMarkdown}=load('src/prototype/components/IdeaKit.tsx');
  let session=fromSnapshot(snapshot());
  assert.equal(session.outcome,null);
  session=applyEngineEvent(session,event('outcome_started',2,{upto_turn:3}));
  assert.equal(session.outcomePending,true);
  const outcome={source:'model',status:'complete',upto_turn:3,text:'이번 연결: 지도 4칸, 편지 2칸, 사진 4칸.'};
  session=applyEngineEvent(session,event('outcome_ready',3,{outcome}));
  assert.deepEqual([session.outcome.text,session.outcomePending],[outcome.text,false]);
  assert.equal(fromSnapshot({...snapshot(),seq:4},session).outcome.text,outcome.text);
  assert.match(recapMarkdown(session,[],'나'),/## 대화 결과\\n\\n이번 연결/);
  assert.doesNotMatch(recapMarkdown({...session,notes:outcome.text},[],'나'),/## 대화 결과/);
  const markup=renderToStaticMarkup(React.createElement(NotesTab,{session,ideas:[],me:'나',onNote:()=>{},notify:()=>{}}));
  assert.ok(markup.includes('aria-label="대화 결과"')&&markup.includes('지도 4칸'));
});""")
print("applied")

