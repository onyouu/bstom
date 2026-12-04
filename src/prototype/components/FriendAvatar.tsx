import { asset, friendOf, type AgentId } from "../data/model";

export function FriendAvatar({ id, className = "" }: { id: AgentId | "user"; className?: string }) {
  const name = id === "user" ? "사용자" : friendOf(id)!.name;
  return <img className={className} src={asset(`characters/${id === "user" ? "user-front" : id}.png`)} alt={`${name} 캐릭터`} draggable={false} />;
}
