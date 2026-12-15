# BSTOM Phase 2 보고 — Conversation & Thinking Engine (2026-12-09)

설정 스위치: `THINKING_ENGINE` (기본 true). false면 v22 동작이 그대로 돌아온다(테스트로 확인, 13절).
테스트: `.venv/Scripts/python.exe -m pytest -q` → 260 passed (Phase 1 끝 234 + Phase 2 신규 26, 기존 테스트 6개는 정책 변경에 맞춰 기대값 수정). `npm run build`, `npm run check` 통과.

**이 보고의 한계(먼저 읽기).** 실제 모델로 새 엔진을 돌린 대화는 아직 없다. 유료 호출은 0회다. 아래 "개선"은 코드 동작·모의 실행·기존 로그 재생으로 확인한 것이고, 대화 품질이 좋아졌다는 측정은 아니다. 실제 비교는 10절의 계획대로 예산 승인 후 돌린다.

---

## 1. 발견한 문제와 원인 (기존 로그 측정)

측정 자료: 이 PC의 `data/*.jsonl` 이벤트 로그(친구 발언 2,340줄)와 서버 기록 사본 36개 중 친구 발언 3줄 이상인 30개(3,921줄). 판정은 새로 만든 규칙 기반 도구(`tools/thinking_stats.py`, 모델 호출 없음)다. 단어 겹침 기반이라 의미 판단의 근사치다.

| 문제 | 측정 | 원인 (코드) |
|---|---|---|
| 아무도 말할 게 없어도 누군가 말함 | JEV가 "wait"을 고른 230번 중 229번이 엔진에서 다른 친구 발언으로 바뀜(`brainstorm_continuation` 223, `unanswered_user` 6) | `decide_all`이 활성 발언이 없으면 wait을 항상 덮어씀. 그 뒤 `decision_loop`의 브리지도 요청이 없으면 무조건 한 명을 세움 |
| 회의처럼 도는 순번 | 같은 친구 연속 발언 21/2,340줄 (0.9%) | `share_floor`가 같은 친구 두 번 연속을 무조건 막고, 3줄 안에 빠진 친구를 강제로 넣음 |
| 모드 차이가 거의 없음 | 첫 25줄 기준 10줄당 새 가지: 심층 3.23 · 적당히 2.36 · 마음껏 2.28. 가설 수: 심층 0. 결합: 적당히 0.11/10줄 | 모드는 허용 움직임 목록·고정 앵커(적당히=사용자 말 뒤 3줄)·발언자 가중치만 달랐음. 심층에 "왜/가설" 움직임이 없었고, 적당히에 "합치기"가 없었음. 비-wild는 몇 줄마다 `branch`를 강제 |
| 사용자 방향 요청이 금방 묻힘 | 전자명함 테이블(a03a3ff1): 사용자 "셋다 마케팅 전략이 영상만 찍는거야?" 직후 30줄은 '영상' 4줄로 줄었다가, 이후 2,318줄 중 535줄(23%)에 다시 등장 | 사용자 말을 지시/의견으로 구분하지 않음. "X만 하는 거야?"를 방향 요청으로 읽는 장치가 없음 |
| 사소한 세부 매몰 | 프로필 사이트 테이블(828de308): 사용자 목표는 "프로필 등록이 많아지게"인데 T6부터 버튼 밑줄 색·스피너·0.2초 모션으로 감 | 반복 감지(`narrow`)가 6줄 안 같은 단어만 봄. 단어가 계속 바뀌는 세부 손질은 못 잡음 |
| 같은 생각 반복 | 테이블 전체 기준 반복 비율 0.176(규칙 판정), 2,714줄 테이블은 0.227 | 반복 감지가 표면(말버릇·첫/끝 단어·대신/말고)에만 있었음 |

