async page => {
  const context=await page.context().browser().newContext({viewport:{width:1536,height:1024}});
  const current=await context.newPage();
  try {
    await current.goto('http://127.0.0.1:8899/#brainstorm');
    await current.waitForFunction(()=>document.querySelector('.scene-rive-canvas')?.style.visibility==='visible');
    await current.locator('.scene-rive-canvas').screenshot({path:'output/playwright/rive-all-agents.png'});
    await current.evaluate(()=>{
      const key='bstom.pastel.prototype.v1';
      const store=JSON.parse(localStorage.getItem(key));
      store.sessions.find(s=>s.id===store.active).agents=['mint','pink'];
      localStorage.setItem(key,JSON.stringify(store));
    });
    await current.reload();
    await current.waitForFunction(()=>document.querySelector('.scene-rive-canvas')?.style.visibility==='visible');
    await current.locator('.scene-rive-canvas').screenshot({path:'output/playwright/rive-selected-agents.png'});
    if(await current.locator('.bubble-purple').count())throw Error('Unselected purple speech bubble remains');
    await current.emulateMedia({reducedMotion:'reduce'});
    await current.waitForFunction(()=>!!document.querySelector('.scene-still') && !document.querySelector('.scene-rive-canvas'));
    await current.screenshot({path:'output/playwright/rive-reduced-motion.png'});
    return 'Agent visibility and reduced-motion static scene passed';
  } finally {await context.close();}
}
