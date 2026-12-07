"""The idea map: published lines grouped into idea nodes and linked by the ledger's relations. No model call.

It reads only the shape of the dialogue (word overlap and links between lines); it never branches on a topic
or on particular words, so it behaves the same for any subject.
"""
import re

from .outcome import _grams

MERGE = 0.42    # 2-gram overlap with an idea node above which a line is the same idea said again
RELATED = 0.05  # share of non-topic words above which an unlinked line is drawn as a branch of a recent idea


def _label(text, limit=34):
    first = re.split(r"(?<=[.!?。])\s+|\n", text.strip())[0]
    return first if len(first) <= limit else first[:limit].rstrip() + "…"


def idea_graph(ledger, topic=""):
    """Ideas as nodes, not lines: a line joins the node it mostly repeats, otherwise opens a new node under the
    idea it took up (ledger link) or under the user's latest question. Edges keep the relation of the line that
    opened the node (extend / object / revise); a merged line that took up another idea adds a cross link."""
    root = {"id": "root", "kind": "root", "label": topic or ledger.topic, "parent": None, "relation": None,
            "lines": [], "weight": 1, "speakers": []}
    nodes, node_of, grams_of, cross = [root], {}, {}, []
    topic_grams = _grams(topic or ledger.topic)
    question = "root"
    for line in ledger.lines:
        own = _grams(line["text"])
        row = {"id": line.get("id"), "turn": line["turn"], "speaker": line["speaker"], "name": line["name"],
               "text": line["text"][:400]}
        if line["speaker"] == "user":
            node = {"id": f"q{line['turn']}", "kind": "question", "label": _label(line["text"]), "parent": "root",
                    "relation": None, "lines": [row], "weight": 1, "speakers": ["user"]}
            nodes.append(node)
            node_of[line["turn"]], grams_of[node["id"]], question = node["id"], set(own), node["id"]
            continue
        best, score = None, 0.0
        for node in nodes[1:]:
            if node["kind"] != "idea" or len(own) < 3:
                continue
            overlap = len(own & grams_of[node["id"]]) / max(1, min(len(own), len(grams_of[node["id"]])))
            if overlap > score:
                best, score = node, overlap
        linked = node_of.get(line["links_to"]) if line.get("links_to") else None
        if best is not None and score >= MERGE:
            best["lines"].append(row)
            best["weight"] += 1
            if line["speaker"] not in best["speakers"]:
                best["speakers"].append(line["speaker"])
            grams_of[best["id"]] |= own
            node_of[line["turn"]] = best["id"]
            if linked and linked != best["id"] and linked != best["parent"]:
                cross.append({"from": linked, "to": best["id"], "relation": line.get("relation") or "extend"})
            continue
        if not linked:
            # No ledger link (a loose follow-up): hang it under the most similar recent idea, if any shares words.
            # Words of the topic are everywhere, so only the other shared words count.
            near = [n for n in nodes[-8:] if n["kind"] == "idea"]
            shared = lambda n: len((own & grams_of[n["id"]]) - topic_grams)
            close = max(near, key=shared, default=None)
            previous = next((n for n in near if n["id"] == node_of.get(line["turn"] - 1)), None)
            # Two shared words anywhere nearby, or one with the line said just before (a reply in passing).
            if close is not None and shared(close) >= 2                     and shared(close) / max(1, min(len(own), len(grams_of[close["id"]]))) >= RELATED:
                linked = close["id"]
            elif previous is not None and shared(previous) >= 1:
                linked = previous["id"]
            if linked:
                line = {**line, "relation": None}
        node = {"id": f"i{line['turn']}", "kind": "idea", "label": _label(line["text"]), "parent": linked or question,
                "relation": line.get("relation") if linked else None, "lines": [row], "weight": 1,
                "speakers": [line["speaker"]]}
        nodes.append(node)
        node_of[line["turn"]], grams_of[node["id"]] = node["id"], set(own)
    children = {}
    for node in nodes[1:]:
        children.setdefault(node["parent"], []).append(node["id"])
    for node in nodes:
        node["children"] = len(children.get(node["id"], []))
        node["branch"] = node["kind"] == "idea" and node["children"] >= 2
        replies = sum(len(l["linked_by"]) for l in ledger.lines if node_of.get(l["turn"]) == node["id"])
        node["weight"] += replies
    unique = {(c["from"], c["to"]): c for c in cross}
    return {"topic": topic or ledger.topic, "nodes": nodes, "links": list(unique.values())[:60]}
