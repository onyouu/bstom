# Figma 연결·편집 가능한 디자인 시스템

## 확인 결과

연결된 Figma 계정은 조회됐으며 반환된 팀 좌석은 Starter / View입니다. 이전 대화·로컬 소스·업로드된 ZIP에는 대상 Figma 파일 링크가 없습니다. ZIP의 화면 디자인은 확인하고 웹에 반영했습니다. 따라서 기존 디자인의 레이어, 컴포넌트, 변수, 실제 쓰기 권한은 확인하지 못했습니다. **이 작업에서 기존 Figma 파일을 업데이트하지 않았습니다.** View 좌석과 편집 권한의 차이는 [Figma 공식 안내](https://help.figma.com/hc/en-us/articles/360039960434-Compare-and-manage-seats-in-Figma)를 참고하세요. 권한을 자동 변경하거나 유료 좌석을 요청하지 않았습니다.

## 준비된 자료

`tokens.json`은 웹의 `static/tokens.css`와 대응하는 색·간격·반경을 담습니다. `figma-plugin/`은 네이티브 Figma 개발 플러그인 패키지이며 대상 파일에 기존 페이지를 건드리지 않고 별도 페이지와 편집 가능한 변수·텍스트 스타일·컴포넌트를 만드는 용도입니다. 아직 Figma에서 실행·시각 검증하지 않았습니다.

포함 컴포넌트는 Button 8상태, AgentChoice 6상태, TopicInput 3상태, ThemeChoice 6상태, Feedback 3상태입니다. 색상·간격·반경은 변수에 연결하며 primitive → semantic alias와 CSS 변수 이름을 사용합니다. 같은 이름의 가져오기 페이지가 이미 있으면 다시 생성하지 않습니다. 네이티브 텍스트와 벡터를 사용하며 완성 화면의 스크린샷을 디자인 레이어로 붙이지 않습니다. 처음 실행 시 실제 사용 가능한 Pretendard / Malgun Gothic / Noto Sans KR / Arial 글꼴 중 하나를 선택하고 페이지에 선택 결과를 표시합니다. 원본 웹은 Pretendard와 한국어 대체 글꼴 스택을 사용합니다. 실제 Figma 글꼴과 비교해 맞춰야 합니다.

## 가져오기

1. 편집할 수 있는 Figma Design 파일을 엽니다.
2. Figma 데스크톱의 Plugins → Development → New plugin에서 간단한 Design 플러그인을 생성합니다. Figma가 발급한 manifest의 실제 `id`를 유지하고, `manifest.template.json`의 나머지 필드를 적용합니다. 이 템플릿의 ID 자리표시는 직접 가져오기에 사용할 수 없습니다. [공식 manifest 안내](https://developers.figma.com/docs/plugins/manifest/)
3. 생성된 플러그인 폴더의 `code.js`를 제공 파일로 교체한 뒤 Bstom editable design handoff를 실행합니다. 새 폴더를 다시 등록한다면 Import plugin from manifest에서 실제 ID를 채운 `manifest.json`을 선택하세요.
4. 생성된 `Bstom / Frontend handoff v1`의 review frame에서 텍스트 넘침, font, 상태를 확인합니다. 문제가 있으면 해당 **새 페이지와 새 컬렉션만** 대상으로 복구합니다. 기존 디자인 시스템이 있으면 중복 시스템을 바로 게시하지 말고 대응 토큰과 컴포넌트를 먼저 매핑하세요.
5. `character-turnarounds.svg`를 가져오면 12개 초안 뷰와 기준선·눈·텍스트를 벡터로 편집할 수 있습니다.

직접 연결 작업을 이어갈 때는 승인된 파일 URL과 프레임을 지정하면 기존 컴포넌트·변수·라이브러리를 먼저 검사한 후 필요한 부분만 갱신할 수 있습니다. 준비된 플러그인은 오프라인 handoff 대안이며 기존 파일에 쓰기 성공을 증명하지 않습니다.

## 웹과 연결

| 웹 파일 / UI | Figma 자료 |
|---|---|
| tokens.css | primitive·semantic variables / tokens.json |
| primary·secondary 버튼 | Button / Style, State |
| agent-choice | AgentChoice / Agent, Selected |
| topic textarea | TopicInput / State |
| theme-option | ThemeChoice / Theme, Selected |
| waitBanner·empty-state·toast | Feedback / State |
| 캐릭터 GLB | 도면 SVG, 모델 가이드 |

전체 앱 화면의 Figma 변환과 Code Connect 매핑은 대상 파일 확보 후 진행해야 합니다. 제공 패키지는 변수·스타일·기본 컴포넌트의 편집 가능성을 위한 출발점입니다.
