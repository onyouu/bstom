import { element as el, Button, Card } from "./ui.js";
import { SCENE_ASSET, SCENE_SIZE, AGENT_CROPS } from "./scene.js";
function Avatar(id, name) {
  const node = el("span", "avatar " + id), image = el("img");
  const crop = AGENT_CROPS[id] || AGENT_CROPS.user;
  image.src = SCENE_ASSET;
  image.alt = "";
  image.draggable = false;
  Object.assign(image.style, { width: `${SCENE_SIZE.width / crop.size * 100}%`, left: `${-crop.x / crop.size * 100}%`, top: `${-crop.y / crop.size * 100}%` });
  node.setAttribute("aria-hidden", "true");
  node.title = name;
  node.append(image);
  return node;
}
function MessageComposer(form) {
  const label = el("label", "sr-only", "\uB0B4 \uBC1C\uC5B8");
  label.htmlFor = "userText";
  const input = el("textarea");
  input.id = "userText";
  input.rows = 1;
  input.maxLength = 2e3;
  input.placeholder = "\uB5A0\uC624\uB974\uB294 \uC0DD\uAC01\uC744 \uC790\uC720\uB86D\uAC8C \uC774\uC57C\uAE30\uD574 \uBD10\u2026";
  input.setAttribute("aria-describedby", "composerHint");
  const send = Button("\u2197", { variant: "primary", title: "\uBC1C\uC5B8 \uBCF4\uB0B4\uAE30" });
  send.id = "sendButton";
  send.type = "submit";
  form.replaceChildren(label, input, send);
  return { form, input, send };
}
function SaveButton(marked, onSave) {
  return Button(marked ? "\u2713 \uBCF4\uAD00\uB428" : "\uFF0B \uC544\uC774\uB514\uC5B4 \uBCF4\uAD00", { variant: "save-message", pressed: marked, onClick: onSave });
}
function MessageRow(message, { name, marked, onSave }) {
  const row = el("article", "message " + message.speaker);
  row.dataset.messageId = message.id;
  const body = el("div", "message-body"), author = el("div", "message-author", name);
  const time = el("time", "", new Date(message.timestamp * 1e3).toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit" }));
  time.dateTime = new Date(message.timestamp * 1e3).toISOString();
  author.append(time);
  body.append(author, el("div", "message-text", message.text), SaveButton(marked, onSave));
  row.append(Avatar(message.speaker, name), body);
  return row;
}
function SpeechBubble(message, { name, marked, onSave }) {
  const card = el("article", "speech-card " + message.speaker);
  card.dataset.speaker = message.speaker;
  card.dataset.messageId = message.id;
  card.classList.toggle("is-speaking", !message.finished);
  card.append(el("strong", "", name), el("div", "speech-text", message.text), SaveButton(marked, onSave));
  return card;
}
function IdeaCard(idea, { onOpen, onEdit, onRemove, compact = false }) {
  const card = Card("idea-card" + (compact ? " compact" : ""));
  if (idea.title) card.append(el("h2", "", idea.title));
  card.append(el("div", "message-text", idea.text), el("small", "idea-meta", `${idea.name} \xB7 ${new Date(idea.savedAt).toLocaleDateString("ko-KR")}`));
  if (!compact) card.append(el("small", "idea-topic", idea.topic));
  const actions = el("div", "card-actions");
  if (idea.sessionId && onOpen) actions.append(Button("\uC6D0\uB798 \uB300\uD654 \u2197", { variant: "text-button", onClick: onOpen }));
  actions.append(Button("\uC218\uC815", { variant: "text-button", onClick: onEdit }), Button("\uBCF4\uAD00 \uCDE8\uC18C", { variant: "text-button", onClick: onRemove }));
  card.append(actions);
  return card;
}
export {
  Avatar,
  IdeaCard,
  MessageComposer,
  MessageRow,
  SpeechBubble
};
