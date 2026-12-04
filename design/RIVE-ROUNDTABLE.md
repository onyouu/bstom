# BSTOM 부산 여행 목업 · 실제 Rive 원탁

검증일: 2026-10-15. 기준 화면: `image/부산 여행 브레인스토밍 UI Mockup.png`.

**최신 수정:** 손·몸통 변형과 착석 배치를 수정한 결과는 [SCENE-FIX-RESULT-2026-10-15.md](SCENE-FIX-RESULT-2026-10-15.md)를 확인하세요. 아래 제작 설명도 현재 리그 기준으로 갱신했습니다.

## 실행

프로젝트 루트의 `Bstom.cmd`를 실행합니다. 실행기는 이 폴더의 workspace ID와 `rive-v1` 리비전을 확인하고 사용 가능한 서버를 엽니다. 이번 검증 주소는 **http://127.0.0.1:8899/** 입니다. 포트는 다른 실행 환경에서 달라질 수 있습니다.

- 실제 응답: `/api/config` → `workspace_id: 2e08696f8efcf524`, `revision: rive-v1`.
- 브라우저 제목: `BSTOM · 생각이 자라는 원탁`.
- 새 화면은 로컬 데모입니다. 실제 AI·음성 호출은 연결하지 않았습니다.
- 예전 서비스는 `/static/classic.html`에 남아 있습니다. `data/`, 기존 자격 증명, 기존 브라우저 저장소는 삭제하거나 변환하지 않았습니다.
- localStorage는 주소와 포트별입니다. 다른 포트에서 보았던 기록은 그 주소에 남아 있으며 자동으로 합쳐지지 않습니다.

## 구현한 동작

- 흰 배경, 뒤쪽 민트와 태블릿, 안쪽을 향한 왼쪽 퍼플, 오른쪽 핑크, 앞쪽 흰 사용자 뒷모습과 의자를 배치했습니다.
- 원탁·의자·캐릭터·소품은 독립 이미지입니다. 몸·눈·입·머리 장식은 미세한 메시 변형을 사용하고, 팔은 새로 분리한 래스터 부품을 어깨 축에서 회전시킵니다. 팔에는 메시 변형을 적용하지 않습니다. CSS 흔들기나 동영상 재생으로 대체하지 않았습니다.
- 숨쉬기, 서로 다른 시점의 눈깜빡임, 시선, 발언 중 입·팔 움직임, 청취·끄덕임, 생각하기, 사용자 필기와 손들기가 있습니다.
- 새 발언은 짧은 생각하기 후 발언 자세로 전환됩니다. 다른 친구들은 듣고, 돌아가며 한 번 반응합니다. 약 2.9초 후 기본 자세로 돌아옵니다. 사용자는 입력 때 작은 손들기→필기→대기로 전환합니다. 대기 중에는 계속 필기하지 않습니다.
- 세션을 다시 열 때 기존 마지막 메시지를 새 발언으로 취급하지 않습니다. 선택하지 않은 친구는 숨기며 빈 의자와 다른 친구의 자리는 유지합니다.
- 일시정지, 운영체제·프로필의 움직임 줄이기, 문서 비활성화에 대응합니다. 실패하거나 움직임을 줄이면 같은 자산·좌표의 SVG 정적 장면이 표시됩니다.
- 말풍선·입력·메뉴는 HTML입니다. 주제, 친구 선택, 공간 선택, 보관함, 프로필, 기록, 프로젝트·세션, 메모와 저장 기능을 유지합니다.
- 900×650 장면 전체가 비례 축소됩니다. 장면 영역이 640px 이하이면 작은 말풍선 대신 아래에 최신 대사를 15px 카드로 표시합니다. 전체 기록은 대화 패널에 유지합니다.

## 제작 파일과 재빌드

| 파일 | 역할 |
|---|---|
| `design/rive-source/seated-parts-v2.png` | 몸통 4개와 실제로 분리된 팔 7개 |
| `design/rive-source/table-props-v2.png` | 평평한 지도·태블릿 뒷면·메모지 |
| `design/rive-source/furniture.png` | 투명 원탁·의자 아틀라스 |
| `src/prototype/data/scene-layout.json` | Rive와 정적 대체 화면이 공유하는 좌표·가림 순서·어깨 축 |
| `design/rive/assets/` | 분리된 래스터 이미지와 제공된 소품 |
| `design/rive/scene.rml` | 편집 가능한 장면, 본·메시, 타임라인, 상태 머신 |
| `design/rive/rive.yaml` | 공식 CLI 제작 설정 |
| `design/rive/rig-manifest.json` | 캐릭터 좌표·본·레이어·상태 목록 |
| `design/rive/build/bstom-roundtable.riv` | 컴파일 결과 |
| `static/assets/rive/bstom-roundtable.riv` | 웹 실행용 실제 Rive 파일 |
| `src/prototype/components/BrainstormScene.tsx` | React 상태 연결과 접근 가능한 말풍선·정적 대체 장면 |

