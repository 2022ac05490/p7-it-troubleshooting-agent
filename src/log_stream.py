"""In-memory log buffer and SSE broadcast hub for streaming application logs."""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime, timezone
import logging
import threading
from typing import Any


MAX_BUFFERED_LOGS = 200


class LogStreamHub:
    """Thread-safe in-memory ring buffer and async subscriber registry."""

    def __init__(self, maxlen: int = MAX_BUFFERED_LOGS) -> None:
        self._buffer: deque[dict[str, Any]] = deque(maxlen=maxlen)
        self._subscribers: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = set()
        self._lock = threading.Lock()
        self._next_id = 0

    def publish(self, record: logging.LogRecord) -> dict[str, Any]:
        """Store a log record in memory and push it to active SSE subscribers."""
        timestamp = datetime.fromtimestamp(record.created, tz=timezone.utc).astimezone().strftime("%H:%M:%S")
        entry = {
            "id": 0,
            "timestamp": timestamp,
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        with self._lock:
            self._next_id += 1
            entry["id"] = self._next_id
            self._buffer.append(entry)
            subscribers = list(self._subscribers)

        for loop, queue in subscribers:
            if not loop.is_closed():
                loop.call_soon_threadsafe(queue.put_nowait, entry)
        return entry

    def history(self) -> list[dict[str, Any]]:
        """Return a snapshot of buffered log entries."""
        with self._lock:
            return list(self._buffer)

    def subscribe(self, loop: asyncio.AbstractEventLoop) -> asyncio.Queue[dict[str, Any]]:
        """Register an async queue for live log entries."""
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        with self._lock:
            self._subscribers.add((loop, queue))
        return queue

    def unsubscribe(self, loop: asyncio.AbstractEventLoop, queue: asyncio.Queue[dict[str, Any]]) -> None:
        """Remove an async queue from active subscribers."""
        with self._lock:
            self._subscribers.discard((loop, queue))

    def clear(self) -> None:
        """Clear buffered log entries (useful in tests)."""
        with self._lock:
            self._buffer.clear()


class StreamLogHandler(logging.Handler):
    """Logging handler that forwards records into a LogStreamHub."""

    def __init__(self, hub: LogStreamHub) -> None:
        super().__init__()
        self._hub = hub

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._hub.publish(record)
        except Exception:
            self.handleError(record)


log_hub = LogStreamHub()
_handler_attached = False


def install_log_stream_handler(logger_name: str = "src", level: int = logging.INFO) -> StreamLogHandler | None:
    """Attach the in-memory stream handler once to the target logger."""
    global _handler_attached
    target_logger = logging.getLogger(logger_name)
    if target_logger.getEffectiveLevel() > level:
        target_logger.setLevel(level)
    if _handler_attached:
        return None
    handler = StreamLogHandler(log_hub)
    handler.setLevel(level)
    target_logger.addHandler(handler)
    _handler_attached = True
    return handler
