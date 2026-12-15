"""Stream immediately after the reading gap; network time counts toward that gap."""
import asyncio
import time
from contextlib import aclosing

# How long friends wait between lines, per table. Measured on the live server the gap is almost the
# whole time between two lines (the next line is usually generated inside it), so every line costs one
# speech call and the gap sets the cost per minute. 2026-12-08: the old normal (a line every 3.4 s, faster
# than anyone reads) is now fast; normal waits about twice as long. The cap keeps a long line readable
# without stalling the table.
SPEED = {"slow": 2.8, "normal": 1.0, "fast": 0.3}
SPEED_CAP = {"slow": 25.0, "normal": 12.0, "fast": 4.0}


def turn_gap(settings, speed, previous_text, language="ko"):
    """Seconds to wait after a friend's line before the next friend may show theirs."""
    gap = settings.turn_pause_seconds
    if gap and settings.turn_reading_chars_per_second:
        # Reading speed is set in Korean characters; an English line reads about twice as fast per letter.
        chars = len(previous_text) / (2.2 if language == "en" else 1)
        gap = max(gap, min(12, chars / settings.turn_reading_chars_per_second))
    return min(SPEED_CAP[speed], gap * SPEED[speed]) if gap else 0


def breath(settings, speed):
    """The pause before the table keeps going when nobody asked to speak."""
    return max(.05, min(SPEED_CAP[speed], settings.brainstorm_pause_seconds * SPEED[speed]))


async def paced_stream(source, settings, agent_id, initial_delay=0, max_chars=None):
    queue = asyncio.Queue()
    cap = max(max_chars or 0, settings.max_speech_chars)

    async def produce():
        count = 0
        try:
            async with aclosing(source):
                async for chunk in source:
                    chunk = chunk[:cap - count]
                    if chunk:
                        count += len(chunk)
                        queue.put_nowait(chunk)
                    if count >= cap:
                        break
        except Exception as error:
            queue.put_nowait(error)
        finally:
            queue.put_nowait(None)

    ready_at = time.monotonic() + initial_delay
    producer = asyncio.create_task(produce(), name=f"speech-buffer:{agent_id}")
    try:
        while initial_delay and (remaining := ready_at - time.monotonic()) > 0:
            await asyncio.sleep(remaining)
        while True:
            item = await queue.get()
            if item is None:
                return
            if isinstance(item, Exception):
                raise item
            yield item
    finally:
        if not producer.done():
            producer.cancel()
        await asyncio.gather(producer, return_exceptions=True)
