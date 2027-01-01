# Pyxis Effector - Plugin for Aegisub
# Copyright (C) 2026 @mandholine, @effector2, @pholguinc
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation version 3.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.
# For any question you can visit: https://discord.gg/fsxRESeQZN

"""
Module: source_metadata.py
Architectural Role: Immutable Single Source of Truth (SSOT) for project, video, and audio source metadata.

Separates canonical video/script truth (immutable across graph execution, sub-loops, FBF iterations,
and multiprocessing workers) from mutable per-step local frame overrides (`frame_dur`, `fd`, `anim_step_ms`).

Layer: Domain (Layer 1 — Pure Python, stdlib only).
"""

from dataclasses import dataclass, replace
from typing import Any, Dict, Mapping, Optional, Tuple


DEFAULT_RES_X: int = 1280
DEFAULT_RES_Y: int = 720
DEFAULT_FPS: float = 23.976
DEFAULT_FRAME_DUR_MS: float = 41.708
DEFAULT_VIDEO_X_CORRECT_FACTOR: float = 1.0
DEFAULT_PAR: float = 1.0
DEFAULT_YCBCR_MATRIX: str = "None"
DEFAULT_ASPECT_RATIO: float = float(DEFAULT_RES_X) / float(DEFAULT_RES_Y)

VALID_SOURCE_KINDS: Tuple[str, ...] = ("aegisub", "generation", "preview", "preview_base", "unknown")


def _safe_float(value: Any, default: float) -> float:
    if value is None or isinstance(value, bool):
        return default
    try:
        parsed = float(value)
        if parsed != parsed or parsed in (float("inf"), float("-inf")):
            return default
        return parsed
    except (TypeError, ValueError):
        return default


def _safe_positive_float(value: Any, default: float) -> float:
    parsed = _safe_float(value, default)
    return parsed if parsed > 0.0 else default


def _safe_int(value: Any, default: int) -> int:
    if value is None or isinstance(value, bool):
        return default
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return default


def _safe_even_res(value: Any, default: int) -> int:
    parsed = _safe_int(value, default)
    if parsed <= 0:
        parsed = default
    return max(2, parsed - (parsed % 2))


def _is_dummy_media_str(path_val: str) -> bool:
    if not path_val:
        return False
    low = path_val.strip().lower()
    return (
        low.startswith("?dummy")
        or low.startswith("dummy-audio")
        or low.startswith("dummy")
        or "silence?" in low
        or "dummy" in low
    )


def _freeze_dummy_info(raw_dummy: Any) -> Tuple[Tuple[str, Any], ...]:
    if not raw_dummy:
        return ()
    if isinstance(raw_dummy, Mapping):
        return tuple((str(k), v) for k, v in sorted(raw_dummy.items(), key=lambda item: str(item[0])))
    if isinstance(raw_dummy, (tuple, list)):
        items = []
        for entry in raw_dummy:
            if isinstance(entry, (tuple, list)) and len(entry) == 2:
                items.append((str(entry[0]), entry[1]))
        return tuple(sorted(items, key=lambda item: item[0]))
    return ()


