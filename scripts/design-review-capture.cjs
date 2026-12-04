async(page)=>{
 const results=[];
 for(const [route,width,height] of [['scene-lab',1440,1000],['scene-lab',390,844],['brainstorm',1536,1024],['brainstorm',390,844]]){
  const c=await page.context().browser().newContext({viewport:{width,height},reducedMotion:'reduce'}),p=await c.newPage();
  await p.goto(`http://127.0.0.1:8899/#${route}`);await p.locator('.assembled-scene').waitFor();
  await p.locator('.assembled-scene img').evaluateAll(xs=>Promise.all(xs.map(x=>x.decode())));await p.evaluate(()=>document.fonts.ready);
  const path=`output/playwright/design-review-${route}-${width}.png`;await p.screenshot({path,fullPage:true});
  results.push({route,width,path,title:await p.title(),overflow:await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth)});await c.close();
 }return results;
}
