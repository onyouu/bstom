"""Provider boundary. API limits apply globally, not once per agent/session."""
import asyncio
import hashlib
import json
import re
import time
import random
import math
from pathlib import Path
from email.utils import parsedate_to_datetime
from collections import deque
from contextlib import asynccontextmanager
from urllib.parse import urlparse

import httpx
from pydantic import Field

from .models import Decision
from .prompts import decision_messages, local_decision_messages, speech_messages
from .quotes import bare


class BudgetExceeded(Exception):
    """A table's hard call/cost budget is used up. Carries which one ("call_budget" or "cost_budget")."""
    def __init__(self, reason="call_budget"):
        self.reason = reason
        super().__init__(reason)


class Reservation(list):
    """[start time, reserved tokens] for the per-minute window, plus the session's record of this one call."""
    record = None


def prompt_hash(messages):
    """Short fingerprint of the fixed instructions a call used (system text), so a saved line can be traced
    to the prompt that produced it even after the prompt files change on disk."""
    system = "\n".join(m.get("content", "") if isinstance(m.get("content"), str) else json.dumps(m.get("content"), ensure_ascii=False)
                       for m in messages if m.get("role") == "system")
    return hashlib.sha256(system.encode("utf-8")).hexdigest()[:12] if system else None


class ProviderError(Exception):
    def __init__(self, code="network_error", retry_after=8, requires_user_action=False):
        self.code = code
        self.retry_after = retry_after
        self.requires_user_action = requires_user_action
        super().__init__(code)


class CallGate:
    def __init__(self, settings, scope="speech"):
        self.settings = settings
        self.semaphore = asyncio.Semaphore(settings.api_max_concurrency)
        self.lock = asyncio.Lock()
        self.starts = deque()
        self.tokens = deque()
        self.blocked_until = 0.0
        self.rate_limit_failures = 0
        self.blocked_reason = "provider_retry"
        self.daily_quota_path = None
        if scope == "speech" and settings.llm_provider == "gemini":
            identity = hashlib.sha256((settings.llm_base_url + settings.llm_model + settings.active_api_key).encode()).hexdigest()[:16]
            self.daily_quota_path = Path(settings.data_dir) / f'.speech-quota-{identity}.json'
            try:
                expiry = float(json.loads(self.daily_quota_path.read_text(encoding='utf-8'))['expires_at'])
                remaining = expiry - time.time()
                if math.isfinite(remaining) and 0 < remaining <= 86400:
                    self.blocked_until = time.monotonic() + remaining
                    self.blocked_reason = "daily_quota_exhausted"
            except (OSError, ValueError, KeyError, TypeError):
                pass

    def remember_daily_quota(self, delay):
        self.blocked_until = time.monotonic() + delay
        self.blocked_reason = "daily_quota_exhausted"
        if self.daily_quota_path:
            try:
                self.daily_quota_path.parent.mkdir(parents=True, exist_ok=True)
                self.daily_quota_path.write_text(json.dumps({'expires_at':time.time() + delay}), encoding='utf-8')
            except OSError:
                pass  # The in-memory block still prevents a retry storm.

    def wait_status(self):
        seconds = max(0, self.blocked_until - time.monotonic())
        return {"seconds": round(seconds, 1), "reason": self.blocked_reason} if seconds else None

    @asynccontextmanager
    async def call(self, session, estimated_tokens=0, kind="speech", model=None, prompt=None):
        record = None
        async with self.semaphore:
            while True:
                if self.blocked_reason == 'daily_quota_exhausted' and self.blocked_until > time.monotonic():
                    raise ProviderError('daily_quota_exhausted', self.blocked_until - time.monotonic())
                async with self.lock:
                    now = time.monotonic()
                    while self.starts and self.starts[0] <= now - 60:
                        self.starts.popleft()
                    while self.tokens and self.tokens[0][0] <= now - 60:
                        self.tokens.popleft()
                    delay = max(0, self.blocked_until - now)
                    if self.settings.api_requests_per_minute and len(self.starts) >= self.settings.api_requests_per_minute:
                        delay = max(delay, self.starts[0] + 60 - now)
                    if self.settings.api_tokens_per_minute and self.tokens and sum(tokens for _, tokens in self.tokens) + estimated_tokens > self.settings.api_tokens_per_minute:
                        delay = max(delay, self.tokens[0][0] + 60 - now)
                    if delay <= 0:
                        if hasattr(session, "open_call"):
                            # The table checks and reserves its own budget (calls and cost) in one step, so
                            # requests started together cannot all pass the same last unit of budget.
                            record = session.open_call(kind, model or self.settings.llm_model, prompt)
                            if hasattr(record, "sent"):
                                record.sent = int(estimated_tokens)
                        else:
                            if self.settings.session_max_calls and session.calls >= self.settings.session_max_calls:
                                raise BudgetExceeded()
                            session.calls += 1
                            if hasattr(session, "call_counts"):
                                session.call_counts[kind] = session.call_counts.get(kind, 0) + 1
                        self.starts.append(now)
                        reservation = Reservation([now, estimated_tokens])
                        reservation.record = record
                        self.tokens.append(reservation)
                        break
                if delay >= 0.5:
                    session.emit("api_wait", seconds=round(delay, 1),
                                 reason="provider_retry" if self.blocked_until > time.monotonic() else "configured_pacing")
                await asyncio.sleep(max(0.01, delay))
            # Every started request is closed with what happened to it: a cancelled or failed call may still
            # have been billed, so it is recorded (with an estimate when the provider reported no cost).
            status, code = "ok", None
            try:
                yield reservation
            except (asyncio.CancelledError, GeneratorExit):
                status = "cancelled"
                raise
            except ProviderError as error:
                status, code = "error", error.code
                raise
            except BudgetExceeded:
                status = "budget"
                raise
            except BaseException as error:
                status, code = "error", type(error).__name__
                raise
            finally:
                if record is not None:
                    session.close_call(record, status, code)


