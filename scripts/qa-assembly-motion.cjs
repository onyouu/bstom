async(page)=>{
 const c=await page.context().browser().newContext({viewport:{width:1280,height:900},recordVideo:{dir:'output/playwright/assembly-motion',size:{width:1280,height:900}}});
 const p=await c.newPage();await p.goto('http://127.0.0.1:8899/#scene-lab');
 await p.locator('.assembled-scene img').evaluateAll(xs=>Promise.all(xs.map(x=>x.decode())));
 for(const [name,time] of [['사용자',400],['민트',400],['보라',400],['핑크',400]]){
  await p.getByRole('button',{name:name+' 발언',exact:true}).click();await p.waitForTimeout(time);
  await p.locator('.assembled-scene').screenshot({path:`output/playwright/assembly-motion-${name}.png`,animations:'allow'});
 }
 await p.getByRole('button',{name:'12초 다시 재생',exact:true}).click();
 await p.waitForFunction(()=>Number(document.querySelector('[data-testid=sequence-clock]').getAttribute('data-elapsed'))>=12000,{},{timeout:16000});
 await c.close();return {video:await p.video().path()};
}
