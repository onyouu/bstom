import { UI_AGENT, type EngineEvent } from "../data/engine";
import { speakerName as uiName } from "../data/model";

/** Events carry the server's friend ids; the screen names friends by its own ids. */
const speakerName = (id: string, me: string) => uiName(UI_AGENT[id] || id, me);

/** Events the developer view keeps (speech chunks and typing are too many and say nothing here). */
const NOISE = new Set(["speech_chunk", "user_typing", "presence", "snapshot"]);
export const DEV_KEEP = 400;
export const keepForDev = (event: EngineEvent) => !NOISE.has(event.type);

export type LineMeta = {
  desire: number; relevance: number; novelty: number; decided_move?: string | null; shape?: string; move?: string;
  cap?: number; compass?: string | null; flow?: string | null; redirect?: boolean; reply_to?: string | null;
};

/** message id -> what produced that line (from line_meta events). */
export function lineMetaOf(events: EngineEvent[]) {
  const out: Record<string, LineMeta> = {};
  for (const e of events) if (e.type === "line_meta" && e.data?.message_id) out[e.data.message_id] = e.data;
  return out;
}

const n2 = (v: unknown) => (typeof v === "number" ? v.toFixed(2) : "–");
const last = (events: EngineEvent[], type: string) => {
  for (let i = events.length - 1; i >= 0; i--) if (events[i].type === type) return events[i];
  return undefined;
};

/** One line under a friend message in developer mode. */
export function LineMetaRow({ meta }: { meta: LineMeta }) {
  return (
    <p className="dev-line-meta">
      D {n2(meta.desire)} · R {n2(meta.relevance)} · N {n2(meta.novelty)} · {meta.shape}/{meta.move}
      {meta.cap ? ` · ≤${meta.cap}자` : ""}
      {meta.compass ? ` · 코디: ${meta.compass}` : ""}
      {meta.redirect ? " · 방향 전환" : ""}
      {meta.flow ? ` · 흐름 ${meta.flow}` : ""}
    </p>
  );
}

function Bar({ value }: { value: number }) {
  return <span className="dev-bar"><i style={{ width: `${Math.max(0, Math.min(1, value)) * 100}%` }} /></span>;
}

