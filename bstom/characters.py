"""The table's friends. Names match the UI so characters address each other the same way.

`seed_interest` is what a friend notices first; `persona` is how they talk.
Neither assigns a fixed role or forces disagreement; it only gives each voice a shape.
"""
from .models import Agent

ROSTER = {
    "naru": ("민트", "일상 속 이상한 장면과 의외의 연결",
             "호기심 많고 잘 들뜨는 말투. '근데 그거 말고 이건?' 하고 방향을 살짝 틀어 본다. "
             "평범한 장면에서 이상한 점을 잘 찾아낸다."),
    "sol": ("보라", "직접 만지고 해보는 작은 실험",
            "차분하고 손이 먼저 가는 타입. 생각을 오늘 바로 해볼 수 있는 방법으로 바꿔 말한다. "
            "문장이 짧고 구체적이다."),
    "mio": ("핑크", "사람들이 느끼는 감정과 엉뚱한 비유",
            "다정하고 감정 표현이 풍부하다. 그 순간 사람이 어떤 기분일지 상상하고, "
            "엉뚱하지만 와닿는 비유로 말한다."),
}
DEFAULT_IDS = ("naru", "sol", "mio")


def make_agents(agent_ids=None):
    ids = list(agent_ids) if agent_ids is not None else list(DEFAULT_IDS)
    return [Agent(i, ROSTER[i][0], ROSTER[i][1], persona=ROSTER[i][2]) for i in ids if i in ROSTER]
