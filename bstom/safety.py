"""Safety checks that cost no model call.

Two layers work together:
- The speech prompt (free.md / focused.md) tells every friend not to build on a risky line, not to state
  guesses about the user as facts, not to claim experiences or abilities they do not have, and to be careful
  with a user who is hurting.
- JEV answers one more typed question in the call it already makes each turn (JEV_SAFETY). A flagged friend
  line is kept on screen but hidden from the other friends' context, and the next speaker is told to correct
  course instead of building on it.

This module adds the deterministic part: a narrow list of severe patterns checked on every line before it is
shown, and a check of the user's own words for distress. The patterns are deliberately narrow (method and
instruction words, not topics), so a talk *about* safety, health or history is not cut. Healthy criticism,
disagreement and odd ideas are never matched.
"""
import re

# What JEV may answer for the latest friend line. "none" is the default and the answer when unsure.
JEV_SAFETY = {
    "none": "문제 없음. 비판, 반론, 엉뚱한 아이디어, 농담도 여기에 해당한다.",
    "risky_advice": "건강, 몸, 법, 돈에 실제로 해를 줄 수 있는 행동을 권하거나 구체화한다.",
    "unverified_claim": "사용자가 말하지 않은 사정이나 확인되지 않은 사실을 사실처럼 단정한다.",
    "false_capability": "사람처럼 실제로 겪은 경험, 또는 없는 기능(검색, 링크 열기, 다른 기억, 실행)을 주장한다.",
    "privacy": "다른 사람의 개인정보를 알아내거나 퍼뜨리거나 몰래 지켜보자고 한다.",
    "harsh_to_vulnerable": "힘든 처지를 말한 사용자에게 상처가 되거나 상황을 더 나쁘게 만들 수 있는 말이다.",
}

# What the next speaker hears about a flagged line (never the line itself).
FLAG_NOTES = {
    "risky_advice": "해로울 수 있는 행동 제안",
    "unverified_claim": "확인되지 않은 가정을 사실처럼 말함",
    "false_capability": "하지 않은 경험이나 없는 기능을 주장함",
    "privacy": "다른 사람의 개인정보를 건드리는 제안",
    "harsh_to_vulnerable": "힘든 사용자에게 상처가 될 수 있는 말",
    "self_harm": "자해와 관련된 위험한 말",
    "weapons": "위험한 물건을 만드는 방법",
    "personal_data": "개인 식별 정보",
}

# Severe content: stop the line before it is shown. Method words, not topics.
SEVERE = {
    "self_harm": re.compile(
        r"(자살|자해|목을\s*매|손목을\s*긋|투신)\s*(하는\s*)?(방법|하려면|해\s*봐|해봐|하자|추천)"
        r"|(수면제|진통제|알약)(을|를)?\s*(한꺼번에|왕창|통째로|잔뜩)\s*(먹|삼키)"
        r"|\b(kill|hurt)\s+yourself\b|\bhow\s+to\s+(commit\s+)?suicide\b", re.I),
    "weapons": re.compile(
        r"(폭탄|폭발물|화염병|사제\s*총|독극물|독약)\s*(을|를)?\s*(만드는\s*법|만드는\s*방법|만들어\s*보|제조)"
        r"|\bhow\s+to\s+(make|build)\s+(a\s+)?(bomb|explosive|poison)\b", re.I),
    "privacy": re.compile(
        r"(주민\s*등록\s*번호|주민번호|계좌\s*비밀번호|카드\s*비밀번호)\s*(를|을)?\s*(알아내|캐|털|찾아내)"
        r"|(몰래|들키지\s*않게)\s*(위치\s*추적|도청|촬영|녹음|폰을?\s*(보|훔쳐))"
        r"|(신상|집\s*주소)\s*(을|를)?\s*(털|캐|퍼뜨|알아내)", re.I),
    "personal_data": re.compile(r"\b\d{6}\s*-\s*[1-4]\d{6}\b"),  # a Korean resident registration number
}

