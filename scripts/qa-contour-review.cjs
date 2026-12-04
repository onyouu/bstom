async(page)=>{
 const c=await page.context().browser().newContext({viewport:{width:1536,height:1000},reducedMotion:'reduce'}),p=await c.newPage(),errors=[];
 p.on('pageerror',e=>errors.push(e.message));await p.goto('http://127.0.0.1:8899/#scene-lab');await p.locator('.assembled-scene').waitFor();
 await p.locator('.assembled-scene img').evaluateAll(xs=>Promise.all(xs.map(x=>x.decode())));await p.evaluate(()=>document.fonts.ready);
 await p.locator('.assembled-scene').screenshot({path:'output/playwright/contour-scene-after.png'});
 await p.locator('.node-mint').screenshot({path:'output/playwright/contour-mint-after.png',scale:'css'});
 await p.screenshot({path:'output/playwright/contour-desktop-after.png',fullPage:true});
 await p.setViewportSize({width:390,height:844});await p.goto('http://127.0.0.1:8899/#brainstorm');await p.locator('.assembled-scene').waitFor();
 await p.locator('.assembled-scene img').evaluateAll(xs=>Promise.all(xs.map(x=>x.decode())));await p.screenshot({path:'output/playwright/contour-mobile-after.png',fullPage:true});
 const overflow=await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth);
 await c.close();return {errors,overflow};
}
