# Bstom 웹 UI v0.4 적용

> 2026-10-13 후속 수정: 아래의 v0.4 독립 SVG 장면은 사용 중단했다. 현재 웹은 v0.3 승인 JPG를 그대로 사용하며 UI 구조만 v0.4를 유지한다. 최신 결과와 분리하지 못한 자산은 [캐릭터 원본 복원 보고서](V03-VISUAL-RESTORATION.md)를 기준으로 확인한다.

2026-10-13. `Bstom_Figma_Componentized_v04.zip`의 PNG 화면과 디자인 토큰을 기준으로 웹 소스를 수정했다. Figma 파일이나 가져오기 플러그인은 실행하지 않았다.

## 프로젝트 분석과 보존

- FastAPI + REST/WebSocket, 프레임워크 없는 ES 모듈/HTML/CSS. React 전환이나 UI 라이브러리 추가 없이 유지했다.
- `#home`의 주제 → 친구 → 테마 준비, `#chat`, `#vault`, `#history`, `#profile` 경로를 보존했다. URL의 세션 링크는 대화 화면에서만 복원하므로 보관함·프로필 새로고침이 대화로 잘못 이동하지 않는다.
- 대화 원본과 이벤트는 기존 `data/*.json`, `*.jsonl`에 그대로 보관한다. 아이디어·프로필은 기존 `bstom.ui.v1` 브라우저 저장 키를 계속 쓴다. 프로젝트 분류·세션별 Notes·패널 상태는 기존 데이터에 필드를 추가하는 방식이다.
- JEV/Gemini 엔진, v9 프롬프트, 첫 사용자 발언 시작, 새 주제의 이전 대화 취소, 발언 간 읽기 시간, API 한도 처리와 키 설정은 변경하지 않았다.
- 기존 합성 JPG는 파일로 보존하고 새 화면에서는 사용하지 않는다. 기존 Three.js 캐릭터 실험실과 GLB는 유지했다.

## 변경 파일과 컴포넌트

| 파일 | 역할 |
|---|---|
| `static/index.html` | 헤더, 왼쪽 프로젝트·세션 목록, 중앙 장면, 오른쪽 Flow/Ideas/Notes, 기존 폼과 모달 |
| `static/app.js` | 기존 API/소켓·세션 제어 유지, 컴포넌트 조합, 프로젝트·메모 연결 |
| `static/components/ui.js` | Button, Card, Input, Tabs(방향키/Home/End), Modal, 안전한 텍스트 DOM 생성 |
| `static/components/layout.js` | ProjectSidebar, 모바일 SidebarDrawer |
| `static/components/brainstorm.js` | Avatar, MessageRow, SpeechBubble, IdeaCard |
| `static/components/inspector.js` | SessionInspector와 패널 전환·탭·키보드 제어 |
| `static/components/scene.js` | BrainstormScene, Table, 독립 SVG 레이어와 Agent 연결 |
| `static/components/agent-state.js` | AgentState 계산, 독립 Agent, 선택적 애니메이션 어댑터 |
| `static/state/storage.js` | 기존 데이터 보존·추가 필드 검증·복원 |
| `static/tokens.css`, `static/style.css`, `static/styles/*.css` | v0.4 토큰, 공통 UI, 레이아웃, 장면, 페이지 스타일 |
| `static/assets/scene-v04/` | 첨부의 SVG와 원본 도형 그대로 분리한 테이블·배경 자산 |
| `bstom/app.py` | 실제 최근 활동 시각으로 세션 목록 정렬, UI 버전 표시 |
| `package.json`, `package-lock.json`, `scripts/check_frontend.mjs` | v0.4 버전, 전체 JS 문법 검사, 상태 테스트 실행 |
| `tests/frontend/state.test.mjs`, `tests/test_frontend_contract.py` | 저장 데이터 이전·독립 상태·어댑터·기록 정렬 회귀 검증 |

## 장면과 레이아웃

전체 화면 PNG/SVG를 배경에 붙이지 않는다. UI는 HTML/CSS이며 장면은 공통 좌표(840×510)를 쓰는 독립 SVG 이미지 12개다. 캐릭터의 원본 도형·색상과 위치는 첨부 자산에서 가져왔다.

```
BrainstormScene
├── Background
├── Decorations (창문·식물)
├── BackChairs
├── Agents (Mint / Purple / Peach)
├── Table (TableBase / TableEdge / Tabletop)
├── TableProps
├── FrontChair
├── User
└── SpeechBubbles (실제 HTML)
```

`01_Background.svg`에서 바닥과 장식을, `06_Table.svg`에서 받침·가장자리·상판을 나눴다. 도형을 새로 그리지 않았다. 프로젝트와 최근 목록은 실제 기록을 쓰고 템플릿의 가상 세션·통계·대사를 넣지 않는다. 패널 전환은 280ms easing이며, 접힌 패널은 접근성 트리와 탭 이동에서 제외한다. 중앙의 장면과 말풍선은 같은 좌표로 함께 변한다. reduced-motion을 존중한다.

