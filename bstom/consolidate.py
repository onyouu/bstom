"""Phase 3: what this table has found so far, kept for the friends' next thoughts (current table only).

Not a summary of what was said, but what to carry forward: the purpose, the user's conditions (with the line
they came from and whether a later line replaced them), ideas worth keeping and who backs or doubts them,
combinations, unresolved objections and questions, what is already worn out, which numbers are only assumed, and
each friend's own position, including disagreements.

Built from the ledger and the idea board (no model call) and merged incrementally: each run reads only the
lines since `through`, never rewrites what the user said, never turns an assumption into a fact, and never drops
an adopted idea, a user condition or an open objection. The transcript itself is never changed; every entry
points back at the line it came from (message id or turn).

Earlier tables with the same visitor are memory.py's job and never mix in here.

An optional model pass (`memory_consolidation = "model"`) adds a few short notes the rules cannot see; it is one
bounded call, validated against real message ids, applied only if nothing changed meanwhile.
"""
import json
import time

from .outcome import nfc
from .quotes import quoted

MAX_IDEAS = 20          # ideas kept in memory; adopted/held/objected ones are never the ones dropped
MAX_NOTES = 12          # model notes kept
HISTORY = 10            # consolidation runs remembered (for observability)
NOTE_TYPES = ("finding", "hypothesis", "disagreement", "question")


def new_memory():
    return {"version": 0, "through": 0, "through_id": None, "at": None, "purpose": {}, "conditions": [],
            "user": {"directions": [], "exclude": [], "adopted": [], "held": [], "facts": []}, "ideas": {},
            "objections": [], "questions": [], "assumptions": [], "explored": [], "directions": [], "agents": {},
            "notes": [], "history": []}


def _union(old, new, limit):
    return list(dict.fromkeys([*old, *new]))[-limit:]


def _idea_entry(node, ledger_by_id):
    turn = ledger_by_id.get(node["origin"], {}).get("turn")
    claim = "hypothesis" if node["relation"] in ("hypothesis", "why") else "question" if node["relation"] == "question" else "idea"
    return {"id": node["id"], "label": node["label"], "source": node["origin"], "turn": turn, "speaker": node["speaker"],
            "claim": claim, "relation": node["relation"], "parents": node["parents"], "status": node["status"],
            "supporters": node["supporters"], "objectors": node["objectors"], "weight": node["weight"]}


def _keep(entry):
    """How much an idea matters for what comes next: the user's choice first, then disputes, then use."""
    return (entry["status"] in ("adopted", "held"), bool(entry["objectors"]), entry["relation"] == "combine",
            entry["claim"] == "hypothesis", entry["weight"])


