import {useEffect,useState,type FormEvent} from 'react';
import {Coins,Ticket,Copy} from 'lucide-react';
import {request,errorText} from '../data/engine';
import {Button,Card} from '../components/ui';

type Coupon={code:string;credits:number;max_uses:number;uses:number;expires:number|null;created:number;note:string;disabled:boolean;welcome?:boolean};
type WalletRow={visitor:string;name:string;remaining:number;grant:number;grant_left:number;bonus:number;lines:number;last_used?:number|null};
type Cycle='day'|'month';
type CapCycle='total'|'day'|'month';
type SpendCapView={limit:number;cycle:CapCycle;spent:number;remaining:number|null;reached:boolean;since:number};
type CreditAdmin={enabled:boolean;grant:number;cycle:Cycle;local_free:boolean;per_line:number;coupons:Coupon[];wallets:WalletRow[];spend_cap?:SpendCapView};

const date=(s?:number|null)=>s?new Date(s*1000).toLocaleDateString('ko-KR',{year:'2-digit',month:'numeric',day:'numeric'}):'무기한';
const errorOf=(e:unknown)=>{const code=(e as {code?:string})?.code||'';return ({coupon_code_invalid:'코드는 영문·숫자 4~32자로 정해 주세요.',coupon_code_taken:'이미 있는 코드예요.'} as Record<string,string>)[code]||errorText(e);};

