import sharp from 'sharp';
const reference='image/부산 여행 브레인스토밍 UI Mockup.png';
const rendered='output/playwright/rive-1536.png';
const width=1536,height=1024;
const left=await sharp(reference).resize(width,height,{fit:'fill'}).png().toBuffer();
const right=await sharp(rendered).extract({left:0,top:0,width,height}).png().toBuffer();
await sharp({create:{width:width*2,height,channels:4,background:'#ffffff'}})
  .composite([{input:left,left:0,top:0},{input:right,left:width,top:0}])
  .png().toFile('output/playwright/rive-reference-comparison.png');
console.log('output/playwright/rive-reference-comparison.png');
