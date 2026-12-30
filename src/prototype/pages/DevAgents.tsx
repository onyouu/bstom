import {useEffect,useState} from 'react';
import {Bot} from 'lucide-react';
import {request,errorText} from '../data/engine';
import {Button,Card} from '../components/ui';

type Answer='useful'|'partly'|'not_useful';
type Review={at:number;table:string;agent:string;topic:string;owner:Answer|null;owner_words:string;liked:string;missing:string};
type DoorView={owners:Record<Answer,number>;reviews:Review[];limit:number;spent:number;remaining:number|null;reached:boolean;since:number;today:number;per_day:number};

const ANSWER:Record<Answer,string>={useful:'도움 됨',partly:'조금 도움 됨',not_useful:'도움 안 됨'};
const CHIP:Record<Answer,string>={useful:'good',partly:'idea',not_useful:'bug'};

/** The door for other people's AI assistants (bstom/agentdoor.py): its own budget, closed at 0, and the
 * reviews they brought back. What the owner said and what the assistant thinks are shown apart. */
export function AgentPanel({tick,onTable}:{tick:number;onTable:(id:string)=>void}){
  const [view,setView]=useState<DoorView|null>(null);
  const [limit,setLimit]=useState('');
  const [message,setMessage]=useState('');
  useEffect(()=>{
    let gone=false;
    request<DoorView>('/api/dev/agents').then(d=>{if(!gone){setView(d);setLimit(l=>l||String(d.limit));}}).catch(()=>{});
    return()=>{gone=true;};
  },[tick]);
  if(!view)return null;
  const save=async(value:number,reset=false)=>{
    try{const d=await request<DoorView>('/api/dev/agents',{limit:value,reset},'PUT');setView(d);setLimit(String(d.limit));
      setMessage(reset?'AI 손님이 쓴 금액을 0으로 되돌렸어요.':d.limit>0?`AI 손님 예산을 $${d.limit}로 정했어요.`:'AI 손님을 받지 않아요.');}
    catch(err){setMessage(errorText(err));}};
  const open=!view.reached;
  return (
    <Card className="dev-card dev-credits">
      <h2><Bot size={16}/> AI 손님 <small>{open?'받는 중':'받지 않음'}</small></h2>
      {message&&<p className="dev-sub" role="status">{message}</p>}
      <p className="dev-sub">{view.limit>0?`$${view.spent.toFixed(3)} / $${view.limit} 사용${view.reached?' · 예산을 다 써서 닫혔어요':''}`:'예산이 0이라 닫혀 있어요.'} · 최근 24시간 테이블 {view.today}/{view.per_day}개</p>
      <form className="dev-credit-form" onSubmit={e=>{e.preventDefault();void save(Number(limit));}}>
        <label>AI 손님 전체 예산 (달러, 0 = 닫기)<input type="number" min={0} step="0.5" value={limit} onChange={e=>setLimit(e.target.value)}/></label>
        <Button variant="ghost">저장</Button>
        <button type="button" className="text-link" onClick={()=>void save(view.limit,true)}>쓴 금액 0으로</button>
        <span className="dev-sub">OpenClaw 같은 다른 사람의 AI 비서가 여는 테이블이에요. 방문자 예산과 따로 쓰고 방문자 수에도 넣지 않아요.</span>
      </form>
      <h3>후기 <small>{view.reviews.length}개 · 주인의 답: {(Object.keys(ANSWER) as Answer[]).map(a=>`${ANSWER[a]} ${view.owners[a]}`).join(' · ')}</small></h3>
      {view.reviews.length?<ul className="dev-notes">
        {view.reviews.map(r=>(
          <li key={r.table} className="dev-note">
            <div className="dev-note-head">
              <span className={`dev-chip is-${r.owner?CHIP[r.owner]:'other'}`}>{r.owner?ANSWER[r.owner]:'주인 답 없음'}</span>
              <b>{r.topic||'(주제 없음)'}</b>
              <time>{new Date(r.at*1000).toLocaleString('ko-KR',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'})}</time>
            </div>
            {r.owner_words&&<p><b>주인</b> {r.owner_words}</p>}
            {r.liked&&<p><b>AI 비서가 좋다고 한 점</b> {r.liked}</p>}
            {r.missing&&<p><b>AI 비서가 아쉽다고 한 점</b> {r.missing}</p>}
            <div className="dev-note-actions"><button type="button" className="text-link" onClick={()=>onTable(r.table)}>이 대화 보기</button></div>
          </li>))}
      </ul>:<p className="dev-empty">아직 받은 후기가 없어요.</p>}
    </Card>
  );
}
