"""Server-Sent Events (SSE) push adapter implementing services.interfaces.IEventSink."""

from __future__ import annotations

import json
import queue
import threading
from typing import Any, Iterator, List, Optional

from services.interfaces import IEventSink


class SSEEventSink(IEventSink):
    """Thread-safe pub/sub IEventSink broadcasting backend events over HTTP SSE."""

    def __init__(self, max_queue_size: int = 256) -> None:
        self._max_queue_size = max_queue_size
        self._lock = threading.Lock()
        self._subscribers: List[queue.Queue] = []

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=self._max_queue_size)
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    @property
    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)

    def emit(self, event_name: str, payload: Any = None) -> None:
        frame = f"event: {event_name}\ndata: {json.dumps(payload, default=str)}\n\n"
        with self._lock:
            targets = list(self._subscribers)
        for q in targets:
            try:
                q.put_nowait(frame)
            except queue.Full:
                try:
                    q.get_nowait()
                except queue.Empty:
                    pass
                try:
                    q.put_nowait(frame)
                except queue.Full:
                    pass

    def stream(self, heartbeat_seconds: float = 15.0) -> Iterator[str]:
        """Yield SSE frames for a connected client until disconnected."""
        q = self.subscribe()
        try:
            yield ": connected\n\n"
            while True:
                try:
                    yield q.get(timeout=heartbeat_seconds)
                except queue.Empty:
                    yield ": keep-alive\n\n"
        finally:
            self.unsubscribe(q)


class CompositeEventSink(IEventSink):
    """Forwards every emitted event to multiple IEventSink targets (e.g. SSE + PyWebView)."""

    def __init__(self, *sinks: Optional[IEventSink]) -> None:
        self._sinks: List[IEventSink] = [s for s in sinks if s is not None]

    def add_sink(self, sink: IEventSink) -> None:
        if sink not in self._sinks:
            self._sinks.append(sink)

    def emit(self, event_name: str, payload: Any = None) -> None:
        for sink in list(self._sinks):
            try:
                sink.emit(event_name, payload)
            except Exception:
                pass
