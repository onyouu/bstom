async(page)=>{
 const browser=page.context().browser(),checks=[],samples=[],errors=[];
 const check=(ok,name)=>{if(!ok)throw Error(name);checks.push(name)};
 for(const [width,height] of [[1536,864],[1366,768],[390,844]]){
  const c=await browser.newContext({viewport:{width,height},recordVideo:{dir:'output/playwright/seating-video',size:{width,height}}}),p=await c.newPage();
  p.on('pageerror',e=>errors.push(e.message));await p.goto('http://127.0.0.1:8899/#scene-lab');
  await p.evaluate(()=>document.fonts.ready);await p.waitForTimeout(800);
  const storage=await p.evaluate(()=>localStorage.getItem('bstom.pastel.prototype.v1'));
  await p.getByRole('button',{name:'12초 다시 재생'}).click();
  for(const target of [500,2100,2360,2850,5350,7350,10600,11600,12000]){
   await p.waitForFunction(t=>Number(document.querySelector('[data-testid="sequence-clock"]').dataset.elapsed)>=t,target,{timeout:16000});
   const sample=await p.evaluate(()=>({time:Number(document.querySelector('[data-testid="sequence-clock"]').dataset.elapsed),states:[...document.querySelectorAll('.whole-agent')].map(e=>({id:e.dataset.agent,mode:e.dataset.mode,transform:getComputedStyle(e).transform,animations:e.getAnimations().map(a=>({time:a.currentTime,iterations:a.effect.getTiming().iterations}))})),bubbles:[...document.querySelectorAll('.current-speech')].map(e=>({id:e.dataset.speaker,rect:{x:e.getBoundingClientRect().x,y:e.getBoundingClientRect().y,w:e.getBoundingClientRect().width,h:e.getBoundingClientRect().height}})),overflow:document.documentElement.scrollWidth>innerWidth}));
   samples.push({width,target,...sample});
   check(!sample.overflow,`${width}/${target}: no horizontal overflow`);
   check(sample.bubbles.length<=1,`${width}/${target}: at most one speech bubble`);
   if(target===500||target===5350||target===11600||target===12000)check(sample.states.every(a=>a.mode==='idle'),`${width}/${target}: stable idle state`);
   if(target===2360||target===2850){check(sample.states.find(a=>a.id==='mint').mode==='speaking',`${width}/${target}: mint speaks`);check(sample.bubbles[0]?.id==='mint',`${width}/${target}: mint anchor`);}
   if(target===7350){check(sample.states.find(a=>a.id==='purple').mode==='speaking',`${width}: purple speaks`);check(sample.bubbles[0]?.id==='purple',`${width}: purple anchor`);}
   if(target===10600)check(sample.states.find(a=>a.id==='pink').mode==='reacting',`${width}: pink delayed reaction`);
   if([500,2850,5350,7350,10600,12000].includes(target))await p.screenshot({path:`output/playwright/seating-sequence-${width}-${target}.png`,fullPage:true});
  }
  const motion=samples.filter(s=>s.width===width&&[2100,2360,2850].includes(s.target)).map(s=>s.states.find(a=>a.id==='mint').transform);
  check(new Set(motion).size===3,`${width}: measured transforms progress through anticipation and settle`);
  const y=motion.map(t=>Number(t.match(/matrix\(([^)]+)\)/)?.[1].split(',')[5]));
  check(y[0]>0&&y[1]<-5&&y[2]<0&&y[2]>y[1],`${width}: preparation moves down before upward emphasis and settling`);
  check(storage===await p.evaluate(()=>localStorage.getItem('bstom.pastel.prototype.v1')),`${width}: lab never writes conversation storage`);
  const video=p.video();await c.close();await video.saveAs(`output/playwright/seating-12s-${width}.webm`);
 }
 check(errors.length===0,'No sequence runtime errors');
 const p=await browser.newPage();await p.setContent('<a id="download">검증 결과</a>');
 await p.evaluate(data=>{const a=document.querySelector('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));a.download='seating-sequence-results.json'},{checks,samples,errors});
 const d=p.waitForEvent('download');await p.locator('a').click();await(await d).saveAs('output/playwright/seating-sequence-results.json');await p.close();return {checks:checks.length,errors};
}
