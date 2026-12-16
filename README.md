# Bstom

이 폴더가 Bstom의 실제 개발·실행 프로젝트입니다. 앞으로 코드는 여기서 수정합니다. 흰 배경, 원형 테이블, 민트·보라·핑크 친구와 앞쪽의 흰 사용자는 승인된 장면 그대로 유지합니다.

2026-10-12에 기존 파일을 정리하고 검증한 웹 개발본으로 교체했습니다. 기존 파일·기록·환경·Git 메타데이터의 백업은 바로 옆 `BSTOM_backup_20261012_203251` 폴더에 있습니다. Git 이력과 `origin` 연결은 유지했습니다.

## 지금 상태 (2026-12-08)

**기능 설명서: [MANUAL.md](MANUAL.md)** — 화면별 버튼, 친구들이 말하는 방식, 저장 위치, 설정값, API까지.

- **공개 서버:** https://161-33-13-97.sslip.io 에서 24시간 운영합니다. 입장 코드 없이 들어오고, 브라우저마다 자기 테이블만 봅니다. 서버 구성·배포·백업은 [design/SERVER-OPERATIONS.md](design/SERVER-OPERATIONS.md)에 있습니다.
- **AI 연결:** JEV 판단(`typesafe/jev-1.14`) + OpenRouter 발언(`google/gemini-3.8-flash`). OpenRouter에서 Gemini를 쓰면 고정 규칙을 캐시하도록 Google AI Studio로 보냅니다. 아래 "JEV 판단 + 발언 모델 분리"의 Gemini 직접 연결 설정은 이전 구성입니다.
- **언어:** 한국어/영어. 헤더의 언어 버튼이나 프로필에서 바꿉니다. 영어 테이블은 친구 이름이 Mint·Violet·Pink이고 모든 대화와 정리를 영어로 합니다.
- **주요 기능:** 목표 있는 브레인스토밍, 친구별 관점, 이전 테이블 기억, 말하는 속도(느리게/보통/빠르게), 아이디어 맵, 보관함, 의견 보내기, 개발자 모드(`#dev`).
- **비용:** 보통 속도에서 1분에 약 $0.013 (로컬 실측). 탭을 켜 둔 채 떠난 테이블은 아직 계속 돌 수 있습니다.
- **최근 개발 기록:** [design/DEVLOG-2026-12-07-08.md](design/DEVLOG-2026-12-07-08.md). 그 전은 [v22 기록](design/V22-MEASURE-AND-FIX.md)과 [v21 기록](design/V21-RESULT-ASSEMBLY.md).

아래 섹션들은 그때그때 추가한 기록이라 일부는 지금과 다를 수 있습니다. 지금 상태는 위 목록과 개발 기록을 기준으로 봅니다.

## 실행

이 폴더의 **Bstom.cmd를 더블클릭**하세요. Python 3.11 이상이 필요합니다. 첫 실행은 독립 가상환경과 Python 의존성을 설치합니다. 8898~8919 중 빈 포트를 선택하고 해당 Bstom 브라우저를 엽니다. 설정 파일이 없는 배포본은 **체험 모드**입니다. 이 PC의 개발본은 JEV 판단 + Gemini 발언으로 연결되어 **실제 AI 모드**가 기본 선택됩니다. 실제 AI 모드에서 첫 발언을 보내면 외부 API 요청과 사용료가 발생합니다. 종료는 실행 창에서 Ctrl+C입니다.

터미널에서 실행하려면 이 폴더에서 다음 명령을 사용합니다.

```powershell
.\.venv\Scripts\python.exe start.py
```

### 서버에서 Docker로 실행

Docker와 Docker Compose가 있는 서버(리눅스 권장)에서 이 저장소를 받은 뒤 다음을 실행합니다.

```bash
docker compose up -d --build
```

