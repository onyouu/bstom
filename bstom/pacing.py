"""Stream immediately after the reading gap; network time counts toward that gap."""
import asyncio
import time
from contextlib import aclosing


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
