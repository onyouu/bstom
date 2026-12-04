# 캡슐 캐릭터 모델링 가이드

업로드된 원탁 장면을 참고한 **모델링 초안**입니다. 원본은 단일 이미지이므로 깊이·측면·후면을 확정할 수 없습니다. 흰 사용자는 뒷모습만 보여 정면 얼굴을 추정했습니다. 제공 GLB와 도면은 최종 승인 모델이 아니며 앱의 원본 장면은 그대로 유지합니다.

## 기준 비율과 좌표

| 항목 | 작업 단위 값 |
|---|---:|
| 몸체 높이 H | 1.52 |
| 몸체 너비 W / 깊이 D | 0.84 / 0.84 |
| 반지름 / 가운데 직선 구간 | 0.42 / 0.68 |
| 높이 : 몸체 너비 | 약 1.81 : 1 |
| 손 포함 너비 | 약 1.26 |
| 얼굴 패치 중심 | (0, 0.86, 0.385) |
| 눈 중심 | (±0.12, 0.87, 0.448) |
| 눈 간격 | 0.24 |
| 입 중심 | (0, 0.735, 0.447) |
| 손 노드 기준 위치 | (±0.49, 0.45, 0.08) |
| 원점 / 축 | 바닥 중심 (0,0,0) / Y 위, +Z 얼굴 앞 |

m를 기준으로 한 작업 단위이며 실물 크기 측정값이 아닙니다. GLB는 Body, FacePatch, Eye_L/R, Mouth, Tongue, Hand_L/R로 분리했습니다. 손은 중립 위치의 보조 메시이며 원본의 손 흔들기·테이블 접촉 자세는 추가 작업입니다. 네 캐릭터는 같은 기본 기하를 공유합니다.

| 캐릭터 / 파일 | sRGB 몸체 색 |
|---|---|
| 초록 / naru.glb | #77CFAC |
| 보라 / sol.glb | #AD90ED |
| 살구 / mio.glb | #FFAD8B |
| 흰 사용자 / user.glb | #FFFFFF |

색은 참고용 UI 토큰이며 이미지의 조명 포함 픽셀과 같지는 않습니다. GLB baseColorFactor는 선형 색으로 변환했습니다. 몸체 roughness 0.28 / metallic 0이며 조명·톤 매핑에 따라 다르게 보입니다. UV 텍스처·뼈대·표정 리깅은 아직 없습니다. 특히 보라의 감은 눈과 각자의 손동작을 추가해야 합니다.

## Figma에서 도면 편집

`character-turnarounds.svg`를 Figma Design으로 가져오세요. 네 명 × 정면·우측면·후면, 비율과 기준선을 벡터로 편집할 수 있습니다. 실루엣·위치는 모델 작업 기준을 보여주는 도식이며 곡면 가림과 투영을 근사했습니다. SVG를 메시의 정밀 투영으로 오해하지 마세요. 최종 모델을 만들면 Blender 직교 카메라로 다시 렌더링해 이 도면을 교체하면 됩니다.

Figma는 도면, 주석, 비율 검토와 디자인 시스템을 관리합니다. 3D 기하·리깅은 Blender에서 만들고 웹 렌더링은 Three.js에서 수행합니다.

## Blender 작업

File → Import → glTF 2.0에서 네 GLB를 가져오세요. Blender는 glTF의 Y-up을 자체 Z-up으로 변환합니다. Body 치수와 바닥 원점, 얼굴 노드 분리 상태를 확인하세요. [Blender glTF 매뉴얼](https://docs.blender.org/manual/en/latest/addons/import_export/scene_gltf2.html)

캡슐을 다시 만들려면 반지름 0.42의 반구 두 개 사이에 높이 0.68의 원통을 연결합니다. 원주 32분할·반구 8단이 제공 몸체의 기준입니다. 얼굴 패치와 손을 원본 실루엣에 맞추고 표정 키·손 리깅을 추가합니다. 정면·측면·후면 직교 카메라에서 검토한 뒤 웹용 GLB로 내보내세요.

`blender_prepare.py`를 Blender의 Scripting에서 열어 실행하면 별도 컬렉션으로 GLB를 가져와 `design/bstom-proposal.blend`를 저장합니다. 이 PC에 Blender가 없어 스크립트는 실행 검증하지 않았으며 `.blend` 파일을 제작했다고 주장하지 않습니다. GLB 자체는 브라우저 로드와 구조 검사를 통과했습니다.

## Three.js 모델 뷰어

앱 실행 후 `/static/character-lab.html`에서 캐릭터를 고르고 정면·측면·후면·입체를 확인합니다. 소스는 `src/character-lab.js`, 실행용 번들은 포함돼 있습니다. GLTFLoader, orthographic camera, 최대 DPR 2를 사용합니다. WebGL 실패는 상태 문구로 안내합니다. [GLTFLoader](https://threejs.org/docs/pages/GLTFLoader.html)

직접 캡슐을 만들 때는 `new THREE.CapsuleGeometry(0.42, 0.68, 8, 32)`를 쓰고 중심을 Y=0.76으로 올리면 같은 높이입니다. [CapsuleGeometry](https://threejs.org/docs/pages/CapsuleGeometry.html)

최종 승인 전 확인할 것은 얼굴의 흰 영역 윤곽, 눈·입의 크기, 몸체 가로세로 비율, 손 위치와 움직임, 표면 광택입니다. 원본 3D 또는 추가 각도 이미지가 확보되면 추정한 깊이와 흰 사용자 정면을 먼저 갱신하세요.
