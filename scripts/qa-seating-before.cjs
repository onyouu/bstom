async(page)=>{
 const c=await page.context().browser().newContext(),p=await c.newPage();
 for(const [width,height] of [[1536,864],[1366,768],[390,844]]){
  await p.setViewportSize({width,height});await p.goto('http://127.0.0.1:8899/#brainstorm');await p.reload();
  await p.getByRole('button',{name:'대화 일시정지',exact:true}).click();await p.evaluate(()=>document.fonts.ready);await p.waitForTimeout(500);
  await p.screenshot({path:`output/playwright/seating-before-${width}.png`,fullPage:true});
 }
 const state=await p.locator('.whole-agent').evaluateAll(es=>es.map(e=>({id:e.dataset.agent,mode:e.dataset.mode,transform:getComputedStyle(e).transform})));
 await c.close();return state;
}
