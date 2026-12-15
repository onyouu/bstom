# Phase 1 보고 — 운영 안정화와 비용 누수 방지 (2026-12-09)

배포하지 않았고 커밋도 하지 않았다. 아래 "측정"은 모두 이 PC의 Mock 실행과 이미 받아 둔 서버 기록으로 한 것이다. 유료 API는 한 번도 부르지 않았다.

## 1. 기능 설명서와 실제 코드의 차이

| 설명서(2026-12-08) | 실제 코드(작업 전) |
|---|---|
| 아무도 안 보면 60초 뒤 자동 일시정지 | "안 본다" = 웹소켓 연결이 0개. 숨겨진 탭도 연결이 살아 있으면 보는 중으로 쳤다. 탭을 열어 둔 채 떠나면 끝없이 돌았다. |
| `SESSION_MAX_CALLS` 등 테이블 한도(0은 없음) | 기본값이 모두 0이라 공개 서버에 한도가 없었다. 호출 한도에 닿으면 테이블을 **끝냈다**(`call_budget`). |
| 개발자 모드에서 호출 수·비용 확인 | `usage` 이벤트는 **끝까지 받은** 호출만 기록했다. 취소·실패·타임아웃된 호출은 비용 기록이 없었다. |
| 모델 오류는 대기 후 재시도 | JEV 경로에서 발화가 실패하면 `retry_after`를 무시하고 다음 판단·발화를 바로 다시 시작했다. 실패가 계속되면 JEV 1회 + 실패 발화 1회를 쉬지 않고 반복했다. |
| JSON 기록의 이벤트 100개 | 유실이 아니다. `snapshot()`이 최근 100개만 담고, `emit()`은 모든 이벤트를 `.jsonl`에 바로 쓴다. 이 PC 기록에서 `.jsonl` 줄 수가 `seq`와 같았다(90ee5d06: 3346/3346, e8da5d7f: 2268/2268). 예외 하나: 3ebca0bc는 14209줄 / seq 14197로 12줄 많다(원인은 확인하지 않았다). |

## 2. 정상이라 바꾸지 않은 것

- 웹소켓 실시간 연결, 입력 중 대기(`TYPING_HOLD_SECONDS`), 사용자 말이 오면 판단·준비 중 발화 취소.
- 쉬는 시간 동안 다음 말 미리 만들기, 읽기 속도, 속도 조절.
- 일시정지·재개는 `control` 락으로 직렬화되고, `epoch`가 바뀌면 늦게 온 판단은 버려진다(코드 확인 + 새 테스트로 확인).
- 사용자 말로 취소된 준비 발화는 화면에 나오지 않는다(기존 테스트 `test_buffered_generation_and_user_cut_discard_unseen_text`).
- JEV 타임아웃은 로컬 규칙을 쓰고 모델을 다시 부르지 않는다. 대체 요청이 겹치지 않는다.
- 끝난 테이블은 `cancel_loops`로 모든 작업을 멈춘다.
- 일일 할당량, 크레딧 부족, 인증 오류는 원래대로 일시정지한다.
- 요청·토큰 분당 제한(`CallGate`), JEV와 발화의 분리된 관문.

## 3. 실제로 찾은 문제와 원인

1. **숨긴 탭이 보는 중으로 처리됨.** 원인은 `arbitrate()`의 `if self.subscribers:`. 서버 기록 a03a3ff1(친구 말 2,714줄, 호출 5,434번)이 그 결과다.
2. **공개 서버에 한도가 없음.** `MAX_AUTONOMOUS_TURNS`, `SESSION_MAX_CALLS`의 기본값이 0이었다.
3. **호출 한도가 테이블을 끝냄.** `arbitrate()`가 `end("call_budget")`을 불렀다.
4. **취소·실패한 호출이 비용에 빠짐.** `report_usage`가 스트림 끝에서만 불렸다.
5. **발화 실패가 쉬지 않고 반복됨(JEV 경로).** `speak()`가 `ProviderError.retry_after`를 쓰지 않았고, 실패도 `changed()`를 불러 다음 판단이 바로 시작됐다.
6. **JEV 판단에서 한도에 닿으면 판단 루프만 조용히 죽음.** 테이블은 `running`인 채 아무 말도 안 하다가 `arbitrate`가 끝내 주기를 기다렸다.
7. **생성된 말을 검사하지 않음.** 위험한 제안이 그대로 다른 친구들의 문맥(`recent`)에 들어가 이어받을 수 있었다. 사용자 입력도 프롬프트 규칙 외에는 아무 처리가 없었다.

