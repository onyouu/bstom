import { useEffect, useMemo, useState } from "react";
import { ChevronRight, CornerDownRight, Network } from "lucide-react";
import { FriendAvatar } from "./FriendAvatar";
import { request, UI_AGENT } from "../data/engine";
import { speakerName, type Speaker } from "../data/model";

/** One line of the table as the server's ledger linked it (see bstom/outcome.py idea_map). No model call. */
export type MapNode = {
  turn: number; id?: string | null; speaker: string; name: string; text: string;
  parent: number; relation: "extend" | "object" | "revise" | null; changes: boolean; replies: number;
};
export type IdeaTree = { topic: string; nodes: MapNode[] };

const RELATION: Record<string, string> = { extend: "이어감", object: "반박", revise: "고쳐 제안" };
const SNIPPET = 64;

/** Children by parent turn, in the order they were said. */
export function childrenOf(nodes: MapNode[]) {
  const map = new Map<number, MapNode[]>();
  for (const node of nodes) map.set(node.parent, [...(map.get(node.parent) || []), node]);
  return map;
}

/** Lines nobody took up and that took up nothing: one-off remarks, hidden by "이어진 것만". */
const lonely = (node: MapNode, kids: Map<number, MapNode[]>) =>
  node.speaker !== "user" && !node.relation && !node.replies && !(kids.get(node.turn)?.length);

export function MindMap({ engineId, messageCount, me, activeId, onJump }: {
  engineId?: string; messageCount: number; me: string; activeId?: string; onJump: (id: string) => void;
}) {
  const [tree, setTree] = useState<IdeaTree | null>(null);
  const [failed, setFailed] = useState(false);
  const [folded, setFolded] = useState<number[]>([]);
  const [linkedOnly, setLinkedOnly] = useState(false);
  // Refetch as lines arrive; a short delay batches a burst of lines into one request.
  useEffect(() => {
    if (!engineId) { setTree(null); return; }
    let gone = false;
    const timer = setTimeout(() => {
      request<IdeaTree>(`/api/sessions/${engineId}/map`)
        .then(value => { if (!gone) { setTree(value); setFailed(false); } })
        .catch(() => { if (!gone) setFailed(true); });
    }, tree ? 600 : 0);
    return () => { gone = true; clearTimeout(timer); };
  }, [engineId, messageCount]);
  useEffect(() => setFolded([]), [engineId]);

  const kids = useMemo(() => childrenOf(tree?.nodes || []), [tree]);
  if (!engineId || !tree?.nodes.length) {
    return <div className="map-empty"><Network size={30} /><p>{failed ? "지도를 불러오지 못했어요." : "대화가 쌓이면 아이디어가 이어지는 모양이 여기 그려져요."}</p></div>;
  }
  const visible = (node: MapNode) => !linkedOnly || !lonely(node, kids);
  const shownKids = (turn: number) => (kids.get(turn) || []).filter(visible);
  const friends = tree.nodes.filter(n => n.speaker !== "user");
  const linked = friends.filter(n => n.relation).length;
  const turned = friends.filter(n => n.relation === "object" || n.relation === "revise").length;
  const hidden = linkedOnly ? tree.nodes.filter(n => lonely(n, kids)).length : 0;
  const toggle = (turn: number) => setFolded(list => list.includes(turn) ? list.filter(t => t !== turn) : [...list, turn]);

  const node = (n: MapNode) => {
    const speaker = (n.speaker === "user" ? "user" : UI_AGENT[n.speaker] || n.speaker) as Speaker;
    const count = shownKids(n.turn).length;
    const closed = folded.includes(n.turn);
    return (
      <div className={`map-node-row ${n.id && n.id === activeId ? "is-speaking" : ""}`}>
        {count > 0
          ? <button type="button" className="map-fold" aria-expanded={!closed} aria-label={closed ? `이어진 ${count}개 펼치기` : "접기"} title={closed ? `이어진 ${count}개 펼치기` : "접기"} onClick={() => toggle(n.turn)}>
              <ChevronRight size={13} className={closed ? "" : "is-open"} />{closed && <b>{count}</b>}
            </button>
          : <span className="map-fold-space" />}
        <button type="button" className={`map-node ${speaker} ${n.relation || ""}`} onClick={() => n.id && onJump(n.id)} title="대화에서 보기">
          <span className="map-who">
            <FriendAvatar id={speaker} className="map-avatar" />
            <strong>{n.speaker === "user" ? me : speakerName(speaker, me)}</strong>
            {n.relation && <span className={`map-rel ${n.relation}`}>{RELATION[n.relation]}</span>}
            {n.replies > 1 && <span className="map-replies" title={`${n.replies}번 이어받음`}><CornerDownRight size={11} />{n.replies}</span>}
          </span>
          <span className="map-text">{n.text.length > SNIPPET ? n.text.slice(0, SNIPPET) + "…" : n.text}</span>
        </button>
      </div>
    );
  };
  /** A straight run of replies stays in one column; only a real fork indents, so deep tables stay narrow. */
  const run = (start: MapNode): JSX.Element => {
    const column: MapNode[] = [start];
    let last = start;
    while (!folded.includes(last.turn)) {
      const next = shownKids(last.turn);
      if (next.length !== 1) break;
      column.push(next[0]); last = next[0];
    }
    const fork = folded.includes(last.turn) ? [] : shownKids(last.turn);
    return (
      <div className="map-run" key={start.turn}>
        {column.map(n => <div key={n.turn} className="map-step">{node(n)}</div>)}
        {fork.length > 1 && <div className="map-fork">{fork.map(run)}</div>}
      </div>
    );
  };
  return (
    <div className="mind-map">
      <div className="map-summary">
        <span>이어받기 {linked} · 반박·고침 {turned}</span>
        <label className="map-filter"><input type="checkbox" checked={linkedOnly} onChange={e => setLinkedOnly(e.target.checked)} />이어진 것만</label>
      </div>
      <div className="map-root"><Network size={15} /><span>{tree.topic}</span></div>
      <div className="map-fork map-top">{shownKids(0).map(run)}</div>
      {hidden > 0 && <p className="map-hidden">이어지지 않은 한 줄 {hidden}개는 숨겼어요</p>}
    </div>
  );
}
