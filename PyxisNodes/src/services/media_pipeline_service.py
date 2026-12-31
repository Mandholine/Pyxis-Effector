"""FFmpeg media probing, hardware H.264 detection, browser compatibility remuxing, and preview clip service."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from typing import Any, Callable, Dict, List, Optional, Tuple

from infrastructure.paths import get_bin_path, get_user_data_dir
from services.font_preview_service import FontPreviewService
from services.interfaces import IEventSink, NullEventSink

try:
    from version import PYXIS_CLIENT_AUTH
except ImportError:
    PYXIS_CLIENT_AUTH = "pyxis-beta-1.1.8-client"


_BROWSER_AUDIO_CODECS = frozenset(
    {
        "AAC",
        "MP3",
        "MP3FLOAT",
        "OPUS",
        "VORBIS",
        "FLAC",
        "PCM_U8",
        "PCM_S16LE",
        "PCM_S24LE",
        "PCM_S32LE",
        "PCM_F32LE",
        "PCM_MULAW",
        "PCM_ALAW",
    }
)


class MediaPipelineService:
    """Manages FFmpeg encoding/probing, Aegisub project media loading, and browser-ready streams."""

    _CACHED_H264_ENCODER: Optional[Tuple[str, List[str]]] = None

    def __init__(
        self,
        event_sink: Optional[IEventSink] = None,
        user_data_dir_provider: Callable[[], str] = get_user_data_dir,
        audios_dir_provider: Optional[Callable[[], str]] = None,
        daemon_port_provider: Optional[Callable[[], int]] = None,
        temp_ass_provider: Optional[Callable[[], Optional[str]]] = None,
        font_preview_service: Optional[FontPreviewService] = None,
        scope_signature_fn: Optional[Callable[[Any, Any], Any]] = None,
        dialogue_range_fn: Optional[
            Callable[[Any, Any, Any], Tuple[int, int, float, float, float, int]]
        ] = None,
        preview_base_loader_fn: Optional[Callable[[], Dict[str, Any]]] = None,
        resolve_initial_ass_fn: Optional[Callable[[Dict[str, Any], str], str]] = None,
        cancel_check: Optional[Callable[[], bool]] = None,
        on_aegisub_cache_cleared: Optional[Callable[[], None]] = None,
    ) -> None:
        self._event_sink: IEventSink = event_sink if event_sink is not None else NullEventSink()
        self._user_data_dir_provider = user_data_dir_provider
        self._audios_dir_provider = audios_dir_provider
        self._daemon_port_provider = daemon_port_provider
        self._temp_ass_provider = temp_ass_provider
        self._font_preview_service = font_preview_service
        self._scope_signature_fn = scope_signature_fn
        self._dialogue_range_fn = dialogue_range_fn
        self._preview_base_loader_fn = preview_base_loader_fn
        self._resolve_initial_ass_fn = resolve_initial_ass_fn
        self._cancel_check = cancel_check
        self._on_aegisub_cache_cleared = on_aegisub_cache_cleared

        self._clip_lock = threading.RLock()
        self._audio_compat_lock = threading.RLock()
        self._aegisub_source_lock = threading.RLock()
        self._aegisub_prewarm_lock = threading.Lock()

        self._media_metadata_cache: Dict[str, Dict[str, Any]] = {}
        self._preview_cancelled: bool = False
        self._active_ffmpeg_proc: Optional[subprocess.Popen[str]] = None

        self._cached_aegisub_info: Optional[Dict[str, Any]] = None
        self._cached_aegisub_parsed: Any = None
        self._aegisub_temp_hash: Optional[str] = None
        self._aegisub_temp_stat: Optional[Tuple[str, int, int]] = None
        self._aegisub_temp_mtime: Optional[float] = None
        self._aegisub_temp_path: Optional[str] = None
        self._aegisub_target_output_id: Optional[str] = None
        self._aegisub_prewarm_key: Optional[Tuple[str, int, int]] = None
        self._aegisub_scope_sig: Any = None
        self._aegisub_media_sig: Any = None

    def find_ffmpeg(self) -> str:
        """Resolve the executable path to the FFmpeg binary across bundled and system paths."""
        try:
            target = get_bin_path("ffmpeg")
            if os.path.isfile(target):
                return target
        except Exception:
            pass
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        exe_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
        candidates = [
            os.path.join(base_dir, "bin", exe_name),
            os.path.join(base_dir, "..", "bin", exe_name),
            os.path.join(base_dir, exe_name),
            os.path.join(base_dir, "..", exe_name),
        ]
        for cand in candidates:
            if os.path.isfile(cand):
                return cand
        try:
            user_ffmpeg = os.path.join(self._user_data_dir_provider(), exe_name)
            if os.path.isfile(user_ffmpeg):
                return user_ffmpeg
        except Exception:
            pass
        sys_ffmpeg = shutil.which("ffmpeg")
        if sys_ffmpeg:
            return sys_ffmpeg
        return "ffmpeg"

    def get_daemon_port(self) -> int:
        """Return the active local HTTP daemon port (defaults to 28723)."""
        if self._daemon_port_provider is not None:
            try:
                port = self._daemon_port_provider()
                if port and int(port) > 0:
                    return int(port)
            except (TypeError, ValueError):
                pass
        return 28723

    def build_media_file_url(self, file_path: str, timestamp: Optional[int] = None) -> str:
        """Construct the local daemon /media_file streaming URL for a filesystem path."""
        quoted_path = urllib.parse.quote(os.path.abspath(file_path))
        quoted_auth = urllib.parse.quote(PYXIS_CLIENT_AUTH)
        url = f"http://127.0.0.1:{self.get_daemon_port()}/media_file?path={quoted_path}&auth={quoted_auth}"
        if timestamp is not None:
            url += f"&t={timestamp}"
        return url

    def _get_audios_dir(self) -> str:
        if self._audios_dir_provider is not None:
            return self._audios_dir_provider()
        audios_dir = os.path.join(self._user_data_dir_provider(), "audios")
        os.makedirs(audios_dir, exist_ok=True)
        return audios_dir

    @classmethod
    def detect_best_h264_encoder(cls, ffmpeg_exe: Optional[str] = None) -> Tuple[str, List[str]]:
        """Probe and cache the optimal H.264 video encoder available on the system."""
        if cls._CACHED_H264_ENCODER is not None:
            return cls._CACHED_H264_ENCODER

        exe = ffmpeg_exe or cls(user_data_dir_provider=get_user_data_dir).find_ffmpeg()
        if sys.platform == "darwin":
            candidates = [
                (
                    "h264_videotoolbox",
                    ["-c:v", "h264_videotoolbox", "-q:v", "72", "-allow_sw", "1", "-pix_fmt", "yuv420p"],
                ),
            ]
        else:
            candidates = [
                (
                    "h264_nvenc",
                    ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "16", "-tune", "hq", "-pix_fmt", "yuv420p"],
                ),
                (
                    "h264_amf",
                    [
                        "-c:v",
                        "h264_amf",
                        "-quality",
                        "quality",
                        "-rc",
                        "cqp",
                        "-qp_i",
                        "16",
                        "-qp_p",
                        "16",
                        "-pix_fmt",
                        "yuv420p",
                    ],
                ),
                (
                    "h264_qsv",
                    ["-c:v", "h264_qsv", "-preset", "medium", "-global_quality", "16", "-pix_fmt", "nv12"],
                ),
            ]
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0

        for enc_name, enc_args in candidates:
            try:
                probe_cmd = [
                    exe,
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=s=1280x720:d=0.04",
                    *enc_args,
                    "-f",
                    "null",
                    "-",
                ]
                res = subprocess.run(
                    probe_cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=creationflags,
                    timeout=2.0,
                )
                if res.returncode == 0:
                    print(f"[Pyxis FFmpeg] Active hardware GPU encoder: {enc_name}", flush=True)
                    cls._CACHED_H264_ENCODER = (enc_name, enc_args)
                    return cls._CACHED_H264_ENCODER
            except Exception:
                pass

        print("[Pyxis FFmpeg] Using software x264 encoder (multi-threaded)", flush=True)
        cls._CACHED_H264_ENCODER = (
            "libx264",
            [
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "15",
                "-tune",
                "animation",
                "-pix_fmt",
                "yuv420p",
                "-threads",
                "0",
            ],
        )
        return cls._CACHED_H264_ENCODER

    @classmethod
    def get_h264_encode_args(cls, ffmpeg_exe: Optional[str] = None, profile: str = "export") -> Tuple[str, List[str]]:
        """Return encoder name and safe profile-specific FFmpeg video arguments."""
        enc_name, enc_args = cls.detect_best_h264_encoder(ffmpeg_exe)
        if enc_name == "h264_videotoolbox":
            q_val = "75" if profile == "export" else "65"
            return enc_name, ["-c:v", "h264_videotoolbox", "-q:v", q_val, "-allow_sw", "1", "-pix_fmt", "yuv420p"]
        if enc_name == "libx264":
            if profile == "preview":
                return enc_name, ["-c:v", "libx264", "-preset", "fast", "-crf", "21", "-deblock", "-1:-1", "-pix_fmt", "yuv420p"]
            if profile == "bg":
                return enc_name, ["-c:v", "libx264", "-preset", "fast", "-crf", "24", "-pix_fmt", "yuv420p"]
            if profile == "compat":
                return enc_name, ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "22", "-pix_fmt", "yuv420p"]
            return enc_name, list(enc_args)
        return enc_name, list(enc_args)

    @staticmethod
    def is_valid_mp4(filepath: Optional[str]) -> bool:
        """Validate that an MP4 container file is non-empty and contains ftyp/moov atoms."""
        if not filepath or not os.path.isfile(filepath):
            return False
        try:
            size = os.path.getsize(filepath)
            if size < 128:
                return False
            with open(filepath, "rb") as f:
                header = f.read(64)
                if b"ftyp" not in header and b"moov" not in header:
                    return False
                f.seek(0)
                chunk_start = f.read(min(size, 2 * 1024 * 1024))
                if b"moov" in chunk_start:
                    return True
                if size > 2 * 1024 * 1024:
                    f.seek(max(0, size - 2 * 1024 * 1024))
                    chunk_end = f.read(2 * 1024 * 1024)
                    if b"moov" in chunk_end:
                        return True
            return False
        except Exception:
            return False

    @staticmethod
    def clean_and_resolve_media_path(
        raw_path: Optional[str],
        base_ass_path: Optional[str] = None,
        script_file: Optional[str] = None,
    ) -> Optional[str]:
        """Clean Aegisub URI prefixes and resolve media paths against script/ASS directories."""
        if not raw_path:
            return None
        p = str(raw_path).strip()
        if (p.startswith('"') and p.endswith('"')) or (p.startswith("'") and p.endswith("'")):
            p = p[1:-1].strip()
        lower_p = p.lower()
        if lower_p.startswith("?video:"):
            p = p[7:].strip()
        elif lower_p.startswith("?video"):
            p = p[6:].strip()
        elif lower_p.startswith("?audio:"):
            p = p[7:].strip()
        elif lower_p.startswith("?audio"):
            p = p[6:].strip()
        elif lower_p.startswith("dummy") or "dummy-audio" in lower_p or "silence?" in lower_p or lower_p.startswith("?dummy"):
            return None

        if not p:
            return None

        if os.path.isfile(p):
            return os.path.abspath(p)

        if script_file and os.path.exists(script_file):
            script_dir = os.path.dirname(os.path.abspath(script_file))
            rel = os.path.join(script_dir, p)
            if os.path.isfile(rel):
                return os.path.abspath(rel)

        if base_ass_path and os.path.exists(base_ass_path):
            ass_dir = os.path.dirname(os.path.abspath(base_ass_path))
            rel = os.path.join(ass_dir, p)
            if os.path.isfile(rel):
                return os.path.abspath(rel)

        return None

    @staticmethod
    def get_aegisub_mru_media() -> Optional[str]:
        """Read the most recent valid video path from Aegisub's mru.json configuration."""
        try:
            candidates = []
            if sys.platform == "win32":
                appdata = os.environ.get("APPDATA")
                if appdata:
                    candidates.append(os.path.join(appdata, "Aegisub", "mru.json"))
            elif sys.platform == "darwin":
                home = os.path.expanduser("~")
                candidates.append(os.path.join(home, "Library", "Application Support", "Aegisub", "mru.json"))
            else:
                home = os.path.expanduser("~")
                xdg_config = os.environ.get("XDG_CONFIG_HOME")
                if xdg_config:
                    candidates.append(os.path.join(xdg_config, "aegisub", "mru.json"))
                    candidates.append(os.path.join(xdg_config, "Aegisub", "mru.json"))
                candidates.append(os.path.join(home, ".config", "aegisub", "mru.json"))
                candidates.append(os.path.join(home, ".aegisub", "mru.json"))

            mru_path = next((p for p in candidates if os.path.isfile(p)), None)
            if not mru_path:
                return None
            with open(mru_path, "r", encoding="utf-8", errors="ignore") as f:
                data = json.load(f)
            video_list = data.get("Video") or []
            for v in video_list:
                if not v or not isinstance(v, str):
                    continue
                v_clean = v.strip()
                if (v_clean.startswith('"') and v_clean.endswith('"')) or (
                    v_clean.startswith("'") and v_clean.endswith("'")
                ):
                    v_clean = v_clean[1:-1].strip()
                lower_v = v_clean.lower()
                if lower_v.startswith("dummy") or lower_v.startswith("?dummy") or "dummy-audio" in lower_v:
                    continue
                if os.path.isfile(v_clean):
                    return os.path.abspath(v_clean)
        except Exception:
            pass
        return None

    def ensure_preview_media_clip(self, info: Dict[str, Any], is_export: bool = False) -> Optional[str]:
        """Generate or reuse an optimised MP4 preview clip spanning the dialogue window."""
        with self._clip_lock:
            try:
                bg_media_dir = os.path.join(self._user_data_dir_provider(), "bg_media")
                os.makedirs(bg_media_dir, exist_ok=True)

                res_x = int(info.get("res_x", 1280))
                res_y = int(info.get("res_y", 720))
                res_x = max(2, res_x - (res_x % 2))
                res_y = max(2, res_y - (res_y % 2))
                fps = float(info.get("fps") or 23.976)
                clip_start_sec = float(info.get("clip_start_sec", 0.0))
                clip_dur_sec = float(info.get("clip_duration_sec", 15.0))
                clip_end_sec = float(info.get("clip_end_sec", clip_start_sec + clip_dur_sec))
                real_video = info.get("real_video_file")
                real_audio = info.get("real_audio_file")
                dummy_info = info.get("dummy_info") or {}
                color_hex = str(dummy_info.get("color_hex") or "969696").lower()

                ffmpeg_exe = self.find_ffmpeg()
                if not os.path.isfile(ffmpeg_exe) and not shutil.which(ffmpeg_exe):
                    return None
                creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0

                if is_export:
                    clip_prefix = "export_bg"
                    v_preset = "ultrafast"
                    v_crf = "18"
                    deblock_args: List[str] = []
                else:
                    clip_prefix = "preview_bg"
                    v_preset = "fast"
                    v_crf = "21"
                    deblock_args = ["-deblock", "-1:-1"]

                v_mtime = os.path.getmtime(real_video) if (real_video and os.path.isfile(real_video)) else 0
                v_size = os.path.getsize(real_video) if (real_video and os.path.isfile(real_video)) else 0
                a_mtime = os.path.getmtime(real_audio) if (real_audio and os.path.isfile(real_audio)) else 0
                a_size = os.path.getsize(real_audio) if (real_audio and os.path.isfile(real_audio)) else 0

                if not real_video and not real_audio:
                    d_meta_dur = (info.get("media_meta") or {}).get("duration_sec")
                    if d_meta_dur and float(d_meta_dur) > 0:
                        raw_dur = float(d_meta_dur)
                    elif dummy_info.get("frames") and dummy_info.get("fps") and float(dummy_info["fps"]) > 0:
                        raw_dur = float(dummy_info["frames"]) / float(dummy_info["fps"])
                    else:
                        raw_dur = float(info.get("total_duration_sec") or max(clip_end_sec, 15.0))

                    if raw_dur <= 180.0:
                        dummy_target_dur = max(raw_dur, clip_end_sec)
                    else:
                        dummy_target_dur = max(clip_end_sec + 10.0, 60.0)

                    key_src = (
                        f"dummy:{res_x}x{res_y}:{fps:.3f}:{color_hex}:{dummy_target_dur:.3f}|"
                        f"mode:{clip_prefix}:{v_preset}:{v_crf}"
                    )
                    hash_16 = hashlib.sha256(key_src.encode("utf-8")).hexdigest()[:16]
                    clip_type = "dummy"
                    clip_filename = f"{clip_prefix}_dummy_{hash_16}_{res_x}x{res_y}_{dummy_target_dur:.2f}s.mp4"
                else:
                    key_src = (
                        f"v:{real_video}:{v_mtime}:{v_size}|"
                        f"a:{real_audio}:{a_mtime}:{a_size}|"
                        f"{clip_start_sec:.3f}:{clip_dur_sec:.3f}:{res_x}x{res_y}:{fps:.2f}:{color_hex}|"
                        f"mode:{clip_prefix}:{v_preset}:{v_crf}"
                    )
                    hash_16 = hashlib.sha256(key_src.encode("utf-8")).hexdigest()[:16]
                    clip_type = "real" if real_video else "audio"
                    clip_filename = (
                        f"{clip_prefix}_{clip_type}_{hash_16}_{res_x}x{res_y}_{clip_start_sec:.2f}s_{clip_dur_sec:.2f}s.mp4"
                    )
                clip_path = os.path.join(bg_media_dir, clip_filename)

                if os.path.exists(clip_path):
                    if self.is_valid_mp4(clip_path):
                        try:
                            os.utime(clip_path, None)
                        except Exception:
                            pass
                        return clip_path
                    print(
                        f"[Pyxis Smart Cache Purge] Corrupted or incomplete MP4 file detected: {clip_path}. Removing...",
                        flush=True,
                    )
                    try:
                        os.remove(clip_path)
                    except Exception:
                        pass

                temp_clip = f"{clip_path}.tmp_{os.getpid()}_{threading.get_ident()}_{int(time.time() * 1000)}.mp4"
                enc_name, v_codec = self.get_h264_encode_args(ffmpeg_exe, profile="export" if is_export else "preview")

                def _build_clip_cmd(v_args: List[str], use_enc_name: str) -> List[str]:
                    still_tune = ["-tune", "stillimage"] if use_enc_name == "libx264" else []
                    if real_video and os.path.isfile(real_video) and (not real_audio or real_audio == real_video):
                        return [
                            ffmpeg_exe,
                            "-y",
                            "-ss",
                            f"{clip_start_sec:.3f}",
                            "-t",
                            f"{clip_dur_sec:.3f}",
                            "-i",
                            real_video,
                            "-avoid_negative_ts",
                            "make_zero",
                            *v_args,
                            "-c:a",
                            "aac",
                            "-b:a",
                            "192k",
                            "-movflags",
                            "+faststart",
                            temp_clip,
                        ]
                    if real_video and os.path.isfile(real_video) and real_audio and os.path.isfile(real_audio):
                        return [
                            ffmpeg_exe,
                            "-y",
                            "-ss",
                            f"{clip_start_sec:.3f}",
                            "-t",
                            f"{clip_dur_sec:.3f}",
                            "-i",
                            real_video,
                            "-ss",
                            f"{clip_start_sec:.3f}",
                            "-t",
                            f"{clip_dur_sec:.3f}",
                            "-i",
                            real_audio,
                            "-map",
                            "0:v:0",
                            "-map",
                            "1:a:0",
                            "-avoid_negative_ts",
                            "make_zero",
                            *v_args,
                            "-c:a",
                            "aac",
                            "-b:a",
                            "192k",
                            "-shortest",
                            "-movflags",
                            "+faststart",
                            temp_clip,
                        ]
                    if real_audio and os.path.isfile(real_audio):
                        return [
                            ffmpeg_exe,
                            "-y",
                            "-f",
                            "lavfi",
                            "-i",
                            f"color=c=0x{color_hex}:s={res_x}x{res_y}:r={fps:.3f}:d={clip_dur_sec:.3f}",
                            "-ss",
                            f"{clip_start_sec:.3f}",
                            "-t",
                            f"{clip_dur_sec:.3f}",
                            "-i",
                            real_audio,
                            "-map",
                            "0:v:0",
                            "-map",
                            "1:a:0",
                            "-avoid_negative_ts",
                            "make_zero",
                            *v_args,
                            *still_tune,
                            "-c:a",
                            "aac",
                            "-b:a",
                            "192k",
                            "-shortest",
                            "-movflags",
                            "+faststart",
                            temp_clip,
                        ]
                    return [
                        ffmpeg_exe,
                        "-y",
                        "-f",
                        "lavfi",
                        "-i",
                        f"color=c=0x{color_hex}:s={res_x}x{res_y}:r={fps:.3f}:d={dummy_target_dur:.3f}",
                        "-f",
                        "lavfi",
                        "-i",
                        "anullsrc=r=44100:cl=stereo",
                        *v_args,
                        *still_tune,
                        "-c:a",
                        "aac",
                        "-b:a",
                        "64k",
                        "-shortest",
                        "-movflags",
                        "+faststart",
                        temp_clip,
                    ]

                cmd = _build_clip_cmd(v_codec, enc_name)
                proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=creationflags)
                if proc.returncode != 0 and enc_name != "libx264":
                    cpu_v_codec = ["-c:v", "libx264", "-preset", v_preset, "-crf", v_crf, *deblock_args, "-pix_fmt", "yuv420p"]
                    proc = subprocess.run(
                        _build_clip_cmd(cpu_v_codec, "libx264"),
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True,
                        creationflags=creationflags,
                    )
                if proc.returncode == 0 and os.path.exists(temp_clip) and self.is_valid_mp4(temp_clip):
                    try:
                        os.replace(temp_clip, clip_path)
                        actual_dur = dummy_target_dur if (not real_video and not real_audio) else clip_dur_sec
                        print(
                            f"[Pyxis Smart Cache] Clip {clip_prefix} generated ({clip_type}): {clip_filename} ({actual_dur:.2f}s)",
                            flush=True,
                        )
                        return clip_path
                    except Exception as e_mv:
                        print(f"[Pyxis Smart Cache Error moving clip] {e_mv}", flush=True)
                        if os.path.exists(clip_path) and self.is_valid_mp4(clip_path):
                            return clip_path
                else:
                    print(f"[Pyxis FFmpeg Clip Error] {proc.stderr}", flush=True)
                    if os.path.exists(temp_clip):
                        try:
                            os.remove(temp_clip)
                        except Exception:
                            pass

            except Exception as e:
                print(f"[Pyxis Error in _ensure_preview_media_clip] {e}", flush=True)

            return None

    def _is_cancelled(self) -> bool:
        if self._preview_cancelled:
            return True
        if self._cancel_check is not None:
            try:
                return bool(self._cancel_check())
            except Exception:
                return False
        return False

    def set_cancelled(self, cancelled: bool) -> None:
        """Update cancellation flag state explicitly."""
        self._preview_cancelled = bool(cancelled)

    def cancel_active_media(self) -> None:
        """Cancel any active FFmpeg conversion process and clear preview loading state."""
        self._preview_cancelled = True
        self.report_audio_conversion_loading(False)
        proc = self._active_ffmpeg_proc
        if proc and proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass
        self._active_ffmpeg_proc = None

    def invalidate_aegisub_cache(self) -> None:
        """Invalidate all cached Aegisub project state, parsed dialogues, and font/telemetry caches."""
        with self._aegisub_source_lock:
            self._cached_aegisub_info = None
            self._cached_aegisub_parsed = None
            self._aegisub_temp_hash = None
            self._aegisub_temp_stat = None
            self._aegisub_temp_mtime = None
            self._aegisub_temp_path = None
            self._aegisub_target_output_id = None
            self._aegisub_prewarm_key = None
            self._aegisub_scope_sig = None
            self._aegisub_media_sig = None
            if self._font_preview_service is not None:
                self._font_preview_service.invalidate_cache("aegisub")
            if self._on_aegisub_cache_cleared is not None:
                try:
                    self._on_aegisub_cache_cleared()
                except Exception:
                    pass
            try:
                from infrastructure.ass_telemetry_engine import GLOBAL_TELEMETRY_MANAGER

                GLOBAL_TELEMETRY_MANAGER.clear_last_result()
            except Exception:
                pass

    def prewarm_aegisub_preview(self) -> bool:
        """Asynchronously pre-parse and probe Aegisub media metadata in a daemon thread."""
        temp_ass = self._temp_ass_provider() if self._temp_ass_provider else None
        if not temp_ass or not os.path.isfile(temp_ass):
            return False
        try:
            abs_path = os.path.abspath(temp_ass)
            st = os.stat(abs_path)
            prewarm_key = (abs_path, st.st_mtime_ns, st.st_size)
        except OSError:
            return False

        with self._aegisub_prewarm_lock:
            if self._aegisub_prewarm_key == prewarm_key:
                return False
            self._aegisub_prewarm_key = prewarm_key

        def _worker() -> None:
            try:
                self.load_and_cache_aegisub_source()
            except Exception as err:
                print(f"[Pyxis Prewarm Warning] {err}", flush=True)

        t = threading.Thread(target=_worker, name="pyxis-aegisub-prewarm", daemon=True)
        t.start()
        return True

    def load_and_cache_aegisub_source(
        self,
        payload: Any = None,
        target_output_id: Any = None,
        force_reload: bool = False,
    ) -> Dict[str, Any]:
        """Parse and cache the active Aegisub ASS subtitle project with stat and SHA-256 fingerprinting."""
        temp_ass = self._temp_ass_provider() if self._temp_ass_provider else None
        if not temp_ass or not os.path.isfile(temp_ass):
            return {"has_aegisub": False, "source": "aegisub"}

        with self._aegisub_source_lock:
            try:
                current_path = os.path.abspath(temp_ass)
                st = os.stat(current_path)
                current_mtime = st.st_mtime
                current_stat = (current_path, st.st_mtime_ns, st.st_size)
                scope_sig = (
                    self._scope_signature_fn(payload, target_output_id) if self._scope_signature_fn else None
                )

                cached_info = self._cached_aegisub_info
                cached_scope = self._aegisub_scope_sig
                if (
                    not force_reload
                    and cached_info
                    and self._aegisub_temp_stat == current_stat
                    and cached_scope == scope_sig
                ):
                    return cached_info

                with open(current_path, "rb") as fp:
                    current_hash = hashlib.sha256(fp.read()).hexdigest()

                cached_hash = self._aegisub_temp_hash
                cached_path = self._aegisub_temp_path

                if (
                    not force_reload
                    and cached_info
                    and cached_hash == current_hash
                    and cached_path == current_path
                    and cached_scope == scope_sig
                ):
                    self._aegisub_temp_stat = current_stat
                    return cached_info

                parsed_cached = self._cached_aegisub_parsed
                if force_reload or not parsed_cached or cached_hash != current_hash or cached_path != current_path:
                    from domain.ass_parser import ASSParser

                    parsed = ASSParser.read_file(current_path)
                    if not parsed or not parsed.dialogues:
                        return {"has_aegisub": False, "source": "aegisub"}
                    self._cached_aegisub_parsed = parsed
                    self._aegisub_temp_hash = current_hash
                    self._aegisub_temp_stat = current_stat
                    self._aegisub_temp_mtime = current_mtime
                    self._aegisub_temp_path = current_path
                else:
                    parsed = self._cached_aegisub_parsed
                    self._aegisub_temp_stat = current_stat

                styles = parsed.styles
                dialogues = parsed.dialogues
                res_x = parsed.res_x
                res_y = parsed.res_y
                frame_dur = parsed.frame_dur
                scaled_border_and_shadow = getattr(parsed, "scaled_border_and_shadow", True)

                video_file = getattr(parsed, "video_file", "")
                audio_file = getattr(parsed, "audio_file", "")
                is_dummy_video = getattr(parsed, "is_dummy_video", False)
                is_dummy_audio = getattr(parsed, "is_dummy_audio", False)
                dummy_info = getattr(parsed, "dummy_info", {}) or {}
                fps = dummy_info.get("fps") or (1000.0 / frame_dur if frame_dur > 0 else 23.976)

                script_file = getattr(parsed, "script_file", None)
                real_video = None
                if not is_dummy_video:
                    real_video = self.clean_and_resolve_media_path(video_file, temp_ass, script_file=script_file)
                    if not real_video:
                        real_video = self.get_aegisub_mru_media()

                real_audio = None
                if not is_dummy_audio:
                    real_audio = self.clean_and_resolve_media_path(audio_file, temp_ass, script_file=script_file)
                    if not real_audio and real_video:
                        real_audio = real_video

                if not real_audio and real_video:
                    real_audio = real_video

                if self._dialogue_range_fn is not None:
                    (
                        min_start_ms,
                        max_end_ms,
                        clip_start_sec,
                        clip_end_sec,
                        clip_duration_sec,
                        clip_start_ms,
                    ) = self._dialogue_range_fn(dialogues, payload, target_output_id)
                else:
                    min_start_ms, max_end_ms = 0, 15000
                    clip_start_sec, clip_end_sec, clip_duration_sec, clip_start_ms = 0.0, 15.0, 15.0, 0

                primary_font_name = "Arial"
                primary_font_size = 65
                target_style_name = None
                if dialogues:
                    from domain.node_engine import resolve_first_style_in_order

                    resolved_styles = resolve_first_style_in_order(dialogues, allow_fallback=True)
                    if resolved_styles:
                        target_style_name = next(iter(resolved_styles))

                if styles:
                    matched_style = styles.get(target_style_name) if target_style_name else None
                    if not matched_style and target_style_name:
                        for s_k, s_v in styles.items():
                            if str(s_k).strip().lower() == target_style_name.strip().lower():
                                matched_style = s_v
                                break
                    if not matched_style:
                        matched_style = next(iter(styles.values()))

                    if isinstance(matched_style, dict):
                        primary_font_name = matched_style.get("Fontname") or matched_style.get("fontname") or "Arial"
                        try:
                            primary_font_size = int(matched_style.get("Fontsize", 65))
                        except Exception:
                            pass

                info_dict: Dict[str, Any] = {
                    "source": "aegisub",
                    "has_aegisub": True,
                    "path": temp_ass,
                    "res_x": res_x,
                    "res_y": res_y,
                    "scaled_border_and_shadow": scaled_border_and_shadow,
                    "ycbcr_matrix": getattr(parsed, "ycbcr_matrix", "None"),
                    "aspect_ratio": (res_x / res_y) if res_y > 0 else (16 / 9),
                    "fps": fps,
                    "frame_dur": frame_dur,
                    "styles": styles,
                    "dialogues": dialogues,
                    "min_start_ms": min_start_ms,
                    "max_end_ms": max_end_ms,
                    "clip_start_sec": clip_start_sec,
                    "clip_end_sec": clip_end_sec,
                    "clip_duration_sec": clip_duration_sec,
                    "clip_start_ms": clip_start_ms,
                    "render_start_sec": clip_start_sec,
                    "render_duration_sec": clip_duration_sec,
                    "audio_file": real_audio,
                    "video_file": real_video,
                    "real_video_file": real_video,
                    "real_audio_file": real_audio,
                    "has_real_video": bool(real_video and os.path.isfile(real_video)),
                    "has_real_audio": bool(real_audio and os.path.isfile(real_audio)),
                    "dummy_info": dummy_info,
                    "font_name": primary_font_name,
                    "font_size": primary_font_size,
                    "video_x_correct_factor": getattr(parsed, "video_x_correct_factor", 1.0),
                    "clip_path": real_video or real_audio or None,
                }

                dummy_sig = (
                    tuple((str(k), repr(v)) for k, v in sorted(dummy_info.items()))
                    if (is_dummy_video and dummy_info)
                    else None
                )
                media_sig = (real_video, real_audio, dummy_sig, round(float(fps), 3), res_x, res_y)
                if (
                    not force_reload
                    and cached_info
                    and self._aegisub_media_sig == media_sig
                    and cached_info.get("media_meta")
                ):
                    info_dict["media_meta"] = dict(cached_info["media_meta"])
                else:
                    info_dict["media_meta"] = self.probe_media_metadata(
                        video_file=real_video,
                        audio_file=real_audio,
                        dummy_info=dummy_info if is_dummy_video else None,
                        default_fps=fps,
                        res_x=res_x,
                        res_y=res_y,
                    )
                dur_sec = (info_dict.get("media_meta") or {}).get("duration_sec")
                if dur_sec and float(dur_sec) > info_dict["clip_start_sec"]:
                    info_dict["clip_end_sec"] = min(info_dict["clip_end_sec"], float(dur_sec))
                    info_dict["clip_duration_sec"] = max(0.5, info_dict["clip_end_sec"] - info_dict["clip_start_sec"])
                    info_dict["render_duration_sec"] = info_dict["clip_duration_sec"]

                meta = info_dict.get("media_meta") or {}
                if real_video and isinstance(meta, dict) and meta.get("video_codec") not in (None, "NO VIDEO", "DUMMY"):
                    probed_dar = meta.get("display_aspect_ratio")
                    if probed_dar and float(probed_dar) > 0:
                        info_dict["aspect_ratio"] = float(probed_dar)
                elif is_dummy_video and isinstance(meta, dict):
                    probed_dar = meta.get("display_aspect_ratio")
                    if probed_dar and float(probed_dar) > 0:
                        info_dict["aspect_ratio"] = float(probed_dar)
                info_dict["is_synthetic_dummy"] = False
                info_dict["storage_x"] = meta.get("storage_x") or meta.get("res_x") or res_x
                info_dict["storage_y"] = meta.get("storage_y") or meta.get("res_y") or res_y
                info_dict["par"] = meta.get("par", 1.0)
                info_dict["is_audio_decoupled"] = False

                source_meta = parsed.to_source_metadata(
                    source_kind="aegisub",
                    real_video_file=real_video or "",
                    real_audio_file=real_audio or "",
                    media_meta=meta,
                )
                info_dict["source_metadata"] = source_meta
                info_dict["res_x"] = source_meta.res_x
                info_dict["res_y"] = source_meta.res_y
                info_dict["storage_x"] = source_meta.storage_x
                info_dict["storage_y"] = source_meta.storage_y
                info_dict["par"] = source_meta.par
                info_dict["aspect_ratio"] = source_meta.aspect_ratio
                info_dict["fps"] = source_meta.fps
                info_dict["frame_dur"] = source_meta.frame_dur_ms
                info_dict["video_x_correct_factor"] = source_meta.video_x_correct_factor
                info_dict["scaled_border_and_shadow"] = source_meta.scaled_border_and_shadow
                info_dict["ycbcr_matrix"] = source_meta.ycbcr_matrix

                self._cached_aegisub_info = info_dict
                self._aegisub_target_output_id = str(target_output_id)
                self._aegisub_scope_sig = scope_sig
                self._aegisub_media_sig = media_sig
                return info_dict
            except Exception as e:
                print(f"[Pyxis Error in _load_and_cache_aegisub_source] {e}", flush=True)
                return {"has_aegisub": False, "source": "aegisub"}

    def ensure_fallback_dummy_url(self) -> str:
        """Generate a default dark grey dummy video URL as fallback when no media is available."""
        try:
            fallback_info = {
                "res_x": 1280,
                "res_y": 720,
                "fps": 23.976,
                "clip_start_sec": 0.0,
                "clip_duration_sec": 15.0,
                "real_video_file": None,
                "real_audio_file": None,
                "dummy_info": {"color_hex": "2a2a2a"},
            }
            clip_path = self.ensure_preview_media_clip(fallback_info)
            if clip_path and os.path.exists(clip_path) and self.is_valid_mp4(clip_path):
                return self.build_media_file_url(clip_path)
        except Exception as e:
            print(f"[Pyxis Fallback Dummy Error] {e}", flush=True)
        return ""

    @staticmethod
    def is_browser_compatible_audio_codec(audio_codec: str) -> bool:
        """Determine whether an audio codec is natively decodable by Chromium/WebView2."""
        if not audio_codec:
            return True
        c = str(audio_codec).strip().upper()
        if c in ("NO AUDIO", "NO_AUDIO", "NONE", "DUMMY", "N/A", ""):
            return True
        token = c.split()[0].split("(")[0].strip(" ,")
        if token in _BROWSER_AUDIO_CODECS or token == "PCM":
            return True
        if "AAC" in token and "LATM" not in token:
            return True
        return False

    def report_audio_conversion_loading(self, is_loading: bool, message_key: str = "preview.converting_audio") -> None:
        """Emit player loading overlay state event to the frontend sink."""
        self._event_sink.emit(
            "preview.loading",
            {"is_loading": bool(is_loading), "message_key": str(message_key or "preview.converting_audio")},
        )

    def report_audio_conversion_progress(self, percent: Any, speed: str = "") -> None:
        """Emit audio conversion progress percentage and speed to the frontend sink."""
        payload: Dict[str, Any] = {"percent": int(percent)}
        if speed:
            payload["speed"] = str(speed)
        self._event_sink.emit("preview.progress", payload)

    def execute_ffmpeg_with_progress(
        self,
        cmd: List[str],
        total_dur_sec: float,
        temp_output: str,
    ) -> Tuple[int, str]:
        """Execute FFmpeg with non-blocking `-progress pipe:1` parsing and cancellation checks."""
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            encoding="utf-8",
            errors="ignore",
            creationflags=creationflags,
        )

        self._active_ffmpeg_proc = proc
        last_pct = -1
        current_speed = ""
        is_cancelled = False
        stderr_tail: List[str] = []

        def _drain_stderr() -> None:
            try:
                if proc.stderr is None:
                    return
                for err_line in iter(proc.stderr.readline, ""):
                    if len(stderr_tail) < 100:
                        stderr_tail.append(err_line)
                    else:
                        stderr_tail.pop(0)
                        stderr_tail.append(err_line)
            except Exception:
                pass
            finally:
                try:
                    if proc.stderr is not None:
                        proc.stderr.close()
                except Exception:
                    pass

        drain_thread = threading.Thread(target=_drain_stderr, daemon=True)
        drain_thread.start()

        try:
            if proc.stdout is not None:
                for line in iter(proc.stdout.readline, ""):
                    if self._is_cancelled():
                        is_cancelled = True
                        try:
                            proc.kill()
                        except Exception:
                            pass
                        break

                    line_clean = line.strip()
                    if not line_clean or "=" not in line_clean:
                        continue

                    k, v = line_clean.split("=", 1)
                    k = k.strip()
                    v = v.strip()
                    if k == "speed":
                        current_speed = v
                    elif k == "out_time_us":
                        try:
                            us = int(v)
                            cur_sec = us / 1_000_000.0
                            if total_dur_sec > 0:
                                pct = max(0, min(99, int((cur_sec / total_dur_sec) * 100)))
                                if pct != last_pct:
                                    last_pct = pct
                                    self.report_audio_conversion_progress(pct, current_speed)
                        except (ValueError, TypeError):
                            pass
                    elif k == "progress" and v == "end":
                        self.report_audio_conversion_progress(100, current_speed)
        except Exception as e:
            print(f"[Pyxis Audio Progress Exception] {e}", flush=True)
        finally:
            self._active_ffmpeg_proc = None
            try:
                if proc.stdout is not None:
                    proc.stdout.close()
            except Exception:
                pass

        if is_cancelled or self._is_cancelled():
            try:
                proc.kill()
            except Exception:
                pass
            if os.path.exists(temp_output):
                try:
                    os.remove(temp_output)
                except Exception:
                    pass
            return (-1, "Operation cancelled by user")

        try:
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

        try:
            drain_thread.join(timeout=1.0)
        except Exception:
            pass

        stderr_out = "".join(stderr_tail)
        if proc.returncode != 0 and os.path.exists(temp_output):
            try:
                os.remove(temp_output)
            except Exception:
                pass

        return (proc.returncode, stderr_out)

    @staticmethod
    def is_browser_compatible_video_track(
        video_file: Optional[str] = None,
        media_meta: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Check whether a video container and codec can be natively decoded by Chromium/WebView2."""
        if not video_file or not os.path.isfile(video_file):
            return False
        ext = os.path.splitext(video_file)[1].lower()
        if ext not in (".mp4", ".mkv", ".webm", ".m4v"):
            return False
        codec = ""
        if isinstance(media_meta, dict):
            codec = str(media_meta.get("video_codec", "")).upper()
        if codec in ("H.264", "AVC", "AVC1", "VP8", "VP9", "AV1", "AV01"):
            return True
        if not codec or codec == "DUMMY":
            return True
        return False

    def ensure_browser_compatible_audio_track(
        self,
        video_file: Optional[str],
        audio_file: Optional[str] = None,
        media_meta: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        """Extract and convert only an incompatible audio track to cached 320k MP3."""
        source_file = audio_file if (audio_file and os.path.isfile(audio_file) and audio_file != video_file) else video_file
        if not source_file or not os.path.isfile(source_file):
            return None

        meta = media_meta
        if not meta or not isinstance(meta, dict) or "audio_codec" not in meta:
            meta = self.probe_media_metadata(video_file=video_file, audio_file=audio_file)

        audio_codec = meta.get("audio_codec", "")
        if self.is_browser_compatible_audio_codec(audio_codec):
            return source_file

        self._preview_cancelled = False

        with self._audio_compat_lock:
            try:
                ffmpeg_exe = self.find_ffmpeg()
                if not os.path.isfile(ffmpeg_exe) and not shutil.which(ffmpeg_exe):
                    print("[Pyxis Audio Compat Warning] FFmpeg not found for audio track extraction", flush=True)
                    return source_file

                audios_dir = self._get_audios_dir()
                norm_source = os.path.normcase(os.path.abspath(source_file))
                s_mtime = os.path.getmtime(source_file)
                s_size = os.path.getsize(source_file)
                key_src = f"audio_track_320k:{norm_source}:{s_mtime}:{s_size}"
                hash_16 = hashlib.sha256(key_src.encode("utf-8")).hexdigest()[:16]
                cached_filename = f"preview_audio_compat_{hash_16}.mp3"
                cached_path = os.path.join(audios_dir, cached_filename)

                if os.path.isfile(cached_path) and os.path.getsize(cached_path) > 128:
                    try:
                        os.utime(cached_path, None)
                    except Exception:
                        pass
                    return cached_path

                total_dur_sec = float(meta.get("duration_sec", 0.0) or 0.0)
                if total_dur_sec <= 0:
                    meta_probed = self.probe_media_metadata(video_file=video_file, audio_file=audio_file)
                    total_dur_sec = float(meta_probed.get("duration_sec", 0.0) or 0.0)

                self.report_audio_conversion_loading(True, "preview.converting_audio")
                self.report_audio_conversion_progress(0, "")

                temp_output = f"{cached_path}.tmp_{os.getpid()}_{threading.get_ident()}_{int(time.time() * 1000)}.mp3"
                cmd = [
                    ffmpeg_exe,
                    "-y",
                    "-hide_banner",
                    "-nostats",
                    "-i",
                    source_file,
                    "-vn",
                    "-sn",
                    "-dn",
                    "-c:a",
                    "libmp3lame",
                    "-b:a",
                    "320k",
                    "-ac",
                    "2",
                    "-progress",
                    "pipe:1",
                    temp_output,
                ]

                retcode, err_out = self.execute_ffmpeg_with_progress(cmd, total_dur_sec, temp_output)
                if retcode == 0 and os.path.isfile(temp_output) and os.path.getsize(temp_output) > 128:
                    os.replace(temp_output, cached_path)
                    try:
                        os.utime(cached_path, None)
                    except Exception:
                        pass
                    self.report_audio_conversion_progress(100, "")
                    print(f"[Pyxis Audio Compat] Audio-only extraction complete: '{cached_filename}'", flush=True)
                    return cached_path
                if retcode == -1 or self._is_cancelled():
                    self.report_audio_conversion_loading(False)
                    return None
                self.report_audio_conversion_loading(False)
                if os.path.exists(temp_output):
                    try:
                        os.remove(temp_output)
                    except Exception:
                        pass
                print(f"[Pyxis Audio Compat Error] Audio extraction failed: {err_out[:300]}", flush=True)
                return None
            except Exception as e:
                print(f"[Pyxis Audio Compat Exception in audio extraction] {e}", flush=True)
                return None

    def ensure_browser_compatible_media(
        self,
        video_file: Optional[str] = None,
        audio_file: Optional[str] = None,
        media_meta: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        """Ensure the container/audio track is natively decodable by Chromium/WebView2."""
        if not video_file or not os.path.isfile(video_file):
            return video_file

        meta = media_meta
        if not meta or not isinstance(meta, dict) or "audio_codec" not in meta:
            meta = self.probe_media_metadata(video_file=video_file, audio_file=audio_file)

        audio_codec = meta.get("audio_codec", "")
        if self.is_browser_compatible_audio_codec(audio_codec):
            return video_file

        self._preview_cancelled = False
        with self._audio_compat_lock:
            return self._ensure_browser_compatible_media_locked(video_file, audio_file, meta, audio_codec)

    def _ensure_browser_compatible_media_locked(
        self,
        video_file: str,
        audio_file: Optional[str],
        meta: Dict[str, Any],
        audio_codec: str,
    ) -> Optional[str]:
        try:
            ffmpeg_exe = self.find_ffmpeg()
            if not os.path.isfile(ffmpeg_exe) and not shutil.which(ffmpeg_exe):
                print(
                    f"[Pyxis Audio Compat Warning] FFmpeg not found, falling back to direct stream for '{video_file}'",
                    flush=True,
                )
                return video_file

            bg_media_dir = os.path.join(self._user_data_dir_provider(), "bg_media")
            os.makedirs(bg_media_dir, exist_ok=True)

            v_mtime = os.path.getmtime(video_file)
            v_size = os.path.getsize(video_file)
            a_target = audio_file if (audio_file and os.path.isfile(audio_file) and audio_file != video_file) else None
            a_mtime = os.path.getmtime(a_target) if a_target else 0
            a_size = os.path.getsize(a_target) if a_target else 0

            key_src = f"compat_aac:{video_file}:{v_mtime}:{v_size}:{a_target}:{a_mtime}:{a_size}"
            hash_16 = hashlib.sha256(key_src.encode("utf-8")).hexdigest()[:16]
            cached_filename = f"preview_compat_{hash_16}.mp4"
            cached_path = os.path.join(bg_media_dir, cached_filename)

            if os.path.isfile(cached_path) and self.is_valid_mp4(cached_path):
                try:
                    os.utime(cached_path, None)
                except Exception:
                    pass
                return cached_path

            total_dur_sec = float(meta.get("duration_sec", 0.0) or 0.0)
            if total_dur_sec <= 0:
                meta_probed = self.probe_media_metadata(video_file=video_file, audio_file=audio_file)
                total_dur_sec = float(meta_probed.get("duration_sec", 0.0) or 0.0)

            self.report_audio_conversion_loading(True, "preview.converting_audio")
            self.report_audio_conversion_progress(0, "")

            temp_output = f"{cached_path}.tmp_{os.getpid()}_{threading.get_ident()}_{int(time.time() * 1000)}.mp4"

            cmd = [ffmpeg_exe, "-y", "-hide_banner", "-nostats", "-i", video_file]
            if a_target:
                cmd.extend(["-i", a_target, "-map", "0:v:0", "-map", "1:a:0"])
            else:
                cmd.extend(["-map", "0:v:0", "-map", "0:a:0?"])

            cmd.extend(
                [
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-movflags",
                    "+faststart",
                    "-progress",
                    "pipe:1",
                    temp_output,
                ]
            )

            print(
                f"[Pyxis Audio Compat] Incompatible audio '{audio_codec}' detected in '{os.path.basename(video_file)}'. Remuxing to AAC...",
                flush=True,
            )
            retcode, err_out = self.execute_ffmpeg_with_progress(cmd, total_dur_sec, temp_output)

            if retcode == 0 and os.path.isfile(temp_output) and self.is_valid_mp4(temp_output):
                os.replace(temp_output, cached_path)
                self.report_audio_conversion_progress(100, "")
                print(f"[Pyxis Audio Compat] Remux complete: '{cached_filename}'", flush=True)
                return cached_path
            if retcode == -1 or self._is_cancelled():
                self.report_audio_conversion_loading(False)
                return None

            if self._is_cancelled():
                self.report_audio_conversion_loading(False)
                return None
            print(
                f"[Pyxis Audio Compat] Stream copy remux failed, attempting ultrafast transcode: {err_out[:300]}",
                flush=True,
            )
            cmd_fallback = [ffmpeg_exe, "-y", "-hide_banner", "-nostats", "-i", video_file]
            if a_target:
                cmd_fallback.extend(["-i", a_target, "-map", "0:v:0", "-map", "1:a:0"])
            else:
                cmd_fallback.extend(["-map", "0:v:0", "-map", "0:a:0?"])

            enc_name, compat_v_codec = self.get_h264_encode_args(ffmpeg_exe, profile="compat")
            cmd_fallback.extend(
                [
                    *compat_v_codec,
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-movflags",
                    "+faststart",
                    "-progress",
                    "pipe:1",
                    temp_output,
                ]
            )
            retcode2, err_out2 = self.execute_ffmpeg_with_progress(cmd_fallback, total_dur_sec, temp_output)
            if retcode2 != 0 and enc_name != "libx264" and not self._is_cancelled():
                cmd_cpu_fallback = cmd_fallback[: cmd_fallback.index("-c:v")]
                cmd_cpu_fallback.extend(
                    [
                        "-c:v",
                        "libx264",
                        "-preset",
                        "ultrafast",
                        "-crf",
                        "22",
                        "-pix_fmt",
                        "yuv420p",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "192k",
                        "-movflags",
                        "+faststart",
                        "-progress",
                        "pipe:1",
                        temp_output,
                    ]
                )
                retcode2, err_out2 = self.execute_ffmpeg_with_progress(cmd_cpu_fallback, total_dur_sec, temp_output)
            if retcode2 == 0 and os.path.isfile(temp_output) and self.is_valid_mp4(temp_output):
                os.replace(temp_output, cached_path)
                self.report_audio_conversion_progress(100, "")
                print(f"[Pyxis Audio Compat] Transcode complete: '{cached_filename}'", flush=True)
                return cached_path
            if retcode2 == -1 or self._is_cancelled():
                self.report_audio_conversion_loading(False)
                return None

            print(f"[Pyxis Audio Compat Error] Fallback failed: {err_out2[:300]}", flush=True)
            self.report_audio_conversion_loading(False)
            if os.path.exists(temp_output):
                try:
                    os.remove(temp_output)
                except Exception:
                    pass
            return video_file
        except Exception as e:
            print(f"[Pyxis Audio Compat Exception] {e}", flush=True)
            return video_file

    def ensure_browser_compatible_audio(
        self,
        audio_file: Optional[str] = None,
        media_meta: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        """Ensure a standalone audio file is natively playable in Chromium/WebView2."""
        if not audio_file or not os.path.isfile(audio_file):
            return audio_file

        meta = media_meta
        if not meta or not isinstance(meta, dict) or "audio_codec" not in meta:
            meta = self.probe_media_metadata(audio_file=audio_file)

        audio_codec = meta.get("audio_codec", "")
        if self.is_browser_compatible_audio_codec(audio_codec):
            ext = os.path.splitext(audio_file)[1].lower()
            if ext in (
                ".mp3",
                ".m4a",
                ".m4b",
                ".mp4",
                ".aac",
                ".ogg",
                ".oga",
                ".opus",
                ".flac",
                ".wav",
                ".webm",
                ".weba",
                ".mka",
                ".mkv",
            ):
                return audio_file

        self._preview_cancelled = False

        with self._audio_compat_lock:
            try:
                ffmpeg_exe = self.find_ffmpeg()
                if not os.path.isfile(ffmpeg_exe) and not shutil.which(ffmpeg_exe):
                    return audio_file

                audios_dir = self._get_audios_dir()
                norm_audio = os.path.normcase(os.path.abspath(audio_file))
                a_mtime = os.path.getmtime(audio_file)
                a_size = os.path.getsize(audio_file)
                key_src = f"compat_audio:{norm_audio}:{a_mtime}:{a_size}"
                hash_16 = hashlib.sha256(key_src.encode("utf-8")).hexdigest()[:16]
                cached_filename = f"preview_audio_compat_{hash_16}.m4a"
                cached_path = os.path.join(audios_dir, cached_filename)

                if os.path.isfile(cached_path) and os.path.getsize(cached_path) > 128:
                    try:
                        os.utime(cached_path, None)
                    except Exception:
                        pass
                    return cached_path

                total_dur_sec = float(meta.get("duration_sec", 0.0) or 0.0)
                if total_dur_sec <= 0:
                    meta_probed = self.probe_media_metadata(audio_file=audio_file)
                    total_dur_sec = float(meta_probed.get("duration_sec", 0.0) or 0.0)

                self.report_audio_conversion_loading(True, "preview.converting_audio")
                self.report_audio_conversion_progress(0, "")

                temp_output = f"{cached_path}.tmp_{os.getpid()}_{threading.get_ident()}_{int(time.time() * 1000)}.m4a"
                cmd = [
                    ffmpeg_exe,
                    "-y",
                    "-hide_banner",
                    "-nostats",
                    "-i",
                    audio_file,
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-progress",
                    "pipe:1",
                    temp_output,
                ]
                retcode, _ = self.execute_ffmpeg_with_progress(cmd, total_dur_sec, temp_output)
                if retcode == 0 and os.path.isfile(temp_output) and os.path.getsize(temp_output) > 128:
                    os.replace(temp_output, cached_path)
                    try:
                        os.utime(cached_path, None)
                    except Exception:
                        pass
                    self.report_audio_conversion_progress(100, "")
                    return cached_path
                if retcode == -1 or self._is_cancelled():
                    self.report_audio_conversion_loading(False)
                    return None
                self.report_audio_conversion_loading(False)
                if os.path.exists(temp_output):
                    try:
                        os.remove(temp_output)
                    except Exception:
                        pass
                return audio_file
            except Exception as e:
                print(f"[Pyxis Audio Compat Exception] {e}", flush=True)
                return audio_file

    def resolve_preview_video_url_from_info(self, info: Any) -> str:
        """Resolve the HTTP streaming video URL directly from a preview info dict."""
        if not isinstance(info, dict):
            return self.ensure_fallback_dummy_url()
        user_video = info.get("real_video_file")
        if user_video and os.path.exists(user_video):
            meta = info.get("media_meta") or {}
            target_video = self.ensure_browser_compatible_media(
                video_file=user_video,
                audio_file=info.get("real_audio_file"),
                media_meta=meta,
            )
            if not target_video:
                return ""
            return self.build_media_file_url(target_video)

        user_audio = info.get("real_audio_file")
        if user_audio and os.path.exists(user_audio):
            target_audio = (
                self.ensure_browser_compatible_audio(
                    audio_file=user_audio,
                    media_meta=info.get("media_meta"),
                )
                or user_audio
            )
            return self.build_media_file_url(target_audio)

        clip_path = info.get("clip_path") or self.ensure_preview_media_clip(info)
        if clip_path and os.path.exists(clip_path) and self.is_valid_mp4(clip_path):
            return self.build_media_file_url(clip_path)
        return self.ensure_fallback_dummy_url()

    def resolve_preview_audio_url_from_info(self, info: Any) -> str:
        """Resolve a decoupled audio URL from info only when audio is not unified in the video stream."""
        if not isinstance(info, dict):
            return ""
        user_video = info.get("real_video_file")
        user_audio = info.get("real_audio_file")
        if user_video and os.path.exists(user_video):
            if not user_audio or os.path.normcase(os.path.abspath(user_audio)) == os.path.normcase(
                os.path.abspath(user_video)
            ):
                return ""
        if user_audio and os.path.exists(user_audio):
            target_audio = (
                self.ensure_browser_compatible_audio(
                    audio_file=user_audio,
                    media_meta=info.get("media_meta"),
                )
                or user_audio
            )
            return self.build_media_file_url(target_audio)
        return ""

    def get_preview_video_data_url(
        self,
        source: str = "base",
        target_output_id: Any = None,
        payload: Any = None,
    ) -> str:
        """Resolve the streaming HTTP URL for the preview video."""
        self._preview_cancelled = False
        try:
            info = self.get_preview_info(source=source, target_output_id=target_output_id, payload=payload)
            return self.resolve_preview_video_url_from_info(info)
        except Exception as e:
            print(f"[Pyxis Error getting preview video URL] {e}", flush=True)
        return self.ensure_fallback_dummy_url()

    def get_preview_audio_data_url(
        self,
        source: str = "base",
        target_output_id: Any = None,
        payload: Any = None,
    ) -> str:
        """Resolve the streaming HTTP URL for the preview audio track."""
        try:
            info = self.get_preview_info(source=source, target_output_id=target_output_id, payload=payload)
            return self.resolve_preview_audio_url_from_info(info)
        except Exception as e:
            print(f"[Pyxis Error getting preview audio URL] {e}", flush=True)
        return ""

    def get_preview_source_bundle(
        self,
        source: str = "base",
        target_output_id: Any = None,
        payload: Any = None,
        last_fonts_hash: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Atomically resolve preview metadata, media URLs, font map, and initial ASS script."""
        self._preview_cancelled = False
        try:
            info = self.get_preview_info(source=source, target_output_id=target_output_id, payload=payload)
            effective_source = str((info or {}).get("source") or source or "base")
            video_url = self.resolve_preview_video_url_from_info(info)
            if self._is_cancelled() or not video_url:
                return {
                    "info": info,
                    "video_url": "",
                    "audio_url": "",
                    "fonts_map": None,
                    "fonts_hash": None,
                    "base_ass": "",
                    "cancelled": bool(self._is_cancelled()),
                }
            audio_url = self.resolve_preview_audio_url_from_info(info)
            font_collisions: List[Dict[str, Any]] = []
            if self._font_preview_service is not None:
                fonts_map, fonts_hash = self._font_preview_service.resolve_preview_fonts_from_info(
                    info, source=effective_source
                )
                font_collisions = self._font_preview_service.get_font_collisions()
                if isinstance(info, dict):
                    info["font_collisions"] = font_collisions
            else:
                fonts_map, fonts_hash = {}, None
            if last_fonts_hash and fonts_hash and last_fonts_hash == fonts_hash:
                fonts_map = None
            base_ass = (
                self._resolve_initial_ass_fn(info, effective_source)
                if self._resolve_initial_ass_fn is not None
                else ""
            )
            return {
                "info": info,
                "video_url": video_url,
                "audio_url": audio_url,
                "fonts_map": fonts_map,
                "fonts_hash": fonts_hash,
                "font_collisions": font_collisions,
                "base_ass": base_ass,
                "cancelled": bool(self._is_cancelled()),
            }
        except Exception as e:
            print(f"[Pyxis Error getting preview source bundle] {e}", flush=True)
            return {
                "info": None,
                "video_url": "",
                "audio_url": "",
                "fonts_map": None,
                "fonts_hash": None,
                "base_ass": "",
                "cancelled": bool(self._is_cancelled()),
            }

    def probe_media_metadata(
        self,
        video_file: Optional[str] = None,
        audio_file: Optional[str] = None,
        dummy_info: Optional[Dict[str, Any]] = None,
        default_fps: float = 23.976,
        res_x: int = 1280,
        res_y: int = 720,
    ) -> Dict[str, Any]:
        """Extract technical stream metadata from video and audio containers using FFmpeg."""
        v_mtime = 0.0
        if video_file and os.path.isfile(video_file):
            try:
                v_mtime = os.path.getmtime(video_file)
            except Exception:
                pass

        a_mtime = 0.0
        if audio_file and os.path.isfile(audio_file):
            try:
                a_mtime = os.path.getmtime(audio_file)
            except Exception:
                pass

        cache_key = f"{video_file}_{v_mtime}_{audio_file}_{a_mtime}_{bool(dummy_info)}_{res_x}x{res_y}_{default_fps}"
        if cache_key in self._media_metadata_cache:
            return self._media_metadata_cache[cache_key]

        meta: Dict[str, Any] = {
            "video_codec": "NO VIDEO",
            "resolution": f"{res_x}x{res_y}",
            "res_x": res_x,
            "res_y": res_y,
            "sar": "1:1",
            "dar": None,
            "display_aspect_ratio": round(float(res_x) / float(res_y), 6) if res_y else round(16.0 / 9.0, 6),
            "fps": default_fps,
            "fps_str": f"{default_fps:.2f} fps",
            "audio_codec": "NO AUDIO",
            "audio_hz": None,
            "audio_hz_str": "N/A",
            "bitrate_kbps": None,
            "bitrate_str": "N/A",
            "audio_channels": "N/A",
            "duration": "00:00",
            "duration_sec": None,
        }

        if dummy_info and isinstance(dummy_info, dict):
            meta["video_codec"] = "DUMMY"
            meta["audio_codec"] = "DUMMY"
            d_fps = dummy_info.get("fps") or default_fps
            meta["fps"] = d_fps
            meta["fps_str"] = f"{d_fps:.2f} fps" if d_fps else f"{default_fps:.2f} fps"
            d_w = dummy_info.get("width", res_x)
            d_h = dummy_info.get("height", res_y)
            meta["resolution"] = f"{d_w}x{d_h}"
            meta["res_x"] = d_w
            meta["res_y"] = d_h
            if d_h:
                meta["display_aspect_ratio"] = round(float(d_w) / float(d_h), 6)
            if dummy_info.get("frames") and d_fps and float(d_fps) > 0:
                d_sec = float(dummy_info["frames"]) / float(d_fps)
                meta["duration_sec"] = round(d_sec, 3)
                m = int(d_sec // 60)
                s = int(d_sec % 60)
                meta["duration"] = f"{m:02d}:{s:02d}"

        ffmpeg_bin = self.find_ffmpeg()
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0

        if video_file and os.path.isfile(video_file) and ffmpeg_bin:
            try:
                cmd = [ffmpeg_bin, "-hide_banner", "-i", video_file]
                res = subprocess.run(
                    cmd,
                    stderr=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="ignore",
                    creationflags=creationflags,
                    timeout=5,
                )
                out = res.stderr or ""

                m_dur = re.search(r"Duration:\s*(\d+:\d+:\d+(?:\.\d+)?)", out)
                if m_dur:
                    dur_str = m_dur.group(1)
                    parts = dur_str.split(":")
                    if len(parts) >= 3:
                        meta["duration"] = f"{int(parts[0]) * 60 + int(parts[1]):02d}:{int(float(parts[2])):02d}"
                        meta["duration_sec"] = round(
                            int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2]), 3
                        )
                    else:
                        meta["duration"] = dur_str

                m_br = re.search(r"bitrate:\s*(\d+)\s*kb/s", out)
                if m_br:
                    kbps = int(m_br.group(1))
                    meta["bitrate_kbps"] = kbps
                    if kbps >= 1000:
                        meta["bitrate_str"] = f"{kbps / 1000.0:.1f} Mb/s"
                    else:
                        meta["bitrate_str"] = f"{kbps} kb/s"

                m_vid = re.search(
                    r"Stream\s+#\d+:\d+.*?Video:\s*([a-zA-Z0-9_-]+).*?,\s*(\d{2,5}x\d{2,5})(?:\s*,?\s*\[?SAR\s+(\d+:\d+)\s+DAR\s+(\d+:\d+)\]?)?",
                    out,
                )
                if m_vid:
                    v_raw = m_vid.group(1).lower()
                    if "h264" in v_raw or "avc" in v_raw:
                        meta["video_codec"] = "H.264"
                    elif "hevc" in v_raw or "h265" in v_raw:
                        meta["video_codec"] = "H.265"
                    elif "vp9" in v_raw:
                        meta["video_codec"] = "VP9"
                    elif "av01" in v_raw or "av1" in v_raw:
                        meta["video_codec"] = "AV1"
                    else:
                        meta["video_codec"] = m_vid.group(1).upper()
                    meta["resolution"] = m_vid.group(2)
                    try:
                        rw, rh = [int(x) for x in m_vid.group(2).split("x")]
                        meta["res_x"] = rw
                        meta["res_y"] = rh
                        meta["storage_x"] = rw
                        meta["storage_y"] = rh
                        if rh > 0:
                            meta["display_aspect_ratio"] = round(float(rw) / float(rh), 6)
                        sar_str = m_vid.group(3)
                        dar_str = m_vid.group(4)
                        par_val = 1.0
                        if sar_str:
                            meta["sar"] = sar_str
                            try:
                                sar_num, sar_den = [int(x) for x in sar_str.split(":")]
                                if sar_num > 0 and sar_den > 0:
                                    par_val = float(sar_num) / float(sar_den)
                            except Exception:
                                pass
                        if dar_str:
                            meta["dar"] = dar_str
                            try:
                                dar_num, dar_den = [int(x) for x in dar_str.split(":")]
                                if dar_num > 0 and dar_den > 0:
                                    meta["display_aspect_ratio"] = round(float(dar_num) / float(dar_den), 6)
                                    if rw > 0 and rh > 0:
                                        par_val = (float(dar_num) / float(dar_den)) / (float(rw) / float(rh))
                            except Exception:
                                pass
                        elif sar_str and rh > 0:
                            try:
                                sar_num, sar_den = [int(x) for x in sar_str.split(":")]
                                if sar_num > 0 and sar_den > 0:
                                    meta["display_aspect_ratio"] = round(
                                        (float(rw) * sar_num) / (float(rh) * sar_den), 6
                                    )
                            except Exception:
                                pass
                        meta["par"] = round(par_val, 6)
                    except Exception:
                        pass

                m_fps = re.search(r"(\d+(?:\.\d+)?)\s*fps", out)
                if m_fps:
                    parsed_fps = float(m_fps.group(1))
                    meta["fps"] = parsed_fps
                    meta["fps_str"] = f"{parsed_fps:.2f} fps" if (parsed_fps % 1 != 0) else f"{int(parsed_fps)} fps"

                m_aud = re.search(r"Stream\s+#\d+:\d+.*?Audio:\s*([a-zA-Z0-9_-]+).*?,\s*(\d+)\s*Hz", out)
                if m_aud:
                    meta["audio_codec"] = m_aud.group(1).upper()
                    hz = int(m_aud.group(2))
                    meta["audio_hz"] = hz
                    meta["audio_hz_str"] = f"{hz / 1000.0:.1f} kHz"

                m_ch = re.search(r"Audio:.*?(mono|stereo|[0-9\.]+\s*channels?)", out, re.IGNORECASE)
                if m_ch:
                    ch_raw = m_ch.group(1).lower()
                    if "stereo" in ch_raw:
                        meta["audio_channels"] = "Stereo"
                    elif "mono" in ch_raw:
                        meta["audio_channels"] = "Mono"
                    else:
                        meta["audio_channels"] = ch_raw.title()
            except Exception as e:
                print(f"[Pyxis Meta Probe Video Error] {e}", flush=True)

        target_audio = audio_file if (audio_file and audio_file != video_file) else None
        if target_audio and os.path.isfile(target_audio) and ffmpeg_bin:
            try:
                cmd = [ffmpeg_bin, "-hide_banner", "-i", target_audio]
                res = subprocess.run(
                    cmd,
                    stderr=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="ignore",
                    creationflags=creationflags,
                    timeout=5,
                )
                out_a = res.stderr or ""
                if not meta.get("duration_sec"):
                    m_dur_a = re.search(r"Duration:\s*(\d+:\d+:\d+(?:\.\d+)?)", out_a)
                    if m_dur_a:
                        dur_str_a = m_dur_a.group(1)
                        parts_a = dur_str_a.split(":")
                        if len(parts_a) >= 3:
                            meta["duration"] = (
                                f"{int(parts_a[0]) * 60 + int(parts_a[1]):02d}:{int(float(parts_a[2])):02d}"
                            )
                            meta["duration_sec"] = round(
                                int(parts_a[0]) * 3600 + int(parts_a[1]) * 60 + float(parts_a[2]), 3
                            )
                m_aud = re.search(r"Stream\s+#\d+:\d+.*?Audio:\s*([a-zA-Z0-9_-]+).*?,\s*(\d+)\s*Hz", out_a)
                if m_aud:
                    meta["audio_codec"] = m_aud.group(1).upper()
                    hz = int(m_aud.group(2))
                    meta["audio_hz"] = hz
                    meta["audio_hz_str"] = f"{hz / 1000.0:.1f} kHz"

                m_ch = re.search(r"Audio:.*?(mono|stereo|[0-9\.]+\s*channels?)", out_a, re.IGNORECASE)
                if m_ch:
                    ch_raw = m_ch.group(1).lower()
                    if "stereo" in ch_raw:
                        meta["audio_channels"] = "Stereo"
                    elif "mono" in ch_raw:
                        meta["audio_channels"] = "Mono"
                    else:
                        meta["audio_channels"] = ch_raw.title()

                if meta["bitrate_str"] == "N/A":
                    m_br_a = re.search(r"bitrate:\s*(\d+)\s*kb/s", out_a)
                    if m_br_a:
                        kbps = int(m_br_a.group(1))
                        meta["bitrate_kbps"] = kbps
                        if kbps >= 1000:
                            meta["bitrate_str"] = f"{kbps / 1000.0:.1f} Mb/s"
                        else:
                            meta["bitrate_str"] = f"{kbps} kb/s"
            except Exception as e:
                print(f"[Pyxis Meta Probe Audio Error] {e}", flush=True)

        self._media_metadata_cache[cache_key] = meta
        return meta

    def get_preview_info(
        self,
        source: str = "base",
        target_output_id: Any = None,
        payload: Any = None,
    ) -> Dict[str, Any]:
        """Compile complete runtime preview parameters, styles, dialogues, and media paths."""
        temp_ass = self._temp_ass_provider() if self._temp_ass_provider else None
        has_aegisub = bool(temp_ass and os.path.isfile(temp_ass))
        if str(source).lower() == "aegisub" and has_aegisub:
            info = self.load_and_cache_aegisub_source(payload=payload, target_output_id=target_output_id)
            if info.get("has_aegisub"):
                info["has_aegisub"] = True
                if "media_meta" not in info:
                    info["media_meta"] = self.probe_media_metadata(
                        video_file=info.get("real_video_file"),
                        audio_file=info.get("real_audio_file"),
                        dummy_info=info.get("dummy_info"),
                        default_fps=info.get("fps", 23.976),
                        res_x=info.get("res_x", 1280),
                        res_y=info.get("res_y", 720),
                    )
                return info

        info = self._preview_base_loader_fn() if self._preview_base_loader_fn is not None else {}
        info["has_aegisub"] = has_aegisub
        info["source"] = "base"
        res_x = info.get("res_x", 1280)
        res_y = info.get("res_y", 720)
        aspect = info.get("aspect_ratio") or ((res_x / res_y) if res_y > 0 else (16 / 9))
        meta = info.get("media_meta") or self.probe_media_metadata(
            video_file=info.get("real_video_file"),
            audio_file=info.get("real_audio_file"),
            dummy_info=info.get("dummy_info"),
            default_fps=info.get("fps", 23.976),
            res_x=res_x,
            res_y=res_y,
        )
        has_real_base_video = bool(
            info.get("real_video_file")
            and isinstance(meta, dict)
            and meta.get("video_codec") not in (None, "NO VIDEO", "DUMMY")
        )
        if has_real_base_video:
            probed_dar = meta.get("display_aspect_ratio")
            if probed_dar and float(probed_dar) > 0:
                aspect = float(probed_dar)
        is_synthetic_dummy = bool(info.get("is_synthetic_dummy", not has_real_base_video))
        dialogues = info.get("dialogues", [])
        if dialogues and self._dialogue_range_fn is not None:
            (
                min_start_ms,
                max_end_ms,
                clip_start_sec,
                clip_end_sec,
                clip_duration_sec,
                clip_start_ms,
            ) = self._dialogue_range_fn(dialogues, payload, target_output_id)
        else:
            min_start_ms = info.get("min_start_ms", 0)
            max_end_ms = info.get("max_end_ms", 15000)
            clip_start_sec = info.get("clip_start_sec", 0.0)
            clip_end_sec = info.get("clip_end_sec", 15.0)
            clip_duration_sec = info.get("clip_duration_sec", 15.0)
            clip_start_ms = info.get("clip_start_ms", 0)

        dur_sec = (meta or {}).get("duration_sec")
        if dur_sec and float(dur_sec) > clip_start_sec:
            clip_end_sec = min(clip_end_sec, float(dur_sec))
            clip_duration_sec = max(0.5, clip_end_sec - clip_start_sec)

        return {
            "source": info.get("source", "base"),
            "has_aegisub": has_aegisub,
            "res_x": res_x,
            "res_y": res_y,
            "aspect_ratio": aspect,
            "fps": info.get("fps", 23.976),
            "frame_dur": info.get("frame_dur", 41.708),
            "min_start_ms": min_start_ms,
            "max_end_ms": max_end_ms,
            "clip_start_sec": clip_start_sec,
            "clip_end_sec": clip_end_sec,
            "clip_duration_sec": clip_duration_sec,
            "clip_start_ms": clip_start_ms,
            "render_start_sec": clip_start_sec,
            "has_custom_video": bool(info.get("real_video_file")),
            "has_custom_audio": bool(info.get("real_audio_file")),
            "has_real_video": bool(info.get("real_video_file")),
            "has_real_audio": bool(info.get("real_audio_file")),
            "is_synthetic_dummy": is_synthetic_dummy,
            "audio_file": info.get("real_audio_file"),
            "video_file": info.get("real_video_file"),
            "real_video_file": info.get("real_video_file"),
            "real_audio_file": info.get("real_audio_file"),
            "dummy_info": info.get("dummy_info", {}),
            "font_name": info.get("font_name", "Arial"),
            "font_size": info.get("font_size", 65),
            "clip_path": info.get("clip_path"),
            "path": info.get("path"),
            "styles": info.get("styles", {}),
            "dialogues": dialogues,
            "media_meta": meta,
            "is_audio_decoupled": bool(info.get("is_audio_decoupled", False)),
            "storage_x": info.get("storage_x") or (meta or {}).get("storage_x") or res_x,
            "storage_y": info.get("storage_y") or (meta or {}).get("storage_y") or res_y,
            "par": info.get("par") or (meta or {}).get("par", 1.0),
            "scaled_border_and_shadow": info.get("scaled_border_and_shadow", True),
            "video_x_correct_factor": info.get("video_x_correct_factor", 1.0),
        }
