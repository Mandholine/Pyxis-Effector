# -*- coding: utf-8 -*-
"""Filesystem and scalar coercion utilities (Infrastructure layer)."""

from __future__ import annotations

import os
from typing import Any, Optional


def atomic_write(path: str, data: str) -> None:
    """Write text data atomically to disk with directory creation and fsync.

    Writes to a sibling ``<path>.tmp`` file, flushes and fsyncs the descriptor,
    and atomically replaces the target via ``os.replace``. Falls back to a
    direct write if replacement fails.
    """
    dir_name = os.path.dirname(path)
    if dir_name:
        os.makedirs(dir_name, exist_ok=True)
    tmp_path = path + ".tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as file_handle:
            file_handle.write(data)
            file_handle.flush()
            os.fsync(file_handle.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            with open(path, "w", encoding="utf-8") as file_handle:
                file_handle.write(data)
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass


def to_int_or_default(value: Any, default: Optional[int] = None) -> Optional[int]:
    """Safely convert an arbitrary scalar value to an integer with a fallback."""
    if value is None:
        return default
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    try:
        s = str(value).strip()
        if not s:
            return default
        return int(float(s))
    except Exception:
        return default