비교를 위해 영어 테이블에서 기존 단어 2글자 조각(`_grams`)이 영어 단어를 2글자로 잘라 모든 문장이 서로 겹치는 문제도 확인했다(음악 태깅 85줄이 아이디어 3개로 뭉침). 생각 판은 영어를 단어 단위로 비교한다. Ledger와 지도는 이 문제를 그대로 갖고 있다(13절).

## 2. 재사용한 기존 기능

- **JEV 한 번 호출**: 새 판단(흐름·움직임·사용자 의도)은 같은 호출의 질문으로 추가했다. 호출 수는 그대로다.
- **Ledger** (`outcome.py`): 줄 연결(`links_to`, extend/object/revise), `open_objection`·`narrow`·`untested` 신호, `stalled`. 생각 판은 Ledger 연결 위에 쌓는다. 기존 `steer` 보정은 흐름 방향 바꾸기가 없을 때 그대로 쓴다.
- **움직임**: 기존 8개(build·twist·leap·try·tease·reframe·pick·branch) 유지, 없던 것만 추가(combine·why·hypothesis·challenge·revise·react·ask).
- **`contribution`** (focused): 상호작용 종류(답하기·발전·이견 등)로 그대로 두고, 새 `move`는 생각의 방향으로 나눴다.
- **outlook** (yardstick/firmness/openness): 그대로. 입장 수정 지시는 고집 수치를 덮지 않고 "납득되면" 조건으로만 건다.
- **`awaiting_user` 대기 상태와 "이어가기"**: 새 대기(휴식)도 같은 상태를 쓴다. 기다리는 동안 판단 루프가 호출하지 않는 동작이 이미 있었다.
- **GOAL_CARD는 켜지 않았다.** 사용자 의도는 JEV 질문 + 규칙으로 읽는다.

## 3. JEV 및 발화 정책 변경

JEV 같은 호출에 질문 3개 추가(`JevSelector.thinking_questions`):

| 질문 | 선택지 | 쓰는 곳 |
|---|---|---|
| `flow` | progressing · repeating · circling · detail · drifting · needs_user | 방향 바꾸기, 휴식, 셋째 친구 합류 시점 |
| `move` | 그 모드의 움직임 + ask + auto | 뽑힌 친구의 이번 움직임(기존엔 무작위) |
| `user_intent` | redirect · direction · opinion · question · info · chat · none | 사용자 틀 갱신(규칙보다 우선, 사용자 말 하나에 한 번) |

새 답이 없거나 이상하면 무시한다(`optional`). 발언 결정 자체는 깨지지 않는다(테스트).

`wait` 뜻 변경: "다른 친구가 말하는 중"에서 "지금 말해 봐야 반복일 뿐이거나 사용자만 아는 정보가 필요"까지 포함. 발언자 지시문도 "보통은 이어 가되 wait 가능"으로 바꿨다.

## 4. 모드별 차이

`bstom/variety.py` `DRIFT`:

| | 마음껏 (발산) | 적당히 (결합) | 파고들기 (심층) |
|---|---|---|---|
| 움직임 | leap·reframe·branch·twist·combine·build·tease·pick·hypothesis·react | build·combine·challenge·twist·reframe·pick·branch·try·revise·tease·react | why·hypothesis·challenge·build·reframe·revise·pick·try·react |
| 주제로 당기기 | 연상만 이어질 때(drifting)만 | 사용자 말 뒤 3줄 이상이면서 막혔거나, 8줄 이상 | 매 턴 핵심 질문(원인·가정 중심 문구) |
| 막혔을 때 (`REDIRECT`) | 안 간 쪽으로 leap | 두 생각 combine (판에서 합칠 만한 쌍을 예로 줌) | why / hypothesis |
| 세부 매몰 | leap | branch(목적으로 한 단계 위로) | why |
| 발언자 가중치 | 새로움 1.3 | 1:1 | 관련성 1.5 |

