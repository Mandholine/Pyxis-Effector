# -*- coding: utf-8 -*-
"""Infrastructure layer for Pyxis Effector.

Isolates OS-specific integrations, filesystem I/O, console log buffering,
FFmpeg binary/encoder probing, and process lifecycle management.
"""

from infrastructure.filesystem import atomic_write, to_int_or_default
from infrastructure.logging_buffer import LogBufferStream, install_log_buffer
from infrastructure.window_lifecycle import (
    apply_pyxis_window_icon,
    cleanup_at_exit,
    setup_windows_job_object,
)

__all__ = [
    "LogBufferStream",
    "apply_pyxis_window_icon",
    "atomic_write",
    "cleanup_at_exit",
    "install_log_buffer",
    "setup_windows_job_object",
    "to_int_or_default",
]
