import {useLayoutEffect,useRef,type ReactNode} from 'react';
import {LoaderCircle,SendHorizontal} from 'lucide-react';

export function InputField({id,value,onChange,onSubmit,label,placeholder,maxLength,submitLabel,disabled=false,sending=false,children,className=''}:{
  id:string;value:string;onChange:(value:string)=>void;onSubmit:()=>void;
  label:string;placeholder:string;maxLength:number;submitLabel:string;
  disabled?:boolean;sending?:boolean;children?:ReactNode;className?:string;
}){
  const ref=useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(()=>{const input=ref.current;if(input){input.style.height='auto';input.style.height=`${Math.min(200,input.scrollHeight)}px`;}},[value]);
  const blocked=disabled||sending||!value.trim();
  return <form className={`input-form ${className}`} onSubmit={event=>{event.preventDefault();if(!blocked)onSubmit();}}>
    <label htmlFor={id} className="sr-only">{label}</label>
    <div className="input-shell">
      <textarea ref={ref} id={id} value={value} onChange={event=>onChange(event.target.value)}
        placeholder={placeholder} maxLength={maxLength} rows={1} required aria-label={label}
        onKeyDown={event=>{if(event.key==='Enter'&&!event.shiftKey&&!event.nativeEvent.isComposing){event.preventDefault();if(!blocked)onSubmit();}}}/>
      <div className="input-tools">
        {children}
        <button className="submit-icon" type="submit" disabled={blocked} aria-label={submitLabel} title={submitLabel}>
          {sending?<LoaderCircle size={19} className="is-loading"/>:<SendHorizontal size={19}/>}
        </button>
      </div>
    </div>
  </form>;
}
