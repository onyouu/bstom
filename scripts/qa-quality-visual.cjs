async(page)=>{
 const context=await page.context().browser().newContext();
 const p=await context.newPage();const checks=[],errors=[],screens=[];
 p.on('pageerror',e=>errors.push(e.message));
 const check=(ok,name)=>{if(!ok)throw new Error(name);checks.push(name);};
 for(const width of [1536,1366,768,390,320]){
   await p.setViewportSize({width,height:width>1000?960:844});
   await p.goto('http://127.0.0.1:8899/#brainstorm');
   await p.reload();
   await p.evaluate(()=>document.fonts.ready);
   const pause=p.getByRole('button',{name:'대화 일시정지',exact:true});
   if(await pause.count())await pause.click();
   check(await p.locator('.current-speech').count()===0,`${width}: old messages stay out of scene`);
   check(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`${width}: no horizontal overflow`);
   check(await p.locator('.whole-agent').count()===4,`${width}: four intact characters`);
   check(await p.locator('.scene-whole image[href*=Arm]').count()===0,`${width}: no detached limbs`);
   await p.screenshot({path:`output/playwright/quality-after-${width}.png`,fullPage:true});screens.push(`quality-after-${width}.png`);
   if(width===1536){await p.locator('.scene-whole').screenshot({path:'output/playwright/quality-after-scene.png'});await p.locator('.right-panel').screenshot({path:'output/playwright/quality-after-flow.png'});}
   // A long live user message remains one bubble, never a bubble per participant.
   await p.getByLabel('내 생각 입력',{exact:true}).fill('바다가 보이는 조용한 카페에서 잠시 쉬어 가자. '.repeat(8));
   await p.getByRole('button',{name:'메시지 보내기',exact:true}).click();
   await p.locator('.current-speech').waitFor();
   check(await p.locator('.current-speech').count()===1,`${width}: exactly one current bubble`);
   await p.screenshot({path:`output/playwright/quality-message-${width}.png`,fullPage:true});
   check(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`${width}: long message fits`);
   const reopen=p.getByRole('button',{name:'오른쪽 패널 펼치기',exact:true});
   if(await reopen.count())await reopen.click();
   await p.getByRole('tab',{name:'Notes',exact:true}).click();
   await p.getByLabel('이 테이블의 메모',{exact:true}).fill(`화면 ${width} 메모`);
   await p.screenshot({path:`output/playwright/quality-panel-${width}.png`,fullPage:true});
   await p.getByRole('button',{name:'오른쪽 패널 접기',exact:true}).click();
   await p.waitForTimeout(320);
   check(await p.locator('.right-panel').getAttribute('aria-hidden')==='true',`${width}: panel closes`);
   await p.getByRole('button',{name:'오른쪽 패널 펼치기',exact:true}).click();
   check(await p.getByLabel('이 테이블의 메모',{exact:true}).inputValue()===`화면 ${width} 메모`,`${width}: note retained across panel toggle`);
 }
 // Test actual rendered foreground/background pairs rather than token names.
 await p.setViewportSize({width:1536,height:960});await p.reload();
 await p.getByRole('tab',{name:'Flow',exact:true}).click();
 const contrast=await p.evaluate(()=>{
   const rgb=c=>c.match(/[\d.]+/g).map(Number);
   const L=c=>{const v=c.slice(0,3).map(x=>{x/=255;return x<=.04045?x/12.92:Math.pow((x+.055)/1.055,2.4)});return .2126*v[0]+.7152*v[1]+.0722*v[2];};
   return ['.flow-message p','.flow-message time','.save-message','.panel-caption','.panel-footer','.topic-banner p','.topic-banner h1','.composer-hint','.sidebar-heading','.button.primary','.tabs button'].map(selector=>{
     const e=document.querySelector(selector),s=getComputedStyle(e);let n=e,bg;
     while(n){const c=getComputedStyle(n).backgroundColor;if(rgb(c)[3]!==0){bg=c;break;}n=n.parentElement;}
     const a=L(rgb(s.color)),b=L(rgb(bg||'rgb(255,255,255)'));
     return {selector,color:s.color,background:bg||'white',ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05),font:s.fontSize};
   });
 });
 check(contrast.every(v=>v.ratio>=4.5),'Audited rendered text pairs pass 4.5:1');
 check(!errors.length,'No runtime errors');
 await p.evaluate(data=>{document.body.innerHTML='<pre id="qa-result"></pre>';document.querySelector('pre').textContent=JSON.stringify(data,null,2)},{checks,contrast,errors,screens});
 await p.screenshot({path:'output/playwright/quality-qa-results.png',fullPage:true});
 const report=await p.locator('pre').textContent();
 // Download report through browser to keep CLI orchestration self contained.
 await p.evaluate(data=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([data],{type:'application/json'}));a.download='quality-visual-results.json';a.textContent='Download results';document.body.append(a);},report);
 const downloadPromise=p.waitForEvent('download');await p.locator('a').click();const download=await downloadPromise;await download.saveAs('output/playwright/quality-visual-results.json');
 await context.close();return {checks,contrast,errors};
}