검증한 도구는 Node 24.19.0, 공식 Rive CLI **1.5.1**, `@rive-app/canvas` **2.44.2**입니다. 이미지 처리에는 Node 20.9 이상이 필요합니다. 정확한 npm 버전은 lockfile에 고정됩니다.

```powershell
npm ci
npm run assets:rive
npm run build:rive
npm run build:prototype
npm run check
npm run test:ui
.\.venv\Scripts\python.exe -m pytest -q
```

`assets:rive`는 프로젝트 안의 세 아틀라스와 제공된 소품만 읽습니다. 재빌드에 Downloads나 이미지 생성 서비스가 필요하지 않습니다. `build:rive`는 기본적으로 `%USERPROFILE%/.rive/versions/1.5.1/rive.exe`를 사용하며 다른 설치 위치는 환경변수 `RIVE_CLI`로 지정합니다. 내부적으로 공식 CLI의 `--verify`, `inspect --summary`, `--once`를 실행한 뒤 런타임 파일과 로컬 WASM을 복사합니다.

RML을 직접 편집한 경우 생성 스크립트를 다시 실행하면 덮어쓰므로, 반복 생성할 수정은 `scripts/build-rive-scene.mjs`에도 반영하세요. RML만 편집한 결과를 컴파일하려면 다음을 사용합니다.

```powershell
& "$env:USERPROFILE/.rive/versions/1.5.1/rive.exe" design/rive --verify
& "$env:USERPROFILE/.rive/versions/1.5.1/rive.exe" inspect design/rive --summary
& "$env:USERPROFILE/.rive/versions/1.5.1/rive.exe" design/rive --once
Copy-Item design/rive/build/bstom-roundtable.riv static/assets/rive/bstom-roundtable.riv
```

네이티브 미리보기는 같은 실행 파일에 `design/rive`만 전달합니다. 프레임 캡처 시 `--advance=60`은 60프레임, `--advance=1s`는 1초입니다. `--advance=1`은 1초가 아닙니다. Rive 내부 스크립트는 사용하지 않습니다. 계정 업로드나 `rive push`도 필요하지 않습니다.

## React 연결 계약

아트보드 `BSTOM Roundtable`, 상태 머신 `Conversation`, View Model `BSTOMScene`.

`{actor}`는 `mint`, `purple`, `pink`, `user` 중 하나입니다.

| 숫자 속성 | 값 |
|---|---|
| `{actor}Mode` | 0 idle, 1 listening, 2 speaking, 3 thinking, 4 writing |
| `{actor}Look` | -1 왼쪽, 0 중앙, 1 오른쪽; 중간값 가능 |
| `{actor}React` | 0 기본, 1 짧은 리액션; 종료 후 0으로 복귀 |
| `{actor}Visible` | 0 숨김, 1 참여 |

타임라인 38개, 상태 머신 레이어 13개, RootBone 16개, 메시 5개입니다. 팔 회전은 각 팔마다 하나의 상태 머신 레이어만 소유합니다. 사용자의 작은 손들기는 Mode 2, 필기는 Mode 4로 실행합니다. `userReact`는 호환성을 위해 남겨 둔 예약 속성이며 사용자 팔을 중복 제어하지 않습니다. 접촉하는 팔은 고정하고 나머지는 최대 약 4도, 사용자 손들기는 약 7도로 제한했습니다. 큰 회전이나 임의의 팔 자세까지 지원하는 다방향 모델은 아닙니다.

## 이미지 제작 출처와 지시 요약

**내장 imagegen 도구**로 제공된 목업·캐릭터를 참고해 착석 캐릭터와 가구 아틀라스를 만들었습니다. 새 그림을 원본 픽셀 그대로 잘라낸 결과라고 주장하지 않습니다. 제공된 원본, 기존 승인 합성 장면, 별도 3D 초안은 덮어쓰지 않았습니다.

아래는 재제작에 사용할 수 있는 제작 지시 요약이며 원래 호출문을 그대로 인용한 것은 아닙니다.

1. 캐릭터: 제공된 BSTOM의 얼굴 비율, 윤곽, 파스텔 질감을 유지한 투명 배경 2×2 아틀라스. 뒤쪽 중앙에서 태블릿을 잡은 민트, 왼쪽에서 안쪽을 보는 퍼플, 오른쪽에서 상판에 손을 얹을 핑크, 앞쪽 의자에 앉을 흰 사용자 뒷모습과 팔. 탁자·배경·문자 없이 캐릭터를 서로 분리하며 3D나 단순 벡터로 바꾸지 않는다.
2. 가구: 부산 여행 목업의 시점에 맞춘 따뜻한 나무 원탁과 네 방향의 의자를 투명 배경에 서로 분리해 배치한다. 캐릭터·문자·실내 배경을 넣지 않고 원본의 부드러운 일러스트 질감을 유지한다.

