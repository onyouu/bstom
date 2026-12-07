import {useEffect,useRef,useState} from 'react';
import {ChevronDown,Cookie} from 'lucide-react';
import {Button} from './ui';

/** Bump when the notice text changes, so everyone sees and agrees to the new wording once. */
export const NOTICE_VERSION='2026-12-07b';  // b: friendlier wording, friends now remember earlier talks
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
      <h2 id="notice-title">반가워요! 시작하기 전에 잠깐만요</h2>
      <p className="modal-lead">BSTOM은 AI 친구 셋(민트·보라·핑크)과 아이디어를 키워 가는 곳이에요.</p>
      {/* First look: only the cookie. What is kept and who sees it sits behind 자세히 보기. */}
      <p className="notice-cookie"><Cookie size={18} aria-hidden="true" />가입 없이 쓸 수 있게, 이 브라우저를 쿠키로 1년 동안 기억해요. 쿠키를 지우면 처음부터 새로 시작해요.</p>
      <button type="button" className="notice-more" aria-expanded={open} aria-controls="notice-details" onClick={()=>setOpen(v=>!v)}>
        {open?'간단히 보기':'자세히 보기'}<ChevronDown size={15} className={open?'is-open':''} aria-hidden="true" />
      </button>
      <ul id="notice-details" className="notice-list" hidden={!open}>
        <li><strong>쿠키로 기억하는 것</strong>다시 와도 대화가 이어지고 친구들이 지난 이야기를 떠올려요. 방문 횟수도 함께 세요.</li>
        <li><strong>대화는 이렇게 쓰여요</strong>나눈 대화는 BSTOM 서버에 저장되고, 친구들의 말을 만들 때 AI 서비스(OpenRouter)를 거쳐요.</li>
        <li><strong>더 좋아지도록</strong>운영자가 서비스를 다듬기 위해 대화 내용과 접속 기기 종류, IP 주소를 볼 수 있어요. IP 주소는 따로 저장하지 않아요.</li>
        <li><strong>지운 대화</strong>목록에서 지워도 서버 기록에는 남아 있을 수 있어요.</li>
        <li><strong>한 가지 부탁</strong>이름·연락처·비밀번호 같은 개인정보는 적지 않는 게 안전해요.</li>
      </ul>
      {blocking
        ?<><Button variant="primary" className="notice-agree" onClick={onAgree}>좋아요, 시작할게요</Button>
          <p className="notice-foot">시작하면 위 내용에 동의하는 거예요(자세히 보기 포함). 원하지 않으면 그냥 창을 닫으면 돼요.</p></>
        :<Button variant="primary" className="notice-agree" onClick={onClose}>확인</Button>}
    </dialog>
  );
}
