async(page)=>{
 await page.setViewportSize({width:1536,height:960});
 await page.goto('http://127.0.0.1:8899/#scene-lab');
 await page.reload();await page.locator('.assembled-scene').waitFor();
 await page.locator('.assembled-scene img').evaluateAll(images=>Promise.all(images.map(i=>i.decode())));
 await page.locator('.assembled-scene').screenshot({path:'output/playwright/assembly-initial.png'});
 console.log(await page.title());
}

