from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Literal

APP_REVISION = "minimal-openrouter-v15"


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
    jev_min_confidence: float = Field(0.2, ge=0, le=1)
    api_max_concurrency: int = Field(4, ge=1, le=4)
    api_requests_per_minute: int = Field(0, ge=0, le=60)
    api_tokens_per_minute: int = Field(0, ge=0, le=1000000)
    session_max_calls: int = Field(0, ge=0, le=1000)
    session_max_messages: int = Field(40, ge=0, le=500)
    session_max_seconds: float = Field(900, ge=0, le=3600)
    max_speech_chars: int = Field(120, ge=30, le=2000)
    max_output_tokens: int = Field(256, ge=64, le=2048)
    reevaluate_seconds: float = Field(12, ge=0.05, le=120)
    speech_cooldown: float = Field(0, ge=0, le=60)
    turn_pause_seconds: float = Field(8, ge=0, le=30)
    turn_reading_chars_per_second: float = Field(18, ge=0, le=100)
    max_autonomous_turns: int = Field(0, ge=0, le=20)
    brainstorm_pause_seconds: float = Field(5, ge=0.05, le=30)
    jev_timeout_seconds: float = Field(2.5, ge=0.05, le=30)
    mock_chunk_delay: float = Field(0.08, ge=0, le=1)
    ollama_context_length: int = Field(2048, ge=1024, le=32768)
    ollama_fast_mode: bool = True
    ollama_gpu_layers: int = Field(-1, ge=-1, le=999)
    data_dir: str = "data"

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
        return speech_ready and (self.decision_provider != "jev" or bool(self.jev_api_key))

    @property
    def provider_name(self):
        speech = {"gemini": "Gemini", "compatible": "OpenAI 호환 API", "ollama": "로컬 Ollama", "openrouter": "Gemini Flash · OpenRouter"}[self.llm_provider]
        return f"JEV 판단 · {speech} 발언" if self.decision_provider == "jev" else speech
