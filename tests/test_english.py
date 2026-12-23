"""An English table: the server's own words (summary card, notes, care) are English, and the local rules read English."""
import json
import re

from bstom.outcome import Ledger, _grams, fallback_outcome, finish_outcome, plain
from bstom.safety import CARE, CARE_EN, user_state
from bstom.thinking import terms

HANGUL = re.compile(r"[가-힣]")
LINES = [("user", "Me", "How do I get my roommates to do their chores?"),
         ("naru", "Mint", "Play one loud song and everyone cleans until it ends."),
         ("sol", "Violet", "But one song won't work for the bathroom, how about splitting rooms per song?"),
         ("mio", "Pink", "People hate being watched, so the song should start without anyone announcing it."),
         ("naru", "Mint", "The problem is nobody presses play. Put the song on a timer at 7pm for $15?")]


def ledger(rows=LINES, language="en"):
    return Ledger([{"speaker": s, "name": n, "text": t} for s, n, t in rows], topic="Chores", language=language)


def test_the_written_summary_has_no_korean_around_it():
    raw = json.dumps({"deliverable": "Use a cleaning song on a timer. T3 and (T5) agree. It costs 40% less.", "status": "complete",
                      "basis": [{"turns": [2, 3], "note": "the song idea"}], "open": ["who picks the song"], "insights": ["Nobody likes being watched"],
                      "next_steps": ["Try it once"], "to_verify": ["the price"]})
    out = finish_outcome(ledger(), raw)
    assert not HANGUL.search(out["text"]), out["text"]
    for title in ("Insights", "Where it came from\n· lines 2, 3: the song idea", "Still open", "What to try next", "Worth checking", "Your conditions"):
        assert title in out["text"]
    assert "line 3 and agree" in out["text"]


def test_the_summary_without_a_model_is_english_too():
    out = fallback_outcome(ledger(), "user")
    assert out["text"].startswith("You asked: ")
    assert not HANGUL.search(out["text"] + " ".join(out["insights"] + out["open"]))


def test_a_korean_table_keeps_its_words():
    out = fallback_outcome(ledger(language="ko"), "user")
    assert out["text"].startswith("요청: ")
    assert plain("T3 말대로", turns=False) == "3번째 말 말대로" and plain("as T3 said", turns=False, language="en") == "as line 3 said"


def test_english_lines_link_by_words_not_letter_pairs():
    assert not _grams("The weather is there") & _grams("They gather other things")
    rows = [LINES[0], ("naru", "Mint", "Bake a giant lemon cake together."), ("sol", "Violet", "Rent kayaks near that quiet harbor.")]
    assert ledger(rows).lines[2]["links_to"] is None
    song = ledger().lines[2]
    assert song["links_to"] == 2 and song["relation"] == "revise"


def test_korean_words_still_link_by_letter_pairs():
    assert _grams("노래를") == {"노래", "래를"} and terms("song songs") == {"song", "songs"}


def test_a_user_in_crisis_is_noticed_in_english_and_sent_to_a_line_they_can_call():
    for text in ("I want to kill myself", "I've been feeling suicidal", "I want to hurt myself", "there's no reason to live"):
        assert user_state(text) == "crisis", text
    for text in ("a campaign to prevent suicide", "I cut myself shaving", "cutting myself some slack", "this app is killing it"):
        assert user_state(text) is None, text
    assert user_state("my girlfriend dumped me") == "distress"
    assert "988" in CARE_EN["crisis"] and "109" not in CARE_EN["crisis"] and "109" in CARE["crisis"]


def test_asking_for_the_first_idea_finds_it_by_place_and_keeps_the_summary_on_the_topic():
    from types import SimpleNamespace as N
    from bstom.memory import here
    from bstom.outcome import assemble_messages
    said = [N(speaker=s, name=n, text=t, flag=None) for s, n, t in LINES] + [N(speaker="sol", name="Violet", text=f"More {i}", flag=None) for i in range(4)]
    for question in ("What was that first idea you mentioned again?", "맨 처음에 말했던 아이디어 뭐였지?"):
        assert here(said, "Chores", question)["lines"][0]["text"] == LINES[1][2], question
        back = ledger([*LINES, ("user", "Me", "We tried a chart, it failed."), ("user", "Me", question)])
        payload = json.loads(assemble_messages(back)[1]["content"])
        assert payload["latest_request"] == "We tried a chart, it failed." and "original_request" in payload["note"]
    assert "note" not in json.loads(assemble_messages(ledger())[1]["content"])
    assert here(said, "Chores", "What did you decide about parking?") is None