/** Developer mode: everything the table decided, as it happens. */
export function DevInsight({ events, name, settings }: { events: EngineEvent[]; name: string; settings?: Record<string, unknown> }) {
  const heats = events.filter((e) => e.type === "table_heat").map((e) => e.data);
  const heat = heats[heats.length - 1];
  // Each friend's latest judgment (JEV judges all three at once; without JEV each friend is judged alone).
  const merged: Record<string, any> = {};
  for (const e of events) if (e.type === "decision_scores") Object.assign(merged, e.data?.scores || {});
  const scores = Object.keys(merged).length ? merged : undefined;
  const compass = last(events, "compass");
  const phase = last(events, "table_phase");
  const result = last(events, "decision_result")?.data;
  const arbitration = last(events, "arbitration")?.data?.candidates as { agent_id: string; score: number }[] | undefined;
  const memory = last(events, "memory_recalled")?.data;
  const concluded = last(events, "conversation_concluded")?.data;
  const usage = events.filter((e) => e.type === "usage").map((e) => e.data);
  const cost = usage.reduce((sum, u) => sum + (typeof u.cost === "number" ? u.cost : 0), 0);
  const tokens = usage.reduce((sum, u) => sum + (u.prompt_tokens || 0) + (u.completion_tokens || 0), 0);
  const byCall: Record<string, number> = {};
  for (const u of usage) byCall[u.call || "?"] = (byCall[u.call || "?"] || 0) + 1;
  const log = events.slice(-40).reverse();
  const W = 220, H = 48;
  const cool = typeof heat?.cool === "number" ? heat.cool : .5;
  const points = heats.slice(-30).map((h, i, arr) => `${(i / Math.max(1, arr.length - 1)) * W},${H - (h.heat ?? 0) * H}`).join(" ");
  const raw = heats.slice(-30).map((h, i, arr) => `${(i / Math.max(1, arr.length - 1)) * W},${H - (h.score ?? 0) * H}`).join(" ");
  return (
    <div className="dev-insight">
      <section>
        <h4>테이블 온도</h4>
        {heat ? <>
          <p>현재 {n2(heat.heat)} · 말하고 싶은 정도 {n2(heat.keen ?? heat.score)} · 라운드 {heat.rounds} · {heat.cooled ? "식는 중" : "유지"}</p>
          {typeof heat.words === "number" && <p>새 낱말 {n2(heat.words)} · 새 의미 {typeof heat.meaning === "number" ? n2(heat.meaning) : "재지 않음"}</p>}
          {heats.length > 1 && (
            <svg className="dev-spark" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="온도 추이">
              <line x1="0" x2={W} y1={H - cool * H} y2={H - cool * H} className="dev-spark-cool" />
              <polyline points={raw} className="dev-spark-raw" />
              <polyline points={points} className="dev-spark-ema" />
            </svg>
          )}
          <p className="dev-note">굵은 선: 온도(새 낱말과 새 의미 중 낮은 쪽) · 옅은 선: 말하고 싶은 정도(JEV) · 점선: 식음 기준 {n2(cool)}</p>
        </> : <p className="dev-note">아직 JEV 판단 라운드가 없어요.</p>}
      </section>
      <section>
        <h4>흐름 · 코디네이터</h4>
        {phase && <p>단계 {String(phase.data?.phase ?? "")} {phase.data?.reason ? `· ${phase.data.reason}` : ""}</p>}
        {compass ? <>
          <p>최근 개입: <b>{compass.data.kind}</b> ({compass.data.stage}) → {speakerName(compass.agent_id || "", name)}</p>
          {compass.data.hint && <p className="dev-hint">{compass.data.hint}</p>}
        </> : <p className="dev-note">코디네이터 개입 없음</p>}
        {concluded && <p>마무리: {String(concluded.cause ?? JSON.stringify(concluded))}</p>}
      </section>
      <section>
        <h4>친구 판단 (친구마다 최근 판단)</h4>
        {scores ? Object.entries(scores).map(([id, s]) => (
          <div className="dev-friend" key={id}>
            <p><b>{speakerName(id, name)}</b> {s.wants ? "· 말하고 싶음" : "· 듣는 중"} {s.move ? `· ${s.move}` : ""}</p>
            <p className="dev-scores">desire <Bar value={s.desire} /> {n2(s.desire)}</p>
            <p className="dev-scores">relevance <Bar value={s.relevance} /> {n2(s.relevance)}</p>
            <p className="dev-scores">novelty <Bar value={s.novelty} /> {n2(s.novelty)}</p>
            {s.thought && <p className="dev-hint">속생각: {s.thought}</p>}
          </div>
        )) : <p className="dev-note">아직 없음</p>}
        {result && <p>JEV 선택: {speakerName(result.selected || "", name)} · 확신 {n2(result.confidence)} · {result.move || "-"} · 흐름 {result.flow || "-"} · 의도 {result.user_intent || "-"} · {result.model}</p>}
        {arbitration && <p>발언 순서 점수: {arbitration.map((c) => `${speakerName(c.agent_id, name)} ${n2(c.score)}`).join(" · ")}</p>}
      </section>
      <section>
        <h4>기억</h4>
        {memory ? <p>깊이 {memory.depth} · {memory.asked ? "사용자가 꺼냄" : "배경으로만"} · {(memory.topics || []).join(", ")}</p> : <p className="dev-note">이번 테이블에서 꺼낸 기억 없음</p>}
      </section>
      <section>
        <h4>호출 · 비용</h4>
        <p>호출 {usage.length}회 ({Object.entries(byCall).map(([k, v]) => `${k} ${v}`).join(" · ") || "-"}) · 토큰 {tokens.toLocaleString()} · ${cost.toFixed(4)}</p>
      </section>
      {settings && (
        <section>
          <h4>테이블 설정</h4>
          <p className="dev-mono">{Object.entries(settings).map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : String(v)}`).join("  ")}</p>
        </section>
      )}
      <section>
        <h4>이벤트 (최근 40)</h4>
        <ol className="dev-log">
          {log.map((e) => (
            <li key={e.seq}><b>{e.type}</b>{e.agent_id ? ` ${speakerName(e.agent_id, name)}` : ""} <span>{JSON.stringify(e.data).slice(0, 180)}</span></li>
          ))}
        </ol>
      </section>
    </div>
  );
}
