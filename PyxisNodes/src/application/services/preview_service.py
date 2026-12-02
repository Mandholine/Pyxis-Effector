# -*- coding: utf-8 -*-
"""Preview ASS generation, Aegisub source caching/prewarming, preview base management, and hardsub rendering."""

import json
import os
import re
import subprocess
import sys
import traceback
import webview
from paths import get_user_data_dir
from infrastructure.filesystem import to_int_or_default as _to_int_or_default


class PreviewServiceMixin:
    """Preview ASS generation, Aegisub source caching/prewarming, preview base management, and hardsub rendering."""

    @staticmethod
    def _shift_ass_timestamp(time_str: str, shift_ms: int) -> str:
        """Subtracts a millisecond offset from an ASS timestamp string (`H:MM:SS.cs`).

        Args:
            time_str (str): Formatted ASS timestamp.
            shift_ms (int): Milliseconds to subtract (clamped to zero).

        Returns:
            str: Shifted ASS timestamp string in `H:MM:SS.cs` format.
        """
        if not time_str:
            return "0:00:00.00"
        orig_ms = PreviewServiceMixin._parse_ass_time(time_str)
        shifted_ms = max(0, orig_ms - shift_ms)
        cs = (shifted_ms % 1000) // 10
        total_s = shifted_ms // 1000
        s = total_s % 60
        total_m = total_s // 60
        m = total_m % 60
        h = total_m // 60
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

    @classmethod
    def _shift_ass_line(cls, line_str: str, shift_ms: int) -> str:
        """Adjusts Start and End timestamps of a Dialogue or Comment ASS line.

        Parses the comma-delimited fields of the line and shifts indices 1 (Start)
        and 2 (End) backwards by `shift_ms` milliseconds for sub-clip audio/video sync.

        Args:
            line_str (str): Raw ASS Dialogue or Comment line.
            shift_ms (int): Millisecond offset to shift.

        Returns:
            str: Line string with shifted Start and End timestamps.
        """
        if not shift_ms or shift_ms <= 0:
            return line_str
        line_clean = line_str.lstrip('\ufeff')
        has_newline = line_str.endswith('\n')
        line_stripped = line_clean.rstrip('\r\n')

        is_dialogue = line_stripped.startswith("Dialogue:") or line_stripped.startswith("Dialogue :")
        is_comment = line_stripped.startswith("Comment:") or line_stripped.startswith("Comment :")
        if not (is_dialogue or is_comment):
            return line_str

        prefix = "Dialogue: " if is_dialogue else "Comment: "
        colon_pos = line_stripped.find(":")
        if colon_pos == -1:
            return line_str

        content = line_stripped[colon_pos + 1:].strip()
        fields = content.split(",", 9)
        if len(fields) >= 10:
            fields[1] = cls._shift_ass_timestamp(fields[1].strip(), shift_ms)
            fields[2] = cls._shift_ass_timestamp(fields[2].strip(), shift_ms)
            res = prefix + ",".join(fields)
            return (res + "\n") if has_newline else res
        return line_str

    def _matches_output_node(self, node, target_ids, all_output_nodes=None):
        """Evaluates whether an Output node matches the targeted output filter list.

        Checks node identifiers across multiple representations: literal node ID,
        integer ID, node title, property `output_id`, widget `queue_id`, or 1-based
        index within the ordered list of all Output nodes.

        Args:
            node (dict[str, Any]): Node data dictionary from the graph.
            target_ids (list | tuple | set | str | int | None): Target output criteria.
                If None or containing wildcard ('all', '*'), matches any output node.
            all_output_nodes (list[dict[str, Any]] | None, optional): Full list of
                Output nodes in the graph for index-based matching. Defaults to None.

        Returns:
            bool: True if the node satisfies the target criteria, False otherwise.
        """
        if not node:
            return False
        n_type = str(node.get('type', '')).lower()
        if 'output' not in n_type:
            return False

        if target_ids is None:
            return True

        if isinstance(target_ids, (list, tuple, set)):
            target_strs = set()
            for x in target_ids:
                if x is not None:
                    for s in str(x).split(','):
                        s_c = s.strip()
                        if s_c:
                            target_strs.add(s_c)
        else:
            target_strs = set(s.strip() for s in str(target_ids).split(',') if s.strip())

        if not target_strs:
            return False

        if any(x.lower() in ('all', '*', 'all_outputs') for x in target_strs):
            return True

        nid_str = str(node.get('id', ''))
        nid_int = node.get('id')
        node_title = str(node.get('title') or '').strip()
        props = node.get('properties', {}) or {}
        out_id = str(props.get('output_id') or '').strip()
        queue_id = str(props.get('queue_id') or props.get('Queue ID') or props.get('Queue_ID') or '').strip()
        if not queue_id and isinstance(node.get('widgets'), list):
            for w in node.get('widgets'):
                if isinstance(w, dict) and str(w.get('property') or w.get('name') or '').lower() in ('queue_id', 'queue id', 'output_id'):
                    w_val = str(w.get('value') or '').strip()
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
        if 'default' in (x.lower() for x in target_strs) and (not out_id or out_id.lower() == 'default'):
            return True

        if all_output_nodes and node in all_output_nodes:
            idx_1based = all_output_nodes.index(node) + 1
            if (str(idx_1based) in target_strs or 
                idx_1based in numeric_targets or 
                f"Output {idx_1based}" in target_strs or 
                f"Output_{idx_1based}" in target_strs or
                f"Output {idx_1based}".lower() in (x.lower() for x in target_strs) or 
                f"Output_{idx_1based}".lower() in (x.lower() for x in target_strs)):
                return True

        return False

    def _resolve_window_outputs(self, payload=None, target_output_id=None):
        """Resolve the Output nodes that govern playback window bounds.

        Returns matched targeted Output nodes when available. When a Previewer
        has no connected/targeted Outputs, falls back to the first Output node
        in graph order so the preview window mirrors Output 1 while applying no
        effects on Refresh.
        """
        target_ids = []
        if isinstance(target_output_id, (list, tuple, set)):
            for x in target_output_id:
                if x is not None:
                    for part in str(x).split(','):
                        s_clean = part.strip()
                        if s_clean:
                            target_ids.append(s_clean)
        elif target_output_id is not None:
            for part in str(target_output_id).split(','):
                s_clean = part.strip()
                if s_clean:
                    target_ids.append(s_clean)

        if not payload:
            try:
                s_json = self.get_session_graph()
                if s_json:
                    import json
                    payload = json.loads(s_json)
            except Exception:
                payload = None

        graph_data = self._normalize_graph(payload) if payload else {}
        nodes_dict = graph_data.get("nodes", {}) if isinstance(graph_data, dict) else {}
        if isinstance(nodes_dict, list):
            nodes_dict = {n.get("id"): n for n in nodes_dict if isinstance(n, dict)}

        all_output_nodes = [n for n in nodes_dict.values() if 'output' in str(n.get('type', '')).lower()]
        matching_outputs = [n for n in all_output_nodes if self._matches_output_node(n, target_ids, all_output_nodes)]
        if not matching_outputs and all_output_nodes:
            matching_outputs = [all_output_nodes[0]]
        return matching_outputs, target_ids, all_output_nodes, graph_data

    def _compute_output_scope_signature(self, payload=None, target_output_id=None):
        """Return a stable signature capturing targeted Output apply_to modes for cache validation."""
        from node_engine import normalize_apply_to
        window_outputs, target_ids, _all_out, _gdata = self._resolve_window_outputs(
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

    def _calculate_effective_dialogue_range(self, dialogues, payload=None, target_output_id=None):
        """Computes the effective millisecond start/end window for subtitle preview and rendering.

        Resolves non-comment target lines across active Output nodes (taking the union across
        connected Outputs so wider scopes such as `All Lines` or `Style Lines` expand the
        playback window) and adds a 2.0-second margin before and after.

        Args:
            dialogues (list): List of parsed ASS dialogue objects or dictionaries.
            payload (dict | None, optional): Graph topology payload. Defaults to None.
            target_output_id (list | str | int | None, optional): Filter criteria for Output nodes.

        Returns:
            tuple[int, int, float, float, float, int]: A 6-tuple containing:
                `(min_start_ms, max_end_ms, clip_start_sec, clip_end_sec, clip_duration_sec, clip_start_ms)`.
        """
        if not dialogues:
            return 0, 15000, 0.0, 15.0, 15.0, 0

        from node_engine import normalize_apply_to, resolve_target_dialogue_indices

        window_outputs, _tids, _all_out, _gdata = self._resolve_window_outputs(
            payload=payload, target_output_id=target_output_id
        )
        modes = [
            normalize_apply_to((n.get('properties') or {}).get('apply_to', 'Selected Lines'))
            for n in window_outputs
        ] or ['selected']

        matched_indices, _style_set = resolve_target_dialogue_indices(dialogues, modes, allow_fallback=True)

        starts = []
        ends = []
        for idx in matched_indices:
            d = dialogues[idx]
            st = None
            et = None
            if isinstance(d, dict):
                st = d.get('start_time')
                et = d.get('end_time')
                if (st is None or et is None) and 'raw' in d:
                    raw_str = str(d.get('raw', '')).strip()
                    if raw_str.startswith('Dialogue:') or raw_str.startswith('Dialogue :'):
                        fields = raw_str.split(',', 9)
                        if len(fields) >= 3:
                            if st is None:
                                st = self._parse_ass_time(fields[1])
                            if et is None:
                                et = self._parse_ass_time(fields[2])
            elif hasattr(d, 'start_time') and hasattr(d, 'end_time'):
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

    def _get_aegisub_source_lock(self):
        lock = getattr(self, "_aegisub_source_lock", None)
        if lock is None:
            import threading
            lock = threading.RLock()
            self._aegisub_source_lock = lock
        return lock

    def _get_aegisub_prewarm_lock(self):
        lock = getattr(self, "_aegisub_prewarm_lock", None)
        if lock is None:
            import threading
            lock = threading.Lock()
            self._aegisub_prewarm_lock = lock
        return lock

    def invalidate_aegisub_cache(self):
        """Invalidates all cached Aegisub project state, parsed dialogues, and telemetry results.

        Clears file hashes, cached parsed models, temporary file paths, last generated preview
        ASS content, and resets the in-memory `GLOBAL_TELEMETRY_MANAGER` state.
        """
        with self._get_aegisub_source_lock():
            self._cached_aegisub_info = None
            self._cached_aegisub_parsed = None
            self._aegisub_temp_hash = None
            self._aegisub_temp_stat = None
            self._aegisub_temp_mtime = None
            self._aegisub_temp_path = None
            self._aegisub_target_output_id = None
            self._aegisub_prewarm_key = None
            if hasattr(self, "_cached_fonts_map"):
                self._cached_fonts_map.clear()
            self._last_preview_ass_content = None
            self._last_preview_ass_info = None
            try:
                from ass_telemetry_engine import GLOBAL_TELEMETRY_MANAGER
                GLOBAL_TELEMETRY_MANAGER.clear_last_result()
            except Exception:
                pass

    def prewarm_aegisub_preview(self):
        """Asynchronously pre-parses and probes Aegisub media metadata in a daemon thread.

        Avoids cold-start FFprobe and ASS parsing latency on the first switch from `base`
        to `aegisub`, without triggering heavy remux/transcode operations eagerly.

        Returns:
            bool: True if a background prewarm thread was started, False if skipped.
        """
        if not self.temp_ass or not os.path.isfile(self.temp_ass):
            return False
        try:
            abs_path = os.path.abspath(self.temp_ass)
            st = os.stat(abs_path)
            prewarm_key = (abs_path, st.st_mtime_ns, st.st_size)
        except OSError:
            return False

        with self._get_aegisub_prewarm_lock():
            if getattr(self, "_aegisub_prewarm_key", None) == prewarm_key:
                return False
            self._aegisub_prewarm_key = prewarm_key

        def _worker():
            try:
                self._load_and_cache_aegisub_source()
            except Exception as err:
                print(f"[Pyxis Prewarm Warning] {err}", flush=True)

        import threading
        t = threading.Thread(target=_worker, name="pyxis-aegisub-prewarm", daemon=True)
        t.start()
        return True

    def _load_and_cache_aegisub_source(self, payload=None, target_output_id=None, force_reload=False):
        """Parses and caches the active Aegisub ASS subtitle project with stat and SHA-256 fingerprinting.

        Reads `self.temp_ass` via `ASSParser`, resolving script video/audio files, effective
        dialogue ranges, primary font family and sizes, and probes detailed media metadata
        via FFmpeg. Caches the result dictionary in `_cached_aegisub_info`.

        Args:
            payload (dict | None, optional): Graph topology for Output node resolution. Defaults to None.
            target_output_id (list | str | int | None, optional): Targeted Output node IDs. Defaults to None.
            force_reload (bool, optional): Force re-parsing even if stat/SHA-256 hash matches. Defaults to False.

        Returns:
            dict[str, Any]: Project information dictionary containing styles, dialogues, resolution,
                frame rates, media paths, and clip time windows.
        """
        if not self.temp_ass or not os.path.isfile(self.temp_ass):
            return {"has_aegisub": False, "source": "aegisub"}

        with self._get_aegisub_source_lock():
            try:
                current_path = os.path.abspath(self.temp_ass)
                st = os.stat(current_path)
                current_mtime = st.st_mtime
                current_stat = (current_path, st.st_mtime_ns, st.st_size)
                scope_sig = self._compute_output_scope_signature(payload=payload, target_output_id=target_output_id)

                cached_info = getattr(self, '_cached_aegisub_info', None)
                cached_scope = getattr(self, '_aegisub_scope_sig', None)
                if (
                    not force_reload
                    and cached_info
                    and getattr(self, '_aegisub_temp_stat', None) == current_stat
                    and cached_scope == scope_sig
                ):
                    return cached_info

                import hashlib
                with open(current_path, "rb") as fp:
                    current_hash = hashlib.sha256(fp.read()).hexdigest()

                cached_hash = getattr(self, '_aegisub_temp_hash', None)
                cached_path = getattr(self, '_aegisub_temp_path', None)

                # Instant fast-path return when project content, file path, and Output scope match
                if not force_reload and cached_info and cached_hash == current_hash and cached_path == current_path and cached_scope == scope_sig:
                    self._aegisub_temp_stat = current_stat
                    return cached_info

                parsed_cached = getattr(self, '_cached_aegisub_parsed', None)
                if force_reload or not parsed_cached or cached_hash != current_hash or cached_path != current_path:
                    from ass_parser import ASSParser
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

                styles, dialogues, res_x, res_y, frame_dur = parsed.styles, parsed.dialogues, parsed.res_x, parsed.res_y, parsed.frame_dur
                scaled_border_and_shadow = getattr(parsed, 'scaled_border_and_shadow', True)

                video_file = getattr(parsed, 'video_file', '')
                audio_file = getattr(parsed, 'audio_file', '')
                is_dummy_video = getattr(parsed, 'is_dummy_video', False)
                is_dummy_audio = getattr(parsed, 'is_dummy_audio', False)
                dummy_info = getattr(parsed, 'dummy_info', {}) or {}
                fps = dummy_info.get("fps") or (1000.0 / frame_dur if frame_dur > 0 else 23.976)

                script_file = getattr(parsed, 'script_file', None)
                real_video = None
                if not is_dummy_video:
                    real_video = self._clean_and_resolve_media_path(video_file, self.temp_ass, script_file=script_file)
                    if not real_video:
                        real_video = self._get_aegisub_mru_media()

                real_audio = None
                if not is_dummy_audio:
                    real_audio = self._clean_and_resolve_media_path(audio_file, self.temp_ass, script_file=script_file)
                    if not real_audio and real_video:
                        real_audio = real_video

                if not real_audio and real_video:
                    real_audio = real_video

                min_start_ms, max_end_ms, clip_start_sec, clip_end_sec, clip_duration_sec, clip_start_ms = self._calculate_effective_dialogue_range(
                    dialogues, payload=payload, target_output_id=target_output_id
                )

                primary_font_name = "Arial"
                primary_font_size = 65
                target_style_name = None
                if dialogues:
                    from node_engine import resolve_first_style_in_order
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

                info_dict = {
                    "source": "aegisub",
                    "has_aegisub": True,
                    "path": self.temp_ass,
                    "res_x": res_x,
                    "res_y": res_y,
                    "scaled_border_and_shadow": scaled_border_and_shadow,
                    "ycbcr_matrix": getattr(parsed, 'ycbcr_matrix', 'None'),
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
                    "video_x_correct_factor": getattr(parsed, 'video_x_correct_factor', 1.0),
                }

                info_dict["clip_path"] = real_video or real_audio or None

                dummy_sig = tuple((str(k), repr(v)) for k, v in sorted(dummy_info.items())) if (is_dummy_video and dummy_info) else None
                media_sig = (real_video, real_audio, dummy_sig, round(float(fps), 3), res_x, res_y)
                if (
                    not force_reload
                    and cached_info
                    and getattr(self, '_aegisub_media_sig', None) == media_sig
                    and cached_info.get("media_meta")
                ):
                    info_dict["media_meta"] = dict(cached_info["media_meta"])
                else:
                    info_dict["media_meta"] = self._probe_media_metadata(
                        video_file=real_video,
                        audio_file=real_audio,
                        dummy_info=dummy_info if is_dummy_video else None,
                        default_fps=fps,
                        res_x=res_x,
                        res_y=res_y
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
                # Unified media containers: video and audio remain integrated in a single MP4 stream
                # via _ensure_browser_compatible_media when audio requires transcoding, preventing demuxer stalls.
                info_dict["is_audio_decoupled"] = False

                self._cached_aegisub_info = info_dict
                self._aegisub_target_output_id = str(target_output_id)
                self._aegisub_scope_sig = scope_sig
                self._aegisub_media_sig = media_sig
                return info_dict
            except Exception as e:
                print(f"[Pyxis Error in _load_and_cache_aegisub_source] {e}", flush=True)
                return {"has_aegisub": False, "source": "aegisub"}

    def _resolve_preview_video_url_from_info(self, info):
        """Resolves the HTTP streaming video URL directly from a pre-resolved preview info dict."""
        if not isinstance(info, dict):
            return self._ensure_fallback_dummy_url()
        user_video = info.get("real_video_file")
        if user_video and os.path.exists(user_video):
            meta = info.get("media_meta") or {}
            target_video = self._ensure_browser_compatible_media(
                video_file=user_video,
                audio_file=info.get("real_audio_file"),
                media_meta=meta
            )
            if not target_video:
                return ""
            return self._build_media_file_url(target_video)

        user_audio = info.get("real_audio_file")
        if user_audio and os.path.exists(user_audio):
            target_audio = self._ensure_browser_compatible_audio(
                audio_file=user_audio,
                media_meta=info.get("media_meta")
            ) or user_audio
            return self._build_media_file_url(target_audio)

        clip_path = info.get("clip_path") or self._ensure_preview_media_clip(info)
        if clip_path and os.path.exists(clip_path) and self._is_valid_mp4(clip_path):
            return self._build_media_file_url(clip_path)
        return self._ensure_fallback_dummy_url()

    def _resolve_preview_audio_url_from_info(self, info):
        """Resolves a decoupled audio URL from `info` only when audio is not unified in the video stream."""
        if not isinstance(info, dict):
            return ""
        user_video = info.get("real_video_file")
        user_audio = info.get("real_audio_file")
        if user_video and os.path.exists(user_video):
            if not user_audio or os.path.normcase(os.path.abspath(user_audio)) == os.path.normcase(os.path.abspath(user_video)):
                return ""
        if user_audio and os.path.exists(user_audio):
            target_audio = self._ensure_browser_compatible_audio(
                audio_file=user_audio,
                media_meta=info.get("media_meta")
            ) or user_audio
            return self._build_media_file_url(target_audio)
        return ""

    def get_preview_video_data_url(self, source="base", target_output_id=None, payload=None):
        """Resolves the streaming HTTP URL for the preview video.

        Attempts direct byte streaming via HTTP 206 Partial Content for local video files,
        remuxes incompatible audio into an integrated MP4 when required, or serves the cached
        synthetic MP4 preview clip.

        Args:
            source (str, optional): Media source ("aegisub" or "base"). Defaults to "base".
            target_output_id (list | str | int | None, optional): Filter criteria for Output nodes.
            payload (dict | None, optional): Graph topology for timeline evaluation.

        Returns:
            str: Daemon HTTP streaming URL for the video resource.
        """
        self._preview_cancelled = False
        try:
            info = self.get_preview_info(source=source, target_output_id=target_output_id, payload=payload)
            return self._resolve_preview_video_url_from_info(info)
        except Exception as e:
            print(f"[Pyxis Error getting preview video URL] {e}", flush=True)
        return self._ensure_fallback_dummy_url()

    def get_preview_audio_data_url(self, source="base", target_output_id=None, payload=None):
        """Resolves the streaming HTTP URL for the preview audio track.

        Args:
            source (str, optional): Media source ("aegisub" or "base"). Defaults to "base".
            target_output_id (list | str | int | None, optional): Filter criteria for Output nodes.
            payload (dict | None, optional): Graph topology for timeline evaluation.

        Returns:
            str: Daemon HTTP streaming URL for the audio resource, or empty string.
        """
        try:
            info = self.get_preview_info(source=source, target_output_id=target_output_id, payload=payload)
            return self._resolve_preview_audio_url_from_info(info)
        except Exception as e:
            print(f"[Pyxis Error getting preview audio URL] {e}", flush=True)
        return ""

    def get_preview_source_bundle(self, source="base", target_output_id=None, payload=None, last_fonts_hash=None):
        """Atomically resolves preview metadata, media URLs, font map, and initial ASS script.

        Eliminates redundant IPC round-trips and repeated `get_preview_info` evaluations during
        source switching. Omits `fonts_map` when the client's `last_fonts_hash` already matches.

        Args:
            source (str, optional): Target source ('base' or 'aegisub'). Defaults to 'base'.
            target_output_id (list | str | int | None, optional): Filter criteria for Output nodes.
            payload (dict | None, optional): Serialised graph topology payload.
            last_fonts_hash (str | None, optional): Previously injected font cache signature.

        Returns:
            dict[str, Any]: Bundled source descriptors containing `info`, `video_url`, `audio_url`,
                `fonts_map`, `fonts_hash`, `base_ass`, and `cancelled`.
        """
        self._preview_cancelled = False
        try:
            info = self.get_preview_info(source=source, target_output_id=target_output_id, payload=payload)
            effective_source = str((info or {}).get("source") or source or "base")
            video_url = self._resolve_preview_video_url_from_info(info)
            if self._preview_cancelled or not video_url:
                return {
                    "info": info,
                    "video_url": "",
                    "audio_url": "",
                    "fonts_map": None,
                    "fonts_hash": None,
                    "base_ass": "",
                    "cancelled": bool(self._preview_cancelled),
                }
            audio_url = self._resolve_preview_audio_url_from_info(info)
            fonts_map, fonts_hash = self._resolve_preview_fonts_from_info(info, source=effective_source)
            if last_fonts_hash and fonts_hash and last_fonts_hash == fonts_hash:
                fonts_map = None
            base_ass = self._resolve_initial_ass_from_info(info, source=effective_source)
            return {
                "info": info,
                "video_url": video_url,
                "audio_url": audio_url,
                "fonts_map": fonts_map,
                "fonts_hash": fonts_hash,
                "base_ass": base_ass,
                "cancelled": bool(self._preview_cancelled),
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
                "cancelled": bool(getattr(self, "_preview_cancelled", False)),
            }

    def get_preview_info(self, source="base", target_output_id=None, payload=None):
        """Compiles complete runtime preview parameters, styles, dialogues, and media paths.

        Dispatches between Aegisub live project data (`source="aegisub"`) and standalone
        offline template data (`source="base"`). Injects resolution, aspect ratio, styles,
        dialogues, effective timing bounds, resolved media paths, and probed stream metadata.

        Args:
            source (str, optional): Target source mode ("aegisub" or "base"). Defaults to "base".
            target_output_id (list | str | int | None, optional): Filter criteria for Output nodes.
            payload (dict | None, optional): Graph topology for timeline evaluation.

        Returns:
            dict[str, Any]: Comprehensive preview configuration dictionary consumed by
                ArtPlayer / JASSUB WebAssembly player and backend rendering pipelines.
        """
        has_aegisub = bool(self.temp_ass and os.path.isfile(self.temp_ass))
        if str(source).lower() == "aegisub" and has_aegisub:
            info = self._load_and_cache_aegisub_source(payload=payload, target_output_id=target_output_id)
            if info.get("has_aegisub"):
                info["has_aegisub"] = True
                if "media_meta" not in info:
                    info["media_meta"] = self._probe_media_metadata(
                        video_file=info.get("real_video_file"),
                        audio_file=info.get("real_audio_file"),
                        dummy_info=info.get("dummy_info"),
                        default_fps=info.get("fps", 23.976),
                        res_x=info.get("res_x", 1280),
                        res_y=info.get("res_y", 720)
                    )
                return info

        info = self._load_and_cache_preview_base()
        info["has_aegisub"] = has_aegisub
        info["source"] = "base"
        res_x = info.get("res_x", 1280)
        res_y = info.get("res_y", 720)
        aspect = info.get("aspect_ratio") or ((res_x / res_y) if res_y > 0 else (16 / 9))
        meta = info.get("media_meta") or self._probe_media_metadata(
            video_file=info.get("real_video_file"),
            audio_file=info.get("real_audio_file"),
            dummy_info=info.get("dummy_info"),
            default_fps=info.get("fps", 23.976),
            res_x=res_x,
            res_y=res_y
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
        if dialogues:
            min_start_ms, max_end_ms, clip_start_sec, clip_end_sec, clip_duration_sec, clip_start_ms = self._calculate_effective_dialogue_range(
                dialogues, payload=payload, target_output_id=target_output_id
            )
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
            "video_x_correct_factor": info.get("video_x_correct_factor", 1.0)
        }

    def _get_temp_dir(self):
        """Resolves and creates the user-level temporary directory for PyxisNodes."""
        temp_dir = os.path.join(get_user_data_dir(), "temp")
        os.makedirs(temp_dir, exist_ok=True)
        return temp_dir

    def invalidate_preview_base_cache(self):
        """Invalidates in-memory caches and telemetry buffers for the base preview subtitle file.

        Clears cached parsed structures, SHA-256 content hashes, previous ASS payloads, and resets
        the global libass telemetry manager cache to force a re-evaluation on next access.
        """
        self._cached_preview_base_info = None
        self._preview_base_hash = None
        self._preview_base_stat = None
        if hasattr(self, "_cached_fonts_map"):
            self._cached_fonts_map.clear()
        self._last_preview_ass_content = None
        self._last_preview_ass_info = None
        try:
            from ass_telemetry_engine import GLOBAL_TELEMETRY_MANAGER
            GLOBAL_TELEMETRY_MANAGER.clear_last_result()
        except Exception:
            pass

    def ensure_preview_base_ass(self):
        """Ensures the existence of preview_base.ass in the user application data directory.

        Verifies `%APPDATA%/PyxisNodes/preview_base.ass`. If absent, copies the distribution master
        template from the application repository while preserving existing user customisations.

        Returns:
            str | None: Absolute path to the user preview_base.ass file, or None on failure.
        """
        try:
            pyxis_user_dir = get_user_data_dir()
            os.makedirs(pyxis_user_dir, exist_ok=True)
            user_base_path = os.path.join(pyxis_user_dir, "preview_base.ass")
            try:
                from paths import PREVIEW_BASE_ASS
                master_path = PREVIEW_BASE_ASS
            except Exception:
                master_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "preview_base.ass")
                if not os.path.exists(master_path):
                    master_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "preview_base.ass")

            if os.path.exists(user_base_path):
                return user_base_path
            elif os.path.exists(master_path):
                import shutil
                shutil.copyfile(master_path, user_base_path)
                print(f"[Pyxis] Initial copy created for preview_base.ass master -> {user_base_path}", flush=True)
                return user_base_path
        except Exception as e:
            print(f"[Pyxis Error in ensure_preview_base_ass] {e}", flush=True)
        return None

    @staticmethod
    def _parse_ass_time(t_str: str) -> int:
        """Parses an Advanced SubStation Alpha timestamp into total elapsed milliseconds.

        Converts the standard ASS time format (H:MM:SS.CS or H:MM:SS.MS) into an absolute
        integer millisecond offset.

        Args:
            t_str (str): ASS timestamp string representation (e.g. '0:01:23.45').

        Returns:
            int: Total time in milliseconds, or 0 if malformed or empty.
        """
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
                ms = cs * 10 if len(sec_parts[1]) == 2 else int(sec_parts[1])
                return (h * 3600 + m * 60 + s) * 1000 + ms
        except Exception:
            pass
        return 0

    def _load_and_cache_preview_base(self, force_reload=False):
        """Parses preview_base.ass and caches structural metadata with stat and SHA-256 validation.

        Uses `(abspath, mtime_ns, size)` as a fast-path before reading and hashing the file.
        Extracts ASS header resolutions (PlayResX, PlayResY), styles, dialogues, timing spans,
        referenced media paths, dummy clip specifications, and media stream metadata via FFprobe.

        Args:
            force_reload (bool): If True, bypasses cache comparisons and forces full re-parsing.

        Returns:
            dict[str, Any]: Comprehensive metadata dictionary describing preview base parameters,
            effective clip intervals, dummy video parameters, and media stream properties.
        """
        try:
            user_base_path = self.ensure_preview_base_ass()
            if not user_base_path or not os.path.exists(user_base_path):
                return {"source": "base", "path": None, "res_x": 1280, "res_y": 720, "has_aegisub": False}

            abs_base_path = os.path.abspath(user_base_path)
            st = os.stat(abs_base_path)
            current_stat = (abs_base_path, st.st_mtime_ns, st.st_size)
            cached = getattr(self, '_cached_preview_base_info', None)
            if (not force_reload) and cached and getattr(self, '_preview_base_stat', None) == current_stat:
                return cached

            import hashlib
            with open(abs_base_path, "rb") as fp:
                current_hash = hashlib.sha256(fp.read()).hexdigest()

            cached_hash = getattr(self, '_preview_base_hash', None)
            if (not force_reload) and cached and cached_hash == current_hash:
                self._preview_base_stat = current_stat
                return cached

            self._preview_base_hash = current_hash
            self._preview_base_stat = current_stat
            from ass_parser import ASSParser
            parsed = ASSParser.read_file(abs_base_path)
            if not parsed:
                return {"source": "base", "path": user_base_path, "res_x": 1280, "res_y": 720, "has_aegisub": False}

            styles, dialogues, res_x, res_y, frame_dur = parsed.styles, parsed.dialogues, parsed.res_x, parsed.res_y, parsed.frame_dur
            scaled_border_and_shadow = getattr(parsed, 'scaled_border_and_shadow', True)

            video_file = getattr(parsed, 'video_file', '')
            audio_file = getattr(parsed, 'audio_file', '')
            is_dummy_video = getattr(parsed, 'is_dummy_video', False)
            is_dummy_audio = getattr(parsed, 'is_dummy_audio', False)
            dummy_info = getattr(parsed, 'dummy_info', {}) or {}
            fps = dummy_info.get("fps") or (1000.0 / frame_dur if frame_dur > 0 else 23.976)

            real_video = None
            if not is_dummy_video:
                real_video = self._clean_and_resolve_media_path(video_file, user_base_path)

            real_audio = None
            if not is_dummy_audio:
                real_audio = self._clean_and_resolve_media_path(audio_file, user_base_path)

            if not real_audio and real_video:
                real_audio = real_video

            min_start_ms = 0
            max_end_ms = 15000
            clip_start_sec = 0.0
            clip_end_sec = 15.0
            clip_duration_sec = 15.0
            clip_start_ms = 0
            if dialogues:
                from node_engine import is_vetoed_dialogue_item
                starts = []
                ends = []
                for d in dialogues:
                    if is_vetoed_dialogue_item(d):
                        continue
                    if isinstance(d, dict):
                        if 'start_time' in d and 'end_time' in d:
                            starts.append(d['start_time'])
                            ends.append(d['end_time'])
                        elif 'raw' in d:
                            raw = str(d['raw']).strip()
                            if raw.startswith('Dialogue:') or raw.startswith('Dialogue :'):
                                fields = raw.split(',', 9)
                                if len(fields) >= 3:
                                    starts.append(self._parse_ass_time(fields[1]))
                                    ends.append(self._parse_ass_time(fields[2]))
                    elif hasattr(d, 'start_time') and hasattr(d, 'end_time'):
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

            info_dict = {
                "source": "base",
                "path": user_base_path,
                "res_x": res_x,
                "res_y": res_y,
                "scaled_border_and_shadow": scaled_border_and_shadow,
                "ycbcr_matrix": getattr(parsed, 'ycbcr_matrix', 'None'),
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
                "video_x_correct_factor": getattr(parsed, 'video_x_correct_factor', 1.0),
            }

            info_dict["clip_path"] = real_video or real_audio or None

            info_dict["media_meta"] = self._probe_media_metadata(
                video_file=real_video,
                audio_file=real_audio,
                dummy_info=dummy_info if is_dummy_video else None,
                default_fps=fps,
                res_x=res_x,
                res_y=res_y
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

            self._cached_preview_base_info = info_dict
            print(f"[Pyxis Scan] preview_base.ass loaded: Res={res_x}x{res_y} ({res_x/res_y:.3f}), Dialogues={len(dialogues)}, Clip={info_dict['clip_start_sec']:.2f}s to {info_dict['clip_end_sec']:.2f}s ({info_dict['clip_duration_sec']:.2f}s)", flush=True)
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
            "clip_path": None
        }
        return self._cached_preview_base_info

    def _resolve_initial_ass_from_info(self, info, source="base"):
        """Reads and normalises PlayResX/PlayResY in the initial ASS script from `info`."""
        ass_path = (info or {}).get("path") or (self.ensure_preview_base_ass() if source == "base" else None)
        if ass_path and os.path.exists(ass_path):
            rx, ry = (info or {}).get("res_x", 1280), (info or {}).get("res_y", 720)
            with open(ass_path, "r", encoding="utf-8-sig", errors="ignore") as f:
                lines = f.readlines()
            output = []
            in_events = False
            for line in lines:
                line_clean = line.lstrip('\ufeff')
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

    def get_initial_base_ass(self, source="base", target_output_id=None, payload=None):
        """Retrieves and prepares the raw initial ASS script text for player initialisation.

        Reads the active subtitle source file, synchronises PlayResX and PlayResY declarations with
        effective canvas dimensions, filters out extraneous sections, and returns the normalised
        ASS script content.

        Args:
            source (str): Source subtitle selector ('base' or 'aegisub').
            target_output_id (str | None): Specific Output node identifier in the active graph.
            payload (dict | None): Graph serialisation payload for dialogue node resolution.

        Returns:
            str: Normalised ASS script content as a plain text string.
        """
        try:
            info = self.get_preview_info(source=source, target_output_id=target_output_id, payload=payload)
            return self._resolve_initial_ass_from_info(info, source=source)
        except Exception as e:
            print(f"[Pyxis Error reading initial ASS source={source}] {e}", flush=True)
        return ""

    def cancel_preview_ass(self):
        """Cancels active preview ASS generation and background FFmpeg media processing immediately.

        Signals the active preview `GraphEngine` instance, terminates active FFmpeg processes,
        updates its shared cancel flag, and invokes `abort_global_multiprocessing()` to ensure
        all preview rendering halts promptly.

        Returns:
            dict[str, bool]: Execution status mapping with `success` and `cancelled`.
        """
        print("[Pyxis] Preview cancellation requested by user from UI.", flush=True)
        self.log_player_event("cancel_preview_ass called by user.")
        self._preview_cancelled = True
        self._report_audio_conversion_loading(False)

        proc = getattr(self, '_active_ffmpeg_proc', None)
        if proc and proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass
        self._active_ffmpeg_proc = None

        if getattr(self, '_active_preview_engine', None) is not None:
            self._active_preview_engine.is_cancelled = True
            if getattr(self._active_preview_engine, 'shared_cancel_flag', None) is not None:
                try:
                    self._active_preview_engine.shared_cancel_flag.value = True
                except Exception:
                    pass
        from node_engine import abort_global_multiprocessing
        abort_global_multiprocessing()
        return {"success": True, "cancelled": True}

    def generate_preview_ass(self, payload, target_output_id=None, out_filename="preview_dummy.ass", preview_res_x=None, preview_res_y=None, source="base", for_hardsub=False):
        """Generates an Advanced SubStation Alpha preview script from the current node graph.

        Executes the graph pipeline targeting specified Output nodes, synchronises subtitle
        events with the video clip time span, comments out replaced dialogue lines based on style
        or selection criteria, and shifts timestamps if exporting for hardsub rendering.

        Args:
            payload (dict | str): Serialised graph topology payload from LiteGraph.
            target_output_id (str | list[str] | None): Specific Output node ID(s) to render.
            out_filename (str): Base file name for telemetry and diagnostic logging.
            preview_res_x (int | None): Custom horizontal canvas resolution override.
            preview_res_y (int | None): Custom vertical canvas resolution override.
            source (str): Subtitle source identifier ('base' or 'aegisub').
            for_hardsub (bool): If True, shifts timestamps to align with clipped media origin.

        Returns:
            dict[str, Any]: Execution result payload containing 'success', 'content' (ASS script),
            and time boundaries ('clip_start_sec', 'clip_end_sec', 'clip_duration_sec', etc.).
        """
        try:
            info = self.get_preview_info(source=source, target_output_id=target_output_id, payload=payload)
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

            self.log_player_event(f"generate_preview_ass source={source} called with target_output_id: {target_output_id}, res: {res_x}x{res_y}, shift_ms: {shift_amount}")
            graph_data = self._normalize_graph(payload)
            from node_engine import GraphEngine

            output_id_list = []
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

            self.log_player_event(f"output_id_list targets: {output_id_list}")

            default_audio = info.get("real_audio_file") or info.get("real_video_file") or info.get("audio_file") or ""
            
            base_lines = []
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
                base_lines.append("Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n")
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
                            base_lines.append(f"Style: {s_name},{fn},{fs},{c1},{c2},{c3},{c4},{b},{it},{u},{so},{sx},{sy},{sp},{ang},{bs},{out},{sh},{al},{ml},{mr},{mv},{enc}\n")
                        elif isinstance(s_data, str):
                            base_lines.append(s_data.strip() + "\n")
                else:
                    base_lines.append("Style: Default,Arial,40,&H00FFFFFF&,&H000000FF&,&H00000000&,&H00000000&,0,0,0,0,100,100,0,0,1,2,0,2,10,10,10,1\n")
                base_lines.append("\n[Events]\n")
                base_lines.append("Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
                for d in dialogues:
                    if isinstance(d, dict) and 'raw' in d:
                        base_lines.append(str(d['raw']).strip() + "\n")
                    elif isinstance(d, str):
                        base_lines.append(d.strip() + "\n")

            self._preview_cancelled = False
            if len(base_lines) > 0:
                from node_engine import is_comment_dialogue_item, normalize_apply_to, resolve_target_dialogue_indices
                nodes_dict = graph_data.get("nodes", {}) or {}
                if isinstance(nodes_dict, list):
                    nodes_dict = {n.get("id"): n for n in nodes_dict if isinstance(n, dict)}
                all_output_nodes = [n for n in nodes_dict.values() if 'output' in str(n.get('type', '')).lower()]
                matching_outputs = [n for n in all_output_nodes if self._matches_output_node(n, output_id_list, all_output_nodes)]
                matching_modes = {
                    normalize_apply_to((n.get('properties') or {}).get('apply_to', 'Selected Lines'))
                    for n in matching_outputs
                }

                generated_lines = []
                if len(output_id_list) > 0:
                    video_x_correct = info.get("video_x_correct_factor", getattr(getattr(self, '_cached_aegisub_parsed', None), 'video_x_correct_factor', 1.0))
                    engine = GraphEngine(graph_data, res_x, res_y, frame_dur, default_audio_source=default_audio, video_x_correct_factor=video_x_correct)
                    engine.target_output_id = output_id_list
                    self._active_preview_engine = engine

                    def report_preview_progress(data):
                        try:
                            if webview.windows:
                                if isinstance(data, dict):
                                    import json
                                    js_str = json.dumps(data)
                                    webview.windows[0].evaluate_js(
                                        f"if (typeof window.__pyxis_on_preview_progress === 'function') window.__pyxis_on_preview_progress({js_str});"
                                    )
                                else:
                                    pct_val = int(float(data))
                                    webview.windows[0].evaluate_js(
                                        f"if (typeof window.__pyxis_on_preview_progress === 'function') window.__pyxis_on_preview_progress({pct_val});"
                                    )
                        except Exception:
                            pass

                    # Only apply OPT-05 temporal culling when every targeted Output is scoped to 'Sel. Lines';
                    # 'All Lines' and 'Style Lines' must process all scoped lines across the file.
                    preview_time_window = None
                    if not for_hardsub and clip_end_sec > clip_start_sec and matching_modes == {"selected"}:
                        preview_time_window = (float(clip_start_ms), float(clip_end_sec * 1000.0))

                    generated_lines = engine.process(
                        dialogues,
                        styles,
                        progress_callback=report_preview_progress,
                        check_cancel_callback=lambda: getattr(self, '_preview_cancelled', False) or getattr(engine, 'is_cancelled', False),
                        preview_time_window=preview_time_window
                    )
                    self.log_player_event(f"GraphEngine targets={output_id_list} (Res {res_x}x{res_y}) produced {len(generated_lines)} lines")

                    if getattr(self, '_preview_cancelled', False) or getattr(engine, 'is_cancelled', False):
                        self.log_player_event("generate_preview_ass aborted due to user cancellation.")
                        self._active_preview_engine = None
                        return {"success": False, "cancelled": True}

                output_ass_lines = []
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
                has_scaled_bas_line = any(line.strip().lower().startswith("scaledborderandshadow:") for line in base_lines)
                has_ycbcr_line = any(line.strip().lower().startswith("ycbcr matrix:") for line in base_lines)
                ycbcr_matrix = info.get("ycbcr_matrix", "None")
                for line in base_lines:
                    line_clean = line.lstrip('\ufeff')
                    if line_clean.startswith("PlayResX:"):
                        output_ass_lines.append(f"PlayResX: {res_x}\n")
                        continue
                    elif line_clean.startswith("PlayResY:"):
                        output_ass_lines.append(f"PlayResY: {res_y}\n")
                        if not has_scaled_bas_line:
                            output_ass_lines.append(f"ScaledBorderAndShadow: {'yes' if scaled_bas else 'no'}\n")
                        if not has_ycbcr_line and ycbcr_matrix:
                            output_ass_lines.append(f"YCbCr Matrix: {ycbcr_matrix}\n")
                        continue
                    elif line_clean.strip().lower().startswith("scaledborderandshadow:"):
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
                            fields = line_clean.split(',', 9)
                            eff_val = fields[8].strip().lower() if len(fields) >= 9 else ""
                            if eff_val == "pyxis_fx":
                                output_ass_lines.append(self._shift_ass_line(line, shift_amount))
                            else:
                                should_comment = diag_ord in matched_pos_set
                                diag_ord += 1
                                if should_comment and len(output_id_list) > 0 and len(generated_lines) > 0:
                                    colon_idx = line_clean.find(":")
                                    comment_line = "Comment:" + line_clean[colon_idx + 1:]
                                    output_ass_lines.append(self._shift_ass_line(comment_line, shift_amount))
                                else:
                                    output_ass_lines.append(self._shift_ass_line(line, shift_amount))
                        elif is_comm:
                            output_ass_lines.append(self._shift_ass_line(line, shift_amount))
                        else:
                            output_ass_lines.append(line)

                if len(generated_lines) > 0:
                    for g_line in generated_lines:
                        output_ass_lines.append(self._shift_ass_line(g_line, shift_amount))

                full_ass_content = "".join(output_ass_lines)
            else:
                self.log_player_event("ass_path missing and no in-memory dialogues/styles!")
                full_ass_content = ""

            clip_end_ms = int(round(clip_end_sec * 1000)) if clip_end_sec > 0 else (clip_start_ms + int(round(clip_duration_sec * 1000)))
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

            self.log_player_event(f"generate_preview_ass finished, total ASS length: {len(full_ass_content)}, window: {clip_start_sec:.2f}s..{clip_end_sec:.2f}s")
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
            self.log_player_event(f"[Pyxis Error in generate_preview_ass] {err}")
            return {"success": False, "error": str(err)}
        finally:
            self._active_preview_engine = None

    def _select_save_video_path(self, default_filename="hardsub_clip.mp4"):
        """Displays an interactive native save file dialog to select the destination MP4 path.

        Attempts invocation via PyWebView file dialog first, falling back to Tkinter if unavailable.

        Args:
            default_filename (str): Suggested default output filename.

        Returns:
            str | None: Absolute destination path selected by the user, or None if cancelled.
        """
        try:
            if hasattr(webview, "windows") and webview.windows:
                window = webview.windows[0]
                save_flag = getattr(webview, 'FileDialog', None).SAVE if hasattr(webview, 'FileDialog') else webview.SAVE_DIALOG
                result = window.create_file_dialog(
                    save_flag,
                    save_filename=default_filename,
                    file_types=("MP4 Video (*.mp4)", "All files (*.*)"),
                )
                if not result:
                    return None
                if isinstance(result, (list, tuple)):
                    return result[0] if result else None
                return str(result)
        except Exception as e:
            print("[Pyxis pywebview save dialog warning]", e, flush=True)

        try:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            file_path = filedialog.asksaveasfilename(
                title="Save Hardsub Video Clip",
                defaultextension=".mp4",
                initialfile=default_filename,
                filetypes=[("MP4 Video", "*.mp4"), ("All files", "*.*")]
            )
            root.destroy()
            return file_path if file_path else None
        except Exception as e:
            print("[Pyxis tkinter save dialog warning]", e, flush=True)
            return None

    def render_preview_hardsub(self, payload, target_output_id=None, out_filename=None, source="base"):
        """Renders an exported MP4 video clip with burned-in hardsub subtitles using FFmpeg.

        Generates the target preview ASS script, probes available hardware encoders (NVENC, AMF,
        QSV, or libx264 CPU fallback), binds the ASS subtitles filter with custom fonts directory,
        and encodes an MP4 video clip into the chosen destination path.

        Args:
            payload (dict | str): Graph topology serialisation payload.
            target_output_id (str | list[str] | None): Target Output node identifier(s).
            out_filename (str | None): Optional predefined output filename.
            source (str): Subtitle source mode ('base' or 'aegisub').

        Returns:
            dict[str, Any]: Result dictionary containing 'success', 'saved_path', and 'data_url'
            with base64-encoded video content for immediate frontend playback.
        """
        try:
            import time
            info = self.get_preview_info(source=source, target_output_id=target_output_id, payload=payload)
            clock_num = int(time.time() * 1000) % 1000000
            output_tag = f"multi_{len(target_output_id)}" if isinstance(target_output_id, list) else (target_output_id or "dummy")
            default_fn = out_filename or f"Effect_{clock_num:06d}.mp4"

            save_path = self._select_save_video_path(default_filename=default_fn)
            if not save_path:
                return {"success": False, "cancelled": True, "message": "Rendering cancelled by user"}

            ass_filename = f"preview_dummy_{output_tag}.ass"
            gen_res = self.generate_preview_ass(payload, target_output_id=target_output_id, out_filename=ass_filename, source=source, for_hardsub=True)
            pyxis_dir = get_user_data_dir()
            temp_dir = os.path.join(pyxis_dir, "temp")
            os.makedirs(temp_dir, exist_ok=True)
            preview_ass_path = os.path.join(temp_dir, ass_filename)

            if isinstance(gen_res, dict) and gen_res.get("content"):
                with open(preview_ass_path, "w", encoding="utf-8") as f:
                    f.write(gen_res["content"])

            ffmpeg_exe = self._find_ffmpeg()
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

            # Fonts directory detection for libass filter
            fonts_dir_param = ""
            ass_base = getattr(self, "base_ass_path", None) or info.get("base_ass_path")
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

            enc_name, enc_args = self._detect_best_h264_encoder(ffmpeg_exe)

            def _build_cmd(v_encoder_args):
                if real_video and os.path.isfile(real_video) and (not real_audio or real_audio == real_video):
                    return [
                        ffmpeg_exe, "-y",
                        "-ss", f"{clip_start_sec:.3f}",
                        "-t", f"{clip_dur_sec:.3f}",
                        "-i", real_video,
                        "-avoid_negative_ts", "make_zero",
                        "-vf", sub_filter,
                        *v_encoder_args,
                        "-c:a", "aac",
                        "-b:a", "192k",
                        "-movflags", "+faststart",
                        save_path
                    ]
                elif real_video and os.path.isfile(real_video) and real_audio and os.path.isfile(real_audio):
                    return [
                        ffmpeg_exe, "-y",
                        "-ss", f"{clip_start_sec:.3f}",
                        "-t", f"{clip_dur_sec:.3f}",
                        "-i", real_video,
                        "-ss", f"{clip_start_sec:.3f}",
                        "-t", f"{clip_dur_sec:.3f}",
                        "-i", real_audio,
                        "-map", "0:v:0",
                        "-map", "1:a:0",
                        "-avoid_negative_ts", "make_zero",
                        "-vf", sub_filter,
                        *v_encoder_args,
                        "-c:a", "aac",
                        "-b:a", "192k",
                        "-shortest",
                        "-movflags", "+faststart",
                        save_path
                    ]
                elif real_audio and os.path.isfile(real_audio):
                    return [
                        ffmpeg_exe, "-y",
                        "-f", "lavfi", "-i", f"color=c=0x{color_hex}:s={res_x}x{res_y}:r={fps:.3f}:d={clip_dur_sec:.3f}",
                        "-ss", f"{clip_start_sec:.3f}",
                        "-t", f"{clip_dur_sec:.3f}",
                        "-i", real_audio,
                        "-map", "0:v:0",
                        "-map", "1:a:0",
                        "-avoid_negative_ts", "make_zero",
                        "-vf", sub_filter,
                        *v_encoder_args,
                        "-c:a", "aac",
                        "-b:a", "192k",
                        "-shortest",
                        "-movflags", "+faststart",
                        save_path
                    ]
                else:
                    return [
                        ffmpeg_exe, "-y",
                        "-f", "lavfi", "-i", f"color=c=0x{color_hex}:s={res_x}x{res_y}:r={fps:.3f}:d={clip_dur_sec:.3f}",
                        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                        "-vf", sub_filter,
                        *v_encoder_args,
                        "-c:a", "aac",
                        "-b:a", "64k",
                        "-shortest",
                        "-movflags", "+faststart",
                        save_path
                    ]

            cmd = _build_cmd(enc_args)

            import subprocess
            creationflags = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000) if os.name == 'nt' else 0
            proc = subprocess.run(
                cmd,
                cwd=temp_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=creationflags
            )

            if proc.returncode != 0 and enc_name != "libx264":
                print(f"[Pyxis FFmpeg] Hardware encoder '{enc_name}' falló durante la exportación de Hardsub ({proc.stderr[-180:] if proc.stderr else ''}). Reintentando con libx264 CPU...", flush=True)
                cpu_enc_args = ["-c:v", "libx264", "-preset", "medium", "-crf", "15", "-tune", "animation", "-pix_fmt", "yuv420p", "-threads", "0"]
                fallback_cmd = _build_cmd(cpu_enc_args)
                proc = subprocess.run(
                    fallback_cmd,
                    cwd=temp_dir,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    creationflags=creationflags
                )

            if proc.returncode != 0:
                err_msg = proc.stderr[-400:] if proc.stderr else f"Exit code {proc.returncode}"
                print(f"[Pyxis FFmpeg Hardsub Error] code {proc.returncode}:\n{proc.stderr}", flush=True)
                return {"success": False, "error": f"FFmpeg error: {err_msg}"}

            import base64
            with open(save_path, "rb") as f:
                encoded = base64.b64encode(f.read()).decode("utf-8")

            return {
                "success": True,
                "saved_path": save_path,
                "data_url": f"data:video/mp4;base64,{encoded}"
            }
        except Exception as err:
            print(f"[Pyxis Error in render_preview_hardsub] {err}", flush=True)
            return {"success": False, "error": str(err)}