- 고정 순서는 없다. 강제 `branch` 규칙은 지웠다.
- 방향 바꾸기는 한 번만 한다. 6줄 안에는 다시 하지 않는다.
- revise·ask·react는 무작위로 뽑히지 않고, JEV나 흐름이 고를 때만 나온다.
- 길이는 움직임을 따른다. react는 한마디, ask는 한 문장이다. combine·why·hypothesis·revise·challenge는 한마디로 짧아지지 않는다. 상한은 올리지 않았다.
- 사용자가 세부를 직접 물었으면 세부 매몰로 보지 않는다(`asked_detail`).

## 5. 상태 구조 (`bstom/thinking.py` `IdeaBoard`)

- **아이디어 노드**:
  - 필드: id, label, origin(원 발화 id), speaker, parents(합치기는 2개), relation, depth, weight, supporters, objectors, status(open/adopted/held), revisits.
  - 노드는 발화가 아니라 생각 단위다. 비슷한 말은 같은 노드에 합친다. 비교 대상은 노드 안 개별 발화이고, 합집합이 아니다(합집합은 커지면서 테이블 전체를 삼켰다).
- **발화별 관계**: user · branch · develop · object · revise · combine · question · hypothesis · why · reframe · revisit · circle · repeat · detail · react · agree.
- **친구별 입장** (`stance`):
  - 미는 생각, 반론한 친구, 반론한 생각, 다른 친구에게서 가져온 생각, 생각을 바꾼 곳, 최근 움직임.
  - 아직 안 꺼낸 시선: 캐릭터별 3개를 돌려 쓴다. 고정 역할이 아니라 맞을 때만 쓰라는 선택지다.
- **사용자 틀** (`frame`): directions, exclude, opinions, questions, adopted, held, last_kind, redirect{away_from}, asked_detail.
- **흐름** (`flow`): 마지막 사용자 말 이후 친구 줄만 본다.
- **저장**:
  - `snapshot()["thinking"] = board.export()`: 노드 60개, frame, flow, explored, open, stats.
  - 모델 호출 없이 매 턴 증분으로 갱신한다. 앞 줄이 바뀌면(안전 가림 등) 처음부터 다시 만든다.

## 6. 반복 탐지

이중 구조다.
1. **규칙 판(모든 경우)**: 같은 노드에 새 조건·변경·검증 표지 없이 합쳐지면 repeat. 6줄 넘게 지나 돌아오면 circle, 새 근거가 있으면 revisit. 작은 세부 단어가 최근 6줄 중 3줄이면 detail(사용자가 세부를 물었으면 제외).
2. **JEV `flow`(같은 호출)**: 단어가 달라도 같은 생각이면 repeating으로 판단하게 했다. 규칙값은 `state.table.flow_by_rules`로 참고만 준다. JEV 답이 있으면 JEV를 우선한다.

8가지 구분 대응: 같은 생각 반복=repeat, 생산적 심화=develop/why/hypothesis, 중요한 재검토=revisit, 새 조건 하의 수정=revise, 사소한 세부=detail, 되돌아옴=circle, 새 가지=branch/reframe, 결합=combine.

규칙 판 확인(서버 기록, 줄 단위 출력 직접 읽음):
- 828de308: 세부 매몰을 T10부터 잡는다.
- 다른 6개 테이블: detail 오탐이 0~4줄이다.
- 의미 반복(말만 바뀐 같은 안)은 규칙이 거의 못 잡는다. 음악 태깅에서 T22가 T9 재진술인데 놓쳤다. 이 부분은 JEV `flow`에 맡겼지만 아직 실측하지 않았다.

임베딩은 쓰지 않았다. 규칙 + 이미 하는 JEV 호출로 먼저 측정한 뒤 판단한다.

## 7. 발화자·대기 정책

- **사용자 말에 아직 답이 없음**: 반드시 누군가 답한다(변경 없음).
- **JEV가 wait을 고름**:
  - 흐름이 막혔고 그 모드의 방향 바꾸기를 이미 했는데(2~6줄 전) 그대로면 쉰다.
  - 친구가 사용자에게 물었고(마지막 줄이 ?) 흐름이 needs_user면 쉰다.
  - 그 밖에는 예전처럼 이어 간다.
