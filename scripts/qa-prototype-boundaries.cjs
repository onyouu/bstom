async page => {
 const c=await page.context().browser().newContext({viewport:{width:320,height:740}}); const p=await c.newPage();const checks=[];
 try{
  await p.goto('http://127.0.0.1:8900/#topic');
  await p.getByLabel('브레인스토밍 주제',{exact:true}).fill('   ');
  if(!await p.getByRole('button',{name:'함께할 친구 고르기',exact:true}).isDisabled())throw new Error('Whitespace topic allowed');checks.push('Whitespace topic rejected');
  await p.getByLabel('브레인스토밍 주제',{exact:true}).fill('LongTopic'.repeat(55));
  await p.getByRole('button',{name:'함께할 친구 고르기',exact:true}).click();
  for(const label of [/민트 가능성을 여는 탐험가/,/퍼플 생각을 잇는 설계자/,/핑크 마음을 읽는 공감가/])await p.getByRole('button',{name:label}).click();
  if(!await p.getByRole('button',{name:'선택 완료 · 공간 고르기',exact:true}).isDisabled())throw new Error('Empty agents allowed');checks.push('Empty agent selection rejected');
  await p.getByRole('button',{name:/민트 가능성을 여는 탐험가/}).click();await p.getByRole('button',{name:'선택 완료 · 공간 고르기',exact:true}).click();await p.getByRole('button',{name:'브레인스토밍 시작',exact:true}).click();
  await p.getByLabel('내 생각 입력',{exact:true}).fill('   ');if(!await p.getByRole('button',{name:'메시지 보내기',exact:true}).isDisabled())throw new Error('Whitespace message allowed');checks.push('Whitespace message rejected');
  if(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw new Error('Long topic causes horizontal overflow');checks.push('495-character unbroken topic fits at 320px');
  await p.getByRole('button',{name:'잠깐 쉬기',exact:true}).click();await p.getByRole('button',{name:'이어 듣기',exact:true}).click();checks.push('Demo pause and resume work');
  return checks;
 }finally{await c.close();}
}
