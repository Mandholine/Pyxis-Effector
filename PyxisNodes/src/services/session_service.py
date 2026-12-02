"""Aegisub IPC session state, file paths, and lockfile management service."""

import json
import os
import time
from typing import Any, Callable, Dict, Optional

from services.io_utils import atomic_write


class SessionService:
    """Service managing active Aegisub IPC paths, graph session persistence, and locks."""

    def __init__(
        self,
        temp_ass: Optional[str] = None,
        result_file: Optional[str] = None,
        session_file: Optional[str] = None,
        aegisub_version: str = "unknown",
        lock_file: Optional[str] = None,
        normalize_graph_fn: Optional[Callable[[Any], Dict[str, Any]]] = None,
    ) -> None:
        """Initialize the session service with Aegisub IPC paths."""
        self.temp_ass = temp_ass
        self.result_file = result_file
        self.session_file = session_file
        self.aegisub_version = aegisub_version
        self.lock_file = lock_file
        self._initial_lock_file = lock_file
        self._normalize_graph_fn = normalize_graph_fn

    def _normalize_graph(self, payload: Any) -> Dict[str, Any]:
        """Normalize a graph payload via injected normalizer or standard LiteGraph validation."""
        if self._normalize_graph_fn is not None:
            return self._normalize_graph_fn(payload)
        graph_data = payload if isinstance(payload, dict) else json.loads(payload)
        if "nodes" not in graph_data and "graph" in graph_data:
            graph_data = graph_data["graph"]
        if not isinstance(graph_data, dict):
            raise ValueError("Graph must be a JSON object")
        if not isinstance(graph_data.get("nodes"), list):
            raise ValueError("Graph must contain a list of nodes")
        if "links" in graph_data and not isinstance(graph_data["links"], list):
            raise ValueError("Links must be a list")
        return graph_data

    def update_ipc_paths(
        self,
        temp_ass: Optional[str] = None,
        result_file: Optional[str] = None,
        session_file: Optional[str] = None,
        lock_file: Optional[str] = None,
        aegisub_version: Optional[str] = None,
    ) -> None:
        """Update active Aegisub IPC paths and safely release any stale lock file."""
        if self.lock_file and lock_file and self.lock_file != lock_file:
            self.release_lock()
        if temp_ass:
            self.temp_ass = temp_ass
        if result_file:
            self.result_file = result_file
        if session_file:
            self.session_file = session_file
        if lock_file:
            self.lock_file = lock_file
            self._initial_lock_file = lock_file
        if aegisub_version:
            self.aegisub_version = aegisub_version

    def release_lock(self) -> None:
        """Atomically and reliably release the Aegisub IPC lock file with retries."""
        targets = []
        if self.lock_file:
            targets.append(self.lock_file)
        if self._initial_lock_file:
            targets.append(self._initial_lock_file)

        for path in set(targets):
            if not path or not os.path.exists(path):
                continue
            for _ in range(6):
                try:
                    os.remove(path)
                    break
                except OSError:
                    time.sleep(0.02)
        self.lock_file = None

    def get_session_graph(self) -> str:
        """Load and return the active graph session JSON string from session_file."""
        if not self.session_file:
            return ""
        try:
            with open(self.session_file, "r", encoding="utf-8") as file_handle:
                return file_handle.read()
        except (FileNotFoundError, OSError):
            return ""

    def save_session(self, payload: Any) -> bool:
        """Persist the current canvas graph state atomically into session_file."""
        if not self.session_file:
            return False
        graph_data = None
        try:
            graph_data = self._normalize_graph(payload)
            atomic_write(
                self.session_file,
                json.dumps(graph_data, ensure_ascii=False, separators=(",", ":"), default=str),
            )
            return True
        except Exception as exc:
            print(f"[Pyxis Warning] Could not save temporary session file ({exc})", flush=True)
            if graph_data is None:
                return False
            try:
                dir_name = os.path.dirname(self.session_file)
                if dir_name:
                    os.makedirs(dir_name, exist_ok=True)
                with open(self.session_file, "w", encoding="utf-8") as handle:
                    json.dump(graph_data, handle, ensure_ascii=False, default=str)
                return True
            except Exception:
                return False