- **쉼(`rest`)**:
  - `awaiting_user=True`로 두고 `conversation_rest` + `conversation_idle` 이벤트를 낸다.
  - 이후 사용자 말이나 "이어가기" 전까지 JEV·발화 호출은 0회다(테스트: 0.6초 동안 판단 호출 1회 그대로, 브리지 발화 없음).
- **브리지**(아무도 안 나설 때): 같은 쉼 조건이면 쉬고, 아니면 예전처럼 한 명을 세운다.
- **`share_floor`**:
  - 방금 말한 친구도 한 줄 더 할 수 있다: 자기에게 온 질문에 답(contribution=answer), 자기 생각을 고침(revise), 원인·가설을 팔 때(why/hypothesis). 세 줄 연속은 안 된다. 테이블이 막혀 있으면 안 된다.
  - build·develop만으로는 연속 발언이 안 된다. v20에서 JEV가 방금 말한 친구를 다시 고른 경우가 130쌍 중 128쌍이었기 때문이다.
  - 빠진 친구 합류: 3줄에서 5줄로 늘렸다. 막혀 있으면 3줄이다. 두 친구가 몇 줄 주고받을 수 있다.
  - 독점 방지: 최근 4줄 중 2줄이면 넘긴다(연속 허용 시 6줄 중 4줄).
- **대기 중 유료 모델 폴링 없음.**

## 8. 사용자 요청 대 의견

- **규칙(`_user`)**:
  - "X 말고/빼고/제외하고"는 exclude로 읽는다.
  - "X만 …거야/건가/냐?"는 X를 벗어나라는 요청(redirect)으로 읽는다. 단어 목록이 아니라 문형이다.
  - "다른 거/방법/전략" + 요청 또는 질문도 redirect다.
  - 그 밖에 지시 어미는 direction, "것 같아/좋겠다/나는"은 opinion, 물음은 question, 나머지는 info다.
- **확인한 5문장**:

  | 문장 | 읽은 결과 |
  |---|---|
  | "영상만 찍는거야?" | redirect, 벗어날 것: 영상 |
  | "영상 말고 다른 판매 전략" | redirect, 벗어날 것: 영상 |
  | "나는 영상이 제일 좋은 것 같아" | opinion |
  | "어떻게 팔지?" | question |
  | "가게는 강남에 있어" | info |

- **JEV `user_intent`**가 규칙과 다르면 JEV를 따른다(사용자 말당 한 번). 예: "셋 다 비슷한 얘기만 하네"는 규칙으로 못 잡지만 JEV가 redirect라고 하면, 방금 친구들이 한 생각들을 벗어날 대상으로 잡는다.
- **발언자 지시**:
  - redirect: "‘영상’ 쪽 말고 다른 방향을 원했어. 다시 꺼내야 하면 무엇이 다른지 밝혀." 다음 사용자 말까지 유지한다.
  - opinion: "네 기준으로 판단해서 동의/반대 이유." (기존 USER_REPLY_HINT와 같은 방향)
  - direction: 따라야 할 방향으로 그대로 준다.
  - 사용자가 마음에 들어 한 생각(adopted)과 보류한 생각(held)도 지시에 넣는다.
- **사용자에게 묻기**: 흐름이 needs_user일 때 move `ask`를 쓴다(필요한 것 하나만). 물은 뒤에만 쉰다. 친구끼리의 질문은 평소처럼 친구가 받는다.

## 9. 파일과 설정

