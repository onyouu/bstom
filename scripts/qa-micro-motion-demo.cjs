async(page)=>{
 const c=await page.context().browser().newContext({viewport:{width:1200,height:850},recordVideo:{dir:'output/playwright/micro-motion-video',size:{width:1200,height:850}}});
 const p=await c.newPage(),checks=[];
 const check=(ok,label)=>{if(!ok)throw Error(label);checks.push(label)};
 await p.goto('http://127.0.0.1:8899/#scene-lab');
 await p.locator('.assembled-scene img').evaluateAll(xs=>Promise.all(xs.map(x=>x.decode())));
 // Recording layout only: keep the actual scene and state controls together in view.
 await p.addStyleTag({url:'/static/prototype/motion-recording.css'});
 for(const id of ['mint','purple','pink','user']){
  await p.getByLabel('모션 대상',{exact:true}).selectOption(id);
  for(const [mode,wait] of [['idle',1000],['speaking',1000],['listening',1200],['reacting',950]]){
   await p.getByRole('button',{name:`선택 캐릭터 ${mode}`,exact:true}).click();
   await p.waitForTimeout(wait);
  }
 }
 await p.getByLabel('모션 대상',{exact:true}).selectOption('user');
 await p.getByRole('button',{name:'선택 캐릭터 speaking',exact:true}).click();
 await p.locator('.assembled-caption').evaluateAll(es=>es.flatMap(e=>e.getAnimations()).forEach(a=>a.finish()));
 await p.locator('[data-agent=user]').evaluate(e=>{const a=e.getAnimations()[0];a.pause();a.currentTime=426;});
 await p.locator('.assembled-scene').screenshot({path:'output/playwright/micro-motion-user-peak.png',animations:'allow'});
 await p.getByRole('button',{name:'선택 캐릭터 idle',exact:true}).click();
 await p.waitForTimeout(500);
 await p.screenshot({path:'output/playwright/micro-motion-lab.png'});
 await c.close();const video=await p.video().path();

 const appContext=await page.context().browser().newContext({viewport:{width:1536,height:960}}),app=await appContext.newPage();
 await app.goto('http://127.0.0.1:8899/#brainstorm');
 await app.locator('[data-agent=mint][data-mode=speaking]').waitFor({timeout:12000});
 check(await app.locator('[data-agent=user]').getAttribute('data-mode')==='listening','User listens to a new AI message');
 await app.locator('[data-agent=user][data-mode=reacting]').waitFor({timeout:4500});
 checks.push('User gives one delayed reaction during an AI message');
 await app.getByRole('textbox',{name:'내 생각 입력',exact:true}).fill('의자에 편안히 앉아서 함께 생각해 보자.');
 await app.getByRole('button',{name:'메시지 보내기',exact:true}).click();
 check(await app.locator('[data-agent=user]').getAttribute('data-mode')==='speaking','User input starts the user speaking state');
 check(await app.locator('[data-agent=mint]').getAttribute('data-mode')==='listening','AI listens to the user');
 const record=await app.evaluate(()=>localStorage.getItem('bstom.pastel.prototype.v1'));
 await app.reload();
 await app.locator('.whole-agent').first().waitFor();
 check(await app.locator('.whole-agent[data-mode=idle]').count()===4,'Reload restores idle instead of replaying saved speech');
 check(await app.evaluate(()=>localStorage.getItem('bstom.pastel.prototype.v1'))===record,'Reload preserves conversation records');
 await appContext.close();return {video,checks};
}
