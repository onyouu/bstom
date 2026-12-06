import { asset, friendOf, pastFriends, type PastId, type Speaker } from "../data/model";

/** Current friends and the user have art; a friend who has left the roster gets a coloured initial. */
export function FriendAvatar({ id, className = "" }: { id: Speaker; className?: string }) {
  if (id === "user") return <img className={className} src={asset("characters/user-front.png")} alt="사용자 캐릭터" draggable={false} />;
  const friend = friendOf(id);
  if (friend) return <img className={className} src={asset(`characters/${id}.png`)} alt={`${friend.name} 캐릭터`} draggable={false} />;
  const past = pastFriends[id as PastId] || { name: "이전 친구", color: "#e8e4ec", ink: "#6d6577" };
  return <span className={`${className} past-avatar`} role="img" aria-label={`${past.name} (이전 친구)`} style={{ background: past.color, color: past.ink }}>{past.name[0]}</span>;
}
