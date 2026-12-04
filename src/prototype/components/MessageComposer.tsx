import {useState} from 'react';
import {InputField} from './InputField';
export function MessageComposer({
  onSend,
  disabled=false,
  placeholder='메시지 입력',
}: {
  onSend: (text: string) => void|boolean|Promise<boolean>;
  disabled?:boolean;
  placeholder?:string;
}) {
  const [text, setText] = useState("");
  const [sending,setSending]=useState(false);
  async function send() {
    if (!text.trim()||sending||disabled) return;
    const draft=text.trim();setSending(true);
    try{if(await onSend(draft)!==false)setText(current=>current.trim()===draft?'':current);}
    finally{setSending(false);}
  }
  return (
    <div className="composer-area">
      <InputField id="message-input" value={text} onChange={setText} onSubmit={()=>void send()}
        label="내 생각 입력" placeholder={placeholder} maxLength={2000} submitLabel="메시지 보내기" disabled={disabled} sending={sending}/>
    </div>
  );
}
