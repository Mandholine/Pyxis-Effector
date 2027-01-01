"""Preview ASS script generation, preview_base caching, Output scoping, and hardsub export service."""

import base64
import hashlib
import json
import os
import shutil
import subprocess
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from infrastructure.paths import get_user_data_dir
from services.config_service import _to_int_or_default
from services.graph_service import GraphService
from services.interfaces import IEventSink, NullEventSink


class PreviewAssService:
    """Manages preview_base.ass loading, ASS timestamp shifting, preview generation, and hardsub export."""

    def __init__(
        self,
        event_sink: Optional[IEventSink] = None,
        user_data_dir_provider: Callable[[], str] = get_user_data_dir,
        preview_info_provider: Optional[Callable[[str, Any, Any], Dict[str, Any]]] = None,
        probe_metadata_fn: Optional[Callable[..., Dict[str, Any]]] = None,
        ffmpeg_finder: Optional[Callable[[], str]] = None,
        h264_encoder_detector: Optional[Callable[[Optional[str]], Tuple[str, List[str]]]] = None,
        session_graph_provider: Optional[Callable[[], Optional[str]]] = None,
        normalize_graph_fn: Callable[[Any], Dict[str, Any]] = GraphService._normalize_graph,
        clean_media_path_fn: Optional[Callable[..., Optional[str]]] = None,
        aegisub_parsed_provider: Optional[Callable[[], Any]] = None,
        media_cancel_fn: Optional[Callable[[], None]] = None,
        on_base_cache_cleared: Optional[Callable[[], None]] = None,
        logger_fn: Optional[Callable[[str], Any]] = None,
        master_preview_ass_path: Optional[str] = None,
    ) -> None:
        self._event_sink: IEventSink = event_sink if event_sink is not None else NullEventSink()
        self._user_data_dir_provider = user_data_dir_provider
        self._preview_info_provider = preview_info_provider
        self._probe_metadata_fn = probe_metadata_fn
        self._ffmpeg_finder = ffmpeg_finder
        self._h264_encoder_detector = h264_encoder_detector
        self._session_graph_provider = session_graph_provider
        self._normalize_graph_fn = normalize_graph_fn
        self._clean_media_path_fn = clean_media_path_fn
        self._aegisub_parsed_provider = aegisub_parsed_provider
        self._media_cancel_fn = media_cancel_fn
        self._on_base_cache_cleared = on_base_cache_cleared
        self._logger_fn = logger_fn
        self._master_preview_ass_path = master_preview_ass_path

        self._cached_preview_base_info: Optional[Dict[str, Any]] = None
        self._preview_base_hash: Optional[str] = None
        self._preview_base_stat: Optional[Tuple[str, int, int]] = None
        self._last_preview_ass_content: Optional[str] = None
        self._last_preview_ass_info: Optional[Dict[str, Any]] = None
        self._preview_cancelled: bool = False
        self._active_preview_engine: Any = None

    def _log(self, msg: str) -> None:
        if self._logger_fn is not None:
            try:
                self._logger_fn(msg)
            except Exception:
                pass

    @staticmethod
    def parse_ass_time(t_str: str) -> int:
        """Parse an Advanced SubStation Alpha timestamp (`H:MM:SS.cs`) into milliseconds."""
        if not t_str:
            return 0
        try:
            parts = str(t_str).strip().split(":")
            if len(parts) == 3:
                h = int(parts[0])
                m = int(parts[1])
                sec_parts = parts[2].split(".")
                s = int(sec_parts[0])
                cs = int(sec_parts[1]) if len(sec_parts) > 1 else 0
                ms = cs * 10 if (len(sec_parts) > 1 and len(sec_parts[1]) == 2) else (int(sec_parts[1]) if len(sec_parts) > 1 else 0)
                return (h * 3600 + m * 60 + s) * 1000 + ms
        except Exception:
            pass
        return 0

    @classmethod
    def shift_ass_timestamp(cls, time_str: str, shift_ms: int) -> str:
        """Subtract a millisecond offset from an ASS timestamp string (`H:MM:SS.cs`)."""
        if not time_str:
            return "0:00:00.00"
        orig_ms = cls.parse_ass_time(time_str)
        shifted_ms = max(0, orig_ms - shift_ms)
        cs = (shifted_ms % 1000) // 10
        total_s = shifted_ms // 1000
        s = total_s % 60
        total_m = total_s // 60
        m = total_m % 60
        h = total_m // 60
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

    @classmethod
    def shift_ass_line(cls, line_str: str, shift_ms: int) -> str:
        """Adjust Start and End timestamps of a Dialogue or Comment ASS line."""
        if not shift_ms or shift_ms <= 0:
            return line_str
        line_clean = line_str.lstrip("\ufeff")
        has_newline = line_str.endswith("\n")
        line_stripped = line_clean.rstrip("\r\n")

        is_dialogue = line_stripped.startswith("Dialogue:") or line_stripped.startswith("Dialogue :")
        is_comment = line_stripped.startswith("Comment:") or line_stripped.startswith("Comment :")
        if not (is_dialogue or is_comment):
            return line_str

        prefix = "Dialogue: " if is_dialogue else "Comment: "
        colon_pos = line_stripped.find(":")
        if colon_pos == -1:
            return line_str

        content = line_stripped[colon_pos + 1 :].strip()
        fields = content.split(",", 9)
        if len(fields) >= 10:
            fields[1] = cls.shift_ass_timestamp(fields[1].strip(), shift_ms)
            fields[2] = cls.shift_ass_timestamp(fields[2].strip(), shift_ms)
            res = prefix + ",".join(fields)
            return (res + "\n") if has_newline else res
        return line_str

    @staticmethod
    def matches_output_node(
        node: Optional[Dict[str, Any]],
        target_ids: Any,
        all_output_nodes: Optional[List[Dict[str, Any]]] = None,
    ) -> bool:
        """Evaluate whether an Output node matches the targeted output filter criteria."""
        if not node:
            return False
        n_type = str(node.get("type", "")).lower()
        if "output" not in n_type:
            return False

        if target_ids is None:
            return True

        if isinstance(target_ids, (list, tuple, set)):
            target_strs = set()
            for x in target_ids:
                if x is not None:
                    for s in str(x).split(","):
                        s_c = s.strip()
                        if s_c:
                            target_strs.add(s_c)
        else:
            target_strs = {s.strip() for s in str(target_ids).split(",") if s.strip()}

        if not target_strs:
            return False

        if any(x.lower() in ("all", "*", "all_outputs") for x in target_strs):
            return True

        nid_str = str(node.get("id", ""))
        nid_int = node.get("id")
        node_title = str(node.get("title") or "").strip()
        props = node.get("properties", {}) or {}
        out_id = str(props.get("output_id") or "").strip()
        queue_id = str(props.get("queue_id") or props.get("Queue ID") or props.get("Queue_ID") or "").strip()
        if not queue_id and isinstance(node.get("widgets"), list):
            for w in node.get("widgets"):
                if isinstance(w, dict) and str(w.get("property") or w.get("name") or "").lower() in (
                    "queue_id",
                    "queue id",
                    "output_id",
                ):
                    w_val = str(w.get("value") or "").strip()
                    if w_val:
                        queue_id = w_val
                        break

        numeric_targets = set()
        for t in target_strs:
            try:
                numeric_targets.add(int(t))
            except (ValueError, TypeError):
                pass

        if nid_str in target_strs:
            return True
        if nid_int is not None and nid_int in numeric_targets:
            return True
        if node_title and node_title in target_strs:
            return True
        if out_id and (out_id in target_strs or (_to_int_or_default(out_id, None) in numeric_targets)):
            return True
        if queue_id and (queue_id in target_strs or (_to_int_or_default(queue_id, None) in numeric_targets)):
            return True
        if "default" in (x.lower() for x in target_strs) and (not out_id or out_id.lower() == "default"):
            return True

        if all_output_nodes and node in all_output_nodes:
            idx_1based = all_output_nodes.index(node) + 1
            if (
                str(idx_1based) in target_strs
                or idx_1based in numeric_targets
                or f"Output {idx_1based}" in target_strs
                or f"Output_{idx_1based}" in target_strs
                or f"Output {idx_1based}".lower() in (x.lower() for x in target_strs)
                or f"Output_{idx_1based}".lower() in (x.lower() for x in target_strs)
            ):
                return True

        return False

    def resolve_window_outputs(
        self,
        payload: Any = None,
        target_output_id: Any = None,
    ) -> Tuple[List[Dict[str, Any]], List[str], List[Dict[str, Any]], Dict[str, Any]]:
        """Resolve the Output nodes that govern playback window bounds."""
        target_ids: List[str] = []
        if isinstance(target_output_id, (list, tuple, set)):
            for x in target_output_id:
                if x is not None:
                    for part in str(x).split(","):
                        s_clean = part.strip()
                        if s_clean:
                            target_ids.append(s_clean)
        elif target_output_id is not None:
            for part in str(target_output_id).split(","):
                s_clean = part.strip()
                if s_clean:
                    target_ids.append(s_clean)

        if not payload and self._session_graph_provider is not None:
            try:
                s_json = self._session_graph_provider()
                if s_json:
                    payload = json.loads(s_json)
            except Exception:
                payload = None

        graph_data = self._normalize_graph_fn(payload) if payload else {}
        nodes_dict = graph_data.get("nodes", {}) if isinstance(graph_data, dict) else {}
        if isinstance(nodes_dict, list):
            nodes_dict = {n.get("id"): n for n in nodes_dict if isinstance(n, dict)}

        all_output_nodes = [n for n in nodes_dict.values() if "output" in str(n.get("type", "")).lower()]
        matching_outputs = [
            n for n in all_output_nodes if self.matches_output_node(n, target_ids, all_output_nodes)
        ]
        if not matching_outputs and all_output_nodes:
            matching_outputs = [all_output_nodes[0]]
        return matching_outputs, target_ids, all_output_nodes, graph_data

    def compute_output_scope_signature(
        self,
        payload: Any = None,
        target_output_id: Any = None,
    ) -> Tuple[Tuple[str, ...], Tuple[Tuple[str, str, str], ...]]:
        """Return a stable signature capturing targeted Output apply_to modes for cache validation."""
        from domain.node_engine import normalize_apply_to

        window_outputs, target_ids, _all_out, _gdata = self.resolve_window_outputs(
            payload=payload, target_output_id=target_output_id
        )
        out_sig = tuple(
            (
                str(n.get("id", "")),
                normalize_apply_to((n.get("properties") or {}).get("apply_to", "Selected Lines")),
                str((n.get("properties") or {}).get("style", "")).strip(),
            )
            for n in window_outputs
        )
        return (tuple(target_ids), out_sig)

    def calculate_effective_dialogue_range(
        self,
        dialogues: List[Any],
        payload: Any = None,
        target_output_id: Any = None,
    ) -> Tuple[int, int, float, float, float, int]:
        """Compute effective dialogue timeline bounds with +-2.0 s safety margins."""
        if not dialogues:
            return 0, 15000, 0.0, 15.0, 15.0, 0

        from domain.node_engine import normalize_apply_to, resolve_target_dialogue_indices

        window_outputs, _tids, _all_out, _gdata = self.resolve_window_outputs(
            payload=payload, target_output_id=target_output_id
        )
        modes = [
            normalize_apply_to((n.get("properties") or {}).get("apply_to", "Selected Lines"))
            for n in window_outputs
        ] or ["selected"]

        matched_indices, _style_set = resolve_target_dialogue_indices(dialogues, modes, allow_fallback=True)

        starts: List[int] = []
        ends: List[int] = []
        for idx in matched_indices:
            d = dialogues[idx]
            st = None
            et = None
            if isinstance(d, dict):
                st = d.get("start_time")
                et = d.get("end_time")
                if (st is None or et is None) and "raw" in d:
                    raw_str = str(d.get("raw", "")).strip()
                    if raw_str.startswith("Dialogue:") or raw_str.startswith("Dialogue :"):
                        fields = raw_str.split(",", 9)
                        if len(fields) >= 3:
                            if st is None:
                                st = self.parse_ass_time(fields[1])
                            if et is None:
                                et = self.parse_ass_time(fields[2])
            elif hasattr(d, "start_time") and hasattr(d, "end_time"):
                st = d.start_time
                et = d.end_time

            if st is not None and et is not None:
                starts.append(st)
                ends.append(et)

        if not starts or not ends:
            return 0, 15000, 0.0, 15.0, 15.0, 0

        min_start_ms = min(starts)
        max_end_ms = max(ends)

        clip_start_sec = max(0.0, (min_start_ms - 2000) / 1000.0)
        clip_end_sec = (max_end_ms + 2000) / 1000.0
        clip_duration_sec = max(2.0, clip_end_sec - clip_start_sec)
        clip_start_ms = int(clip_start_sec * 1000)

        return min_start_ms, max_end_ms, clip_start_sec, clip_end_sec, clip_duration_sec, clip_start_ms

    def invalidate_preview_base_cache(self) -> None:
        """Invalidate in-memory caches and telemetry buffers for preview_base.ass."""
        self._cached_preview_base_info = None
        self._preview_base_hash = None
        self._preview_base_stat = None
        if self._on_base_cache_cleared is not None:
            try:
                self._on_base_cache_cleared()
            except Exception:
                pass
        self._last_preview_ass_content = None
        self._last_preview_ass_info = None
        try:
            from infrastructure.ass_telemetry_engine import GLOBAL_TELEMETRY_MANAGER

            GLOBAL_TELEMETRY_MANAGER.clear_last_result()
        except Exception:
            pass

    def ensure_preview_base_ass(self) -> Optional[str]:
        """Ensure preview_base.ass exists in user data storage, copying from master if missing."""
        try:
            pyxis_user_dir = self._user_data_dir_provider()
            os.makedirs(pyxis_user_dir, exist_ok=True)
            user_base_path = os.path.join(pyxis_user_dir, "preview_base.ass")

            master_path = self._master_preview_ass_path
            if not master_path:
                try:
                    from infrastructure.paths import PREVIEW_BASE_ASS

                    master_path = PREVIEW_BASE_ASS
                except Exception:
                    src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                    master_path = os.path.join(src_dir, "..", "preview_base.ass")
                    if not os.path.exists(master_path):
                        master_path = os.path.join(src_dir, "preview_base.ass")

            if os.path.exists(user_base_path):
                return user_base_path
            if master_path and os.path.exists(master_path):
                shutil.copyfile(master_path, user_base_path)
                print(f"[Pyxis] Initial copy created for preview_base.ass master -> {user_base_path}", flush=True)
                return user_base_path
        except Exception as e:
            print(f"[Pyxis Error in ensure_preview_base_ass] {e}", flush=True)
        return None

    def load_and_cache_preview_base(self, force_reload: bool = False) -> Dict[str, Any]:
        """Parse preview_base.ass and cache structural metadata with stat and SHA-256 checks."""
        try:
            user_base_path = self.ensure_preview_base_ass()
            if not user_base_path or not os.path.exists(user_base_path):
                return {"source": "base", "path": None, "res_x": 1280, "res_y": 720, "has_aegisub": False}

            abs_base_path = os.path.abspath(user_base_path)
            st = os.stat(abs_base_path)
            current_stat = (abs_base_path, st.st_mtime_ns, st.st_size)
            cached = self._cached_preview_base_info
            if (not force_reload) and cached and self._preview_base_stat == current_stat:
                return cached

            with open(abs_base_path, "rb") as fp:
                current_hash = hashlib.sha256(fp.read()).hexdigest()

            if (not force_reload) and cached and self._preview_base_hash == current_hash:
                self._preview_base_stat = current_stat
                return cached

            self._preview_base_hash = current_hash
            self._preview_base_stat = current_stat
            from domain.ass_parser import ASSParser

            parsed = ASSParser.read_file(abs_base_path)
            if not parsed:
                return {"source": "base", "path": user_base_path, "res_x": 1280, "res_y": 720, "has_aegisub": False}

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

            real_video = None
            if not is_dummy_video and self._clean_media_path_fn is not None:
                real_video = self._clean_media_path_fn(video_file, user_base_path)

            real_audio = None
            if not is_dummy_audio and self._clean_media_path_fn is not None:
                real_audio = self._clean_media_path_fn(audio_file, user_base_path)

            if not real_audio and real_video:
                real_audio = real_video

            min_start_ms = 0
            max_end_ms = 15000
            clip_start_sec = 0.0
            clip_end_sec = 15.0
            clip_duration_sec = 15.0
            clip_start_ms = 0
            if dialogues:
                from domain.node_engine import is_vetoed_dialogue_item

                starts: List[int] = []
                ends: List[int] = []
                for d in dialogues:
                    if is_vetoed_dialogue_item(d):
                        continue
                    if isinstance(d, dict):
                        if "start_time" in d and "end_time" in d:
                            starts.append(d["start_time"])
                            ends.append(d["end_time"])
                        elif "raw" in d:
                            raw = str(d["raw"]).strip()
                            if raw.startswith("Dialogue:") or raw.startswith("Dialogue :"):
                                fields = raw.split(",", 9)
                                if len(fields) >= 3:
                                    starts.append(self.parse_ass_time(fields[1]))
                                    ends.append(self.parse_ass_time(fields[2]))
                    elif hasattr(d, "start_time") and hasattr(d, "end_time"):
                        starts.append(d.start_time)
                        ends.append(d.end_time)
                if starts and ends:
                    min_start_ms = min(starts)
                    max_end_ms = max(ends)
                    clip_start_sec = max(0.0, (min_start_ms - 2000) / 1000.0)
                    clip_end_sec = (max_end_ms + 2000) / 1000.0
                    clip_duration_sec = max(2.0, clip_end_sec - clip_start_sec)
                    clip_start_ms = int(clip_start_sec * 1000)

            primary_font_name = "Arial"
            primary_font_size = 65
            if styles:
                first_style = next(iter(styles.values()))
                if isinstance(first_style, dict):
                    primary_font_name = first_style.get("Fontname", "Arial")
                    try:
                        primary_font_size = int(first_style.get("Fontsize", 65))
                    except Exception:
                        pass

            info_dict: Dict[str, Any] = {
                "source": "base",
                "path": user_base_path,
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

            if self._probe_metadata_fn is not None:
                info_dict["media_meta"] = self._probe_metadata_fn(
                    video_file=real_video,
                    audio_file=real_audio,
                    dummy_info=dummy_info if is_dummy_video else None,
                    default_fps=fps,
                    res_x=res_x,
                    res_y=res_y,
                )
            else:
                info_dict["media_meta"] = {}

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
                info_dict["is_synthetic_dummy"] = False
            elif is_dummy_video and isinstance(meta, dict):
                probed_dar = meta.get("display_aspect_ratio")
                if probed_dar and float(probed_dar) > 0:
                    info_dict["aspect_ratio"] = float(probed_dar)
                info_dict["is_synthetic_dummy"] = True
            else:
                info_dict["is_synthetic_dummy"] = not bool(real_video and os.path.isfile(real_video))
            info_dict["storage_x"] = meta.get("storage_x") or meta.get("res_x") or res_x
            info_dict["storage_y"] = meta.get("storage_y") or meta.get("res_y") or res_y
            info_dict["par"] = meta.get("par", 1.0)

            base_source_meta = parsed.to_source_metadata(
                source_kind="preview_base",
                real_video_file=real_video or "",
                real_audio_file=real_audio or "",
                media_meta=meta,
            )
            info_dict["source_metadata"] = base_source_meta
            info_dict["res_x"] = base_source_meta.res_x
            info_dict["res_y"] = base_source_meta.res_y
            info_dict["storage_x"] = base_source_meta.storage_x
            info_dict["storage_y"] = base_source_meta.storage_y
            info_dict["par"] = base_source_meta.par
            info_dict["aspect_ratio"] = base_source_meta.aspect_ratio
            info_dict["fps"] = base_source_meta.fps
            info_dict["frame_dur"] = base_source_meta.frame_dur_ms
            info_dict["video_x_correct_factor"] = base_source_meta.video_x_correct_factor
            info_dict["scaled_border_and_shadow"] = base_source_meta.scaled_border_and_shadow
            info_dict["ycbcr_matrix"] = base_source_meta.ycbcr_matrix

            self._cached_preview_base_info = info_dict
            print(
                f"[Pyxis Scan] preview_base.ass loaded: Res={res_x}x{res_y} ({res_x / res_y:.3f}), Dialogues={len(dialogues)}, Clip={info_dict['clip_start_sec']:.2f}s to {info_dict['clip_end_sec']:.2f}s ({info_dict['clip_duration_sec']:.2f}s)",
                flush=True,
            )
            return self._cached_preview_base_info
        except Exception as e:
            print(f"[Pyxis Error in _load_and_cache_preview_base] {e}", flush=True)

        self._cached_preview_base_info = {
            "path": None,
            "res_x": 1280,
            "res_y": 720,
            "ycbcr_matrix": "None",
            "aspect_ratio": 1280 / 720,
            "fps": 23.976,
            "frame_dur": 41.708,
            "styles": {},
            "dialogues": [],
            "min_start_ms": 0,
            "max_end_ms": 15000,
            "clip_start_sec": 0.0,
            "clip_end_sec": 15.0,
            "clip_duration_sec": 15.0,
            "clip_start_ms": 0,
            "render_start_sec": 0.0,
            "render_duration_sec": 15.0,
            "audio_file": None,
            "video_file": None,
            "real_video_file": None,
            "real_audio_file": None,
            "dummy_info": {},
            "font_name": "Arial",
            "font_size": 65,
            "clip_path": None,
        }
        return self._cached_preview_base_info

    def resolve_initial_ass_from_info(self, info: Any, source: str = "base") -> str:
        """Read and normalise PlayResX/PlayResY in the initial ASS script from info."""
        ass_path = (info or {}).get("path") or (self.ensure_preview_base_ass() if source == "base" else None)
        if ass_path and os.path.exists(ass_path):
            rx, ry = (info or {}).get("res_x", 1280), (info or {}).get("res_y", 720)
            with open(ass_path, "r", encoding="utf-8-sig", errors="ignore") as f:
                lines = f.readlines()
            output: List[str] = []
            in_events = False
            for line in lines:
                line_clean = line.lstrip("\ufeff")
                if line_clean.startswith("PlayResX:"):
                    output.append(f"PlayResX: {rx}\n")
                elif line_clean.startswith("PlayResY:"):
                    output.append(f"PlayResY: {ry}\n")
                elif line_clean.strip().startswith("[Events]"):
                    in_events = True
                    output.append(line)
                elif in_events and (line_clean.startswith("Dialogue:") or line_clean.startswith("Comment:")):
                    output.append(line)
                else:
                    output.append(line)
            return "".join(output)
        return ""

    def get_initial_base_ass(
        self,
        source: str = "base",
        target_output_id: Any = None,
        payload: Any = None,
    ) -> str:
        """Retrieve and prepare the raw initial ASS script text for player initialisation."""
        if self._preview_info_provider is None:
            return ""
        try:
            info = self._preview_info_provider(source, target_output_id, payload)
            return self.resolve_initial_ass_from_info(info, source=source)
        except Exception as e:
            print(f"[Pyxis Error reading initial ASS source={source}] {e}", flush=True)
        return ""

    def cancel_preview_ass(self) -> Dict[str, bool]:
        """Cancel active preview ASS generation and background FFmpeg processing immediately."""
        print("[Pyxis] Preview cancellation requested by user from UI.", flush=True)
        self._log("cancel_preview_ass called by user.")
        self._preview_cancelled = True
        if self._media_cancel_fn is not None:
            try:
                self._media_cancel_fn()
            except Exception:
                pass
        else:
            self._event_sink.emit("preview.loading", {"is_loading": False, "message_key": "preview.converting_audio"})

        if self._active_preview_engine is not None:
            self._active_preview_engine.is_cancelled = True
            shared_flag = getattr(self._active_preview_engine, "shared_cancel_flag", None)
            if shared_flag is not None:
                try:
                    shared_flag.value = True
                except Exception:
                    pass
        from domain.node_engine import abort_global_multiprocessing

        abort_global_multiprocessing()
        return {"success": True, "cancelled": True}

    def generate_preview_ass(
        self,
        payload: Any,
        target_output_id: Any = None,
        out_filename: str = "preview_dummy.ass",
        preview_res_x: Optional[int] = None,
        preview_res_y: Optional[int] = None,
        source: str = "base",
        for_hardsub: bool = False,
    ) -> Dict[str, Any]:
        """Generate an Advanced SubStation Alpha preview script from the active node graph."""
        try:
            info = (
                self._preview_info_provider(source, target_output_id, payload)
                if self._preview_info_provider is not None
                else {}
            )
            res_x = preview_res_x if preview_res_x is not None else info.get("res_x", 1280)
            res_y = preview_res_y if preview_res_y is not None else info.get("res_y", 720)
            styles = info.get("styles", {})
            dialogues = info.get("dialogues", [])
            frame_dur = info.get("frame_dur", 41.708)
            clip_start_sec = info.get("clip_start_sec", 0.0)
            clip_end_sec = info.get("clip_end_sec", 15.0)
            clip_duration_sec = info.get("clip_duration_sec", 15.0)
            clip_start_ms = info.get("clip_start_ms", 0)
            shift_amount = clip_start_ms if for_hardsub else 0
            ass_path = info.get("path") or (self.ensure_preview_base_ass() if source == "base" else None)

            self._log(
                f"generate_preview_ass source={source} called with target_output_id: {target_output_id}, res: {res_x}x{res_y}, shift_ms: {shift_amount}"
            )
            graph_data = self._normalize_graph_fn(payload)
            from domain.node_engine import GraphEngine, is_comment_dialogue_item, normalize_apply_to, resolve_target_dialogue_indices

            output_id_list: List[str] = []
            if isinstance(target_output_id, list):
                for x in target_output_id:
                    if x is not None:
                        s_val = str(x).strip()
                        if s_val and s_val not in output_id_list:
                            output_id_list.append(s_val)
            elif target_output_id is not None:
                s_val = str(target_output_id).strip()
                if s_val:
                    output_id_list.append(s_val)

            self._log(f"output_id_list targets: {output_id_list}")

            default_audio = info.get("real_audio_file") or info.get("real_video_file") or info.get("audio_file") or ""

            base_lines: List[str] = []
            scaled_bas = info.get("scaled_border_and_shadow", True)
            if ass_path and os.path.exists(ass_path):
                with open(ass_path, "r", encoding="utf-8-sig", errors="ignore") as f:
                    base_lines = f.readlines()
            elif dialogues or styles:
                base_lines.append("[Script Info]\n")
                base_lines.append(f"PlayResX: {res_x}\n")
                base_lines.append(f"PlayResY: {res_y}\n")
                base_lines.append(f"ScaledBorderAndShadow: {'yes' if scaled_bas else 'no'}\n")
                base_lines.append(f"YCbCr Matrix: {info.get('ycbcr_matrix', 'None')}\n")
                base_lines.append("ScriptType: v4.00+\n\n")
                base_lines.append("[V4+ Styles]\n")
                base_lines.append(
                    "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
                )
                if styles:
                    for s_name, s_data in styles.items():
                        if isinstance(s_data, dict):
                            fn = s_data.get("Fontname", "Arial")
                            fs = s_data.get("Fontsize", 40)
                            c1 = s_data.get("PrimaryColour", "&H00FFFFFF&")
                            c2 = s_data.get("SecondaryColour", "&H000000FF&")
                            c3 = s_data.get("OutlineColour", "&H00000000&")
                            c4 = s_data.get("BackColour", "&H00000000&")
                            b = -1 if s_data.get("Bold") else 0
                            it = -1 if s_data.get("Italic") else 0
                            u = -1 if s_data.get("Underline") else 0
                            so = -1 if s_data.get("StrikeOut") else 0
                            sx = s_data.get("ScaleX", 100)
                            sy = s_data.get("ScaleY", 100)
                            sp = s_data.get("Spacing", 0)
                            ang = s_data.get("Angle", 0)
                            bs = s_data.get("BorderStyle", 1)
                            out = s_data.get("Outline", 2)
                            sh = s_data.get("Shadow", 0)
                            al = s_data.get("Alignment", 2)
                            ml = s_data.get("MarginL", 10)
                            mr = s_data.get("MarginR", 10)
                            mv = s_data.get("MarginV", 10)
                            enc = s_data.get("Encoding", 1)
                            base_lines.append(
                                f"Style: {s_name},{fn},{fs},{c1},{c2},{c3},{c4},{b},{it},{u},{so},{sx},{sy},{sp},{ang},{bs},{out},{sh},{al},{ml},{mr},{mv},{enc}\n"
                            )
                        elif isinstance(s_data, str):
                            base_lines.append(s_data.strip() + "\n")
                else:
                    base_lines.append(
                        "Style: Default,Arial,40,&H00FFFFFF&,&H000000FF&,&H00000000&,&H00000000&,0,0,0,0,100,100,0,0,1,2,0,2,10,10,10,1\n"
                    )
                base_lines.append("\n[Events]\n")
                base_lines.append("Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
                for d in dialogues:
                    if isinstance(d, dict) and "raw" in d:
                        base_lines.append(str(d["raw"]).strip() + "\n")
                    elif isinstance(d, str):
                        base_lines.append(d.strip() + "\n")

            self._preview_cancelled = False
            if len(base_lines) > 0:
                nodes_dict = graph_data.get("nodes", {}) or {}
                if isinstance(nodes_dict, list):
                    nodes_dict = {n.get("id"): n for n in nodes_dict if isinstance(n, dict)}
                all_output_nodes = [n for n in nodes_dict.values() if "output" in str(n.get("type", "")).lower()]
                matching_outputs = [
                    n for n in all_output_nodes if self.matches_output_node(n, output_id_list, all_output_nodes)
                ]
                matching_modes = {
                    normalize_apply_to((n.get("properties") or {}).get("apply_to", "Selected Lines"))
                    for n in matching_outputs
                }

                generated_lines: List[str] = []
                if len(output_id_list) > 0:
                    from domain.source_metadata import SourceMetadata

                    aeg_parsed = self._aegisub_parsed_provider() if self._aegisub_parsed_provider else None
                    video_x_correct = info.get(
                        "video_x_correct_factor",
                        getattr(aeg_parsed, "video_x_correct_factor", 1.0),
                    )
                    base_source_meta = info.get("source_metadata")
                    if not isinstance(base_source_meta, SourceMetadata):
                        base_source_meta = SourceMetadata.from_dict(info, source_kind="preview")
                    preview_source_meta = base_source_meta.with_override(
                        source_kind="preview",
                        res_x=res_x,
                        res_y=res_y,
                        frame_dur_ms=frame_dur,
                        video_x_correct_factor=video_x_correct,
                    )
                    engine = GraphEngine(
                        graph_data,
                        res_x,
                        res_y,
                        frame_dur,
                        default_audio_source=default_audio,
                        video_x_correct_factor=video_x_correct,
                        source_metadata=preview_source_meta,
                    )
                    engine.target_output_id = output_id_list
                    self._active_preview_engine = engine

                    _last_prog_ts = [0.0]

                    def _report_preview_progress(data: Any) -> None:
                        now_ts = time.perf_counter()
                        is_milestone = False
                        try:
                            pct_chk = int(float(data.get("percent", 0))) if isinstance(data, dict) else int(float(data))
                            is_milestone = pct_chk in (0, 90, 95, 100)
                        except Exception:
                            pass
                        if not is_milestone and (now_ts - _last_prog_ts[0]) < 0.05:
                            return
                        _last_prog_ts[0] = now_ts
                        if isinstance(data, dict):
                            self._event_sink.emit("preview.progress", data)
                        else:
                            try:
                                self._event_sink.emit("preview.progress", int(float(data)))
                            except Exception:
                                pass

                    preview_time_window = None
                    if not for_hardsub and clip_end_sec > clip_start_sec and matching_modes == {"selected"}:
                        preview_time_window = (float(clip_start_ms), float(clip_end_sec * 1000.0))

                    generated_lines = engine.process(
                        dialogues,
                        styles,
                        progress_callback=_report_preview_progress,
                        check_cancel_callback=lambda: self._preview_cancelled or getattr(engine, "is_cancelled", False),
                        preview_time_window=preview_time_window,
                    )
                    self._log(
                        f"GraphEngine targets={output_id_list} (Res {res_x}x{res_y}) produced {len(generated_lines)} lines"
                    )

                    if self._preview_cancelled or getattr(engine, "is_cancelled", False):
                        self._log("generate_preview_ass aborted due to user cancellation.")
                        self._active_preview_engine = None
                        return {"success": False, "cancelled": True}

                output_ass_lines: List[str] = []
                in_events = False
                matched_pos_set = set()
                if len(output_id_list) > 0 and len(generated_lines) > 0 and matching_modes:
                    non_comment_dialogues = [d for d in dialogues if not is_comment_dialogue_item(d)]
                    matched_positions, _ = resolve_target_dialogue_indices(
                        non_comment_dialogues,
                        list(matching_modes),
                        allow_fallback=True,
                    )
                    matched_pos_set = set(matched_positions)

                diag_ord = 0
                has_scaled_bas_line = any(
                    line.strip().lower().startswith("scaledborderandshadow:") for line in base_lines
                )
                has_ycbcr_line = any(line.strip().lower().startswith("ycbcr matrix:") for line in base_lines)
                ycbcr_matrix = info.get("ycbcr_matrix", "None")
                for line in base_lines:
                    line_clean = line.lstrip("\ufeff")
                    if line_clean.startswith("PlayResX:"):
                        output_ass_lines.append(f"PlayResX: {res_x}\n")
                        continue
                    if line_clean.startswith("PlayResY:"):
                        output_ass_lines.append(f"PlayResY: {res_y}\n")
                        if not has_scaled_bas_line:
                            output_ass_lines.append(f"ScaledBorderAndShadow: {'yes' if scaled_bas else 'no'}\n")
                        if not has_ycbcr_line and ycbcr_matrix:
                            output_ass_lines.append(f"YCbCr Matrix: {ycbcr_matrix}\n")
                        continue
                    if line_clean.strip().lower().startswith("scaledborderandshadow:"):
                        output_ass_lines.append(f"ScaledBorderAndShadow: {'yes' if scaled_bas else 'no'}\n")
                        continue
                    if line_clean.strip().startswith("[Events]"):
                        in_events = True
                        output_ass_lines.append(line)
                        continue
                    if not in_events:
                        output_ass_lines.append(line)
                    else:
                        stripped_line = line_clean.strip()
                        is_comm = stripped_line.startswith("Comment:") or stripped_line.startswith("Comment :")
                        is_diag = stripped_line.startswith("Dialogue:") or stripped_line.startswith("Dialogue :")
                        if is_diag:
                            fields = line_clean.split(",", 9)
                            eff_val = fields[8].strip().lower() if len(fields) >= 9 else ""
                            if eff_val == "pyxis_fx":
                                output_ass_lines.append(self.shift_ass_line(line, shift_amount))
                            else:
                                should_comment = diag_ord in matched_pos_set
                                diag_ord += 1
                                if should_comment and len(output_id_list) > 0 and len(generated_lines) > 0:
                                    colon_idx = line_clean.find(":")
                                    comment_line = "Comment:" + line_clean[colon_idx + 1 :]
                                    output_ass_lines.append(self.shift_ass_line(comment_line, shift_amount))
                                else:
                                    output_ass_lines.append(self.shift_ass_line(line, shift_amount))
                        elif is_comm:
                            output_ass_lines.append(self.shift_ass_line(line, shift_amount))
                        else:
                            output_ass_lines.append(line)

                if len(generated_lines) > 0:
                    for g_line in generated_lines:
                        output_ass_lines.append(self.shift_ass_line(g_line, shift_amount))

                full_ass_content = "".join(output_ass_lines)
            else:
                self._log("ass_path missing and no in-memory dialogues/styles!")
                full_ass_content = ""

            clip_end_ms = (
                int(round(clip_end_sec * 1000))
                if clip_end_sec > 0
                else (clip_start_ms + int(round(clip_duration_sec * 1000)))
            )
            if not for_hardsub and full_ass_content:
                self._last_preview_ass_content = full_ass_content
                self._last_preview_ass_info = {
                    "res_x": res_x,
                    "res_y": res_y,
                    "fps": info.get("fps", 23.976),
                    "frame_dur": frame_dur,
                    "clip_start_ms": clip_start_ms,
                    "clip_end_ms": clip_end_ms,
                    "clip_start_sec": clip_start_sec,
                    "clip_end_sec": clip_end_sec,
                    "clip_duration_sec": clip_duration_sec,
                    "source": source,
                    "target_output_id": output_id_list,
                }

            self._log(
                f"generate_preview_ass finished, total ASS length: {len(full_ass_content)}, window: {clip_start_sec:.2f}s..{clip_end_sec:.2f}s"
            )
            return {
                "success": True,
                "content": full_ass_content,
                "clip_start_sec": clip_start_sec,
                "clip_end_sec": clip_end_sec,
                "clip_duration_sec": clip_duration_sec,
                "clip_start_ms": clip_start_ms,
                "clip_end_ms": clip_end_ms,
            }
        except Exception as err:
            self._log(f"[Pyxis Error in generate_preview_ass] {err}")
            return {"success": False, "error": str(err)}
        finally:
            self._active_preview_engine = None

    def render_preview_hardsub_to_path(
        self,
        payload: Any,
        save_path: Optional[str],
        target_output_id: Any = None,
        out_filename: Optional[str] = None,
        source: str = "base",
        base_ass_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Render an exported MP4 video clip with burned-in hardsub subtitles into save_path."""
        try:
            if not save_path:
                return {"success": False, "cancelled": True, "message": "Rendering cancelled by user"}

            info = (
                self._preview_info_provider(source, target_output_id, payload)
                if self._preview_info_provider is not None
                else {}
            )
            output_tag = (
                f"multi_{len(target_output_id)}" if isinstance(target_output_id, list) else (target_output_id or "dummy")
            )
            ass_filename = f"preview_dummy_{output_tag}.ass"
            gen_res = self.generate_preview_ass(
                payload,
                target_output_id=target_output_id,
                out_filename=ass_filename,
                source=source,
                for_hardsub=True,
            )

            pyxis_dir = self._user_data_dir_provider()
            temp_dir = os.path.join(pyxis_dir, "temp")
            os.makedirs(temp_dir, exist_ok=True)
            preview_ass_path = os.path.join(temp_dir, ass_filename)

            if isinstance(gen_res, dict) and gen_res.get("content"):
                with open(preview_ass_path, "w", encoding="utf-8") as f:
                    f.write(gen_res["content"])

            ffmpeg_exe = self._ffmpeg_finder() if self._ffmpeg_finder is not None else "ffmpeg"
            if not os.path.isfile(ffmpeg_exe) and not shutil.which(ffmpeg_exe):
                return {"success": False, "error": "FFmpeg executable not found. Please download or install FFmpeg."}

            res_x = int(info.get("res_x", 1280))
            res_y = int(info.get("res_y", 720))
            res_x = max(2, res_x - (res_x % 2))
            res_y = max(2, res_y - (res_y % 2))
            fps = float(info.get("fps") or 23.976)
            clip_start_sec = float(info.get("clip_start_sec", 0.0))
            clip_dur_sec = float(info.get("clip_duration_sec", 15.0))
            real_video = info.get("real_video_file")
            real_audio = info.get("real_audio_file")
            dummy_info = info.get("dummy_info") or {}
            color_hex = str(dummy_info.get("color_hex") or "969696").lower()

            fonts_dir_param = ""
            ass_base = base_ass_path or info.get("base_ass_path")
            if ass_base and os.path.exists(ass_base):
                script_dir = os.path.dirname(os.path.abspath(ass_base))
                candidate_fonts = os.path.join(script_dir, "fonts")
                if os.path.isdir(candidate_fonts):
                    f_clean = candidate_fonts.replace("\\", "/")
                    fonts_dir_param = f":fontsdir='{f_clean}'"
                elif os.path.isdir(script_dir):
                    f_clean = script_dir.replace("\\", "/")
                    fonts_dir_param = f":fontsdir='{f_clean}'"

            sub_filter = f"subtitles='{ass_filename}'{fonts_dir_param}"
            if self._h264_encoder_detector is not None:
                enc_name, enc_args = self._h264_encoder_detector(ffmpeg_exe)
            else:
                enc_name, enc_args = (
                    "libx264",
                    ["-c:v", "libx264", "-preset", "medium", "-crf", "15", "-tune", "animation", "-pix_fmt", "yuv420p"],
                )

            def _build_cmd(v_encoder_args: List[str]) -> List[str]:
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
                        "-vf",
                        sub_filter,
                        *v_encoder_args,
                        "-c:a",
                        "aac",
                        "-b:a",
                        "192k",
                        "-movflags",
                        "+faststart",
                        save_path,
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
                        "-vf",
                        sub_filter,
                        *v_encoder_args,
                        "-c:a",
                        "aac",
                        "-b:a",
                        "192k",
                        "-shortest",
                        "-movflags",
                        "+faststart",
                        save_path,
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
                        "-vf",
                        sub_filter,
                        *v_encoder_args,
                        "-c:a",
                        "aac",
                        "-b:a",
                        "192k",
                        "-shortest",
                        "-movflags",
                        "+faststart",
                        save_path,
                    ]
                return [
                    ffmpeg_exe,
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    f"color=c=0x{color_hex}:s={res_x}x{res_y}:r={fps:.3f}:d={clip_dur_sec:.3f}",
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=r=44100:cl=stereo",
                    "-vf",
                    sub_filter,
                    *v_encoder_args,
                    "-c:a",
                    "aac",
                    "-b:a",
                    "64k",
                    "-shortest",
                    "-movflags",
                    "+faststart",
                    save_path,
                ]

            cmd = _build_cmd(enc_args)
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0
            proc = subprocess.run(
                cmd,
                cwd=temp_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=creationflags,
            )

            if proc.returncode != 0 and enc_name != "libx264":
                print(
                    f"[Pyxis FFmpeg] Hardware encoder '{enc_name}' failed during Hardsub export ({proc.stderr[-180:] if proc.stderr else ''}). Retrying with libx264 CPU...",
                    flush=True,
                )
                cpu_enc_args = [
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
                ]
                fallback_cmd = _build_cmd(cpu_enc_args)
                proc = subprocess.run(
                    fallback_cmd,
                    cwd=temp_dir,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    creationflags=creationflags,
                )

            if proc.returncode != 0:
                err_msg = proc.stderr[-400:] if proc.stderr else f"Exit code {proc.returncode}"
                print(f"[Pyxis FFmpeg Hardsub Error] code {proc.returncode}:\n{proc.stderr}", flush=True)
                return {"success": False, "error": f"FFmpeg error: {err_msg}"}

            with open(save_path, "rb") as f:
                encoded = base64.b64encode(f.read()).decode("utf-8")

            return {
                "success": True,
                "saved_path": save_path,
                "data_url": f"data:video/mp4;base64,{encoded}",
            }
        except Exception as err:
            print(f"[Pyxis Error in render_preview_hardsub] {err}", flush=True)
            return {"success": False, "error": str(err)}
