# 새 친구·테이블 이미지 제작 프롬프트 (2026-12-04)

새 친구 레몬·하늘·코코와, 누구든 아무 자리에 앉을 수 있는 원탁을 위한 이미지 목록입니다.
지금 새 친구는 앱에서 SVG 캡슐 대체 그림으로 표시됩니다. 아래 이미지를 받으면 실제 그림으로 바꿉니다.

## 사용 방법

1. 매번 **참고 이미지 2장**을 같이 첨부합니다.
   - `static/assets/pastel/characters/mint.png` (캐릭터 화풍)
   - `static/assets/assembled-v1/reference.png` (원탁 시점·착석 자세)
2. 아래 **공통 스타일** 문단을 각 프롬프트 앞에 붙입니다.
3. 배경은 반드시 **실제 투명(PNG 알파)**. 글자·라벨·그림자·배경 장식 없음.
4. 결과는 `design/table-v2/`에 표의 파일명으로 저장하면, 제가 잘라서 앱에 연결합니다.

### 공통 스타일 (모든 프롬프트 앞에 붙이기)

```
Match the attached BSTOM mascot references exactly in style: soft pastel watercolor fill with a gentle glossy highlight on the upper-left, thick rounded outline in a darker shade of the body color, a large ivory face patch, tiny dark oval eyes, small open smile, soft pink blush circles, short stubby arms and feet, chubby rounded body. Clean flat 2D illustration, no 3D render, no texture noise. Genuine transparent background, no shadows outside the object, no glow, no text, no labels, no frame.
```

### 친구별 디자인 키 (모든 프롬프트에서 동일하게 유지)

| 친구 | 몸 색 | 외곽선 | 머리 위 표식 | 성격이 보이는 포인트 |
|---|---|---|---|---|
| 레몬 | 버터 옐로 `#fddc8a` | 겨자 브라운 `#8a5a00` | 작은 초록 잎 하나 달린 레몬 꼭지 | 씩씩한 표정, 살짝 올라간 눈썹 |
| 하늘 | 파스텔 스카이 `#a9d6fb` | 네이비 `#1d5a93` | 머리 위에 붙은 작은 흰 구름 뭉치 | 느긋하게 반쯤 감은 눈, 몽글한 미소 |
| 코코 | 밀크 코코아 `#e3c3a4` | 초콜릿 `#6b4325` | 둥근 곰 귀 두 개 | 포근한 표정, 볼 터치 진하게 |

---

## 1. 정면 초상화 (필수 · 3장)

선택 아이콘, 친구 소개 창, 대화 기록 아바타에 쓰입니다. 기존 `mint.png`와 같은 크기·구도.

| 파일 | 크기 |
|---|---|
| `characters/lemon.png` · `characters/sky.png` · `characters/cocoa.png` | 약 900×950, 정사각에 가깝게, 캐릭터가 화면 90% |

**레몬**
```
[공통 스타일] A single standing front-facing BSTOM mascot named Lemon, same proportions and pose as the attached mint mascot. Butter-yellow body (#fddc8a) with mustard-brown outline (#8a5a00). On top of the head a short lemon stem with one small green leaf instead of the mint sprout. Confident cheerful face with slightly raised eyebrows. Centered, full body visible, feet on the bottom edge, about 900x950 px.
```

**하늘**
```
[공통 스타일] A single standing front-facing BSTOM mascot named Sky, same proportions and pose as the attached mint mascot. Pastel sky-blue body (#a9d6fb) with navy outline (#1d5a93). On top of the head a small fluffy white cloud tuft made of three puffs, outlined in navy. Relaxed dreamy face with gently half-closed happy eyes and a soft smile. Centered, full body visible, about 900x950 px.
```

**코코**
```
[공통 스타일] A single standing front-facing BSTOM mascot named Cocoa, same proportions and pose as the attached mint mascot. Milk-cocoa body (#e3c3a4) with chocolate-brown outline (#6b4325). Two small round bear ears on top of the head instead of a sprout. Warm cozy face with slightly stronger pink blush. Centered, full body visible, about 900x950 px.
```

---

## 2. 착석 스프라이트 — 3자리 × 친구 (필수)

원탁에는 3자리가 있습니다. 누가 어느 자리에 앉아도 자연스럽도록 **모든 친구가 세 자리 자세를 모두** 가져야 합니다.

| 자리 | 시점·자세 (reference.png 기준) |
|---|---|
| 뒤 (가운데) | 정면을 보며 살짝 아래 테이블을 내려다봄, 두 팔을 앞 테이블 위에 둠 |
| 왼쪽 | 3/4 측면, 오른쪽(테이블 중앙)을 바라봄, 두 팔을 오른쪽 아래 테이블에 얹음 |
| 오른쪽 | 3/4 측면, 왼쪽(테이블 중앙)을 바라봄, 두 팔을 왼쪽 아래 테이블에 얹음 |

시트 하나에 한 친구의 세 자세를 넣습니다.

| 파일 | 내용 |
|---|---|
| `table-v2/seated-lemon.png` | 레몬 3자세 |
| `table-v2/seated-sky.png` | 하늘 3자세 |
| `table-v2/seated-cocoa.png` | 코코 3자세 |
| `table-v2/seated-originals-swap.png` | 기존 친구의 빠진 자세 6개 (아래 참고) |

