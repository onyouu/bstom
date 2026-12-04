"""Small, source-backed dialogue context; never invent summaries or agreement."""


def pack(message):
    return {"id": message.id, "speaker": message.speaker, "name": message.name,
            "text": message.text[:2000 if message.speaker == 'user' else 360], "finished": message.finished,
            "interrupted": message.interrupted, "reply_to": message.reply_to}


def dialogue_context(messages, agents, retained_ids=()):
    published = [m for m in messages if m.text]
    by_id = {m.id: m for m in published}
    own = {a.id: [m for m in published if m.speaker == a.id][-2:] for a in agents}
    users = [m for m in published if m.speaker == "user"]
    selected = {m.id for m in published[-7:]}
    selected.update(m.id for turns in own.values() for m in turns)
    selected.update(m.id for m in users[-3:] + users[:1])
    selected.update(mid for mid in list(retained_ids)[-4:] if mid in by_id)
    # Restore actual antecedents for the recent response chains (at most two hops).
    frontier = set(selected)
    for _ in range(2):
        parents = {by_id[mid].reply_to for mid in frontier if mid in by_id}
        frontier = {mid for mid in parents if mid in by_id and mid not in selected}
        selected.update(frontier)
    # Prefer direct recent/user/own/pinned sources if many chains would grow context.
    candidates = [m for m in published if m.id in selected]
    priority = {m.id for m in published[-7:] + users[-3:] + users[:1]}
    priority.update(m.id for turns in own.values() for m in turns)
    priority.update(retained_ids)
    extras = [m for m in candidates if m.id not in priority][-8:]
    keep = priority | {m.id for m in extras}
    candidates = [pack(m) for m in candidates if m.id in keep]
    return {"sources": candidates,
            "own_previous": {aid: [m.id for m in turns] for aid, turns in own.items()},
            "user_direction": [m.id for m in users[-3:]],
            "retained": [mid for mid in list(retained_ids)[-4:] if mid in by_id],
            "note": "원문과 의도된 응답 연결이다. 연결만으로 질문 해결·동의·합의를 추정하지 않는다. 최신 사용자 의도와 원문을 읽고 판단한다."}


def response_target(view, reply_to):
    if not reply_to:
        return None
    return next((m for m in view.get("dialogue", {}).get("sources", [])
                 if m["id"] == reply_to), None)


def speech_turn_context(view, agent_id=None, reply_to=None):
    """Expose turn order using existing source IDs, without judging what was solved."""
    sources = [m for m in view.get("dialogue", {}).get("sources", []) if m.get("text")]
    ids = [m["id"] for m in sources]
    target_index = ids.index(reply_to) if reply_to in ids else None
    user_indexes = [i for i, m in enumerate(sources) if m["speaker"] == "user"]
    last_user_index = user_indexes[-1] if user_indexes else None
    return {
        "latest_message_id": ids[-1] if ids else None,
        "reply_target_id": reply_to if target_index is not None else None,
        "following_target_ids": ids[target_index + 1:][-7:] if target_index is not None else [],
        "latest_user_id": ids[last_user_index] if last_user_index is not None else None,
        "following_user_ids": ids[last_user_index + 1:][-7:] if last_user_index is not None else [],
        "your_previous_ids": [m["id"] for m in sources if m["speaker"] == agent_id][-2:],
        "note": "ID는 dialogue.sources의 실제 원문을 가리킨다. 뒤에 말이 이어졌다는 사실만으로 답변 완료·합의·해결을 뜻하지 않는다.",
    }
