"""The table's temperature reads meaning as well as words (bstom/meaning.py, compass.newness)."""
import asyncio
import json
import time
from types import SimpleNamespace

import httpx
import pytest

from bstom.compass import FRESH_LINES, freshness, newness
from bstom.engine import Session
from bstom.llm import CallGate, make_provider
from bstom.meaning import RETRY_AFTER, RETRY_SLOW, MeaningReader, unit
from test_compass import Circling, lines_of, live_settings
from test_openrouter import config


def session():
    return SimpleNamespace(calls=0, call_counts={}, emit=lambda *a, **k: None)


def answer(vectors):
    # Out of order on purpose: the reader goes by index.
    return httpx.Response(200, json={"data": [{"index": i, "embedding": v} for i, v in reversed(list(enumerate(vectors)))],
                                     "usage": {"prompt_tokens": 9, "cost": 0.0000001}})


def reader(tmp_path, handler):
    return MeaningReader(config(tmp_path), httpx.AsyncClient(transport=httpx.MockTransport(handler)))


def talk(vectors):
    lines = [{"id": f"m{i}", "speaker": "sol", "text": f"말{i}"} for i in range(len(vectors))]
    return lines, {f"m{i}": unit(v) for i, v in enumerate(vectors)}


def axis(i, size=12):
    return [float(k == i) for k in range(size)]


def test_the_same_idea_in_new_words_is_cold_and_a_new_idea_is_warm():
    same, vectors = talk([axis(0), [1, .1] + [0] * 10, [1, 0, .1] + [0] * 9, [1, 0, 0, .1] + [0] * 8, [1, .05] + [0] * 10])
    assert newness(same, vectors) == 0
    fresh, others = talk([axis(i) for i in range(6)])
    assert newness(fresh, others) == 1


def test_newness_waits_for_every_recent_line_and_skips_the_user():
    lines, vectors = talk([axis(i) for i in range(6)])
    del vectors["m5"], vectors["m4"]
    assert newness(lines, vectors) == 1                     # the newest two are still on their way: read up to m3
    gone = {k: v for k, v in vectors.items() if k != "m3"}
    assert newness(lines, gone) is None                     # three behind is too old to go by
    assert newness(lines[:1], vectors) is None              # nothing came before it
    lines.insert(3, {"id": "u", "speaker": "user", "text": "나"})
    assert newness(lines[:-1], vectors) == 1                # the user's line needs no vector
    old, some = talk([axis(i) for i in range(FRESH_LINES + 3)])
    del some["m0"]
    assert newness(old, some) == 1                          # an old line without one is only left out


@pytest.mark.asyncio
async def test_the_reader_sends_the_lines_and_puts_the_answers_back_in_order(tmp_path):
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        assert request.headers["authorization"] == "Bearer fake-router"
        return answer([[3, 4], [0, 2]])

    r = reader(tmp_path, handler)
    vectors = await r.read(session(), ["가" * 5000, "나"])
    assert [list(v) for v in vectors] == [pytest.approx([.6, .8]), [0, 1]]
    assert seen[0]["model"] == "baai/bge-m3" and len(seen[0]["input"][0]) == 600
    await r.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("response", [httpx.Response(500), httpx.Response(200, json={"data": []}), httpx.Response(200, text="oops"),
                                      httpx.Response(200, json={"data": [{"index": 0, "embedding": [0, 0]}]})])
async def test_a_bad_answer_is_no_answer_and_is_not_asked_again_at_once(tmp_path, response):
    calls = []
    r = reader(tmp_path, lambda request: calls.append(1) or response)
    assert await r.read(session(), ["가"]) is None
    assert await r.read(session(), ["가"]) is None and len(calls) == 1
    assert 0 < r.retry_at - time.monotonic() <= RETRY_AFTER and not r.disabled
    await r.close()


@pytest.mark.asyncio
async def test_a_slow_answer_is_tried_again_soon(tmp_path):
    def slow(request):
        raise httpx.ReadTimeout("slow")

    r = reader(tmp_path, slow)
    assert await r.read(session(), ["가"]) is None
    assert 0 < r.retry_at - time.monotonic() <= RETRY_SLOW < RETRY_AFTER
    await r.close()


@pytest.mark.asyncio
async def test_a_refused_key_switches_the_reader_off(tmp_path):
    r = reader(tmp_path, lambda request: httpx.Response(401))
    assert await r.read(session(), ["가"]) is None and r.disabled
    await r.close()


@pytest.mark.asyncio
async def test_the_reader_is_only_there_when_switched_on(tmp_path):
    off = config(tmp_path)
    on = off.model_copy(update={"semantic_heat": True})
    for cfg, there in ((off, False), (on, True)):
        provider = make_provider(cfg, CallGate(cfg))
        assert (provider.meaning is not None) is there
        await provider.close()


class Paraphrasing(Circling):
    """Every line uses new words, every line means the same: the word count alone hears a lively table."""
    WORDS = [f"{a}{b}{c}" for a in ("bal", "dor", "fin", "gam", "hul") for b in ("eki", "opa", "utu", "ira", "ebo") for c in ("",)] + [f"{b}{a}" for a in ("bal", "dor", "fin", "gam", "hul") for b in ("eki", "opa", "utu", "ira", "ebo")] + [f"{a}{b}" for a in ("wen", "jop", "kis", "lum", "nov") for b in ("eki", "opa", "utu", "ira", "ebo")] + [f"{b}{a}" for a in ("wen", "jop", "kis", "lum", "nov") for b in ("eki", "opa", "utu", "ira", "ebo")]

    def __init__(self, settings, vectors):
        super().__init__(settings)
        self.meaning = SimpleNamespace(read=vectors)

    async def stream(self, agent, view, decision, session):
        self.moves.append((view.get("turn_shape") or {}).get("move"))
        n = len(self.moves) * 3
        async with self.counted(session, "speech"):
            text = " ".join(self.WORDS[(n + k) % len(self.WORDS)] for k in range(3)) + "."
        yield text


async def run(tmp_path, vectors):
    provider = Paraphrasing(live_settings(tmp_path), vectors)
    s = Session("동아리 이름", provider, provider.settings, conversation_style="focused", drift="wild")
    await s.start()
    try:
        until = time.monotonic() + 20
        while not s.awaiting_user and time.monotonic() < until:
            await asyncio.sleep(.02)
        return s, [e["data"] for e in s.events if e["type"] == "table_heat"], sum(m.speaker != "user" for m in s.messages)
    finally:
        await s.end("test")


@pytest.mark.asyncio
async def test_a_table_that_repeats_itself_in_other_words_ends_sooner_with_meaning_than_without(tmp_path):
    async def same(session, texts):
        return [unit([1, 0]) for _ in texts]

    async def silent(session, texts):
        return None

    _, heat, with_meaning = await run(tmp_path / "a", same)
    s, plain, without = await run(tmp_path / "b", silent)
    assert heat[-1]["words"] > .9 and heat[-1]["meaning"] == 0 and heat[-1]["heat"] == 0
    assert "meaning" not in plain[-1] and plain[-1]["heat"] == plain[-1]["words"]   # no answer: words alone, the table goes on
    assert with_meaning < without
