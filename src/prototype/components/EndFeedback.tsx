import { MessageSquareHeart } from "lucide-react";
import { FriendAvatar } from "./FriendAvatar";
import type { AgentId, Session } from "../data/model";
import { tr } from '../i18n';

/** When a table ends: a short nudge to the 의견 보내기 page. No model call, no motion. */
export function EndFeedback({ session }: { session: Session }) {
  const said = session.messages.some(m => m.speaker !== "user" && m.text.trim());
  if (!said) return null;
  const host = (session.agents[1] || session.agents[0] || "purple") as AgentId;
  return (
    <section className="end-feedback" aria-label={tr('대화 의견 남기기','Leave feedback on this chat')}>
      <FriendAvatar id={host} className="end-feedback-face" />
      <p className="end-feedback-bubble"><strong>{tr('오늘 대화 어땠어요?','How was today’s chat?')}</strong> {tr('좋았던 점이나 아쉬운 점을 들려주시면 다음엔 더 잘해 볼게요.','Tell us what was good or not, and we’ll do better next time.')}</p>
      <a className="end-feedback-go" href="#feedback"><MessageSquareHeart size={16} />{tr('피드백 하러 가기','Send feedback')}</a>
    </section>
  );
}
