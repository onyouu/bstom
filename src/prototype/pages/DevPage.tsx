import {useEffect,useState} from 'react';
import {RefreshCw,Ruler,Smartphone,Globe,Wallet,MessageSquareHeart,Activity,Milestone} from 'lucide-react';
import {request,EngineError} from '../data/engine';
import {Button,Card} from '../components/ui';
import {PageHeading} from './Pages';
import {CreditPanel} from './DevCredits';
import {AgentPanel} from './DevAgents';
import {DevTimeline} from './DevTimeline';

type Visitor={id:string;name:string;ip:string;device:string;first_seen:number;last_seen:number;online:boolean;visits:number;days:number;developer?:boolean;account?:boolean;consent?:{version:string;at:number}};
type Stats={visitors:number;consented:number;returning:number;return_rate:number;multi_day:number;today:number;week:number;visits:number};
type Table={id:string;topic:string;mode:string;status:string;source:string;visitor:string|null;user_name:string;
  messages:number;user_lines:number;watching:number;visible?:number;calls?:number;cost?:number|null;unused_cost?:number|null;pause_reason?:string|null;phase?:string|null;quiet_reason?:string|null;created:number;updated_at:number};
type Overview={now:number;visitors:Visitor[];tables:Table[];stats?:Stats;share:{open:boolean;tables:number;max_tables:number}};
type Usage={available:boolean;reason?:string;limit?:number|null;used?:number;remaining?:number|null;resets?:string|null;
  today?:number;week?:number;month?:number;checked_at:number;open_table_calls:number};
type Line={id:string;speaker:string;name:string;text:string;timestamp:number};
type Outlook={yardstick:string;firmness:number;openness:number};
type Talk={id:string;topic:string;status:string;user_name?:string;visitor?:string|null;messages:Line[];agents?:{id:string;name:string;outlook?:Outlook}[]};

