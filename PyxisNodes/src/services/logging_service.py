"""Runtime console log buffering and client diagnostic logging service."""

from collections import deque
from typing import Any, Deque, Dict, List


class _LogBufferStream:
    """Tee stream capturing standard output and error into an in-memory buffer.

    Maintains a rolling ring buffer of console output (up to 3,000 entries)
    to facilitate runtime diagnostics and integrated debug console inspection
    without blocking standard stdout and stderr forwarding.
    """

    _buffer: List[str] = []
    _max_buffer: int = 3000

    def __init__(self, original_stream: Any = None) -> None:
        """Initialize the logging stream wrapper.

        Args:
            original_stream: Underlying stream to receive mirrored writes.
        """
        self.original_stream = original_stream

    @classmethod
    def clear(cls) -> None:
        """Empty the accumulated in-memory log buffer."""
        cls._buffer.clear()

    @classmethod
    def get_logs(cls) -> List[str]:
        """Return a shallow copy of all log lines currently held in the ring buffer."""
        return list(cls._buffer)

    def write(self, s: str) -> None:
        """Append output to the internal ring buffer and forward to original_stream.

        Args:
            s: String snippet to record.
        """
        if s:
            _LogBufferStream._buffer.append(s)
            if len(_LogBufferStream._buffer) > _LogBufferStream._max_buffer:
                _LogBufferStream._buffer.pop(0)
            if self.original_stream:
                try:
                    self.original_stream.write(s)
                    self.original_stream.flush()
                except Exception:
                    pass

    def flush(self) -> None:
        """Flush the underlying stream if present."""
        if self.original_stream:
            try:
                self.original_stream.flush()
            except Exception:
                pass


class LoggingService:
    """Service managing console log retrieval, JS diagnostics, and player events."""

    def __init__(self, max_player_events: int = 500) -> None:
        """Initialize the logging service with a bounded player-event buffer.

        Args:
            max_player_events: Maximum number of recent player event strings retained.
        """
        self._player_events: Deque[str] = deque(maxlen=max(1, int(max_player_events)))

    def get_console_logs(self) -> Dict[str, Any]:
        """Return the accumulated in-memory log buffer for the debug console.

        Returns:
            Dictionary with ``success`` flag and ``logs`` list (or ``error``).
        """
        try:
            return {
                "success": True,
                "logs": _LogBufferStream.get_logs(),
            }
        except Exception as exc:
            return {"success": False, "error": str(exc), "logs": []}

    def clear_console_logs(self) -> Dict[str, Any]:
        """Clear the accumulated in-memory console log buffer.

        Returns:
            Dictionary with ``success`` flag (and ``error`` on failure).
        """
        try:
            _LogBufferStream.clear()
            return {"success": True}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def log_js_error(self, msg: Any) -> bool:
        """Log an error message originating from the frontend JavaScript context.

        Args:
            msg: Error message string or object.

        Returns:
            True once emitted to stdout.
        """
        print(f"[Pyxis JS ERROR] {msg}", flush=True)
        return True

    def log_js_info(self, msg: Any) -> bool:
        """Log an informational message originating from frontend JavaScript.

        Args:
            msg: Informational message string or object.

        Returns:
            True once emitted to stdout.
        """
        print(f"[Pyxis JS INFO] {msg}", flush=True)
        return True

    def log_player_event(self, msg: Any) -> bool:
        """Record a diagnostic message from the media player subsystem.

        Args:
            msg: Informational or diagnostic message from the preview player.

        Returns:
            True when recorded in the bounded in-memory buffer.
        """
        self._player_events.append(str(msg))
        return True

    def get_player_events(self) -> List[str]:
        """Return a shallow copy of recorded in-memory player diagnostic events."""
        return list(self._player_events)

    def clear_player_events(self) -> None:
        """Clear all recorded in-memory player diagnostic events."""
        self._player_events.clear()

    def get_recent_backend_logs(self, limit: int = 100) -> List[str]:
        """Return up to the last ``limit`` console log entries."""
        if limit <= 0:
            return []
        return _LogBufferStream.get_logs()[-limit:]
