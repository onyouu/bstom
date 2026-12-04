import inventory from './assembled-manifest.json';
import type {SeatId} from './model';
export type ScenePart=SeatId|'user';
export type Point=[number,number];
export type Sprite={src:string;sourceWidth:number;sourceHeight:number;crop:number[];clip?:string};
export type SceneNode={id:string;label:string;sprite:string;x:number;y:number;width:number;height?:number;scale:number;z:number;participant?:ScenePart;kind?:'shadow'|'bubble'};
export type Seat={seatAnchor:Point;tableContactAnchor:Point;motionPivot:Point;speechAnchor:Point};
export const SCENE={width:900,height:640,reference:{src:'/static/assets/assembled-v1/reference.png',width:1536,height:1024,crop:[320,280,850,604.444]}};
const source=inventory as Record<string,{file:string;width:number;height:number;components?:{box:number[];clip:string}[]}>;
// Non-destructive contour corrections; original sheets and their crop coordinates stay available.
const correctedSheets:Record<string,string>={friends:'friends-soft-v2.png',user:'user-soft-v2.png'};
const sprite=(sheet:string,index=0):Sprite=>{const s=source[sheet],part=s.components?.[index];return {src:`/static/assets/assembled-v1/${correctedSheets[sheet]||s.file}`,sourceWidth:s.width,sourceHeight:s.height,crop:part?.box||[0,0,s.width,s.height],clip:part?.clip};};
const seatedBody=(id:'purple'|'pink'):Sprite=>({src:'/static/assets/assembled-v1/friends-seated-body-v6.png',sourceWidth:1448,sourceHeight:1086,
 crop:id==='purple'?[33,455,526,601]:[931,480,512,600],
 clip:id==='purple'?'polygon(0 0,91% 0,91% 41%,100% 55%,100% 100%,0 100%)':'polygon(19% 0,100% 0,100% 100%,0 100%,0 49%,19% 35%)'});
