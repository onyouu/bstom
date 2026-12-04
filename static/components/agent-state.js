const X = { naru: 478, sol: 255, mio: 674, user: 422 };
function agentStates(session, selected = ["naru", "sol", "mio"], previousSpeaker = null) {
  const latest = [...session?.messages || []].reverse().find((m) => m.text);
  const speaker = session?.status === "running" && !session.waiting_for_start ? latest?.speaker : null;
  return Object.fromEntries(Object.keys(X).map((id) => {
    const agent = session?.agents?.find((a) => a.id === id);
    const participating = id === "user" || selected.includes(id);
    const active = session?.status === "running" && !session.waiting_for_start;
    const talking = active && speaker === id && (id === "user" || agent?.state === "SPEAKING");
    const thinking = active && (agent?.typing || ["THINKING", "WANTS_TO_SPEAK"].includes(agent?.state)) && !talking;
    return [id, {
      mode: !active || !participating ? "idle" : talking ? "speaking" : thinking ? "thinking" : "listening",
      lookX: speaker && speaker !== id ? Math.max(-1, Math.min(1, (X[speaker] - X[id]) / 500)) : 0,
      talking: Boolean(talking),
      expression: thinking ? "curious" : "neutral",
      react: Boolean(active && participating && speaker && speaker !== previousSpeaker && speaker !== id)
    }];
  }));
}
class Agent {
  constructor(node, id) {
    this.node = node;
    this.id = id;
    this.adapter = null;
    this.state = null;
  }
  connect(adapter) {
    this.adapter?.dispose?.();
    this.adapter = adapter;
    if (this.state) adapter?.update({ ...this.state });
  }
  update(state) {
    this.state = { ...state };
    this.node.dataset.mode = state.mode;
    this.node.dataset.lookX = String(state.lookX);
    this.node.dataset.expression = state.expression;
    this.node.dataset.talking = String(state.talking);
    this.node.dataset.react = String(state.react);
    this.adapter?.update({ ...state });
  }
  dispose() {
    this.adapter?.dispose?.();
    this.adapter = null;
  }
}
export {
  Agent,
  agentStates
};
