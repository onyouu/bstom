import asyncio
import dataclasses
import json
import time
from collections import deque
from contextlib import aclosing
from pathlib import Path
from uuid import uuid4

from .llm import BudgetExceeded, ProviderError
from .models import Agent, Decision, Message, Request, State
from .pacing import SPEED, breath, paced_stream, turn_gap
from .dialogue import dialogue_context, response_target
from .prompts import in_language, participation_kinds
from .characters import LANGUAGES, make_agents
from .variety import DRIFT, STALE, drift_fit, has_sentence_end, legacy_turn_shape, tidy_cut, turn_shape
from .thinking import IdeaBoard, asked_part
from .consolidate import agent_notes, apply_model_notes, brief, consolidate, model_messages, new_memory
from .compass import FRESH_BACK, FRESH_LINES, Compass, freshness, newness
from .goal import draft_goal, goal_messages, parse_goal
from .outcome import WORDS, Ledger, assemble_messages, fallback_outcome, finish_outcome, task_view
from .memory import PastTables, here
from .quotes import tidy_quotes
from .config import APP_REVISION
from .safety import CARE, CARE_EN, MASK, STOPPED, find, flag_note, screen, user_state

# Measured on OpenRouter 2026-12 (data/*.jsonl usage events): a speech line about $0.0026, a JEV judgment about
# $0.0005. Used only when a call reports no price (cancelled, failed, or a provider without prices), and
# replaced by the running average of reported prices as soon as there is one.
COST_DEFAULTS = {"speech": 0.0026, "decision": 0.0005, "result": 0.01, "next_topics": 0.005, "goal": 0.002, "memory": 0.003,
                 "meaning": 0.000002}
# Phase 3: how many times a stuck table is moved on (once per six lines) before it may go quiet on its own.
# Wild gets one more try: one worn-out idea is not the whole table running dry.
QUIET_TRIES = {"wild": 3, "balanced": 2, "deep": 2}
LEARNED_COST = {}  # kind -> [count, mean] of reported prices in this server process


@dataclasses.dataclass
class CallRecord:
    id: str
    kind: str
    model: str
    prompt: str | None
    estimate: float
    started: float
    usage: dict | None = None
    agent_id: str | None = None
    sent: int = 0  # Phase 4: the gate's token estimate for the request (input bytes / 2 + reserved output)