**새 친구 시트 (친구 이름과 색만 바꿔서 3번)**
```
[공통 스타일] Production sprite sheet of the BSTOM mascot {NAME} ({BODY COLOR}, {OUTLINE COLOR} outline, {HEAD MARK}). Landscape 1536x1024, THREE columns with wide empty gutters, one seated pose per column, no chairs, no table, no props, no legs visible below the seat line. Use the attached UI mockup as the exact camera angle (about 35 degrees from above) and seated scale.
Column 1: BACK seat - facing the viewer, looking slightly down at a table in front, both stubby arms resting forward as if on a tabletop.
Column 2: LEFT seat - three-quarter view looking RIGHT toward the table center, both arms reaching right and down to rest on a tabletop, like the lavender mascot in the mockup.
Column 3: RIGHT seat - three-quarter view looking LEFT toward the table center, both arms reaching left and down, like the pink mascot in the mockup.
Each body complete with a naturally rounded bottom, not cut flat. Same character size in all three columns. Bodies fit within x=40..480, 548..988, 1056..1496 and y=60..960.
```

**기존 친구 빠진 자세 시트**
```
[공통 스타일] Production sprite sheet with SIX seated BSTOM mascots in two rows of three, landscape 1536x1024, wide gutters, no chairs, no table, no props. Copy each character exactly from the attached mockup and references. Camera angle exactly as the attached UI mockup.
Row 1: mint mascot (single leaf sprout) in LEFT seat pose looking right with arms on the table; mint mascot in RIGHT seat pose looking left with arms on the table; lavender mascot (curled antenna) in BACK seat pose facing the viewer.
Row 2: lavender mascot in RIGHT seat pose looking left; pink mascot (heart on top) in BACK seat pose facing the viewer; pink mascot in LEFT seat pose looking right.
No tablet in mint's hands. Same scale for all six, rounded complete bottoms.
```

---

## 3. 원탁 세트 (선택)

지금 원탁·의자·바닥 그림자는 그대로 써도 됩니다(`assembled-v1/`). 아래 둘 중 필요한 것만 만드세요.

### 3-A. 빈 자리용 의자 (권장)
친구가 2명일 때 빈 의자가 어색하지 않도록, 의자 앞을 살짝 뺀 "빈 자리" 버전.

| 파일 | 내용 |
|---|---|
| `table-v2/chairs-empty.png` | 뒤·왼쪽·오른쪽 빈 의자 3개, 쿠션 위에 작은 담요나 방석 |

```
[공통 스타일, but for furniture] Transparent sprite sheet with THREE separate empty wooden chairs matching the attached mockup exactly in color, outline and perspective: back seat chair facing the viewer, left seat chair angled toward the table center, right seat chair angled toward the table center. Each chair pulled slightly back from the table with a small pastel cushion on the seat, as if waiting for a friend. Landscape 1536x1024, one chair per third, no table, no characters.
```

### 3-B. 5인용 타원 테이블 (나중에 한 테이블 인원을 늘릴 때)
지금 앱은 한 테이블에 친구 3명까지입니다. 5명까지 앉히려면 엔진 한도와 장면 배치를 같이 바꿔야 합니다.

| 파일 | 내용 |
|---|---|
| `table-v2/table-oval-5.png` | 상판·앞 테두리·다리 분리, 같은 시점의 넓은 타원 원탁 |
| `table-v2/chairs-oval-5.png` | 의자 5개 (뒤 왼쪽·뒤 가운데·뒤 오른쪽·왼쪽 끝·오른쪽 끝) |

```
[공통 스타일, but for furniture] Transparent production sprite sheet of a wide oval wooden table for five mascots plus one user in front, matching the attached mockup exactly in warm honey wood color, rounded outline and 35-degree camera. Provide separately: (1) the tabletop surface only, (2) the front rim with legs only, aligned to stack on the tabletop. Landscape 1536x1024, no chairs, no props, no characters.
```

---

## 4. 친구별 테이블 소품 (선택)

자리 앞에 두는 개인 물건입니다. 민트의 태블릿처럼 성격을 보여 줍니다.

| 파일 | 내용 |
|---|---|
| `table-v2/props-friends.png` | 레몬: 체크리스트 메모와 작은 계산기 · 하늘: 종이비행기 · 코코: 펼친 그림책 |

```
[공통 스타일, but for props] Transparent prop sprite sheet with THREE isolated small table props, lying flat on a tabletop at the attached mockup's 35-degree perspective, one per third of a 1536x1024 canvas: LEFT a cream checklist note with three short peach lines and a tiny pastel yellow calculator beside it; CENTER a folded white paper airplane with a pale blue edge; RIGHT a small open picture book with cocoa-brown cover and blank pastel pages. No text, no characters.
```

---

## 5. 표정 변형 (선택)

친구 소개 창과 말하는 중 표시에 씁니다. 친구마다 1장씩, 초상화와 같은 크기로 3열.

| 파일 | 내용 |
|---|---|
| `table-v2/faces-{id}.png` | 기쁨 · 생각 중(눈 위로, 입 다묾) · 말하는 중(입 크게) |

```
[공통 스타일] The same {NAME} mascot as the attached portrait, three copies in a row on a 1536x640 canvas, identical body and size, only the face changes: (1) delighted, closed happy eyes; (2) thinking, eyes looking up, small closed mouth; (3) talking, mouth open wider. No text.
```

---

## 받으면 제가 할 일

- 초상화 3장: 바로 `static/assets/pastel/characters/`에 넣고 `hasArt: true`로 바꾸면 캡슐 대체 그림이 사라집니다.
- 착석 시트: 잘라서 `assembled-manifest.json`에 등록하고, 자리마다 앉은 친구의 그림을 고르게 장면을 바꿉니다.
- 빈 의자·소품·표정: 필요한 위치에 배치합니다.
