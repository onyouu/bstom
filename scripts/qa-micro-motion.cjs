async(page)=>{
 const c=await page.context().browser().newContext({viewport:{width:1536,height:960}});
 const p=await c.newPage(),errors=[],results=[],checks=[];
 p.on('pageerror',e=>errors.push(e.message));
 const check=(ok,label)=>{if(!ok)throw Error(label);checks.push(label)};
 await p.goto('http://127.0.0.1:8899/#scene-lab');
 await p.locator('.whole-agent').first().waitFor();
 await p.locator('.assembled-scene img').evaluateAll(xs=>Promise.all(xs.map(x=>x.decode())));
 await p.evaluate(()=>document.fonts.ready);
 const geometry=()=>p.locator('.scene-node').evaluateAll(xs=>xs.map(x=>({id:x.dataset.node,style:x.getAttribute('style')})));
 const before=await geometry();
 const sample=async(id,mode)=>p.locator(`[data-agent=${id}]`).evaluate((el,mode)=>{
  const animation=el.getAnimations()[0];if(!animation)throw Error('Missing animation '+mode);
  animation.pause();const timing=animation.effect.getTiming();
  const sceneScale=el.closest('.assembled-scene').getBoundingClientRect().width/900;
  const box=el.parentElement.getBoundingClientRect(),style=getComputedStyle(el);
  const origin=style.transformOrigin.split(' ').map(Number.parseFloat);
  const contacts=[el.dataset.seat,el.dataset.contact].map(s=>s.split(',').map(Number));
  const metrics=()=>{
   const matrix=new DOMMatrix(getComputedStyle(el).transform);let max=0;
   for(const [u,v] of contacts){
    const x=u*box.width-origin[0],y=v*box.height-origin[1];
    const q=matrix.transformPoint({x,y});max=Math.max(max,Math.hypot(q.x-x,q.y-y)/sceneScale);
   }
   return {drift:max,matrix:Array.from(matrix.toFloat64Array())};
  };
  let max=0,peak=0;const duration=Number(timing.duration),delay=Number(timing.delay);
  // Sample the browser's interpolated transform, including rotation compensation.
  for(let i=0;i<=80;i++){
   animation.currentTime=delay+duration*i/80;
   const value=metrics().drift;if(value>max){max=value;peak=i;}
  }
  animation.currentTime=delay+duration;const end=metrics().drift;
  const imageCount=el.querySelectorAll('img').length;
  animation.currentTime=delay+duration*peak/80;
  return {max,end,imageCount,budget:Number(el.dataset.contactBudget),samples:81};
 },mode);
 for(const width of [1536,390]){
  await p.setViewportSize({width,height:960});
  for(const id of ['mint','purple','pink','user']){
   await p.getByLabel('모션 대상',{exact:true}).selectOption(id);
   for(const mode of ['idle','speaking','listening','reacting']){
    // Establish rest with motion disabled before measuring the complete next pulse.
    await p.emulateMedia({reducedMotion:'reduce'});
    await p.getByRole('button',{name:'선택 캐릭터 idle',exact:true}).click();
    await p.emulateMedia({reducedMotion:'no-preference'});
    await p.getByRole('button',{name:`선택 캐릭터 ${mode}`,exact:true}).click();
    if(mode==='idle')await p.waitForFunction(id=>{
     const a=document.querySelector(`[data-agent=${id}]`).getAnimations()[0];
     return a?.effect.getTiming().iterations===Infinity;
    },id);
    const value=await sample(id,mode);results.push({width,id,mode,...value});
    check(value.imageCount===1,`${width} ${id} ${mode}: intact image`);
    check(value.max<=value.budget,`${width} ${id} ${mode}: contact drift <= ${value.budget}`);
    check(value.end<.001,`${width} ${id} ${mode}: returns to rest`);
    if(width===1536&&['speaking','reacting'].includes(mode))await p.locator('.assembled-scene').screenshot({path:`output/playwright/micro-motion-${id}-${mode}.png`,animations:'allow'});
   }
  }
 }
 await p.setViewportSize({width:1536,height:960});
 await p.getByLabel('모션 대상',{exact:true}).selectOption('pink');
 await p.getByRole('button',{name:'선택 캐릭터 speaking',exact:true}).click();
 await p.getByRole('button',{name:'일시정지',exact:true}).click();
 check(await p.locator('.whole-agent').evaluateAll(es=>es.every(e=>e.getAnimations().every(a=>a.playState==='paused'))),'Pause stops all sprites');
 // Interrupt a peak pose: the new pulse must begin at the current displayed transform.
 await p.locator('[data-agent=pink]').evaluate(e=>{const a=e.getAnimations()[0];a.currentTime=400;});
 const interrupted=await p.locator('[data-agent=pink]').evaluate(e=>Array.from(new DOMMatrix(getComputedStyle(e).transform).toFloat64Array()));
 await p.getByRole('button',{name:'선택 캐릭터 listening',exact:true}).click();
 const first=await p.locator('[data-agent=pink]').evaluate(e=>{const a=e.getAnimations()[0];a.pause();a.currentTime=0;return Array.from(new DOMMatrix(getComputedStyle(e).transform).toFloat64Array());});
 check(first.every((v,i)=>Math.abs(v-interrupted[i])<.002),'Interrupted motion continues without a pose jump');
 await p.emulateMedia({reducedMotion:'reduce'});
 await p.waitForFunction(()=>[...document.querySelectorAll('.whole-agent')].every(e=>e.getAnimations().length===0));
 check(await p.locator('.whole-agent').evaluateAll(es=>es.every(e=>e.getAnimations().length===0)),'Reduced motion removes animations');
 check(JSON.stringify(before)===JSON.stringify(await geometry()),'All static layout positions, dimensions and z-order unchanged');
 await p.getByRole('button',{name:'전체 대기',exact:true}).click();
 await p.locator('.assembled-scene').screenshot({path:'output/playwright/micro-motion-static.png'});
 await p.emulateMedia({reducedMotion:'no-preference'});
 await p.getByRole('button',{name:'전체 대기',exact:true}).click();
 await p.waitForFunction(()=>[...document.querySelectorAll('.whole-agent')].every(e=>e.getAnimations()[0]?.effect.getTiming().iterations===Infinity));
 const idle=await p.locator('.whole-agent').evaluateAll(es=>es.map(e=>({id:e.dataset.agent,...e.getAnimations()[0].effect.getTiming()})));
 check(new Set(idle.map(t=>t.duration)).size===4&&new Set(idle.map(t=>t.delay)).size===4,'Idle cycles have independent periods and offsets');
 check(errors.length===0,'No runtime errors');
 await c.close();return {checks,results,idle,errors,maxContactDrift:Math.max(...results.map(r=>r.max))};
}
