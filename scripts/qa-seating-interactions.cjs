async(page)=>{
 const c=await page.context().browser().newContext(),p=await c.newPage(),checks=[],errors=[],comparisons=[];
 p.on('pageerror',e=>errors.push(e.message));const check=(ok,name)=>{if(!ok)throw Error(name);checks.push(name)};
 await p.setViewportSize({width:1536,height:864});await p.goto('http://127.0.0.1:8899/#scene-lab');
 for(const scale of ['1.145','1','0.973']){await p.getByLabel('테이블 비율').selectOption(scale);await p.waitForTimeout(200);await p.locator('.scene-seated').screenshot({path:`output/playwright/seating-table-${scale}.png`});comparisons.push(scale);}
 await p.getByLabel('테이블 비율').selectOption('1');
 await p.getByRole('button',{name:'12초 다시 재생'}).click();await p.waitForFunction(()=>Number(document.querySelector('[data-testid="sequence-clock"]').dataset.elapsed)>=2300);
 await p.getByRole('button',{name:'일시정지',exact:true}).click();
 const clock=await p.getByTestId('sequence-clock').getAttribute('data-elapsed');
 const anim=await p.locator('.whole-agent[data-agent=mint]').evaluate(e=>e.getAnimations().map(a=>a.currentTime));await p.waitForTimeout(450);
 check(clock===await p.getByTestId('sequence-clock').getAttribute('data-elapsed'),'Pause preserves sequence elapsed time');
 check(JSON.stringify(anim)===JSON.stringify(await p.locator('.whole-agent[data-agent=mint]').evaluate(e=>e.getAnimations().map(a=>a.currentTime))),'Pause freezes actual animated transform clock');
 await p.getByRole('button',{name:'이어서 재생'}).click();await p.waitForTimeout(150);check(Number(await p.getByTestId('sequence-clock').getAttribute('data-elapsed'))>Number(clock),'Resume continues same timeline');
 for(const [width,height] of [[1536,864],[1366,768],[390,844]]){
  await p.setViewportSize({width,height});
  for(const [id,name] of [['mint','민트'],['purple','보라'],['pink','핑크'],['user','사용자']]){
   await p.getByRole('button',{name:`${name} 발언`,exact:true}).click();await p.waitForTimeout(800);
   check(await p.locator(`.whole-agent[data-agent=${id}]`).getAttribute('data-mode')==='speaking',`${width}: ${id} manual speaking`);
   const collision=await p.evaluate(()=>{
    const b=document.querySelector('.current-speech').getBoundingClientRect();
    return [...document.querySelectorAll('.whole-agent:not([data-agent=user])')].filter(e=>{
     // A clipped source sheet's getBBox includes invisible neighboring poses.
     // Transform the actual displayed viewport instead, including current motion.
     const art=e.firstElementChild,x=Number(art.getAttribute('x')),y=Number(art.getAttribute('y')),w=Number(art.getAttribute('width')),h=Number(art.getAttribute('height'));
     const pts=[[x,y],[x+w,y],[x,y+h],[x+w,y+h]].map(([a,z])=>new DOMPoint(a,z).matrixTransform(e.getScreenCTM()));
     const r={left:Math.min(...pts.map(p=>p.x)),right:Math.max(...pts.map(p=>p.x)),top:Math.min(...pts.map(p=>p.y)),bottom:Math.max(...pts.map(p=>p.y))};
     return b.left<r.right&&b.right>r.left&&b.top<r.bottom&&b.bottom>r.top;
    }).map(e=>e.dataset.agent);
   });check(collision.length===0,`${width}: ${id} bubble clear of all AI silhouettes`);
   check(await p.locator('.speech-connectors path').getAttribute('d')!=='',`${width}: ${id} has anchored tail`);
   await p.screenshot({path:`output/playwright/seating-speaker-${width}-${id}.png`,fullPage:true});
  }
 }
 await p.getByRole('button',{name:'생각 중',exact:true}).click();check(await p.locator('[data-agent=purple]').getAttribute('data-mode')==='thinking','Manual thinking state');
 await p.getByRole('button',{name:'반응 테스트',exact:true}).click();check(await p.locator('[data-agent=pink]').getAttribute('data-mode')==='reacting','Manual reaction state');
 await p.getByRole('button',{name:'전체 대기',exact:true}).click();await p.waitForTimeout(600);check(await p.locator('.whole-agent[data-mode=idle]').count()===4,'All idle after direct test');
 await p.emulateMedia({reducedMotion:'reduce'});await p.getByRole('button',{name:'민트 발언',exact:true}).click();await p.waitForTimeout(100);check(await p.locator('.whole-agent').evaluateAll(es=>es.every(e=>e.getAnimations().length===0)),'Reduced motion retains static original art');await p.emulateMedia({reducedMotion:'no-preference'});
 for(const [width,height] of [[1536,864],[1366,768],[390,844]]){
  await p.setViewportSize({width,height});await p.goto('http://127.0.0.1:8899/#brainstorm');await p.reload();
  const pause=p.getByRole('button',{name:'대화 일시정지',exact:true});if(await pause.count())await pause.click();await p.waitForTimeout(600);
  check(await p.locator('.scene-lab').count()===0,`${width}: development controls absent from product`);
  check(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`${width}: product has no horizontal overflow`);
  await p.screenshot({path:`output/playwright/seating-after-${width}.png`,fullPage:true});
 }
 await p.evaluate(()=>{const k='bstom.pastel.prototype.v1',s=JSON.parse(localStorage.getItem(k));s.sessions[0].step=5;localStorage.setItem(k,JSON.stringify(s))});await p.reload();
 await p.getByLabel('내 생각 입력',{exact:true}).fill('좋아! 한 시간쯤 여유롭게 쉬어 가자.');await p.getByRole('button',{name:'메시지 보내기',exact:true}).click();
 await p.locator('.current-speech[data-speaker=user]').waitFor();check(await p.locator('[data-agent=user]').getAttribute('data-mode')==='speaking','User input drives actual user state');
 await p.locator('.current-speech:not([data-speaker=user])').waitFor({timeout:12000});check(await p.locator('.whole-agent[data-active=true]').count()===1,'Completed demo responds to new user input');
 check(errors.length===0,'No interaction runtime errors');
 await p.setContent('<a>결과</a>');await p.evaluate(data=>{const a=document.querySelector('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));a.download='seating-interactions.json'},{checks,errors,comparisons});const d=p.waitForEvent('download');await p.locator('a').click();await(await d).saveAs('output/playwright/seating-interactions.json');
 await c.close();return{checks:checks.length,errors};
}