## 4. 수정한 기능과 파일

| 파일 | 변경 |
|---|---|
| `bstom/engine.py` | 연결별 가시성(`viewers`, `set_presence`, `watching`), 테이블 예산(`open_call`/`close_call`, 하드 한도 고정, `stop_for_budget`), 연속 실패 대기·일시정지(`note_failure`, `backoff_until`), 일시정지·재개 사유, 안전 표시(`flag_message`, 발화 중 차단, 가린 문맥 `shared_messages`, 다음 화자 메모, 힘든 사용자 배려), 기록(`api_call`, `session_started`의 엔진·모델·한도), 스냅샷에 `usage`·`budget`·`pause_reason`·`viewers` |
| `bstom/llm.py` | `CallGate.call`이 테이블 예산을 확인·예약하고, 끝날 때 상태(ok/error/cancelled/budget)와 함께 정산. `Reservation`이 호출 기록을 들고 다님. `prompt_hash`. Mock도 같은 예산 경로 |
| `bstom/jev.py` | 같은 JEV 호출에 선택형 질문 `safety` 하나 추가(추가 호출 없음). 답이 없거나 이상하면 무시. 모델명·질문 문구 해시 기록 |
| `bstom/safety.py` (새 파일) | 좁은 심각 패턴(자해 방법, 무기 제조, 개인정보 캐기, 주민번호), 사용자 고민·위기 감지, 다음 화자 메모 문구 |
| `bstom/models.py` | `Message.flag` |
| `bstom/prompts.py` | 배려·안전 메모를 턴 지시에만 넣음(고정 앞부분 캐시 유지) |
| `bstom/prompt_profiles/free.md`, `focused.md` | 안전 문단 5줄(위험 제안 이어받지 않기, 사용자 사정 단정 금지, 없는 경험·기능 주장 금지, 개인정보, 힘든 사용자) |
| `bstom/outcome.py`, `bstom/nexttopics.py` | 시스템 프롬프트에 한 줄, 결과·다음 주제에서 심각 패턴 걸러내기 |
| `bstom/app.py` | 웹소켓 `?visible=`·`presence` 메시지, 보이는 페이지가 돌아올 때만 자동 재개, 개발자 표에 호출·비용·보는 중·멈춘 이유 |
| `bstom/config.py` | 아래 5절 |
| `src/prototype/hooks/useEngineConnection.ts` | 연결할 때 `visible` 전달, `visibilitychange` 때 `presence` 전송 |
| `src/prototype/main.tsx`, `data/engine.ts` | 한도·연속 실패·소프트 한도 안내 문구 |
| `src/prototype/pages/DevPage.tsx` | 표에 호출·비용·보는 중·멈춘 이유 |
| `static/index.html` | 캐시 태그 `ui-20261209a` |
| `tests/test_phase1.py` (새 파일, 17개) | 8절 |
| `tests/test_dialogue.py`, `test_engine.py`, `test_v22.py` | 새 정책에 맞게 기대값 수정(질문 수 +1, 한도는 종료 대신 일시정지) |
| `MANUAL.md` | 자동 동작 표와 설정 표 |

## 5. 환경 변수

| 이름 | 전 | 후 | 뜻 |
|---|---|---|---|
| `MAX_AUTONOMOUS_TURNS` | 0 (상한 20) | **40** (상한 200) | 소프트 한도. 사용자 말 없이 친구 말 40줄이면 기다림 |
| `SESSION_MAX_CALLS` | 0 (상한 1000) | **800** (상한 5000) | 하드 한도. 닿으면 일시정지 |
| `SESSION_MAX_COST_USD` | 없음 | **1.0** | 하드 한도(달러). 보고된 가격 + 가격 없는 호출의 추정치 |
| `PROVIDER_FAILURE_PAUSE` | 없음 | **3** | 연속 발화 실패 횟수. 닿으면 일시정지 |
| `UNWATCHED_PAUSE_SECONDS` | 60 | 60 | 뜻이 바뀜: "연결 0개"에서 "보이는 연결 0개"로 |

추정 단가(가격이 보고되지 않은 호출용): 발화 $0.0026, JEV $0.0005. 이 PC의 OpenRouter `usage` 기록에서 구했다(발화 1,639건 평균 $0.0024, 최근 300건 $0.0026; JEV 1,162건 $0.00048, 최근 $0.00045). 서버가 실제 가격을 받기 시작하면 그 평균으로 바뀐다(프로세스 안에서만 기억).

## 6. 자동 생성 중단·재개 정책

