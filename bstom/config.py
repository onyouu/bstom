from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Literal

APP_REVISION = "minimal-openrouter-v22"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", ".env.local"), extra="ignore")
    bstom_mode: str = "mock"
    llm_provider: Literal["gemini", "compatible", "ollama", "openrouter"] = "gemini"
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    llm_model: str = "gemini-3.5-flash-lite"
    gemini_api_key: str = Field(default="", repr=False)
    llm_api_key: str = Field(default="", repr=False)
    openrouter_api_key: str = Field(default="", repr=False)
    decision_provider: Literal["same", "jev"] = "same"
    jev_api_key: str = Field(default="", repr=False)
    jev_model: str = "jev-latest"
    jev_base_url: str = "https://api.typesafe.ai/v1"
    jev_requests_per_minute: int = Field(60, ge=0, le=10000)
    jev_tokens_per_minute: int = Field(0, ge=0, le=10000000)
    # Where the typed JEV questions are answered: TypeSafe, or the same questions as JSON through OpenRouter.
    # typesafe: TypeSafe /systemone. openrouter_jev: the same JEV model through OpenRouter's decisions endpoint.
    # openrouter: the same questions answered as JSON by a chat model (jev_openrouter_model).
    jev_backend: Literal["typesafe", "openrouter_jev", "openrouter"] = "openrouter_jev"
    jev_openrouter_decisions_model: str = "typesafe/jev-1.14"
    jev_openrouter_model: str = "google/gemini-3.8-flash"
    jev_openrouter_timeout_seconds: float = Field(12, ge=1, le=60)
    jev_min_confidence: float = Field(0.2, ge=0, le=1)
    api_max_concurrency: int = Field(4, ge=1, le=4)
    api_requests_per_minute: int = Field(0, ge=0, le=60)
    api_tokens_per_minute: int = Field(0, ge=0, le=1000000)
    # Call/cost limits pause a table; message/time limits end it and save the result.
    # Every model call counts: JEV judgments, speech lines (finished, cut or failed), result, next topics, goal.
    session_max_calls: int = Field(800, ge=0, le=5000)
    # Same, in US dollars: reported prices plus an estimate for calls that reported none (cancelled, failed).
    session_max_cost_usd: float = Field(1.0, ge=0, le=100)
    # After this many failed speech calls in a row the table pauses instead of retrying (0 = keep retrying).
    # Each failure also waits 2, 4, 8 … s (or the provider's retry-after) before the next turn.
    provider_failure_pause: int = Field(3, ge=0, le=20)
    # 0 = no limit: a table keeps brainstorming until the user ends it (or the user sets a cap in .env.local).
    session_max_messages: int = Field(1000, ge=0, le=1000)
    session_max_seconds: float = Field(0, ge=0, le=3600)
    # With no limits a table would talk forever after its tab closes. Pause it once nobody has watched
    # for this long (0 = never); it picks up again as soon as someone opens it. "Watching" means an open
    # connection whose page is visible: a hidden tab counts as away. The grace covers a refresh or a short drop.
    unwatched_pause_seconds: float = Field(60, ge=0, le=3600)
    # While the user is typing, no friend starts a new line. The browser refreshes the signal every few seconds;
    # without a refresh the hold lapses after this long, so a closed tab never freezes a table (0 = off).
    typing_hold_seconds: float = Field(6, ge=0, le=60)
    max_speech_chars: int = Field(120, ge=30, le=2000)
    max_output_tokens: int = Field(256, ge=64, le=2048)
    # A capped line finishes its first sentence (up to max_speech_chars) instead of ending in "…".
    speech_finish_sentence: bool = True
    # v22 switches, each measured on its own (design/V22-*.md).
    # A: share the opening line between tables and never hand the same friend two lines in a row.
    turn_balance: bool = True
    # B: when the last lines only circle known candidates, ask for the split condition or a small check.
    stall_hint: bool = True
    # C: past half the message cap with no draft of a requested text, ask for one real line of it.
    body_hint: bool = True
    # Fix C asks for a draft line once this many lines pass with none (half of the old 40-line cap).
    body_hint_after_lines: int = Field(20, ge=2, le=250)
    # Goal card: one call when the user speaks sets/revises a shared goal every friend keeps in view.
    goal_card: bool = False
    # D: the result call sees only chains whose every step changed the idea (condition, swap, split, check).
    strict_chains: bool = False
    # Phase 2 thinking engine (design/PHASE2-REPORT-*.md): modes with their own moves, JEV's flow/move/user-intent
    # answers in the call it already makes, idea board, stance, honored waits, looser floor sharing. False restores
    # the v22 behavior exactly (for old-vs-new comparison and as a rollback without a deploy).
    thinking_engine: bool = True
    # Phase 3 QUIET (design/PHASE3-REPORT-*.md): a table that has nothing worth adding goes quiet (no calls) instead
    # of talking on; productive tables are not cut at MAX_AUTONOMOUS_TURNS (it stretches to twice that while the
    # table is moving). False keeps the Phase 2 rules.
    quiet: bool = True
    # The invisible hand (bstom/compass.py): a coordinator that never speaks. It reads the table's depth, goal and
    # idea board each turn (no model call) and shapes the next line's move: mediate between the user and a
    # friend's objection, settle a split, bridge back to the goal, gather. False removes it entirely.
    compass: bool = True
    # After gathering, the round concludes (summary card + "go on?"), the way YES AND's Sage closes a session.
    compass_handoff: bool = True
    # YES AND-style ending: when no friend clears the confidence bar twice in a row (JEV's scores, no extra call),
    # or the table is stuck after its mode's tries, the round concludes instead of a filler line. False keeps the
    # Phase 3 rule (a filler line from the best-fitting friend, and a plain quiet when stuck).
    natural_end: bool = True
    # The temperature also reads meaning (bstom/meaning.py): one embedding call per round through OpenRouter, about
    # $0.0000005 a line, so the same idea in other words cools the table too. False: new words alone, no call.
    semantic_heat: bool = False
    meaning_model: str = "baai/bge-m3"
    meaning_timeout_seconds: float = Field(8, ge=.5, le=30)
    # The concluding summary: "model" (one result call, ~$0.01) or "local" (built from the ledger, free).
    end_summary: Literal["model", "local"] = "model"
    # Phase 4 (design/PHASE4-REPORT-*.md). "lean" drops what the speech prompt said twice (pointers to lines already in
    # the chat, repeated user questions, the reply target's text) and moves the friends' fixed traits into the
    # cached prefix. "full" is the Phase 3 prompt, kept for comparison.
    speech_context: Literal["full", "lean"] = "lean"
    # Short message ids (m1, m2 ...) in the JEV request instead of UUIDs, mapped back on parse.
    jev_short_ids: bool = True
    # Start a line's generation near the end of the reading gap (instead of at its start) when the user is likely to
    # cut in; the line still appears on time if the provider answers in its usual time.
    adaptive_prefetch: bool = True
    # What a quiet table keeps for its next thoughts: "off", "local" (ledger + idea board, no model call) or "model"
    # (local, then at most one bounded call per quiet when enough new lines came in; unmeasured, so off by default).
    memory_consolidation: Literal["off", "local", "model"] = "local"
    # When the paid pass runs: "resume" (only for a table the user comes back to; Phase 4 default) or "quiet".
    memory_model_when: Literal["resume", "quiet"] = "resume"
    memory_model_min_lines: int = Field(20, ge=4, le=500)
    memory_model_max_tokens: int = Field(600, ge=128, le=2000)
    memory_model_timeout_seconds: float = Field(20, ge=2, le=120)
    # One extra model call when the table ends on its message/time limit writes the user's result.
    result_on_end: bool = True
    result_max_output_tokens: int = Field(2500, ge=256, le=8192)
    reevaluate_seconds: float = Field(12, ge=0.05, le=120)
    speech_cooldown: float = Field(0, ge=0, le=60)
    # Minimum pause before the next friend line; longer lines still get len/turn_reading_chars_per_second.
    turn_pause_seconds: float = Field(6, ge=0, le=30)
    turn_reading_chars_per_second: float = Field(9, ge=0, le=100)
    # Soft limit: after this many friend lines with no word from the user the friends wait (the 이어가기 button or
    # any message lets them go on; a page coming back does not). A guard against endless talk, not an ending (0 = off).
    max_autonomous_turns: int = Field(40, ge=0, le=200)
    brainstorm_pause_seconds: float = Field(5, ge=0.05, le=30)
    jev_timeout_seconds: float = Field(2.5, ge=0.05, le=30)
    mock_chunk_delay: float = Field(0.08, ge=0, le=1)
    ollama_context_length: int = Field(2048, ge=1024, le=32768)
    ollama_fast_mode: bool = True
    ollama_gpu_layers: int = Field(-1, ge=-1, le=999)
    data_dir: str = "data"
    # Optional HTTPS hostname or public IPv4 address of a hosted instance.
    public_host: str = Field(default="", max_length=253, pattern=r"^(?:[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?)?$")
    # Visitors from any non-local host must enter this code first.
    share_code: str = Field(default="", repr=False)
    # Signs visitor cookies. Never the share code (friends know it). Empty: a random key kept in
    # <data_dir>/meta/visitor_key, so remembered phones and PCs survive a restart.
    visitor_key: str = Field(default="", repr=False)
    # Optional cap on visitor tables since the server started; 0 (default) means none, credits limit each visitor.
    share_max_tables: int = Field(0, ge=0, le=10000)
    # Let anyone who has the address in without a code; each browser still sees only its own tables.
    share_open: bool = False
    # Credits (bstom/credits.py): one friend line on screen = one credit. Visitors get credits_grant each cycle (a day
    # or a month, Korean time; the developer view can change both later without a restart) plus coupon credits. This
    # PC is free unless credits_local; tables without a model (mock) are always free.
    credits_enabled: bool = True
    credits_grant: int = Field(100, ge=0, le=1_000_000)
    credits_cycle: Literal["day", "month"] = "day"
    # One cap on what all visitor tables together may spend (USD, real reported cost; 0 = none). Only the first
    # default: data/meta/spend_cap.json and developer mode change it. "total" never resets by itself.
    spend_cap_usd: float = Field(0, ge=0, le=100000)
    spend_cap_cycle: Literal["total", "day", "month"] = "total"
    credits_local: bool = False
    # The door for other people's AI assistants (bstom/agentdoor.py). 0 = closed. Like the cap above, only the first
    # default: data/meta/agent_cap.json and developer mode change it.
    agent_spend_cap_usd: float = Field(0, ge=0, le=100000)
    agent_tables_per_day: int = Field(20, ge=1, le=10000)       # all assistants together
    agent_tables_per_address: int = Field(4, ge=1, le=10000)    # a day, from one address
    # Brakes against abuse, per network address (bstom/guard.py; memory only, private networks not counted; 0 = off).
    guard_requests_per_minute: int = Field(600, ge=0, le=100000)   # all /api calls and live connections
    guard_tables_per_hour: int = Field(40, ge=0, le=100000)        # tables with a real model
    guard_guests_per_day: int = Field(20, ge=0, le=100000)         # different browsers without a sign-in
    guard_welcome_per_day: int = Field(10, ge=0, le=100000)        # first-visit coupons
    guard_wrong_codes_per_hour: int = Field(8, ge=0, le=1000)       # wrong entry codes
    guard_messages_per_minute: int = Field(20, ge=0, le=1000)      # one visitor's own lines
    # Tables kept in memory. Past this, tables nobody is watching are saved to history to make room.
    max_open_tables: int = Field(200, ge=10, le=10000)
    # Optional sign-in with Google (bstom/accounts.py). Both values come from a "Web application" OAuth client whose
    # redirect address is https://<PUBLIC_HOST>/auth/google/callback; while either is empty there is no sign-in button.
    google_client_id: str = Field(default="", max_length=200)
    google_client_secret: str = Field(default="", repr=False)
    # Who sees the developer view (every visitor and table) from another address: the person signed in with Google
    # under this e-mail address. Empty = nobody. On this PC it is always open.
    dev_email: str = Field(default="", max_length=254, repr=False)

    @property
    def active_api_key(self):
        if self.llm_provider == "ollama":
            return ""
        if self.llm_provider == "openrouter":
            return self.openrouter_api_key
        return self.gemini_api_key if self.llm_provider == "gemini" else self.llm_api_key

    @property
    def live_available(self):
        speech_ready = self.llm_provider == "ollama" or bool(self.active_api_key)
        return speech_ready and (self.decision_provider != "jev" or bool(
            self.openrouter_api_key if self.jev_backend.startswith("openrouter") else self.jev_api_key))

    @property
    def provider_name(self):
        speech = {"gemini": "Gemini", "compatible": "OpenAI 호환 API", "ollama": "로컬 Ollama", "openrouter": "Gemini Flash · OpenRouter"}[self.llm_provider]
        judge = "Gemini Flash 판단" if self.jev_backend == "openrouter" else "JEV 판단"
        judge += " · OpenRouter" if self.jev_backend == "openrouter_jev" else ""
        return f"{judge} · {speech} 발언" if self.decision_provider == "jev" else speech