class Session:
    def __init__(self, topic, provider, settings, mode="mock", agent_ids=None, theme="mint", conversation_style="free", goal="", drift="balanced", speed="normal", language="ko"):
        if conversation_style not in ("free", "focused"):
            raise ValueError("unknown_conversation_style")
        if drift not in DRIFT:
            raise ValueError("unknown_drift")
        if speed not in SPEED:
            raise ValueError("unknown_speed")
        if language not in LANGUAGES:
            raise ValueError("unknown_language")
        self.language = language
        self.drift = drift
        self.speed = speed
        self.id = str(uuid4())
        self.topic, self.provider, self.settings, self.mode = topic, provider, settings, mode
        self.agents = make_agents(agent_ids, language=language)
        self.theme = theme
        self.conversation_style = conversation_style
        self.goal = goal.strip()
        self.goal_source = "given" if self.goal else ""
        self.goal_task = None
        self.focus_id = None  # the user's line that turned the table to a new question; the topic before that
        self.messages = []
        self.retained_message_ids = []
        self.events = deque(maxlen=2000)
        self.subscribers = set()
        self.seq = self.revision = self.epoch = self.calls = 0
        self.call_counts = {"decision": 0, "speech": 0}
        self.status = "created"
        self.requests = {}
        self.tasks = []
        self.speech_task = None
        self.active_message = None
        self.active_agent = None
        self.interrupt_reason = ""
        self.interruption_chain = 0
        self.last_finished_at = -1e9
        self.last_finished_text = ""
        self.last_finished_speaker = None
        self.autonomous_turns = 0
        self.recent_shapes, self.recent_moves = [], []
        self.awaiting_user = False
        self.waiting_for_start = False
        self.continuation_at = 0
        self.control = asyncio.Lock()
        self.started = time.monotonic()
        self.paused_at = None
        self.end_reason = None
        self.last_viewer = time.monotonic()
        self.auto_paused = False  # paused because nobody was watching, not by the user
        self.user_typing_until = 0.0  # monotonic time the user's "typing" signal lapses
        # Who opened the table: "local" (this PC), "share" with the visitor's random cookie id (no name), or "agent"
        # (somebody's AI assistant, agentdoor.py).
        self.source, self.visitor = "local", None
        self.user_name = ""  # the name the visitor set in their profile, for the developer view
        # Earlier tables with the same person that fit what they last said (memory.py; no model call).
        self.past, self.recalled, self.memory_cue = None, None, False  # recalled: the memory tree's slice (memory.py)
        self.outcome = None
        self.outcome_task = None
        self.outcome_lock = asyncio.Lock()
        self.next_topics = None  # "이건 어때요?": three topics grown out of this table, written once after it ends
        self.next_lock = asyncio.Lock()
        self._ledger_key, self._ledger = None, None
        # Phase 2: the table's shared thinking state (ideas, stances, the user's frame), read from published lines.
        self.board = IdeaBoard(topic)
        self.compass = Compass()  # the invisible hand: table-level coordination, read locally each turn
        self.jev_flow = None   # JEV's latest reading of how the table is moving (None until it answers)
        self.redirects = []    # message counts at which a turn was redirected because the table was stuck
        # Phase 3: where the table is within "running" (active / reflecting / consolidating / quiet; paused and ended
        # stay in `status`), why it went quiet, and what it keeps for its next thoughts (consolidate.py).
        self.phase, self.phase_since = "active", time.time()
        self.quiet_reason, self.quiet_since = None, None
        self.memory_state = new_memory()
        self.consolidation_task = None
        self.resumed_at = None        # message count when a quiet table came back
        self.decision_source = None   # "jev" or "rules": a JEV error must never be read as the table running dry
        self.unsure_rounds = 0        # JEV rounds in a row where no friend cleared the confidence bar
        self.concluded = None         # why this round ended (confidence / saturated / gathered), until the user goes on
        # Who is looking: one entry per open connection (its event queue), True while that page is visible.
        self.viewers = {}
        self.hard_limit = None  # once a hard limit is reached it stays reached for this table
        # Per-table limits count from here: a table reopened after it ended gets a fresh stretch (reopen()).
        self.budget_base = {"messages": 0, "calls": 0, "cost": 0.0}
        self.reopened = 0
        self.wallet = None  # the owner's credits (bstom/credits.py); None = this table is free
        self.spend_cap = None  # the shared visitor spend cap (bstom/spendcap.py); None = not counted
        self.pause_reason = None  # why the table is paused: user, no_viewer, call_budget, cost_budget, provider ...
        self.failures = 0  # consecutive failed speech calls; reset by a finished line or a resume
        self.backoff_until = 0.0  # no new turn starts before this (after a failure)
        self.reserved_cost = 0.0  # estimated price of calls in flight, counted against the budget until they close
        self.call_seq = 0
        self.usage = {"calls": 0, "cost": 0.0, "estimated_cost": 0.0, "prompt_tokens": 0, "completion_tokens": 0,
                      "cached_tokens": 0, "by_kind": {}, "by_status": {},
                      # Phase 4: speech that was paid for but never reached the screen, and lines whose request was
                      # held back by adaptive prefetch.
                      "unused": {"calls": 0, "cost": 0.0, "reasons": {}}, "deferred": {"lines": 0, "seconds": 0.0}}
        self.speech_ms = []  # recent speech call durations: how early a line must be asked for to appear on time
        self.care, self.care_until = None, 0  # gentler friends after the user said they are hurting
        self.safety_flags = []  # categories of hidden lines the next speaker has not been told about yet
        self.side_tasks = set()
        self.meanings, self.meaning_task = {}, None  # line id -> what it means (meaning.py), for the temperature
        directory = Path(settings.data_dir)
        directory.mkdir(parents=True, exist_ok=True)
        self.log_path = directory / f"{self.id}.jsonl"
        self.history_path = directory / f"{self.id}.json"

    def emit(self, event_type, agent_id=None, **data):
        self.seq += 1
        event = {"type": event_type, "session_id": self.id, "agent_id": agent_id,
                 "timestamp": time.time(), "seq": self.seq, "calls": self.calls, "data": data}
        self.events.append(event)
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, ensure_ascii=False) + "\n")
        for queue in list(self.subscribers):
            if queue.full():
                self.subscribers.remove(queue)
                # Receiver closes and reconnects from a complete snapshot.
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait(None)
            else:
                queue.put_nowait(event)
        return event

    def snapshot(self):
        return {"id": self.id, "topic": self.topic, "mode": self.mode, "status": self.status,
                "theme": self.theme,
                "conversation_style": self.conversation_style, "goal": self.goal, "goal_source": self.goal_source,
                "focus_id": self.focus_id, "drift": self.drift, "speed": self.speed, "language": self.language,
                "source": self.source, "visitor": self.visitor, "user_name": self.user_name,
                "retained_message_ids": list(self.retained_message_ids),
                "provider_wait": self.provider.gate.wait_status() if hasattr(self.provider, "gate") else None,
                "seq": self.seq, "calls": self.calls,
                "call_counts": dict(self.call_counts),
                "awaiting_user": self.awaiting_user,
                "thinking": self.thinking().export(),
                "compass": self.compass_view(),
                "phase": self.phase, "quiet_reason": self.quiet_reason, "concluded": self.concluded, "memory": self.memory_state,
                "waiting_for_start": self.waiting_for_start,
                "call_limit": self.settings.session_max_calls,
                "pause_reason": self.pause_reason if self.status == "paused" else None,
                "budget": self.budget_status(),
                "credits": self.wallet.view() if self.wallet is not None else None,
                "usage": self.usage_view(),
                "engine": APP_REVISION,
                "viewers": {"connections": len(self.subscribers), "visible": self.visible_count()},
                "end_reason": self.end_reason,
                "outcome": self.outcome,
                "outcome_pending": bool(self.outcome_task and not self.outcome_task.done()),
                "next_topics": self.next_topics,
                "agents": [agent.public() for agent in self.agents],
                "messages": [message.public() for message in self.messages],
                "events": list(self.events)[-100:]}

    def save(self):
        # Persist on each completed/interrupted/user message and every control action.
        self.history_path.write_text(json.dumps(self.snapshot(), ensure_ascii=False, indent=2), encoding="utf-8")

    def shared_messages(self):
        """The lines as the friends may see them: a flagged line keeps its place but not its words."""
        return [dataclasses.replace(m, text=MASK) if m.flag and m.text else m for m in self.messages]

    def view(self, reflection=0):
        shared = self.shared_messages()
        body_cap = 2 * self.settings.body_hint_after_lines
        if self.settings.session_max_messages:
            body_cap = min(body_cap, self.settings.session_max_messages)
        view = {"topic": self.topic, "conversation_style": self.conversation_style, "goal": self.goal,
                "recent": [m.public() for m in shared[-7:]],
                "early": [m.public() for m in shared[:2]],
                "user_questions": self.user_questions(),
                "task": task_view(self.ledger(), cap=body_cap,
                                  stall=self.settings.stall_hint, body=self.settings.body_hint),
                "message_count": len(self.messages),
                "goal_card": self.settings.goal_card and bool(self.goal),
                "since_user": self.since_user(),
                "active_speaker": self.active_agent.id if self.active_agent else None,
                "reflection": reflection}
        if self.language != "ko":
            view["language"] = self.language
        if self.conversation_style == "focused":
            view["dialogue"] = dialogue_context(shared, self.agents, self.retained_message_ids)
            if self.settings.speech_context == "lean":
                # Phase 4: the three friends' fixed traits for this table go in the speech prompt's cached prefix.
                view["roster"] = [{"id": a.id, "name": a.name, "personality": a.persona, "outlook": a.outlook.get("text", ""),
                                   "curiosity": a.seed_interest} for a in self.agents]
        if self.settings.thinking_engine:
            view["thinking"] = self.table_view()
        users = [m for m in shared if m.speaker == "user" and m.text]
        if memory := self.memory_view(users[-1].text if users else ""):
            view["memory"] = memory
        if self.safety_flags:
            view["safety_note"] = flag_note(self.safety_flags)
        if self.care and len(self.messages) < self.care_until:
            view["care"] = (CARE_EN if self.language == "en" else CARE)[self.care]
        if (self.recalled or self.memory_cue) and view["since_user"] < 4:  # the first few answers to the user
            view["past_memory"], view["memory_cue"] = self.recalled, self.memory_cue
        return view

    def ledger(self):
        """Request, explicit conditions and line links, recomputed from published lines (no model call)."""
        # A flagged line is left out of what the result, the map and the next topics are built from.
        lines = [m for m in self.messages if m.text and not m.flag]
        key = (len(lines), len(lines[-1].text) if lines else 0, self.topic, sum(bool(m.flag) for m in self.messages))
        if key != self._ledger_key:
            self._ledger = Ledger([{"id": m.id, "speaker": m.speaker, "name": m.name, "text": m.text} for m in lines], topic=self.topic,
                                  strict_chains=self.settings.strict_chains, language=self.language)
            self._ledger_key = key
        return self._ledger

    # ---------------------------------------------------------------- Phase 2: thinking state (no model call)

    def thinking(self):
        """The idea board, brought up to date with the published lines (incremental)."""
        return self.board.sync(self.ledger().lines)

    def current_flow(self):
        """How the table is moving: JEV's reading when it gave one since the user last spoke, else the board's."""
        return self.jev_flow or self.thinking().flow()

    def note_reading(self, flow, intent):
        """JEV's answers about the table, from the decision call it already made."""
        board = self.thinking()
        before = self.current_flow()
        if flow:
            self.jev_flow = flow
        if board.apply_intent(intent):
            line = self.ledger().lines[board.frame["last_turn"] - 1]
            self.focus_id = line["id"]
            self.emit("focus_changed", text=self.aim()[0])
        now = self.current_flow()
        if now != before:
            self.emit("thinking_flow", flow=now, by_rules=board.flow(), by_jev=flow)

    def aim(self):
        """What the table is on now, and the turn it began at: the user's newest question when they moved on to
        another one, else the goal card or the topic (turn None). Local, no model call."""
        if self.focus_id and not self.settings.goal_card:  # a goal card is already rewritten from the user's lines
            line = next((l for l in self.ledger().lines if l["id"] == self.focus_id), None)
            if line:
                return asked_part(line["text"]), line["turn"]
        return self.goal or self.topic, None

    def compass_reading(self):
        """The invisible hand's reading of the table (compass.py): its stage and, when something needs
        coordinating, the next line's move. Local, no model call; None when it is switched off."""
        if not (self.settings.thinking_engine and self.settings.compass):
            return None
        goal, since = self.aim()
        return self.compass.read(drift=self.drift, goal=goal, since=since, lines=self.ledger().lines,
                                 board=self.thinking(), count=len(self.messages),
                                 names={a.id: a.name for a in self.agents}, handoff=self.settings.compass_handoff)

    def compass_view(self):
        reading = self.compass_reading()
        if reading is None:
            return None
        return {**self.compass.export(), "stage": reading["stage"], "next": reading.get("kind")}

    def round_end(self):
        """Why this round of talk should end now, or None (YES AND-style ending: the table stops when it has
        nothing it is sure of adding, instead of filling the silence). gathered: the invisible hand narrowed the
        talk to what serves the goal; saturated: still stuck after the mode's tries at moving on."""
        if self.concluded or self.awaiting_user:
            return None
        reading = self.compass_reading()
        if reading and reading.get("kind") == "conclude":
            return "cooled" if self.compass.heat.rounds else "gathered"
        if self.settings.natural_end:
            return self.saturated()
        return None

    def unsure(self, plans):
        """No friend cleared the confidence bar this round (JEV answered, nobody asked to speak, the user's line
        is answered). The first time, the invisible hand makes the next line its last call (an angle the table
        left behind) if this stretch has not had one; without the coordinator the friends only go 'hmm' and are
        judged once more. The second time in a row (or with the last call already spent) the round ends. None
        while it does not apply (a JEV error, the rules fallback, the switch off)."""
        if not (self.settings.natural_end and self.settings.thinking_engine) or self.decision_source != "jev" or not plans:
            return None
        last = next((m for m in reversed(self.messages) if m.text), None)
        if last is None or last.speaker == "user":
            return None
        if (self.compass_reading() or {}).get("kind") == "decide":
            return "last_call"  # the user asked for a choice: the few lines it takes are said even by unsure friends
        self.unsure_rounds += 1
        if self.unsure_rounds >= 2:
            return "confidence"
        if self.settings.compass:
            if not self.compass.can_call():
                return "confidence"
            self.compass.call_now = True
            return "last_call"
        return "hmm"

    def observe_heat(self, plans):
        """One JEV round moves the table's temperature (compass.Heat): the scores JEV already gave and how much of
        the last lines is new, no call."""
        if not (plans and self.decision_source == "jev" and self.settings.natural_end and self.settings.thinking_engine
                and self.settings.compass):
            return
        lines = self.ledger().lines
        words = freshness(lines, self.aim()[0])
        meaning = newness(lines, self.meanings) if self.meanings else None
        score = self.compass.heat.observe(plans, words if meaning is None or words is None else min(words, meaning))
        parts = {k: round(v, 2) for k, v in (("words", words), ("meaning", meaning)) if v is not None}
        self.emit("table_heat", score=round(score, 2), **parts, **self.compass.heat.export())

    def read_meanings(self):
        """Ask what the newest friend lines mean, beside JEV's call (semantic_heat). Never awaited for long."""
        reader = getattr(self.provider, "meaning", None)
        if (reader is None or not (self.settings.natural_end and self.settings.thinking_engine and self.settings.compass)
                or (self.meaning_task and not self.meaning_task.done()) or self.hard_budget_reason()):
            return
        lines = [l for l in self.ledger().lines if l["speaker"] != "user"][-(FRESH_LINES + FRESH_BACK):]
        self.meanings = {l["id"]: self.meanings[l["id"]] for l in lines if l["id"] in self.meanings}
        if missing := [l for l in lines if l["id"] not in self.meanings]:
            self.meaning_task = self.later(self.keep_meanings(reader, missing))

    async def keep_meanings(self, reader, lines):
        vectors = await reader.read(self, [l["text"] for l in lines])
        if vectors:
            self.meanings.update(zip((l["id"] for l in lines), vectors))

    def conclude(self, cause):
        """End this round the way YES AND's Sage closes a session: the table stops talking, a summary of what it
        found goes to the user, and the user is asked whether to go on. The table stays open: continuing or a new
        line starts a new round. With too little said to summarise, it asks the user for more instead."""
        if self.awaiting_user:
            return
        reading = self.compass_reading() if cause != "long" else None
        if self.since_user() < 3 or (reading and reading.get("thin")):
            self.rest("needs_more")  # too little to sum up: ask the user for one more condition or direction
            return
        self.concluded = cause
        self.compass.use({"kind": "conclude"}, len(self.messages))
        self.emit("conversation_concluded", cause=cause, lines_since_user=self.since_user())
        self.rest("concluded")
        if self.settings.end_summary == "model" and hasattr(self.provider, "complete"):
            self.outcome_task = asyncio.create_task(self.assemble_result(), name=f"{self.id}:summary")
        else:
            self.outcome = fallback_outcome(self.ledger(), "concluded")
            self.emit("outcome_ready", outcome=self.outcome)
            self.save()

    def redirected_lately(self):
        """A stuck table was redirected in the last six lines: do not redirect it again every turn."""
        count = len(self.messages)
        return any(0 <= count - at <= 6 for at in self.redirects)

    def redirect_failed(self):
        """A redirect in the last six lines had at least two lines to take hold, and the table is still stuck."""
        count = len(self.messages)
        return any(2 <= count - at <= 6 for at in self.redirects)

    def rest_reason(self, waited=False):
        """Why the table may go quiet now instead of making someone talk, or None.

        Quiet only when talking would not help: the friends need something only the user knows and have asked,
        or the table is stuck and a redirect in its mode already failed. Otherwise the table keeps talking."""
        if not self.settings.thinking_engine or self.decision_source == "rules":
            return None
        flow = self.current_flow()
        last = next((m for m in reversed(self.messages) if m.text), None)
        if last is None or last.speaker == "user":
            return None
        if flow == "needs_user" and last.text.rstrip().endswith("?"):
            return "needs_user"
        if flow in STALE and self.redirect_failed():
            return "stalled"
        return None

    def redirects_since_user(self):
        last_user = max((i for i, m in enumerate(self.messages) if m.speaker == "user"), default=-1)
        return sum(at > last_user for at in self.redirects)

    def saturated(self):
        """Phase 3: the table ran dry on its own, without JEV saying wait: it is still stuck after its mode's
        tries at moving on (a few redirects, each given two lines). Never after a JEV error, never while a
        user line is unanswered, never on the line count alone."""
        if not (self.settings.thinking_engine and self.settings.quiet) or self.decision_source == "rules":
            return None
        last = next((m for m in reversed(self.messages) if m.text), None)
        if last is None or last.speaker == "user" or self.current_flow() not in STALE:
            return None
        if self.redirects_since_user() >= QUIET_TRIES.get(self.drift, 2) and self.redirect_failed():
            return "saturated"
        return None

    def set_phase(self, phase, reason=None):
        if phase == self.phase:
            return
        now = time.time()
        self.emit("table_phase", phase=phase, previous=self.phase, reason=reason, seconds=round(now - self.phase_since, 1))
        self.phase, self.phase_since = phase, now

    def rest(self, reason, soft_budget=False):
        """The table goes quiet until the user speaks (or presses continue). Nothing is polled meanwhile.

        Quiet is not paused: the table is still running and nothing is lost. With Phase 3 on, the table first
        keeps what it found (consolidate_now, local and instant), then goes quiet."""
        if self.awaiting_user:
            return
        self.awaiting_user = True
        self.requests.clear()
        for agent in self.agents:
            if agent is not self.active_agent:
                agent.pending = None
                self.state(agent, State.LISTENING)
        self.quiet_reason, self.quiet_since = reason, time.time()
        self.emit("conversation_rest", reason=reason, flow=self.current_flow(), lines_since_user=self.since_user(),
                  redirects=self.redirects_since_user(), turns=self.autonomous_turns)
        self.emit("conversation_idle", reason=reason, turns=self.autonomous_turns)
        if soft_budget:
            self.emit("budget_reached", scope="soft", reason="autonomous_turns", turns=self.autonomous_turns)
        if self.settings.quiet:
            self.consolidate_now(reason)
        else:
            self.set_phase("quiet", reason)
        self.save()

    def consolidate_now(self, reason):
        """Keep what the table found (local, no model call); maybe one bounded model pass; then quiet."""
        mode = self.settings.memory_consolidation
        if mode == "off":
            self.set_phase("quiet", reason)
            return
        self.set_phase("consolidating", reason)
        memory, report = consolidate(self.memory_state, self.ledger(), self.thinking(), self.agents, "local")
        if "skipped" not in report:
            self.memory_state = memory  # swapped whole: a failure above leaves the previous memory untouched
            for agent in self.agents:
                notes = agent_notes(memory, agent.id)
                if notes:
                    agent.memory = notes
        self.emit("memory_consolidated", **report)
        if mode == "model" and self.settings.memory_model_when == "quiet" and self.model_consolidation_due():
            self.consolidation_task = self.later(self.consolidate_with_model(self.memory_state["version"], self.epoch, reason))
        else:
            self.set_phase("quiet", reason)

    def model_consolidation_due(self):
        """One model pass only when it can add something: enough new lines since the last pass, room in the
        table's budget, a provider that can answer, and no pass already running."""
        if self.consolidation_task is not None or not hasattr(self.provider, "complete"):
            return False
        new = len(self.ledger().lines) - self.memory_state.get("model_through", 0)
        if new < self.settings.memory_model_min_lines:
            return False
        return not self.hard_budget_reason(self.cost_estimate("memory"))

    async def consolidate_with_model(self, version, epoch, reason):
        started = time.monotonic()
        ledger = self.ledger()
        lines = ledger.lines[self.memory_state.get("model_through", 0):]
        messages, used = model_messages(self.memory_state, lines)
        status, added = "ok", 0
        try:
            async with asyncio.timeout(self.settings.memory_model_timeout_seconds):
                raw = await self.provider.complete(messages, self, kind="memory", max_tokens=self.settings.memory_model_max_tokens)
            if self.memory_state["version"] != version or self.epoch != epoch or self.status != "running":
                status = "stale"  # the user came back (or the table changed) first: their new line wins
            else:
                memory, added = apply_model_notes(self.memory_state, raw, {l.get("id") for l in lines}, {a.id for a in self.agents})
                memory["model_through"] = len(ledger.lines)
                self.memory_state = memory
        except asyncio.CancelledError:
            status = "cancelled"
            raise
        except BudgetExceeded:
            status = "budget"
        except Exception:
            status = "failed"  # the local memory stays; no retry for this span
        finally:
            if status in ("failed", "budget"):
                self.memory_state["model_through"] = len(ledger.lines)
            self.emit("memory_model", status=status, lines=used, added=added,
                      ms=round((time.monotonic() - started) * 1000))
            self.consolidation_task = None
            if self.phase == "consolidating" and status != "cancelled":
                self.set_phase("quiet", reason)
                self.save()

    def leave_quiet(self, cause):
        """A quiet table comes back (user line, continue, new direction). Its memory is read on the next lines."""
        if self.consolidation_task is not None:
            self.consolidation_task.cancel()  # the user's line comes first; a late result is discarded by version
            self.consolidation_task = None
        if self.phase in ("quiet", "consolidating"):
            seconds = round(time.time() - (self.quiet_since or time.time()), 1)
            self.emit("quiet_left", cause=cause, reason=self.quiet_reason, seconds=seconds)
            self.resumed_at = len(self.messages)
        was_quiet = self.quiet_since is not None
        self.quiet_reason, self.quiet_since = None, None
        self.set_phase("active", cause)
        if (was_quiet and self.settings.memory_consolidation == "model" and self.settings.memory_model_when == "resume"
                and self.model_consolidation_due()):
            # Phase 4: the paid pass runs only for a table the user actually came back to (never for one left quiet).
            self.consolidation_task = self.later(self.consolidate_with_model(self.memory_state["version"], self.epoch, cause))

    def memory_view(self, user_text=""):
        """What a table that just came back from quiet reads for its first lines (small, with sources)."""
        if not (self.settings.quiet and self.resumed_at is not None and len(self.messages) - self.resumed_at <= 4):
            return {}
        return brief(self.memory_state, user_text)

    def stance(self, agent_id):
        """One friend's position for JEV: what they back, who pushed back, where they changed their mind."""
        full = self.thinking().stance(agent_id)
        return {k: full[k] for k in ("backing", "challenged_by", "changed_mind_on") if k in full}

    def table_view(self, for_jev=False):
        """The small slice of the board JEV and the speaker read each turn (JEV gets the mode in its question)."""
        board = self.thinking()
        frame = board.frame
        view = {"mode": None if for_jev else DRIFT[self.drift]["about"], "flow_by_rules": board.flow(),
                "explored": board.explored(3), "open": board.open_threads(2)}
        user = {k: frame[k] for k in ("exclude", "adopted", "held") if frame.get(k)}
        if frame.get("last_kind"):
            user["latest"] = frame["last_kind"]
        if frame.get("redirect"):
            user["away_from"] = frame["redirect"]["away_from"]
        if frame.get("directions"):
            user["directions"] = [frame["directions"][-1][:120]]
        if user:
            view["user"] = user
        if for_jev and (reading := self.compass_reading()):
            view["direction"] = reading["label"]  # where the table is in its arc and what it needs next
        return {k: v for k, v in view.items() if v}

    async def assemble_result(self):
        """Write what the user can take away from the table. One model call at most; never adds dialogue."""
        async with self.outcome_lock:
            ledger = self.ledger()
            upto = ledger.lines[-1]["turn"] if ledger.lines else 0
            if self.outcome and self.outcome.get("source") == "model" and self.outcome.get("upto_turn") == upto:
                return self.outcome
            reason = self.end_reason or ""
            if not hasattr(self.provider, "complete"):
                outcome = fallback_outcome(ledger, reason)
            else:
                self.emit("outcome_started", upto_turn=upto)
                try:
                    raw = await self.provider.complete(in_language(assemble_messages(ledger, reason), self.language), self, kind="result",
                                                       max_tokens=self.settings.result_max_output_tokens)
                    outcome = finish_outcome(ledger, raw, reason)
                    if screen(json.dumps(outcome, ensure_ascii=False)):
                        # A severe item in the written result: show what the dialogue itself holds instead.
                        self.emit("safety_flag", category=screen(json.dumps(outcome, ensure_ascii=False)), source="result")
                        outcome = fallback_outcome(ledger, reason)
                except asyncio.CancelledError:
                    raise
                except BudgetExceeded:
                    outcome = fallback_outcome(ledger, reason, WORDS[self.language]["budget"])
                except Exception:
                    outcome = fallback_outcome(ledger, reason, WORDS[self.language]["failed"])
            self.outcome = outcome
            self.emit("outcome_ready", outcome=outcome)
            self.save()
            return outcome

    async def suggest_next(self):
        """Three topics to brainstorm next, grown out of this table. Only after it ended, one model call at most."""
        from .nexttopics import current, fallback_topics, next_messages, parse_topics
        async with self.next_lock:
            if self.next_topics is not None and (current(self.next_topics) or not self.next_topics):
                return self.next_topics
            if self.status != "ended":
                return []
            ledger = self.ledger()
            if sum(1 for l in ledger.lines if l["speaker"] != "user") < 3:
                return []
            topics = None
            if hasattr(self.provider, "complete"):
                try:
                    raw = await self.provider.complete(in_language(next_messages(ledger, self.goal or ""), self.language), self, kind="next_topics",
                                                       max_tokens=1200)
                    topics = parse_topics(raw, ledger)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    topics = None
            if topics:
                kept = [t for t in topics if not screen(json.dumps(t, ensure_ascii=False))]
                if len(kept) != len(topics):
                    self.emit("safety_flag", category="next_topics", source="next_topics", dropped=len(topics) - len(kept))
                topics = kept
            self.next_topics = topics or fallback_topics(ledger)
            self.save()
            return self.next_topics

    def user_questions(self, limit=8):
        """What the user has asked so far but has scrolled out of the recent lines, oldest first.

        Friends only see the last few lines; without this, an earlier question vanishes
        and later answers stop connecting the user's questions to each other."""
        older = [m for m in self.messages[:-7] if m.speaker == "user" and m.text.strip()]
        return [m.text.strip()[:200] for m in older[-limit:]]

    def since_user(self):
        """Friend lines since the user last spoke (all of them if the user hasn't spoken)."""
        count = 0
        for m in reversed(self.messages):
            if m.speaker == "user":
                break
            count += 1
        return count

    # ---- budget and call records -------------------------------------------------------------------------

    def cost_estimate(self, kind):
        """Expected price of one call of this kind, for reserving budget before the price is known."""
        settings = self.settings
        if self.mode == "mock":
            return 0.0
        paid_judge = kind == "decision" and settings.decision_provider == "jev"
        if settings.llm_provider == "ollama" and not paid_judge:
            return 0.0
        learned = LEARNED_COST.get(kind)
        return learned[1] if learned else COST_DEFAULTS.get(kind, 0.002)

    def spent_cost(self):
        return self.usage["cost"] + self.usage["estimated_cost"]

    def hard_budget_reason(self, extra=0.0):
        """The table's hard limit that is used up ("call_budget" / "cost_budget"), or None."""
        settings = self.settings
        if self.hard_limit:
            return self.hard_limit
        base = self.budget_base
        if settings.session_max_calls and self.calls - base["calls"] >= settings.session_max_calls:
            return "call_budget"
        if (settings.session_max_cost_usd
                and self.spent_cost() - base["cost"] + self.reserved_cost + extra > settings.session_max_cost_usd):
            return "cost_budget"
        return None

    def budget_status(self):
        settings = self.settings
        base = self.budget_base
        return {"calls": self.calls - base["calls"], "max_calls": settings.session_max_calls,
                "cost": round(self.spent_cost() - base["cost"], 6), "max_cost": settings.session_max_cost_usd,
                "autonomous_turns": self.autonomous_turns, "max_autonomous_turns": settings.max_autonomous_turns,
                "hard_reached": self.hard_budget_reason(), "soft_reached": bool(self.awaiting_user)}

    def optimizations(self):
        """Which cost and context policies this table runs with (for comparing tables in the logs)."""
        s = self.settings
        return {"thinking_engine": s.thinking_engine, "quiet": s.quiet, "memory": s.memory_consolidation,
                "memory_model_when": s.memory_model_when, "speech_context": s.speech_context,
                "jev_short_ids": s.jev_short_ids, "adaptive_prefetch": s.adaptive_prefetch}

    def usage_view(self):
        return {**self.usage, "cost": round(self.usage["cost"], 6), "estimated_cost": round(self.usage["estimated_cost"], 6),
                "calls": self.calls}

    def open_call(self, kind, model, prompt=None):
        """Check and reserve the table's budget for one model call; raises BudgetExceeded when it is used up."""
        estimate = self.cost_estimate(kind)
        if self.wallet is not None and kind in ("decision", "speech", "goal") and self.wallet.remaining() < 1:
            # Out of credits: no new judgment or line starts (a line already streaming still finishes). Unlike a
            # hard limit this is not remembered: a coupon brings the table back.
            from .llm import BudgetExceeded
            raise BudgetExceeded("credits")
        if self.spend_cap is not None and kind in ("decision", "speech", "goal") and self.spend_cap.reached():
            from .llm import BudgetExceeded
            raise BudgetExceeded("spend_cap")  # like credits: lifted when the operator raises or resets the cap
        if reason := self.hard_budget_reason(estimate):
            from .llm import BudgetExceeded
            self.hard_limit = reason  # no cheaper call slips in after this one was refused
            raise BudgetExceeded(reason)
        self.calls += 1
        self.usage["calls"] = self.calls
        self.call_counts[kind] = self.call_counts.get(kind, 0) + 1
        self.reserved_cost += estimate
        self.call_seq += 1
        return CallRecord(f"{self.id[:8]}-{self.call_seq}", kind, model, prompt, estimate, time.monotonic())

    def close_call(self, record, status, code=None):
        """Settle one call: its reported price, or the estimate when a started call reported none."""
        self.reserved_cost = max(0.0, self.reserved_cost - record.estimate)
        usage = record.usage or {}
        cost = usage.get("cost")
        if isinstance(cost, (int, float)):
            source = "reported"
            self.usage["cost"] += cost
            count, mean = LEARNED_COST.get(record.kind, [0, 0.0])
            LEARNED_COST[record.kind] = [count + 1, mean + (cost - mean) / (count + 1)]
        elif record.estimate:
            source, cost = "estimated", record.estimate
            self.usage["estimated_cost"] += cost
        else:
            source, cost = "none", 0.0
        if self.spend_cap is not None:
            self.spend_cap.add(cost)
        for key in ("prompt_tokens", "completion_tokens", "cached_tokens"):
            if isinstance(usage.get(key), int):
                self.usage[key] += usage[key]
        if record.kind == "speech" and status == "ok":
            self.speech_ms = (self.speech_ms + [(time.monotonic() - record.started) * 1000])[-12:]
        kind = self.usage["by_kind"].setdefault(record.kind, {"calls": 0, "cost": 0.0})
        kind["calls"] += 1
        kind["cost"] = round(kind["cost"] + cost, 6)
        self.usage["by_status"][status] = self.usage["by_status"].get(status, 0) + 1
        self.emit("api_call", record.agent_id, call_id=record.id, kind=record.kind, model=record.model, status=status,
                  **({"code": code} if code else {}), milliseconds=round((time.monotonic() - record.started) * 1000),
                  **{k: v for k, v in usage.items() if k != "cost"}, cost=round(cost, 6), cost_source=source,
                  prompt=record.prompt, sent=record.sent, total_cost=round(self.spent_cost(), 6))

    def later(self, coroutine):
        """Run a control step (pause, resume) outside the task that asked for it, keeping a reference."""
        task = asyncio.create_task(coroutine)
        self.side_tasks.add(task)
        task.add_done_callback(self.side_tasks.discard)
        return task

    def charge_line(self):
        """One friend line reached the screen: it costs its owner one credit."""
        if self.wallet is not None:
            self.emit("credits", **self.wallet.spend(1))

    async def stop_for_budget(self, reason):
        """A hard limit pauses the table (it is not ended, and no result call follows)."""
        if reason in ("credits", "spend_cap"):
            # The line on screen is finished first; then the table waits for credits (a coupon or next month)
            # or for the operator to raise the shared spend cap.
            while self.active_agent is not None and self.status == "running":
                await asyncio.sleep(.1)
            if self.status == "running":
                await self.pause(reason)
            self.emit("budget_reached", scope=reason, reason=reason, credits=self.wallet.view() if self.wallet else None)
            self.save()
            return
        self.hard_limit = self.hard_limit or reason
        if self.status == "running":
            await self.pause(reason)
        self.emit("budget_reached", scope="hard", reason=reason, calls=self.calls, cost=round(self.spent_cost(), 4))
        self.save()

    def note_failure(self, retry_after=0):
        """Count a failed call and back off; True when the table should pause instead of trying again."""
        self.failures += 1
        wait = min(60.0, max(float(retry_after or 0), 2.0 ** self.failures))
        self.backoff_until = time.monotonic() + wait
        self.emit("provider_backoff", failures=self.failures, seconds=round(wait, 1))
        limit = self.settings.provider_failure_pause
        return bool(limit and self.failures >= limit)

    # ---- who is watching --------------------------------------------------------------------------------

    def visible_count(self):
        return sum(1 for queue in self.subscribers if self.viewers.get(queue, True))

    def watching(self):
        """Someone has this table open in a visible page (a connection that never said otherwise counts)."""
        return any(self.viewers.get(queue, True) for queue in self.subscribers)

    def set_presence(self, queue, visible=None, left=False, cause=""):
        """Record a connection joining, leaving or changing visibility. True when the table should resume
        because it was paused only for having no viewer and someone is now looking again."""
        if left:
            self.subscribers.discard(queue)
            self.viewers.pop(queue, None)
        else:
            self.viewers[queue] = bool(visible)
        after = self.watching()
        if after:
            self.last_viewer = time.monotonic()
        self.emit("presence", connections=len(self.subscribers), visible=self.visible_count(), watching=after,
                  cause=cause or ("leave" if left else "visible" if visible else "hidden"))
        return after and self.auto_paused and self.status == "paused"

    def state(self, agent, state, event=None, **data):
        agent.state = state
        agent.typing = data.pop("typing", False)
        self.emit(event or "agent_state", agent.id, state=state, typing=agent.typing, **data)

    def changed(self):
        self.revision += 1

    def daily_quota_wait(self):
        wait = self.provider.gate.wait_status() if hasattr(self.provider, 'gate') else None
        return wait if wait and wait.get('reason') == 'daily_quota_exhausted' else None

    async def pause_for_daily_quota(self, seconds):
        await self.pause_for_provider("daily_quota_exhausted", seconds)

    async def pause_for_provider(self, reason, seconds=0):
        if self.status == 'ended':
            return
        if self.status != 'paused' or self.paused_at is None:
            self.paused_at = time.monotonic()
        self.status = 'paused'
        self.pause_reason = reason
        self.auto_paused = False
        self.epoch += 1
        await self.cancel_loops()
        for agent in self.agents:
            self.state(agent, State.IDLE)
        self.emit('provider_error', code=reason, retry_after=seconds)
        self.emit('session_paused', reason=reason)
        self.save()

    def start_loops(self):
        if self.waiting_for_start or self.tasks:
            return
        self.last_viewer = time.monotonic()  # the unwatched clock starts when the friends start talking
        if hasattr(self.provider, "decide_all"):
            self.tasks = [asyncio.create_task(self.decision_loop(), name=f"{self.id}:jev")]
        else:
            self.tasks = [asyncio.create_task(self.agent_loop(agent), name=f"{self.id}:{agent.id}") for agent in self.agents]
        self.tasks.append(asyncio.create_task(self.arbitrate(), name=f"{self.id}:orchestrator"))

    async def decision_loop(self):
        """Batch all participants once per published change; never poll an unchanged dialogue."""
        observed = -1
        while self.status == "running":
            if self.idle_for_user() or self.user_typing() or time.monotonic() < self.backoff_until:
                await asyncio.sleep(.05)
                continue
            if self.revision == observed or self.requests:
                await asyncio.sleep(.05)
                continue
            if self.active_message is not None:
                await asyncio.sleep(.05)
                continue
            if wait := self.daily_quota_wait():
                await self.pause_for_daily_quota(wait['seconds'])
                return
            revision, epoch = self.revision, self.epoch
            observed = revision
            started = time.monotonic()
            for agent in self.agents:
                if agent is not self.active_agent:
                    self.state(agent, State.THINKING, "agent_thinking")
            self.read_meanings()
            try:
                plans = await self.provider.decide_all(self)
                if self.meaning_task and not self.meaning_task.done():
                    await asyncio.wait({self.meaning_task}, timeout=.6)  # late: this round reads the words alone
            except BudgetExceeded as error:
                self.emit("budget_exhausted", reason=error.reason)
                for agent in self.agents:
                    if agent is not self.active_agent:
                        self.state(agent, State.IDLE)
                self.later(self.stop_for_budget(error.reason))
                return
            except asyncio.CancelledError:
                raise
            except Exception:
                self.emit("decision_fallback", source="none", reason="decision_failed")
                plans = {}
            if self.status != "running" or epoch != self.epoch or revision != self.revision:
                for agent in self.agents:
                    if agent is not self.active_agent:
                        self.state(agent, State.LISTENING)
                continue
            self.emit("decision_timing", milliseconds=round((time.monotonic() - started) * 1000))
            for agent in self.agents:
                if agent is self.active_agent:
                    continue
                plan = plans.get(agent.id)
                if plan is None:
                    self.state(agent, State.LISTENING)
                    continue
                agent.reviews += 1
                agent.observed_revision = revision
                agent.interest, agent.desire = plan.interest, plan.desire
                if time.monotonic() - agent.last_spoke < self.settings.speech_cooldown:
                    self.state(agent, State.LISTENING)
                    continue
                if plan.desire >= .5 and plan.relevance >= .3 and plan.thought and (not self.active_agent or plan.interrupt):
                    agent.pending = plan
                    self.requests[agent.id] = Request(agent, plan, revision, epoch)
                    self.state(agent, State.WANTS_TO_SPEAK, "agent_wants_to_speak", decision=plan.model_dump())
                else:
                    agent.pending = None
                    self.state(agent, State.LISTENING)
            if self.phase == "reflecting" and self.current_flow() == "progressing":
                self.set_phase("active", "progressing")  # the table found its next contribution
            if plans:
                # Developer view: every friend's scores this round, also of those who stayed quiet.
                self.emit("decision_scores", scores={
                    agent_id: {"desire": round(p.desire, 2), "relevance": round(p.relevance, 2), "novelty": round(p.novelty, 2),
                               "move": p.move, "wants": agent_id in self.requests, "thought": (p.thought or "")[:160]}
                    for agent_id, p in plans.items()})
            self.observe_heat(plans)
            if self.requests:
                self.unsure_rounds = 0  # someone is sure enough to speak
            if not self.active_agent and not self.awaiting_user and (reason := self.round_end()):
                self.conclude(reason)
                continue
            if not self.active_agent and not self.awaiting_user and self.saturated():
                self.rest("saturated")  # natural_end off: the Phase 3 quiet
                continue
            if not self.requests and not self.active_agent and not self.awaiting_user and (reason := self.rest_reason()):
                self.rest(reason)
                continue
            unsure = self.unsure(plans) if not self.requests and not self.active_agent and not self.awaiting_user else None
            if unsure == "hmm":
                # Nobody is sure of adding anything: the friends go 'hmm' and the same lines are judged once more.
                self.emit("table_hmm", agents=[a.id for a in self.agents])
                await asyncio.sleep(breath(self.settings, self.speed))
                observed = -1
                continue
            if unsure == "confidence":
                self.conclude("confidence")
                continue
            # unsure == "last_call" goes on below: the carried-on line takes the invisible hand's last call.
            if not self.requests and not self.active_agent and not self.awaiting_user:
                # One local bridge after a short breath, without polling the judgment API.
                latest = self.messages[-1] if self.messages else None
                chosen = self.bridge_speaker(plans)
                kind = "reaction" if self.conversation_style == "focused" else "association"
                thought = "방금 나온 아이디어의 조건을 바꾸거나 다른 것과 섞어 구체적인 새 가능성 하나를 보탠다."
                if kind == "reaction":
                    from .jev import KINDS
                    thought = participation_kinds(self.conversation_style, KINDS)[kind]
                plan = Decision(desire=.65, relevance=.5, novelty=.7, kind=kind,
                                thought=thought,
                                reply_to=latest.id if latest and latest.text and self.conversation_style == "focused" else None,
                                interest=chosen.interest or chosen.seed_interest)
                pause = breath(self.settings, self.speed)
                self.continuation_at = time.monotonic() + pause
                chosen.pending = plan
                self.requests[chosen.id] = Request(chosen, plan, revision, epoch)
                self.state(chosen, State.WANTS_TO_SPEAK, "agent_wants_to_speak", decision=plan.model_dump())
                self.emit("conversation_breath", seconds=round(pause, 2))

    def bridge_speaker(self, plans):
        """Who carries on when nobody asked to speak: a good fit, but not the same friend every other turn."""
        latest = self.messages[-1] if self.messages else None
        eligible = [a for a in self.agents if not latest or a.id != latest.speaker] or self.agents
        recent = [m.speaker for m in self.messages[-6:] if m.speaker != "user"]
        def fit(agent):
            plan = plans.get(agent.id)
            # Fit is 0..1; each recent line costs 0.4, so a friend who keeps winning yields the floor.
            return (drift_fit(self.drift, plan.relevance, plan.novelty) / 2 if plan else 0) - 0.4 * recent.count(agent.id)
        return max(eligible, key=lambda a: (fit(a), -a.last_spoke))

    def flag_message(self, message, category, source="jev"):
        """A shown friend line another friend must not build on: hidden from their context from now on,
        and the next speaker is told to correct course. The user still sees it."""
        if message.flag or message.speaker == "user":
            return
        message.flag = category
        self.safety_flags.append(category)
        self.emit("safety_flag", message.speaker, message_id=message.id, category=category, source=source)

    def prefetch_hold(self, gap):
        """Phase 4: how long to wait before asking for a line due in `gap` seconds (0 = ask now, as before).

        Asking at the start of the reading gap makes the line ready on time but wastes the call when the user
        cuts in. When the user is active (typing now or spoke in the last two minutes), ask only as early as the
        provider's recent speed needs, plus a margin. A quiet watcher keeps the old behaviour."""
        if not self.settings.adaptive_prefetch or gap <= 0:
            return 0.0
        now = time.time()
        last_user = next((m.timestamp for m in reversed(self.messages) if m.speaker == "user"), None)
        engaged = self.user_typing() or (last_user is not None and now - last_user < 120)
        if not engaged:
            return 0.0
        recent = sorted(self.speech_ms)
        lead = (recent[len(recent) // 2] / 1000 * 1.5 + 0.8) if len(recent) >= 3 else 4.0
        return max(0.0, gap - lead)

    def user_typing(self):
        return time.monotonic() < self.user_typing_until

    def set_user_typing(self, on):
        """The user is writing (or stopped): friends finish the line they are on but start none until it lapses."""
        was = self.user_typing()
        now = time.monotonic()
        hold = self.settings.typing_hold_seconds
        self.user_typing_until = now + hold if on and hold and self.status == "running" else 0.0
        self.last_viewer = now
        if was != self.user_typing():
            self.emit("user_typing", on=self.user_typing())

    def idle_for_user(self):
        if self.awaiting_user and not self.active_agent:
            return True
        if not self.active_agent and (reason := self.round_end()):
            self.conclude(reason)  # nobody starts a new line once the round is over
            return self.awaiting_user
        limit = self.settings.max_autonomous_turns
        if not limit or self.autonomous_turns < limit or self.active_agent:
            return False
        if self.settings.quiet and self.settings.thinking_engine:
            # The line count is a backstop, not the normal end: a table still moving goes on to twice the limit.
            if self.current_flow() == "progressing" and self.autonomous_turns < 2 * limit:
                return False
            if self.settings.natural_end:
                self.emit("budget_reached", scope="soft", reason="autonomous_turns", turns=self.autonomous_turns)
                self.conclude("long")  # a long round also ends with its summary and "go on?"
                return True
            self.rest("long_run", soft_budget=True)
            return True
        if not self.awaiting_user:
            self.awaiting_user = True
            self.requests.clear()
            for agent in self.agents:
                agent.pending = None
                self.state(agent, State.LISTENING)
            self.emit("conversation_idle", reason="user_turn", turns=self.autonomous_turns)
            self.emit("budget_reached", scope="soft", reason="autonomous_turns", turns=self.autonomous_turns)
            self.save()
        return True

    async def start(self, wait_for_user=False):
        self.status = "running"
        self.waiting_for_start = wait_for_user
        settings = self.settings
        self.emit("session_started", topic=self.topic, mode=self.mode, engine=APP_REVISION, optimizations=self.optimizations(),
                  speech_model=settings.llm_model if self.mode != "mock" else "mock",
                  decision=(f"jev:{settings.jev_backend}" if settings.decision_provider == "jev" else "same")
                  if self.mode != "mock" else "mock",
                  limits={"max_calls": settings.session_max_calls, "max_cost": settings.session_max_cost_usd,
                          "max_autonomous_turns": settings.max_autonomous_turns,
                          "unwatched_pause_seconds": settings.unwatched_pause_seconds})
        self.start_loops()
        self.save()

    async def agent_loop(self, agent):
        failures = 0
        reflection = 0
        last_revision = -1
        while self.status == "running":
            if self.idle_for_user():
                await asyncio.sleep(.05)
                continue
            if self.active_agent is agent or agent.id in self.requests:
                await asyncio.sleep(0.05)
                continue
            if self.active_message is not None and len(self.active_message.text) < 40:
                # Listen until there is substance, rather than judging an empty bubble.
                await asyncio.sleep(0.05)
                continue
            if time.monotonic() - agent.last_spoke < self.settings.speech_cooldown:
                await asyncio.sleep(0.05)
                continue
            if self.revision == last_revision:
                deadline = time.monotonic() + self.settings.reevaluate_seconds
                while self.revision == last_revision and time.monotonic() < deadline and self.status == "running":
                    await asyncio.sleep(min(0.05, self.settings.reevaluate_seconds))
                if self.revision == last_revision:
                    reflection += 1
                else:
                    reflection = 0
            else:
                reflection = 0
            if self.status != "running":
                return
            last_revision = self.revision
            epoch = self.epoch
            view = self.view(reflection)
            self.state(agent, State.THINKING, "agent_thinking", reflection=reflection,
                       typing=self.settings.llm_provider == "ollama" and self.settings.ollama_fast_mode)
            try:
                decision = await self.provider.decide(agent, view, self)
            except BudgetExceeded as error:
                self.state(agent, State.IDLE)
                self.emit("budget_exhausted", agent.id, reason=error.reason)
                self.later(self.stop_for_budget(error.reason))
                return
            except ProviderError as error:
                # One friend's failing judgment never stops the others; it only waits longer each time.
                failures += 1
                self.state(agent, State.LISTENING)
                self.emit("provider_error", agent.id, code=error.code, retry_after=error.retry_after)
                await asyncio.sleep(min(60.0, max(error.retry_after, 2.0 ** (failures - 1))))
                continue
            except asyncio.CancelledError:
                raise
            except Exception:
                failures += 1
                self.state(agent, State.LISTENING)
                self.emit("provider_error", agent.id, code="decision_failed")
                await asyncio.sleep(min(60.0, max(self.settings.reevaluate_seconds, 2.0 ** (failures - 1))))
                continue
            failures = 0
            if self.status != "running" or epoch != self.epoch:
                self.state(agent, State.LISTENING)
                continue
            last_revision = view.pop("_observed_revision", last_revision)
            # A decision about much older context is discarded and re-observed.
            if self.revision - last_revision > 2:
                self.state(agent, State.LISTENING)
                continue
            agent.reviews += 1
            agent.observed_revision = last_revision
            agent.interest, agent.desire = decision.interest, decision.desire
            if decision.memory and decision.memory not in agent.memory:
                agent.memory.append(decision.memory)
                agent.memory = agent.memory[-6:]
            wants = decision.desire >= 0.5 and decision.relevance >= 0.3 and bool(decision.thought)
            self.emit("decision_scores", scores={agent.id: {  # developer view (one friend judged on its own)
                "desire": round(decision.desire, 2), "relevance": round(decision.relevance, 2),
                "novelty": round(decision.novelty, 2), "move": decision.move, "wants": wants,
                "thought": (decision.thought or "")[:160]}})
            if wants:
                agent.pending = decision
                self.requests[agent.id] = Request(agent, decision, last_revision, epoch)
                self.state(agent, State.WANTS_TO_SPEAK, "agent_wants_to_speak", decision=decision.model_dump())
            else:
                agent.pending = None
                self.state(agent, State.LISTENING, desire=decision.desire, interest=decision.interest)

    def score(self, request):
        recent = [m.speaker for m in self.messages[-6:] if m.speaker != "user"]
        decision = request.decision
        repeat = 0.24 if recent and recent[-1] == request.agent.id else 0
        frequency = recent.count(request.agent.id) * 0.10
        freshness = min(0.25, max(0, self.revision - request.revision) * 0.08)
        return decision.desire * 0.5 + decision.relevance * 0.3 + decision.novelty * 0.2 - repeat - frequency - freshness

    def discard_stale(self):
        for key, request in list(self.requests.items()):
            if request.epoch != self.epoch or self.revision - request.revision > 2:
                self.requests.pop(key)
                request.agent.pending = None
                self.state(request.agent, State.LISTENING)

    async def arbitrate(self):
        while self.status == "running":
            await asyncio.sleep(0.06)  # arbitration window for near-simultaneous requests
            if not self.active_agent and (reason := self.hard_budget_reason()):
                # A safety limit pauses the table; it never ends it or writes a result.
                self.later(self.stop_for_budget(reason))
                return
            if self.settings.session_max_messages and self.table_lines() >= self.settings.session_max_messages and not self.active_agent:
                asyncio.create_task(self.end("message_budget"))
                return
            if self.settings.session_max_seconds and time.monotonic() - self.started >= self.settings.session_max_seconds:
                asyncio.create_task(self.end("time_budget"))
                return
            # Watching = an open connection whose page is visible. A hidden tab or a closed one stops the clock;
            # the grace period covers a refresh or a short network drop.
            if self.watching():
                self.last_viewer = time.monotonic()
            elif self.settings.unwatched_pause_seconds and time.monotonic() - self.last_viewer >= self.settings.unwatched_pause_seconds:
                self.later(self.pause("no_viewer"))
                return
            self.discard_stale()
            if self.idle_for_user() or time.monotonic() < self.backoff_until:
                continue
            if self.user_typing() and not self.active_agent:
                continue  # nobody starts a new line while the user is writing
            candidates = sorted(self.requests.values(), key=lambda request: (-self.score(request), request.created))
            if self.active_agent:
                interrupters = [r for r in candidates if r.decision.interrupt and r.decision.desire >= 0.88
                                and r.decision.relevance >= 0.75 and self.score(r) >= 0.55]
                if interrupters and self.active_message and len(self.active_message.text) >= 25 and self.interruption_chain < 2:
                    async with self.control:
                        if self.status == "running" and self.active_agent:
                            self.interruption_chain += 1
                            await self.cancel_speech("agent:" + interrupters[0].agent.id)
                            # Interrupted partial content changed the context; regenerate speech from it.
                            self.begin_speech(interrupters[0])
                continue
            if candidates:
                async with self.control:
                    if self.status != "running":
                        continue
                    chosen = candidates[0]
                    if self.requests.get(chosen.agent.id) is not chosen or chosen.epoch != self.epoch:
                        continue
                    self.emit("arbitration", chosen.agent.id,
                              candidates=[{"agent_id": r.agent.id, "score": round(self.score(r), 3)} for r in candidates])
                    self.begin_speech(chosen)

    def begin_speech(self, request):
        if request.epoch != self.epoch or self.status != "running":
            return
        self.requests.pop(request.agent.id, None)
        self.active_agent = request.agent
        target = response_target(self.view(), request.decision.reply_to)
        self.active_message = Message(request.agent.id, request.agent.name, kind=request.decision.kind,
                                      reply_to=target["id"] if target else None)
        self.state(request.agent, State.THINKING, "agent_typing", typing=True)
        self.speech_task = asyncio.create_task(self.speak(request, self.active_message))

    async def speak(self, request, message):
        interrupted = False
        failed = False
        capped = False
        quota_error = None
        action_error = None
        budget_error = None
        retry_after = 0
        blocked, blocked_at = None, 0
        told = len(self.safety_flags)  # notes this line was given; cleared once it is said
        started = time.monotonic()
        try:
            gap = 0 if self.last_finished_speaker == "user" else turn_gap(self.settings, self.speed, self.last_finished_text, self.language)
            initial_delay = max(0, max(self.last_finished_at + gap, self.continuation_at) - time.monotonic())
            self.continuation_at = 0
            if initial_delay:
                self.emit("turn_gap", request.agent.id, seconds=round(initial_delay, 2))
            if hold := self.prefetch_hold(initial_delay):
                # Phase 4: the user is likely to cut in, so ask for the line close to when it is due instead of at
                # the start of the reading gap. A user line meanwhile cancels this wait and no call is made.
                waited = time.monotonic()
                await asyncio.sleep(hold)
                while self.user_typing() and self.status == "running":
                    await asyncio.sleep(.1)
                held = time.monotonic() - waited
                initial_delay = max(0.0, initial_delay - held)
                self.usage["deferred"]["lines"] += 1
                self.usage["deferred"]["seconds"] = round(self.usage["deferred"]["seconds"] + held, 1)
                self.emit("speech_deferred", request.agent.id, seconds=round(held, 2), left=round(initial_delay, 2))
            speech_cost = self.usage["by_kind"].get("speech", {}).get("cost", 0.0)
            speech_calls = self.usage["by_kind"].get("speech", {}).get("calls", 0)
            view = self.view()
            # Every turn: uneven length, rotating move, no repeated tics.
            ledger = self.ledger()
            # Read from the published lines only: an unanswered objection, a table circling one point, ideas never
            # checked against real conditions. Each turns into this turn's move; no extra model call.
            signals = {"objection": ledger.open_objection(), "narrow": ledger.narrow(), "untested": ledger.untested()}
            if not self.settings.thinking_engine:
                shape = legacy_turn_shape(view["recent"], self.recent_shapes, self.recent_moves, len(self.messages),
                                          drift=self.drift, since_user=self.since_user(), signals=signals)
            board = self.thinking()
            pair = board.combinable() if self.settings.thinking_engine else None
            table = {"explored": board.explored(3), **({"pair": (pair[0]["label"], pair[1]["label"])} if pair else {})}
            if self.settings.thinking_engine:
                reading = self.compass_reading()
                shape = turn_shape(view["recent"], self.recent_shapes, self.recent_moves, len(self.messages),
                                   drift=self.drift, since_user=self.since_user(), signals=signals,
                                   move=request.decision.move, flow=self.current_flow(), table=table,
                                   redirected_lately=self.redirected_lately(),
                                   compass=reading if reading and reading.get("kind") else None)
                if shape.get("compass"):
                    self.compass.use(reading, len(self.messages), message.id)
                    if reading.get("reply_to") and any(m.id == reading["reply_to"] for m in self.messages):
                        # spread: the line answers the earlier idea, not the relay's last line (the speech prompt's
                        # response_target reads the decision).
                        message.reply_to = reading["reply_to"]
                        request.decision = request.decision.model_copy(update={"reply_to": reading["reply_to"]})
                    self.emit("compass", request.agent.id, kind=reading["kind"], stage=reading["stage"],
                              hint=str(reading.get("hint") or "")[:400])
            if shape.get("redirect"):
                self.redirects = (self.redirects + [len(self.messages)])[-6:]
                self.set_phase("reflecting", shape.get("flow"))  # looking for a contribution the table has not made
                self.emit("thinking_redirect", request.agent.id, flow=shape.get("flow"), move=shape["move"])
            if self.settings.thinking_engine:
                view["stance"] = board.stance(request.agent.id)
            self.recent_shapes = (self.recent_shapes + [shape["shape"]])[-4:]
            self.recent_moves = (self.recent_moves + [shape["move"]])[-8:]
            view["turn_shape"] = shape
            # Developer view: what produced this line (no effect on the talk).
            plan = request.decision
            self.emit("line_meta", request.agent.id, message_id=message.id, reply_to=message.reply_to,
                      desire=round(plan.desire, 2), relevance=round(plan.relevance, 2), novelty=round(plan.novelty, 2),
                      decided_move=plan.move, shape=shape.get("shape"), move=shape.get("move"), cap=shape.get("cap"),
                      compass=shape.get("compass"), flow=shape.get("flow"), redirect=bool(shape.get("redirect")))
            # Caps count Korean characters; the same thought in English takes about twice as many letters.
            scale = 2.2 if self.language == "en" else 1
            limit = round(min(self.settings.max_speech_chars, shape["cap"]) * scale)
            # Past the shape's length a line may only finish the sentence it is in, never start another.
            hard = round(max(limit / scale, self.settings.max_speech_chars) * scale) if self.settings.speech_finish_sentence else limit
            async with asyncio.timeout(120 + gap) as budget:
                source = self.provider.stream(request.agent, view, request.decision, self)
                async with aclosing(paced_stream(source, self.settings, request.agent.id, initial_delay, max_chars=hard)) as stream:
                    async for chunk in stream:
                        if self.status != "running":
                            interrupted = True
                            break
                        chunk = chunk[:max(0, hard - len(message.text))]
                        if not chunk:
                            break
                        if found := find(message.text + chunk):
                            blocked, blocked_at = found
                            break  # the line stops before the severe part is shown
                        if not message.text and self.user_typing():
                            # Ready but not shown yet: hold it until the user stops typing (or sends, which cancels it).
                            waited = time.monotonic()
                            self.state(request.agent, State.WANTS_TO_SPEAK, "agent_waiting_for_user")
                            while self.user_typing() and self.status == "running":
                                await asyncio.sleep(.1)
                            budget.reschedule(budget.when() + time.monotonic() - waited)
                            if self.status != "running":
                                interrupted = True
                                break
                        if not message.text:
                            self.emit("speech_timing", request.agent.id,
                                      milliseconds=round((time.monotonic() - started) * 1000),
                                      reading_gap_seconds=round(initial_delay, 2))
                            self.messages.append(message)
                            self.charge_line()
                            self.state(request.agent, State.SPEAKING, "agent_speaking", message=message.public())
                        message.text += chunk
                        self.emit("speech_chunk", request.agent.id, message_id=message.id, text=chunk)
                        # Only published text belongs to the shared conversation.
                        if not hasattr(self.provider, "decide_all") and len(message.text) >= 40 and len(message.text) - len(chunk) < 40:
                            self.changed()
                        if len(message.text) >= limit and (len(message.text) >= hard or has_sentence_end(message.text)):
                            capped = True
                            break
        except asyncio.CancelledError:
            interrupted = True
        except BudgetExceeded as error:
            failed = True
            budget_error = error.reason
            self.emit("budget_exhausted", request.agent.id, reason=error.reason)
        except ProviderError as error:
            failed = True
            retry_after = error.retry_after
            if error.code == 'daily_quota_exhausted':
                quota_error = error.retry_after
            elif error.requires_user_action:
                action_error = error.code
            else:
                self.emit("provider_error", request.agent.id, code=error.code, retry_after=error.retry_after)
        except Exception:
            failed = True
            self.emit("provider_error", request.agent.id, code="speech_failed")
        finally:
            if capped and not (interrupted or failed):
                message.text = tidy_cut(message.text)
            if not blocked:
                # Shown as it streamed; the finished copy that replaces it has no nested or unpaired quotation marks.
                message.text = tidy_quotes(message.text, line=True)
            if blocked:
                # Take back whatever part of the severe phrase was already on screen (the final copy of the
                # message replaces the streamed one in the page) and say that the line was stopped.
                message.flag = blocked
                kept = message.text[:blocked_at].rstrip()
                message.text = (kept + " " if kept else "") + STOPPED.get(self.language, STOPPED["ko"]) if message.text else ""
            message.interrupted = interrupted or failed or bool(blocked)
            message.finished = True
            if message not in self.messages and "speech_calls" in locals():
                # Paid for (or at least sent) but never shown: count it, with the reason, for the cost report.
                spent = self.usage["by_kind"].get("speech", {})
                calls = spent.get("calls", 0) - speech_calls
                if calls > 0:
                    cost = max(0.0, spent.get("cost", 0.0) - speech_cost)
                    reason = (self.interrupt_reason if interrupted else "provider_error" if failed
                              else "safety" if blocked else "empty")
                    unused = self.usage["unused"]
                    unused["calls"] += calls
                    unused["cost"] = round(unused["cost"] + cost, 6)
                    unused["reasons"][reason] = unused["reasons"].get(reason, 0) + 1
                    self.emit("speech_unused", request.agent.id, reason=reason, calls=calls, cost=round(cost, 6))
            request.agent.last_spoke = time.monotonic()
            request.agent.pending = None
            request.agent.desire = 0
            self.state(request.agent, State.INTERRUPTED if message.interrupted else State.LISTENING,
                       "agent_interrupted" if message.interrupted else "agent_finished",
                       message=message.public(), reason=self.interrupt_reason if interrupted else
                       ("provider_error" if failed else "safety" if blocked else "complete"))
            if blocked:
                self.safety_flags.append(blocked)
                self.emit("safety_flag", request.agent.id, message_id=message.id, category=blocked, source="local",
                          shown=len(message.text))
            pause_provider = False
            if failed and budget_error is None and quota_error is None and action_error is None:
                pause_provider = self.note_failure(retry_after)
            elif not message.interrupted:
                self.failures = 0
                del self.safety_flags[:told]
            if not message.interrupted:
                self.interruption_chain = 0
                self.last_finished_at = time.monotonic()
                self.last_finished_text = message.text
                self.last_finished_speaker = message.speaker
                self.autonomous_turns += 1
            self.active_agent = self.active_message = None
            self.changed()
            if quota_error is not None:
                await self.pause_for_daily_quota(quota_error)
            elif action_error is not None:
                await self.pause_for_provider(action_error)
            elif pause_provider:
                await self.pause_for_provider("provider_unavailable")
            elif budget_error is not None:
                self.later(self.stop_for_budget(budget_error))
            self.save()

    async def cancel_speech(self, reason):
        if self.speech_task and not self.speech_task.done():
            self.interrupt_reason = reason
            self.speech_task.cancel()
            await asyncio.gather(self.speech_task, return_exceptions=True)
        # A task cancelled before its first instruction cannot run its finally block.
        if self.active_message is not None:
            message, agent = self.active_message, self.active_agent
            message.interrupted = message.finished = True
            agent.pending = None
            agent.last_spoke = time.monotonic()
            self.state(agent, State.INTERRUPTED, "agent_interrupted", message=message.public(), reason=reason)
            self.active_agent = self.active_message = None
            self.changed()
            self.save()
        self.speech_task = None

    async def cancel_loops(self):
        current = asyncio.current_task()
        others = [task for task in self.tasks if task is not current]
        for task in others:
            task.cancel()
        await asyncio.gather(*others, return_exceptions=True)
        self.tasks = []
        self.requests.clear()
        for agent in self.agents:
            agent.pending = None

    async def user_message(self, text):
        self.last_viewer = time.monotonic()  # someone typing is someone watching
        async with self.control:
            if self.status not in ("running", "paused"):
                raise ValueError("session_ended")
            if self.settings.session_max_messages and self.table_lines() >= self.settings.session_max_messages:
                asyncio.create_task(self.end("message_budget"))
                raise ValueError("session_ended")
            self.epoch += 1
            # No stale pre-user plan may speak after user participation.
            for request in self.requests.values():
                request.agent.pending = None
                self.state(request.agent, State.LISTENING)
            self.requests.clear()
            await self.cancel_speech("user")
            message = Message("user", "Me" if self.language == "en" else "나", text, finished=True)
            if self.user_typing():
                self.set_user_typing(False)  # the line is sent: the friends answer it right away
            first_input = self.waiting_for_start
            self.waiting_for_start = False
            if first_input:
                self.started = time.monotonic()
                if self.status == 'paused':
                    self.paused_at = self.started
            self.messages.append(message)
            self.emit("user_spoke", "user", message=message.public())
            if level := user_state(text):
                # Hurting (or in danger): friends get gentler for the next lines; a crisis keeps it for the table.
                if self.care != "crisis":
                    self.care = level
                self.care_until = max(self.care_until, len(self.messages) + (10_000 if level == "crisis" else 9))
                self.emit("care_mode", level=self.care)
            await self.recall(text)
            if self.settings.goal_card:
                self.start_goal_revision(text)
            self.last_finished_at = time.monotonic()
            self.last_finished_text = text
            self.last_finished_speaker = "user"
            self.autonomous_turns = 0
            self.awaiting_user = False
            self.jev_flow = None  # a new user line starts a new stretch; JEV reads it afresh
            self.compass.new_stretch()
            self.unsure_rounds, self.concluded = 0, None
            self.leave_quiet("user_message")
            self.continuation_at = 0
            self.changed()
            if wait := self.daily_quota_wait():
                await self.pause_for_daily_quota(wait['seconds'])
                return
            # User input supersedes an in-flight judgment immediately.
            if self.status == "running" and hasattr(self.provider, "decide_all") and self.tasks:
                task = self.tasks[0]
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                self.tasks[0] = asyncio.create_task(self.decision_loop(), name=f"{self.id}:jev")
            elif first_input and self.status == "running" and not self.tasks:
                self.start_loops()
            self.save()

    async def recall(self, text):
        """Look for what they just said in this table's own earlier part and in this person's earlier tables,
        before the friends answer."""
        try:
            if self.past is None:  # read once per table, off the event loop
                owner = ("agent" if self.source == "agent" else  # matches no record: an assistant remembers nothing
                         self.visitor if self.source == "share" and self.visitor else "local")
                self.past = await asyncio.to_thread(PastTables.load, self.settings.data_dir, owner, self.id)
            self.recalled, self.memory_cue = self.past.recall(text)
            if node := here(self.messages[:-1], self.topic, text):
                others = self.recalled["tables"][:1] if self.recalled and self.recalled["asked"] else []
                self.recalled = {"depth": "lines", "asked": True, "tables": [node, *others]}
                self.memory_cue = True
        except Exception:
            self.recalled, self.memory_cue = None, False
            return
        if self.recalled:
            self.emit("memory_recalled", topics=[table["topic"] for table in self.recalled["tables"]],
                      depth=self.recalled["depth"], asked=self.recalled["asked"])

    def start_goal_revision(self, text):
        """Placeholder goal at once (no model), then one call to set or revise it from the user's line."""
        previous = self.goal if self.goal_source in ("model", "given") else ""
        if not self.goal:
            self.goal, self.goal_source = draft_goal(text), "draft"
            self.emit("goal_updated", goal=self.goal, source="draft", changed=True)
        if hasattr(self.provider, "complete"):
            if self.goal_task and not self.goal_task.done():
                self.goal_task.cancel()
            first = next((m.text for m in self.messages if m.speaker == "user"), text)
            self.goal_task = asyncio.create_task(self.revise_goal(previous, first, text), name=f"{self.id}:goal")

    async def revise_goal(self, previous, first, text):
        try:
            raw = await self.provider.complete(in_language(goal_messages(previous, first, text), self.language), self, kind="goal", max_tokens=400)
            goal, changed = parse_goal(raw, previous)
        except asyncio.CancelledError:
            raise
        except Exception:
            self.emit("goal_fallback", goal=self.goal)
            return
        if self.status in ("ended",):
            return
        self.goal, self.goal_source = goal, "model"
        self.emit("goal_updated", goal=goal, source="model", changed=changed)
        self.save()

    def set_speed(self, speed):
        """Takes effect from the next line; a line already waiting keeps its pause."""
        if speed not in SPEED:
            raise ValueError("unknown_speed")
        if self.status not in ("running", "paused", "created"):
            raise ValueError("session_ended")
        if speed != self.speed:
            self.speed = speed
            self.emit("session_updated", speed=speed)
            self.save()

    async def update_topic(self, topic):
        async with self.control:
            if self.status not in ("running", "paused"):
                raise ValueError("session_ended")
            self.epoch += 1
            await self.cancel_loops()
            await self.cancel_speech("topic_changed")
            self.topic = topic
            for agent in self.agents:
                self.state(agent, State.LISTENING if self.status == "running" else State.IDLE)
            self.changed()
            self.emit("session_updated", topic=topic)
            self.save()
            if self.status == "running":
                self.start_loops()

    async def pause(self, reason=None):
        async with self.control:
            if self.status != "running":
                return
            self.auto_paused = reason == "no_viewer"
            self.pause_reason = reason or "user"
            self.interrupt_reason = "pause"
            self.status = "paused"
            self.paused_at = time.monotonic()
            self.epoch += 1
            if self.consolidation_task is not None:
                self.consolidation_task.cancel()  # the local memory is already kept; the model pass is dropped
            await self.cancel_loops()
            await self.cancel_speech("pause")
            for agent in self.agents:
                self.state(agent, State.IDLE)
            self.emit("session_paused", reason=reason or "user",
                      connections=len(self.subscribers), visible=self.visible_count())
            self.save()

    async def resume(self, reason="user"):
        async with self.control:
            if self.status != "paused":
                return
            if reason == "viewer_returned" and not self.auto_paused:
                return  # only a pause for having no viewer lifts by itself
            if wait := self.daily_quota_wait():
                await self.pause_for_daily_quota(wait['seconds'])
                return
            if self.wallet is not None and self.wallet.remaining() < 1:
                self.emit("budget_reached", scope="credits", reason="credits", credits=self.wallet.view(), on="resume")
                return
            if self.spend_cap is not None and self.spend_cap.reached():
                self.emit("budget_reached", scope="spend_cap", reason="spend_cap", on="resume")
                return
            if limit := self.hard_budget_reason(self.cost_estimate("decision")):
                # Resuming never goes past the table's hard limit; the user can open a new table.
                self.emit("budget_reached", scope="hard", reason=limit, calls=self.calls,
                          cost=round(self.spent_cost(), 4), on="resume")
                return
            if self.paused_at is not None:
                self.started += time.monotonic() - self.paused_at
                self.paused_at = None
            self.auto_paused = False
            self.pause_reason = None
            self.failures, self.backoff_until = 0, 0.0
            self.last_viewer = time.monotonic()
            self.status = "running"
            if reason == "user":  # the user asked for more; a viewer coming back keeps the soft count
                self.autonomous_turns = 0
                self.awaiting_user = False
                self.leave_quiet("resume")
            for agent in self.agents:
                self.state(agent, State.LISTENING)
            self.changed()
            self.emit("session_resumed", reason=reason)
            self.start_loops()
            self.save()

    async def continue_conversation(self):
        async with self.control:
            if self.status != "running":
                return
            self.autonomous_turns = 0
            self.awaiting_user = False
            self.redirects = []  # the user asked for more: the table gets fresh tries at moving on
            lines = self.ledger().lines
            self.compass.new_stretch(lines[-1]["turn"] if lines else 0)
            self.unsure_rounds, self.concluded = 0, None
            self.leave_quiet("continue")
            self.changed()
            self.emit("conversation_continued")
            self.save()

    def table_lines(self):
        """Lines counted against MESSAGE limits: since the table opened, or since it was last reopened."""
        return len(self.messages) - self.budget_base["messages"]

    async def reopen(self):
        """Pick an ended table up again: same lines, same friends, same memory. Ending is never final, whether the
        user pressed finish or the table reached its length limit; the per-table limits count again from now."""
        async with self.control:
            if self.status != "ended":
                return False
            now = time.monotonic()
            self.status = "running"
            self.reopened += 1
            self.end_reason, self.interrupt_reason, self.pause_reason = None, "", None
            self.epoch += 1
            self.budget_base = {"messages": len(self.messages), "calls": self.calls, "cost": self.spent_cost()}
            self.hard_limit = None
            self.started, self.paused_at, self.last_viewer = now, None, now
            self.auto_paused, self.waiting_for_start = False, False
            self.failures, self.backoff_until = 0, 0.0
            self.autonomous_turns, self.awaiting_user = 0, False
            self.redirects, self.unsure_rounds, self.concluded = [], 0, None
            lines = self.ledger().lines
            self.compass.new_stretch(lines[-1]["turn"] if lines else 0)
            self.leave_quiet("reopen")
            for agent in self.agents:
                self.state(agent, State.LISTENING)
            self.changed()
            self.emit("session_reopened", lines=len(self.messages), times=self.reopened)
            self.start_loops()
            self.save()
            return True

    @classmethod
    def restore(cls, record, provider, settings):
        """An ended table rebuilt from its saved record (after a restart), ready for reopen()."""
        def pick(key, allowed, default):
            value = record.get(key)
            return value if value in allowed else default
        agent_ids = [a.get("id") for a in record.get("agents") or [] if isinstance(a, dict) and a.get("id")]
        options = dict(theme=record.get("theme") or "mint", goal=str(record.get("goal") or ""),
                       conversation_style=pick("conversation_style", ("free", "focused"), "free"),
                       drift=pick("drift", tuple(DRIFT), "balanced"), speed=pick("speed", tuple(SPEED), "normal"),
                       language=pick("language", tuple(LANGUAGES), "ko"))
        try:
            session = cls(str(record["topic"]), provider, settings, record.get("mode") or "mock",
                          agent_ids=agent_ids or None, **options)
        except (ValueError, KeyError):
            session = cls(str(record["topic"]), provider, settings, record.get("mode") or "mock", **options)
        session.id = str(record["id"])
        directory = Path(settings.data_dir)
        session.log_path, session.history_path = directory / f"{session.id}.jsonl", directory / f"{session.id}.json"
        known = {f.name for f in dataclasses.fields(Message)}
        session.messages = [Message(**{k: v for k, v in m.items() if k in known}) for m in record.get("messages") or []
                            if isinstance(m, dict) and "speaker" in m and "name" in m]
        session.retained_message_ids = [str(i) for i in record.get("retained_message_ids") or []]
        session.goal_source = str(record.get("goal_source") or session.goal_source)
        session.focus_id = record.get("focus_id")
        memory = record.get("memory")
        if isinstance(memory, dict) and memory.get("version") is not None:
            session.memory_state = memory
        session.outcome = record.get("outcome") if isinstance(record.get("outcome"), dict) else None
        session.next_topics = record.get("next_topics")
        session.source, session.visitor = record.get("source") or "local", record.get("visitor")
        session.user_name = str(record.get("user_name") or "")
        session.seq = int(record.get("seq") or 0)
        session.calls = int(record.get("calls") or 0)
        session.end_reason = record.get("end_reason") or "archived"
        session.status = "ended"
        return session

    async def end(self, reason="user"):
        async with self.control:
            if self.status == "ended":
                return
            self.interrupt_reason = reason
            self.status = "ended"
            self.end_reason = reason
            self.epoch += 1
            if self.consolidation_task is not None:
                self.consolidation_task.cancel()
            await self.cancel_loops()
            await self.cancel_speech("end")
            for agent in self.agents:
                self.state(agent, State.IDLE)
            self.emit("session_ended", reason=reason, calls=self.calls)
            # What is already on the table is kept even if no model call follows. A model summary that already covers
            # every line (a concluded round) stays: ending right after it must not swap it for the plain one.
            ledger = self.ledger()
            upto = ledger.lines[-1]["turn"] if ledger.lines else 0
            covered = bool(self.outcome) and self.outcome.get("source") == "model" and self.outcome.get("upto_turn") == upto
            if not covered:
                self.outcome = fallback_outcome(ledger, reason)
            friend_lines = sum(1 for m in self.messages if m.speaker != "user" and m.text)
            # The user finishing a table gets its summary and insights too (one result call, END_SUMMARY=model).
            wanted = (reason in ("message_budget", "time_budget")
                      or (reason == "user" and self.settings.end_summary == "model" and friend_lines >= 3))
            if self.settings.result_on_end and wanted and not covered and hasattr(self.provider, "complete"):
                self.outcome_task = asyncio.create_task(self.assemble_result(), name=f"{self.id}:outcome")
            self.save()
