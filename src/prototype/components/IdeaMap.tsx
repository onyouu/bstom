import { useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { Maximize2, Minimize2, Minus, Network, Plus, Scan, X, CornerDownRight } from "lucide-react";
import { FriendAvatar } from "./FriendAvatar";
import { request, UI_AGENT } from "../data/engine";
import { friendOf, speakerName, type Speaker } from "../data/model";

/** One idea on the map: lines that say the same thing are merged (bstom/progress.py idea_graph). No model call. */
export type MapLine = { id?: string | null; turn: number; speaker: string; name: string; text: string };
export type MapNode = {
  id: string; kind: "root" | "question" | "idea"; label: string; parent: string | null;
  relation: "extend" | "object" | "revise" | null; lines: MapLine[]; weight: number; speakers: string[];
  children: number; branch: boolean;
};
export type IdeaGraph = { topic: string; nodes: MapNode[]; links: { from: string; to: string; relation: string }[] };
type Placed = MapNode & { x: number; y: number; depth: number; angle: number };

const RELATION: Record<string, string> = { extend: "이어감", object: "반박", revise: "고쳐 제안" };
const compact = (text: string) => text.replace(/[\s.!?~…·,'"“”‘’]/g, "");
const ui = (speaker: string) => (speaker === "user" ? "user" : UI_AGENT[speaker] || speaker) as Speaker;

/** The user's opening line usually is the topic itself; it becomes the centre instead of a second ring. */
export function foldOpening(graph: IdeaGraph): MapNode[] {
  const opening = graph.nodes.find(n => n.kind === "question" && compact(n.lines[0]?.text || "") === compact(graph.topic));
  if (!opening) return graph.nodes;
  return graph.nodes.filter(n => n !== opening).map(n => n.parent === opening.id ? { ...n, parent: "root" } : n.kind === "root" ? { ...n, lines: opening.lines } : n);
}

/** Two-sided mind-map tree: the topic in the middle, main branches split left and right by size, each branch
 *  laid out as a tidy tree (depth → x, leaves stacked on y). Long chains stay readable instead of becoming spokes. */
export const GAP_X = 205, GAP_Y = 60;
export function layout(nodes: MapNode[]): Placed[] {
  const kids = new Map<string, MapNode[]>();
  for (const n of nodes) if (n.parent) kids.set(n.parent, [...(kids.get(n.parent) || []), n]);
  const leaves = new Map<string, number>();
  const count = (id: string): number => {
    const own = kids.get(id) || [];
    const value = own.length ? own.reduce((sum, c) => sum + count(c.id), 0) : 1;
    leaves.set(id, value); return value;
  };
  const root = nodes.find(n => n.kind === "root");
  if (!root) return [];
  count(root.id);
  const right: MapNode[] = [], left: MapNode[] = [];
  let r = 0, l = 0;
  for (const child of kids.get(root.id) || []) {
    const size = leaves.get(child.id) || 1;
    if (r <= l) { right.push(child); r += size; } else { left.push(child); l += size; }
  }
  const placed: Placed[] = [{ ...root, x: 0, y: 0, depth: 0, angle: 0 }];
  const side = (list: MapNode[], dir: 1 | -1, total: number) => {
    let y = -((total - 1) * GAP_Y) / 2;
    const place = (node: MapNode, depth: number): number => {
      const own = kids.get(node.id) || [];
      let at: number;
      if (!own.length) { at = y; y += GAP_Y; }
      else { const ys = own.map(child => place(child, depth + 1)); at = (ys[0] + ys[ys.length - 1]) / 2; }
      placed.push({ ...node, depth, angle: dir > 0 ? 0 : Math.PI, x: dir * depth * GAP_X, y: at });
      return at;
    };
    list.forEach(node => place(node, 1));
  };
  side(right, 1, r);
  side(left, -1, l);
  return placed;
}

const wrap = (text: string, width = 13, lines = 2) => {
  const out: string[] = [];
  let rest = text;
  while (rest && out.length < lines) { out.push(rest.slice(0, width)); rest = rest.slice(width); }
  if (rest && out.length) out[out.length - 1] = out[out.length - 1].slice(0, width - 1) + "…";
  return out;
};

export function IdeaMap({ engineId, messageCount, me, activeId, onJump }: {
  engineId?: string; messageCount: number; me: string; activeId?: string; onJump: (id: string) => void;
}) {
  const [graph, setGraph] = useState<IdeaGraph | null>(null);
  const [failed, setFailed] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [full, setFull] = useState(false);
  const [minor, setMinor] = useState(true);
  const [view, setView] = useState({ x: 0, y: 0, k: 1 });
  const box = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number; vx: number; vy: number; moved: boolean } | null>(null);
  const fitted = useRef(false);
  // Refetch as lines arrive; a short delay batches a burst of lines into one request.
  useEffect(() => {
    if (!engineId) { setGraph(null); return; }
    let gone = false;
    const timer = setTimeout(() => {
      request<IdeaGraph>(`/api/sessions/${engineId}/map`)
        .then(value => { if (!gone) { setGraph(value); setFailed(false); } })
        .catch(() => { if (!gone) setFailed(true); });
    }, graph ? 700 : 0);
    return () => { gone = true; clearTimeout(timer); };
  }, [engineId, messageCount]);
  useEffect(() => { fitted.current = false; setSelected(null); }, [engineId]);
  useEffect(() => {
    if (!full) return;
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") setFull(false); };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [full]);

  const nodes = useMemo(() => {
    if (!graph) return [];
    const folded = foldOpening(graph);
    // "작은 가지 숨기기": one-off ideas nobody took up, at the edge of the map.
    return minor ? folded : folded.filter(n => n.kind !== "idea" || n.children > 0 || n.weight > 1);
  }, [graph, minor]);
  const placed = useMemo(() => layout(nodes), [nodes]);
  const byId = useMemo(() => new Map(placed.map(n => [n.id, n])), [placed]);

  const fit = () => {
    const el = box.current;
    if (!el || !placed.length) return;
    const xs = placed.map(n => n.x), ys = placed.map(n => n.y);
    const w = Math.max(...xs) - Math.min(...xs) + 200, h = Math.max(...ys) - Math.min(...ys) + 90;
    const k = Math.min(1.25, Math.max(0.3, Math.min(el.clientWidth / w, el.clientHeight / h)));
    setView({ k, x: el.clientWidth / 2 - ((Math.max(...xs) + Math.min(...xs)) / 2) * k, y: el.clientHeight / 2 - ((Math.max(...ys) + Math.min(...ys)) / 2) * k });
  };
  useEffect(() => { if (placed.length && !fitted.current) { fitted.current = true; requestAnimationFrame(fit); } }, [placed.length]);
  useEffect(() => { const id = requestAnimationFrame(fit); return () => cancelAnimationFrame(id); }, [full]);
  // Wheel zooms around the pointer; React's wheel listener is passive, so this one is attached by hand.
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      const rect = el.getBoundingClientRect(), px = e.clientX - rect.left, py = e.clientY - rect.top;
      setView(v => { const k = Math.min(2.5, Math.max(0.15, v.k * Math.exp(-e.deltaY * 0.0015))); return { k, x: px - ((px - v.x) * k) / v.k, y: py - ((py - v.y) * k) / v.k }; });
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, [graph]);
  const zoom = (factor: number) => {
    const el = box.current; if (!el) return;
    const px = el.clientWidth / 2, py = el.clientHeight / 2;
    setView(v => { const k = Math.min(2.5, Math.max(0.15, v.k * factor)); return { k, x: px - ((px - v.x) * k) / v.k, y: py - ((py - v.y) * k) / v.k }; });
  };
  const down = (e: ReactPointerEvent) => {
    if ((e.target as Element).closest(".map-node-g")) return;
    drag.current = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y, moved: false };
    (e.currentTarget as Element).setPointerCapture(e.pointerId);
  };
  const move = (e: ReactPointerEvent) => {
    const d = drag.current; if (!d) return;
    if (Math.abs(e.clientX - d.x) + Math.abs(e.clientY - d.y) > 3) d.moved = true;
    setView(v => ({ ...v, x: d.vx + e.clientX - d.x, y: d.vy + e.clientY - d.y }));
  };
  const up = () => { if (drag.current && !drag.current.moved) setSelected(null); drag.current = null; };

  if (!engineId || !graph || graph.nodes.length < 2) {
    return <div className="map-empty"><Network size={30} /><p>{failed ? "지도를 불러오지 못했어요." : "대화가 쌓이면 아이디어가 가지를 뻗는 모양이 여기 그려져요."}</p></div>;
  }
  const ideas = graph.nodes.filter(n => n.kind === "idea");
  const branches = ideas.filter(n => n.branch).length, merged = ideas.filter(n => n.lines.length > 1).length;
  const focus = selected ? byId.get(selected) : undefined;
  const activeNode = activeId ? placed.find(n => n.lines.some(l => l.id === activeId))?.id : undefined;
  const color = (n: MapNode) => n.kind === "root" ? "var(--map-root)" : n.kind === "question" ? "var(--map-user)" : friendOf(ui(n.lines[0]?.speaker || ""))?.color || "#ddd";
  const path = (a: Placed, b: Placed) => {
    const mx = (a.x + b.x) / 2;
    return `M${a.x},${a.y} C${mx},${a.y} ${mx},${b.y} ${b.x},${b.y}`;
  };
  return (
    <div className={`idea-map ${full ? "is-full" : ""}`}>
      <div className="idea-map-bar">
        <span className="map-stats">아이디어 {ideas.length} · 갈림길 {branches} · 합친 반복 {merged}</span>
        <label className="map-filter"><input type="checkbox" checked={!minor} onChange={e => setMinor(!e.target.checked)} />작은 가지 숨기기</label>
        <div className="map-tools" role="toolbar" aria-label="지도 보기">
          <button type="button" onClick={() => zoom(1.25)} aria-label="확대" title="확대"><Plus size={15} /></button>
          <button type="button" onClick={() => zoom(0.8)} aria-label="축소" title="축소"><Minus size={15} /></button>
          <button type="button" onClick={fit} aria-label="화면에 맞추기" title="화면에 맞추기"><Scan size={15} /></button>
          <button type="button" onClick={() => setFull(v => !v)} aria-label={full ? "작게 보기" : "전체 화면"} title={full ? "작게 보기 (Esc)" : "전체 화면"}>
            {full ? <Minimize2 size={15} /> : <Maximize2 size={15} />}
          </button>
        </div>
      </div>
      <div className="idea-map-stage" ref={box} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}>
        <svg width="100%" height="100%" role="img" aria-label={`${graph.topic} 아이디어 지도`}>
          <g transform={`translate(${view.x},${view.y}) scale(${view.k})`}>
            {placed.filter(n => n.parent && byId.has(n.parent)).map(n => (
              <path key={`e-${n.id}`} d={path(byId.get(n.parent!)!, n)} className={`map-edge ${n.relation || "plain"} ${focus && (focus.id === n.id || focus.id === n.parent) ? "is-focus" : ""}`} />
            ))}
            {graph.links.filter(l => byId.has(l.from) && byId.has(l.to)).map(l => (
              <path key={`x-${l.from}-${l.to}`} d={path(byId.get(l.from)!, byId.get(l.to)!)} className="map-edge cross" />
            ))}
            {placed.map(n => {
              const label = n.kind === "root" ? wrap(graph.topic, 12, 3) : wrap(n.label);
              const w = n.kind === "root" ? 150 : 118 + Math.min(30, n.weight * 4), h = 22 + label.length * 15;
              return (
                <g key={n.id} className={`map-node-g ${n.kind} ${n.branch ? "branch" : ""} ${focus?.id === n.id ? "is-selected" : ""} ${activeNode === n.id ? "is-speaking" : ""}`}
                  transform={`translate(${n.x},${n.y})`} role="button" tabIndex={0}
                  aria-label={`${n.kind === "root" ? "주제" : n.kind === "question" ? "내 질문" : "아이디어"}: ${n.kind === "root" ? graph.topic : n.label}${n.lines.length > 1 ? `, ${n.lines.length}번 나옴` : ""}`}
                  onClick={() => setSelected(n.id)} onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setSelected(n.id); } }}>
                  <rect x={-w / 2} y={-h / 2} width={w} height={h} rx={h / 2 > 18 ? 18 : h / 2} style={{ ["--node" as string]: color(n) }} />
                  {label.map((line, i) => <text key={i} y={(i - (label.length - 1) / 2) * 15 + 4} textAnchor="middle">{line}</text>)}
                  {n.lines.length > 1 && <g className="map-badge" transform={`translate(${w / 2 - 6},${-h / 2 + 2})`}><circle r={9} /><text y={4} textAnchor="middle">{n.lines.length}</text></g>}
                </g>
              );
            })}
          </g>
        </svg>
        <div className="map-legend" aria-hidden="true">
          <span><i className="extend" />이어감</span><span><i className="object" />반박</span><span><i className="revise" />고쳐 제안</span><span><i className="cross" />다시 연결</span>
        </div>
        {focus && (
          <aside className="map-detail" aria-label="아이디어 자세히">
            <div className="row between">
              <strong>{focus.kind === "root" ? "주제" : focus.kind === "question" ? "내 질문" : focus.branch ? "갈림길 아이디어" : "아이디어"}</strong>
              <button type="button" className="icon-action" onClick={() => setSelected(null)} aria-label="닫기"><X size={15} /></button>
            </div>
            {focus.relation && <p className="map-detail-rel"><span className={`map-rel ${focus.relation}`}>{RELATION[focus.relation]}</span> {byId.get(focus.parent || "")?.kind === "idea" ? `‘${byId.get(focus.parent!)!.label}’에서` : ""}</p>}
            {focus.lines.length > 1 && <p className="map-detail-note">비슷한 말이 {focus.lines.length}번 나와 한 아이디어로 묶었어요.</p>}
            <ol className="map-detail-lines">
              {(focus.kind === "root" && !focus.lines.length ? [] : focus.lines).map(line => (
                <li key={line.turn}>
                  <FriendAvatar id={ui(line.speaker)} className="map-avatar" />
                  <div>
                    <strong>{line.speaker === "user" ? me : speakerName(ui(line.speaker), me)} <span className="turn">T{line.turn}</span></strong>
                    <p>{line.text}</p>
                    {line.id && <button type="button" className="text-link" onClick={() => onJump(line.id!)}><CornerDownRight size={12} /> 대화에서 보기</button>}
                  </div>
                </li>
              ))}
            </ol>
            {focus.children > 0 && <p className="map-detail-note">여기서 뻗은 생각 {focus.children}개</p>}
          </aside>
        )}
      </div>
    </div>
  );
}
