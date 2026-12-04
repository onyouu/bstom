async(page)=>{
 const context=await page.context().browser().newContext({viewport:{width:1536,height:960}});
 const p=await context.newPage(), checks=[];
 const check=(ok,name)=>{if(!ok)throw Error(name);checks.push(name)};
 const read=()=>p.evaluate(()=>JSON.parse(localStorage.getItem('bstom.pastel.prototype.v1')));
 await p.goto('http://127.0.0.1:8899/#brainstorm');
 await p.getByRole('button',{name:'대화 일시정지',exact:true}).click();
 await p.getByRole('tab',{name:'Notes',exact:true}).click();
 await p.getByLabel('이 테이블의 메모',{exact:true}).fill('주제 변경 뒤에도 보존할 메모');
 const before=await read();
 await p.getByRole('button',{name:'주제 수정',exact:true}).click();
 check(await p.getByLabel('함께 나눌 주제').evaluate(e=>e===document.activeElement),'Topic input receives focus');
 await p.getByLabel('함께 나눌 주제').fill('부산에서 보내는 여유로운 가을 주말');
 await p.getByRole('button',{name:'수정 내용 저장',exact:true}).click();
 let after=await read();
 check(after.active===before.active && after.sessions.length===before.sessions.length,'Topic edit preserves session identity');
 check(JSON.stringify(after.sessions[0].messages)===JSON.stringify(before.sessions[0].messages)&&after.sessions[0].notes===before.sessions[0].notes,'Topic edit preserves messages and notes');
 await p.getByRole('tab',{name:'Flow',exact:true}).click();
 await p.locator('.save-message').first().click();
 let saved=await read();
 check(await p.locator('.save-message').first().getAttribute('aria-pressed')==='true','Saved button exposes pressed state');
 await p.locator('.save-message').first().click();
 after=await read();check(after.ideas.length===saved.ideas.length,'Repeated save does not duplicate idea');
 check(after.ideas[0].speaker==='mint'&&after.ideas[0].messageId===after.sessions[0].messages[0].id,'Saved idea retains speaker and source message');
 const input=p.getByRole('textbox',{name:'내 생각 입력'});
 await input.fill('   ');check(await p.getByRole('button',{name:'메시지 보내기'}).isDisabled(),'Whitespace cannot be sent');
 await input.fill('첫 줄');await input.press('Shift+Enter');await input.press('a');
 check((await input.inputValue()).includes('\n'),'Shift Enter inserts newline');
 await input.fill('긴 문장입니다.\n'.repeat(12));const tall=(await input.boundingBox()).height;
 await input.press('Enter');check(await input.inputValue()==='','Enter sends and clears text');
 check((await input.boundingBox()).height<tall,'Composer returns to compact height');
 await p.reload();after=await read();
 check(after.sessions[0].topic==='부산에서 보내는 여유로운 가을 주말'&&after.sessions[0].notes===before.sessions[0].notes,'Edited topic and notes survive reload');
 check(await p.locator('.assembled-caption.is-speaking').count()===0,'Reload does not replay historical speech');
 await context.close();return {checks};
}

