"""Filesystem I/O helpers for the application services layer."""

import os


def atomic_write(path: str, data: str) -> None:
    """Write text data atomically to disk with explicit directory creation and sync.

    Writes initially to a sibling temporary file (``<path>.tmp``), flushes
    buffers, issues ``os.fsync``, and atomically replaces the target via
    ``os.replace``. Falls back to direct write if atomic replacement fails,
    cleaning up any leftover temporary file.

    Args:
        path: Target filesystem path.
        data: UTF-8 text content to write.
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