- 그대로 실행하면 **체험 모드**(AI 키 없음, 정해진 대사)로 서버 안의 `http://localhost:8000`에서 열립니다.
- 실제 AI 친구와 다른 컴퓨터에서의 접속을 쓰려면 `cp .env.docker.example .env`로 설정 파일을 만듭니다. 그다음 `OPENROUTER_API_KEY`, `PUBLIC_HOST`(학생들이 입력할 서버 주소나 IP), `DEV_KEY`를 채우고 같은 명령을 다시 실행합니다. 주소는 `http://PUBLIC_HOST:8000`입니다.
- `.env`는 저장소에 올리지 않습니다. 대화 기록, 방문자, 크레딧은 Docker 볼륨 `bstom-data`에 남아 재시작해도 유지됩니다.
- 로그는 `docker compose logs -f`, 중지는 `docker compose down`으로 봅니다. `down -v`는 기록까지 지우니 쓰지 마세요.
- 기본 크레딧은 브라우저마다 하루 100입니다(친구 한 마디에 1). AI 사용료는 `OPENROUTER_API_KEY` 계정으로 청구됩니다.

웹 화면은 `static/index.html`, `app.js`, `style.css`, `approved-layout.css`에 있습니다. 토큰은 `static/tokens.css`입니다. 실행에 Node는 필요하지 않습니다. 별도 3D 뷰어의 `src/character-lab.js`를 바꾸면 Node 20 이상에서 `npm ci`와 `npm run build`를 실행하세요.

## 사용

첫 화면에서 **목표 있는 브레인스토밍**(기본)과 **자유 수다 · 기존 재미 버전**을 고를 수 있습니다. 자유 수다는 v6의 연상·농담 프롬프트를 그대로 보존합니다. 목표 있는 모드에서는 주제와 사용자 의도를 중심으로 이유·차이·비교·발전·작은 시도를 이어갑니다. `이번 대화에서 얻고 싶은 것`은 선택 입력이며, 비워두면 원래 질문에 답할 생각을 함께 찾습니다. 목표를 입력하면 대화가 길어져도 판단·발언 모델에 계속 전달합니다.

목표 있는 모드(v9)는 누구의 어떤 말에 응답할지와 지금 필요한 기여를 함께 선택합니다. 직접 답변·의미 확인·공동 발전·비교·이견·짧은 반응·앞선 조건 연결을 상황에 맞게 사용합니다. 매번 새 아이디어나 반론을 강요하지 않습니다. 각 친구의 자기 이전 발언, 실제 응답 관계, 사용자 방향과 중요한 원문 단서를 함께 읽습니다. 연결만으로 질문 해결이나 합의를 선언하지 않습니다.

프롬프트는 `bstom/prompt_profiles/free.md`, `focused.md`, `focused_decision.md`에서 편집할 수 있습니다. `focused_kinds.json`은 기존 반응 방식, `focused_moves.json`은 v9의 기여 선택 설명, `focused_examples.md`는 상호작용 예시입니다. 파일 변경은 다음 판단·발언부터 읽습니다. 자유 모드의 기존 지침은 유지합니다. 정상 경로는 JEV 배치 판단 1회 + 대사 생성 1회이며, 참조·선택 문맥 때문에 입력 토큰과 비용은 늘 수 있습니다. 답변 문구·주제별 키워드 분기·고정 순번·비판 담당·반론 할당은 없습니다. 연구 적용과 검증 범위는 `design/research/APPLIED-v9.md`에 기록했습니다. 기존 v8 프롬프트는 `design/research/baseline-v8/`에 보관했습니다.

주제 입력 → 1~3명 친구 선택 → 포인트 컬러·연결 모드 선택 → 테이블 시작. 선택은 실제 서버 에이전트 실행에 반영됩니다. 장면의 네 캐릭터는 유지하며 선택하지 않은 친구는 듣는 상태로 안내합니다. 테마는 UI의 포인트 컬러만 변경합니다. 다른 배경 테마는 준비 중으로 표시합니다.

