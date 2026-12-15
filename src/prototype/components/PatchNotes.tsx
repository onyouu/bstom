import {useEffect,useRef,useState} from 'react';
import {ChevronDown,Sparkles} from 'lucide-react';
import {Button} from './ui';
import {PATCH_NOTES} from '../data/patchNotes';
import { tr } from '../i18n';

/** "새로워진 점": what changed in the latest update, with earlier updates folded below.
 *  Opens once after an update (main.tsx) and again from the profile page. */
export function PatchNotesDialog({onClose}:{onClose:()=>void}){
  const ref=useRef<HTMLDialogElement>(null);
  useEffect(()=>{ref.current?.showModal();},[]);
  const [latest,...earlier]=PATCH_NOTES;
  const [open,setOpen]=useState(false);
  if(!latest)return null;
  return (
    <dialog ref={ref} className="modal patch-dialog" aria-labelledby="patch-title" onCancel={()=>onClose()}>
      <p className="patch-kicker"><Sparkles size={16} aria-hidden="true" />{tr('업데이트','Update')} · {latest.date}</p>
      <h2 id="patch-title">{tr(...latest.title)}</h2>
      <ul className="patch-list">{latest.items.map((item,i)=><li key={i}>{tr(...item)}</li>)}</ul>
      {earlier.length>0&&<>
        <button type="button" className="notice-more" aria-expanded={open} aria-controls="patch-earlier" onClick={()=>setOpen(v=>!v)}>
          {open?tr('이전 업데이트 접기','Hide earlier updates'):tr('이전 업데이트 보기','Earlier updates')}<ChevronDown size={15} className={open?'is-open':''} aria-hidden="true" />
        </button>
        <div id="patch-earlier" className="patch-earlier" hidden={!open}>
          {earlier.map(note=>(
            <section key={note.id}>
              <h3>{tr(...note.title)} <span>{note.date}</span></h3>
              <ul className="patch-list">{note.items.map((item,i)=><li key={i}>{tr(...item)}</li>)}</ul>
            </section>
          ))}
        </div>
      </>}
      <Button variant="primary" className="notice-agree" onClick={onClose}>{tr('확인','OK')}</Button>
    </dialog>
  );
}