/** Credits and coupons: the grant per day or month, making and stopping coupons, and each visitor's wallet. */
export function CreditPanel({tick}:{tick:number}){
  const [data,setData]=useState<CreditAdmin|null>(null);
  const [reload,setReload]=useState(0);
  const [amount,setAmount]=useState('');
  const [cycle,setCycle]=useState<Cycle|''>('');
  const [form,setForm]=useState({credits:'100',max_uses:'1',expires_days:'0',note:'',code:''});
  const [forFirst,setForFirst]=useState(false);
  const [made,setMade]=useState<Coupon|null>(null);
  const [message,setMessage]=useState('');
  const [grant,setGrant]=useState<Record<string,string>>({});
  const [capLimit,setCapLimit]=useState('');
  const [capCycle,setCapCycle]=useState<CapCycle|''>('');
  useEffect(()=>{
    let gone=false;
    request<CreditAdmin>('/api/dev/credits').then(d=>{if(!gone){setData(d);setAmount(m=>m||String(d.grant));setCycle(c=>c||d.cycle);if(d.spend_cap){setCapLimit(m=>m||String(d.spend_cap!.limit));setCapCycle(c=>c||d.spend_cap!.cycle);}}}).catch(()=>{});
    return()=>{gone=true;};
  },[tick,reload]);
  if(!data)return null;
  const refresh=()=>setReload(n=>n+1);
  const saveGrant=async(e:FormEvent)=>{e.preventDefault();
    try{const r=await request<{grant:number;cycle:Cycle}>('/api/dev/credits/config',{grant:Number(amount),cycle:cycle||data.cycle},'PUT');
      setMessage(`기본 크레딧을 ${r.cycle==='day'?'하루':'한 달'} ${r.grant}로 바꿨어요.`);refresh();}
    catch(err){setMessage(errorOf(err));}};
  const saveCap=async(reset:boolean)=>{
    try{const r=await request<SpendCapView>('/api/dev/spend-cap',{limit:Number(capLimit),cycle:capCycle||data.spend_cap?.cycle,reset},'PUT');
      setMessage(reset?'지출 누계를 0으로 되돌렸어요.':r.limit>0?`방문자 전체 지출 한도를 ${'$'}${r.limit}로 바꿨어요.`:'방문자 전체 지출 한도를 껐어요.');refresh();}
    catch(err){setMessage(errorOf(err));}};
  const makeCoupon=async(e:FormEvent)=>{e.preventDefault();
    try{const c=await request<Coupon>('/api/dev/coupons',{credits:Number(form.credits),max_uses:Number(form.max_uses),
      expires_days:Number(form.expires_days),note:form.note,code:form.code,welcome:forFirst});setMade(c);setForFirst(false);setMessage('');setForm(f=>({...f,note:'',code:''}));refresh();}
    catch(err){setMessage(errorOf(err));}};
  const stop=async(code:string)=>{try{await request(`/api/dev/coupons/${encodeURIComponent(code)}/disable`,{});refresh();}catch(err){setMessage(errorOf(err));}};
  const give=async(visitor:string)=>{const n=Number(grant[visitor]);if(!n)return;
    try{await request('/api/dev/credits/grant',{visitor,credits:n});setGrant(g=>({...g,[visitor]:''}));setMessage(`${n>0?'+':''}${n} 크레딧을 반영했어요.`);refresh();}
    catch(err){setMessage(errorOf(err));}};
  const field=(key:keyof typeof form,label:string,props:Record<string,unknown>={})=>(
    <label>{label}<input value={form[key]} onChange={e=>setForm(f=>({...f,[key]:e.target.value}))} {...props}/></label>);
  return (
    <Card className="dev-card dev-credits">
      <h2><Coins size={16}/> 크레딧 · 쿠폰 <small>친구 한 마디 = {data.per_line} 크레딧{data.local_free?' · 이 PC는 무료':''}{data.enabled?'':' · 꺼져 있음'}</small></h2>
      {message&&<p className="dev-sub" role="status">{message}</p>}
      <form className="dev-credit-form" onSubmit={saveGrant}>
        <label>모든 방문자의 기본 크레딧<input type="number" min={0} value={amount} onChange={e=>setAmount(e.target.value)}/></label>
        <label>채워지는 주기<select value={cycle||data.cycle} onChange={e=>setCycle(e.target.value as Cycle)}>
          <option value="day">매일</option><option value="month">매달</option></select></label>
        <Button variant="ghost">저장</Button>
        <span className="dev-sub">{(cycle||data.cycle)==='day'?'매일 밤 12시':'매달 1일'}(한국 시간)에 다시 채워지고, 남은 양은 넘어가지 않아요.</span>
      </form>
      {data.spend_cap&&<>
      <h3>방문자 전체 지출 한도</h3>
      <p className="dev-sub">{data.spend_cap.limit>0
        ?`${'$'}${data.spend_cap.spent.toFixed(3)} / ${'$'}${data.spend_cap.limit} 사용${data.spend_cap.reached?' · 한도에 닿아 방문자 대화가 멈춰 있어요':` · ${'$'}${(data.spend_cap.remaining??0).toFixed(3)} 남음`} · ${date(data.spend_cap.since)}부터`
        :`꺼져 있음 · 지금까지 ${'$'}${data.spend_cap.spent.toFixed(3)} 사용`}</p>
      <form className="dev-credit-form" onSubmit={e=>{e.preventDefault();void saveCap(false);}}>
        <label>한도 (달러, 0 = 없음)<input type="number" min={0} step="0.5" value={capLimit} onChange={e=>setCapLimit(e.target.value)}/></label>
        <label>다시 0부터 세는 주기<select value={capCycle||data.spend_cap.cycle} onChange={e=>setCapCycle(e.target.value as CapCycle)}>
          <option value="total">안 함 (누적)</option><option value="day">매일</option><option value="month">매달</option></select></label>
        <Button variant="ghost">저장</Button>
        <button type="button" className="text-link" onClick={()=>void saveCap(true)}>누계 0으로</button>
        <span className="dev-sub">방문자 테이블의 실제 AI 비용을 모두 더해요. 한도에 닿으면 모든 방문자의 친구들이 멈춰요. 내 PC와 개발자 브라우저는 세지 않아요.</span>
      </form></>}
      <h3><Ticket size={15}/> 쿠폰 만들기</h3>
      <form className="dev-credit-form" onSubmit={makeCoupon}>
        {field('credits','크레딧',{type:'number',min:1,required:true})}
        {field('max_uses','사용 인원 (0 = 제한 없음)',{type:'number',min:0})}
        {field('expires_days','유효 기간 일수 (0 = 무기한)',{type:'number',min:0})}
        {field('note','메모',{maxLength:80,placeholder:'예: 1차 테스터'})}
        {field('code','코드 (비우면 자동)',{maxLength:32,placeholder:'WELCOME2026'})}
        <label className="dev-check"><input type="checkbox" checked={forFirst} onChange={e=>setForFirst(e.target.checked)}/> 첫 방문 선물로 쓰기 (지금부터 처음 오는 사람에게 창으로 보여 줘요. 한 사람에 한 번)</label>
        <Button variant="primary">쿠폰 만들기</Button>
      </form>
      {made&&<p className="dev-coupon-made">새 쿠폰 <b>{made.code}</b> · {made.credits} 크레딧
        <button type="button" className="text-link" onClick={()=>void navigator.clipboard?.writeText(made.code)}><Copy size={13}/> 복사</button></p>}
      {!!data.coupons.length&&<table className="dev-table">
        <thead><tr><th>코드</th><th>크레딧</th><th>사용</th><th>만료</th><th>메모</th><th/></tr></thead>
        <tbody>{data.coupons.map(c=>(
          <tr key={c.code} className={c.disabled?'is-off':''}>
            <td><code>{c.code}</code></td><td>{c.credits}</td><td>{c.uses}/{c.max_uses||'∞'}</td><td>{date(c.expires)}</td><td>{c.welcome&&<b>첫 방문 </b>}{c.note}</td>
            <td>{c.disabled?'중지됨':<button type="button" className="text-link" onClick={()=>void stop(c.code)}>사용 중지</button>}</td>
          </tr>))}</tbody>
      </table>}
      <h3>방문자 지갑 <small>{data.wallets.length}명</small></h3>
      {!data.wallets.length&&<p className="dev-empty">아직 크레딧을 쓴 방문자가 없어요.</p>}
      {!!data.wallets.length&&<table className="dev-table">
        <thead><tr><th>방문자</th><th>남음</th><th>기본</th><th>쿠폰</th><th>쓴 줄</th><th>지급 / 회수</th></tr></thead>
        <tbody>{data.wallets.map(w=>(
          <tr key={w.visitor}>
            <td>{w.name||`방문자 ${w.visitor.slice(0,4)}`}</td><td><b>{w.remaining}</b></td><td>{w.grant_left}/{w.grant}</td><td>{w.bonus}</td><td>{w.lines}</td>
            <td className="dev-grant"><input type="number" aria-label="지급할 크레딧 (음수는 회수)" value={grant[w.visitor]||''} placeholder="+50"
              onChange={e=>setGrant(g=>({...g,[w.visitor]:e.target.value}))}/><button type="button" className="text-link" onClick={()=>void give(w.visitor)}>반영</button></td>
          </tr>))}</tbody>
      </table>}
    </Card>
  );
}