실시간 대화에서 발언·일시정지·재개·종료, 전체 대화 보기, 메시지 보관, JSON 내보내기를 사용할 수 있습니다. 새로고침 후 진행 중인 테이블을 복원합니다. 종료된 기록은 읽기 전용입니다.

보관함은 메시지 중복 방지, 검색, 직접 작성, 수정, 보관 취소·되돌리기, 원래 대화 이동과 내보내기를 지원합니다. 기록 화면에서 과거 주제로 새 테이블을 준비할 수도 있습니다. 프로필은 별명 저장과 실제 연결 설정 상태를 보여줍니다. 작동하지 않던 알림·자동 저장 설정은 제거했습니다.

별명·보관함은 해당 브라우저의 localStorage, 대화는 이 개발본의 `data/`에 저장됩니다. 계정·클라우드 동기화는 아직 없습니다. 내보내기로 백업하세요. 테스트용 대화는 최종 패키지에 포함하지 않았습니다.

## AI 요청 한도와 멈춤

429 응답 후 모든 에이전트가 하나의 대기 게이트를 공유합니다. 숫자 또는 HTTP 날짜 형식의 Retry-After를 존중합니다. 헤더가 없으면 15→30→60→120→240→300초 수준으로 간격을 늘리고 작은 무작위 지연을 더합니다. 긴 대기를 120초로 줄여 조기 재시도하던 동작을 수정했습니다.

남은 시간·이유를 표시하고 재접속 시 복원합니다. 기다리는 동안에도 내 발언·일시정지·종료가 동작합니다. **공급자의 한도를 해제하는 기능은 아닙니다.** 일일 할당량이 소진됐다면 갱신 시각 또는 공급자 설정을 확인해야 합니다. Mock·오류 시뮬레이션에 더해, JEV 판단 1회와 Gemini 발언 1회의 실제 연결을 확인했습니다. 한 차례 연결 성공이 향후 할당량이나 응답 품질을 보장하지는 않습니다.

호출량을 줄이는 방법은 다음과 같습니다.

- 새 테이블에서 에이전트 1명부터 시작합니다. 기본 클라우드 엔진은 판단과 발언에 별도 요청을 사용합니다.
- `.env.local`의 `API_REQUESTS_PER_MINUTE`, `API_TOKENS_PER_MINUTE`를 실제 계정 한도 이하로 설정합니다. 0은 제한 설정 없음입니다.
- `API_MAX_CONCURRENCY=1`로 동시 요청을 줄이고 `REEVALUATE_SECONDS`를 늘려 판단 빈도를 낮춥니다. 동시 요청 수 감소가 분당·일일 한도 해결을 보장하지는 않습니다.
- 로컬 Ollama 모델을 쓰면 클라우드 API 할당량과 분리할 수 있습니다. PC 성능에 따라 응답 시간은 달라집니다.

기존 Ollama 모델이 설치돼 있다면 이 개발본의 `.env.local`에 아래를 설정하세요. 설치나 실제 추론은 이번 작업에서 검증하지 않았습니다.

```dotenv
BSTOM_MODE=compatible
LLM_PROVIDER=ollama
LLM_BASE_URL=http://127.0.0.1:11434
LLM_MODEL=gemma3:4b
OLLAMA_FAST_MODE=true
API_MAX_CONCURRENCY=1
SESSION_MAX_CALLS=0
```

서버 재시작 후 새 테이블에서 `실제 AI · 로컬 Ollama`를 선택합니다. 사용자가 지정한 기존 설정에서 JEV와 Gemini 키를 읽어 이 개발본의 로컬 `.env.local`에 구성했습니다. 원본 설정은 수정하지 않았고, 키는 ZIP과 브라우저에 포함하지 않습니다.

## 디자인 자료

