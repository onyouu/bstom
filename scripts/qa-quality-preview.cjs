async (page) => {
  const context = await page.context().browser().newContext();
  page = await context.newPage();
  await page.setViewportSize({width:1536,height:960});
  await page.goto('http://127.0.0.1:8899/#brainstorm');
  await page.evaluate(()=>document.fonts.ready);
  if(await page.getByRole('button',{name:'대화 일시정지',exact:true}).count()) await page.getByRole('button',{name:'대화 일시정지',exact:true}).click();
  await page.screenshot({path:'output/playwright/quality-static-desktop.png',fullPage:true});
  await page.locator('.scene-whole').screenshot({path:'output/playwright/quality-static-scene.png'});
  console.log(await page.locator('.scene-whole').boundingBox());
  await context.close();
}
