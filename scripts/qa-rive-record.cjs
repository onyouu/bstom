async page => {
  const context = await page.context().browser().newContext({
    viewport: {width:1536,height:1024},
    recordVideo: {dir:'output/playwright',size:{width:1536,height:1024}},
  });
  const recording = await context.newPage();
  const video = recording.video();
  try {
    await recording.goto('http://127.0.0.1:8899/#brainstorm');
    await recording.waitForFunction(() => document.querySelector('.scene-rive-canvas')?.style.visibility === 'visible');
    // Seed only this disposable browser context to record all three demo speakers.
    await recording.evaluate(() => {
      const key = 'bstom.pastel.prototype.v1';
      const state = JSON.parse(localStorage.getItem(key));
      state.sessions.find(s => s.id === state.active).step = 2;
      localStorage.setItem(key, JSON.stringify(state));
    });
    await recording.reload();
    await recording.waitForFunction(() => document.querySelector('.scene-rive-canvas')?.style.visibility === 'visible');
    await recording.getByLabel('내 생각 입력').fill('우리 함께 해운대 책방에도 들러보자.');
    await recording.getByRole('button',{name:'메시지 보내기'}).click();
    await recording.waitForTimeout(2900);
    await recording.getByRole('button',{name:'잠깐 쉬기'}).click();
    await recording.waitForTimeout(700);
    await recording.getByRole('button',{name:'이어 듣기'}).click();
    await recording.waitForTimeout(31000);
  } finally {await context.close();}
  return {video:await video.path()};
}