def report_usage(session, agent_id, call, usage, reservation=None):
    """Log what the provider says a call cost, for per-table cost measurement."""
    if not isinstance(usage, dict) or not hasattr(session, "emit"):
        return
    details = usage.get("completion_tokens_details") or {}
    prompt_details = usage.get("prompt_tokens_details") or {}
    fields = {"prompt_tokens": usage.get("prompt_tokens", usage.get("input_tokens")),
              "cached_tokens": prompt_details.get("cached_tokens"),
              "completion_tokens": usage.get("completion_tokens", usage.get("output_tokens")),
              "reasoning_tokens": details.get("reasoning_tokens"), "cost": usage.get("cost")}
    fields = {k: v for k, v in fields.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    record = getattr(reservation, "record", None)
    if record is not None:
        record.usage = fields
        record.agent_id = agent_id
    session.emit("usage", agent_id, call=call, **fields)


class CompatibleLLM:
    def __init__(self, settings, gate):
        self.settings, self.gate = settings, gate
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(25), follow_redirects=False)

    def payload(self, messages, stream=False, decision=False):
        payload = {"model": self.settings.llm_model, "messages": messages,
                   "max_completion_tokens": self.settings.max_output_tokens,
                   "stream": stream, "temperature": 0.85}
        if decision:
            payload["response_format"] = {"type": "json_object"}
        if "gpt-oss" in self.settings.llm_model:
            payload["reasoning_effort"] = "low"
        elif "qwen3" in self.settings.llm_model:
            payload["reasoning_effort"] = "none"
        if stream:
            payload["stream_options"] = {"include_usage": True}
        return payload

    def headers(self):
        return {"Authorization": f"Bearer {self.settings.llm_api_key}"}

    def estimate(self, messages):
        # Conservative UTF-8 estimate + reserved output, not a billing measurement.
        return sum(len(m["content"].encode("utf-8")) // 2 + 12 for m in messages) + self.settings.max_output_tokens

    def check(self, response):
        if response.status_code == 429:
            self.gate.rate_limit_failures += 1
            fallback = min(300, 15 * 2 ** min(self.gate.rate_limit_failures - 1, 5)) + random.uniform(0, 2)
            header = response.headers.get("retry-after")
            try:
                delay = max(1, float(header)) if header is not None else fallback
            except ValueError:
                try:
                    delay = max(1, parsedate_to_datetime(header).timestamp() - time.time())
                except (ValueError, TypeError, OverflowError):
                    delay = fallback
            self.gate.blocked_until = max(self.gate.blocked_until, time.monotonic() + delay)
            if self.settings.llm_provider == 'gemini':
                try:
                    details = response.json().get('error', {}).get('details', [])
                    daily = False
                    for detail in details:
                        if detail.get('@type', '').endswith('QuotaFailure'):
                            daily |= any('PerDay' in v.get('quotaId', '') for v in detail.get('violations', []))
                        if detail.get('@type', '').endswith('RetryInfo'):
                            seconds = float(detail.get('retryDelay', '0s').removesuffix('s'))
                            if math.isfinite(seconds) and seconds > 0:
                                delay = max(delay, min(86400, seconds))
                    if daily:
                        self.gate.remember_daily_quota(delay)
                        raise ProviderError('daily_quota_exhausted', delay)
                except (ValueError, KeyError, TypeError, AttributeError):
                    pass
            self.gate.blocked_reason = 'provider_retry'
            self.gate.blocked_until = max(self.gate.blocked_until, time.monotonic() + delay)
            raise ProviderError("rate_limited", delay)
        if response.is_error:
            # Provider response bodies may echo credentials or private prompts.
            raise ProviderError(f"http_{response.status_code}", 15)
        if self.gate.blocked_until <= time.monotonic():
            self.gate.rate_limit_failures = 0

    async def decide(self, agent, view, session):
        try:
            messages = decision_messages(agent, view)
            async with self.gate.call(session, self.estimate(messages), kind="decision", prompt=prompt_hash(messages)) as reservation:
                response = await self.client.post(self.settings.llm_base_url.rstrip("/") + "/chat/completions",
                                                  headers=self.headers(),
                                                  json=self.payload(messages, decision=True))
                self.check(response)
                result = response.json()
                usage = result.get("usage", {}).get("total_tokens")
                if isinstance(usage, int) and usage >= 0:
                    reservation[1] = usage
                report_usage(session, agent.id, "decision", result.get("usage"), reservation)
                content = result["choices"][0]["message"]["content"]
                return Decision.model_validate_json(content)
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError("invalid_response" if not isinstance(exc, httpx.HTTPError) else "network_error") from None

    async def complete(self, messages, session, kind="result", max_tokens=None):
        """One non-streaming JSON answer for the table's result; not used for dialogue."""
        if hasattr(session, "call_counts"):
            session.call_counts.setdefault(kind, 0)
        body = self.payload(messages, decision=True)
        for key in ("max_completion_tokens", "max_tokens"):
            if key in body and max_tokens:
                body[key] = max_tokens
        body["temperature"] = 0.4
        try:
            async with self.gate.call(session, self.estimate(messages), kind=kind, prompt=prompt_hash(messages)) as reservation:
                response = await self.client.post(self.settings.llm_base_url.rstrip("/") + "/chat/completions",
                                                  headers=self.headers(), json=body, timeout=90)
                self.check(response)
                result = response.json()
                usage = result.get("usage", {}).get("total_tokens")
                if isinstance(usage, int) and usage >= 0:
                    reservation[1] = usage
                report_usage(session, None, kind, result.get("usage"), reservation)
                return result["choices"][0]["message"]["content"]
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError("invalid_response" if not isinstance(exc, httpx.HTTPError) else "network_error") from None

    async def stream(self, agent, view, decision, session):
        try:
            messages = speech_messages(agent, view, decision)
            async with self.gate.call(session, self.estimate(messages), prompt=prompt_hash(messages)) as reservation:
                async with self.client.stream("POST", self.settings.llm_base_url.rstrip("/") + "/chat/completions",
                                              headers=self.headers(),
                                              json=self.payload(messages, stream=True)) as response:
                    self.check(response)
                    reported = None
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        item = json.loads(data)
                        raw = item.get("usage") or item.get("x_groq", {}).get("usage")
                        reported = raw or reported
                        usage = (raw or {}).get("total_tokens")
                        if isinstance(usage, int) and usage >= 0:
                            reservation[1] = usage
                        choices = item.get("choices", [])
                        if choices:
                            chunk = choices[0].get("delta", {}).get("content")
                            if chunk:
                                yield chunk
                    report_usage(session, agent.id, "speech", reported, reservation)
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            raise ProviderError("stream_error") from None

    async def close(self):
        await self.client.aclose()


class OpenRouterLLM(CompatibleLLM):
    """OpenRouter speech adapter with its own credential and Flash reasoning options."""

    def headers(self):
        return {"Authorization": f"Bearer {self.settings.openrouter_api_key}", "X-Title": "Bstom"}

    def payload(self, messages, stream=False, decision=False):
        body = super().payload(messages, stream=stream, decision=decision)
        body["max_tokens"] = body.pop("max_completion_tokens")
        body["reasoning"] = {"effort": "minimal", "exclude": True}
        body["usage"] = {"include": True}  # OpenRouter reports the real per-call cost
        if self.settings.llm_model.startswith("google/"):
            # The fixed system prompt (rules, examples) is the same for every friend and turn. Gemini reuses it
            # only when asked with cache_control and when the call lands on Google AI Studio: measured
            # 2026-12-08, Vertex cached nothing, AI Studio cached about half the prompt (~40% cheaper a line).
            body["messages"] = [{**m, "content": [{"type": "text", "text": m["content"], "cache_control": {"type": "ephemeral"}}]}
                                if i == 0 and m.get("role") == "system" and isinstance(m.get("content"), str) else m
                                for i, m in enumerate(body["messages"])]
            body["provider"] = {"order": ["google-ai-studio"], "allow_fallbacks": True}
        return body

    def check(self, response):
        if response.status_code == 402:
            raise ProviderError("credit_required", 0, requires_user_action=True)
        if response.status_code in (401, 403):
            raise ProviderError("authentication_failed", 0, requires_user_action=True)
        return super().check(response)


class GeminiLLM(CompatibleLLM):
    """Native Gemini REST adapter; secrets stay in headers, never URL parameters."""

    def headers(self):
        return {"x-goog-api-key": self.settings.gemini_api_key}

    def endpoint(self, method):
        model = self.settings.llm_model.removeprefix("models/")
        return f'{self.settings.llm_base_url.rstrip("/")}/models/{model}:{method}'

    def payload(self, messages, stream=False, decision=False):
        config = {"maxOutputTokens": self.settings.max_output_tokens, "temperature": 0.85}
        if self.settings.llm_model.removeprefix("models/").startswith("gemini-3"):
            config["thinkingConfig"] = {"thinkingLevel": "LOW"}
        if decision:
            config.update(responseMimeType="application/json", responseJsonSchema=Decision.model_json_schema())
        return {"systemInstruction": {"parts": [{"text": "\n".join(m["content"] for m in messages if m["role"] == "system")}]},
                "contents": [{"role": "model" if m["role"] == "assistant" else "user",
                              "parts": [{"text": m["content"]}]} for m in messages if m["role"] != "system"],
                "generationConfig": config}

    @staticmethod
    def content(result, reservation):
        meta = result.get("usageMetadata") or {}
        usage = meta.get("totalTokenCount")
        if isinstance(usage, int) and usage >= 0:
            reservation[1] = usage
            if getattr(reservation, "record", None) is not None:  # tokens only; Gemini reports no price
                reservation.record.usage = {k: v for k, v in {"prompt_tokens": meta.get("promptTokenCount"),
                                            "completion_tokens": meta.get("candidatesTokenCount"),
                                            "cached_tokens": meta.get("cachedContentTokenCount")}.items()
                                            if isinstance(v, int)}
        if result.get("error"):
            raise ProviderError("provider_stream_error")
        if result.get("promptFeedback", {}).get("blockReason"):
            raise ProviderError("content_blocked", 15)
        candidates = result.get("candidates", [])
        if not candidates:
            return ""
        candidate = candidates[0]
        reason = candidate.get("finishReason")
        if reason and reason not in ("STOP", "MAX_TOKENS"):
            raise ProviderError("content_blocked", 15)
        return "".join(part.get("text", "") for part in candidate.get("content", {}).get("parts", [])
                       if not part.get("thought"))

    async def complete(self, messages, session, kind="result", max_tokens=None):
        if hasattr(session, "call_counts"):
            session.call_counts.setdefault(kind, 0)
        body = self.payload(messages)
        body["generationConfig"].update(responseMimeType="application/json", temperature=0.4)
        if max_tokens:
            body["generationConfig"]["maxOutputTokens"] = max_tokens
        try:
            async with self.gate.call(session, self.estimate(messages), kind=kind, prompt=prompt_hash(messages)) as reservation:
                response = await self.client.post(self.endpoint("generateContent"), headers=self.headers(),
                                                  json=body, timeout=90)
                self.check(response)
                return self.content(response.json(), reservation)
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError("network_error" if isinstance(exc, httpx.HTTPError) else "invalid_response") from None

    async def decide(self, agent, view, session):
        try:
            messages = decision_messages(agent, view)
            async with self.gate.call(session, self.estimate(messages), kind="decision", prompt=prompt_hash(messages)) as reservation:
                response = await self.client.post(self.endpoint("generateContent"), headers=self.headers(),
                                                  json=self.payload(messages, decision=True))
                self.check(response)
                return Decision.model_validate_json(self.content(response.json(), reservation))
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError("network_error" if isinstance(exc, httpx.HTTPError) else "invalid_response") from None

    async def stream(self, agent, view, decision, session):
        try:
            messages = speech_messages(agent, view, decision)
            received = False
            async with self.gate.call(session, self.estimate(messages), prompt=prompt_hash(messages)) as reservation:
                async with self.client.stream("POST", self.endpoint("streamGenerateContent"), params={"alt": "sse"},
                                              headers=self.headers(), json=self.payload(messages)) as response:
                    self.check(response)
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if not data:
                            continue
                        chunk = self.content(json.loads(data), reservation)
                        if chunk:
                            received = True
                            yield chunk
                    if not received:
                        raise ProviderError("empty_response")
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            raise ProviderError("stream_error") from None


class PreparedReply(Decision):
    thought: str = Field(max_length=40)
    interest: str = Field(max_length=30)
    memory: str = Field(default="", max_length=40)
    utterance: str = Field(max_length=140)


class OllamaLLM(CompatibleLLM):
    """Loopback inference only. No cloud fallback, API keys or remote quotas."""

    def __init__(self, settings, gate):
        host = urlparse(settings.llm_base_url)
        if host.scheme != "http" or host.hostname not in ("127.0.0.1", "localhost", "::1") or host.username or host.password:
            raise ValueError("Ollama must use a loopback HTTP address")
        if "cloud" in settings.llm_model.lower() or "/" in settings.llm_model:
            raise ValueError("Use a downloaded local model, not a cloud model")
        self.settings, self.gate = settings, gate
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(120), trust_env=False, follow_redirects=False)
        self.prepared = {}

    def headers(self):
        return {}

    def payload(self, messages, stream=False, decision=False):
        body = {"model": self.settings.llm_model, "messages": messages, "stream": stream,
                "think": False, "keep_alive": "30m",
                "options": {"num_ctx": self.settings.ollama_context_length,
                            "num_predict": self.settings.max_output_tokens, "temperature": 0.65}}
        if decision:
            body["format"] = (PreparedReply if self.settings.ollama_fast_mode else Decision).model_json_schema()
        if self.settings.ollama_gpu_layers >= 0:
            body["options"]["num_gpu"] = self.settings.ollama_gpu_layers
        return body

    def endpoint(self):
        return self.settings.llm_base_url.rstrip("/") + "/api/chat"

    async def decide(self, agent, view, session):
        epoch = session.epoch
        try:
            async with self.gate.call(session, kind="decision"):
                # A GPU queue must not make every participant judge old context.
                view.update(session.view(view.get("reflection", 0)))
                view["_observed_revision"] = session.revision
                if self.settings.ollama_fast_mode:
                    messages = local_decision_messages(agent, view)
                else:
                    messages = decision_messages(agent, view)
                response = await self.client.post(self.endpoint(), json=self.payload(messages, decision=True))
                self.check(response)
                result = response.json()
                if result.get("error"):
                    raise ProviderError("local_model_error", 2)
                content = result["message"]["content"]
                if self.settings.ollama_fast_mode:
                    reply = PreparedReply.model_validate_json(content)
                    if re.search(r"[\u3040-\u30ff]", reply.utterance):
                        self.prepared.pop((session.id, agent.id), None)
                        raise ProviderError("unexpected_language", 1)
                    plan = Decision.model_validate(reply.model_dump(exclude={"utterance"}))
                    self.prepared[(session.id, agent.id)] = (epoch, plan, reply.utterance)
                else:
                    plan = Decision.model_validate_json(content)
                session.emit("local_response", agent.id, tokens=result.get("eval_count", 0),
                             seconds=round(result.get("total_duration", 0) / 1e9, 2))
                return plan
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError("local_unavailable" if isinstance(exc, httpx.HTTPError) else "invalid_response", 2) from None

    async def stream(self, agent, view, decision, session):
        if self.settings.ollama_fast_mode:
            cached = self.prepared.pop((session.id, agent.id), None)
            if not cached or cached[0] != session.epoch or cached[1] is not decision:
                raise ProviderError("stale_local_reply", 0.1)
            if not cached[2].strip():
                raise ProviderError("empty_response", 1)
            yield cached[2]
            return
        try:
            async with self.gate.call(session):
                async with self.client.stream("POST", self.endpoint(),
                                              json=self.payload(speech_messages(agent, view, decision), stream=True)) as response:
                    self.check(response)
                    received = False
                    finished = False
                    async for line in response.aiter_lines():
                        if not line.strip():
                            continue
                        item = json.loads(line)
                        if item.get("error"):
                            raise ProviderError("local_model_error", 2)
                        chunk = item.get("message", {}).get("content", "")
                        if chunk:
                            received = True
                            yield chunk
                        if item.get("done"):
                            finished = True
                            break
                    if not received or not finished:
                        raise ProviderError("incomplete_local_response", 2)
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
            raise ProviderError("local_stream_error", 2) from None

    async def close(self):
        self.prepared.clear()
        await super().close()


