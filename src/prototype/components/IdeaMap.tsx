import { useEffect, useLayoutEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { Maximize2, Minimize2, Minus, Network, Plus, Scan, X, CornerDownRight } from "lucide-react";
import { FriendAvatar } from "./FriendAvatar";
import { request, UI_AGENT } from "../data/engine";
import { asset, friendOf, pastFriends, speakerName, type PastId, type Speaker } from "../data/model";
import { tr } from '../i18n';

/** One idea on the map: lines that say the same thing are merged (bstom/progress.py idea_graph). No model call. */
export type MapLine = { id?: string | null; turn: number; speaker: string; name: string; text: string };
export type MapNode = {
  id: string; kind: "root" | "question" | "idea"; label: string; parent: string | null;
  relation: "extend" | "object" | "revise" | null; lines: MapLine[]; weight: number; speakers: string[];
  children: number; branch: boolean;
};
export type IdeaGraph = { topic: string; nodes: MapNode[]; links: { from: string; to: string; relation: string }[] };
type Placed = MapNode & { x: number; y: number; depth: number; angle: number };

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
export const GAP_X = 262, GAP_Y = 82;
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

const wrap = (text: string, width: number, lines = 2) => {
  const out: string[] = [];
  let rest = text.trim();
  while (rest && out.length < lines) {
    let cut = rest.length <= width ? rest.length : rest.lastIndexOf(" ", width);
    if (cut < width * .6) cut = Math.min(width, rest.length);
    out.push(rest.slice(0, cut).trim()); rest = rest.slice(cut).trim();
  }
  if (rest && out.length) out[out.length - 1] = out[out.length - 1].slice(0, width - 1) + "…";
  return out;
};

// Card sizes in map units. Text is real size (15px) at zoom 1; the map fits itself on open.
const CARD_W = 206, ROOT_W = 236, LINE = 20, PAD_Y = 14, FACE = 38, MIN_FIT = .72;
const width = (n: MapNode) => n.kind === "root" ? ROOT_W : CARD_W;
const SOFT: Record<string, string> = { user: "#fff3df" };
const INK: Record<string, string> = { user: "#8a5a12" };
const BRANCH: Record<string, string> = { user: "#efcf96" };
const who = (n: MapNode) => ui(n.lines[0]?.speaker || "");
const shade = (id: Speaker) => SOFT[id] || friendOf(id)?.color || pastFriends[id as PastId]?.color || "#e8e4ec";
const inkOf = (id: Speaker) => INK[id] || friendOf(id)?.ink || pastFriends[id as PastId]?.ink || "#6d6577";
const face = (id: Speaker) => id === "user" ? asset("characters/user-front.png") : friendOf(id) ? asset(`characters/${id}.png`) : "";

export function IdeaMap({ engineId, messageCount, me, activeId, onJump }: {
  engineId?: string; messageCount: number; me: string; activeId?: string; onJump: (id: string) => void;
}) {
  const [graph, setGraph] = useState<IdeaGraph | null>(null);
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);
  const [selected, setSelected] = useState<string | null>(null);
  const [full, setFull] = useState(false);
  const [view, setView] = useState({ x: 0, y: 0, k: 1 });
  const box = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number; vx: number; vy: number; moved: boolean } | null>(null);
  const fitted = useRef(false);
  const touched = useRef(false);
  // Refetch as lines arrive; a short delay batches a burst of lines into one request. A request that hangs
  // counts as failed after a while, so the panel never sits on "loading" with no way out.
  useEffect(() => {
    if (!engineId) { setGraph(null); return; }
    let gone = false;
    const timer = setTimeout(() => {
      Promise.race([request<IdeaGraph>(`/api/sessions/${engineId}/map`),
        new Promise<never>((_, fail) => setTimeout(() => fail(new Error("timeout")), 12000))])
        .then(value => { if (!gone) { setGraph(value); setFailed(false); } })
        .catch(() => { if (!gone) setFailed(true); });
    }, graph ? 700 : 0);
    return () => { gone = true; clearTimeout(timer); };
  }, [engineId, messageCount, retry]);
  useEffect(() => { fitted.current = false; setSelected(null); setGraph(null); setFailed(false); }, [engineId]);
  useEffect(() => {
    if (!full) return;
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") setFull(false); };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [full]);

  const nodes = useMemo(() => graph ? foldOpening(graph) : [], [graph]);
  const placed = useMemo(() => layout(nodes), [nodes]);
  const byId = useMemo(() => new Map(placed.map(n => [n.id, n])), [placed]);

  const fit = () => {
    const el = box.current;
    if (!el || !placed.length) return;
    const xs = placed.map(n => n.x), ys = placed.map(n => n.y);
    const w = Math.max(...xs) - Math.min(...xs) + ROOT_W + 60, h = Math.max(...ys) - Math.min(...ys) + 120;
    // Never shrink text below readable size: a map too big for the panel opens around the topic and is panned.
    // Around it, not centred on it: a map that only grows to one side would leave the other half of the panel empty.
    const whole = Math.min(el.clientWidth / w, el.clientHeight / h), k = Math.min(1, Math.max(MIN_FIT, whole));
    const middle = (at: number[], edge: number, room: number) => {
      const low = Math.min(...at) - edge + room / 2, high = Math.max(...at) + edge - room / 2;
      return low >= high ? (low + high) / 2 : Math.min(high, Math.max(low, 0));
    };
    const cx = middle(xs, ROOT_W / 2 + 18, el.clientWidth / k), cy = middle(ys, 60, el.clientHeight / k);
    setView({ k, x: el.clientWidth / 2 - cx * k, y: el.clientHeight / 2 - cy * k });
    touched.current = false;
  };
  // Fit before the first paint, so the map never flashes at its raw position.
  useLayoutEffect(() => { if (placed.length && !fitted.current) { fitted.current = true; fit(); } }, [placed.length]);
  useLayoutEffect(() => { fit(); }, [full]);
  // The panel opens, widens or goes full screen after the first fit; follow it until the user moves the map.
  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(() => { if (!touched.current) fit(); });
    watch.observe(el);
    return () => watch.disconnect();
  }, [placed]);
  // Wheel zooms around the pointer; React's wheel listener is passive, so this one is attached by hand.
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const wheel = (e: WheelEvent) => {
      if ((e.target as Element).closest(".map-detail")) return;  // the detail panel scrolls itself
      e.preventDefault();
      touched.current = true;
      const rect = el.getBoundingClientRect(), px = e.clientX - rect.left, py = e.clientY - rect.top;
      setView(v => { const k = Math.min(2.5, Math.max(0.15, v.k * Math.exp(-e.deltaY * 0.0015))); return { k, x: px - ((px - v.x) * k) / v.k, y: py - ((py - v.y) * k) / v.k }; });
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, [graph]);
  const zoom = (factor: number) => {
    const el = box.current; if (!el) return;
    touched.current = true;
    const px = el.clientWidth / 2, py = el.clientHeight / 2;
    setView(v => { const k = Math.min(2.5, Math.max(0.15, v.k * factor)); return { k, x: px - ((px - v.x) * k) / v.k, y: py - ((py - v.y) * k) / v.k }; });
  };
  const down = (e: ReactPointerEvent) => {
    // Cards, the detail panel and the tool buttons keep their own clicks; capturing the pointer for a drag
    // would send the click to the stage instead (that is how "대화에서 보기" stopped working).
    if ((e.target as Element).closest(".map-node-g, .map-detail, .map-tools, .map-legend")) return;
    drag.current = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y, moved: false };
    (e.currentTarget as Element).setPointerCapture(e.pointerId);
  };
  const move = (e: ReactPointerEvent) => {
    const d = drag.current; if (!d) return;
    if (Math.abs(e.clientX - d.x) + Math.abs(e.clientY - d.y) > 3) { d.moved = true; touched.current = true; }
    setView(v => ({ ...v, x: d.vx + e.clientX - d.x, y: d.vy + e.clientY - d.y }));
  };
  const up = () => { if (drag.current && !drag.current.moved) setSelected(null); drag.current = null; };

  const ideaCount = graph ? graph.nodes.filter(n => n.kind === "idea").length : 0;
  if (!engineId || !graph || ideaCount < 1) {
    // Say which state this is: never drawn because the table has no record, still loading, failed, or waiting
    // for the first friend line (the one condition a map needs).
    const state = !engineId ? "none" : failed ? "failed" : !graph ? "loading" : "waiting";
    return <div className="map-empty" data-state={state} role="status">
      <span className="map-empty-icon"><Network size={26} /></span>
      <strong className="map-empty-title">{{ none: tr('아직 지도가 없어요','No map yet'), failed: tr('지도를 불러오지 못했어요','Could not load the map'), loading: tr('지도를 그리는 중이에요','Drawing the map'), waiting: tr('첫 아이디어를 기다리고 있어요','Waiting for the first idea') }[state]}</strong>
      <p>{{
        none: tr('대화를 시작하면 아이디어가 가지를 뻗는 모양이 여기 그려져요.','Start a chat and the ideas branch out here.'),
        failed: tr('연결이 잠깐 끊겼을 수 있어요. 대화 기록은 그대로 있으니 다시 불러와 보세요.','The connection may have dropped. The chat is still there, so try loading again.'),
        loading: tr(`지금까지의 발언 ${messageCount}개를 아이디어별로 묶고 있어요.`,`Grouping ${messageCount} lines by idea.`),
        waiting: tr('친구가 아이디어를 하나라도 말하면 바로 가지가 뻗어요. 지도는 대화가 끝난 뒤에도 남아요.','As soon as a friend says an idea, a branch appears. The map stays after the chat ends.'),
      }[state]}</p>
      {state === "loading" && <span className="typing-dots" aria-hidden="true"><i /><i /><i /></span>}
      {state === "failed" && <button type="button" className="map-retry" onClick={() => { setFailed(false); setGraph(null); setRetry(n => n + 1); }}>{tr('다시 불러오기','Load again')}</button>}
    </div>;
  }
  const focus = selected ? byId.get(selected) : undefined;
  const activeNode = activeId ? placed.find(n => n.lines.some(l => l.id === activeId))?.id : undefined;
  // Branches leave from the card's edge, not its centre, and take the colour of the friend who spoke.
  const path = (a: Placed, b: Placed) => {
    const dir = b.x >= a.x ? 1 : -1;
    const x1 = a.x + dir * width(a) / 2, x2 = b.x - dir * (width(b) / 2 + 6), mx = (x1 + x2) / 2;
    return `M${x1},${a.y} C${mx},${a.y} ${mx},${b.y} ${x2},${b.y}`;
  };
  const parentOf = focus?.parent ? byId.get(focus.parent) : undefined;
  // The label goes inside quotation marks here, so it loses its own (an apostrophe between letters stays).
  const parentLabel = parentOf?.label.replace(/[“”"「」『』‘]|(?<![A-Za-z])['’]|['’](?![A-Za-z])/g, "");
  const said = focus?.relation && parentOf && parentOf.kind !== "root"
    ? tr(`‘${parentLabel}’${focus.relation === "object" ? "에 반대했어요" : focus.relation === "revise" ? "에 대한 고친 제안이에요" : "에서 이어졌어요"}`, `${focus.relation === "object" ? "Objects to" : focus.relation === "revise" ? "Revises" : "Grew from"} ‘${parentLabel}’`)
    : "";
  return (
    <div className={`idea-map ${full ? "is-full" : ""}`}>
      <div className="idea-map-stage" ref={box} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up}>
        <svg width="100%" height="100%" role="group" aria-label={tr(`${graph.topic} 아이디어 지도`,`Idea map of ${graph.topic}`)}>
          <defs>
            <filter id="map-card-shadow" x="-20%" y="-30%" width="140%" height="170%">
              <feDropShadow dx="0" dy="3" stdDeviation="5" floodColor="#5b3d86" floodOpacity=".10" />
            </filter>
          </defs>
          <g transform={`translate(${view.x},${view.y}) scale(${view.k})`}>
            {placed.filter(n => n.parent && byId.has(n.parent)).map(n => (
              <path key={`e-${n.id}`} d={path(byId.get(n.parent!)!, n)} style={{ ["--branch" as string]: BRANCH[who(n)] || shade(who(n)) }}
                className={`map-edge ${n.relation === "object" ? "object" : ""} ${focus && (focus.id === n.id || focus.id === n.parent) ? "is-focus" : ""}`} />
            ))}
            {graph.links.filter(l => byId.has(l.from) && byId.has(l.to)).map(l => (
              <path key={`x-${l.from}-${l.to}`} d={path(byId.get(l.from)!, byId.get(l.to)!)} className="map-edge cross" />
            ))}
            {placed.map(n => {
              const root = n.kind === "root";
              const speaker = who(n), art = root ? "" : face(speaker);
              const label = root ? wrap(graph.topic, 11, 3) : wrap(n.label, art ? 10 : 12);
              const w = width(n), h = PAD_Y * 2 + label.length * LINE;
              const textX = art ? -w / 2 + FACE + 12 : 0;
              return (
                <g key={n.id} className={`map-node-g ${n.kind} ${focus?.id === n.id ? "is-selected" : ""} ${activeNode === n.id ? "is-speaking" : ""}`}
                  transform={`translate(${n.x},${n.y})`} role="button" tabIndex={0}
                  style={{ ["--card" as string]: root ? "#fff" : shade(speaker), ["--ink-card" as string]: root ? "#4b3a63" : inkOf(speaker) }}
                  aria-label={`${root ? tr('주제','Topic') : n.kind === "question" ? tr('내 생각','My thought') : tr(`${speakerName(speaker, me)}의 아이디어`,`${speakerName(speaker, me)}’s idea`)}: ${root ? graph.topic : n.label}${n.lines.length > 1 ? tr(`, ${n.lines.length}번 나옴`,`, said ${n.lines.length} times`) : ""}`}
                  onClick={() => setSelected(n.id)} onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setSelected(n.id); } }}>
                  {n.lines.length > 1 && <rect className="map-stack" x={-w / 2 + 6} y={-h / 2 + 6} width={w} height={h} rx={20} />}
                  <rect className="map-card" x={-w / 2} y={-h / 2} width={w} height={h} rx={root ? 24 : 20} filter="url(#map-card-shadow)" />
                  {art && <image aria-hidden="true" href={art} x={-w / 2 + 8} y={-FACE / 2} width={FACE} height={FACE} preserveAspectRatio="xMidYMid meet" />}
                  {label.map((line, i) => <text key={i} x={textX} y={(i - (label.length - 1) / 2) * LINE + 5} textAnchor={art ? "start" : "middle"}>{line}</text>)}
                </g>
              );
            })}
          </g>
        </svg>
        {/* What the lines mean; only the kinds this map actually draws. */}
        <ul className="map-legend" aria-label={tr('선 읽는 법','How to read the lines')}>
          <li><svg width="26" height="8" aria-hidden="true"><path d="M2 4H24" className="map-edge" /></svg>{tr('이어진 생각','Connected thought')}</li>
          {placed.some(n => n.relation === "object") && <li><svg width="26" height="8" aria-hidden="true"><path d="M2 4H24" className="map-edge object" /></svg>{tr('반대 의견','Objection')}</li>}
          {graph.links.some(l => byId.has(l.from) && byId.has(l.to)) && <li><svg width="26" height="8" aria-hidden="true"><path d="M2 4H24" className="map-edge cross" /></svg>{tr('다른 가지와 연결','Linked to another branch')}</li>}
          {placed.some(n => n.lines.length > 1) && <li><span className="map-legend-stack" aria-hidden="true" />{tr('여러 번 나온 생각','Said several times')}</li>}
        </ul>
        <div className="map-tools" role="toolbar" aria-label={tr('지도 보기','Map view')}>
          <button type="button" onClick={() => zoom(1.25)} aria-label={tr('확대','Zoom in')} title={tr('확대','Zoom in')}><Plus size={17} /></button>
          <button type="button" onClick={() => zoom(0.8)} aria-label={tr('축소','Zoom out')} title={tr('축소','Zoom out')}><Minus size={17} /></button>
          <button type="button" onClick={fit} aria-label={tr('화면에 맞추기','Fit to screen')} title={tr('화면에 맞추기','Fit to screen')}><Scan size={16} /></button>
          <button type="button" onClick={() => setFull(v => !v)} aria-label={full ? tr('작게 보기','Smaller view') : tr('크게 보기','Larger view')} title={full ? tr('작게 보기 (Esc)','Smaller view (Esc)') : tr('크게 보기','Larger view')}>
            {full ? <Minimize2 size={16} /> : <Maximize2 size={16} />}
          </button>
        </div>
        {focus && (
          <aside className="map-detail" aria-label={tr('아이디어 자세히','Idea details')}>
            <div className="map-detail-head">
              <strong>{focus.kind === "root" ? tr('주제','Topic') : focus.kind === "question" ? tr('내 생각','My thought') : tr('아이디어','Idea')}</strong>
              <button type="button" className="icon-action" onClick={() => setSelected(null)} aria-label={tr('닫기','Close')}><X size={17} /></button>
            </div>
            {said && <p className="map-detail-note">{said}</p>}
            {focus.lines.length > 1 && <p className="map-detail-note">{tr(`비슷한 말이 ${focus.lines.length}번 나와서 하나로 묶었어요.`,`Similar lines came up ${focus.lines.length} times, so they are grouped.`)}</p>}
            <ol className="map-detail-lines">
              {(focus.kind === "root" && !focus.lines.length ? [] : focus.lines).map(line => (
                <li key={line.turn}>
                  <FriendAvatar id={ui(line.speaker)} className="map-avatar" />
                  <div>
                    <strong>{line.speaker === "user" ? me : speakerName(ui(line.speaker), me)}</strong>
                    <p>{line.text}</p>
                    {line.id && <button type="button" className="map-jump" onClick={() => onJump(line.id!)}><CornerDownRight size={13} /> {tr('대화에서 보기','See in chat')}</button>}
                  </div>
                </li>
              ))}
            </ol>
            {focus.children > 0 && <p className="map-detail-note">{tr(`여기서 뻗은 생각 ${focus.children}개`,`${focus.children} idea(s) branch from here`)}</p>}
          </aside>
        )}
      </div>
    </div>
  );
}