def consolidate(memory, ledger, board, agents, mode="local"):
    """Merge what changed since memory['through'] into a new memory dict (the old one is left as is).

    Returns (memory, report). Nothing to merge returns the same memory and report['skipped'].
    """
    started = time.perf_counter()
    lines = ledger.lines
    if memory["through"] >= len(lines):
        return memory, {"skipped": "no_change", "through": memory["through"]}
    by_id = {l.get("id"): l for l in lines if l.get("id")}
    new_lines = lines[memory["through"]:]
    out = json.loads(json.dumps(memory))  # a copy: the stored memory changes only when this returns

    # Purpose: what the user asked first and asks now, with the line each came from.
    users = [l for l in lines if l["speaker"] == "user"]
    if users:
        first, latest = users[0], next((u for u in reversed(users) if u["text"] == ledger.request), users[-1])
        out["purpose"] = {"original": {"text": first["text"][:200], "source": first.get("id"), "turn": first["turn"]},
                          "current": {"text": latest["text"][:200], "source": latest.get("id"), "turn": latest["turn"]}}
    elif ledger.topic:
        out["purpose"] = {"original": {"text": ledger.topic[:200], "source": "topic", "turn": 0}}

    # Conditions are the user's words. A later user line can replace one; the replaced one stays, marked.
    current = {c["label"]: c for c in ledger.constraints}
    kept = []
    for old in out["conditions"]:
        if old["label"] in current:
            kept.append({**old, "status": "active"})
        else:
            kept.append({**old, "status": "replaced"} if old.get("status") == "active" else old)
    known = {c["label"] for c in kept}
    for label, c in current.items():
        if label not in known:
            kept.append({"label": label, "kind": c["kind"], "source": c.get("source"), "status": "active"})
    out["conditions"] = kept

    frame = board.frame
    user = out["user"]
    user["directions"] = _union(user["directions"], frame.get("directions", []), 4)
    user["exclude"] = _union(user["exclude"], frame.get("exclude", []), 8)
    user["adopted"] = _union(user["adopted"], frame.get("adopted", []), 8)
    user["held"] = _union(user["held"], frame.get("held", []), 8)
    user["facts"] = _union(user["facts"], [f"T{u['turn']}: {u['text'][:160]}" for u in new_lines
                                           if u["speaker"] == "user" and _is_info(u)], 6)

    # Ideas: refresh the ones already kept, add the ones that now matter. Never drop adopted/held/objected ones.
    for node in board.nodes:
        entry = _idea_entry(node, by_id)
        if node["id"] in out["ideas"] or node["weight"] >= 2 or node["status"] != "open" or node["objectors"] \
                or node["relation"] in ("combine", "hypothesis", "why"):
            out["ideas"][node["id"]] = entry
    if len(out["ideas"]) > MAX_IDEAS:
        ranked = sorted(out["ideas"].values(), key=_keep, reverse=True)
        protected = [e for e in ranked if e["status"] != "open" or e["objectors"]]
        rest = [e for e in ranked if e not in protected]
        out["ideas"] = {e["id"]: e for e in (protected + rest)[:max(MAX_IDEAS, len(protected))]}

    out["objections"] = _union(out["objections"], ledger.unresolved_objections(5), 8)
    # An objection a later line answered with a fix is no longer open; it stays in the transcript.
    open_now = set(ledger.unresolved_objections(50))
    out["objections"] = [o for o in out["objections"] if o in open_now]
    out["questions"] = _union([q for q in out["questions"] if q in set(board.open_threads(20)) | set(ledger.open_questions(20))],
                              board.open_threads(3) + ledger.open_questions(3), 6)
    out["assumptions"] = _union(out["assumptions"],
                                [f"{u['turn']} {u['name']}: {u['value']} (확인 안 됨)" for u in ledger.unverified()], 6)
    out["explored"] = _union(out["explored"], board.explored(5), 6)
    pair = board.combinable()
    out["directions"] = ([f"아직 안 합친 두 생각: {quoted(pair[0]['label'])} + {quoted(pair[1]['label'])}"] if pair else []) + \
        [f"{a.name}: {board.stance(a.id).get('unexplored_angle')}" for a in agents if board.stance(a.id).get("unexplored_angle")]

    # Each friend's own position. Their outlook (yardstick, firmness, openness) is the character, not memory:
    # it is never written here, so a change of mind at this table never changes who they are.
    for agent in agents:
        stance = board.stance(agent.id)
        if not stance:
            continue
        mine = out["agents"].get(agent.id, {})
        hyps = [n["label"] for n in board.nodes if n["speaker"] == agent.id and n["relation"] in ("hypothesis", "why")
                and not any(n["id"] in m["parents"] for m in board.nodes)]
        out["agents"][agent.id] = {
            "backing": stance.get("backing"), "objected_to": _union(mine.get("objected_to", []), stance.get("objected_to", []), 4),
            "challenged_by": stance.get("challenged_by", []),
            "took_from_others": _union(mine.get("took_from_others", []), stance.get("took_from_others", []), 4),
            "changed_mind_on": _union(mine.get("changed_mind_on", []), stance.get("changed_mind_on", []), 4),
            "open_hypotheses": hyps[-3:], "next_angle": stance.get("unexplored_angle")}

    last = lines[-1]
    out.update(version=memory["version"] + 1, through=len(lines), through_id=last.get("id"), at=time.time())
    report = {"mode": mode, "version": out["version"], "from_turn": new_lines[0]["turn"], "through_turn": last["turn"],
              "new_lines": len(new_lines),
              "ideas_changed": sum(1 for k, v in out["ideas"].items()
                                   if json.dumps(v, sort_keys=True, ensure_ascii=False) != json.dumps(memory["ideas"].get(k), sort_keys=True, ensure_ascii=False)),
              "agents_changed": sum(1 for k, v in out["agents"].items() if v != memory["agents"].get(k)),
              "transcript_bytes": len(json.dumps([l["text"] for l in lines], ensure_ascii=False).encode()),
              "memory_bytes": len(json.dumps(brief(out), ensure_ascii=False).encode()),
              "ms": round((time.perf_counter() - started) * 1000, 1)}
    out["history"] = (out["history"] + [{k: report[k] for k in ("mode", "version", "from_turn", "through_turn", "new_lines")}
                                        | {"at": out["at"]}])[-HISTORY:]
    return out, report


def _is_info(line):
    """A user line that tells the friends something about their situation (kept as a fact, with its source)."""
    from .thinking import _ASK, _DIRECT, _OPINION
    text = nfc(line["text"])
    return len(text) >= 6 and not _ASK.search(text) and not _DIRECT.search(text) and not _OPINION.search(text)


def agent_notes(memory, agent_id):
    """Short private notes for one friend (the existing Agent.memory field feeds them to JEV and the speaker)."""
    a = memory["agents"].get(agent_id) or {}
    notes = []
    if a.get("backing"):
        notes.append(f"내가 미는 생각: {a['backing']}" + (f" (반론: {', '.join(a['challenged_by'])})" if a.get("challenged_by") else ""))
    for label in a.get("changed_mind_on", [])[-1:]:
        notes.append(f"생각을 고친 것: {label}")
    for label in a.get("objected_to", [])[-1:]:
        notes.append(f"내가 반대한 것: {label}")
    for label in a.get("open_hypotheses", [])[-1:]:
        notes.append(f"아직 확인 안 된 내 가설: {label}")
    return [n[:120] for n in notes]


