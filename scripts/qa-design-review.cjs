async(page)=>{
 const checks=[],errors=[];const check=(ok,label)=>{if(!ok)throw Error(label);checks.push(label)};
 for(const width of [1536,1366,768,390,320]){
  for(const route of ['scene-lab','brainstorm']){
   const c=await page.context().browser().newContext({viewport:{width,height:width>800?1000:844},reducedMotion:'reduce'}),p=await c.newPage();
   p.on('pageerror',e=>errors.push(e.message));await p.goto(`http://127.0.0.1:8899/#${route}`);
   await p.locator('.assembled-scene').waitFor();await p.locator('.assembled-scene img').evaluateAll(xs=>Promise.all(xs.map(x=>x.decode())));await p.evaluate(()=>document.fonts.ready);
   check(await p.locator('.scene-node').count()===24,`${route} ${width}: all scene layers retained`);
   check(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`${route} ${width}: no horizontal overflow`);
   if(width<=390){
    for(const id of ['mint','purple','pink','user']){
     await p.locator(`.node-bubble-${id} button`).click();
     check(await p.locator('.scene-reading-card').getAttribute('data-friend')===id,`${route} ${width}: ${id} readable message`);
    }
    check(await p.locator('.scene-reading-card p').evaluate(e=>parseFloat(getComputedStyle(e).fontSize)>=15),`${route} ${width}: readable 15px text`);
   }
   if(route==='scene-lab'&&width===1536){
    const el=p.locator('.node-mint'),before=await el.getAttribute('style'),box=await el.boundingBox();
    await p.mouse.move(box.x+box.width/2,box.y+box.height/2);await p.mouse.down();await p.mouse.move(box.x+box.width/2+25,box.y+box.height/2+15);await p.mouse.up();
    check(before===await el.getAttribute('style'),'Dragging is disabled by default');
    await p.getByText('배치 미세 조정',{exact:true}).click();await p.getByLabel('장면에서 직접 끌어 옮기기',{exact:true}).check();
    const chair=await p.locator('.node-chair-mint').getAttribute('style');
    await p.mouse.move(box.x+box.width/2,box.y+box.height/2);await p.mouse.down();await p.mouse.move(box.x+box.width/2+25,box.y+box.height/2+15);await p.mouse.up();
    check(before!==await el.getAttribute('style')&&chair!==await p.locator('.node-chair-mint').getAttribute('style'),'Explicit edit moves character and chair together');
    const download=p.waitForEvent('download');await p.getByRole('button',{name:'레이아웃 TS 내보내기',exact:true}).click();check((await download).suggestedFilename()==='scene-layout.export.ts','Layout export available');
    await p.getByRole('button',{name:'기준 배치로 되돌리기',exact:true}).click();check(before===await el.getAttribute('style'),'Reset restores approved coordinates');
    await p.getByLabel('장면에서 직접 끌어 옮기기',{exact:true}).uncheck();await p.getByText('배치 미세 조정',{exact:true}).click();
    for(const id of ['mint','purple','pink','user']){await p.getByLabel('모션 대상',{exact:true}).selectOption(id);for(const mode of ['idle','speaking','listening','reacting']){await p.getByRole('button',{name:`선택 캐릭터 ${mode}`,exact:true}).click();check(await p.locator(`[data-agent=${id}]`).getAttribute('data-mode')===mode,`${id} ${mode} state wired`);check(await p.getByRole('button',{name:`선택 캐릭터 ${mode}`,exact:true}).getAttribute('aria-pressed')==='true',`${id} ${mode} selection visible`);}}
    await p.getByRole('button',{name:'전체 대기',exact:true}).click();await p.getByLabel('모션 대상',{exact:true}).selectOption('mint');
   }
   if(route==='brainstorm'&&width===390){await p.getByRole('button',{name:'전체 대화',exact:false}).click();check(await p.locator('.right-panel').isVisible(),'Mobile full conversation opens');await p.getByRole('button',{name:'오른쪽 패널 접기',exact:true}).click();}
   await p.screenshot({path:`output/playwright/design-final-${route}-${width}.png`,fullPage:true});await c.close();
  }
 }
 check(errors.length===0,'No browser runtime errors');return {checks,errors};
}
