# -*- coding: utf-8 -*-
"""Domain port protocols (dependency inversion boundaries).

Application services depend on these lightweight typing Protocols rather than
concrete OS, subprocess, or UI framework implementations.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple


class FileSystemPort(Protocol):
    """Port for atomic text/JSON persistence and temporary file cleanup."""

    def atomic_write(self, path: str, data: str) -> None: ...


class MediaTranscoderPort(Protocol):
    """Port for media binary discovery, probing, and FFmpeg transcoding."""

    def find_ffmpeg(self) -> Optional[str]: ...
    def detect_best_h264_encoder(self, ffmpeg_exe: str) -> Tuple[str, List[str]]: ...
    def get_h264_encode_args(self, ffmpeg_exe: str, profile: str = "preview") -> Tuple[str, List[str]]: ...
    def is_valid_mp4(self, path: str) -> bool: ...


class WindowHostPort(Protocol):
    """Port representing the desktop window host (e.g., PyWebView)."""

    def evaluate_js(self, script: str) -> Any: ...
    def create_file_dialog(self, dialog_type: Any, **kwargs: Any) -> Any: ...


class NodeHandler(Protocol):
    """Strategy contract for evaluating a single node type in GraphEngine."""

    def __call__(
        self,
        engine: Any,
        node_id: Any,
        node: Dict[str, Any],
        props: Dict[str, Any],
        context: Dict[str, Any],
        output_slot_index: int = 0,
    ) -> Any: ...


ProgressCallback = Callable[[float], None]