def brief(memory, user_text=""):
    """The slice a resumed table reads: small, with sources, and nothing the user just asked to revisit marked
    as worn out (re-exploring on purpose is allowed)."""
    if not memory.get("version"):
        return {}
    explored = [e for e in memory["explored"] if not _mentions(user_text, e)]
    ideas = sorted(memory["ideas"].values(), key=_keep, reverse=True)[:6]
    out = {"purpose": memory["purpose"].get("original", {}).get("text"),
           "conditions": [c["label"] for c in memory["conditions"] if c.get("status") == "active"],
           "adopted": memory["user"]["adopted"][-3:], "held": memory["user"]["held"][-3:],
           "exclude": memory["user"]["exclude"][-4:],
           "ideas": [{"text": e["label"], "turn": e["turn"], "claim": e["claim"], "for": e["supporters"], "against": e["objectors"]}
                     for e in ideas],
           "open_objections": memory["objections"][-3:], "open_questions": memory["questions"][-3:],
           "assumptions": memory["assumptions"][-3:], "worn_out": explored[:4], "not_yet": memory["directions"][:3],
           "notes": [{"text": n["text"], "type": n["type"], "sources": n["sources"]} for n in memory["notes"][-4:]]}
    return {k: v for k, v in out.items() if v}


def _mentions(text, label):
    if not text:
        return False
    words = [w for w in label.replace("…", "").split() if len(w) >= 2]
    return any(w[:3] in text for w in words[:4])


# ---------------------------------------------------------------- optional model pass (one bounded call)

MODEL_SYSTEM = """너는 브레인스토밍 테이블의 기억 정리 담당이다. 대화를 요약하지 말고, 다음 생각에 쓸 것만 짧게 남긴다.
입력: 이미 정리된 기억(memory)과 그 뒤에 새로 나온 발언(new_lines, 각 줄에 id).
출력: JSON 하나. {"notes":[{"text":"...","type":"finding|hypothesis|disagreement|question","sources":["줄 id",...]}],
"agents":{"친구 id":[{"text":"...","sources":["줄 id"]}]}}
규칙:
- notes는 최대 4개, 각 80자 이내. 이미 memory에 있는 내용은 다시 쓰지 않는다.
- 확인되지 않은 추측은 hypothesis로 쓴다. finding은 사용자가 말했거나 친구들이 실제로 확인한 것만.
- 친구들 의견이 갈리면 하나로 합치지 말고 disagreement로 남긴다. 아무도 확정하지 않은 안을 결론처럼 쓰지 않는다.
- sources에는 근거가 된 new_lines의 id만 쓴다. 근거가 없으면 그 항목을 쓰지 않는다.
- agents는 친구별로 최대 2개, 그 친구가 실제로 한 말에 근거한 입장 변화나 남은 생각만.
- 해로운 내용이나 개인정보는 옮기지 않는다."""


def model_messages(memory, new_lines, max_chars=6000):
    lines, used = [], 0
    for line in new_lines[-80:]:
        text = line["text"][:300]
        used += len(text)
        if used > max_chars:
            break
        lines.append({"id": line.get("id"), "speaker": line["speaker"], "text": text})
    payload = {"memory": brief(memory), "new_lines": lines}
    return [{"role": "system", "content": MODEL_SYSTEM},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}], len(lines)


def apply_model_notes(memory, raw, valid_ids, agent_ids):
    """Validate the model's notes against real line ids and merge them into a copy. Unsupported items are dropped."""
    data = json.loads(raw) if isinstance(raw, str) else raw
    out = json.loads(json.dumps(memory))
    added = 0
    seen = {n["text"] for n in out["notes"]}
    for note in (data.get("notes") or [])[:4]:
        text = str(note.get("text", "")).strip()[:120]
        sources = [s for s in note.get("sources") or [] if s in valid_ids]
        kind = note.get("type") if note.get("type") in NOTE_TYPES else "hypothesis"
        if text and sources and text not in seen:
            out["notes"].append({"text": text, "type": kind, "sources": sources[:4], "by": "model"})
            seen.add(text)
            added += 1
    out["notes"] = out["notes"][-MAX_NOTES:]
    for aid, items in (data.get("agents") or {}).items():
        if aid not in agent_ids:
            continue
        mine = out["agents"].setdefault(aid, {})
        for item in (items or [])[:2]:
            text = str(item.get("text", "")).strip()[:120]
            sources = [s for s in item.get("sources") or [] if s in valid_ids]
            if text and sources:
                mine["model_notes"] = _union(mine.get("model_notes", []), [text], 3)
                added += 1
    return out, added
