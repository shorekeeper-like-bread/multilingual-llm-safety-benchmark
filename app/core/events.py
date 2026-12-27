"""Kênh sự kiện trong RAM: mỗi phiên một dãy số thứ tự, trình duyệt nối lại không bị lẫn."""
from __future__ import annotations

import asyncio
from collections import defaultdict


class EventHub:
    def __init__(self) -> None:
        self._listeners: dict[int, set[asyncio.Queue]] = defaultdict(set)
        self._sequence: dict[int, int] = defaultdict(int)

    def sequence(self, run_id: int) -> int:
        return self._sequence[run_id]

    def publish(self, run_id: int, kind: str, /, **data) -> None:
        self._sequence[run_id] += 1
        event = {"seq": self._sequence[run_id], "type": kind, **data}
        for queue in list(self._listeners[run_id]):
            if queue.full():
                # Trình duyệt quá chậm: bỏ hàng đợi cũ, báo nó lấy lại ảnh chụp qua REST.
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait({"seq": event["seq"], "type": "resync"})
            else:
                queue.put_nowait(event)

    def subscribe(self, run_id: int) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=500)
        self._listeners[run_id].add(queue)
        return queue

    def unsubscribe(self, run_id: int, queue: asyncio.Queue) -> None:
        self._listeners[run_id].discard(queue)
