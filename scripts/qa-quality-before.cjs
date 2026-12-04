async (page) => {
  const context = await page.context().browser().newContext();
  const p = await context.newPage();
  for (const width of [1536,1366,768,390,320]) {
    await p.setViewportSize({width,height: width>1000?960:844});
    await p.goto('http://127.0.0.1:8899/#brainstorm');
    await p.evaluate(()=>document.fonts.ready);
    const pause=p.getByRole('button',{name:'잠깐 쉬기',exact:true});
    if(await pause.count()) await pause.click();
    await p.waitForTimeout(600);
    await p.screenshot({path:`output/playwright/quality-before-${width}.png`,fullPage:true});
    if(width===1536) await p.locator('.scene-presentation').screenshot({path:'output/playwright/quality-before-scene.png'});
  }
  await context.close();
}
