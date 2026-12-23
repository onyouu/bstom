import { useState } from "react";
import { LogIn, LogOut, UserRound } from "lucide-react";
import { Button, Card, Modal } from "./ui";
import { errorText, request } from "../data/engine";
import type { Account } from "../data/account";
import { tr } from "../i18n";

/** Sign-in button in the header; nothing when sign-in is off here or already done (the profile shows the account). */
export function SignInChip({ account, onSignIn }: { account?: Account; onSignIn: () => void }) {
  if (!account?.available || account.signed_in) return null;
  return (
    <button type="button" className="signin-chip" onClick={onSignIn}>
      <LogIn size={15} aria-hidden="true" />{tr("로그인", "Sign in")}
    </button>
  );
}

/** Says what signing in does and what is kept, then goes to Google's page. */
export function SignInDialog({ account, onClose, notify }: { account: Account; onClose: () => void; notify: (v: string) => void }) {
  const [keep, setKeep] = useState(true);
  const [busy, setBusy] = useState(false);
  async function go() {
    if (busy) return;
    setBusy(true);
    try {
      const { url } = await request<{ url: string }>("/api/account/google", { keep });
      location.href = url;
    } catch (error) {
      setBusy(false);
      notify(errorText(error));
    }
  }
  return (
    <Modal title={tr("로그인", "Sign in")} onClose={onClose}>
      <p className="modal-lead">{tr("휴대폰과 PC에서 같은 대화와 크레딧을 이어서 쓸 수 있어요. 로그인하지 않아도 지금처럼 쓸 수 있어요.",
        "Continue the same chats and credits on your phone and PC. You can also keep using BSTOM without signing in.")}</p>
      {account.tables > 0 && (
        <label className="check-setting signin-keep">
          <input type="checkbox" checked={keep} onChange={(e) => setKeep(e.target.checked)} />
          <span>{tr(`이 브라우저의 대화 ${account.tables}개와 크레딧도 내 계정에 담기`, `Also move this browser’s ${account.tables} chat(s) and credits into my account`)}
            <small>{tr("다른 사람과 함께 쓰는 기기라면 꺼 주세요.", "Turn this off on a device you share.")}</small></span>
        </label>
      )}
      <Button variant="primary" className="signin-go" disabled={busy} onClick={() => void go()}>
        <LogIn size={17} aria-hidden="true" />{busy ? tr("구글로 이동하는 중…", "Opening Google…") : tr("구글로 계속하기", "Continue with Google")}
      </Button>
      <p className="signin-foot">{tr("구글에서 받아 저장하는 건 이메일 주소와 계정 번호뿐이에요. 비밀번호는 BSTOM에 오지 않아요. 프로필에서 언제든 지울 수 있어요.",
        "We store only your e-mail address and Google account number. Your password never reaches BSTOM. You can remove both in your profile at any time.")}{" "}
        <a href="/privacy" target="_blank" rel="noreferrer">{tr("개인정보처리방침", "Privacy policy")}</a></p>
    </Modal>
  );
}

/** The account in the profile: sign in, or who is signed in with sign-out and forget. */
export function AccountCard({ account, onSignIn, onChanged, notify }: { account?: Account; onSignIn: () => void; onChanged: (kept: boolean) => void; notify: (v: string) => void }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  if (!account || (!account.available && !account.signed_in)) return null;
  async function leave(path: string) {
    if (busy) return;
    setBusy(true);
    try {
      await request(path, {});
      onChanged(path.endsWith("/unlink"));
    } catch (error) {
      setBusy(false);
      notify(errorText(error));
    }
  }
  return (
    <Card className="account-card">
      <h2><UserRound size={18} aria-hidden="true" /> {tr("계정", "Account")}</h2>
      {account.signed_in ? (
        <>
          <p className="account-who"><strong>{account.email || "Google"}</strong> {tr("계정으로 로그인했어요.", "is signed in.")}</p>
          <p className="account-note">{tr("대화와 크레딧은 로그인한 모든 기기에서 같아요. 프로젝트, 메모, 아이디어는 아직 각 브라우저에만 있어요.",
            "Chats and credits are the same on every signed-in device. Projects, notes and ideas are still kept in each browser.")}</p>
          {asking ? (
            <div className="account-ask" role="group" aria-label={tr("구글 연결 지우기", "Forget Google account")}>
              <p>{tr("이메일과 구글 연결을 지우고 모든 기기에서 로그아웃할까요? 대화는 이 브라우저에만 남아요.",
                "Forget your e-mail and Google link, and sign out everywhere? Your chats stay in this browser only.")}</p>
              <div className="account-actions">
                <Button type="button" variant="ghost" onClick={() => setAsking(false)}>{tr("취소", "Cancel")}</Button>
                <Button type="button" variant="primary" className="danger" disabled={busy} onClick={() => void leave("/api/account/unlink")}>{tr("연결 지우기", "Forget it")}</Button>
              </div>
            </div>
          ) : (
            <div className="account-actions">
              <Button type="button" disabled={busy} onClick={() => void leave("/api/account/logout")}><LogOut size={16} aria-hidden="true" />{tr("로그아웃", "Sign out")}</Button>
              <Button type="button" variant="ghost" onClick={() => setAsking(true)}>{tr("구글 연결 지우기", "Forget Google account")}</Button>
            </div>
          )}
        </>
      ) : (
        <>
          <p className="account-note">{tr("로그인하면 휴대폰과 PC에서 같은 대화와 크레딧을 이어서 쓸 수 있어요. 쿠키가 지워져도 다시 찾을 수 있어요.",
            "Sign in to continue the same chats and credits on your phone and PC, even after cookies are cleared.")}</p>
          <div className="account-actions"><Button type="button" variant="primary" onClick={onSignIn}><LogIn size={16} aria-hidden="true" />{tr("구글로 로그인", "Sign in with Google")}</Button></div>
        </>
      )}
    </Card>
  );
}
