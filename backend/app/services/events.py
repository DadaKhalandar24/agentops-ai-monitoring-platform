"""Process-local SSE fanout; replace with Redis pub/sub for multi-worker deployments."""
import asyncio
import json
from collections import defaultdict
from typing import Any


class EventHub:
    def __init__(self) -> None:
        self._subscribers: dict[str, set[tuple[asyncio.Queue[str], asyncio.AbstractEventLoop]]] = defaultdict(set)

    @staticmethod
    def _put(queue: asyncio.Queue[str], payload: str) -> None:
        if queue.full():
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        queue.put_nowait(payload)

    def publish(self, tenant_id: str, event: dict[str, Any]) -> None:
        payload = json.dumps(event, separators=(",", ":"), default=str)
        for queue, loop in tuple(self._subscribers[tenant_id]):
            if not loop.is_closed():
                loop.call_soon_threadsafe(self._put, queue, payload)

    async def subscribe(self, tenant_id: str):
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=100)
        subscriber = (queue, asyncio.get_running_loop())
        self._subscribers[tenant_id].add(subscriber)
        try:
            while True:
                try:
                    yield await asyncio.wait_for(queue.get(), timeout=15)
                except TimeoutError:
                    yield ""
        finally:
            self._subscribers[tenant_id].discard(subscriber)


event_hub = EventHub()
