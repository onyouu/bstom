"""What the friends' lines mean, as vectors, so the table's temperature hears the same idea in other words.

compass.freshness() counts new words: "비 오면 고백" and "빗속에서 마음을 전하자" share none, so it reads the second as
new. An embedding model puts lines that mean the same close together, and compass.newness() reads how close each new
line sits to what was already said. One small call per round, next to JEV's, for the lines that have no vector yet
(about 50 tokens a line). It never decides anything and never holds the table up: without an answer the temperature
is the word count alone.
"""
import asyncio
import math
import time
from array import array

import httpx

from .llm import BudgetExceeded, CallGate, ProviderError, report_usage

URL = "https://openrouter.ai/api/v1/embeddings"
MAX_CHARS = 600       # of one line; friends' lines are capped far below this
RETRY_AFTER = 60      # seconds without a call after a failure
RETRY_SLOW = 10       # after a slow answer: most take about a second, one in ten more than three (2026-12-29)


def unit(values):
    """A vector of length 1 as compact floats (4 KB for 1024 numbers), so a dot product is the cosine."""
    size = math.sqrt(sum(v * v for v in values))
    if not size or not math.isfinite(size):
        raise ValueError("empty vector")
    return array("f", (v / size for v in values))


def closeness(a, b):
    return sum(x * y for x, y in zip(a, b))


class MeaningReader:
    def __init__(self, settings, client=None):
        self.settings = settings
        limits = settings.model_copy(update={"api_max_concurrency": 2, "api_requests_per_minute": 0, "api_tokens_per_minute": 0})
        self.gate = CallGate(limits, scope="meaning")  # its own gate: a slow embedding never holds back JEV or speech
        self.client = client or httpx.AsyncClient(timeout=settings.meaning_timeout_seconds)
        self.retry_at = 0.0
        self.disabled = False

    async def read(self, session, texts):
        """One vector per text, in order, or None when there is no answer (the caller goes on without)."""
        if self.disabled or not texts or time.monotonic() < self.retry_at:
            return None
        texts = [text[:MAX_CHARS] for text in texts]
        model = self.settings.meaning_model
        try:
            async with self.gate.call(session, sum(len(t.encode("utf-8")) for t in texts) // 2, kind="meaning", model=model) as reservation:
                async with asyncio.timeout(self.settings.meaning_timeout_seconds):
                    response = await self.client.post(URL, json={"model": model, "input": texts}, headers={
                        "Authorization": f"Bearer {self.settings.openrouter_api_key}", "X-Title": "Bstom"})
                if response.status_code in (401, 403, 404, 422):
                    self.disabled = True  # the model or key does not do this; asking again will not help
                if response.is_error:
                    raise ProviderError(f"http_{response.status_code}", RETRY_AFTER)
                result = response.json()
                report_usage(session, None, "meaning", result.get("usage"), reservation)
                rows = sorted(result["data"], key=lambda row: row["index"])
                if [row["index"] for row in rows] != list(range(len(texts))):
                    raise ValueError("wrong number of vectors")
                return [unit(row["embedding"]) for row in rows]
        except BudgetExceeded:
            return None
        except (TimeoutError, httpx.TimeoutException):
            self.retry_at = time.monotonic() + RETRY_SLOW
            return None
        except (ProviderError, httpx.HTTPError, ValueError, KeyError, TypeError):
            self.retry_at = time.monotonic() + RETRY_AFTER
            return None

    async def close(self):
        await self.client.aclose()
