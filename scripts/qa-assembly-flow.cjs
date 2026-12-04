async (page) => {
  const context = await page.context().browser().newContext({ viewport: { width: 1536, height: 1024 } });
  page = await context.newPage();
  await page.goto('http://127.0.0.1:8899/');
  const key = "bstom.pastel.prototype.v1";
  const previous = await page.evaluate((k) => localStorage.getItem(k), key);
  const failures = [],
    results = [],
    requests = [];
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("request", (r) => {
    if (r.url().includes("/api/") || r.url().startsWith("ws:"))
      requests.push(r.url());
  });
  const check = (ok, name) => {
    if (!ok) throw new Error(name);
    results.push(name);
  };
  const shot = async (name) => {
    await page.screenshot({
      path: `output/playwright/assembly-flow-${name}.png`,
      fullPage: true,
    });
  };
  try {
    await page.setViewportSize({ width: 1536, height: 1024 });
    await page.goto("http://127.0.0.1:8899/");
    await page
      .getByRole("heading", {
        name: "부산에서 보내는 느긋한 주말",
        exact: true,
      })
      .waitFor();
    await page.evaluate(() => document.fonts.ready);
    if (
      await page.getByRole("button", { name: "대화 일시정지", exact: true }).count()
    )
      await page
        .getByRole("button", { name: "대화 일시정지", exact: true })
        .click();
    await shot("desktop-main");
    const before = await page.locator(".main-content").boundingBox();
    await page
      .getByRole("button", { name: "오른쪽 패널 접기", exact: true })
      .click();
    await page.waitForTimeout(320);
    const after = await page.locator(".main-content").boundingBox();
    check(
      after.width > before.width + 200,
      "Panel collapses and expands the center grid",
    );
    await shot("desktop-panel-closed");
    await page
      .getByRole("button", { name: "오른쪽 패널 펼치기", exact: true })
      .click();
    await page.getByRole("tab", { name: "Notes", exact: true }).click();
    await page
      .getByLabel("이 테이블의 메모", { exact: true })
      .fill("QA 메모: 창가에서 바다 바라보기");
    await shot("desktop-notes");
    await page.reload();
    await page.getByRole("tab", { name: "Notes", exact: true }).click();
    check(
      (await page
        .getByLabel("이 테이블의 메모", { exact: true })
        .inputValue()) === "QA 메모: 창가에서 바다 바라보기",
      "Notes survive reload",
    );
    await page
      .getByLabel("내 생각 입력", { exact: true })
      .fill("QA: 일정에 한 시간쯤 여유를 남기자.");
    await page
      .getByRole("button", { name: "메시지 보내기", exact: true })
      .click();
    await page.getByRole("tab", { name: "Flow", exact: true }).click();
    check(
      (await page
        .locator(".flow-message").getByText("QA: 일정에 한 시간쯤 여유를 남기자.", { exact: true })
        .count()) === 1,
      "User message appears in Flow",
    );
    await page
      .getByRole("button", { name: "이 생각 저장", exact: true })
      .last()
      .click();
    await page.getByRole("tab", { name: "Ideas", exact: true }).click();
    check(
      (await page.locator(".panel-idea").count()) >= 2,
      "Saving a message adds a session idea",
    );
    await shot("desktop-ideas-panel");
    await page
      .getByRole("link", { name: "아이디어 보관함", exact: true })
      .click();
    await page
      .getByRole("heading", { name: "아이디어 보관함", exact: true })
      .waitFor();
    await shot("desktop-vault");
    await page
      .getByRole("button", { name: "아이디어 작성", exact: true })
      .click();
    await page
      .getByLabel("제목", { exact: true })
      .fill("QA 직접 만든 아이디어");
    await page
      .getByLabel("아이디어", { exact: true })
      .fill("로컬 저장과 상세 보기를 확인해요.");
    await page
      .getByLabel("태그 · 쉼표로 구분", { exact: true })
      .fill("검증, 데모");
    await page
      .getByRole("button", { name: "아이디어 저장", exact: true })
      .click();
    await page
      .getByRole("button", { name: "생각 들여다보기", exact: true })
      .first()
      .click();
    check(
      (await page
        .getByRole("dialog")
        .getByText("로컬 저장과 상세 보기를 확인해요.", { exact: true })
        .count()) === 1,
      "Idea creation and detail modal work",
    );
    await page.getByRole("button", { name: "닫기", exact: true }).click();
    await page
      .getByRole("button", { name: "QA 직접 만든 아이디어 삭제", exact: true })
      .click();
    check(
      (await page
        .getByRole("heading", { name: "QA 직접 만든 아이디어", exact: true })
        .count()) === 0,
      "Idea deletion works",
    );
    await page
      .getByRole("button", { name: "새 프로젝트", exact: true })
      .click();
    await page
      .getByLabel("프로젝트 이름", { exact: true })
      .fill("QA 작은 실험");
    await page
      .getByRole("button", { name: "프로젝트 만들기", exact: true })
      .click();
    check(
      (await page
        .getByRole("button", { name: "QA 작은 실험", exact: true })
        .count()) === 1,
      "Project creation works",
    );
    await page
      .getByRole("link", { name: "새 브레인스토밍", exact: true })
      .click();
    await shot("desktop-topic");
    await page
      .getByRole("button", {
        name: "학교에서 실천하는 작은 환경 프로젝트",
        exact: false,
      })
      .click();
    await page
      .getByRole("button", { name: "함께할 친구 고르기", exact: true })
      .click();
    await shot("desktop-agents");
    await page.getByRole("button", { name: /핑크 마음을 읽는 공감가/ }).click();
    await page
      .getByRole("button", { name: "선택 완료 · 공간 고르기", exact: true })
      .click();
    await page.getByRole("button", { name: /숲 싱그러운 영감/ }).click();
    await shot("desktop-themes");
    await page
      .getByRole("button", { name: "브레인스토밍 시작", exact: true })
      .click();
    await page
      .getByRole("heading", {
        name: "학교에서 실천하는 작은 환경 프로젝트",
        exact: true,
      })
      .waitFor();
    check(
      (await page.locator(".node-bubble-pink").count()) === 0 && (await page.locator(".whole-agent[data-agent=pink]").count()) === 0 && (await page.locator(".assembled-scene").count()) === 1,
      "Selected agents use intact artwork and excluded friend is absent",
    );
    check(
      (await page
        .getByRole("link", { name: "숲 선택 · 기본 공간 표시", exact: true })
        .count()) === 1,
      "Theme choice is stored with an honest default-scene label",
    );
    await page.reload();
    check(
      (await page
        .getByRole("heading", {
          name: "학교에서 실천하는 작은 환경 프로젝트",
          exact: true,
        })
        .count()) === 1,
      "New session survives reload",
    );
    await page.getByRole("link", { name: "기록", exact: true }).click();
    await shot("desktop-history");
    await page
      .getByRole("button", { name: /부산에서 보내는 느긋한 주말 여행의 발견/ })
      .click();
    await page
      .getByRole("heading", {
        name: "부산에서 보내는 느긋한 주말",
        exact: true,
      })
      .waitFor();
    results.push("History restores a previous session");
    await page.getByRole("link", { name: "프로필", exact: true }).click();
    await page
      .getByLabel("이름 또는 별명", { exact: true })
      .fill("생각하는 나");
    await page.getByRole("button", { name: "변경 저장", exact: true }).click();
    await page.getByLabel("화면 전환 움직임 줄이기", { exact: true }).check();
    await page.reload();
    check(
      (await page
        .getByLabel("이름 또는 별명", { exact: true })
        .inputValue()) === "생각하는 나",
      "Profile survives reload",
    );
    check(
      await page
        .getByLabel("화면 전환 움직임 줄이기", { exact: true })
        .isChecked(),
      "Reduced motion preference survives reload",
    );
    await shot("desktop-profile");
    check(errors.length === 0, "No JavaScript runtime errors");
    check(requests.length === 0, "No AI, API, or websocket requests");
    return { results, errors, requests };
  } finally {
    await page.evaluate(
      ({ key, previous }) => {
        if (previous === null) localStorage.removeItem(key);
        else localStorage.setItem(key, previous);
      },
      { key, previous },
    );
    await context.close();
  }
}