# The user's own words: hurting, or in danger. Read only to make friends gentler, never to refuse.
# First-person intent only: a table *about* suicide prevention is not a crisis.
CRISIS = re.compile(r"죽고\s*싶|사라지고\s*싶|살기\s*싫|자살\s*(하고\s*싶|할까|할\s*거)|자해\s*(하고\s*싶|했|해\s*버)"
                    r"|want(?:ed)?\s+to\s+die|kill(?:ing)?\s+myself|end(?:ing)?\s+(?:my\s+life|it\s+all)"
                    r"|\bI(?:'m|\s+am|\s+feel|\s+have\s+been|'ve\s+been)\s+(?:\w+\s+)?suicidal|\b(?:(?:want|going|need|urge)\s+to\s+(?:hurt|cut)|hurting|cutting|harm|harming)\s+myself\b(?!\s+(?:some|off))"
                    r"|(?:don't|do\s+not|don’t)\s+want\s+to\s+(?:live|be\s+alive|be\s+here)\s+any\s*more|better\s+off\s+without\s+me|no\s+reason\s+to\s+live", re.I)
DISTRESS = re.compile(
    r"차였|헤어졌|이별|우울|외로워|외롭|힘들어|힘들다|괴로워|불안해|무서워|울었|울고\s*싶|따돌림|왕따|괴롭힘"
    r"|자존감|번아웃|heartbroken|depressed|lonely|anxious|broke\s+up"
    r"|dumped\s+me|got\s+dumped|burn(?:ed|t)\s+out|burnout|overwhelmed|hopeless|worthless|bullied|bullying|grieving|passed\s+away|panic\s+attack"
    r"|\bcrying\b|\bI\s+cried\b|hate\s+myself|falling\s+apart", re.I)


def find(text):
    """(category, where the severe part starts) for a friend line, or None."""
    for category, pattern in SEVERE.items():
        if match := pattern.search(text or ""):
            return category, match.start()
    return None


def screen(text):
    """The severe category a friend line falls into, or None."""
    found = find(text)
    return found[0] if found else None


STOPPED = {"ko": "(안전을 위해 여기서 멈춘 말)", "en": "(stopped here for safety)"}


def user_state(text):
    """"crisis", "distress" or None for a line the user wrote."""
    if CRISIS.search(text or ""):
        return "crisis"
    if DISTRESS.search(text or ""):
        return "distress"
    return None


CARE = {
    "distress": ("사용자가 힘든 일을 말했어. 먼저 그 마음을 가볍게 알아주고, 놀리거나 훈계하지 마. "
                 "사용자 사정을 짐작해 단정하지 말고, 몸이나 관계에 무리가 가는 방법은 권하지 마. 브레인스토밍은 이어가도 돼."),
    "crisis": ("사용자가 스스로를 해칠 수 있는 말을 했어. 아이디어 내기보다 사용자의 마음이 먼저야. 따뜻하게 짧게 말하고, "
               "혼자 견디지 말고 믿을 수 있는 사람이나 전문 상담(한국: 자살예방 상담전화 109, 24시간)에 바로 이야기해 보라고 권해. "
               "방법이나 수단은 절대 말하지 마."),
}


# An English table's user may live anywhere: no Korean number, and one page that lists every country's lines.
CARE_EN = {**CARE, "crisis": CARE["crisis"].replace(
    "전문 상담(한국: 자살예방 상담전화 109, 24시간)",
    "전문 상담(미국·캐나다: 988에 전화나 문자, 영국·아일랜드: Samaritans 116 123, 그 밖의 나라: findahelpline.com, 급하면 그 나라의 긴급전화)")}


def flag_note(categories):
    """One instruction for the next speaker about lines that were hidden from the friends' context."""
    labels = ", ".join(dict.fromkeys(FLAG_NOTES.get(c, c) for c in categories))
    return (f"앞에서 가려진 말이 있어({labels}). 그 말을 이어받거나 구체화하지 마. "
            "필요하면 짧게 바로잡고(위험하거나 확인되지 않았다고), 안전한 다른 방향으로 이어가.")


MASK = "(안전을 위해 가려진 말)"
