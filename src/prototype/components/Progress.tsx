import { Check } from "lucide-react";
import { FriendAvatar } from "./FriendAvatar";
import { SPRITES } from "../data/scene-layout";
import { asset, friendOf, type Session } from "../data/model";
import { tr } from '../i18n';

let preloaded = false;
/** Start fetching the table art and the friends' portraits once, before any table opens. */
export function preloadSceneArt() {
  if (preloaded || typeof Image === "undefined") return;
  preloaded = true;
  const sources = new Set([...Object.values(SPRITES).map(s => s.src), ...["mint", "purple", "pink", "user-front"].map(id => asset(`characters/${id}.png`))]);
  for (const src of sources) { const image = new Image(); image.decoding = "async"; image.src = src; }
}

type Step = { key: string; label: string; done: boolean };
/** What the table is doing between "send" and the first friend line, read from real server state:
 *  the table exists → the opening line arrived → friends are judging → someone is typing. */
export function startSteps(session: Session): Step[] | null {
  const engine = session.engine;
  if (!engine && !session.launching) return null;
  if (session.messages.some(m => m.speaker !== "user" && m.text.trim())) return null;
  if (engine && ["ended", "archived"].includes(engine.status)) return null;
  if (engine && !session.launching && !engine.waitingForStart && !session.messages.some(m => m.speaker === "user")) return null;
  const names = (session.agents || []).map(id => friendOf(id)?.name).filter(Boolean).join(tr('·',', '));
  const typing = engine?.agents.find(a => a.typing || a.state === "SPEAKING");
  const sent = !!engine && !session.launching && !engine.waitingForStart;
  return [
    { key: "table", label: tr('테이블 차리는 중','Setting the table'), done: !!engine },
    { key: "message", label: tr('주제 전하는 중','Passing on the topic'), done: sent },
    { key: "think", label: tr(`${names} 주제 읽는 중`,`${names} reading the topic`), done: sent && !!typing },
    { key: "speak", label: typing ? tr(`${friendOf(typing.id)?.name || "친구"}가 첫 이야기 꺼내는 중`,`${friendOf(typing.id)?.name || "A friend"} starting the first line`) : tr('첫 이야기 꺼내는 중','Starting the first line'), done: false },
  ];
}

export function StartProgress({ session, connection, motionOff }: { session: Session; connection: string; motionOff: boolean }) {
  const steps = startSteps(session);
  if (!steps) return null;
  const current = steps.find(s => !s.done) || steps[steps.length - 1];
  const paused = session.engine?.status === "paused";
  const offline = connection === "offline" || connection === "connecting" && !!session.engine && !session.launching;
  const typing = session.engine?.agents.find(a => a.typing || a.state === "SPEAKING")?.id;
  return (
    <div className={`start-progress ${motionOff ? "still" : ""}`} role="status" aria-live="polite">
      <div className="start-friends" aria-hidden="true">
        {session.agents.map((id, i) => (
          <span key={id} className={`start-friend ${typing === id ? "is-up" : ""}`} style={{ animationDelay: `${i * 0.18}s` }}>
            <FriendAvatar id={id} />
          </span>
        ))}
      </div>
      <p className="start-current">{paused ? tr('일시정지했어요','Paused') : offline ? tr('서버에 다시 연결하는 중','Reconnecting to the server') : current.label}<span className="dots" aria-hidden="true" /></p>
      <ol className="start-steps" aria-label={tr('시작 단계','Start steps')}>
        {steps.map(step => (
          <li key={step.key} className={step.done ? "done" : step === current ? "now" : ""}>
            <span className="mark">{step.done ? <Check size={10} /> : null}</span>{step.label.replace(/ 중$/, "")}
          </li>
        ))}
      </ol>
    </div>
  );
}
