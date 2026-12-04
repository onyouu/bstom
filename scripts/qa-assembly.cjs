async(page)=>{
 const context=await page.context().browser().newContext({viewport:{width:1536,height:960},recordVideo:{dir:'output/playwright/assembly-video',size:{width:1536,height:960}}});
 const p=await context.newPage(),checks=[],errors=[];p.on('pageerror',e=>errors.push(e.message));
 const check=(ok,name)=>{if(!ok)throw Error(name);checks.push(name)};
 await p.goto('http://127.0.0.1:8899/#scene-lab');
 await p.locator('.assembled-scene img').evaluateAll(xs=>Promise.all(xs.map(x=>x.decode())));
 check(await p.locator('.scene-node').count()===24,'24 independent layers');
 check(await p.locator('.whole-agent').count()===4,'4 intact seated sprites');
 check(await p.locator('.assembled-caption').count()===4,'4 captions');
 await p.locator('.assembled-scene').screenshot({path:'output/playwright/assembly-scene.png'});
 await p.getByLabel('기준 이미지 겹침',{exact:true}).fill('1');
 await p.locator('.reference-overlay img').evaluate(i=>i.decode());
 await p.locator('.assembled-scene').screenshot({path:'output/playwright/assembly-reference.png'});
 await p.getByLabel('기준 이미지 겹침',{exact:true}).fill('0.5');
 check(await p.locator('.reference-overlay').evaluate(e=>getComputedStyle(e).opacity)==='0.5','Reference opacity');
 await p.locator('.assembled-scene').screenshot({path:'output/playwright/assembly-overlay.png'});
 await p.getByLabel('기준 이미지 겹침',{exact:true}).fill('0');
 await p.getByLabel('자산 경계 표시',{exact:true}).check();await p.getByLabel('앵커 표시',{exact:true}).check();
 check(await p.locator('.anchor-overlay circle').count()===16,'16 named anchors');
 await p.locator('.assembled-scene').screenshot({path:'output/playwright/assembly-anchors.png'});
 const pos=()=>p.locator('[data-node=bubble-mint]').evaluate(e=>parseFloat(e.style.left));const before=await pos();
 await p.getByText('배치 미세 조정',{exact:true}).click();
 await p.getByLabel('요소 x',{exact:true}).fill('432');check((await pos())>before,'Speech anchor follows character movement');
 await p.getByLabel('요소 scale',{exact:true}).fill('1.1');await p.getByLabel('요소 z',{exact:true}).fill('43');
 check(await p.locator('[data-node=mint]').getAttribute('data-layer')==='43','Layer tuning');
 const download=p.waitForEvent('download');await p.getByRole('button',{name:'레이아웃 TS 내보내기',exact:true}).click();await (await download).saveAs('output/playwright/assembly-export.ts');
 check((await p.getByLabel('내보낸 좌표').inputValue()).includes('"scale": 1.1'),'Export uses current layout');
 await p.getByRole('button',{name:'기준 배치로 되돌리기',exact:true}).click();await p.getByLabel('자산 경계 표시',{exact:true}).uncheck();await p.getByLabel('앵커 표시',{exact:true}).uncheck();
 await p.getByText('배치 미세 조정',{exact:true}).click();
 for(const [name,id] of [['민트','mint'],['보라','purple'],['핑크','pink'],['사용자','user']]){await p.getByLabel('모션 대상',{exact:true}).selectOption(id);await p.getByRole('button',{name:'선택 캐릭터 speaking',exact:true}).click();check(await p.locator(`[data-agent=${id}]`).getAttribute('data-mode')==='speaking',name+' speaking');}
 await p.getByLabel('모션 대상',{exact:true}).selectOption('pink');await p.getByRole('button',{name:'선택 캐릭터 reacting',exact:true}).click();check(await p.locator('[data-agent=pink]').getAttribute('data-mode')==='reacting','Reacting');
 await p.getByRole('button',{name:'일시정지',exact:true}).click();check(await p.locator('.whole-agent').evaluateAll(es=>es.every(e=>e.getAnimations().every(a=>a.playState==='paused'))),'Pause stops every agent');
 await p.getByRole('button',{name:'12초 다시 재생',exact:true}).click();await p.waitForFunction(()=>Number(document.querySelector('[data-testid=sequence-clock]').getAttribute('data-elapsed'))>=12000,{},{timeout:16000});
 check(await p.locator('[data-agent=mint]').getAttribute('data-mode')==='idle','Sequence returns to rest');
 await p.emulateMedia({reducedMotion:'reduce'});await p.getByLabel('모션 대상',{exact:true}).selectOption('mint');await p.getByRole('button',{name:'선택 캐릭터 speaking',exact:true}).click();
 await p.waitForFunction(()=>[...document.querySelectorAll('.whole-agent')].every(e=>e.getAnimations().length===0));
 check(await p.locator('.whole-agent').evaluateAll(es=>es.every(e=>e.getAnimations().length===0)),'Reduced motion removes transforms');
 await p.emulateMedia({reducedMotion:'no-preference'});
 await p.goto('http://127.0.0.1:8899/#brainstorm');await p.getByRole('button',{name:'대화 일시정지',exact:true}).click();
 for(const width of [1536,1366,768,390,320]){
  await p.setViewportSize({width,height:960});
  if(width<=1100&&await p.getByRole('button',{name:'오른쪽 패널 접기',exact:true}).isVisible())await p.getByRole('button',{name:'오른쪽 패널 접기',exact:true}).click();
  await p.locator('.assembled-scene img').evaluateAll(xs=>Promise.all(xs.map(x=>x.decode())));
  check(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'No page overflow '+width);
  const box=await p.locator('.assembled-scene').boundingBox();check(Math.abs(box.width/box.height-900/640)<.01,'Scene aspect preserved '+width);
  await p.screenshot({path:`output/playwright/assembly-${width}.png`,fullPage:true});
 }
 check(errors.length===0,'No runtime errors');
 console.log(JSON.stringify({checks,errors}));
 await context.close();return {checks,errors,video:await p.video().path()};
}