- `design/DEVLOG-2026-12-07-08.md`: 공개 서버 이후 개발 기록 (비용, 맥락, 언어).
- `design/SERVER-OPERATIONS.md`: 공개 서버 구성, 배포, 백업, 개발자 모드.
- `design/UX-AUDIT.md`: 원본 감사와 개선 내용.
- `design/VALIDATION.md`: 테스트 근거와 검증하지 않은 범위.
- `design/FIGMA-HANDOFF.md`: 연결 확인 결과와 편집 가능한 디자인 시스템 가져오기.
- `design/tokens.json`, `design/figma-plugin/`: 웹과 대응하는 토큰·기본 컴포넌트 패키지.
- `design/character-turnarounds.svg`: 네 캐릭터의 정면·측면·후면 편집용 도면 초안.
- `static/assets/{naru,sol,mio,user}.glb`: 몸체·얼굴·눈·입·손을 분리한 3D 초안.
- `design/CHARACTER-GUIDE.md`, `design/blender_prepare.py`: 비율과 Blender 작업 가이드.

앱 실행 후 `/static/character-lab.html`에서 네 GLB의 정면·측면·후면·입체 뷰를 볼 수 있습니다. 이 모델은 원본 장면을 대체하지 않습니다. 보이지 않는 깊이와 후면은 추정이며 표정·손동작·리깅을 추가해야 합니다. Figma 파일 URL이 없어 기존 파일에는 반영하지 않았습니다.

## JEV 판단 + 발언 모델 분리 (2026-10-12)

TypeSafe JEV는 선택·점수·확률을 반환하며 문장을 생성하지 않습니다. `POST https://api.typesafe.ai/v1/systemone`을 사용합니다. 선택한 친구 전체의 참여도·관련성·새로움·반응 방식·끼어들기와 다음 발언자(또는 대기)를 한 요청에서 평가합니다. 실제 대사는 Gemini 또는 호환 API가 생성합니다.

```dotenv
BSTOM_MODE=compatible
DECISION_PROVIDER=jev
JEV_MODEL=jev-1.13.0
JEV_BASE_URL=https://api.typesafe.ai/v1
JEV_API_KEY=본인의_TypeSafe_키
JEV_REQUESTS_PER_MINUTE=60
JEV_TOKENS_PER_MINUTE=0
LLM_PROVIDER=gemini
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta
LLM_MODEL=gemini-3.5-flash-lite
GEMINI_API_KEY=본인의_Gemini_키
API_MAX_CONCURRENCY=1
```

JEV 판단과 발언 모델은 별도의 한도 게이트를 사용합니다. 60 RPM은 앱의 보수적인 설정이며 공급자 계정 한도를 뜻하지 않습니다. JEV는 대사 완료·사용자 발언·재개에 한 번 평가합니다. 발언 중간에는 판단 요청을 반복하지 않고 끝까지 듣습니다. 발언 모델에 참여 판단을 요청하지 않습니다.

사용자 발언이 들어오면 오래된 판단과 준비 중인 대사를 취소하고 최신 발언부터 처리합니다. 사용자에게 아직 답변하지 않았는데 JEV가 `wait`를 고르면, JEV 관련성·새로움 점수를 참고해 한 명에게 답변을 맡깁니다. 이 보정은 `decision_fallback`의 `unanswered_user`로 기록됩니다. JEV 요청 자체가 2.5초를 넘으면 로컬 발언자 선택으로 넘어갑니다. 발언 API의 실제 응답 속도와 공급자 한도는 별개입니다.

테이블을 열면 첫 사용자 발언을 기다립니다. 첫 발언을 보내기 전에는 AI 판단·발언 요청을 보내지 않습니다. 시작한 뒤에는 AI끼리 자율적으로 수다와 브레인스토밍을 이어가며 사용자의 차례를 강제로 기다리지 않습니다.

한 번에 한 아이디어를 1~2개의 짧은 문장(목표 40~90자, 최대 160자)으로 말합니다. AI끼리 이어 말할 때는 앞선 대사 완료 시점부터 최소 8초, 길이에 따라 최대 12초의 읽기 간격을 둡니다. 생성은 그 간격 안에서 준비하며 네트워크 지연이 길면 실제 간격은 더 길어질 수 있습니다. 사용자 발언에는 이 읽기 간격을 적용하지 않습니다. 화면에는 가장 최근 AI 말풍선 하나와 내 말풍선을 보여주고, 전체 대화는 왼쪽 `대화 기록`에서 볼 수 있습니다.

