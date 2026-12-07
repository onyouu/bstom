import asyncio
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
from .prompts import participation_kinds
from .characters import make_agents
from .variety import DRIFT, drift_fit, has_sentence_end, tidy_cut, turn_shape
from .goal import draft_goal, goal_messages, parse_goal
from .outcome import Ledger, assemble_messages, fallback_outcome, finish_outcome, task_view
from .memory import PastTables


class Session:
    def __init__(self, topic, provider, settings, mode="mock", agent_ids=None, theme="mint", conversation_style="free", goal="", drift="balanced", speed="normal"):
        if conversation_style not in ("free", "focused"):
            raise ValueError("unknown_conversation_style")
        if drift not in DRIFT:
            raise ValueError("unknown_drift")
        if speed not in SPEED:
            raise ValueError("unknown_speed")
        self.drift = drift
        self.speed = speed
        self.id = str(uuid4())
        self.topic, self.provider, self.settings, self.mode = topic, provider, settings, mode
        self.agents = make_agents(agent_ids)
        self.theme = theme
        self.conversation_style = conversation_style
        self.goal = goal.strip()
        self.goal_source = "given" if self.goal else ""
        self.goal_task = None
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
        # Who opened the table: "local" (this PC) or "share" with the visitor's random cookie id (no name).
        self.source, self.visitor = "local", None
        self.user_name = ""  # the name the visitor set in their profile, for the developer view
        # Earlier tables with the same person that fit what they last said (memory.py; no model call).
        self.past, self.recalled, self.memory_cue = None, [], False
        self.outcome = None
        self.outcome_task = None
        self.outcome_lock = asyncio.Lock()
        self.next_topics = None  # "이건 어때요?": three topics grown out of this table, written once after it ends
        self.next_lock = asyncio.Lock()
        self._ledger_key, self._ledger = None, None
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
                "drift": self.drift, "speed": self.speed,
                "source": self.source, "visitor": self.visitor, "user_name": self.user_name,
                "retained_message_ids": list(self.retained_message_ids),
                "provider_wait": self.provider.gate.wait_status() if hasattr(self.provider, "gate") else None,
                "seq": self.seq, "calls": self.calls,
                "call_counts": dict(self.call_counts),
                "awaiting_user": self.awaiting_user,
                "waiting_for_start": self.waiting_for_start,
                "call_limit": self.settings.session_max_calls,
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

    def view(self, reflection=0):
        view = {"topic": self.topic, "conversation_style": self.conversation_style, "goal": self.goal,
                "recent": [m.public() for m in self.messages[-7:]],
                "early": [m.public() for m in self.messages[:2]],
                "user_questions": self.user_questions(),
                "task": task_view(self.ledger(), cap=self.settings.session_max_messages or 2 * self.settings.body_hint_after_lines,
                                  stall=self.settings.stall_hint, body=self.settings.body_hint),
                "message_count": len(self.messages),
                "goal_card": self.settings.goal_card and bool(self.goal),
                "since_user": self.since_user(),
                "active_speaker": self.active_agent.id if self.active_agent else None,
                "reflection": reflection}
        if self.conversation_style == "focused":
            view["dialogue"] = dialogue_context(self.messages, self.agents, self.retained_message_ids)
        if (self.recalled or self.memory_cue) and view["since_user"] < 4:  # the first few answers to the user
            view["past_tables"], view["memory_cue"] = self.recalled, self.memory_cue
        return view

    def ledger(self):
        """Request, explicit conditions and line links, recomputed from published lines (no model call)."""
        lines = [m for m in self.messages if m.text]
        key = (len(lines), len(lines[-1].text) if lines else 0, self.topic)
        if key != self._ledger_key:
            self._ledger = Ledger([{"speaker": m.speaker, "name": m.name, "text": m.text} for m in lines], topic=self.topic,
                                  strict_chains=self.settings.strict_chains)
            self._ledger_key = key
        return self._ledger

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
                    raw = await self.provider.complete(assemble_messages(ledger, reason), self, kind="result",
                                                       max_tokens=self.settings.result_max_output_tokens)
                    outcome = finish_outcome(ledger, raw, reason)
                except asyncio.CancelledError:
                    raise
                except BudgetExceeded:
                    outcome = fallback_outcome(ledger, reason, "호출 한도에 닿아 대화에서 바로 찾은 내용만 보여요.")
                except Exception:
                    outcome = fallback_outcome(ledger, reason, "결과 정리를 만들지 못해 대화에서 바로 찾은 내용만 보여요.")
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
                    raw = await self.provider.complete(next_messages(ledger, self.goal or ""), self, kind="next_topics",
                                                       max_tokens=1200)
                    topics = parse_topics(raw, ledger)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    topics = None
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
            if self.idle_for_user() or self.user_typing():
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
            try:
                plans = await self.provider.decide_all(self)
            except BudgetExceeded:
                self.emit("budget_exhausted")
                for agent in self.agents:
                    if agent is not self.active_agent:
                        self.state(agent, State.IDLE)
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
            if not self.requests and not self.active_agent:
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
        limit = self.settings.max_autonomous_turns
        if not limit or self.autonomous_turns < limit or self.active_agent:
            return False
        if not self.awaiting_user:
            self.awaiting_user = True
            self.requests.clear()
            for agent in self.agents:
                agent.pending = None
                self.state(agent, State.LISTENING)
            self.emit("conversation_idle", reason="user_turn", turns=self.autonomous_turns)
            self.save()
        return True

    async def start(self, wait_for_user=False):
        self.status = "running"
        self.waiting_for_start = wait_for_user
        self.emit("session_started", topic=self.topic, mode=self.mode)
        self.start_loops()
        self.save()

    async def agent_loop(self, agent):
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
            except BudgetExceeded:
                self.state(agent, State.IDLE)
                self.emit("budget_exhausted", agent.id)
                return
            except ProviderError as error:
                self.state(agent, State.LISTENING)
                self.emit("provider_error", agent.id, code=error.code, retry_after=error.retry_after)
                await asyncio.sleep(error.retry_after)
                continue
            except asyncio.CancelledError:
                raise
            except Exception:
                self.state(agent, State.LISTENING)
                self.emit("provider_error", agent.id, code="decision_failed")
                await asyncio.sleep(self.settings.reevaluate_seconds)
                continue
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
            if decision.desire >= 0.5 and decision.relevance >= 0.3 and decision.thought:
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
            if self.settings.session_max_calls and self.calls >= self.settings.session_max_calls and not self.active_agent:
                asyncio.create_task(self.end("call_budget"))
                return
            if self.settings.session_max_messages and len(self.messages) >= self.settings.session_max_messages and not self.active_agent:
                asyncio.create_task(self.end("message_budget"))
                return
            if self.settings.session_max_seconds and time.monotonic() - self.started >= self.settings.session_max_seconds:
                asyncio.create_task(self.end("time_budget"))
                return
            if self.subscribers:
                self.last_viewer = time.monotonic()
            elif self.settings.unwatched_pause_seconds and time.monotonic() - self.last_viewer >= self.settings.unwatched_pause_seconds:
                asyncio.create_task(self.pause("no_viewer"))
                return
            self.discard_stale()
            if self.idle_for_user():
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
        started = time.monotonic()
        try:
            gap = 0 if self.last_finished_speaker == "user" else turn_gap(self.settings, self.speed, self.last_finished_text)
            initial_delay = max(0, max(self.last_finished_at + gap, self.continuation_at) - time.monotonic())
            self.continuation_at = 0
            if initial_delay:
                self.emit("turn_gap", request.agent.id, seconds=round(initial_delay, 2))
            view = self.view()
            # Every turn: uneven length, rotating move, no repeated tics.
            ledger = self.ledger()
            # Read from the published lines only: an unanswered objection, a table circling one point, ideas never
            # checked against real conditions. Each turns into this turn's move; no extra model call.
            signals = {"objection": ledger.open_objection(), "narrow": ledger.narrow(), "untested": ledger.untested()}
            shape = turn_shape(view["recent"], self.recent_shapes, self.recent_moves, len(self.messages),
                               drift=self.drift, since_user=self.since_user(), signals=signals)
            self.recent_shapes = (self.recent_shapes + [shape["shape"]])[-4:]
            self.recent_moves = (self.recent_moves + [shape["move"]])[-8:]
            view["turn_shape"] = shape
            limit = min(self.settings.max_speech_chars, shape["cap"])
            # Past the shape's length a line may only finish the sentence it is in, never start another.
            hard = max(limit, self.settings.max_speech_chars) if self.settings.speech_finish_sentence else limit
            async with asyncio.timeout(120 + gap) as budget:
                source = self.provider.stream(request.agent, view, request.decision, self)
                async with aclosing(paced_stream(source, self.settings, request.agent.id, initial_delay)) as stream:
                    async for chunk in stream:
                        if self.status != "running":
                            interrupted = True
                            break
                        chunk = chunk[:max(0, hard - len(message.text))]
                        if not chunk:
                            break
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
        except BudgetExceeded:
            failed = True
            self.emit("budget_exhausted", request.agent.id)
        except ProviderError as error:
            failed = True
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
            message.interrupted = interrupted or failed
            message.finished = True
            request.agent.last_spoke = time.monotonic()
            request.agent.pending = None
            request.agent.desire = 0
            self.state(request.agent, State.INTERRUPTED if message.interrupted else State.LISTENING,
                       "agent_interrupted" if message.interrupted else "agent_finished",
                       message=message.public(), reason=self.interrupt_reason if interrupted else ("provider_error" if failed else "complete"))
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
            self.epoch += 1
            # No stale pre-user plan may speak after user participation.
            for request in self.requests.values():
                request.agent.pending = None
                self.state(request.agent, State.LISTENING)
            self.requests.clear()
            await self.cancel_speech("user")
            message = Message("user", "나", text, finished=True)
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
            await self.recall(text)
            if self.settings.goal_card:
                self.start_goal_revision(text)
            self.last_finished_at = time.monotonic()
            self.last_finished_text = text
            self.last_finished_speaker = "user"
            self.autonomous_turns = 0
            self.awaiting_user = False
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
        """Look through this person's earlier tables for what they just said, before the friends answer."""
        try:
            if self.past is None:  # read once per table, off the event loop
                owner = self.visitor if self.source == "share" and self.visitor else "local"
                self.past = await asyncio.to_thread(PastTables.load, self.settings.data_dir, owner, self.id)
            self.recalled, self.memory_cue = self.past.recall(text)
        except Exception:
            self.recalled, self.memory_cue = [], False
            return
        if self.recalled:
            self.emit("memory_recalled", topics=[table["topic"] for table in self.recalled])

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
            raw = await self.provider.complete(goal_messages(previous, first, text), self, kind="goal", max_tokens=400)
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
            self.interrupt_reason = "pause"
            self.status = "paused"
            self.paused_at = time.monotonic()
            self.epoch += 1
            await self.cancel_loops()
            await self.cancel_speech("pause")
            for agent in self.agents:
                self.state(agent, State.IDLE)
            self.emit("session_paused", **({"reason": reason} if reason else {}))
            self.save()

    async def resume(self):
        async with self.control:
            if self.status != "paused":
                return
            if wait := self.daily_quota_wait():
                await self.pause_for_daily_quota(wait['seconds'])
                return
            if self.paused_at is not None:
                self.started += time.monotonic() - self.paused_at
                self.paused_at = None
            self.auto_paused = False
            self.last_viewer = time.monotonic()
            self.status = "running"
            self.autonomous_turns = 0
            self.awaiting_user = False
            for agent in self.agents:
                self.state(agent, State.LISTENING)
            self.changed()
            self.emit("session_resumed")
            self.start_loops()
            self.save()

    async def continue_conversation(self):
        async with self.control:
            if self.status != "running":
                return
            self.autonomous_turns = 0
            self.awaiting_user = False
            self.changed()
            self.emit("conversation_continued")
            self.save()

    async def end(self, reason="user"):
        async with self.control:
            if self.status == "ended":
                return
            self.interrupt_reason = reason
            self.status = "ended"
            self.end_reason = reason
            self.epoch += 1
            await self.cancel_loops()
            await self.cancel_speech("end")
            for agent in self.agents:
                self.state(agent, State.IDLE)
            self.emit("session_ended", reason=reason, calls=self.calls)
            # What is already on the table is kept even if no model call follows.
            self.outcome = fallback_outcome(self.ledger(), reason)
            if self.settings.result_on_end and reason in ("message_budget", "time_budget") and hasattr(self.provider, "complete"):
                self.outcome_task = asyncio.create_task(self.assemble_result(), name=f"{self.id}:outcome")
            self.save()