const STATUS:Record<string,string>={running:'진행 중',paused:'일시정지',ended:'끝남',archived:'보관됨',created:'준비 중'};
const LIVE=new Set(['running','paused','created']);
function ago(now:number,then:number){
  const s=Math.max(0,now-then);
  if(s<60)return '방금';
  if(s<3600)return `${Math.floor(s/60)}분 전`;
  if(s<86400)return `${Math.floor(s/3600)}시간 전`;
  return new Date(then*1000).toLocaleString('ko-KR',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'});
}
const who=(t:{user_name?:string;visitor?:string|null;source?:string})=>
  t.source==='agent'?`AI 손님 ${t.user_name||''}`.trim():t.user_name||(t.visitor?`방문자 ${t.visitor.slice(0,4)}`:t.source==='share'?'방문자':'이 PC');

export function DevPage(){
  const [view,setView]=useState<Overview|null>(null);
  const [locked,setLocked]=useState(false);
  const [failed,setFailed]=useState(false);
  const [picked,setPicked]=useState<string|null>(null);
  const [person,setPerson]=useState<string|null>(null);
  const [talk,setTalk]=useState<Talk|null>(null);
  const [tick,setTick]=useState(0);
  const [usage,setUsage]=useState<Usage|null>(null);
  const [usageTick,setUsageTick]=useState(0);
  const [section,setSection]=useState<'ops'|'timeline'>(()=>sessionStorage.getItem('bstom.devSection')==='timeline'?'timeline':'ops');
  const pick=(next:'ops'|'timeline')=>{setSection(next);sessionStorage.setItem('bstom.devSection',next);};

  useEffect(()=>{
    let gone=false;
    const load=(fresh=false)=>request<Usage>(`/api/dev/usage${fresh?'?fresh=true':''}`)
      .then(data=>{if(!gone)setUsage(data);}).catch(()=>{});
    load(usageTick>0);
    const id=setInterval(()=>load(),60000);
    return()=>{gone=true;clearInterval(id);};
  },[usageTick,tick]);

  useEffect(()=>{
    let gone=false;
    const load=()=>request<Overview>('/api/dev/overview')
      .then(data=>{if(!gone){setView(data);setLocked(false);setFailed(false);}})
      .catch(error=>{if(gone)return;if(error instanceof EngineError&&error.code==='developer_only')setLocked(true);else setFailed(true);});
    load();
    const id=setInterval(load,5000);
    return()=>{gone=true;clearInterval(id);};
  },[tick]);

  useEffect(()=>{
    if(!picked||locked){setTalk(null);return;}
    let gone=false,timer:ReturnType<typeof setTimeout>|undefined;
    const load=()=>request<Talk>(`/api/dev/sessions/${picked}`)
      .then(data=>{if(gone)return;setTalk(data);if(LIVE.has(data.status))timer=setTimeout(load,4000);})
      .catch(()=>{if(!gone)setTalk(null);});
    load();
    return()=>{gone=true;clearTimeout(timer);};
  },[picked,locked]);

  if(locked)return (
    <div className="page dev-page"><PageHeading eyebrow="개발자" title="개발자 모드" description="운영자 구글 계정으로 로그인하면 열려요."/></div>);
  const now=view?.now||Date.now()/1000;
  const tables=(view?.tables||[]).filter(t=>!person||t.visitor===person);
  const online=view?.visitors.filter(v=>v.online).length||0;
  const live=view?.tables.filter(t=>LIVE.has(t.status)).length||0;
  return (
    <div className="page dev-page">
      <PageHeading eyebrow="개발자" title="개발자 모드" description="지금 BSTOM을 누가 어디서 쓰고 있고, 무슨 이야기를 하는지 봐요."/>
      <div className="dev-sections" role="tablist" aria-label="개발자 모드 보기">
        <button type="button" role="tab" aria-selected={section==='ops'} onClick={()=>pick('ops')}><Activity size={15}/> 운영 현황</button>
        <button type="button" role="tab" aria-selected={section==='timeline'} onClick={()=>pick('timeline')}><Milestone size={15}/> 개발 타임라인</button>
      </div>
      {section==='timeline'?<DevTimeline/>:<>
      <div className="dev-toolbar">
        <span className="dev-refresh">{failed?'서버에 연결하지 못했어요. 잠시 후 다시 시도해요.':'5초마다 새로고침'}</span>
        <Button variant="ghost" onClick={()=>setTick(n=>n+1)}><RefreshCw size={15}/> 새로고침</Button>
      </div>
      <div className="stats-grid dev-stats">
        <Card><strong>{online}</strong><span>지금 접속 중</span></Card>
        <Card><strong>{live}</strong><span>진행 중인 테이블</span></Card>
        <Card><strong>{view?(view.share.max_tables?`${view.share.tables}/${view.share.max_tables}`:`${view.share.tables}`):'-'}</strong><span>{view&&!view.share.max_tables?'서버 켠 뒤 방문자 테이블 (제한 없음)':'방문자 테이블 사용량'}</span></Card>
      </div>
      {view?.stats&&<div className="stats-grid dev-stats dev-return" aria-label="재방문 통계 (내 방문 제외)">
        <Card><strong>{view.stats.visitors}</strong><span>기억된 기기 (나 제외)</span></Card>
        <Card><strong>{view.stats.consented}</strong><span>안내에 동의한 기기</span></Card>
        <Card><strong>{view.stats.returning}</strong><span>다시 온 기기</span></Card>
        <Card><strong>{Math.round(view.stats.return_rate*100)}%</strong><span>재방문율</span></Card>
        <Card><strong>{view.stats.multi_day}</strong><span>이틀 이상 온 기기</span></Card>
        <Card><strong>{view.stats.today}</strong><span>오늘 온 기기</span></Card>
        <Card><strong>{view.stats.week}</strong><span>최근 7일</span></Card>
      </div>}
      <FeedbackPanel now={now} tick={tick} onPerson={id=>{setPerson(id);document.querySelector('.dev-grid')?.scrollIntoView({block:'start',behavior:'smooth'});}}/>
      <LengthPanel tick={tick}/>
      <UsagePanel usage={usage} now={now} onRefresh={()=>setUsageTick(n=>n+1)}/>
      <CreditPanel tick={tick}/>
      <AgentPanel tick={tick} onTable={id=>{setPerson(null);setPicked(id);document.querySelector('.dev-grid')?.scrollIntoView({block:'start',behavior:'smooth'});}}/>
      <div className="dev-grid">
        <div className="dev-col">
          <Card className="dev-card">
            <h2>방문자 <small>{view?.visitors.length||0}명</small></h2>
            {!view?.visitors.length&&<p className="dev-empty">아직 들어온 방문자가 없어요.</p>}
            <ul className="dev-list">
              {view?.visitors.map(v=>(
                <li key={v.id}>
                  <button type="button" className={`dev-row${person===v.id?' picked':''}`} aria-pressed={person===v.id}
                    onClick={()=>setPerson(p=>p===v.id?null:v.id)}>
                    <span className={`dev-dot${v.online?' on':''}`} aria-label={v.online?'접속 중':'자리 비움'}/>
                    <span className="dev-main">
                      <strong>{v.name||`이름 없음 · ${v.id.slice(0,4)}`}{v.developer&&<small className="dev-me"> 나</small>}</strong>
                      <span><Smartphone size={13}/> {v.device} <Globe size={13}/> {v.ip||'-'} · 방문 {v.visits}번 · {v.days}일{v.consent?' · 안내 동의':' · 동의 전'}{v.account?' · 로그인':''}</span>
                    </span>
                    <span className="dev-meta">{ago(now,v.last_seen)}</span>
                  </button>
                </li>
              ))}
            </ul>
          </Card>
          <Card className="dev-card">
            <h2>테이블 <small>{person?'선택한 방문자':'전체'} {tables.length}개</small>
              {person&&<button type="button" className="text-link" onClick={()=>setPerson(null)}>전체 보기</button>}</h2>
            {!tables.length&&<p className="dev-empty">테이블이 없어요.</p>}
            <ul className="dev-list">
              {tables.map(t=>(
                <li key={t.id}>
                  <button type="button" className={`dev-row${picked===t.id?' picked':''}`} aria-pressed={picked===t.id} onClick={()=>setPicked(t.id)}>
                    <span className={`dev-badge ${t.status}`}>{STATUS[t.status]||t.status}</span>
                    <span className="dev-main">
                      <strong>{t.topic||'(주제 없음)'}</strong>
                      <span>{who(t)} · 대화 {t.messages}줄 · 사용자 {t.user_lines}번{t.watching?` · 연결 ${t.watching}(보는 중 ${t.visible??t.watching})`:''}{t.calls?` · 호출 ${t.calls}`:''}{typeof t.cost==='number'?` · ${'$'}${t.cost.toFixed(3)}`:''}{t.unused_cost?` (안 쓰인 발화 ${'$'}${t.unused_cost.toFixed(3)})`:''}{t.pause_reason?` · 멈춤: ${t.pause_reason}`:''}{t.quiet_reason?` · 조용함: ${t.quiet_reason}`:''}{t.mode==='mock'?' · 연습':''}</span>
                    </span>
                    <span className="dev-meta">{ago(now,t.updated_at)}</span>
                  </button>
                </li>
              ))}
            </ul>
          </Card>
        </div>
        <Card className="dev-card dev-talk">
          {!talk?<p className="dev-empty">왼쪽에서 테이블을 고르면 대화 내용이 여기 나와요.</p>:<>
            <h2>{talk.topic}</h2>
            <p className="dev-sub">{who(talk)} · {STATUS[talk.status]||talk.status}{LIVE.has(talk.status)?' · 4초마다 새로고침':''}</p>
            {!!talk.agents?.some(a=>a.outlook?.yardstick)&&<ul className="dev-outlooks" aria-label="이번 테이블 친구들의 기준">
              {talk.agents.filter(a=>a.outlook?.yardstick).map(a=>(
                <li key={a.id}><b>{a.name}</b><span>{a.outlook!.yardstick}</span>
                  <span className="dev-dials">고집 <meter min={0} max={1} value={a.outlook!.firmness}/> {a.outlook!.firmness.toFixed(2)}
                    {' · '}엉뚱함 수용 <meter min={0} max={1} value={a.outlook!.openness}/> {a.outlook!.openness.toFixed(2)}</span></li>
              ))}
            </ul>}
            <ol className="dev-lines">
              {talk.messages.filter(m=>m.text).map(m=>(
                <li key={m.id} className={m.speaker==='user'?'user':''}>
                  <b>{m.speaker==='user'?(talk.user_name||'사용자'):m.name}</b>
                  <span>{m.text}</span>
                  <time>{new Date(m.timestamp*1000).toLocaleTimeString('ko-KR',{hour:'2-digit',minute:'2-digit'})}</time>
                </li>
              ))}
            </ol>
            {!talk.messages.some(m=>m.text)&&<p className="dev-empty">아직 대화가 없어요.</p>}
          </>}
        </Card>
      </div>
      </>}
    </div>
  );
}

const usd=(value?:number|null)=>value==null?'-':`$${value.toFixed(2)}`;
const USAGE_WHY:Record<string,string>={no_key:'이 서버에 OpenRouter 키가 없어요.',unreachable:'OpenRouter에 연결하지 못했어요.'};

/** What the server's OpenRouter key has spent. When the limit runs out the friends stop talking. */
function UsagePanel({usage,now,onRefresh}:{usage:Usage|null;now:number;onRefresh:()=>void}){
  if(!usage)return null;
  const heading=<h2><Wallet size={16}/> API 사용량 <small>OpenRouter · {usage.checked_at?ago(now,usage.checked_at):''}</small>
    <button type="button" className="text-link" onClick={onRefresh}>지금 확인</button></h2>;
  if(!usage.available)return <Card className="dev-card dev-usage">{heading}<p className="dev-empty">{USAGE_WHY[usage.reason||'']||`사용량을 가져오지 못했어요 (${usage.reason}).`}</p></Card>;
  const limited=usage.limit!=null&&usage.remaining!=null;
  const left=limited?usage.remaining!/usage.limit!:1;
  const low=limited&&(left<.2||usage.remaining!<10);
  return (
    <Card className={`dev-card dev-usage${low?' is-low':''}`}>
      {heading}
      {limited&&<div className="dev-budget">
        <span><strong>{usd(usage.remaining)}</strong> 남음 / 한도 {usd(usage.limit)}</span>
        <meter min={0} max={usage.limit!} low={usage.limit!*.2} high={usage.limit!*.5} optimum={usage.limit!} value={usage.remaining!} aria-label="남은 한도"/>
        {low&&<p className="dev-error" role="alert">한도가 얼마 안 남았어요. 다 쓰면 친구들이 말을 못 해요. OpenRouter 키 설정에서 한도를 올려 주세요.</p>}
      </div>}
      <div className="stats-grid dev-stats">
        <Card><strong>{usd(usage.today)}</strong><span>오늘 (UTC 기준)</span></Card>
        <Card><strong>{usd(usage.week)}</strong><span>이번 주</span></Card>
        <Card><strong>{usd(usage.month)}</strong><span>이번 달</span></Card>
        <Card><strong>{usd(usage.used)}</strong><span>이 키로 쓴 전체</span></Card>
        <Card><strong>{usage.open_table_calls}</strong><span>열린 테이블의 모델 호출</span></Card>
      </div>
      <p className="dev-sub">OpenRouter의 하루는 한국 시간 오전 9시에 바뀌어요. 1분마다 다시 확인해요.</p>
    </Card>
  );
}

type LengthCount={short:number;right:number;long:number};
type LengthView={friends:LengthCount;user:LengthCount;modes:Record<string,Record<keyof LengthCount,{count:number;lines:number|null}>>};
const LENGTH:[keyof LengthCount,string][]=[['short','짧았어요'],['right','딱 좋아요'],['long','길었어요']];
const MODE:[string,string][]=[['deep','파고들기'],['balanced','적당히'],['wild','마음껏']];

/** What people said about the length of talks the friends ended, per mode, with how long those talks ran. */
function LengthPanel({tick}:{tick:number}){
  const [view,setView]=useState<LengthView|null>(null);
  useEffect(()=>{
    let gone=false;
    const load=()=>request<LengthView>('/api/dev/length').then(data=>{if(!gone)setView(data);}).catch(()=>{});
    load();
    const id=setInterval(load,30000);
    return()=>{gone=true;clearInterval(id);};
  },[tick]);
  if(!view)return null;
  const sum=(c:LengthCount)=>c.short+c.right+c.long;
  const rows=MODE.filter(([id])=>view.modes[id]);
  return (
    <Card className="dev-card dev-length">
      <h2><Ruler size={16}/> 대화 길이 <small>친구들이 끝낸 대화 {sum(view.friends)}개의 답</small></h2>
      {rows.length?<table>
        <thead><tr><th scope="col">모드</th>{LENGTH.map(([id,name])=><th key={id} scope="col">{name}</th>)}</tr></thead>
        <tbody>{rows.map(([id,name])=><tr key={id}><th scope="row">{name}</th>{LENGTH.map(([answer])=>{
          const cell=view.modes[id][answer];
          return <td key={answer}><b>{cell.count}</b>{cell.lines!=null&&<small> 평균 {cell.lines}줄</small>}</td>;})}</tr>)}</tbody>
      </table>:<p className="dev-empty">아직 받은 답이 없어요.</p>}
      <p className="dev-sub">줄 수는 사용자가 마지막으로 말한 뒤 친구들이 한 말이에요.{sum(view.user)>0&&` 사용자가 직접 끝낸 대화: ${LENGTH.map(([id,name])=>`${name} ${view.user[id]}`).join(' · ')}`}</p>
    </Card>
  );
}

type Note={id:string;at:number;visitor:string;name?:string;kind?:string;text:string;done?:boolean};
const KIND:Record<string,string>={good:'좋았어요',idea:'이랬으면 해요',bug:'이상해요'};
const SEEN_KEY='bstom.dev.feedbackSeen';

/** The notes visitors sent from 의견 보내기: newest first, filter by kind, mark handled, jump to the visitor. */
function FeedbackPanel({now,tick,onPerson}:{now:number;tick:number;onPerson:(id:string)=>void}){
  const [items,setItems]=useState<Note[]|null>(null);
  const [kind,setKind]=useState('all');
  const [openOnly,setOpenOnly]=useState(false);
  const [open,setOpen]=useState(true);
  // What was new when this page opened stays marked until the next visit, so a glance does not wipe it.
  const [seen]=useState(()=>{try{return Number(localStorage.getItem(SEEN_KEY))||0;}catch{return 0;}});
  useEffect(()=>{
    let gone=false;
    const load=()=>request<{items:Note[]}>('/api/dev/feedback').then(data=>{if(!gone)setItems(data.items);}).catch(()=>{});
    load();
    const id=setInterval(load,30000);
    return()=>{gone=true;clearInterval(id);};
  },[tick]);
  useEffect(()=>{if(items?.length)try{localStorage.setItem(SEEN_KEY,String(items[0].at));}catch{}},[items?.[0]?.at]);
  if(!items)return null;
  const fresh=items.filter(n=>n.at>seen).length;
  const count=(k:string)=>items.filter(n=>k==='all'||(n.kind||'')===k).length;
  const shown=items.filter(n=>(kind==='all'||(n.kind||'')===kind)&&(!openOnly||!n.done));
  const toggle=async(note:Note)=>{
    setItems(list=>list&&list.map(n=>n.id===note.id?{...n,done:!note.done}:n));
    try{await request(`/api/dev/feedback/${note.id}/done`,{done:!note.done});}
    catch{setItems(list=>list&&list.map(n=>n.id===note.id?{...n,done:note.done}:n));}
  };
  return (
    <Card className="dev-card dev-feedback">
      <h2><MessageSquareHeart size={16}/> 받은 의견 <small>{items.length}개 · 처리 안 함 {items.filter(n=>!n.done).length}개</small>
        {fresh>0&&<span className="dev-new">새 의견 {fresh}</span>}
        <button type="button" className="text-link" onClick={()=>setOpen(v=>!v)} aria-expanded={open}>{open?'접기':'펼치기'}</button></h2>
      {open&&<>
        <div className="dev-feedback-filters" role="toolbar" aria-label="의견 거르기">
          {['all','good','idea','bug'].map(k=><button key={k} type="button" aria-pressed={kind===k} className={`dev-chip is-${k}`} onClick={()=>setKind(k)}>
            {k==='all'?'전체':KIND[k]} {count(k)}</button>)}
          <label className="dev-check"><input type="checkbox" checked={openOnly} onChange={e=>setOpenOnly(e.target.checked)}/> 처리 안 한 것만</label>
        </div>
        {shown.length?<ul className="dev-notes">
          {shown.slice(0,200).map(n=>(
            <li key={n.id} className={`dev-note is-${n.kind||'other'}${n.done?' is-done':''}${n.at>seen?' is-new':''}`}>
              <div className="dev-note-head">
                <span className={`dev-chip is-${n.kind||'other'}`}>{KIND[n.kind||'']||'의견'}</span>
                <b>{n.name||(n.visitor==='local'?'이 PC':`방문자 ${n.visitor.slice(0,4)}`)}</b>
                <time title={new Date(n.at*1000).toLocaleString('ko-KR')}>{ago(now,n.at)}</time>
                {n.at>seen&&<span className="dev-new">새</span>}
              </div>
              <p>{n.text}</p>
              <div className="dev-note-actions">
                <button type="button" className="text-link" onClick={()=>void toggle(n)}>{n.done?'처리 취소':'처리함'}</button>
                {n.visitor&&n.visitor!=='local'&&<button type="button" className="text-link" onClick={()=>onPerson(n.visitor)}>이 방문자의 테이블 보기</button>}
              </div>
            </li>
          ))}
        </ul>:<p className="dev-empty">{items.length?'조건에 맞는 의견이 없어요.':'아직 받은 의견이 없어요.'}</p>}
      </>}
    </Card>
  );
}
