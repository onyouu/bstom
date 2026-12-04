import { element } from "./ui.js";
import { Agent, agentStates } from "./agent-state.js";
const SCENE_ASSET = "/static/assets/scene-v03/scene_approved_reference.jpg";
const SCENE_SIZE = { width: 855, height: 595 };
const AGENT_CROPS = {
  naru: { x: 411, y: 144, size: 143 },
  sol: { x: 218, y: 244, size: 118 },
  mio: { x: 606, y: 267, size: 119 },
  user: { x: 342, y: 395, size: 134 }
};
const AGENT_ANCHORS = {
  naru: { x: 396, y: 109, width: 164, height: 174 },
  sol: { x: 181, y: 191, width: 149, height: 184 },
  mio: { x: 599, y: 213, width: 150, height: 183 },
  user: { x: 332, y: 376, width: 180, height: 217 }
};
function BrainstormScene() {
  const node = element("div", "brainstorm-scene");
  node.id = "sceneHost";
  node.dataset.artwork = "v03-original";
  node.setAttribute("role", "group");
  node.setAttribute("aria-label", "\uBE0C\uB808\uC778\uC2A4\uD1A0\uBC0D \uD14C\uC774\uBE14");
  const stage = element("div", "scene-stage");
  stage.dataset.component = "BrainstormScene";
  const artwork = element("img", "scene-original");
  artwork.src = SCENE_ASSET;
  artwork.width = SCENE_SIZE.width;
  artwork.height = SCENE_SIZE.height;
  artwork.alt = "v0.3 \uC6D0\uBCF8: \uC67C\uCABD \uBCF4\uB77C, \uB4A4\uCABD \uBBFC\uD2B8, \uC624\uB978\uCABD \uC0B4\uAD6C\uC640 \uC55E\uCABD \uD770 \uC0AC\uC6A9\uC790\uAC00 \uB458\uB7EC\uC549\uC740 \uC6D0\uD0C1. \uADF8\uB9BC \uC18D \uC601\uC5B4 \uB9D0\uD48D\uC120\uC740 \uC6D0\uBCF8 \uC608\uC2DC\uC785\uB2C8\uB2E4.";
  artwork.draggable = false;
  stage.append(artwork);
  const agents = {};
  for (const [id, rect] of Object.entries(AGENT_ANCHORS)) {
    const anchor = element("div", "agent-anchor");
    anchor.dataset.agent = id;
    anchor.setAttribute("aria-hidden", "true");
    Object.assign(anchor.style, { left: `${rect.x / SCENE_SIZE.width * 100}%`, top: `${rect.y / SCENE_SIZE.height * 100}%`, width: `${rect.width / SCENE_SIZE.width * 100}%`, height: `${rect.height / SCENE_SIZE.height * 100}%` });
    stage.append(anchor);
    agents[id] = new Agent(anchor, id);
  }
  const caption = element("small", "scene-example-note", "\uADF8\uB9BC \uC18D \uC601\uC5B4\uB294 \uC6D0\uBCF8 \uC608\uC2DC\uC608\uC694.");
  node.append(stage, caption);
  let previousSpeaker = null;
  return {
    node,
    agents,
    mount(host) {
      if (node.parentElement !== host) host.append(node);
    },
    update(session, selected) {
      const states = agentStates(session, selected, previousSpeaker);
      for (const [id, agent] of Object.entries(agents)) agent.update(states[id]);
      previousSpeaker = session?.status === "running" ? [...session.messages || []].reverse().find((m) => m.text)?.speaker : null;
      document.dispatchEvent(new CustomEvent("bstom-agent-state", { detail: { sessionId: session?.id || null, states } }));
    }
  };
}
export {
  AGENT_ANCHORS,
  AGENT_CROPS,
  BrainstormScene,
  SCENE_ASSET,
  SCENE_SIZE
};
