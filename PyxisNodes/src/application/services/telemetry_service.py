# -*- coding: utf-8 -*-
"""ASS rendering telemetry execution, cancellation, and result retrieval."""

import os
import traceback


class TelemetryServiceMixin:
    """ASS rendering telemetry execution, cancellation, and result retrieval."""

    def run_ass_telemetry(self, payload=None, target_output_id=None, source="base", force_regenerate=False, clip_start_ms=None, clip_end_ms=None):
        """Executes multi-worker libass profiler telemetry on the active preview subtitle script.

        Analyses rasterisation cost, glyph rendering complexity, line budget consumption, and
        frame-by-frame execution spikes using the native libass_profiler background engine.

        Args:
            payload (dict | None): Graph payload for on-demand regeneration if ASS is uncached.
            target_output_id (str | list[str] | None): Target Output node identifiers.
            source (str): Source context identifier ('base' or 'aegisub').
            force_regenerate (bool): If True, forces fresh generation of the preview ASS script.
            clip_start_ms (int | None): Optional start boundary in milliseconds.
            clip_end_ms (int | None): Optional end boundary in milliseconds.

        Returns:
            dict[str, Any]: Telemetry metrics payload detailing execution duration, frame spikes,
            peak lines, memory usage, and budget thresholds.
        """
        try:
            from ass_telemetry_engine import GLOBAL_TELEMETRY_MANAGER

            ass_content = getattr(self, "_last_preview_ass_content", None)
            cached_info = getattr(self, "_last_preview_ass_info", None) or {}
            if cached_info.get("source") and str(cached_info.get("source")).lower() != str(source).lower():
                ass_content = None

            if force_regenerate or not ass_content:
                effective_outputs = target_output_id
                if effective_outputs is None and payload is not None:
                    graph_data = self._normalize_graph(payload)
                    nodes_dict = graph_data.get("nodes", {}) if isinstance(graph_data, dict) else {}
                    if isinstance(nodes_dict, list):
                        nodes_dict = {n.get("id"): n for n in nodes_dict if isinstance(n, dict)}
                    all_output_nodes = [
                        n for n in nodes_dict.values()
                        if "output" in str(n.get("type", "")).lower()
                    ]
                    effective_outputs = [str(n.get("id")) for n in all_output_nodes if n.get("id") is not None]

                gen_res = self.generate_preview_ass(
                    payload=payload or {},
                    target_output_id=effective_outputs,
                    out_filename="telemetry_preview.ass",
                    source=source,
                    for_hardsub=False,
                )
                if isinstance(gen_res, dict) and gen_res.get("success") and gen_res.get("content"):
                    ass_content = gen_res["content"]
                    cached_info = getattr(self, "_last_preview_ass_info", None) or {}

            if not ass_content:
                ass_content = self.get_initial_base_ass(source=source, target_output_id=target_output_id, payload=payload)
                info = self.get_preview_info(source=source, target_output_id=target_output_id, payload=payload)
                c_start_ms = info.get("clip_start_ms", 0)
                clip_end_sec = info.get("clip_end_sec", 0.0)
                clip_dur_sec = info.get("clip_duration_sec", 0.0)
                c_end_ms = int(round(clip_end_sec * 1000)) if clip_end_sec > 0 else (c_start_ms + int(round(clip_dur_sec * 1000)))
                cached_info = {
                    "res_x": info.get("res_x", 1280),
                    "res_y": info.get("res_y", 720),
                    "fps": info.get("fps", 23.976),
                    "frame_dur": info.get("frame_dur", 41.708),
                    "clip_start_ms": c_start_ms,
                    "clip_end_ms": c_end_ms,
                }

            if not ass_content:
                return {"success": False, "error": "No ASS subtitle content available for telemetry."}

            res_x = cached_info.get("res_x", 1280)
            res_y = cached_info.get("res_y", 720)
            fps = cached_info.get("fps", 23.976)
            eff_start_ms = int(clip_start_ms) if clip_start_ms is not None else cached_info.get("clip_start_ms", 0)
            eff_end_ms = int(clip_end_ms) if clip_end_ms is not None else cached_info.get("clip_end_ms", 0)

            return GLOBAL_TELEMETRY_MANAGER.run_telemetry(
                ass_content=ass_content,
                res_x=res_x,
                res_y=res_y,
                fps=fps,
                clip_start_ms=eff_start_ms,
                clip_end_ms=eff_end_ms,
                source=source,
            )
        except Exception as err:
            self.log_player_event(f"[Pyxis Error in run_ass_telemetry] {err}")
            return {"success": False, "error": str(err)}

    def get_last_telemetry(self):
        """Retrieves the most recent completed libass telemetry payload from in-memory cache.

        Returns:
            dict[str, Any]: The cached telemetry dictionary if available, or a fallback payload
            indicating an empty state or query failure.
        """
        try:
            from ass_telemetry_engine import GLOBAL_TELEMETRY_MANAGER
            last_res = GLOBAL_TELEMETRY_MANAGER.get_last_result()
            if last_res:
                return last_res
            return {"success": False, "empty": True}
        except Exception as err:
            return {"success": False, "error": str(err)}

    def cancel_ass_telemetry(self):
        """Terminates any active libass profiler worker background processes immediately.

        Returns:
            dict[str, Any]: Confirmation dictionary with 'success': True or an error description.
        """
        try:
            from ass_telemetry_engine import GLOBAL_TELEMETRY_MANAGER
            GLOBAL_TELEMETRY_MANAGER.cancel_active()
            return {"success": True}
        except Exception as err:
            return {"success": False, "error": str(err)}

    def clear_ass_telemetry(self):
        """Purges cached preview ASS script buffers and resets in-memory telemetry results.

        Returns:
            dict[str, Any]: Confirmation dictionary with 'success': True or an error description.
        """
        try:
            self._last_preview_ass_content = None
            self._last_preview_ass_info = None
            from ass_telemetry_engine import GLOBAL_TELEMETRY_MANAGER
            GLOBAL_TELEMETRY_MANAGER.clear_last_result()
            return {"success": True}
        except Exception as err:
            return {"success": False, "error": str(err)}

