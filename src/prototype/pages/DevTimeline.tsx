import {useState} from 'react';
import {Hammer,TriangleAlert,BookOpen,Sparkles,Lightbulb} from 'lucide-react';
import {asset} from '../data/model';
import {TIMELINE,KIND_LABEL,type TimelineKind} from '../data/devTimeline';

const ICON:Record<TimelineKind,typeof Hammer>={build:Hammer,problem:TriangleAlert,paper:BookOpen,fix:Sparkles,lesson:Lightbulb};
const KINDS:TimelineKind[]=['build','problem','paper','fix','lesson'];

/** The build history as a BSTOM-style timeline: four chapters, each a run of made → problem → paper → fix. */
export function DevTimeline(){
  const [shown,setShown]=useState<Set<TimelineKind>>(()=>new Set(KINDS));
  const [sources,setSources]=useState(false);
  const toggle=(kind:TimelineKind)=>setShown(old=>{
    const next=new Set(old);
    if(next.has(kind)&&next.size>1)next.delete(kind);else next.add(kind);
    return next;
  });
  const jump=(id:string)=>document.getElementById(`tl-${id}`)?.scrollIntoView({block:'start',behavior:'smooth'});
  return (
    <div className="timeline">
      <ol className="timeline-road" aria-label="개발 단계">
        {TIMELINE.map(ch=>(
          <li key={ch.id} className={`timeline-stop tone-${ch.tone}`}>
            <button type="button" onClick={()=>jump(ch.id)}>
              <span className="timeline-dot">{ch.no}</span><b>{ch.period}</b><small>{ch.title.split(':')[0]}</small>
            </button>
          </li>
        ))}
        <li className="timeline-stop end"><span className="timeline-dot"/><b>12-15</b><small>지금</small></li>
      </ol>
      <div className="timeline-filters" role="group" aria-label="보여 줄 종류">
        {KINDS.map(kind=>{const Icon=ICON[kind];return (
          <button key={kind} type="button" className={`timeline-chip kind-${kind}`} aria-pressed={shown.has(kind)} onClick={()=>toggle(kind)}>
            <Icon size={13}/>{KIND_LABEL[kind]}
          </button>);})}
        <label className="timeline-sources"><input type="checkbox" checked={sources} onChange={e=>setSources(e.target.checked)}/> 출처 보기</label>
      </div>
      {TIMELINE.map(ch=>(
        <section key={ch.id} id={`tl-${ch.id}`} className={`timeline-chapter tone-${ch.tone}`}>
          <header className="timeline-chapter-head">
            <div className="timeline-faces">{ch.faces.map(f=><img key={f} src={asset(`characters/${f}.png`)} alt="" draggable={false}/>)}</div>
            <div>
              <span className="timeline-eyebrow">{ch.no}장 · {ch.period}</span>
              <h2>{ch.title}</h2>
              <p>{ch.summary}</p>
            </div>
          </header>
          <ol className="timeline-events">
            {ch.events.filter(e=>shown.has(e.kind)).map((e,i)=>{const Icon=ICON[e.kind];return (
              <li key={i} className={`timeline-event kind-${e.kind}`}>
                <span className="timeline-marker"><Icon size={14}/></span>
                <div className="timeline-card">
                  <div className="timeline-meta"><span className="timeline-kind">{KIND_LABEL[e.kind]}</span>{e.date&&<time>{e.date}</time>}</div>
                  <h3>{e.title}</h3>
                  <p>{e.body}</p>
                  {e.stat&&<div className="timeline-stat"><strong>{e.stat.value}</strong><span>{e.stat.label}</span></div>}
                  {sources&&e.source&&<small className="timeline-source">{e.source}</small>}
                </div>
              </li>);})}
          </ol>
        </section>
      ))}
    </div>
  );
}