def make_provider(settings, gate):
    speech_settings = settings.model_copy(update={"ollama_fast_mode": False}) if settings.decision_provider == "jev" else settings
    speech = {"gemini": GeminiLLM, "compatible": CompatibleLLM, "ollama": OllamaLLM, "openrouter": OpenRouterLLM}[settings.llm_provider](speech_settings, gate)
    if settings.decision_provider == "jev":
        from .jev import HybridLLM, JevSelector
        meaning = None
        if settings.semantic_heat and settings.openrouter_api_key:
            from .meaning import MeaningReader
            meaning = MeaningReader(settings)
        return HybridLLM(speech, JevSelector(settings), meaning)
    return speech


# What the friends say in practice mode. They fit any topic and never repeat the previous line back: a line that
# quoted the one before it was quoted by the next, and the quotation marks piled up.
PRACTICE_LINES = {
    "ko": {
        "naru": {"user": ["오 그거 재밌겠다. 일부러 거꾸로 해 보면 어떤 장면이 나올까?",
                          "좋아, 그 방향으로 가 보자. 나는 아무도 예상 못 한 장소부터 떠올랐어."],
                 "talk": ["평소에 아무도 안 쳐다보는 물건을 주인공으로 세우면 분위기가 확 달라질걸.",
                          "전혀 상관없어 보이는 두 가지를 하나로 묶어 보자. 의외로 잘 붙을 때가 있어.",
                          "시간을 바꿔 보는 건 어때? 아침에 하던 걸 밤에 하면 완전히 다른 일이 되잖아.",
                          "규칙을 하나만 이상하게 바꿔 보자. 말하지 않고 하기 같은 걸로.",
                          "다들 당연하게 여기는 순서를 뒤집으면 거기서 새 아이디어가 나올 것 같아.",
                          "작게 숨겨 둔 비밀이 하나 있으면 사람들이 계속 찾아보게 될 거야."]},
        "sol": {"user": ["알겠어. 그럼 오늘 바로 해 볼 수 있는 제일 작은 것부터 정하자.",
                         "그 조건이면 준비물이 적은 쪽이 낫겠다. 종이랑 펜만으로 먼저 그려 보자."],
                "talk": ["먼저 세 명한테만 보여 주고 반응을 적어 보자. 고칠 점이 금방 보일 거야.",
                         "십 분 안에 끝나는 버전을 만들어 보자. 길면 시작을 못 해.",
                         "두 가지를 나란히 해 보고 손이 덜 가는 쪽을 남기면 돼.",
                         "순서를 종이에 네 칸으로 그려 보면 빠진 게 바로 보여.",
                         "필요한 걸 적어 보고 이미 있는 것부터 써 보자. 새로 사는 건 나중에.",
                         "한 번 해 보고 어디서 멈췄는지만 기록하자. 그게 다음에 고칠 곳이야."]},
        "mio": {"user": ["그 말 들으니까 좀 설렌다. 처음 보는 사람도 편하게 낄 수 있으면 좋겠어.",
                         "그거 겪는 사람 마음이 먼저 떠올라. 부담 없이 웃을 수 있는 쪽으로 가자."],
                "talk": ["끝나고 집에 갈 때 한 번 더 생각나면 성공이야. 주머니에 남은 사탕처럼.",
                         "혼자 온 사람이 어색하지 않게 말 걸어 주는 순간이 하나 있으면 좋겠어.",
                         "너무 완벽하면 오히려 다가가기 어렵더라. 조금 엉성한 게 더 다정해 보여.",
                         "기다리는 시간도 즐거우면 좋겠어. 비 오는 날 처마 밑처럼 말이야.",
                         "고맙다는 말을 자연스럽게 하게 되는 장치가 있으면 마음이 오래 남을 거야.",
                         "실패해도 웃고 넘어갈 수 있어야 다들 한 번 더 해 볼 용기가 나."]},
    },
    "en": {
        "naru": {"user": ["Ooh, that sounds fun. What would happen if we did it backwards on purpose?",
                          "Okay, let's go that way. The first thing I pictured was a place nobody expects."],
                 "talk": ["Let's make the star of it something people walk past every day.",
                          "Try tying two things together that have nothing in common. Sometimes they click.",
                          "What if we changed the time of day? A morning thing at night feels brand new.",
                          "Let's change one rule to something odd, like doing it without talking.",
                          "Flip the order everyone takes for granted and see what falls out.",
                          "One small hidden secret would keep people looking around."]},
        "sol": {"user": ["Got it. Let's pick the smallest piece we could try today.",
                         "Then I'd go with whatever needs the least stuff. Paper and a pen first."],
                "talk": ["Show it to three people first and write down what they do. The weak spot shows up fast.",
                         "Let's make a version that takes ten minutes. If it's long, nobody starts.",
                         "Try two versions side by side and keep the one that takes less work.",
                         "Draw the steps in four boxes. Whatever is missing will be obvious.",
                         "List what we need and start with what we already have. Buying comes later.",
                         "Run it once and only note where it got stuck. That's the part to fix."]},
        "mio": {"user": ["That makes me a little excited. I'd love for a newcomer to feel at ease in it.",
                         "I keep thinking about how it feels for the person there. Let's keep it light."],
                "talk": ["If they think of it again on the way home, it worked. Like a candy left in a pocket.",
                         "There should be one moment where someone who came alone gets a hello.",
                         "Too perfect is hard to walk up to. A bit clumsy feels kinder.",
                         "Waiting should be nice too, like standing under a roof while it rains.",
                         "Something that makes people say thanks without trying would stay with them.",
                         "If you can laugh off a mistake, you're brave enough to try again."]},
    },
}


