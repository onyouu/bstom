"""Stream immediately after the reading gap; network time counts toward that gap."""
import asyncio
import time
from contextlib import aclosing

# How long friends wait between lines, per table. Measured on the live server the gap is almost the
# whole time between two lines (the next line is usually generated inside it), so the multipliers are
# wide on purpose: about 9 s / 3 s / under 2 s between short lines. The cap keeps a long line readable
# without stalling the table.
SPEED = {"slow": 2.8, "normal": 1.0, "fast": 0.1}
SPEED_CAP = {"slow": 20.0, "normal": 12.0, "fast": 1.5}


def turn_gap(settings, speed, previous_text):
    """Seconds to wait after a friend's line before the next friend may show theirs."""
    gap = settings.turn_pause_seconds
    if gap and settings.turn_reading_chars_per_second:
        gap = max(gap, min(12, len(previous_text) / settings.turn_reading_chars_per_second))
    return min(SPEED_CAP[speed], gap * SPEED[speed]) if gap else 0


def breath(settings, speed):
    """The pause before the table keeps going when nobody asked to speak."""
    return max(.05, min(SPEED_CAP[speed], settings.brainstorm_pause_seconds * SPEED[speed]))


async def paced_stream(source, settings, agent_id, initial_delay=0):
    queue = asyncio.Queue()

    async def produce():
        count = 0
        try:
            async with aclosing(source):
                async for chunk in source:
                    chunk = chunk[:settings.max_speech_chars - count]
                    if chunk:
                        count += len(chunk)
                        queue.put_nowait(chunk)
                    if count >= settings.max_speech_chars:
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
