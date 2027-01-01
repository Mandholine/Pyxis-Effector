"""Multi-worker libass frame telemetry profiling service."""

from typing import Any, Callable, Dict, Optional

from services.graph_service import GraphService
from services.preview_ass_service import PreviewAssService


class TelemetryService:
    """Manages libass_profiler telemetry execution, cached retrieval, cancellation, and cleanup."""

    def __init__(
        self,
        preview_ass_service: Optional[PreviewAssService] = None,
        preview_info_provider: Optional[Callable[[str, Any, Any], Dict[str, Any]]] = None,
        normalize_graph_fn: Callable[[Any], Dict[str, Any]] = GraphService._normalize_graph,
        telemetry_manager: Any = None,
        logger_fn: Optional[Callable[[str], Any]] = None,
    ) -> None:
        self._preview_ass_service = preview_ass_service
        self._preview_info_provider = preview_info_provider
        self._normalize_graph_fn = normalize_graph_fn
        self._telemetry_manager = telemetry_manager
        self._logger_fn = logger_fn

    def _get_manager(self) -> Any:
        if self._telemetry_manager is not None:
            return self._telemetry_manager
        from infrastructure.ass_telemetry_engine import GLOBAL_TELEMETRY_MANAGER

        return GLOBAL_TELEMETRY_MANAGER

    def _log(self, msg: str) -> None:
        if self._logger_fn is not None:
            try:
                self._logger_fn(msg)
            except Exception:
                pass

    def run_ass_telemetry(
        self,
        payload: Any = None,
        target_output_id: Any = None,
        source: str = "base",
        force_regenerate: bool = False,
        clip_start_ms: Optional[int] = None,
        clip_end_ms: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Run multi-worker libass profiler telemetry on the active preview subtitle script."""
        try:
            manager = self._get_manager()
            preview_svc = self._preview_ass_service

            ass_content = getattr(preview_svc, "_last_preview_ass_content", None) if preview_svc else None
            cached_info = (getattr(preview_svc, "_last_preview_ass_info", None) if preview_svc else None) or {}
            if cached_info.get("source") and str(cached_info.get("source")).lower() != str(source).lower():
                ass_content = None

            if (force_regenerate or not ass_content) and preview_svc is not None:
                effective_outputs = target_output_id
                if effective_outputs is None and payload is not None:
                    graph_data = self._normalize_graph_fn(payload)
                    nodes_dict = graph_data.get("nodes", {}) if isinstance(graph_data, dict) else {}
                    if isinstance(nodes_dict, list):
                        nodes_dict = {n.get("id"): n for n in nodes_dict if isinstance(n, dict)}
                    all_output_nodes = [
                        n for n in nodes_dict.values() if "output" in str(n.get("type", "")).lower()
                    ]
                    effective_outputs = [str(n.get("id")) for n in all_output_nodes if n.get("id") is not None]

                gen_res = preview_svc.generate_preview_ass(
                    payload=payload or {},
                    target_output_id=effective_outputs,
                    out_filename="telemetry_preview.ass",
                    source=source,
                    for_hardsub=False,
                )
                if isinstance(gen_res, dict) and gen_res.get("success") and gen_res.get("content"):
                    ass_content = gen_res["content"]
                    cached_info = getattr(preview_svc, "_last_preview_ass_info", None) or {}

            if not ass_content and preview_svc is not None:
                ass_content = preview_svc.get_initial_base_ass(
                    source=source, target_output_id=target_output_id, payload=payload
                )
                info = (
                    self._preview_info_provider(source, target_output_id, payload)
                    if self._preview_info_provider is not None
                    else {}
                )
                c_start_ms = info.get("clip_start_ms", 0)
                clip_end_sec = info.get("clip_end_sec", 0.0)
                clip_dur_sec = info.get("clip_duration_sec", 0.0)
                c_end_ms = (
                    int(round(clip_end_sec * 1000))
                    if clip_end_sec > 0
                    else (c_start_ms + int(round(clip_dur_sec * 1000)))
                )
                from domain.source_metadata import (
                    DEFAULT_FPS,
                    DEFAULT_FRAME_DUR_MS,
                    DEFAULT_RES_X,
                    DEFAULT_RES_Y,
                    SourceMetadata,
                )

                src_meta = info.get("source_metadata")
                if not isinstance(src_meta, SourceMetadata):
                    src_meta = SourceMetadata.from_dict(info)
                cached_info = {
                    "res_x": src_meta.res_x,
                    "res_y": src_meta.res_y,
                    "fps": src_meta.fps,
                    "frame_dur": src_meta.frame_dur_ms,
                    "clip_start_ms": c_start_ms,
                    "clip_end_ms": c_end_ms,
                }

            if not ass_content:
                return {"success": False, "error": "No ASS subtitle content available for telemetry."}

            from domain.source_metadata import DEFAULT_FPS, DEFAULT_RES_X, DEFAULT_RES_Y

            res_x = cached_info.get("res_x", DEFAULT_RES_X)
            res_y = cached_info.get("res_y", DEFAULT_RES_Y)
            fps = cached_info.get("fps", DEFAULT_FPS)
            eff_start_ms = int(clip_start_ms) if clip_start_ms is not None else cached_info.get("clip_start_ms", 0)
            eff_end_ms = int(clip_end_ms) if clip_end_ms is not None else cached_info.get("clip_end_ms", 0)

            return manager.run_telemetry(
                ass_content=ass_content,
                res_x=res_x,
                res_y=res_y,
                fps=fps,
                clip_start_ms=eff_start_ms,
                clip_end_ms=eff_end_ms,
                source=source,
            )
        except Exception as err:
            self._log(f"[Pyxis Error in run_ass_telemetry] {err}")
            return {"success": False, "error": str(err)}

    def get_last_telemetry(self) -> Dict[str, Any]:
        """Retrieve the most recent completed libass telemetry payload from cache."""
        try:
            last_res = self._get_manager().get_last_result()
            if last_res:
                return last_res
            return {"success": False, "empty": True}
        except Exception as err:
            return {"success": False, "error": str(err)}

    def cancel_ass_telemetry(self) -> Dict[str, Any]:
        """Terminate any active libass profiler worker background processes immediately."""
        try:
            self._get_manager().cancel_active()
            return {"success": True}
        except Exception as err:
            return {"success": False, "error": str(err)}

    def clear_ass_telemetry(self) -> Dict[str, Any]:
        """Purge cached preview ASS buffers and reset in-memory telemetry results."""
        try:
            if self._preview_ass_service is not None:
                self._preview_ass_service._last_preview_ass_content = None
                self._preview_ass_service._last_preview_ass_info = None
            self._get_manager().clear_last_result()
            return {"success": True}
        except Exception as err:
            return {"success": False, "error": str(err)}