| 멈춘 이유 (`pause_reason`) | 언제 | 페이지가 다시 보이면 | 이어가기 버튼 | 사용자 메시지 |
|---|---|---|---|---|
| `no_viewer` | 보이는 탭 0개로 60초 | 자동 재개 | 재개 | 재개 안 함, 메시지는 저장 |
| `user` | 사용자가 멈춤 | 그대로 | 재개 | 저장 |
| 소프트 한도(대기, 상태는 `running`) | 친구 말 40줄 | 그대로 기다림 | 재개(카운트 0) | 바로 답함 |
| `call_budget` / `cost_budget` | 하드 한도 | 그대로 | **거부**(안내 문구) | 저장만, 답하지 않음 |
| `provider_unavailable` | 발화 3번 연속 실패 | 그대로 | 재개(실패 수 0) | 저장 |
| `daily_quota_exhausted`, `credit_required`, `authentication_failed` | 기존 그대로 | 그대로 | 기존 그대로 | 기존 그대로 |

- 하드 한도는 테이블을 끝내지 않고 결과 정리 호출도 만들지 않는다. 한 번 닿으면 그 테이블에서는 계속 닿은 상태다(재개로 싼 판단 호출만 새어 나가는 것을 막으려고).
- 새로고침이나 짧은 끊김은 60초 유예 안에 다시 연결되면 아무 일도 없다. 숨겨진 탭이 다시 연결돼도(`?visible=0`) 재개하지 않는다.
- 연결 끊김은 uvicorn 웹소켓 ping(기본 20초)이 감지한다. 따로 heartbeat를 만들지 않았다.
- 보이는 탭을 그대로 두고 자리를 뜬 경우는 알 수 없다. 이때는 소프트 한도(40줄)와 하드 한도가 막는다. 마우스·키보드가 없다고 자리를 비웠다고 보지 않는다.

## 7. 예산의 범위와 한계

- **범위:** `CallGate.call`을 지나는 모든 호출. JEV 판단, 발화(끝남·잘림·실패·취소), 결과 정리, 다음 주제, 목표 카드. Mock도 같은 경로를 쓴다(비용 0).
- **동시성:** 호출을 시작할 때 추정 가격을 예약하고 끝날 때 실제 가격으로 바꾼다. 동시에 시작한 호출들이 같은 마지막 예산을 나눠 가질 수 없다. 넘칠 수 있는 양은 진행 중인 호출들의 "실제 − 추정" 차이뿐이다.
- **취소·실패:** 시작된 호출은 모두 `api_call`로 닫힌다. 가격이 보고되지 않으면 추정치로 센다(`cost_source: estimated`). 공급자 쪽 취소가 과금 취소를 보장하지 않기 때문이다.
- **한계:**
  - 서버 전체 하루 한도는 없다. 테이블당 한도 × `SHARE_MAX_TABLES`(서버 50)가 상한이다.
  - 추정 단가 학습은 프로세스 안에서만 하고, 재시작하면 기본값으로 돌아간다.
  - Ollama 발화는 비용 0으로 본다. JEV는 유료로 본다.
  - Gemini 직접 연결은 토큰만 기록하고 가격은 추정치다.

## 8. 테스트 결과

- 백엔드: `.venv/Scripts/python.exe -m pytest -q` → **234 passed** (작업 전 217 + 새 17). `test_phase1.py`를 따로 3번 더 돌려 모두 통과.
- 프론트엔드: `npm run build`, `npm run check`(구문 검사 + `tsc`) 통과.
- 실제 앱(브라우저 창, Mock 전용 서버, 키 없음, 임시 기록 폴더, 유예 8초)에서 확인:
  - 보이는 연결 1개로 대화 진행.
  - `presence: hidden` 후 10초 → `paused`(`no_viewer`). 2초 동안 호출 수 그대로(34 → 34).
  - `presence: visible` → `session_resumed`(`viewer_returned`).
  - 수동 일시정지 후 탭을 숨겼다 보이고 새 탭을 열어도 `paused`(`user`) 유지.
  - 개발자 표에 호출 41, 비용 $0, 보는 중 2, 멈춘 이유 `user`.
  - 배포용 번들에 `?visible=`와 `presence` 전송이 들어 있음.
  - 첫 방문 안내창("좋아요")은 누르지 않았다. 화면 클릭 흐름은 직접 확인하지 않았다.