export const SPRITES:Record<string,Sprite>={
 shadow:sprite('shadow'),tabletop:sprite('tabletop'),rim:sprite('rim'),
 chairMint:sprite('chairs',1),chairPurple:sprite('chairs',0),chairPink:sprite('chairs',2),chairUser:sprite('chairs',3),
 mint:sprite('friends',0),purple:seatedBody('purple'),pink:seatedBody('pink'),user:sprite('user'),
 mugTop:sprite('mugs',1),mugLeft:sprite('mugs',2),mugRight:sprite('mugs',3),mugFront:sprite('mugs',0),
 map:sprite('papers',0),noteHeart:sprite('papers',1),noteList:sprite('papers',2),noteMountain:sprite('papers',3),plant:sprite('plant'),
 bubbleMint:sprite('bubbles',0),bubblePurple:sprite('bubbles',1),bubblePink:sprite('bubbles',2),bubbleUser:sprite('bubbles',3),
};
// One master coordinate system. Character aspect ratios are preserved;
// furniture height is calibrated to the perspective of the supplied mockup.
export const INITIAL_LAYOUT:SceneNode[]=[
 {id:'ground',label:'바닥 그림자',sprite:'shadow',x:-30,y:100,width:960,scale:1,z:0,kind:'shadow'},
 {id:'chair-mint',label:'뒤 의자',sprite:'chairMint',x:420,y:207,width:164,scale:1,z:10,participant:'mint'},
 {id:'chair-purple',label:'왼쪽 의자',sprite:'chairPurple',x:151,y:258,width:170,scale:1,z:11,participant:'purple'},
 {id:'chair-pink',label:'오른쪽 의자',sprite:'chairPink',x:665,y:287,width:157,scale:1,z:12,participant:'pink'},
 {id:'tabletop',label:'원탁 상판',sprite:'tabletop',x:234,y:260,width:500,height:280,scale:1,z:20},
 {id:'rim',label:'원탁 앞 테두리·다리',sprite:'rim',x:234,y:401,width:500,height:178,scale:1,z:19},
 {id:'mint',label:'민트·태블릿',sprite:'mint',x:412,y:102,width:183,scale:1,z:40,participant:'mint'},
 {id:'purple',label:'보라 착석',sprite:'purple',x:185,y:194,width:162,scale:1,z:41,participant:'purple'},
 {id:'pink',label:'핑크 착석',sprite:'pink',x:620,y:211,width:166,scale:1,z:42,participant:'pink'},
 {id:'map',label:'지도',sprite:'map',x:390,y:312,width:180,height:100,scale:1,z:45},
 {id:'note-heart',label:'하트 메모',sprite:'noteHeart',x:314,y:329,width:48,scale:1,z:45},
 {id:'note-mountain',label:'장소 메모',sprite:'noteMountain',x:602,y:365,width:46,scale:1,z:45},
 {id:'note-list',label:'목록 메모',sprite:'noteList',x:565,y:456,width:48,scale:1,z:45},
 {id:'mug-top',label:'민트 컵',sprite:'mugTop',x:350,y:252,width:51,scale:1,z:46},
 {id:'mug-left',label:'보라 컵',sprite:'mugLeft',x:275,y:376,width:49,scale:1,z:46},
 {id:'mug-right',label:'핑크 컵',sprite:'mugRight',x:580,y:290,width:45,scale:1,z:46},
 {id:'mug-front',label:'사용자 컵',sprite:'mugFront',x:550,y:477,width:45,scale:1,z:46},
 {id:'plant',label:'식물',sprite:'plant',x:12,y:315,width:123,scale:1,z:50},
 {id:'user',label:'사용자·노트북·팔',sprite:'user',x:347,y:393,width:194,scale:1,z:60,participant:'user'},
 {id:'chair-user',label:'앞 의자',sprite:'chairUser',x:355,y:511,width:150,scale:1,z:70,participant:'user'},
 {id:'bubble-mint',label:'민트 말풍선',sprite:'bubbleMint',x:281,y:12,width:220,scale:1,z:90,kind:'bubble',participant:'mint'},
 {id:'bubble-purple',label:'보라 말풍선',sprite:'bubblePurple',x:24,y:105,width:210,scale:1,z:90,kind:'bubble',participant:'purple'},
 {id:'bubble-pink',label:'핑크 말풍선',sprite:'bubblePink',x:679,y:72,width:213,scale:1,z:90,kind:'bubble',participant:'pink'},
 {id:'bubble-user',label:'사용자 말풍선',sprite:'bubbleUser',x:565,y:426,width:235,scale:1,z:90,kind:'bubble',participant:'user'},
];
// Normalized anchors follow the entire sprite when moved/scaled in the lab.
export const ANCHORS:Record<ScenePart,Seat>={
 mint:{seatAnchor:[.5,.86],tableContactAnchor:[.54,.96],motionPivot:[.5,.92],speechAnchor:[.2,.16]},
 purple:{seatAnchor:[.33,.96],tableContactAnchor:[.54,.85],motionPivot:[.4,.91],speechAnchor:[.28,.17]},
 pink:{seatAnchor:[.72,.96],tableContactAnchor:[.48,.86],motionPivot:[.7,.91],speechAnchor:[.7,.17]},
 user:{seatAnchor:[.47,.83],tableContactAnchor:[.83,.56],motionPivot:[.48,.9],speechAnchor:[.85,.4]},
};
export const PARTICIPANTS:ScenePart[]=['mint','purple','pink','user'];
export const NAMES:Record<ScenePart,string>={mint:'민트',purple:'보라',pink:'핑크',user:'나'};
export const SCENE_WORDS:Record<ScenePart,string>={mint:'해운대 근처에 머물면 어때? 바다가 보이는 카페도 많아.',purple:'알록달록한 감천문화마을에도 함께 가 보자!',pink:'꼭 가 보고 싶은 맛집을 찾았어. 돼지국밥은 어때?',user:'좋아! 저녁에는 편안하게 쉴 곳도 찾아보자.'};
export const MOTION={
 duration:{speaking:820,listening:760,reacting:720,thinking:900,idle:420},
 strength:{mint:.65,purple:.6,pink:.8,user:.3},
 listenerDelay:{mint:160,purple:230,pink:80,user:340},
 breathingDuration:{mint:5400,purple:6100,pink:4700,user:7300},
 breathingDelay:{mint:160,purple:920,pink:450,user:1300},
 breathingY:.2,prepareY:.25,peakY:.6,peakAngle:.45,listenAngle:.4,
 // Both seat/contact anchors must stay within this radius in 900px scene units.
 contactBudget:.8,
};
export const nodeSize=(n:SceneNode)=>({width:n.width*n.scale,height:(n.height??n.width*SPRITES[n.sprite].crop[3]/SPRITES[n.sprite].crop[2])*n.scale});
export const anchorPoint=(n:SceneNode,key:keyof Seat):Point=>{const a=ANCHORS[n.participant!][key],s=nodeSize(n);return [n.x+s.width*a[0],n.y+s.height*a[1]];};
/** Keep the chair and caption attached to their explicit anchors when tuning a character. */
export function updateLayout(nodes:SceneNode[],id:string,patch:Partial<SceneNode>){
 const before=nodes.find(n=>n.id===id)!;const after={...before,...patch};
 return nodes.map(n=>{
  if(n.id===id)return after;
  if(before.id!==before.participant)return n;
  const key=n.id===`chair-${id}`?'seatAnchor':n.id===`bubble-${id}`?'speechAnchor':null;
  if(!key)return n;
  const a=anchorPoint(before,key),b=anchorPoint(after,key);
  return {...n,x:n.x+b[0]-a[0],y:n.y+b[1]-a[1]};
 });
}
export function exportLayout(nodes:SceneNode[]){return `// Copy into scene-layout.ts; originals remain unchanged.\nexport const INITIAL_LAYOUT: SceneNode[] = ${JSON.stringify(nodes,null,2)};\n`;}