PRACTICE_RECALL = {"ko": "아까 {topic} 얘기로 돌아가 보면,", "en": "Back to {topic} for a second."}


class MockLLM:
    """Deterministic content/state approximation, never a claim of real AI."""
    def __init__(self, settings):
        self.settings = settings

    @asynccontextmanager
    async def counted(self, session, kind):
        """The mock is free, but it passes the table's budget exactly like a real provider would."""
        if hasattr(session, "open_call"):
            record = session.open_call(kind, "mock", None)
            status = "ok"
            try:
                yield
            except BaseException:
                status = "cancelled"
                raise
            finally:
                session.close_call(record, status, None)
            return
        if self.settings.session_max_calls and session.calls >= self.settings.session_max_calls:
            raise BudgetExceeded()
        session.calls += 1
        session.call_counts[kind] = session.call_counts.get(kind, 0) + 1
        yield

    async def decide(self, agent, view, session):
        async with self.counted(session, "decision"):
            await asyncio.sleep(0)
        return self._decide(agent, view)

    def _decide(self, agent, view):
        messages = view["recent"]
        count = view["message_count"]
        latest = messages[-1] if messages else None
        token = f'{view["topic"]}:{latest["text"] if latest else ""}:{agent.id}:{view["reflection"]}'
        value = int(hashlib.sha256(token.encode()).hexdigest()[:6], 16) / 0xFFFFFF
        user = latest and latest["speaker"] == "user"
        desire = 0.53 + 0.44 * value
        if user:
            desire = min(1, desire + 0.17)
        if latest and latest["speaker"] == agent.id:
            desire *= 0.55
        kind = "recall" if count > 7 and value > 0.55 else "association"
        if user:
            kind = "reaction"
        language = "en" if view.get("language") == "en" else "ko"
        lines = PRACTICE_LINES[language][agent.id]["user" if user else "talk"]
        # Every friend walks through their own lines, so none repeats before the list runs out.
        thought = lines[count // (1 if user else 2) % len(lines)]
        if kind == "recall":
            topic = " ".join(bare(view["topic"]).split())
            thought = PRACTICE_RECALL[language].format(topic=topic if len(topic) <= 30 else topic[:30].rstrip() + "…") + " " + thought
        return Decision(desire=desire, relevance=0.8 if user else 0.5 + value / 2,
                        novelty=0.6 + value / 3, interrupt=bool(user and view["active_speaker"]),
                        thought=thought[:180], interest=agent.seed_interest,
                        memory=(latest["text"][:90] if latest else view["topic"][:90]), kind=kind)

    async def stream(self, agent, view, decision, session):
        async with self.counted(session, "speech"):
            text = decision.thought
            for index in range(0, len(text), 4):
                await asyncio.sleep(self.settings.mock_chunk_delay)
                yield text[index:index + 4]

    async def close(self):
        pass
