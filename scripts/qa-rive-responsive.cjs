async page => {
  const browser = page.context().browser();
  const results = [];
  for (const width of [1536, 1366, 768, 390, 320]) {
    const context = await browser.newContext({ viewport: { width, height: width <= 390 ? 844 : width === 1366 ? 768 : 1024 } });
    const current = await context.newPage();
    const errors = [];
    current.on('pageerror', error => errors.push(error.message));
    current.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
    try {
      await current.goto('http://127.0.0.1:8899/#brainstorm');
      await current.getByRole('heading', {name: '부산에서 보내는 느긋한 주말', exact: true}).waitFor();
      await current.waitForFunction(() => document.querySelector('.scene-rive-canvas')?.style.visibility === 'visible', null, {timeout: 20000});
      await current.evaluate(() => document.fonts.ready);
      const metrics = await current.evaluate(() => {
        const canvas = document.querySelector('.scene-rive-canvas');
        const stage = document.querySelector('.scene-rive').getBoundingClientRect();
        return {scroll: document.documentElement.scrollWidth, viewport: innerWidth, canvasWidth: canvas.width, canvasHeight: canvas.height, stage: {x:stage.x,y:stage.y,width:stage.width,height:stage.height}};
      });
      if (metrics.scroll > width + 1) throw Error(`${width}: horizontal overflow ${metrics.scroll}`);
      if (!metrics.canvasWidth || !metrics.canvasHeight) throw Error(`${width}: Rive canvas is blank`);
      await current.screenshot({path:`output/playwright/rive-${width}.png`,fullPage:true});
      results.push(`${width}px Rive loaded, no overflow, ${metrics.canvasWidth}x${metrics.canvasHeight} canvas`);
      if (width === 390) {
        await current.getByRole('button',{name:'오른쪽 패널 펼치기'}).click();
        await current.getByRole('tab',{name:'Notes'}).click();
        await current.getByLabel('이 테이블의 메모').fill('모바일 메모 확인');
        await current.getByRole('button',{name:'패널 닫기'}).click();
        await current.getByLabel('내 생각 입력').fill('모바일에서 함께 이야기하기');
        await current.getByRole('button',{name:'메시지 보내기'}).click();
        await current.locator('.scene-current-message').getByText('모바일에서 함께 이야기하기').waitFor();
        await current.screenshot({path:'output/playwright/rive-390-message.png',fullPage:true});
        await current.reload();
        await current.getByRole('button',{name:'오른쪽 패널 펼치기'}).click();
        await current.getByRole('tab',{name:'Notes'}).click();
        if (await current.getByLabel('이 테이블의 메모').inputValue() !== '모바일 메모 확인') throw Error('Mobile note did not persist');
        results.push('390px panel, note, message, reload persistence passed');
      }
      if (errors.length) throw Error(`${width}: ${errors.join('\n')}`);
    } finally { await context.close(); }
  }
  return results;
}
