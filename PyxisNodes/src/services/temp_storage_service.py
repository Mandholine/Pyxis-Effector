"""Temporary files and user cache cleanup service."""

import os
import time
from typing import Any, Callable, Dict

from infrastructure.paths import get_user_data_dir


class TempStorageService:
    """Service managing temporary directory resolution and expired cache cleanup."""

    def __init__(self, user_data_dir_provider: Callable[[], str] = get_user_data_dir) -> None:
        """Initialize temporary storage service with a user data directory provider."""
        self._user_data_dir_provider = user_data_dir_provider

    def get_temp_dir(self) -> str:
        """Resolve and create the user-level temporary directory."""
        temp_dir = os.path.join(self._user_data_dir_provider(), "temp")
        os.makedirs(temp_dir, exist_ok=True)
        return temp_dir

    def cleanup_temp_files(
        self,
        max_age_hours: int = 72,
        force_all: bool = False,
    ) -> Dict[str, Any]:
        """Delete temporary files and cache fragments older than ``max_age_hours``."""
        try:
            pyxis_dir = self._user_data_dir_provider()
            if not os.path.exists(pyxis_dir):
                return {"cleaned_files": 0, "freed_bytes": 0}

            now = time.time()
            cutoff_sec = max_age_hours * 3600
            cleaned_files = 0
            freed_bytes = 0

            def _is_expired(filepath: str) -> bool:
                if force_all:
                    return True
                try:
                    mt = os.path.getmtime(filepath)
                    try:
                        at = os.path.getatime(filepath)
                    except Exception:
                        at = mt
                    return (now - max(mt, at)) > cutoff_sec
                except Exception:
                    return False

            def _sweep_flat_dir(target_dir: str, prefix_filter: tuple = ()) -> None:
                nonlocal cleaned_files, freed_bytes
                if not os.path.isdir(target_dir):
                    return
                for fname in os.listdir(target_dir):
                    if prefix_filter and not fname.startswith(prefix_filter):
                        continue
                    fpath = os.path.join(target_dir, fname)
                    if os.path.isfile(fpath):
                        try:
                            if _is_expired(fpath):
                                size = os.path.getsize(fpath)
                                os.remove(fpath)
                                cleaned_files += 1
                                freed_bytes += size
                        except Exception:
                            pass

            _sweep_flat_dir(os.path.join(pyxis_dir, "temp_cache"))

            temp_dir = os.path.join(pyxis_dir, "temp")
            if os.path.isdir(temp_dir):
                for root, _, files in os.walk(temp_dir):
                    for fname in files:
                        fpath = os.path.join(root, fname)
                        if os.path.isfile(fpath):
                            try:
                                if _is_expired(fpath):
                                    size = os.path.getsize(fpath)
                                    os.remove(fpath)
                                    cleaned_files += 1
                                    freed_bytes += size
                            except Exception:
                                pass

            _sweep_flat_dir(os.path.join(pyxis_dir, "fonts"))
            _sweep_flat_dir(
                os.path.join(pyxis_dir, "bg_media"),
                prefix_filter=("preview_bg_", "export_bg_", "preview_compat_"),
            )
            _sweep_flat_dir(os.path.join(pyxis_dir, "audios"))

            if cleaned_files > 0:
                print(
                    f"[Pyxis Auto-Cleanup] Purged (> {max_age_hours}h): {cleaned_files} files, "
                    f"{freed_bytes / (1024 * 1024):.2f} MB freed.",
                    flush=True,
                )

            return {"cleaned_files": cleaned_files, "freed_bytes": freed_bytes}
        except Exception as exc:
            print(f"[Pyxis Auto-Cleanup Error] {exc}", flush=True)
            return {"cleaned_files": 0, "freed_bytes": 0, "error": str(exc)}