저장 결과는 `design/rive-source/`의 두 PNG입니다. 기존 제공 이미지의 지도·컵·화분·노트북·책은 `static/assets/pastel/decorations/`에서 복사했습니다.

## 검증과 결과물

아래 목록에는 초기 구축 때의 검증도 포함됩니다. 이번 착석·손동작 수정에서 재실행한 항목과 최신 결과물은 [최신 수정 결과](SCENE-FIX-RESULT-2026-10-15.md#확인한-결과)에 구분했습니다.

- 공식 CLI 컴파일·구조 검사: 오류 0, 경고 0. 실행용 `.riv`와 제작 산출물을 생성했습니다.
- `npm run check`, `npm run build`, `npm run test:ui` 통과. 기존 UI 상태 테스트 5개 통과.
- 백엔드 회귀 68개 통과. Starlette/httpx 관련 기존 deprecation 경고 1개.
- 실제 브라우저: 1536·1366·768·390·320px에서 Rive 로드, 가로 넘침 없음, 콘솔 오류 없음.
- 나머지 6개 화면은 1536·768·390·320px에서 화면 전환과 가로 넘침을 확인했습니다.
- 모바일 패널·메모·입력·새로고침 저장, 선택한 친구만 표시, 운영체제 움직임 줄이기 검사 통과.
- 전체 클릭 흐름 15개 검사 통과: 패널 크기 전환, 메모 유지, 발언 저장, 아이디어 생성·상세·삭제, 프로젝트 생성, 친구 선택, 테마 값 저장, 새 세션 재로드, 기록에서 이전 세션 복원, 프로필·움직임 설정 저장. 브라우저 오류와 실제 AI/API/WebSocket 요청은 없었습니다.
- 일시정지 시 캔버스 픽셀이 고정되고 재개하면 달라짐을 확인했습니다. 비활성 탭 처리는 `document.hidden`과 `visibilitychange`를 모의해 검사했으며 모든 OS의 실제 탭 스케줄링을 검증한 것은 아닙니다.
- `.riv` 요청을 중단시켜 정적 대체 화면·입력·복구를 검사했습니다. 테스트는 별도 임시 브라우저 컨텍스트를 사용합니다.

주요 결과물:

- [목업 왼쪽 / 구현 오른쪽 비교](../output/playwright/rive-reference-comparison.png)
- [1536px 화면](../output/playwright/rive-1536.png), [1366px](../output/playwright/rive-1366.png), [768px](../output/playwright/rive-768.png), [390px](../output/playwright/rive-390.png), [320px](../output/playwright/rive-320.png)
- [실제 브라우저 동작 녹화](../output/playwright/bstom-rive-demo.webm)
- [로딩 실패 대체 화면](../output/playwright/rive-load-fallback.png)
- 화면별 추가 캡처: `output/playwright/rive-{폭}-{topic|agents|themes|ideas|history|profile}.png`

재검사 스크립트는 `scripts/qa-rive-*.cjs`에 있습니다. Playwright CLI에서 `run-code --filename`으로 실행하며 검증 서버 8899를 대상으로 합니다. 사용자 데이터가 있는 기본 컨텍스트를 초기화하지 않습니다.

## 원본과 남은 차이 / 범위 밖

**픽셀 단위 동일 재현은 아닙니다.** 생성된 착석 자산의 손·의자·캐릭터 세부 윤곽과 얼굴 일부 비율, 그림자, 패널·말풍선 간격은 목업과 차이가 있습니다. 지도는 제공된 접힌 지도 자산을 사용하여 목업의 평평한 지도와 다릅니다. 서비스 텍스트는 한국어로 유지했습니다.

캐릭터의 얼굴·팔 등은 별도 메시 영역이지만 가려진 면까지 모두 독립적으로 채색한 스프라이트 세트는 아닙니다. 현재 범위의 작은 동작을 위해 만들었으며 큰 손들기·회전에는 추가 원화 작업이 필요합니다. 눈·입은 래스터 변형을 사용하므로 프레임별 표정을 새로 그린 방식과 차이가 있습니다. 발언 입 움직임은 예시 리듬이며 음소 동기화가 아닙니다.

실제 AI·음성 연결, 음성 립싱크, 테마별 Rive 장면, 공동 편집·클라우드 동기화는 이번 수정에 포함하지 않았습니다. 테마 선택 화면과 저장값은 유지하되 이번 Rive 원탁은 흰 기본 공간으로 고정했습니다.
