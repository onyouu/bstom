import {useEffect,useRef,useState} from 'react';
import {Gift} from 'lucide-react';
import {Button} from './ui';
import {errorText,request,type Credits} from '../data/engine';
import {tr} from '../i18n';

const KEY='bstom.welcome';
type Offer={code:string;credits:number};

export function welcomeUnseen(){try{return localStorage.getItem(KEY)===null;}catch{return false;}}
export function rememberWelcome(){try{localStorage.setItem(KEY,'seen');}catch{}}

/** Take the first-visit coupon the server offers this browser. True when the credits arrived. */
export async function takeWelcome(offer:Offer,onCredits:(c:Credits)=>void,notify:(v:string)=>void):Promise<boolean>{
  try{
    const view=await request<Credits&{added:number}>('/api/credits/redeem',{code:offer.code});
    onCredits(view);
    notify(tr(`선물 ${view.added} 크레딧을 받았어요.`,`You got ${view.added} gift credits.`));
    return true;
  }catch(error){notify(errorText(error));return false;}
}

/** The gift for a new browser, once, on the start screen after its first table (main.tsx). Later it waits in the
 *  profile's credit card. */
export function WelcomeDialog({offer,onCredits,notify,onClose}:{offer:Offer;onCredits:(c:Credits)=>void;notify:(v:string)=>void;onClose:()=>void}){
  const ref=useRef<HTMLDialogElement>(null);
  const [busy,setBusy]=useState(false);
  useEffect(()=>{ref.current?.showModal();},[]);
  const take=async()=>{if(busy)return;setBusy(true);await takeWelcome(offer,onCredits,notify);onClose();};
  return (
    <dialog ref={ref} className="modal welcome-dialog" aria-labelledby="welcome-title" onCancel={event=>{event.preventDefault();onClose();}}>
      <div className="welcome-friends" aria-hidden="true">
        {['purple','mint','pink'].map(name=><img key={name} src={`/static/assets/pastel/characters/${name}.png`} alt=""/>)}
      </div>
      <h2 id="welcome-title">{tr('첫 방문 선물이 왔어요','A gift for your first visit')}</h2>
      <p className="welcome-ticket"><Gift size={20} aria-hidden="true"/><strong>+{offer.credits}</strong>{tr('크레딧','credits')}</p>
      <p className="modal-lead">{tr(`친구들의 말을 ${offer.credits}마디 더 들을 수 있어요. 매일 채워지는 크레딧과 따로 쌓이고, 다 쓸 때까지 남아요.`,`That is ${offer.credits} more lines from the friends. They come on top of your regular credits and stay until you use them.`)}</p>
      <Button variant="primary" className="notice-agree" disabled={busy} onClick={()=>void take()}>{busy?tr('받는 중…','One moment…'):tr('선물 받기','Get my gift')}</Button>
      <button type="button" className="text-link welcome-later" onClick={onClose}>{tr('나중에 받을게요 (프로필에 있어요)','Later (it waits in your profile)')}</button>
    </dialog>
  );
}