| 요구 시나리오 | 테스트 |
|---|---|
| 활성 페이지에서 말없이 관찰 | `test_visible_reader_keeps_the_table_and_hidden_tabs_pause_it` |
| 모든 탭 숨김 / 일부만 숨김 | 위와 같음 |
| 탭 닫기·새로고침, 일시적 장애와 복구 | `test_refresh_or_short_drop_does_not_pause_and_a_hidden_reconnect_does_not_resume` |
| 수동 일시정지 후 복귀 | `test_user_pause_and_budget_pause_do_not_lift_when_the_page_returns` |
| 자동 일시정지 후 복귀 | 첫 테스트, `test_presence_over_the_websocket` |
| API 요청 중 일시정지 | `test_pause_mid_request_records_the_cancelled_call_at_its_estimate` |
| 빠른 일시정지·재개 반복 | `test_fast_pause_resume_never_runs_two_loops` |
| 자동 생성 예산(소프트) | `test_soft_limit_waits_for_the_user_and_does_not_end_the_table` |
| 하드 한도 | `test_cost_limit_pauses_and_messages_cannot_restart_paid_calls`, `test_budget_and_length_bounds`, `test_results_and_next_topics_count_against_the_hard_limit` |
| 동시 예산 접근 | `test_calls_started_together_cannot_all_take_the_last_budget` |
| 공급자 오류·재시도 | `test_failing_provider_backs_off_and_pauses_instead_of_retrying_forever` |
| 취소된 요청의 늦은 응답 | 기존 `test_central_loop_bridges_silence_without_repolling_and_ignores_stale_user_decision`, `test_buffered_generation_and_user_cut_discard_unseen_text`, 새 pause 테스트 |
| 위험 발화 연쇄 증폭 | `test_a_severe_line_is_cut_and_hidden_from_the_next_speaker`, `test_jev_flag_hides_a_shown_line_from_friends_and_from_the_result`, `test_screens_are_narrow`, `test_distress_makes_the_friends_gentler` |
| 토큰·비용 기록 정확성 | `test_every_call_is_recorded_with_tokens_cost_and_prompt` |

## 9. 비용·호출량 변화

**실제 측정은 하지 않았다**(유료 호출 없음). 대신 받아 둔 서버 기록 36개에 새 소프트 한도를 적용해 보면 이렇다. 사용자가 이어가기를 한 번도 누르지 않았다고 가정한 추정이다.

- 친구 말 3,926줄 중 2,967줄(75.6%)은 사용자의 마지막 말 뒤 40줄을 넘은 자리에서 나왔다. 새 정책이었다면 친구들이 기다렸을 줄이다.
- 그중 2,648줄이 a03a3ff1 한 테이블이다. 그 밖에 f83dae3e 82줄, 9954f0b2 57줄, 36212590 54줄, 4f3ecd77 45줄 등.
- 줄당 약 $0.0031(발화 + JEV)로 치면 약 $9.2어치다.
- 하드 한도만 보면 a03a3ff1(호출 5,434번)은 800번에서 멈췄을 것이다.
- 숨긴 탭 일시정지가 줄이는 양은 기록에 탭 가시성이 없어서 계산할 수 없다.

## 10. 남은 문제와 다음 Phase에 필요한 것

- **JEV 안전 질문의 실제 정확도는 측정하지 않았다.** 실제 모델로 짧게 돌려 오탐·미탐을 봐야 한다(유료).
- **로컬 심각 패턴은 일부러 좁다.** 돌려 말한 위험 제안은 놓친다. 이건 프롬프트 규칙과 JEV 질문이 맡는다.
- **잘린 줄의 앞부분은 이미 화면에 잠깐 나왔다가 대체된다.** 최종본은 "(안전을 위해 여기서 멈춘 말)"로 바뀐다.
- **모델 정체성 질문 정책은 정하지 않았다.** 프롬프트에 "BSTOM의 AI 친구 캐릭터, 사람인 척하지 않음"만 넣었다.
- **서버 전체 하루 비용 한도가 없다.**
- **기록 보관 정책이 없다.** 삭제한 테이블은 `data/trash/`로 옮겨질 뿐 지워지지 않는다. 방문자는 쿠키 id만 있고 IP는 저장하지 않는다. 대화 원문은 `.json`/`.jsonl`에 남는다. 개발자 보기는 DEV_KEY로만 열린다. 평가용 익명화 내보내기는 아직 없다.
- **`api_call` 이벤트로 `.jsonl`이 호출당 한 줄씩 늘어난다.**
- **배포 전 캐시:** 예전 `app.js`를 쓰는 탭은 `visible`을 보내지 않아 "보이는 중"으로 취급된다(기존과 같은 동작). 서버 재시작 때 테이블이 정리되므로 영향은 짧다.
