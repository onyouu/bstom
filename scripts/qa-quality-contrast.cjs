async(page)=>{
 const context=await page.context().browser().newContext({viewport:{width:1536,height:960}});const p=await context.newPage();const findings=[];
 for(const route of ['brainstorm','topic','agents','themes','ideas','history','profile']){
  await p.goto(`http://127.0.0.1:8899/#${route}`);await p.waitForTimeout(150);
  const bad=await p.evaluate(()=>{
   const rgb=c=>(c.match(/[\d.]+/g)||[]).map(Number);const lum=c=>{const a=c.slice(0,3).map(x=>{x/=255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4});return a[0]*.2126+a[1]*.7152+a[2]*.0722};
   const out=[];
   for(const e of document.querySelectorAll('body *')){
    if(![...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim())||!e.getClientRects().length||e.closest('svg,[aria-hidden=true],button:disabled,.visually-hidden'))continue;
    const s=getComputedStyle(e);if(s.visibility==='hidden'||s.display==='none')continue;
    let bg='rgb(255,255,255)',n=e;
    while(n){const b=getComputedStyle(n).backgroundColor;if(rgb(b)[3]!==0){bg=b;break;}n=n.parentElement;}
    const a=lum(rgb(s.color)),b=lum(rgb(bg)),ratio=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
    if(ratio<4.5)out.push({tag:e.tagName,class:e.className,color:s.color,bg,ratio:Math.round(ratio*100)/100,text:e.textContent.trim().slice(0,32)});
   }return out;
  });findings.push({route,bad});
 }
 await context.close();return findings;
}
