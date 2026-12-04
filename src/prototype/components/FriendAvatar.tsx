import { asset, friendOf, type AgentId } from "../data/model";

/** Pastel capsule stand-in for friends whose drawn art is not ready yet. */
export function CapsuleFriend({ id, className = "" }: { id: AgentId; className?: string }) {
  const f = friendOf(id)!;
  return (
    <svg className={`capsule-friend ${className}`} viewBox="0 0 100 112" role="img" aria-label={`${f.name} 캐릭터`}>
      <rect x="16" y="18" width="68" height="88" rx="34" fill={f.color} stroke={f.ink} strokeWidth="3" />
      <ellipse cx="34" cy="38" rx="8" ry="5" fill="#ffffff" opacity=".55" transform="rotate(-25 34 38)" />
      <ellipse cx="39" cy="58" rx="3.6" ry="4.6" fill="#2d2a33" />
      <ellipse cx="61" cy="58" rx="3.6" ry="4.6" fill="#2d2a33" />
      <circle cx="31" cy="68" r="5" fill="#ff9aae" opacity=".55" />
      <circle cx="69" cy="68" r="5" fill="#ff9aae" opacity=".55" />
      <path d="M45 67 Q50 72 55 67" fill="none" stroke="#2d2a33" strokeWidth="2.4" strokeLinecap="round" />
    </svg>
  );
}

export function FriendAvatar({ id, className = "" }: { id: AgentId | "user"; className?: string }) {
  if (id !== "user" && !friendOf(id)?.hasArt) return <CapsuleFriend id={id} className={className} />;
  const name = id === "user" ? "사용자" : friendOf(id)!.name;
  return <img className={className} src={asset(`characters/${id === "user" ? "user-front" : id}.png`)} alt={`${name} 캐릭터`} draggable={false} />;
}
