import {useEffect,useRef} from 'react';
import {Cookie} from 'lucide-react';
import {Button} from './ui';
import { tr } from '../i18n';

/** What BSTOM is and what happens to what you type. Opens only when asked for: from the line under the start box
 *  or from the profile. Nothing stands between a first visit and the first topic. */
export function NoticeDialog({onClose}:{onClose:()=>void}){
  const ref=useRef<HTMLDialogElement>(null);
  // Opening focuses the link near the end, which on a phone scrolls past the text; start at the top.
  useEffect(()=>{ref.current?.showModal();ref.current?.scrollTo(0,0);},[]);
  return (
    <dialog ref={ref} className="modal notice-dialog" aria-labelledby="notice-title" onCancel={()=>onClose()}>
      <h2 id="notice-title">{tr('BSTOM 이용 안내','About BSTOM')}</h2>
      <p className="modal-lead">{tr('BSTOM은 AI 친구 셋(민트·보라·핑크)과 아이디어를 키워 가는 곳이에요.','BSTOM is where you grow ideas with three AI friends (Mint, Violet and Pink).')}</p>
      <p className="notice-cookie"><Cookie size={18} aria-hidden="true" />{tr('가입 없이 쓸 수 있게, 이 브라우저를 쿠키로 1년 동안 기억해요. 쿠키를 지우면 처음부터 새로 시작해요.','So you can use it without signing up, a cookie remembers this browser for one year. Clearing cookies starts you fresh.')}</p>
      <ul className="notice-list">
        <li><strong>{tr('쿠키로 기억하는 것','What the cookie remembers')}</strong>{tr('다시 와도 대화가 이어지고 친구들이 지난 이야기를 떠올려요. 방문 횟수도 함께 세요.','When you come back, your chats continue and the friends recall past talks. It also counts your visits.')}</li>
        <li><strong>{tr('로그인은 선택이에요','Signing in is optional')}</strong>{tr('구글로 로그인하면 이메일 주소와 구글 계정 번호를 저장해요. 다른 기기에서 같은 대화를 여는 데만 쓰고, 프로필에서 언제든 지울 수 있어요.','If you sign in with Google, we store your e-mail address and Google account number, only to open the same chats on your other devices. You can remove them in your profile at any time.')}</li>
        <li><strong>{tr('대화는 이렇게 쓰여요','How chats are used')}</strong>{tr('나눈 대화는 BSTOM 서버에 저장되고, 친구들의 말을 만들 때 AI 서비스(OpenRouter)를 거쳐요.','Chats are stored on the BSTOM server and pass through an AI service (OpenRouter) to write the friends’ lines.')}</li>
        <li><strong>{tr('더 좋아지도록','To make it better')}</strong>{tr('운영자가 서비스를 다듬기 위해 대화 내용과 접속 기기 종류, IP 주소를 볼 수 있어요. IP 주소는 따로 저장하지 않아요.','To improve the service, the operator can see chat contents, your device type and IP address. The IP address is not stored.')}</li>
        <li><strong>{tr('지운 대화','Deleted chats')}</strong>{tr('목록에서 지워도 서버 기록에는 남아 있을 수 있어요.','A chat deleted from your list may remain in the server records.')}</li>
        <li><strong>{tr('한 가지 부탁','One request')}</strong>{tr('이름·연락처·비밀번호 같은 개인정보는 적지 않는 게 안전해요.','It is safer not to write personal details such as names, contacts or passwords.')}</li>
        <li><a href="/privacy" target="_blank" rel="noreferrer">{tr('개인정보처리방침 읽기','Read the privacy policy')}</a></li>
      </ul>
      <Button variant="primary" className="notice-agree" onClick={onClose}>{tr('확인','OK')}</Button>
    </dialog>
  );
}
