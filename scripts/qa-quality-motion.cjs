async(page)=>{
 const browser=page.context().browser();
 const context=await browser.newContext({viewport:{width:1366,height:960},recordVideo:{dir:'output/playwright/quality-video',size:{width:1366,height:960}}});
 const p=await context.newPage(),checks=[],errors=[];
 p.on('pageerror',e=>errors.push(e.message));
 const check=(ok,name)=>{if(!ok)throw new Error(name);checks.push(name)};
 await p.goto('http://127.0.0.1:8899/#brainstorm');
 await p.evaluate(()=>{const k='bstom.pastel.prototype.v1',s=JSON.parse(localStorage.getItem(k));s.sessions[0].step=0;localStorage.setItem(k,JSON.stringify(s));});
 await p.reload();
 check(await p.locator('.current-speech').count()===0,'Reload never replays historical speech');
 await p.getByLabel('내 생각 입력',{exact:true}).fill('좋아! 한 시간쯤은 여유롭게 비워 두자.');
 await p.getByLabel('내 생각 입력',{exact:true}).press('Enter');
 await p.locator('.whole-agent[data-agent=user][data-mode=speaking]').waitFor();
 check(await p.locator('.current-speech').count()===1,'Sending with Enter starts one user performance');
 await p.getByRole('button',{name:'대화 일시정지',exact:true}).click();
 const t1=await p.locator('.whole-agent[data-agent=user]').evaluate(e=>e.getAnimations().map(a=>a.currentTime));
 await p.waitForTimeout(600);
 const t2=await p.locator('.whole-agent[data-agent=user]').evaluate(e=>e.getAnimations().map(a=>a.currentTime));
 check(JSON.stringify(t1)===JSON.stringify(t2),'Pause freezes the actual animation clock');
 await p.getByRole('button',{name:'대화 이어가기',exact:true}).click();
 await p.locator('.current-speech').waitFor({state:'detached',timeout:10000});
 check(await p.locator('.whole-agent[data-agent=user]').getAttribute('data-mode')==='idle','User returns to rest');
 for(const id of ['mint','purple','pink']){
   await p.locator(`.whole-agent[data-agent=${id}][data-mode=speaking]`).waitFor({timeout:15000});
   check(await p.locator('.current-speech').count()===1,`${id}: only current speaker bubble`);
   check(await p.locator('.whole-agent[data-mode=speaking]').count()===1,`${id}: independent speaker state`);
   await p.waitForTimeout(1100);
   await p.screenshot({path:`output/playwright/quality-speaking-${id}.png`,fullPage:true});
   const transforms=await p.locator('.whole-agent').evaluateAll(es=>es.map(e=>({id:e.dataset.agent,mode:e.dataset.mode,transform:getComputedStyle(e).transform,iterations:e.getAnimations().map(a=>a.effect.getTiming().iterations)})));
   check(transforms.every(t=>t.iterations.every(n=>n===1)),`${id}: no infinite character loops`);
 }
 await p.locator('.current-speech').waitFor({state:'detached',timeout:10000});
 await p.emulateMedia({reducedMotion:'reduce'});
 await p.getByLabel('내 생각 입력',{exact:true}).fill('움직임을 줄여도 대화는 계속할 수 있어.');
 await p.getByRole('button',{name:'메시지 보내기',exact:true}).click();
 await p.waitForTimeout(300);
 check(await p.locator('.whole-agent').evaluateAll(es=>es.every(e=>e.getAnimations().length===0)),'System reduced-motion removes character animations');
 check(await p.locator('.current-speech').count()===1,'Reduced-motion retains conversation feedback');
 // Exercise the visibility event lifecycle without touching a user's browser tabs.
 await p.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});document.dispatchEvent(new Event('visibilitychange'));});
 await p.waitForTimeout(50);
 check(await p.locator('.current-speech').count()===0,'Hidden-document lifecycle clears performance');
 await p.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>false});document.dispatchEvent(new Event('visibilitychange'));});
 await p.waitForTimeout(100);
 check(await p.locator('.current-speech').count()===0,'Returning to document does not replay stale speech');
 check(errors.length===0,'No runtime errors through performance transitions');
 const video=p.video();await context.close();await video.saveAs('output/playwright/quality-conversation.webm');
 return {checks,errors};
}
