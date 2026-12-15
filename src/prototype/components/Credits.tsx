import { useState } from "react";
import { Coins, Ticket } from "lucide-react";
import { Button, Card } from "./ui";
import { errorText, request, type Credits } from "../data/engine";
import { tr, lang } from "../i18n";

const day = (seconds?: number) =>
  seconds ? new Date(seconds * 1000).toLocaleDateString(lang === "en" ? "en-US" : "ko-KR", { month: "long", day: "numeric" }) : "";

/** Credits left, in the header; opens the profile where coupons are entered. Hidden when credits are not used. */
export function CreditChip({ credits }: { credits?: Credits }) {
  if (!credits?.enabled) return null;
  const left = credits.remaining ?? 0;
  const label = tr(`남은 크레딧 ${left}`, `${left} credits left`);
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
  return (
    <Card className="credit-card">
      <h2><Coins size={18} aria-hidden="true" /> {tr("크레딧", "Credits")}</h2>
      <p className="credit-total"><strong>{(credits.remaining ?? 0).toLocaleString()}</strong> {tr("크레딧 남음", "credits left")}</p>
      <ul className="credit-lines">
        <li>{tr(`이번 달 기본 크레딧 ${credits.monthly_left ?? 0} / ${credits.monthly ?? 0}`, `This month: ${credits.monthly_left ?? 0} of ${credits.monthly ?? 0}`)}</li>
        <li>{tr(`쿠폰 크레딧 ${credits.bonus ?? 0}`, `Coupon credits: ${credits.bonus ?? 0}`)}</li>
        <li>{tr(`${day(credits.resets_at)}에 기본 크레딧이 다시 채워져요. 쿠폰 크레딧은 그대로 남아요.`, `The monthly credits refill on ${day(credits.resets_at)}. Coupon credits stay.`)}</li>
        <li>{tr("친구가 한 마디 할 때마다 1 크레딧을 써요. 내 말, 아이디어 맵, 기록은 무료예요.", "Each line a friend says uses 1 credit. Your own lines, the idea map and history are free.")}</li>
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
