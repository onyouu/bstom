import { element as el, Button, Card, Input, Modal } from "./components/ui.js";
import { BrainstormScene } from "./components/scene.js";
import { Avatar, MessageRow, SpeechBubble, IdeaCard, MessageComposer } from "./components/brainstorm.js";
import { Header, ProjectSidebar, SidebarDrawer } from "./components/layout.js";
import { SessionInspector } from "./components/inspector.js";
import { STORAGE_KEY, normalizeSaved } from "./state/storage.js";
const $ = (id) => document.getElementById(id);
Header($("appHeader"));
MessageComposer($("messageForm"));
document.querySelector(".skip").onclick = (e) => {
  e.preventDefault();
  $("content").focus();
};
const AGENTS = [{ id: "naru", name: "\uCD08\uB85D", interest: "\uC77C\uC0C1 \uC18D \uC774\uC0C1\uD55C \uC7A5\uBA74\uC744 \uBC1C\uACAC\uD574\uC694." }, { id: "sol", name: "\uBCF4\uB77C", interest: "\uC9C1\uC811 \uB9CC\uC9C0\uACE0 \uD574\uBCF4\uB294 \uC791\uC740 \uC2E4\uD5D8\uC744 \uC88B\uC544\uD574\uC694." }, { id: "mio", name: "\uC0B4\uAD6C", interest: "\uAC10\uC815\uACFC \uC5C9\uB6B1\uD55C \uBE44\uC720\uC5D0\uC11C \uC0DD\uAC01\uC744 \uCC3E\uC544\uC694." }];
const STATUS = { running: "\uC218\uB2E4 \uC774\uC5B4\uAC00\uB294 \uC911", paused: "\uC7A0\uAE50 \uC26C\uB294 \uC911", ended: "\uB9C8\uCE5C \uB300\uD654", archived: "\uC800\uC7A5\uB41C \uB300\uD654" };
const STATE = { LISTENING: "\uB4E3\uB294 \uC911", THINKING: "\uC0DD\uAC01 \uC911", WANTS_TO_SPEAK: "\uD560 \uB9D0\uC774 \uB5A0\uC62C\uB790\uC5B4\uC694", SPEAKING: "\uB9D0\uD558\uB294 \uC911", INTERRUPTED: "\uB4E3\uB294 \uC911", IDLE: "\uC26C\uB294 \uC911" };
const KEY = STORAGE_KEY;
let saved = normalizeSaved(null), storageWarning = "";
try {
  saved = normalizeSaved(JSON.parse(localStorage.getItem(KEY)));
} catch {
  storageWarning = "\uBE0C\uB77C\uC6B0\uC800 \uC800\uC7A5 \uACF5\uAC04\uC744 \uC77D\uC9C0 \uBABB\uD588\uC5B4\uC694. \uB0B4\uBCF4\uB0B4\uAE30\uB85C \uBCF4\uAD00\uD574 \uC8FC\uC138\uC694.";
}
let step = 1, selected = new Set(AGENTS.map((a) => a.id)), current = null, live = null, socket = null, socketToken = 0, reconnectTimer = null, waitUntil = 0, waitReason = "", toastTimer = null, undoAction = null, config = null, historyItems = [], creating = false, sending = false, controlling = false, historyError = "", navigationEpoch = 0;
const scene = BrainstormScene();
const sidebar = SidebarDrawer($("sidebarToggle"), $("leftSidebar"), $("sidebarScrim"), $("closeSidebar"));
const note = Input({ id: "sessionNote", label: "\uB0B4 \uBA54\uBAA8", multiline: true, placeholder: "\uB5A0\uC624\uB978 \uC0DD\uAC01, \uB098\uC911\uC5D0 \uD655\uC778\uD560 \uC9C8\uBB38\uC744 \uB0A8\uACA8\uC694.", maxLength: 12e3 });
$("noteField").append(note.field);
const inspector = SessionInspector({
  open: saved.inspectorOpen && !matchMedia("(max-width:1100px)").matches,
  tab: saved.inspectorTab,
  onChange: (id) => {
    saved.inspectorTab = id;
  },
  onOpenChange: (open) => {
    saved.inspectorOpen = open;
    persist();
  }
});
$("inspectorTabs").addEventListener("click", () => persist());
$("inspectorTabs").addEventListener("keydown", () => persist());
const endModal = Modal($("endDialog")), ideaModal = Modal($("ideaDialog")), projectModal = Modal($("projectDialog"));
let noteSessionId = null, ideaSessionId = null;
note.input.oninput = () => {
  if (!current) return;
  saved.notes[current.id] = note.input.value;
  $("noteStatus").textContent = persist() ? "\uC774 \uBE0C\uB77C\uC6B0\uC800\uC5D0 \uC800\uC7A5\uD588\uC5B4\uC694." : "\uC800\uC7A5\uD558\uC9C0 \uBABB\uD588\uC5B4\uC694. \uBA54\uBAA8\uB97C \uB0B4\uBCF4\uB0B4 \uC8FC\uC138\uC694.";
};
$("exportNotes").onclick = () => {
  if (current) download({ sessionId: current.id, topic: current.topic, note: note.input.value }, "bstom-notes.json");
};
function persist() {
  try {
    localStorage.setItem(KEY, JSON.stringify(saved));
    return true;
  } catch {
    toast("\uBE0C\uB77C\uC6B0\uC800 \uC800\uC7A5 \uACF5\uAC04\uC774 \uBD80\uC871\uD574\uC694. \uBCF4\uAD00\uD568\uC744 \uB0B4\uBCF4\uB0B4 \uC8FC\uC138\uC694.");
    return false;
  }
}
function error(message = "") {
  $("globalError").hidden = !message;
  $("globalError").textContent = message;
}
function toast(message, undo) {
  clearTimeout(toastTimer);
  $("toastText").textContent = message;
  $("toast").hidden = false;
  $("undoButton").hidden = !undo;
  undoAction = undo;
  toastTimer = setTimeout(() => {
    $("toast").hidden = true;
    undoAction = null;
  }, 7e3);
}
$("undoButton").onclick = () => {
  undoAction?.();
  $("toast").hidden = true;
  undoAction = null;
};
const errors = { topic_required: "\uC774\uC57C\uAE30\uD560 \uC8FC\uC81C\uB97C \uC785\uB825\uD574 \uC8FC\uC138\uC694.", session_ended: "\uC774\uBBF8 \uB9C8\uCE5C \uD14C\uC774\uBE14\uC774\uC5D0\uC694.", session_not_found: "\uC774 \uAE30\uB85D\uC744 \uCC3E\uC744 \uC218 \uC5C6\uC5B4\uC694.", api_key_not_configured: "\uC2E4\uC81C AI \uC5F0\uACB0\uC774 \uC124\uC815\uB418\uC9C0 \uC54A\uC558\uC5B4\uC694. \uCCB4\uD5D8 \uBAA8\uB4DC\uB97C \uC0AC\uC6A9\uD558\uAC70\uB098 \uC11C\uBC84 \uC124\uC815\uC744 \uD655\uC778\uD574 \uC8FC\uC138\uC694.", active_session_limit: "\uC5F4\uB824 \uC788\uB294 \uD14C\uC774\uBE14\uC774 \uB9CE\uC544\uC694. \uAE30\uC874 \uB300\uD654\uB97C \uB9C8\uCE5C \uB4A4 \uB2E4\uC2DC \uC2DC\uC791\uD574 \uC8FC\uC138\uC694.", message_required: "\uB0B4 \uBC1C\uC5B8\uC744 \uC785\uB825\uD574 \uC8FC\uC138\uC694." };
async function api(path, body) {
  let response;
  try {
    response = await fetch(path, { ...body === void 0 ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }, signal: AbortSignal.timeout(15e3) });
  } catch {
    throw new Error("\uC11C\uBC84\uC5D0 \uC5F0\uACB0\uD558\uC9C0 \uBABB\uD588\uC5B4\uC694. \uC2E4\uD589 \uCC3D\uC744 \uD655\uC778\uD55C \uB4A4 \uB2E4\uC2DC \uC2DC\uB3C4\uD574 \uC8FC\uC138\uC694.");
  }
  if (!response.ok) {
    let data;
    try {
      data = await response.json();
    } catch {
    }
    const detail = data?.detail;
    throw new Error(errors[detail] || (response.status === 422 ? "\uC785\uB825 \uB0B4\uC6A9\uC744 \uD655\uC778\uD574 \uC8FC\uC138\uC694." : `\uC694\uCCAD\uC744 \uCC98\uB9AC\uD558\uC9C0 \uBABB\uD588\uC5B4\uC694 (${response.status}). \uB2E4\uC2DC \uC2DC\uB3C4\uD574 \uC8FC\uC138\uC694.`));
  }
  return response.json();
}
function download(data, name) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  const a = el("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1e3);
}
function updateCounts() {
  $("vaultCount").textContent = saved.ideas.length;
  $("profileInitial").textContent = (saved.name || "\uB098").slice(0, 1);
  renderSessionIdeas();
  renderProfileSummary();
}
function theme(value) {
  document.body.dataset.theme = value;
}
function updateScene() {
  const chat = location.hash === "#chat" && current;
  if (chat) scene.node.append($("speechBubbles"));
  else $("chatSceneMount").parentElement.append($("speechBubbles"));
  scene.mount($(chat ? "chatSceneMount" : "homeSceneMount"));
  scene.update(chat ? current : null, chat ? current.agents.map((a) => a.id) : [...selected]);
}
function route() {
  if (location.hash !== "#chat") setFeed(false, false);
  let view = location.hash.slice(1) || "home";
  if (!["home", "chat", "vault", "history", "profile"].includes(view)) view = "home";
  if (view === "chat" && !current) view = "home";
  for (const name of ["home", "chat", "vault", "history", "profile"]) $(name + "View").hidden = name !== view;
  document.querySelectorAll("[data-nav]").forEach((a) => {
    if (a.dataset.nav === view || a.dataset.nav === "home" && view === "chat") a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  const active = live && ["running", "paused"].includes(live.status);
  $("resumeBar").hidden = !active || view === "chat" && current?.id === live.id;
  document.body.dataset.view = view;
  theme(view === "chat" ? current?.theme || "purple" : document.querySelector("[name=theme]:checked").value);
  if (view === "vault") renderIdeas();
  if (view === "history") loadHistory();
  if (view === "profile") {
    $("displayName").value = saved.name;
    renderProfileSummary();
  }
  sidebar.set(false, false);
  renderSidebar();
  updateScene();
  requestAnimationFrame(() => window.dispatchEvent(new Event("resize")));
}
window.addEventListener("hashchange", () => {
  if (location.hash === "#home") newTopic();
  else {
    navigationEpoch++;
    route();
  }
  $("content").focus({ preventScroll: true });
});
$("returnLive").onclick = () => show(live);
function showStep() {
  document.body.dataset.setupStep = step;
  for (let i = 1; i <= 3; i++) $("step" + i).hidden = i !== step;
  document.querySelectorAll("[data-step]").forEach((n) => {
    n.classList.toggle("active", Number(n.dataset.step) === step);
    if (Number(n.dataset.step) === step) n.setAttribute("aria-current", "step");
    else n.removeAttribute("aria-current");
  });
  $("backStep").hidden = step === 1;
  $("nextStep").textContent = creating ? "\uD14C\uC774\uBE14\uC744 \uC5EC\uB294 \uC911\u2026" : step === 1 ? "\uCE5C\uAD6C \uC120\uD0DD\uD558\uAE30 \u2197" : step === 2 ? "\uD14C\uB9C8 \uC120\uD0DD\uD558\uAE30 \u2197" : "\uD14C\uC774\uBE14 \uC5F4\uAE30 \u2197";
  $("nextStep").disabled = creating;
  $("backStep").disabled = creating;
}
$("backStep").onclick = () => {
  step = Math.max(1, step - 1);
  showStep();
};
function renderChoices() {
  $("agentChoices").replaceChildren(...AGENTS.map((a) => {
    const b = Button("", { variant: "agent-choice " + a.id, pressed: selected.has(a.id) });
    const info = el("span");
    info.append(el("strong", "", a.name), el("small", "", a.interest));
    b.append(Avatar(a.id, a.name), info, el("span", "choice-check", selected.has(a.id) ? "\u2713" : "+"));
    b.onclick = () => {
      if (selected.has(a.id)) selected.delete(a.id);
      else selected.add(a.id);
      $("agentError").textContent = selected.size ? "" : "\uCE5C\uAD6C\uB97C \uD55C \uBA85 \uC774\uC0C1 \uC120\uD0DD\uD574 \uC8FC\uC138\uC694.";
      renderChoices();
      updateScene();
    };
    return b;
  }));
}
$("topic").oninput = () => {
  $("topicCount").textContent = `${$("topic").value.length} / 500`;
  $("topicError").textContent = "";
  $("topic").removeAttribute("aria-invalid");
};
document.querySelectorAll("[data-topic]").forEach((b) => b.onclick = () => {
  $("topic").value = b.dataset.topic;
  $("topic").dispatchEvent(new Event("input"));
  $("topic").focus();
});
document.querySelectorAll("[name=theme]").forEach((n) => n.onchange = () => theme(n.value));
$("conversationStyle").onchange = () => {
  const focused = $("conversationStyle").value === "focused";
  $("goalField").hidden = !focused;
  $("styleHint").textContent = focused ? "\uC8FC\uC81C\uC640 \uBAA9\uD45C\uB97C \uBD99\uC7A1\uACE0, \uC790\uC720\uB86D\uAC8C \uC0C8 \uC0DD\uAC01\uC744 \uBCF4\uD0DC\uC694." : "\uC5F0\uC0C1\uACFC \uB18D\uB2F4\uC774 \uC790\uC720\uB86D\uAC8C \uC774\uC5B4\uC9C0\uB294 \uAE30\uC874 \uC7AC\uBBF8 \uBC84\uC804\uC774\uC5D0\uC694.";
};
$("mode").onchange = () => {
  $("modeHint").textContent = $("mode").value === "mock" ? "\uCCB4\uD5D8 \uBAA8\uB4DC\uB294 \uC2E4\uC81C AI \uC751\uB2F5\uC774 \uC544\uB2D9\uB2C8\uB2E4." : config?.provider_wait?.reason === "daily_quota_exhausted" && config.provider_wait.seconds > 0 ? "\uC624\uB298\uC758 AI \uC694\uCCAD \uD55C\uB3C4\uC5D0 \uB3C4\uB2EC\uD588\uC5B4\uC694. \uD55C\uB3C4\uAC00 \uAC31\uC2E0\uB41C \uB4A4 \uC2E4\uC81C \uB300\uD654\uB97C \uC774\uC5B4\uAC08 \uC218 \uC788\uC5B4\uC694." : `${config?.provider_name}\uC5D0 \uC2E4\uC81C \uC694\uCCAD\uC744 \uBCF4\uB0C5\uB2C8\uB2E4. \uC11C\uBC84\uC5D0 \uC124\uC815\uB41C \uACF5\uAE09\uC790\uC758 \uD55C\uB3C4\uC640 \uC0AC\uC6A9\uB8CC\uAC00 \uC801\uC6A9\uB429\uB2C8\uB2E4.`;
};
$("setupForm").onsubmit = async (e) => {
  e.preventDefault();
  if (creating) return;
  if (step === 1) {
    if (!$("topic").value.trim()) {
      $("topicError").textContent = "\uC774\uC57C\uAE30\uD560 \uC8FC\uC81C\uB97C \uC785\uB825\uD574 \uC8FC\uC138\uC694.";
      $("topic").setAttribute("aria-invalid", "true");
      $("topic").focus();
      return;
    }
    step = 2;
    showStep();
    return;
  }
  if (!selected.size) {
    step = 2;
    showStep();
    $("agentError").textContent = "\uCE5C\uAD6C\uB97C \uD55C \uBA85 \uC774\uC0C1 \uC120\uD0DD\uD574 \uC8FC\uC138\uC694.";
    return;
  }
  if (step === 2) {
    step = 3;
    showStep();
    return;
  }
  creating = true;
  showStep();
  error();
  try {
    const s = await api("/api/sessions", { topic: $("topic").value.trim(), agent_ids: [...selected], theme: document.querySelector("[name=theme]:checked").value, mode: $("mode").value, replace_active: true, conversation_style: $("conversationStyle").value, goal: $("conversationStyle").value === "focused" ? $("conversationGoal").value.trim() : "" });
    adopt(s);
    show(s);
    $("userText").focus();
  } catch (e2) {
    error(e2.message);
  } finally {
    creating = false;
    showStep();
  }
};
function show(session) {
  navigationEpoch++;
  current = session;
  saved.activeProject = saved.sessionProjects[session.id] || "default";
  setFeed(saved.inspectorOpen && !matchMedia("(max-width:1100px)").matches, false);
  const url = new URL(location.href);
  url.searchParams.set("session", session.id);
  url.hash = "chat";
  history.replaceState(null, "", url);
  renderChat();
  route();
}
function adopt(s) {
  disconnect();
  live = s;
  current = s;
  saved.sessionProjects[s.id] = saved.activeProject;
  saved.activeId = s.id;
  historyItems = [s, ...historyItems.filter((x) => x.id !== s.id)];
  persist();
  sending = false;
  controlling = false;
  $("userText").value = "";
  $("userTextCount").textContent = "0 / 2000";
  $("chatNotice").textContent = "";
  $("newMessages").hidden = true;
  error();
  restoreWait(s);
  connect(s.id);
}
function clearActive(id) {
  saved.activeId = null;
  try {
    const stored = JSON.parse(localStorage.getItem(KEY));
    if (stored?.activeId && stored.activeId !== id) {
      saved.activeId = stored.activeId;
      return;
    }
  } catch {
  }
  persist();
}
function newTopic() {
  navigationEpoch++;
  step = 1;
  showStep();
  const url = new URL(location.href);
  url.searchParams.delete("session");
  url.hash = "home";
  history.replaceState(null, "", url);
  route();
  $("topic").focus();
}
$("newTopicButton").onclick = newTopic;
function setWait(data, base = Date.now()) {
  if (!data || !Number.isFinite(data.seconds)) return;
  const deadline = base + data.seconds * 1e3;
  if (deadline > waitUntil) {
    waitUntil = deadline;
    waitReason = data.reason || "provider_retry";
  }
  renderWait();
}
function restoreWait(s) {
  waitUntil = 0;
  waitReason = "";
  if (s.provider_wait) setWait(s.provider_wait);
  else {
    const recent = [...s.events || []].reverse().find((e) => e.type === "api_wait" || e.type === "provider_error" && e.data.code === "rate_limited");
    if (recent) setWait({ seconds: recent.data.seconds ?? recent.data.retry_after, reason: recent.data.reason || "provider_retry" }, recent.timestamp * 1e3);
  }
  renderWait();
}
function renderWait() {
  const daily = waitReason === "daily_quota_exhausted";
  const active = current?.id === live?.id && (live?.status === "running" || daily && live?.status === "paused");
  const seconds = Math.ceil((waitUntil - Date.now()) / 1e3);
  $("waitBanner").hidden = !active || seconds <= 0;
  $("waitPause").hidden = daily;
  document.body.dataset.waiting = active && seconds > 0 ? "true" : "false";
  if (seconds > 0) {
    $("waitTitle").textContent = daily ? "\uC624\uB298\uC758 AI \uC694\uCCAD \uD55C\uB3C4\uC5D0 \uB3C4\uB2EC\uD588\uC5B4\uC694" : `${waitReason === "provider_retry" ? "AI \uC694\uCCAD \uD55C\uB3C4\uB85C \uB300\uAE30 \uC911" : "\uC124\uC815\uD55C \uD638\uCD9C \uAC04\uACA9\uC73C\uB85C \uB300\uAE30 \uC911"} \xB7 \uC57D ${seconds}\uCD08`;
    $("waitText").textContent = daily ? `\uD14C\uC774\uBE14\uC744 \uC7A0\uAE50 \uBA48\uCD94\uACE0 \uB300\uD654\uB97C \uBCF4\uAD00\uD588\uC5B4\uC694. \uC608\uC0C1 \uC7AC\uC2DC\uB3C4 \uC2DC\uC810\uC740 ${new Date(waitUntil).toLocaleString("ko-KR", { month: "long", day: "numeric", hour: "numeric", minute: "2-digit" })}\uC774\uC5D0\uC694. \uD55C\uB3C4\uAC00 \uAC31\uC2E0\uB41C \uB4A4 \uB2E4\uC2DC \uC774\uC57C\uAE30\uD560 \uC218 \uC788\uC5B4\uC694.` : "\uC790\uB3D9\uC73C\uB85C \uB2E4\uC2DC \uC2DC\uB3C4\uD569\uB2C8\uB2E4. \uB0B4 \uBC1C\uC5B8\uC740 \uC9C0\uAE08\uB3C4 \uB0A8\uAE38 \uC218 \uC788\uC5B4\uC694.";
  }
  renderAgentStates();
  controls();
}
setInterval(renderWait, 1e3);
function renderAgentStates() {
  if (!current) return;
  const waiting = current.id === live?.id && live.status === "running" && waitUntil > Date.now();
  $("agentStates").replaceChildren(...AGENTS.map((a) => {
    const state = current.agents.find((x) => x.id === a.id);
    const n = el("div", "agent-status " + a.id);
    n.append(el("strong", "", a.name), el("small", "", !state ? "\uC774\uBC88\uC5D4 \uB4E3\uAE30\uB9CC" : waiting ? "\uC694\uCCAD \uD55C\uB3C4 \uB300\uAE30" : state.typing ? "\uC785\uB825 \uC911\u2026" : STATE[state.state] || "\uB4E3\uB294 \uC911"));
    return n;
  }));
}
function controls() {
  if (!current) return;
  if (["ended", "archived"].includes(current.status)) $("connection").textContent = "저장된 기록";
  const active = ["running", "paused"].includes(current.status) && current.id === live?.id;
  $("pauseButton").disabled = !active || controlling || waitReason === "daily_quota_exhausted" && waitUntil > Date.now();
  $("endButton").disabled = !active || controlling;
  $("sendButton").disabled = !active || sending || !$("userText").value.trim();
  $("userText").disabled = !active;
  $("pauseButton").textContent = current.status === "paused" ? "\uB2E4\uC2DC \uC774\uC57C\uAE30\uD558\uAE30" : "\uC7A0\uAE50 \uC26C\uAE30";
  $("continueButton").hidden = !(active && current.status === "running" && current.awaiting_user && !current.waiting_for_start);
  $("continueButton").disabled = controlling;
  $("sessionStatus").textContent = current.waiting_for_start ? "\uB124 \uCCAB \uC0DD\uAC01\uC744 \uAE30\uB2E4\uB9AC\uB294 \uC911" : current.awaiting_user && current.status === "running" ? "\uC124\uC815\uD55C \uBC1C\uC5B8 \uC218\uB9CC\uD07C \uC774\uC57C\uAE30\uD588\uC5B4\uC694" : STATUS[current.status] || current.status;
  $("chatEyebrow").textContent = `${current.conversation_style === "focused" ? "\uBAA9\uD45C \uC788\uB294 \uBE0C\uB808\uC778\uC2A4\uD1A0\uBC0D" : "\uC790\uC720 \uC218\uB2E4"} \xB7 ${current.mode === "mock" ? "\uCCB4\uD5D8 \uBAA8\uB4DC" : "\uC2E4\uC81C AI"}`;
  $("sessionGoal").hidden = current.conversation_style !== "focused" || !current.goal;
  $("sessionGoal").textContent = current.goal ? `\uC774\uBC88 \uBAA9\uD45C \xB7 ${current.goal}` : "";
  $("sessionGoal").title = current.goal || "";
  $("sessionTopic").textContent = current.topic;
  $("messageCount").textContent = `${current.messages.filter((m) => m.text).length}\uAC1C\uC758 \uC0DD\uAC01`;
  $("typingIndicator").textContent = current.status === "running" && waitUntil <= Date.now() ? current.agents.filter((a) => a.typing).map((a) => AGENTS.find((x) => x.id === a.id)?.name || a.name).join(", ") + (current.agents.some((a) => a.typing) ? " \xB7 \uC0DD\uAC01\uC744 \uBCF4\uD0DC\uB294 \uC911\u2026" : "") : "";
  $("composerHint").textContent = !active ? "\uB9C8\uCE5C \uB300\uD654\uB294 \uC77D\uAE30 \uC804\uC6A9\uC785\uB2C8\uB2E4." : current.status === "paused" ? "\uC26C\uB294 \uB3D9\uC548\uC5D0\uB3C4 \uB0B4 \uBC1C\uC5B8\uC744 \uB0A8\uAE38 \uC218 \uC788\uC5B4\uC694." : current.waiting_for_start ? "\uCCAB \uC0DD\uAC01\uC744 \uBCF4\uB0B4\uBA74 \uD568\uAED8 \uC2DC\uC791\uD574 \xB7 Enter\uB85C \uBCF4\uB0B4\uAE30" : "\uD3B8\uD558\uAC8C \uB07C\uC5B4\uB4E4\uC5B4\uB3C4 \uB3FC \xB7 Enter\uB85C \uBCF4\uB0B4\uAE30";
  $("userText").placeholder = current.waiting_for_start ? "\uC774 \uC8FC\uC81C\uC5D0\uC11C \uBA3C\uC800 \uB5A0\uC624\uB978 \uC0DD\uAC01\uC744 \uB4E4\uB824\uC918." : "\uC0DD\uAC01\uC774 \uB5A0\uC624\uB974\uBA74 \uD3B8\uD558\uAC8C \uB07C\uC5B4\uB4E4\uC5B4.";
  $("resumeBar").hidden = !(live && ["running", "paused"].includes(live.status)) || location.hash === "#chat" && current.id === live.id;
}
function messageKey(m) {
  return `${current.id}:${m.id}`;
}
function messageOptions(m) {
  return { name: m.speaker === "user" ? saved.name : AGENTS.find((a) => a.id === m.speaker)?.name || m.name, marked: saved.ideas.some((x) => x.key === messageKey(m)), onSave: () => toggleIdea(m) };
}
function renderMessages() {
  if (!current) return;
  const list = $("messages"), nearBottom = list.scrollTop + list.clientHeight >= list.scrollHeight - 80, oldScroll = list.scrollTop;
  list.replaceChildren(...current.messages.filter((m) => m.text).map((m) => MessageRow(m, messageOptions(m))));
  if (!current.messages.some((m) => m.text)) list.append(empty("\uB300\uD654\uB294 \uC5EC\uAE30 \uC313\uC5EC\uC694.", "\uCCAB \uC0DD\uAC01\uC744 \uBCF4\uB0B4\uBA74 \uCE5C\uAD6C\uB4E4\uACFC \uD568\uAED8 \uC2DC\uC791\uD574\uC694."));
  renderBubbles();
  if (nearBottom) {
    list.scrollTop = list.scrollHeight;
    $("newMessages").hidden = true;
  } else {
    list.scrollTop = oldScroll;
    $("newMessages").hidden = false;
  }
}
$("messages").onscroll = () => {
  if ($("messages").scrollTop + $("messages").clientHeight >= $("messages").scrollHeight - 50) $("newMessages").hidden = true;
};
$("newMessages").onclick = () => {
  $("messages").scrollTop = $("messages").scrollHeight;
  $("newMessages").hidden = true;
};
function renderChat() {
  renderMessages();
  renderAgentStates();
  controls();
  renderWait();
  updateScene();
  syncNote();
  renderSessionIdeas();
  renderSidebar();
}
function disconnect() {
  socketToken++;
  clearTimeout(reconnectTimer);
  if (socket) {
    socket.onclose = null;
    socket.close();
    socket = null;
  }
}
function connect(id, attempt = 0) {
  disconnect();
  const token = socketToken;
  const ws = socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/${id}`);
  const valid = () => token === socketToken && live?.id === id;
  ws.onopen = () => {
    if (!valid()) return;
    $("connection").textContent = "\uC2E4\uC2DC\uAC04 \uC5F0\uACB0\uB428";
  };
  ws.onmessage = (e) => {
    if (!valid()) return;
    try {
      eventReceived(JSON.parse(e.data));
    } catch {
      error("\uB300\uD654 \uC774\uBCA4\uD2B8\uB97C \uC77D\uC9C0 \uBABB\uD588\uC5B4\uC694. \uC5F0\uACB0\uC744 \uBCF5\uAD6C\uD569\uB2C8\uB2E4.");
      ws.close();
    }
  };
  ws.onclose = () => {
    if (!valid()) return;
    $("connection").textContent = "\uC5F0\uACB0 \uBCF5\uAD6C \uC911";
    if (["running", "paused"].includes(live.status)) {
      live.agents.forEach((a) => a.typing = false);
      controls();
      reconnectTimer = setTimeout(() => {
        if (valid()) connect(id, attempt + 1);
      }, Math.min(15e3, 1500 * 2 ** Math.min(attempt, 4)));
    }
  };
}
function eventReceived(event) {
  if (!live || event.session_id !== live.id) return;
  if (event.type === "snapshot") {
    if (event.data.id !== live.id) return;
    const visible = current?.id === live.id;
    live = event.data;
    restoreWait(live);
    if (visible) {
      current = live;
      renderChat();
    }
    return;
  }
  if (event.seq <= live.seq) return;
  live.seq = event.seq;
  live.calls = event.calls ?? live.calls;
  const d = event.data, a = live.agents.find((a2) => a2.id === event.agent_id);
  if (a && d.state) {
    a.state = d.state;
    a.typing = d.typing ?? false;
    if (d.interest) a.interest = d.interest;
  }
  if (["agent_speaking", "user_spoke"].includes(event.type) && !live.messages.some((m) => m.id === d.message.id)) live.messages.push(d.message);
  if (event.type === "speech_chunk") {
    const m = live.messages.find((m2) => m2.id === d.message_id);
    if (m) m.text += d.text;
  }
  if (["agent_finished", "agent_interrupted"].includes(event.type)) {
    const i = live.messages.findIndex((m) => m.id === d.message.id);
    if (i >= 0) live.messages[i] = d.message;
  }
  if (event.type === "api_wait") setWait(d, event.timestamp * 1e3);
  if (event.type === "provider_error") {
    if (d.code === "daily_quota_exhausted") {
      setWait({ seconds: d.retry_after, reason: "daily_quota_exhausted" }, event.timestamp * 1e3);
      $("chatNotice").textContent = "";
    } else if (d.code === "rate_limited") setWait({ seconds: d.retry_after, reason: "provider_retry" }, event.timestamp * 1e3);
    else {
      $("chatNotice").textContent = `AI \uC5F0\uACB0\uC5D0 \uBB38\uC81C\uAC00 \uC788\uC5B4\uC694 (${d.code}). \uC57D ${Math.ceil(d.retry_after || 8)}\uCD08 \uB4A4 \uB2E4\uC2DC \uC2DC\uB3C4\uD569\uB2C8\uB2E4.`;
    }
  }
  if (event.type === "agent_finished") $("chatNotice").textContent = "";
  if (event.type === "conversation_idle") live.awaiting_user = true;
  if (event.type === "conversation_breath") live.awaiting_user = false;
  if (["user_spoke", "conversation_continued", "session_resumed", "agent_speaking"].includes(event.type)) live.awaiting_user = false;
  if (event.type === "user_spoke") live.waiting_for_start = false;
  if (event.type === "session_paused") live.status = "paused";
  if (event.type === "session_resumed") live.status = "running";
  if (event.type === "session_ended") {
    live.status = "ended";
    refreshSessionList();
    clearActive(live.id);
    disconnect();
    toast("\uB300\uD654\uB97C \uAE30\uB85D\uC5D0 \uC800\uC7A5\uD588\uC5B4\uC694.");
  }
  if (current?.id === live.id) {
    current = live;
    if (["agent_speaking", "user_spoke", "speech_chunk", "agent_finished", "agent_interrupted"].includes(event.type)) renderMessages();
    controls();
    renderWait();
    updateScene();
  }
}
$("userText").oninput = () => {
  $("userTextCount").textContent = `${$("userText").value.length} / 2000`;
  controls();
};
$("userText").onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $("messageForm").requestSubmit();
  }
};
$("messageForm").onsubmit = async (e) => {
  e.preventDefault();
  if (sending || !current || !["running", "paused"].includes(current.status) || current.id !== live?.id) return;
  const text = $("userText").value.trim(), id = current.id, input = $("userText").value;
  if (!text) return;
  sending = true;
  controls();
  $("chatNotice").textContent = "";
  try {
    await api(`/api/sessions/${id}/message`, { text });
    if (current?.id === id && live?.id === id && $("userText").value === input) {
      $("userText").value = "";
      $("userText").dispatchEvent(new Event("input"));
    }
  } catch (e2) {
    if (current?.id === id && live?.id === id) $("chatNotice").textContent = e2.message;
  } finally {
    if (live?.id === id) {
      sending = false;
      controls();
    }
  }
};
async function control(action) {
  if (controlling || current?.id !== live?.id) return;
  const id = live.id, token = socketToken;
  controlling = true;
  controls();
  try {
    const s = await api(`/api/sessions/${id}/${action}`, {});
    if (live?.id !== id || current?.id !== id || token !== socketToken) return;
    if (s.seq >= live.seq) {
      live = s;
      current = s;
      restoreWait(s);
    }
    if (action === "end") {
      clearActive(id);
      disconnect();
      $("connection").textContent = "\uC800\uC7A5\uB41C \uAE30\uB85D";
      toast("\uB300\uD654\uB97C \uAE30\uB85D\uC5D0 \uC800\uC7A5\uD588\uC5B4\uC694.");
    }
    renderChat();
  } catch (e) {
    if (current?.id === id && token === socketToken) $("chatNotice").textContent = e.message;
  } finally {
    if (live?.id === id) {
      controlling = false;
      controls();
    }
  }
}
$("pauseButton").onclick = () => control(current.status === "paused" ? "resume" : "pause");
$("waitPause").onclick = () => control("pause");
$("endButton").onclick = () => endModal.open();
$("cancelEnd").onclick = () => endModal.close();
$("confirmEnd").onclick = () => {
  endModal.close();
  control("end");
};
$("exportButton").onclick = async () => {
  try {
    download(await api("/api/sessions/" + current.id), `bstom-${current.id}.json`);
  } catch (e) {
    toast(e.message);
  }
};
function toggleIdea(m) {
  const key = messageKey(m), existing = saved.ideas.findIndex((x) => x.key === key);
  if (existing >= 0) {
    removeIdea(key);
    return;
  }
  saved.ideas.unshift({ key, sessionId: current.id, messageId: m.id, text: m.text, name: m.speaker === "user" ? saved.name : AGENTS.find((a) => a.id === m.speaker)?.name || m.name, topic: current.topic, savedAt: Date.now(), mode: current.mode });
  const ok = persist();
  updateCounts();
  renderMessages();
  if (ok) toast("\uC544\uC774\uB514\uC5B4\uB97C \uBCF4\uAD00\uD588\uC5B4\uC694.");
}
function removeIdea(key) {
  const index = saved.ideas.findIndex((x) => x.key === key);
  if (index < 0) return;
  const [item] = saved.ideas.splice(index, 1);
  persist();
  updateCounts();
  renderIdeas();
  if (current) renderMessages();
  toast("\uBCF4\uAD00\uD568\uC5D0\uC11C \uAEBC\uB0C8\uC5B4\uC694.", () => {
    if (!saved.ideas.some((x) => x.key === key)) saved.ideas.splice(Math.min(index, saved.ideas.length), 0, item);
    persist();
    updateCounts();
    renderIdeas();
    if (current) renderMessages();
    toast("\uB2E4\uC2DC \uBCF4\uAD00\uD588\uC5B4\uC694.");
  });
}
function empty(title, text, href, label) {
  const n = el("div", "empty-state");
  n.append(el("h2", "", title), el("p", "small", text));
  if (href) {
    const a = el("a", "primary", label);
    a.href = href;
    n.append(a);
  }
  return n;
}
function ideaOptions(x, compact = false) {
  return { compact, onOpen: () => openHistory(x.sessionId), onEdit: () => openIdeaEditor(x), onRemove: () => removeIdea(x.key) };
}
function renderIdeas() {
  const query = $("ideaSearch").value.trim().toLowerCase(), items = saved.ideas.filter((x) => (x.text + " " + (x.title || "") + " " + x.topic).toLowerCase().includes(query));
  $("ideaList").replaceChildren(...items.map((x) => IdeaCard(x, ideaOptions(x))));
  if (!items.length) $("ideaList").append(empty(query ? "\uAC80\uC0C9 \uACB0\uACFC\uAC00 \uC5C6\uC5B4\uC694." : "\uC544\uC9C1 \uBCF4\uAD00\uD55C \uC0DD\uAC01\uC774 \uC5C6\uC5B4\uC694.", query ? "\uB2E4\uB978 \uAC80\uC0C9\uC5B4\uB85C \uCC3E\uC544\uBCF4\uC138\uC694." : "\uB300\uD654 \uB9D0\uD48D\uC120\uC758 \uC544\uC774\uB514\uC5B4 \uBCF4\uAD00\uC744 \uB20C\uB7EC \uBCF4\uC138\uC694.", "#home", "\uD14C\uC774\uBE14 \uC2DC\uC791\uD558\uAE30 \u2197"));
  $("exportIdeas").disabled = !saved.ideas.length;
}
function renderSessionIdeas() {
  if (!current) return;
  const items = saved.ideas.filter((x) => x.sessionId === current.id);
  $("sessionIdeas").replaceChildren(...items.map((x) => IdeaCard(x, ideaOptions(x, true))));
  if (!items.length) $("sessionIdeas").append(empty("\uC544\uC9C1 \uBCF4\uAD00\uD55C \uC0DD\uAC01\uC774 \uC5C6\uC5B4\uC694.", "\uB9D0\uD48D\uC120\uC774\uB098 Flow\uC5D0\uC11C \uB9C8\uC74C\uC5D0 \uB4DC\uB294 \uC0DD\uAC01\uC744 \uBCF4\uAD00\uD574\uC694."));
}
function syncNote() {
  if (!current || noteSessionId === current.id) return;
  noteSessionId = current.id;
  note.input.value = saved.notes[current.id] || "";
  $("noteStatus").textContent = "\uC774 \uBE0C\uB77C\uC6B0\uC800\uC5D0 \uC790\uB3D9 \uC800\uC7A5\uB3FC\uC694.";
}
$("ideaSearch").oninput = renderIdeas;
$("exportIdeas").onclick = () => download({ version: 1, ideas: saved.ideas }, "bstom-ideas.json");
function renderHistory() {
  const q = $("historySearch").value.trim().toLowerCase(), items = historyItems.filter((s) => s.topic.toLowerCase().includes(q));
  $("historyList").replaceChildren(...items.map((s) => {
    const n = Card("history-card"), info = el("div");
    info.append(el("h2", "", s.topic), el("p", "", `${STATUS[s.status] || s.status} \xB7 ${s.mode === "mock" ? "\uCCB4\uD5D8 \uBAA8\uB4DC" : "\uC2E4\uC81C AI"}`));
    const actions = el("div", "history-actions"), b = el("button", "secondary", "\uB300\uD654 \uBCF4\uAE30 \u2197"), again = el("button", "text-button", "\uC774 \uC8FC\uC81C\uB85C \uC0C8 \uD14C\uC774\uBE14");
    b.onclick = () => openHistory(s.id);
    again.onclick = () => {
      $("topic").value = s.topic;
      $("topic").dispatchEvent(new Event("input"));
      newTopic();
    };
    actions.append(b, again);
    n.append(info, actions);
    return n;
  }));
  if (!items.length) $("historyList").append(empty(historyError ? "\uAE30\uB85D\uC744 \uBD88\uB7EC\uC624\uC9C0 \uBABB\uD588\uC5B4\uC694." : q ? "\uAC80\uC0C9 \uACB0\uACFC\uAC00 \uC5C6\uC5B4\uC694." : "\uCCAB \uBC88\uC9F8 \uD14C\uC774\uBE14\uC744 \uAE30\uB2E4\uB9AC\uACE0 \uC788\uC5B4\uC694.", historyError || "\uC0C8\uB85C\uC6B4 \uB300\uD654\uB97C \uC2DC\uC791\uD558\uBA74 \uC5EC\uAE30\uC5D0 \uAE30\uB85D\uB429\uB2C8\uB2E4."));
}
async function loadHistory() {
  $("refreshHistory").disabled = true;
  historyError = "";
  $("historyList").replaceChildren(el("p", "muted", "\uAE30\uB85D\uC744 \uBD88\uB7EC\uC624\uB294 \uC911\u2026"));
  try {
    historyItems = (await api("/api/sessions")).sort((a, b) => (b.updated_at || 0) - (a.updated_at || 0));
  } catch (e) {
    historyError = e.message;
  } finally {
    $("refreshHistory").disabled = false;
    renderHistory();
    renderSidebar();
    renderProfileSummary();
  }
}
async function openHistory(id) {
  const epoch = navigationEpoch;
  try {
    const s = await api("/api/sessions/" + id);
    if (epoch !== navigationEpoch) return;
    if (["running", "paused"].includes(s.status)) {
      if (live && live.id !== id && ["running", "paused"].includes(live.status)) {
        toast("\uD604\uC7AC \uD14C\uC774\uBE14\uC744 \uB9C8\uCE5C \uB4A4 \uB2E4\uB978 \uC9C4\uD589 \uC911\uC778 \uD14C\uC774\uBE14\uC744 \uC5F4\uC5B4 \uC8FC\uC138\uC694.");
        return;
      }
      live = s;
      saved.activeId = id;
      persist();
      connect(id);
      restoreWait(s);
    } else $("connection").textContent = "\uC800\uC7A5\uB41C \uAE30\uB85D";
    show(s);
  } catch (e) {
    if (epoch === navigationEpoch) error(e.message);
  }
}
$("refreshHistory").onclick = loadHistory;
$("historySearch").oninput = renderHistory;
$("profileForm").onsubmit = (e) => {
  e.preventDefault();
  const name = $("displayName").value.trim();
  if (!name) {
    $("profileStatus").textContent = "\uC774\uB984 \uB610\uB294 \uBCC4\uBA85\uC744 \uC785\uB825\uD574 \uC8FC\uC138\uC694.";
    return;
  }
  saved.name = name;
  const ok = persist();
  updateCounts();
  if (current) renderMessages();
  renderProfileSummary();
  $("profileStatus").textContent = ok ? "\uC774 \uBE0C\uB77C\uC6B0\uC800\uC5D0 \uC800\uC7A5\uD588\uC5B4\uC694." : "\uC800\uC7A5\uD558\uC9C0 \uBABB\uD588\uC5B4\uC694. \uBE0C\uB77C\uC6B0\uC800 \uC800\uC7A5 \uACF5\uAC04\uC744 \uD655\uC778\uD574 \uC8FC\uC138\uC694.";
};
async function init() {
  renderChoices();
  showStep();
  updateCounts();
  route();
  if (storageWarning) error(storageWarning);
  try {
    config = await api("/api/config");
    const option = $("mode").options[1];
    option.disabled = !config.live_available;
    option.textContent = `\uC2E4\uC81C AI \xB7 ${config.provider_name}${config.live_available ? "" : " (\uC11C\uBC84 \uC124\uC815 \uD544\uC694)"}`;
    $("mode").value = config.default_mode === "compatible" && config.live_available ? "compatible" : "mock";
    $("mode").onchange();
    $("providerStatus").textContent = `${config.provider_name} \xB7 ${config.model} \xB7 ${config.live_available ? "\uC11C\uBC84 \uC124\uC815\uB428 (\uC5F0\uACB0 \uC131\uACF5\uC740 \uB300\uD654 \uC2DC\uC791 \uD6C4 \uD655\uC778)" : "\uC2E4\uC81C AI \uC124\uC815 \uD544\uC694"}`;
    $("appMode").textContent = $("mode").value === "compatible" ? "LOCAL WORKSPACE \xB7 \uC2E4\uC81C AI \uAE30\uBCF8" : "LOCAL WORKSPACE \xB7 \uCCB4\uD5D8 \uBAA8\uB4DC \uAE30\uBCF8";
    if (saved.activeId) {
      try {
        const s = await api("/api/sessions/" + saved.activeId);
        if (["running", "paused"].includes(s.status)) {
          live = s;
          current = s;
          connect(s.id);
          restoreWait(s);
          renderChat();
          route();
        } else {
          saved.activeId = null;
          persist();
        }
      } catch {
        saved.activeId = null;
        persist();
        toast("\uC774\uC804 \uD14C\uC774\uBE14\uC740 \uC11C\uBC84\uC5D0\uC11C \uCC3E\uC744 \uC218 \uC5C6\uC5B4\uC694. \uAE30\uB85D \uD654\uBA74\uC744 \uD655\uC778\uD574 \uC8FC\uC138\uC694.");
      }
    }
    const linked = new URLSearchParams(location.search).get("session");
    if (linked && location.hash === "#chat") await openHistory(linked);
  } catch (e) {
    error(e.message);
    $("providerStatus").textContent = e.message;
  }
}
function renderBubbles() {
  if (!current) return;
  const recent = [...current.messages].reverse(), ai = recent.find((m) => m.text && m.speaker !== "user"), user = recent.find((m) => m.text && m.speaker === "user");
  const visible = [ai, user].filter(Boolean);
  $("speechBubbles").replaceChildren(...visible.map((m) => SpeechBubble(m, messageOptions(m))));
  if (!visible.length) $("speechBubbles").append(el("p", "speech-start", current.waiting_for_start ? "\uB124 \uCCAB \uC0DD\uAC01\uBD80\uD130 \uC2DC\uC791\uD558\uC790. \uC544\uB798\uC5D0 \uD55C\uB9C8\uB514 \uB0A8\uACA8\uC918." : "\uC7A0\uAE50 \uC0DD\uAC01\uC744 \uBCF4\uD0DC\uB294 \uC911\u2026"));
}
function setFeed(open, focus = true) {
  inspector.setOpen(open, focus, false);
  if (open) {
    $("messages").scrollTop = $("messages").scrollHeight;
    $("newMessages").hidden = true;
  }
}
$("continueButton").onclick = () => control("continue");
let editingIdeaKey = null;
function openIdeaEditor(item, sessionId = null) {
  editingIdeaKey = item?.key || null;
  ideaSessionId = sessionId;
  $("ideaDialogTitle").textContent = item ? "\uC544\uC774\uB514\uC5B4 \uC218\uC815" : "\uC0C8 \uC544\uC774\uB514\uC5B4 \uC791\uC131";
  $("ideaTitle").value = item?.title || "";
  $("ideaText").value = item?.text || "";
  $("ideaError").textContent = "";
  ideaModal.open();
  $("ideaTitle").focus();
}
$("newIdea").onclick = () => openIdeaEditor();
$("cancelIdea").onclick = () => {
  ideaModal.close();
};
$("ideaForm").onsubmit = (e) => {
  e.preventDefault();
  const text = $("ideaText").value.trim(), title = $("ideaTitle").value.trim();
  if (!text) {
    $("ideaError").textContent = "\uC544\uC774\uB514\uC5B4 \uB0B4\uC6A9\uC744 \uC785\uB825\uD574 \uC8FC\uC138\uC694.";
    $("ideaText").focus();
    return;
  }
  if (editingIdeaKey) {
    const item = saved.ideas.find((x) => x.key === editingIdeaKey);
    if (item) {
      item.text = text;
      item.title = title;
    }
  } else saved.ideas.unshift({ key: crypto.randomUUID(), sessionId: ideaSessionId || "", messageId: "", title, text, name: saved.name, topic: ideaSessionId ? current.topic : "\uC9C1\uC811 \uC791\uC131\uD55C \uBA54\uBAA8", savedAt: Date.now(), mode: "note" });
  const ok = persist();
  updateCounts();
  renderIdeas();
  if (current) renderMessages();
  ideaModal.close();
  if (ok) toast(editingIdeaKey ? "\uC544\uC774\uB514\uC5B4\uB97C \uC218\uC815\uD588\uC5B4\uC694." : "\uC544\uC774\uB514\uC5B4\uB97C \uBCF4\uAD00\uD588\uC5B4\uC694.");
};
function renderSidebar() {
  ProjectSidebar({
    projects: saved.projects,
    activeProject: saved.activeProject,
    sessions: historyItems,
    sessionProjects: saved.sessionProjects,
    currentId: location.hash === "#chat" ? current?.id : null,
    onProject: (id) => {
      saved.activeProject = id;
      persist();
      renderSidebar();
    },
    onSession: (id) => {
      sidebar.set(false, false);
      openHistory(id);
    }
  });
}
async function refreshSessionList() {
  try {
    historyItems = (await api("/api/sessions")).sort((a, b) => (b.updated_at || 0) - (a.updated_at || 0));
    renderSidebar();
    renderProfileSummary();
  } catch {
  }
}
function renderProfileSummary() {
  const name = el("div", "summary-name");
  name.append(el("strong", "", saved.name), el("small", "", "\uB098\uB9CC\uC758 \uC0DD\uAC01 \uD14C\uC774\uBE14"));
  const sessions = el("div");
  sessions.append(el("strong", "", String(historyItems.length)), el("small", "", "\uB300\uD654 \uAE30\uB85D"));
  const ideas = el("div");
  ideas.append(el("strong", "", String(saved.ideas.length)), el("small", "", "\uC800\uC7A5\uD55C \uC544\uC774\uB514\uC5B4"));
  $("profileSummary").replaceChildren(name, sessions, ideas);
}
$("sidebarNewSession").onclick = () => {
  sidebar.set(false, false);
  newTopic();
};
$("newProject").onclick = () => {
  $("projectName").value = "";
  projectModal.open();
  $("projectName").focus();
};
$("cancelProject").onclick = () => projectModal.close();
$("projectForm").onsubmit = (e) => {
  e.preventDefault();
  const name = $("projectName").value.trim();
  if (!name) return;
  const id = crypto.randomUUID();
  saved.projects.push({ id, name });
  saved.activeProject = id;
  persist();
  projectModal.close();
  renderSidebar();
  toast("\uD504\uB85C\uC81D\uD2B8\uB97C \uB9CC\uB4E4\uC5C8\uC5B4\uC694. \uC0C8 \uC138\uC158\uC744 \uC5F4\uC5B4 \uC0DD\uAC01\uC744 \uB098\uB220 \uBCF4\uC138\uC694.");
};
$("newSessionIdea").onclick = () => {
  if (current) openIdeaEditor(null, current.id);
};
init().then(refreshSessionList);
