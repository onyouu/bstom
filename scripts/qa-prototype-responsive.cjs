async page => {
 const browser=page.context().browser(), results=[];
 const names={brainstorm:'부산에서 보내는 느긋한 주말',topic:'오늘은 어떤 생각을 나눠 볼까요?',agents:'다른 생각이 만나면 더 재미있으니까.',themes:'어떤 공간에서 이야기할까요?',ideas:'아이디어 보관함',history:'우리의 브레인스토밍 기록',profile:'나의 작은 공간'};
 for(const size of [{width:390,height:844},{width:768,height:1024},{width:1366,height:768}]){
  const context=await browser.newContext({viewport:size}); const p=await context.newPage(); const errors=[];p.on('pageerror',e=>errors.push(e.message));
  try {
   for(const [route,heading] of Object.entries(names)){
    await p.goto(`http://127.0.0.1:8900/#${route}`);await p.getByRole('heading',{name:heading,exact:true}).waitFor();await p.evaluate(()=>document.fonts.ready);
    const width=await p.evaluate(()=>({scroll:document.documentElement.scrollWidth,viewport:innerWidth}));
    if(width.scroll>width.viewport)throw new Error(`Overflow: ${size.width} ${route} ${JSON.stringify(width)}`);
    await p.locator('img').evaluateAll(imgs=>Promise.all(imgs.map(i=>i.decode().catch(()=>{}))));
    const broken=await p.locator('img').evaluateAll(imgs=>imgs.filter(i=>!i.complete||!i.naturalWidth).map(i=>i.src));if(broken.length)throw new Error(`Broken images: ${broken}`);
    if(route==='brainstorm'){
     if(size.width<=1100 && await p.getByRole('button',{name:'오른쪽 패널 펼치기',exact:true}).count()!==1)throw new Error('Narrow panel must default closed');
     const bounds=await p.locator('.scene').boundingBox();const images=await p.locator('.scene-agent,.round-table').all();for(const image of images){const box=await image.boundingBox();if(box.x<bounds.x-1||box.x+box.width>bounds.x+bounds.width+1||box.y+box.height>bounds.y+bounds.height+12)throw new Error('Clipped scene art '+size.width+' '+JSON.stringify({box,bounds}));}
    }
    await p.screenshot({path:`output/playwright/${size.width}-${route}.png`,fullPage:true});results.push(`${size.width}px ${route}: layout and images passed`);
   }
   if(size.width===390){
    await p.goto('http://127.0.0.1:8900/#brainstorm');
    await p.getByRole('button',{name:'프로젝트 메뉴 열기',exact:true}).click();
    await p.getByRole('link',{name:'새 브레인스토밍',exact:true}).waitFor({state:'visible'});await p.screenshot({path:'output/playwright/mobile-menu.png'});
    await p.getByRole('button',{name:'메뉴 닫기',exact:true}).click();
    await p.getByRole('button',{name:'오른쪽 패널 펼치기',exact:true}).click();
    await p.getByRole('tab',{name:'Notes',exact:true}).click();await p.getByLabel('이 테이블의 메모',{exact:true}).fill('작은 화면에서도 메모를 남겨요.');
    await p.screenshot({path:'output/playwright/mobile-notes.png'});
    await p.getByRole('button',{name:'패널 닫기',exact:true}).click();
    await p.getByLabel('내 생각 입력',{exact:true}).fill('모바일 참여');await p.getByRole('button',{name:'메시지 보내기',exact:true}).click();
    await p.getByRole('button',{name:'오른쪽 패널 펼치기',exact:true}).click();await p.getByRole('tab',{name:'Flow',exact:true}).click();
    if(await p.locator('.flow-message').getByText('모바일 참여',{exact:true}).count()!==1)throw new Error('Mobile message not saved');
    results.push('Mobile menu, panel, tabs, note editing, and composer passed');
   }
   if(errors.length)throw new Error(errors.join('\n'));
  } finally {await context.close();}
 }
 return results;
}

