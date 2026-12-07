import {useEffect,useRef} from 'react';
import {Button} from './ui';

/** Bump when the notice text changes, so everyone sees and agrees to the new wording once. */
export const NOTICE_VERSION='2026-12-07';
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
  return (
    <dialog ref={ref} className="modal notice-dialog" aria-labelledby="notice-title"
      onCancel={event=>{if(blocking)event.preventDefault();else onClose?.();}}>
      <h2 id="notice-title">BSTOM을 쓰기 전에</h2>
      <p className="modal-lead">BSTOM은 AI 친구 셋(민트·보라·핑크)과 수다 떨듯 아이디어를 나누는 브레인스토밍 공간이에요. 친구들은 맞장구만 치지 않고 저마다 자기 생각을 말해요.</p>
      <ul className="notice-list">
        <li>대화 내용은 이 서버에 저장되고, AI 친구의 말을 만들기 위해 외부 AI 서비스(OpenRouter)로 보내져요.</li>
        <li>운영자는 서비스를 살펴보려고 대화 내용, 접속 기기 종류, IP 주소를 볼 수 있어요. IP 주소는 저장하지 않아요.</li>
        <li>로그인 대신 이 브라우저를 쿠키로 1년 동안 기억하고, 몇 번 방문했는지 세요. 쿠키를 지우면 새 방문자가 돼요.</li>
        <li>목록에서 지운 대화도 서버 보관함에 남을 수 있어요.</li>
        <li>이름·연락처·비밀번호 같은 개인정보는 적지 마세요.</li>
      </ul>
      {blocking
        ?<><Button variant="primary" className="notice-agree" onClick={onAgree}>동의하고 시작하기</Button>
          <p className="notice-foot">동의하지 않으면 이 창을 닫고 나가 주세요.</p></>
        :<Button variant="primary" className="notice-agree" onClick={onClose}>확인</Button>}
    </dialog>
  );
}
