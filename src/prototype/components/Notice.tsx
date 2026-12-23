import {useEffect,useRef,useState} from 'react';
import {ChevronDown,Cookie} from 'lucide-react';
import {Button} from './ui';
import { tr } from '../i18n';

/** Bump when the notice text changes, so everyone sees and agrees to the new wording once. */
export const NOTICE_VERSION='2026-12-22';  // optional sign-in: what is stored from Google
const KEY='bstom.notice';

export function noticeAgreed(){
  try{return localStorage.getItem(KEY)===NOTICE_VERSION;}catch{return false;}
}
export function rememberNotice(){
  try{localStorage.setItem(KEY,NOTICE_VERSION);}catch{}
  // The server notes the agreement next to this phone's or PC's visit counts; failure never blocks the user.
  void fetch('/api/consent',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({version:NOTICE_VERSION})}).catch(()=>{});
}

/** What BSTOM is and what happens to what you type. First visit: must agree to go on. Later: read-only, closable. */
export function NoticeDialog({onAgree,onClose}:{onAgree?:()=>void;onClose?:()=>void}){
  const ref=useRef<HTMLDialogElement>(null);
  useEffect(()=>{ref.current?.showModal();},[]);
  const blocking=!!onAgree;
  const [open,setOpen]=useState(false);
  return (
    <dialog ref={ref} className="modal notice-dialog" aria-labelledby="notice-title"
      onCancel={event=>{if(blocking)event.preventDefault();else onClose?.();}}>
      <h2 id="notice-title">{tr('반가워요! 시작하기 전에 잠깐만요','Welcome! One moment before you start')}</h2>
      <p className="modal-lead">{tr('BSTOM은 AI 친구 셋(민트·보라·핑크)과 아이디어를 키워 가는 곳이에요.','BSTOM is where you grow ideas with three AI friends (Mint, Violet and Pink).')}</p>
      {/* First look: only the cookie. What is kept and who sees it sits behind 자세히 보기. */}
      <p className="notice-cookie"><Cookie size={18} aria-hidden="true" />{tr('가입 없이 쓸 수 있게, 이 브라우저를 쿠키로 1년 동안 기억해요. 쿠키를 지우면 처음부터 새로 시작해요.','So you can use it without signing up, a cookie remembers this browser for one year. Clearing cookies starts you fresh.')}</p>
      <button type="button" className="notice-more" aria-expanded={open} aria-controls="notice-details" onClick={()=>setOpen(v=>!v)}>
        {open?tr('간단히 보기','Show less'):tr('자세히 보기','Show details')}<ChevronDown size={15} className={open?'is-open':''} aria-hidden="true" />
      </button>
      <ul id="notice-details" className="notice-list" hidden={!open}>
        <li><strong>{tr('쿠키로 기억하는 것','What the cookie remembers')}</strong>{tr('다시 와도 대화가 이어지고 친구들이 지난 이야기를 떠올려요. 방문 횟수도 함께 세요.','When you come back, your chats continue and the friends recall past talks. It also counts your visits.')}</li>
        <li><strong>{tr('로그인은 선택이에요','Signing in is optional')}</strong>{tr('구글로 로그인하면 이메일 주소와 구글 계정 번호를 저장해요. 다른 기기에서 같은 대화를 여는 데만 쓰고, 프로필에서 언제든 지울 수 있어요.','If you sign in with Google, we store your e-mail address and Google account number, only to open the same chats on your other devices. You can remove them in your profile at any time.')}</li>
        <li><strong>{tr('대화는 이렇게 쓰여요','How chats are used')}</strong>{tr('나눈 대화는 BSTOM 서버에 저장되고, 친구들의 말을 만들 때 AI 서비스(OpenRouter)를 거쳐요.','Chats are stored on the BSTOM server and pass through an AI service (OpenRouter) to write the friends’ lines.')}</li>
        <li><strong>{tr('더 좋아지도록','To make it better')}</strong>{tr('운영자가 서비스를 다듬기 위해 대화 내용과 접속 기기 종류, IP 주소를 볼 수 있어요. IP 주소는 따로 저장하지 않아요.','To improve the service, the operator can see chat contents, your device type and IP address. The IP address is not stored.')}</li>
        <li><strong>{tr('지운 대화','Deleted chats')}</strong>{tr('목록에서 지워도 서버 기록에는 남아 있을 수 있어요.','A chat deleted from your list may remain in the server records.')}</li>
        <li><strong>{tr('한 가지 부탁','One request')}</strong>{tr('이름·연락처·비밀번호 같은 개인정보는 적지 않는 게 안전해요.','It is safer not to write personal details such as names, contacts or passwords.')}</li>
        <li><a href="/privacy" target="_blank" rel="noreferrer">{tr('개인정보처리방침 읽기','Read the privacy policy')}</a></li>
      </ul>
      {blocking
        ?<><Button variant="primary" className="notice-agree" onClick={onAgree}>{tr('좋아요, 시작할게요','OK, let’s start')}</Button>
          <p className="notice-foot">{tr('시작하면 위 내용에 동의하는 거예요(자세히 보기 포함). 원하지 않으면 그냥 창을 닫으면 돼요.','Starting means you agree to the above (including the details). If you don’t, just close the window.')}</p></>
        :<Button variant="primary" className="notice-agree" onClick={onClose}>{tr('확인','OK')}</Button>}
    </dialog>
  );
}