| 파일 | 변경 |
|---|---|
| `bstom/thinking.py` (신규) | IdeaBoard, 사용자 틀, 흐름, 입장, export, FLOWS, USER_INTENTS |
| `bstom/variety.py` | 움직임 7개 추가, MOVE_LABELS, 모드별 DRIFT(about 포함), ANCHOR 재작성, REDIRECT, SITUATIONAL, pick_move에서 강제 branch 제거, turn_shape(move·flow·table·redirected_lately), v22 그대로인 LEGACY_DRIFT·legacy_turn_shape |
| `bstom/jev.py` | thinking_questions, optional, WAIT_CHOICE, 쉼 처리, share_floor·goes_on, 참여자 stance |
| `bstom/engine.py` | board, thinking(), current_flow, note_reading, redirected_lately/redirect_failed, rest_reason, rest, stance, table_view, 스냅숏 thinking, 발화 경로에 move/flow/table 전달, 브리지 앞 쉼 |
| `bstom/models.py` | `Decision.move` |
| `bstom/prompts.py` | thinking_hints(모드·사용자 틀·입장), context에서 thinking/stance 제외 |
| `bstom/config.py` | `thinking_engine: bool = True` |
| `src/prototype/main.tsx` | 대기 이유별 안내(needs_user, stalled) |
| `static/index.html` | 캐시 태그 `ui-20261209b` |
| `tools/thinking_stats.py` (신규) | 저장된 테이블의 생각 판 수치·줄별 관계 |
| `tests/test_phase2.py` (신규) | 26개 |
| `tests/test_drift.py`, `test_turn_balance.py`, `test_dialogue.py` | 새 정책에 맞춘 기대값 |
| `MANUAL.md` | 생각 뻗기 표, 한 줄이 나오기까지, 매 턴 지시, 저절로 일어나는 일, 설정 |

## 10. 실제 대화 비교 (구 대 신)

**아직 하지 않았다.** 유료 호출이 필요하다. 준비된 것:
- 같은 조건 비교: `THINKING_ENGINE=false`로 v22 동작을 그대로 돌릴 수 있다(테스트로 질문 22개, wait 문구, v22 턴 모양, 바닥 규칙 동일 확인).
- 판정 도구: `tools/thinking_stats.py`는 무료이고 저장된 테이블에서 바로 돈다. 품질 루브릭 채점은 기존 `tools/grade_offline.py` 방식(다른 모델이 블라인드 채점)을 쓴다.
- 제안 규모: 시나리오 13개 × 모드 3 × 엔진 2 × 20줄 = 78 테이블. 실측 단가(발화 $0.0026 + JEV $0.00045)로 대화 약 $4.8, 채점 약 $1~2. 축소판(시나리오 6개)은 약 $2.5.

기존 로그 기준선(구 엔진, 첫 25줄, 서버 테이블 26개):

| 모드 | 테이블 | 줄 | 새 가지/10줄 | 최대 깊이 | 결합/10줄 | 가설·왜/10줄 | 반론/10줄 | 반복 비율 | 세부 비율 |
|---|---|---|---|---|---|---|---|---|---|
| 심층 | 5 | 99 | 3.23 | 6.8 | 0.10 | 0.00 | 0.61 | 0.000 | 0.000 |
| 마음껏 | 7 | 145 | 2.28 | 7.0 | 0.07 | 0.07 | 0.97 | 0.000 | 0.090 |
| 적당히 | 14 | 275 | 2.36 | 6.1 | 0.11 | 0.04 | 0.80 | 0.018 | 0.018 |

표본이 작고(모드당 5~14), 규칙 판정의 정밀도는 사람이 확인하지 않았다.

## 11. 모드별 테스트 결과

자동(모델 없음):
- 마음껏에만 leap가 있다.
- 적당히에만 combine이 무작위로 나온다.
- 심층에만 why·hypothesis가 있다. 심층은 매 턴 핵심 질문에 붙는다.
- 적당히: 3줄에선 안 당기고 8줄에선 당긴다. 막히면 당긴다.
- 마음껏: 표류할 때만 당긴다.
- 막힘 대응: 모드별 방향 바꾸기는 한 번이고, 6줄 안엔 다시 하지 않는다.
- JEV move는 그 모드 안에서만 받는다.

