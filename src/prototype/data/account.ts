import {request} from './engine';
import {STORAGE_KEY,STORE_KEY,SPACE_KEY,SPACE,mergeStores,type Store} from './model';
import {tr} from '../i18n';

/** Who this browser is to the server. `space` names the account so its notes and ideas stay apart from a guest's. */
export type Account={available:boolean;signed_in:boolean;email:string;space:string;tables:number;developer?:boolean};
export const fetchAccount=()=>request<Account>('/api/account');

const read=(key:string):Store|null=>{try{const v=JSON.parse(localStorage.getItem(key)||'null');return v?.version===1&&Array.isArray(v.sessions)?v:null;}catch{return null;}};

/** Point this browser's storage at the account (or at the guest). True when it changed, so the page must reload.
 *  `kept`: the chats moved along on the server (guest to account at sign-in, account to guest when the Google link is
 *  removed), so their notes, ideas and folders follow. */
export function switchSpace(account:Account,kept=false):boolean{
  if(account.space===SPACE)return false;
  try{
    if(kept&&(!SPACE||!account.space)){
      const key=account.space?`${STORAGE_KEY}.${account.space}`:STORAGE_KEY,moving=read(STORE_KEY),there=read(key);
      if(moving){localStorage.setItem(key,JSON.stringify(there?mergeStores(there,moving):moving));localStorage.removeItem(STORE_KEY);}
    }
    if(account.space)localStorage.setItem(SPACE_KEY,account.space);else localStorage.removeItem(SPACE_KEY);
    return true;
  }catch{return false;}  // no storage: nothing is remembered between pages anyway
}

/** What Google's page came back with (/?login=…), read once and taken out of the address. */
export function loginResult():string{
  const result=new URLSearchParams(location.search).get('login')||'';
  if(result)history.replaceState(null,'',location.pathname+location.hash);
  return result;
}
export const loginMessage=(result:string)=>({
  kept:tr('로그인했어요. 이 브라우저의 대화도 계정에 담았어요.','Signed in. This browser’s chats are in your account now.'),
  ok:tr('로그인했어요.','Signed in.'),
  cancelled:tr('로그인을 취소했어요. 지금처럼 계속 쓸 수 있어요.','Sign-in cancelled. You can keep using BSTOM as before.'),
  failed:tr('로그인하지 못했어요. 다시 한 번 눌러 주세요.','Could not sign you in. Please try again.'),
} as Record<string,string>)[result]||'';
