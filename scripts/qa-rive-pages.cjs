async page => {
  const browser = page.context().browser();
  const routes = {
    topic: '오늘은 어떤 생각을 나눠 볼까요?',
    agents: '다른 생각이 만나면 더 재미있으니까.',
    themes: '어떤 공간에서 이야기할까요?',
    ideas: '아이디어 보관함',
    history: '우리의 브레인스토밍 기록',
    profile: '나의 작은 공간',
  };
  const results = [];
  for (const width of [1536, 768, 390, 320]) {
    const context = await browser.newContext({ viewport: {width, height: width <= 390 ? 844 : 1024} });
    const current = await context.newPage();
    const errors = [];
    current.on('pageerror', error => errors.push(error.message));
    try {
      for (const [route, heading] of Object.entries(routes)) {
        await current.goto(`http://127.0.0.1:8899/#${route}`);
        await current.getByRole('heading',{name:heading,exact:true}).waitFor();
        const overflow = await current.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
        if (overflow) throw Error(`${width}px ${route} overflow`);
        await current.screenshot({path:`output/playwright/rive-${width}-${route}.png`,fullPage:true});
      }
      if (errors.length) throw Error(errors.join('\n'));
      results.push(`${width}px six pages rendered without overflow or page errors`);
    } finally {await context.close();}
  }
  return results;
}
