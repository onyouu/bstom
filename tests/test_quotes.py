"""Quotation marks must not nest, pile up or stay open in anything BSTOM writes."""
import re
from types import SimpleNamespace

import pytest

from bstom.config import Settings
from bstom.engine import Session
from bstom.llm import PRACTICE_LINES, MockLLM
from bstom.models import Message
from bstom.nexttopics import _clean
from bstom.outcome import local_insights, plain
from bstom.quotes import bare, quoted, tidy_quotes

MARKS = "“”‘’\"「」『』"


@pytest.mark.parametrize("text,clean", [
    ("“““방금 네가 말한 “축제”에서 생각이 샜어.", "방금 네가 말한 축제에서 생각이 샜어."),
    ("‘‘손으로 돌리는 영화관’’은 어때", "‘손으로 돌리는 영화관’은 어때"),
    ("“열고 안 닫은 말", "열고 안 닫은 말"),
    ("그건 ”좀 이상해", "그건 좀 이상해"),
    ("이름은 ‘달빛 매점’으로 하자", "이름은 ‘달빛 매점’으로 하자"),
    ("그가 “다들 ‘안 돼’라고 했어”라고 하더라", "그가 “다들 ‘안 돼’라고 했어”라고 하더라"),
    ("'맞아'라고 하면 돼", "'맞아'라고 하면 돼"),
    ("don't touch my friends' 5\" pipe, it's fine", "don't touch my friends' 5\" pipe, it's fine"),
    ("I don’t like the ‘big’ one", "I don’t like the ‘big’ one"),
])
def test_tidy_quotes(text, clean):
    assert tidy_quotes(text) == clean
    assert tidy_quotes(clean) == clean  # nothing left to do the second time


def test_a_spoken_line_is_not_one_big_quote_and_does_not_collect_them():
    assert tidy_quotes("“전체를 감싼 말이야.”", line=True) == "전체를 감싼 말이야."
    assert tidy_quotes("“전체를 감싼 말이야.”") == "“전체를 감싼 말이야.”"  # a written piece may be a quote
    assert tidy_quotes("‘가’랑 ‘나’랑 ‘다’ 중에", line=True) == "가랑 나랑 다 중에"


def test_an_excerpt_is_quoted_once_and_cut_between_words():
    assert bare("“““겹친 ‘말’이야") == "겹친 말이야"
    assert quoted("그래서 ‘달빛 매점’이 좋아") == "‘그래서 달빛 매점이 좋아’"
    assert quoted("하나 둘 셋 넷 다섯", 10) == "‘하나 둘 셋 넷…’"


def test_summaries_and_suggestions_are_cleaned():
    assert plain("### 제안\n“““달빛 매점”을 열어요") == "제안\n달빛 매점을 열어요"
    assert _clean("‘달빛 매점’과 ‘별빛 매점’", 60) == "‘달빛 매점’과 ‘별빛 매점’"


def test_the_summary_without_a_model_never_quotes_a_quote():
    ideas = [{"name": "민트", "text": "‘달빛 매점’이라는 이름으로 밤에만 여는 매점을 하자"}]
    disputed = ["T3 보라: 근데 “밤에만” 열면 손님이 적어서 어려울 것 같아"]
    for language in ("ko", "en"):
        lines = local_insights(SimpleNamespace(language=language, lines=[]), ideas, [], disputed)
        assert len(lines) == 2
        for line in lines:
            assert tidy_quotes(line) == line and sum(c in MARKS for c in line) == 2, line
            assert not re.search(r"\bT\d", line)


@pytest.mark.asyncio
@pytest.mark.parametrize("language", ["ko", "en"])
async def test_practice_friends_do_not_repeat_the_last_line_back(tmp_path, language):
    cfg = Settings(_env_file=None, data_dir=str(tmp_path), mock_chunk_delay=0)
    s = Session("축제 “부스” 정하기" if language == "ko" else "Pick a “booth”", MockLLM(cfg), cfg, language=language)
    s.messages.append(Message("user", "나", "우리 반 ‘부스’를 정하고 싶어", id="u"))
    said = []
    for i in range(12):
        agent = s.agents[i % 3]
        decision = await s.provider.decide(agent, s.view(), s)
        assert not any(c in MARKS for c in decision.thought)
        said.append(decision.thought)
        s.messages.append(Message(agent.id, agent.name, decision.thought, id=f"m{i}"))
    assert len(set(said)) >= 9 and max(map(len, said)) < 180
    assert all(re.search("[가-힣]", t) if language == "ko" else t.isascii() for t in said)


def test_practice_lines_cover_every_friend():
    for lines in PRACTICE_LINES.values():
        assert set(lines) == {"naru", "sol", "mio"} and all(len(v["talk"]) >= 5 and v["user"] for v in lines.values())