모의 실행(MockLLM, 세 모드, "전자명함" + "영상 말고 다른 판매 전략"):
- 세 모드 모두 오류 없이 52줄을 돌았다.
- 사용자 틀이 redirect(벗어날 것: 영상)로 저장됐다.
- 모의 대사는 같은 말을 되풀이하므로 흐름이 repeating으로 잡혔고, 25줄 동안 방향 바꾸기가 약 7줄 간격으로 3번 나왔다(연속 없음).
- 모의 대사는 지시를 따르지 않으므로 품질 근거가 아니다.

## 12. 토큰·호출 비교

- **호출 수**: 줄당 JEV 1 + 발화 1, 그대로다. 새 호출 없음.
- **입력 크기**: 같은 대화를 6·11·21·41줄 시점으로 잘라 Phase 2 부분을 넣은 것과 뺀 것을 비교했다(서버 테이블 6개, 24시점).

  | | 중앙값 증가 | 비율 |
  |---|---|---|
  | JEV 요청 | +3,400 bytes | ×1.13 |
  | 발화 프롬프트 | +302 bytes | ×1.02 |

- 처음엔 JEV가 ×1.18이었다. 움직임 선택지에 발화용 긴 설명 대신 짧은 라벨을 쓰고, 모드 설명 중복을 빼서 줄였다.
- **비용 영향(추정, 미측정)**: JEV 가격이 입력에 비례한다면 호출당 약 +$0.00006, 발화는 +2% 수준이다.
- **절감 가능성**: 쉼이 생기면 이후 호출이 0이 된다. 다만 쉼이 실제로 얼마나 자주 생기는지는 측정하지 않았으므로 절감액은 주장하지 않는다.

## 13. 남은 문제와 부작용

- **실모델 미검증.** JEV가 새 질문(flow·move·user_intent)을 얼마나 정확히 답하는지 모른다. 특히 needs_user 오판이 잦으면 테이블이 너무 일찍 조용해질 수 있다(쉼은 "물은 뒤"로 제한해 둠).
- **규칙 판의 한계.** 의미 반복을 못 잡는다. 비교 기준(MERGE 0.42, 세부 3/6)은 서버 테이블 몇 개를 줄 단위로 읽고 정했다. 사람 표시 기준 정밀도·재현율은 없다.
- **세부 단어 목록**(`_DETAIL`)은 화면·도구 세부 중심이라 다른 종류의 사소함(예: 행사 날짜 하나를 계속 바꾸기)은 못 잡는다. 이 경우는 JEV flow=detail에 의존한다.
- **두 친구 주고받기 허용**으로 셋째 친구 발언 비율이 줄 수 있다(적대적 패턴에서 12줄 중 최소 2줄). 실제 분포는 실모델 실행에서 확인해야 한다.
- **영어 2글자 조각 문제**는 Ledger·지도(`ideamap.py`)에 그대로 남아 있다(이번엔 생각 판만 고침). 영어 테이블의 지도와 결과 사슬이 과하게 뭉칠 수 있다.
- **JEV 입력 +13%.**
- **`awaiting_user` 공유.** 쉼과 자율 40줄 한도가 같은 상태를 쓴다. 화면 안내만 이유별로 다르다. Phase 3에서 QUIET 상태로 정리할 대상이다.

## 14. Phase 3에 넘길 인터페이스

- `Session.thinking()` → IdeaBoard: `nodes`, `frame`, `flow()`, `explored()`, `open_threads()`, `combinable()`, `stance(id)`, `stats()`, `export()`.
- `Session.current_flow()`, `rest_reason()`, `rest(reason)`, `redirect_failed()`: QUIET 진입 판단의 출발점.
- 이벤트: `conversation_rest`(reason, flow), `thinking_flow`(flow, by_rules, by_jev), `thinking_redirect`, `decision_continued`, `decision_result`에 move/flow/user_intent.
- 저장: 테이블 JSON의 `thinking`(노드에 원 발화 id `origin`, 사용자 틀, 통계). 메모리 통합·지도·결과 카드가 이 구조를 읽을 수 있다.
- 비교 스위치: `THINKING_ENGINE`.
