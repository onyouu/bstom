async(page)=>{
 const c=await page.context().browser().newContext({viewport:{width:1536,height:864}}),p=await c.newPage();
 const errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.goto('http://127.0.0.1:8899/#brainstorm');await p.getByRole('button',{name:'대화 일시정지',exact:true}).click();await p.waitForTimeout(500);
 await p.screenshot({path:'output/playwright/seating-preview-desktop.png',fullPage:true});
 await p.goto('http://127.0.0.1:8899/#scene-lab');await p.getByRole('button',{name:'민트 발언',exact:true}).click();await p.waitForTimeout(1000);
 await p.screenshot({path:'output/playwright/seating-preview-mint.png',fullPage:true});
 await p.getByRole('button',{name:'보라 발언',exact:true}).click();await p.waitForTimeout(800);await p.screenshot({path:'output/playwright/seating-preview-purple.png',fullPage:true});
 await p.setViewportSize({width:390,height:844});await p.getByRole('button',{name:'민트 발언',exact:true}).click();await p.waitForTimeout(500);await p.screenshot({path:'output/playwright/seating-preview-mobile.png',fullPage:true});
 await p.getByRole('button',{name:'사용자 발언',exact:true}).click();await p.waitForTimeout(500);await p.screenshot({path:'output/playwright/seating-preview-user.png',fullPage:true});
 await c.close();return errors;
}
