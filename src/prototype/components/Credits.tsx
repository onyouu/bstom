import { useState } from "react";
import { Coins, Gift, Ticket } from "lucide-react";
import { Button, Card } from "./ui";
import { errorText, request, type Credits } from "../data/engine";
import { takeWelcome } from "./Welcome";
import { tr, lang } from "../i18n";

const day = (seconds?: number) =>
  seconds ? new Date(seconds * 1000).toLocaleDateString(lang === "en" ? "en-US" : "ko-KR", { month: "long", day: "numeric" }) : "";

/** Credits left, in the header; opens the profile where coupons are entered. Hidden when credits are not used. */
export function CreditChip({ credits }: { credits?: Credits }) {
  if (!credits?.enabled) return null;
  const left = credits.remaining ?? 0;
  const per = credits.per_line ?? 1;
  const label = tr(`남은 크레딧 ${left} · 친구 한 마디에 ${per}`, `${left} credits left · ${per} per friend line`);
  return (
    <a className={`credit-chip ${left <= 0 ? "empty" : left < 30 ? "low" : ""}`} href="#profile" aria-label={label} title={label}>
      <Coins size={16} aria-hidden="true" />
      <span>{left.toLocaleString()}</span>
    </a>
  );
}

/** What is left this month, coupon credits, the next refill, and a coupon box. */
export function CreditCard({ credits, onChange, notify }: { credits?: Credits; onChange: (c: Credits) => void; notify: (v: string) => void }) {
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  if (!credits?.enabled) return null;
  async function redeem() {
    if (!code.trim() || busy) return;
    setBusy(true);
    try {
      const view = await request<Credits & { added: number }>("/api/credits/redeem", { code: code.trim() });
      onChange(view);
      setCode("");
      notify(tr(`쿠폰으로 ${view.added} 크레딧을 받았어요.`, `The coupon added ${view.added} credits.`));
    } catch (error) {
      notify(errorText(error));
    } finally {
      setBusy(false);
    }
  }
  const daily = credits.cycle !== "month";
  return (
    <Card className="credit-card">
      <h2><Coins size={18} aria-hidden="true" /> {tr("크레딧", "Credits")}</h2>
      <p className="credit-total"><strong>{(credits.remaining ?? 0).toLocaleString()}</strong> {tr("크레딧 남음", "credits left")}</p>
      {credits.welcome && (
        <p className="credit-gift">
          <Gift size={17} aria-hidden="true" /> {tr(`첫 방문 선물 ${credits.welcome.credits} 크레딧`, `First-visit gift: ${credits.welcome.credits} credits`)}
          <Button variant="primary" disabled={busy} onClick={() => { setBusy(true); void takeWelcome(credits.welcome!, onChange, notify).finally(() => setBusy(false)); }}>{tr("받기", "Get it")}</Button>
        </p>
      )}
      <ul className="credit-lines">
        <li>{daily
          ? tr(`오늘 기본 크레딧 ${credits.grant_left ?? 0} / ${credits.grant ?? 0}`, `Today: ${credits.grant_left ?? 0} of ${credits.grant ?? 0}`)
          : tr(`이번 달 기본 크레딧 ${credits.grant_left ?? 0} / ${credits.grant ?? 0}`, `This month: ${credits.grant_left ?? 0} of ${credits.grant ?? 0}`)}</li>
        <li>{tr(`쿠폰 크레딧 ${credits.bonus ?? 0}`, `Coupon credits: ${credits.bonus ?? 0}`)}</li>
        <li>{daily
          ? tr("기본 크레딧은 매일 밤 12시(한국 시간)에 다시 채워져요. 쿠폰 크레딧은 그대로 남아요.", "The daily credits refill every night at midnight, Korean time. Coupon credits stay.")
          : tr(`${day(credits.resets_at)}에 기본 크레딧이 다시 채워져요. 쿠폰 크레딧은 그대로 남아요.`, `The monthly credits refill on ${day(credits.resets_at)}. Coupon credits stay.`)}</li>
        <li>{tr(`친구가 한 마디 할 때마다 ${credits.per_line ?? 1} 크레딧을 써요. 내 말, 아이디어 지도, 기록은 무료예요.`, `Each line a friend says uses ${credits.per_line ?? 1} credit. Your own lines, the idea map and history are free.`)}</li>
      </ul>
      <form className="coupon-form" onSubmit={(e) => { e.preventDefault(); void redeem(); }}>
        <label htmlFor="coupon-code"><Ticket size={16} aria-hidden="true" /> {tr("쿠폰 코드", "Coupon code")}</label>
        <div>
          <input id="coupon-code" value={code} maxLength={64} autoComplete="off" placeholder="ABCD-EFGH" onChange={(e) => setCode(e.target.value)} />
          <Button variant="primary" disabled={busy || !code.trim()}>{tr("쿠폰 등록", "Redeem")}</Button>
        </div>
      </form>
    </Card>
  );
}