태블릿은 작은 왼쪽 목록 + 우측 오버레이, 모바일은 양쪽 서랍과 고정된 입력창을 사용한다. 작은 화면의 긴 발언은 말풍선 안에서 스크롤하거나 Flow에서 읽는다. 특히 작은 화면에서는 AI 말풍선의 보관 버튼을 숨기며 Flow의 보관 버튼을 제공한다. 꾸미기 기능은 구현하지 않았다.

## 임시 자산·미완성 범위

- 첨부 README에 명시된 것처럼 v0.4 SVG 자체가 이전 일러스트의 단순화된 벡터 재구성이다. 원래 합쳐진 그림에서 정확히 분리한 원본이라고 주장하지 않는다. 이번 구현은 그 제공된 자산을 그대로 사용한다.
- `.riv` 파일·Rive runtime·캐릭터 리깅이 없다. 현재는 정적 SVG이며 시선과 표정은 상태 인터페이스만 전달한다. 눈이나 입이 실제로 움직인다고 표시하지 않는다.
- 테마는 기존 포인트 컬러만 선택한다. 숲·우주 등 배경과 꾸미기는 준비 중으로 명시했다.
- 프로젝트와 Notes는 브라우저 로컬 분류/메모다. 서버 계정 동기화나 공동 편집은 없다.
- 실제 AI의 일일 한도 상황과 대화 품질은 UI 변경과 별개다. UI 검증에는 실제 요청을 보내지 않는 체험 모드를 사용했다.

## Rive 연결 방법

`AgentState`는 `mode: idle | speaking | listening | thinking`, `lookX: -1..1`, `talking: boolean`, `expression: neutral | happy | curious`, `react: boolean`을 지원한다. 에이전트마다 상태를 복사해 전달하고 발언자 변경 시 다른 참여자의 시선·반응을 갱신한다. `react`는 변경 순간의 펄스이며 이해나 내용 동의를 뜻하지 않는다.

1. 각 캐릭터의 승인된 외형을 유지한 `.riv` 파일과 상태 머신을 제작한다. 몸·팔·얼굴 등 리깅용 내부 레이어는 별도 준비해야 한다.
2. 실제 입력 이름/타입을 확인해 `update(state)`와 `dispose()`를 가진 어댑터를 만든다. 추상 상태와 Rive 입력을 매핑하고 `react`는 새 펄스에만 트리거한다.
3. `scene.agents[id].connect(adapter)`에 연결한다. 캔버스는 해당 정적 이미지와 같은 위치·레이어 순서에 삽입한다. 정적 이미지를 임의로 다른 위치에 그리지 않는다.
4. 로드 오류·파일 부재에는 정적 SVG를 유지하고, 페이지/세션 해제 시 runtime을 정리한다. 화면 밖이나 reduced-motion에서 애니메이션을 제한한다.

통합이 필요하면 `bstom-agent-state` 이벤트로 입력 상태를 구독할 수도 있다. 이 이벤트에는 대화 원문이나 API 키가 없다. 현재 행복 표정은 대화에서 임의 추정하지 않고 향후 명시적인 UI/감정 상태에 연결할 수 있도록 예약했다.

## 검증

- Python 자동 테스트 68개 통과. 기존 대화/한도/주제 교체 검증과 최근 기록 정렬·원본 무변경 검증 포함.
- 프론트엔드 상태 테스트 4개 통과: 기존 데이터 이전, 프로젝트·Notes·패널 복원, 발언자 변경, 어댑터 해제.
- 전체 프론트엔드 JS 문법 검사와 기존 캐릭터 실험실 빌드 통과.
- 실제 브라우저에서 모든 페이지, 프로젝트 생성/선택, 친구·테마·체험 세션, 대화/정지, Flow/Ideas/Notes, 저장·수정·검색·삭제·되돌리기, Notes 새로고침 복원을 확인했다.
- 1280×720, 1024×768, 390×844, 320×568에서 가로 넘침·원탁 잘림·입력창 위치를 확인했다. 최종 캡처는 `preview/ui-v04-*.png`에 보관한다.
- 최종 태블릿(1024×768)에서 입력 영역 하단은 752px로 화면 안에 있고 가로 넘침이 없다. Notes 탭에는 새로고침 후에도 작성한 메모가 복원됐다.
- 최종 브라우저 오류 로그 0건. 실제 페이지 제목·8900 포트의 서버·`workspace_id=2e08696f8efcf524`·`ui_version=0.4.0`을 확인했다.
- 비교 캡처: `ui-v04-before.png`(수정 전), `ui-v04-after.png`(Flow 열림), `ui-v04-closed.png`(패널 접힘), `ui-v04-mobile.png`(모바일). 검증용 프로젝트·세션은 `v0.4 화면 검증`에 남겼다. 원래 아이디어와 프로필 이름을 보존했다.

실제 Rive 애니메이션과 한도 갱신 후의 클라우드 대화 품질 검증은 이번 완료 범위에 포함하지 않는다.