@dataclass(frozen=True)
class SourceMetadata:
    """Immutable snapshot of canonical video, audio, and ASS script metadata.

    Instances are safe to share across threads, sub-loops, and multiprocessing workers.
    Use `with_override(...)` to derive a modified copy without mutating cached instances.
    """

    source_kind: str = "unknown"
    res_x: int = DEFAULT_RES_X
    res_y: int = DEFAULT_RES_Y
    storage_x: int = DEFAULT_RES_X
    storage_y: int = DEFAULT_RES_Y
    par: float = DEFAULT_PAR
    aspect_ratio: float = DEFAULT_ASPECT_RATIO
    frame_dur_ms: float = DEFAULT_FRAME_DUR_MS
    fps: float = DEFAULT_FPS
    video_x_correct_factor: float = DEFAULT_VIDEO_X_CORRECT_FACTOR
    video_ar: float = 0.0
    video_pos: int = 0
    scaled_border_and_shadow: bool = True
    ycbcr_matrix: str = DEFAULT_YCBCR_MATRIX
    audio_file: str = ""
    video_file: str = ""
    real_audio_file: str = ""
    real_video_file: str = ""
    script_file: str = ""
    is_dummy_video: bool = False
    is_dummy_audio: bool = False
    dummy_info: Tuple[Tuple[str, Any], ...] = ()

    def __post_init__(self) -> None:
        kind = str(self.source_kind or "unknown").strip().lower()
        res_x = _safe_even_res(self.res_x, DEFAULT_RES_X)
        res_y = _safe_even_res(self.res_y, DEFAULT_RES_Y)
        storage_x = _safe_int(self.storage_x, res_x)
        if storage_x <= 0:
            storage_x = res_x
        storage_y = _safe_int(self.storage_y, res_y)
        if storage_y <= 0:
            storage_y = res_y
        par = _safe_positive_float(self.par, DEFAULT_PAR)
        default_ar = float(res_x) / float(res_y) if res_y > 0 else DEFAULT_ASPECT_RATIO
        aspect_ratio = _safe_positive_float(self.aspect_ratio, default_ar)
        frame_dur_ms = _safe_positive_float(self.frame_dur_ms, DEFAULT_FRAME_DUR_MS)
        fps = _safe_positive_float(self.fps, 1000.0 / frame_dur_ms if frame_dur_ms > 0.0 else DEFAULT_FPS)
        video_x_correct_factor = _safe_positive_float(self.video_x_correct_factor, DEFAULT_VIDEO_X_CORRECT_FACTOR)
        video_ar = max(0.0, _safe_float(self.video_ar, 0.0))
        video_pos = max(0, _safe_int(self.video_pos, 0))
        ycbcr = str(self.ycbcr_matrix or DEFAULT_YCBCR_MATRIX).strip() or DEFAULT_YCBCR_MATRIX

        object.__setattr__(self, "source_kind", kind or "unknown")
        object.__setattr__(self, "res_x", res_x)
        object.__setattr__(self, "res_y", res_y)
        object.__setattr__(self, "storage_x", storage_x)
        object.__setattr__(self, "storage_y", storage_y)
        object.__setattr__(self, "par", par)
        object.__setattr__(self, "aspect_ratio", aspect_ratio)
        object.__setattr__(self, "frame_dur_ms", frame_dur_ms)
        object.__setattr__(self, "fps", fps)
        object.__setattr__(self, "video_x_correct_factor", video_x_correct_factor)
        object.__setattr__(self, "video_ar", video_ar)
        object.__setattr__(self, "video_pos", video_pos)
        object.__setattr__(self, "scaled_border_and_shadow", bool(self.scaled_border_and_shadow))
        object.__setattr__(self, "ycbcr_matrix", ycbcr)
        object.__setattr__(self, "audio_file", str(self.audio_file or "").strip())
        object.__setattr__(self, "video_file", str(self.video_file or "").strip())
        object.__setattr__(self, "real_audio_file", str(self.real_audio_file or "").strip())
        object.__setattr__(self, "real_video_file", str(self.real_video_file or "").strip())
        object.__setattr__(self, "script_file", str(self.script_file or "").strip())
        object.__setattr__(self, "is_dummy_video", bool(self.is_dummy_video))
        object.__setattr__(self, "is_dummy_audio", bool(self.is_dummy_audio))
        object.__setattr__(self, "dummy_info", _freeze_dummy_info(self.dummy_info))

    @property
    def width(self) -> int:
        """Read-only alias for script horizontal resolution (`res_x`)."""
        return self.res_x

    @property
    def height(self) -> int:
        """Read-only alias for script vertical resolution (`res_y`)."""
        return self.res_y

    @property
    def frame_dur(self) -> float:
        """Read-only alias for canonical video frame duration in ms (`frame_dur_ms`)."""
        return self.frame_dur_ms

    @property
    def fd(self) -> float:
        """Read-only alias for canonical video frame duration in ms (`frame_dur_ms`)."""
        return self.frame_dur_ms

    def to_meta_dict(self) -> Dict[str, Any]:
        """Return the public read-only `meta.*` attribute dictionary for expressions and Lua."""
        return {
            "source_kind": self.source_kind,
            "res_x": self.res_x,
            "res_y": self.res_y,
            "width": self.res_x,
            "height": self.res_y,
            "storage_x": self.storage_x,
            "storage_y": self.storage_y,
            "par": self.par,
            "aspect_ratio": self.aspect_ratio,
            "fps": self.fps,
            "frame_dur": self.frame_dur_ms,
            "frame_dur_ms": self.frame_dur_ms,
            "fd": self.frame_dur_ms,
            "video_x_correct_factor": self.video_x_correct_factor,
            "video_ar": self.video_ar,
            "video_pos": self.video_pos,
            "scaled_border_and_shadow": self.scaled_border_and_shadow,
            "ycbcr_matrix": self.ycbcr_matrix,
            "is_dummy_video": self.is_dummy_video,
            "is_dummy_audio": self.is_dummy_audio,
        }

    def dummy_info_dict(self) -> Dict[str, Any]:
        """Return a mutable dictionary copy of the frozen dummy video parameters."""
        return dict(self.dummy_info)

    def with_override(self, **changes: Any) -> "SourceMetadata":
        """Return a new SourceMetadata instance with the specified fields replaced."""
        if "dummy_info" in changes:
            changes["dummy_info"] = _freeze_dummy_info(changes["dummy_info"])
        return replace(self, **changes)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize metadata to a flat dictionary compatible with service/API payloads."""
        return {
            "source_kind": self.source_kind,
            "res_x": self.res_x,
            "res_y": self.res_y,
            "storage_x": self.storage_x,
            "storage_y": self.storage_y,
            "par": self.par,
            "aspect_ratio": self.aspect_ratio,
            "frame_dur": self.frame_dur_ms,
            "frame_dur_ms": self.frame_dur_ms,
            "fps": self.fps,
            "video_x_correct_factor": self.video_x_correct_factor,
            "video_ar": self.video_ar,
            "video_pos": self.video_pos,
            "scaled_border_and_shadow": self.scaled_border_and_shadow,
            "ycbcr_matrix": self.ycbcr_matrix,
            "audio_file": self.audio_file,
            "video_file": self.video_file,
            "real_audio_file": self.real_audio_file,
            "real_video_file": self.real_video_file,
            "script_file": self.script_file,
            "is_dummy_video": self.is_dummy_video,
            "is_dummy_audio": self.is_dummy_audio,
            "dummy_info": self.dummy_info_dict(),
        }

    @classmethod
    def from_parsed_ass(
        cls,
        parsed_ass: Any,
        source_kind: str = "generation",
        real_video_file: str = "",
        real_audio_file: str = "",
        media_meta: Optional[Mapping[str, Any]] = None,
    ) -> "SourceMetadata":
        """Build a SourceMetadata instance from an ASSParseResult and optional FFprobe metadata."""
        if parsed_ass is None:
            return cls(source_kind=source_kind)

        res_x = _safe_even_res(getattr(parsed_ass, "res_x", DEFAULT_RES_X), DEFAULT_RES_X)
        res_y = _safe_even_res(getattr(parsed_ass, "res_y", DEFAULT_RES_Y), DEFAULT_RES_Y)
        frame_dur_ms = _safe_positive_float(getattr(parsed_ass, "frame_dur", DEFAULT_FRAME_DUR_MS), DEFAULT_FRAME_DUR_MS)

        raw_dummy = getattr(parsed_ass, "dummy_info", None) or {}
        dummy_dict = dict(raw_dummy) if isinstance(raw_dummy, Mapping) else {}
        dummy_fps = _safe_float(dummy_dict.get("fps"), 0.0)
        fps = dummy_fps if dummy_fps > 0.0 else (1000.0 / frame_dur_ms if frame_dur_ms > 0.0 else DEFAULT_FPS)

        audio_file = str(getattr(parsed_ass, "audio_file", "") or "").strip()
        video_file = str(getattr(parsed_ass, "video_file", "") or "").strip()
        script_file = str(getattr(parsed_ass, "script_file", "") or "").strip()
        is_dummy_video = bool(getattr(parsed_ass, "is_dummy_video", False))
        is_dummy_audio = bool(getattr(parsed_ass, "is_dummy_audio", False))

        meta = media_meta if isinstance(media_meta, Mapping) else {}
        storage_x = _safe_int(meta.get("storage_x") or meta.get("res_x") or res_x, res_x)
        storage_y = _safe_int(meta.get("storage_y") or meta.get("res_y") or res_y, res_y)
        par = _safe_positive_float(meta.get("par"), DEFAULT_PAR)

        default_ar = float(res_x) / float(res_y) if res_y > 0 else DEFAULT_ASPECT_RATIO
        aspect_ratio = default_ar
        probed_dar = _safe_float(meta.get("display_aspect_ratio"), 0.0)
        if probed_dar > 0.0 and (
            (real_video_file and meta.get("video_codec") not in (None, "NO VIDEO", "DUMMY"))
            or is_dummy_video
        ):
            aspect_ratio = probed_dar

        return cls(
            source_kind=source_kind,
            res_x=res_x,
            res_y=res_y,
            storage_x=storage_x,
            storage_y=storage_y,
            par=par,
            aspect_ratio=aspect_ratio,
            frame_dur_ms=frame_dur_ms,
            fps=fps,
            video_x_correct_factor=_safe_positive_float(
                getattr(parsed_ass, "video_x_correct_factor", DEFAULT_VIDEO_X_CORRECT_FACTOR),
                DEFAULT_VIDEO_X_CORRECT_FACTOR,
            ),
            video_ar=_safe_float(getattr(parsed_ass, "video_ar", 0.0), 0.0),
            video_pos=_safe_int(getattr(parsed_ass, "video_pos", 0), 0),
            scaled_border_and_shadow=bool(getattr(parsed_ass, "scaled_border_and_shadow", True)),
            ycbcr_matrix=str(getattr(parsed_ass, "ycbcr_matrix", DEFAULT_YCBCR_MATRIX) or DEFAULT_YCBCR_MATRIX),
            audio_file=audio_file,
            video_file=video_file,
            real_audio_file=str(real_audio_file or "").strip(),
            real_video_file=str(real_video_file or "").strip(),
            script_file=script_file,
            is_dummy_video=is_dummy_video,
            is_dummy_audio=is_dummy_audio,
            dummy_info=_freeze_dummy_info(dummy_dict),
        )

    @classmethod
    def from_dict(cls, data: Optional[Mapping[str, Any]], source_kind: Optional[str] = None) -> "SourceMetadata":
        """Build a SourceMetadata instance from a flat info dictionary or serialized payload."""
        if not isinstance(data, Mapping):
            return cls(source_kind=source_kind or "unknown")

        existing = data.get("source_metadata")
        if isinstance(existing, cls):
            if source_kind and source_kind != existing.source_kind:
                return existing.with_override(source_kind=source_kind)
            return existing

        resolved_kind = source_kind or str(data.get("source_kind") or data.get("source") or "unknown")
        res_x = _safe_even_res(data.get("res_x", data.get("rx", DEFAULT_RES_X)), DEFAULT_RES_X)
        res_y = _safe_even_res(data.get("res_y", data.get("ry", DEFAULT_RES_Y)), DEFAULT_RES_Y)

        raw_fd = data.get("frame_dur_ms", data.get("frame_dur", data.get("fd")))
        raw_fps = data.get("fps")
        fd_val = _safe_float(raw_fd, 0.0)
        fps_val = _safe_float(raw_fps, 0.0)

        if fd_val <= 0.0 and fps_val > 0.0:
            fd_val = 1000.0 / fps_val
        if fd_val <= 0.0:
            fd_val = DEFAULT_FRAME_DUR_MS
        if fps_val <= 0.0:
            fps_val = 1000.0 / fd_val if fd_val > 0.0 else DEFAULT_FPS

        meta = data.get("media_meta") if isinstance(data.get("media_meta"), Mapping) else {}
        storage_x = _safe_int(data.get("storage_x") or meta.get("storage_x") or meta.get("res_x") or res_x, res_x)
        storage_y = _safe_int(data.get("storage_y") or meta.get("storage_y") or meta.get("res_y") or res_y, res_y)
        par = _safe_positive_float(data.get("par", meta.get("par", DEFAULT_PAR)), DEFAULT_PAR)
        default_ar = float(res_x) / float(res_y) if res_y > 0 else DEFAULT_ASPECT_RATIO
        aspect_ratio = _safe_positive_float(
            data.get("aspect_ratio", meta.get("display_aspect_ratio", default_ar)),
            default_ar,
        )

        audio_file = str(data.get("audio_file") or "").strip()
        video_file = str(data.get("video_file") or "").strip()
        real_audio_file = str(data.get("real_audio_file") or "").strip()
        real_video_file = str(data.get("real_video_file") or "").strip()
        if not real_audio_file and not real_video_file and data.get("default_audio_source"):
            raw_def_audio = str(data.get("default_audio_source") or "").strip()
            if raw_def_audio and not _is_dummy_media_str(raw_def_audio):
                if not audio_file:
                    audio_file = raw_def_audio

        is_dummy_video = bool(data.get("is_dummy_video", False)) or _is_dummy_media_str(video_file)
        is_dummy_audio = bool(data.get("is_dummy_audio", False)) or _is_dummy_media_str(audio_file)

        return cls(
            source_kind=resolved_kind,
            res_x=res_x,
            res_y=res_y,
            storage_x=storage_x,
            storage_y=storage_y,
            par=par,
            aspect_ratio=aspect_ratio,
            frame_dur_ms=fd_val,
            fps=fps_val,
            video_x_correct_factor=_safe_positive_float(
                data.get("video_x_correct_factor", DEFAULT_VIDEO_X_CORRECT_FACTOR),
                DEFAULT_VIDEO_X_CORRECT_FACTOR,
            ),
            video_ar=_safe_float(data.get("video_ar", 0.0), 0.0),
            video_pos=_safe_int(data.get("video_pos", 0), 0),
            scaled_border_and_shadow=bool(data.get("scaled_border_and_shadow", True)),
            ycbcr_matrix=str(data.get("ycbcr_matrix", DEFAULT_YCBCR_MATRIX) or DEFAULT_YCBCR_MATRIX),
            audio_file=audio_file,
            video_file=video_file,
            real_audio_file=real_audio_file,
            real_video_file=real_video_file,
            script_file=str(data.get("script_file") or "").strip(),
            is_dummy_video=is_dummy_video,
            is_dummy_audio=is_dummy_audio,
            dummy_info=_freeze_dummy_info(data.get("dummy_info")),
        )


def get_source_metadata(context: Any) -> SourceMetadata:
    """Return the immutable SourceMetadata from context, or synthesize a safe fallback."""
    if isinstance(context, Mapping):
        src = context.get("source")
        if isinstance(src, SourceMetadata):
            return src
        proc = context.get("processor")
        res_x = getattr(proc, "res_x", None) if proc is not None else None
        res_y = getattr(proc, "res_y", None) if proc is not None else None
        proc_fd = getattr(proc, "frame_dur", None) if proc is not None else None
        proc_vfactor = getattr(proc, "video_x_correct_factor", None) if proc is not None else None

        fallback_fd = proc_fd if (proc_fd is not None and _safe_float(proc_fd, 0.0) > 0.0) else context.get(
            "frame_dur", context.get("fd", DEFAULT_FRAME_DUR_MS)
        )
        fallback_vfactor = context.get(
            "video_x_correct_factor",
            proc_vfactor if proc_vfactor is not None else DEFAULT_VIDEO_X_CORRECT_FACTOR,
        )
        return SourceMetadata.from_dict(
            {
                "res_x": res_x if res_x is not None else context.get("res_x", DEFAULT_RES_X),
                "res_y": res_y if res_y is not None else context.get("res_y", DEFAULT_RES_Y),
                "frame_dur": fallback_fd,
                "fps": context.get("fps"),
                "video_x_correct_factor": fallback_vfactor,
                "audio_file": context.get("audio_file", ""),
                "video_file": context.get("video_file", ""),
                "real_audio_file": context.get("real_audio_file", ""),
                "real_video_file": context.get("real_video_file", ""),
                "default_audio_source": context.get("default_audio_source", ""),
            },
            source_kind="unknown",
        )
    return SourceMetadata()


def get_frame_dur_ms(context: Any) -> float:
    """Return canonical video frame duration in ms, immune to local FBF/Animation overrides."""
    if isinstance(context, Mapping):
        src = context.get("source")
        if isinstance(src, SourceMetadata):
            return src.frame_dur_ms
    return get_source_metadata(context).frame_dur_ms


def get_active_step_dur_ms(context: Any) -> float:
    """Return the active local step duration in ms if overridden in context, else video frame_dur_ms."""
    if isinstance(context, Mapping):
        for key in ("frame_dur", "fd"):
            val = context.get(key)
            if val is not None:
                parsed = _safe_float(val, 0.0)
                if parsed > 0.0:
                    return parsed
    return get_frame_dur_ms(context)


def get_fps(context: Any) -> float:
    """Return canonical video framerate (fps) from SourceMetadata."""
    return get_source_metadata(context).fps


def get_resolution(context: Any) -> Tuple[int, int]:
    """Return canonical script resolution tuple `(res_x, res_y)`."""
    meta = get_source_metadata(context)
    return (meta.res_x, meta.res_y)


def get_storage_resolution(context: Any) -> Tuple[int, int]:
    """Return encoded video storage resolution tuple `(storage_x, storage_y)`."""
    meta = get_source_metadata(context)
    return (meta.storage_x, meta.storage_y)


def get_video_x_correct_factor(context: Any) -> float:
    """Return canonical horizontal anamorphic correction factor."""
    return get_source_metadata(context).video_x_correct_factor


def get_default_audio_source(context: Any) -> str:
    """Resolve the active non-dummy audio/video source path using canonical priority order.

    Priority: real_audio_file -> real_video_file -> audio_file -> video_file -> default_audio_source.
    """
    if isinstance(context, Mapping):
        src = context.get("source")
        if isinstance(src, SourceMetadata):
            for candidate in (src.real_audio_file, src.real_video_file):
                if candidate and not _is_dummy_media_str(candidate):
                    return candidate
            if src.audio_file and not src.is_dummy_audio and not _is_dummy_media_str(src.audio_file):
                return src.audio_file
            if src.video_file and not src.is_dummy_video and not _is_dummy_media_str(src.video_file):
                return src.video_file
            raw_ctx_audio = str(context.get("default_audio_source", "") or "").strip()
            if raw_ctx_audio and not _is_dummy_media_str(raw_ctx_audio):
                return raw_ctx_audio
            return ""

        for key in ("default_audio_source", "real_audio_file", "real_video_file", "audio_file", "video_file"):
            raw = str(context.get(key, "") or "").strip()
            if raw and not _is_dummy_media_str(raw):
                return raw
    return ""
