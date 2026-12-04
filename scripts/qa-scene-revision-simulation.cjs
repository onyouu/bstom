async page => {
  const browser = page.context().browser();
  const findings = [];
  for (const width of [1536,1366,768,390,320]) {
    const context = await browser.newContext({viewport:{width,height:width<500?844:1024}});
    const p = await context.newPage();
    try {
      await p.goto('http://127.0.0.1:8899/#brainstorm');
      await p.waitForFunction(()=>document.querySelector('.scene-rive-canvas')?.style.visibility==='visible');
      const measurement = await p.evaluate(()=>({
        width:innerWidth,
        textSize:parseFloat(getComputedStyle([...document.querySelectorAll('.speech-bubble p,.scene-current-message p')].find(el=>el.getBoundingClientRect().height>0)).fontSize),
        sceneWidth:document.querySelector('.scene-rive').getBoundingClientRect().width,
        horizontalOverflow:document.documentElement.scrollWidth>innerWidth,
      }));
      findings.push(measurement);
      if(measurement.textSize<14 || measurement.horizontalOverflow) throw Error('Unreadable text or horizontal overflow');
      if(width===1536) {
        await p.getByLabel('내 생각 입력').fill('첫 번째 생각: 바다부터 보자.');
        await p.getByRole('button',{name:'메시지 보내기'}).click();
        await p.waitForTimeout(350);
        await p.getByLabel('내 생각 입력').fill('두 번째 생각: 책방도 들르자.');
        await p.getByRole('button',{name:'메시지 보내기'}).click();
        await p.waitForTimeout(350);
        await p.locator('.scene-rive').screenshot({path:'output/playwright/fixed-rapid-input-wave.png'});
        await p.getByRole('button',{name:'잠깐 쉬기'}).click();
        await p.waitForTimeout(200);
        const frozen = await p.locator('canvas').evaluate(c=>c.toDataURL());
        await p.waitForTimeout(500);
        const stable = frozen===await p.locator('canvas').evaluate(c=>c.toDataURL());
        await p.locator('.scene-rive').screenshot({path:'output/playwright/fixed-pause-during-wave.png'});
        await p.getByRole('button',{name:'이어 듣기'}).click();
        await p.waitForTimeout(400);
        await p.locator('.scene-rive').screenshot({path:'output/playwright/fixed-resume-after-wave.png'});
        const saved = await p.evaluate(()=>{
          const store=JSON.parse(localStorage.getItem('bstom.pastel.prototype.v1'));
          const session=store.sessions.find(s=>s.id===store.active);
          return session.messages.filter(m=>m.text.startsWith('첫 번째 생각:')||m.text.startsWith('두 번째 생각:')).length;
        });
        findings.push({scenario:'two rapid messages, pause mid-reaction, resume',bothMessagesSaved:saved===2,pausePixelsStable:stable});
        if(saved!==2 || !stable)throw Error('Rapid input or pause regression');
      }
      if(width===390||width===320) {
        await p.getByLabel('내 생각 입력').fill('천천히 산책하고 쉬어 갈 카페와 책방을 찾아보자. 이동 시간을 넉넉하게 잡으면 더 좋을 것 같아.');
        await p.getByRole('button',{name:'메시지 보내기'}).click();
        await p.screenshot({path:`output/playwright/fixed-mobile-long-message-${width}.png`,fullPage:true});
        const bubble = await p.locator('.scene-current-message').evaluate(el=>{
          const box=el.getBoundingClientRect();
          return {height:box.height,fontSize:getComputedStyle(el.querySelector('p')).fontSize,text:el.textContent};
        });
        findings.push({scenario:'long mobile message',width,...bubble});
      }
    } finally {await context.close();}
  }
  return findings;
}
