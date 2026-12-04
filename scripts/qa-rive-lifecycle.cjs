async page => {
  const browser = page.context().browser();
  const context = await browser.newContext({viewport:{width:1536,height:1024}});
  const current = await context.newPage();
  const results = [];
  const pixels = () => current.locator('.scene-rive-canvas').evaluate(canvas => canvas.toDataURL());
  try {
    await current.goto('http://127.0.0.1:8899/#brainstorm');
    await current.waitForFunction(() => document.querySelector('.scene-rive-canvas')?.style.visibility === 'visible');
    await current.getByRole('button',{name:'잠깐 쉬기'}).click();
    await current.waitForTimeout(150);
    const paused = await pixels();
    await current.waitForTimeout(600);
    if (paused !== await pixels()) throw Error('Paused canvas changed');
    await current.getByRole('button',{name:'이어 듣기'}).click();
    await current.waitForTimeout(650);
    if (paused === await pixels()) throw Error('Canvas did not resume');
    results.push('Pause freezes actual rendered pixels; resume changes them');
    await current.evaluate(() => {
      Object.defineProperty(document,'hidden',{configurable:true,value:true});
      document.dispatchEvent(new Event('visibilitychange'));
    });
    await current.waitForTimeout(150);
    const hidden = await pixels();
    await current.waitForTimeout(600);
    if (hidden !== await pixels()) throw Error('Hidden document did not pause');
    await current.evaluate(() => {
      delete document.hidden;
      document.dispatchEvent(new Event('visibilitychange'));
    });
    await current.waitForTimeout(650);
    if (hidden === await pixels()) throw Error('Visible document did not resume');
    results.push('Simulated document visibility handler freezes/resumes pixels');
    await current.emulateMedia({reducedMotion:'reduce'});
    await current.locator('.scene-still').waitFor();
    await current.waitForFunction(() => !document.querySelector('.scene-rive-canvas'));
    await current.emulateMedia({reducedMotion:'no-preference'});
    await current.waitForFunction(() => document.querySelector('.scene-rive-canvas')?.style.visibility === 'visible');
    results.push('OS reduced motion and restored animation passed');
    await current.route('**/bstom-roundtable.riv', route => route.abort());
    await current.reload();
    await current.waitForTimeout(1800);
    await current.locator('.scene-still').waitFor();
    if (await current.locator('.scene-rive-canvas').evaluate(c => c.style.visibility) !== 'hidden') throw Error('Failed canvas covers fallback');
    await current.getByLabel('내 생각 입력').fill('정적 장면에서도 대화를 저장할 수 있어요.');
    await current.getByRole('button',{name:'메시지 보내기'}).click();
    await current.getByText('정적 장면에서도 대화를 저장할 수 있어요.').first().waitFor();
    await current.screenshot({path:'output/playwright/rive-load-fallback.png',fullPage:true});
    results.push('Aborted .riv load shows same seated static assets; input still works');
    await current.unroute('**/bstom-roundtable.riv');
    await current.emulateMedia({reducedMotion:'reduce'});
    await current.waitForFunction(() => !document.querySelector('.scene-rive-canvas'));
    await current.emulateMedia({reducedMotion:'no-preference'});
    await current.waitForFunction(() => document.querySelector('.scene-rive-canvas')?.style.visibility === 'visible');
    results.push('Failed load can recover when motion is re-enabled');
    return results;
  } catch (error) {throw Error(`${results.join('; ')}\nFAILED: ${error.message}`);}
  finally {await context.close();}
}