`새 주제`로 준비하고 새 테이블을 열면 이 로컬 서버에서 진행 중인 이전 테이블들을 저장·종료한 뒤 새 주제를 만듭니다. 여러 탭에서 동시에 열어도 마지막 새 테이블 하나만 진행됩니다. 이전 테이블의 늦은 응답은 새 화면에 반영하지 않습니다. JEV가 활성 발언이 없는데 대기를 고르면 점수를 참고해 다른 친구가 아이디어를 이어갑니다. 사용자는 언제든 끼어들거나 `잠깐 쉬기`·`대화 마치기`를 누를 수 있습니다. 테이블은 사용자와 친구의 메시지를 합쳐 1000개에 도달하면 강제 종료하고 결과를 정리합니다. 필요하면 `.env.local`의 `SESSION_MAX_MESSAGES`·`SESSION_MAX_SECONDS`·`SESSION_MAX_CALLS`로 한도를 조정할 수 있습니다(0은 해당 한도 없음).

기본 화면은 캐릭터 말풍선과 내 발언 입력입니다. 왼쪽 `☰ 대화 기록` 버튼을 누르면 기록 서랍이 열리고, 닫기·바깥 영역·Escape로 닫습니다. 기록을 열어도 말풍선은 남습니다. `TURN_PAUSE_SECONDS`, `TURN_READING_CHARS_PER_SECOND`, `MAX_AUTONOMOUS_TURNS`, `JEV_TIMEOUT_SECONDS`로 동작을 조정할 수 있습니다. 기본값 `MAX_AUTONOMOUS_TURNS=0`은 사용자 발언을 기다리는 횟수 제한을 두지 않습니다. 필요할 때만 양수로 설정해 선택적으로 차례 제한을 켤 수 있습니다. 빈 판단 뒤의 호흡은 `BRAINSTORM_PAUSE_SECONDS=5`입니다. 사용자 말풍선은 앞쪽 흰 캐릭터 아래 중앙에 놓고 꼬리가 위를 향합니다.

정상 JEV 판단은 `decision_result`, 로컬 보정은 `decision_fallback`, 판단·첫 텍스트 시간은 `decision_timing`·`speech_timing`, 읽기 간격은 `turn_gap`, 아이디어를 잠시 잇는 호흡은 `conversation_breath`, 선택적 횟수 제한은 `conversation_idle`에 기록됩니다. 요청 수는 기록 JSON의 `call_counts.decision`과 `call_counts.speech`에서 확인합니다. 연결 오류나 한도 대기 중에는 로컬 순서 규칙을 사용하며, 잘못된 인증·요청 형식은 재시작 전까지 반복 요청하지 않습니다.

Gemini가 일일 한도 소진을 알리면 테이블을 자동으로 쉬게 하고 기록을 보관합니다. 공급자의 재시도 시점을 안내하며 그때까지 추가 판단·발언 호출을 막습니다. 만료 시점만 `data/`에 저장해 서버 재시작 후에도 기억합니다. 키·오류 응답 원문은 저장하지 않습니다. 분당 한도는 공급자 재시도 시간에 따라 대기하며 일일 한도와 구분합니다. 계정 한도·결제 등급을 바꾸면 기존 한도 상태도 별도로 갱신해야 합니다.

이 PC에서는 `Bstom.cmd`로 실행하면 설정을 읽습니다. 같은 폴더의 서버가 이미 켜져 있으면 해당 서버를 다시 열고 중복 실행하지 않습니다. 실행 중이면 서버를 재시작한 뒤 브라우저를 새로고침하세요. OpenRouter 등으로 발언 공급자를 바꿀 때는 `LLM_PROVIDER=compatible`과 해당 서비스의 주소·모델·`LLM_API_KEY`를 설정하고 JEV 설정을 유지합니다. JEV와 분리해도 발언 공급자의 RPM·TPM·일일 한도는 남습니다.

