async page => {
  const context = await page.context().browser().newContext({ viewport: { width: 1536, height: 1024 } });
  try {
    const capture = await context.newPage();
    await capture.goto('http://127.0.0.1:8900/#brainstorm');
    await capture.getByRole('heading', {name:'부산에서 보내는 느긋한 주말',exact:true}).waitFor();
    await capture.evaluate(() => document.fonts.ready);
    await capture.locator('img').evaluateAll(images => Promise.all(images.map(image => image.decode())));
    await capture.screenshot({path:'output/playwright/desktop-main.png',fullPage:true});
    return {title:await capture.title(),screenshot:'output/playwright/desktop-main.png'};
  } finally { await context.close(); }
}
