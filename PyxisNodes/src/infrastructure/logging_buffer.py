# -*- coding: utf-8 -*-
"""In-memory tee stream capturing stdout/stderr for the integrated debug console."""

from __future__ import annotations

import sys
from typing import List, Optional, Tuple


class LogBufferStream:
    """Tee stream capturing standard output and error into a rolling ring buffer."""

    _buffer: List[str] = []
    _max_buffer: int = 3000

    def __init__(self, original_stream=None):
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
        """Append output to the internal ring buffer and forward to original_stream."""
        if s:
            LogBufferStream._buffer.append(s)
            if len(LogBufferStream._buffer) > LogBufferStream._max_buffer:
                LogBufferStream._buffer.pop(0)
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


def install_log_buffer() -> Tuple[object, object, LogBufferStream, LogBufferStream]:
    """Install tee streams on ``sys.stdout`` and ``sys.stderr`` if not already active."""
    orig_out = sys.stdout
    orig_err = sys.stderr
    if isinstance(orig_out, LogBufferStream) and isinstance(orig_err, LogBufferStream):
        return orig_out.original_stream, orig_err.original_stream, orig_out, orig_err
    out_stream = LogBufferStream(orig_out)
    err_stream = LogBufferStream(orig_err)
    sys.stdout = out_stream
    sys.stderr = err_stream
    return orig_out, orig_err, out_stream, err_stream
