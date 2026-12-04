import {Tabs} from './ui.js';
export function SessionInspector({open,tab,onChange,onOpenChange}) {
  const panel=document.getElementById('conversationDrawer'),chat=document.getElementById('chatView');
  const button=document.getElementById('feedButton'),scrim=document.getElementById('feedScrim');
  const tabs=Tabs(document.getElementById('inspectorTabs'),[{id:'flow',label:'Flow'},{id:'ideas',label:'Ideas'},{id:'notes',label:'Notes'}],tab,id=>{
    for(const name of ['flow','ideas','notes'])document.getElementById('panel-'+name).hidden=name!==id;
    onChange(id);
  });
  function setOpen(value,focus=false,remember=true) {
    chat.dataset.inspector=value?'open':'closed';panel.inert=!value;
    panel.setAttribute('aria-hidden',String(!value));button.setAttribute('aria-expanded',String(value));
    button.textContent=value?'›':'‹';button.setAttribute('aria-label',value?'오른쪽 패널 접기':'오른쪽 패널 펼치기');
    scrim.hidden=!value||!matchMedia('(max-width:1100px)').matches;
    if(remember)onOpenChange(value);
    if(focus)(value?document.getElementById('closeFeed'):button).focus();
  }
  button.onclick=()=>setOpen(chat.dataset.inspector!=='open',true);document.getElementById('closeFeed').onclick=()=>setOpen(false,true);
  scrim.onclick=()=>setOpen(false,true);
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&chat.dataset.inspector==='open'){e.preventDefault();setOpen(false,true);}});
  // Trap keyboard focus only when this panel is a mobile/tablet overlay.
  panel.addEventListener('keydown',e=>{
    if(e.key!=='Tab'||!matchMedia('(max-width:1100px)').matches)return;
    const focusable=[...panel.querySelectorAll('button,input,textarea,[tabindex="0"]')].filter(n=>!n.disabled&&n.getClientRects().length);
    const first=focusable[0],last=focusable.at(-1);
    if(e.shiftKey&&document.activeElement===first){e.preventDefault();last?.focus();}
    else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first?.focus();}
  });
  matchMedia('(max-width:1100px)').addEventListener('change',()=>setOpen(chat.dataset.inspector==='open',false,false));
  setOpen(open,false,false);
  return {setOpen,tabs};
}
