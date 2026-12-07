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
    session_max_calls: int = Field(0, ge=0, le=1000)
    # 0 = no limit: a table keeps brainstorming until the user ends it (or the user sets a cap in .env.local).
    session_max_messages: int = Field(0, ge=0, le=500)
    session_max_seconds: float = Field(0, ge=0, le=3600)
    # With no limits a table would talk forever after its tab closes. Pause it once nobody has watched
    # for this long (0 = never); it picks up again as soon as someone opens it.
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
    # One extra model call when the table ends on its message/time limit writes the user's result.
    result_on_end: bool = True
    result_max_output_tokens: int = Field(1500, ge=256, le=8192)
    reevaluate_seconds: float = Field(12, ge=0.05, le=120)
    speech_cooldown: float = Field(0, ge=0, le=60)
    # Minimum pause before the next friend line; longer lines still get len/turn_reading_chars_per_second.
    turn_pause_seconds: float = Field(3, ge=0, le=30)
    turn_reading_chars_per_second: float = Field(18, ge=0, le=100)
    max_autonomous_turns: int = Field(0, ge=0, le=20)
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
    share_max_tables: int = Field(10, ge=0, le=200)
    # Let anyone who has the address in without a code; each browser still sees only its own tables.
    share_open: bool = False
    # Unlocks the developer view (every visitor and table) from a non-local address; this PC needs no key.
    dev_key: str = Field(default="", repr=False)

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
