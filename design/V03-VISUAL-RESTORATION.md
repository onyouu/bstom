# v0.3 캐릭터 원본 + v0.4 웹 UI 구조

2026-10-13. 실제 BSTOM 웹 소스를 수정했다. Figma 파일과 첨부 플러그인은 실행·수정하지 않았다.

## 원본 복원과 검증

`Bstom_2D_UI_Figma_v03.zip`의 `scene_approved_reference.jpg`를 변환·재압축·재색칠 없이 `static/assets/scene-v03/`에 복사했다. 웹 자산과 첨부 JPG, `01_brainstorm_open_flow.svg`에 내장된 JPG가 바이트 단위로 모두 동일하다.

- SHA-256: `bd40e563ec3ea603bd0a8b0aa2a018fc30fd7693b2633794587c3420b9d7c51a`
- 원본 크기와 화면 비율: 855×595. `object-fit: contain`으로 전체 장면을 표시한다.
- 원래 좌석 유지: 왼쪽 보라, 뒤쪽 민트, 오른쪽 살구, 앞쪽 흰 사용자.
- 얼굴·눈·입·몸통·색상·배경·원탁·소품을 다시 그린 부분은 없다.
- 선택 카드와 Flow 아바타는 동일 JPG의 일부를 CSS 뷰포트로 보여 준다. 독립 캐릭터 스프라이트라고 주장하지 않는다.
- v0.4 단순 SVG 캐릭터는 실제 UI에서 더 이상 로드하지 않는다. 이전 파일은 참고 자료로만 보존했다.

## 분리하지 못한 자산

첨부 v0.3에는 투명 캐릭터 원본이나 원탁·배경 파츠가 없다. 캐릭터 네 명, 원탁, 의자, 소품, 배경과 영어 예시 말풍선은 하나의 JPG에 합쳐져 있다. 정확한 분리 원본이 생기기 전까지 이 합성 장면을 유지한다. 이는 전체 웹 화면을 배경 이미지로 붙인 구현이 아니다. 헤더·패널·버튼·카드·입력창·실제 말풍선은 HTML/CSS다.

영어 말풍선은 원본 일부라 지우거나 대사를 바꿀 수 없다. 장면에 예시임을 안내하며 실제 대사는 HTML 말풍선과 Flow에 표시한다. HTML 말풍선의 좌표는 원래 예시 말풍선 영역에 맞춰 얼굴을 가리지 않도록 조정했다. 작은 화면에서는 긴 대사를 스크롤하거나 Flow에서 읽는다.

`static/assets/scene-v03/manifest.json`은 출처·원본 해시·합성 자산 여부와 향후 필요한 파츠 목록을 기록한다. 자산 제작이나 분리를 완료했다고 표시하지 않는다.

## 유지한 v0.4 구조와 이번 변경 파일

기술 스택은 기존 FastAPI/WebSocket + HTML/CSS/ES 모듈이다. React로 다시 만들거나 라이브러리를 추가하지 않았다.

| 파일 | 이번 변경 |
|---|---|
| `static/components/scene.js` | 원본 장면 사용, 네 캐릭터의 투명 상태 연결 앵커, 원본 좌표·크기 정의 |
| `static/components/brainstorm.js` | 원본 아바타, 독립 MessageComposer, 기존 MessageRow/SpeechBubble/IdeaCard 유지 |
| `static/components/layout.js` | 독립 Header 추가, ProjectSidebar·SidebarDrawer 유지 |
| `static/components/agent-state.js` | 원본의 좌석 순서에 맞춘 독립 시선 상태 |
| `static/app.js`, `static/index.html` | Header·MessageComposer 조합, 기존 이벤트·입력 ID·라우팅 유지 |
| `static/styles/brainstorm.css`, `static/styles/ui.css` | 원본 비율, 말풍선 좌표, CSS 아바타 뷰포트 |
| `static/assets/scene-v03/` | 수정하지 않은 JPG와 자산 명세 |
| `tests/frontend/state.test.mjs` | 원본 해시 보호 검증, 좌석에 맞는 시선 회귀 검증 |
| `design/reference-v03/` | 첨부 자료 원본 보관, 플러그인 미실행 |

Button·Tabs·Input·Card·Modal, 왼쪽 프로젝트 목록, RightPanel(SessionInspector), Flow/Ideas/Notes, 280ms 패널 접기·펼치기, 반응형 서랍과 모바일 고정 입력창은 유지한다. 패널을 접으면 중앙 레이아웃은 넓어지고, 원본 그림은 종횡비를 유지해 함께 정렬된다.

기존 `bstom.ui.v1` 저장 키, 아이디어·Notes·프로필과 서버 대화 기록을 그대로 유지했다. AI 엔진·키·호출 한도 처리·v9 프롬프트는 변경하지 않았다.

## Rive 준비 상태

각 캐릭터마다 독립 `Agent`와 `AgentState`를 유지한다. `mode`는 idle/speaking/listening/thinking, `lookX`는 -1~1, `talking`·`react`는 boolean, `expression`은 neutral/happy/curious다. Reacting은 `react` 펄스로 전달한다. 발언자가 바뀌면 다른 캐릭터의 경청·시선·반응 상태도 갱신한다.

투명 앵커는 상태를 전달하는 자리이며 현재 그림을 바꾸지 않는다. `.riv` 파일·runtime·가짜 애니메이션은 없다. 향후 원본 형태를 정확히 보존한 배경/원탁/캐릭터/의자/소품 파츠와 캐릭터 내부 리깅 레이어가 먼저 필요하다. 승인된 `.riv` 파일이 생기면 실제 상태 머신 입력을 확인하고 `update(state)`/`dispose()` 어댑터로 `scene.agents[id].connect(adapter)`에 연결한다. 합성 JPG에 추가로 캐릭터를 그리면 중복되므로, 승인된 분리 배경까지 준비한 뒤 장면 전체를 교체해야 한다.

## 최종 검증

- 전체 프론트엔드 JS 문법 검사 통과. 프론트엔드 테스트 5개 통과: 원본 해시, 데이터 이전, 메모/패널 복원, 시선 전환, 어댑터 해제.
- 백엔드와 3D 실험실 소스는 이번에 변경하지 않았다.
- 실제 브라우저에서 주제 입력 → 친구 선택/해제 → 민트 테마 → 체험 세션 → 사용자 발언 전송 → 정지 → 아이디어 저장/삭제 → 대화 종료/기록 저장을 확인했다. 클라우드 API 호출은 하지 않았다.
- Flow/Ideas/Notes 전환과 기존 Notes 복원, 보관함의 기존 두 아이디어, 기존 프로필 이름, 기록 검색을 확인했다.
- 1280×720, 1024×768, 390×844, 320×568에서 전체 원본 장면과 입력창이 화면에 들어오며 가로 넘침이 없다. 모바일 우측 패널도 열고 닫힌다.
- 브라우저 콘솔 오류 0건. 제목·8900 포트·`workspace_id=2e08696f8efcf524`·UI 버전 0.4.0을 확인했다.
- 비교: `preview/v03-restore-before.png`, `v03-restore-after.png`, `v03-restore-closed.png`, `v03-restore-mobile.png`, `v03-restore-home.png`.

검증용 체험 세션 `v0.3 원본 복원 입력 검증`은 종료 후 기록에 남겼다. 검증용으로 추가한 아이디어만 취소했고 기존 아이디어와 사용자 기록을 삭제하지 않았다.