공식 자료: [TypeSafe API](https://docs.typesafe.ai/api), [모델·언어·호출 한도](https://docs.typesafe.ai/models). 한국어 판단의 안정성은 다양한 실제 대화로 추가 검증해야 합니다.

## 웹 UI v0.4

현재 첫 화면은 부산 여행 목업을 기준으로 구성한 React 프론트엔드입니다. 독립된 원탁·의자·착석 캐릭터 자산과 실제 Rive 애니메이션을 사용합니다. 프로젝트·세션 목록, 접을 수 있는 Flow/Ideas/Notes 패널, 모바일 서랍과 입력창을 제공합니다. 기존 데이터와 대화 엔진은 유지하며 새 화면은 로컬 예시 대화로 동작합니다.

실행은 기존 `Bstom.cmd`를 사용합니다. 최신 자산·상태 연결·재빌드·검증·남은 디자인 차이는 [Rive 원탁 구현 보고서](design/RIVE-ROUNDTABLE.md)에 정리했습니다. [v0.3 시각 복원 보고서](design/V03-VISUAL-RESTORATION.md)와 [v0.4 적용 보고서](design/V04-UI-HANDOFF.md)는 이전 작업 기록입니다.

## 폴더 구성

| 위치 | 용도 |
|---|---|
| `bstom/` | 웹 서버, 대화 엔진, JEV 판단, 발언 API |
| `static/` | 실제 웹 화면과 승인된 장면·3D 자산 |
| `src/` | React 프로토타입과 별도 3D 캐릭터 뷰어의 빌드 전 소스 |
| `design/` | UX 감사, 디자인 토큰, Figma·3D 작업 자료 |
| `tests/` | 대화·API·오류 처리 자동 검증 |
| `.env.local` | 이 PC의 실제 키와 모델 설정, Git 제외 |
| `.env.example` | 키 없는 설정 예시 |
| `data/` | 새 대화 기록, Git 제외 |
| `.venv/` | 이 프로젝트 전용 Python 환경, Git 제외 |

검증 명령:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
npm run check
npm run build
```

이전 대화 기록은 백업의 `data/`에 보관했습니다. 새 프로젝트는 빈 기록으로 시작합니다. 브라우저 보관함은 주소별로 저장되므로 이전 포트의 브라우저 보관함도 별도로 남아 있습니다.

## 파스텔 프론트엔드 프로토타입 (2026-10-13)

`Bstom.cmd`로 열리는 첫 화면에 React/TypeScript 기반 로컬 데모를 추가했습니다. 실제 AI 요청 없이 새 주제, 친구 선택, 원탁, 테마, 보관함, 프로필, 기록을 체험할 수 있습니다. 이전 화면은 `/static/classic.html`에 보존했습니다.

- 화면 수정 후: `npm run build:prototype`
- 전체 빌드: `npm run build`
- 검사: `npm run check` 및 `npm run test:ui`
- 새 데이터는 별도 브라우저 저장소를 사용합니다. 기존 `data/`와 API 설정은 유지됩니다.
- 자산 분석, 구조, 지원 기능, 한계, 실행 및 검증: [design/PASTEL-PROTOTYPE.md](design/PASTEL-PROTOTYPE.md)

2026-10-15 업데이트: 실제 Rive 원탁, 착석 자세, 사용자 필기·손들기, 친구별 발언·청취·리액션을 추가했습니다. 제작 원본은 `design/rive/`, 런타임 파일은 `static/assets/rive/`에 있습니다. 재생성은 `npm run assets:rive`, `npm run build:rive`, `npm run build:prototype` 순서입니다. 자세한 요구 버전과 비교 자료는 [최신 보고서](design/RIVE-ROUNDTABLE.md)를 참고하세요.
