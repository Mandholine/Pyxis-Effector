"""Node manifest, graph normalization, validation, estimation, and execution service."""

import json
import os
import traceback
from typing import Any, Callable, Dict, Optional

from infrastructure.paths import PREVIEW_BASE_ASS, get_user_data_dir
from services.interfaces import IEventSink, NullEventSink
from services.session_service import SessionService


class GraphService:
    """Service coordinating graph validation, workload estimation, and GraphEngine execution."""

    def __init__(
        self,
        event_sink: Optional[IEventSink] = None,
        user_data_dir_provider: Callable[[], str] = get_user_data_dir,
    ) -> None:
        """Initialize the graph service with an optional push event sink."""
        self._event_sink: IEventSink = event_sink if event_sink is not None else NullEventSink()
        self._user_data_dir_provider = user_data_dir_provider
        self._active_engine: Any = None

    @staticmethod
    def _normalize_graph(payload: Any) -> Dict[str, Any]:
        """Validate and unwrap a LiteGraph payload from a dict or JSON string."""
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

    def get_manifest(self) -> str:
        """Return the registered node manifest JSON string for the frontend palette."""
        from domain.decorators import get_manifest
        from domain import nodes_library  # noqa: F401
        return get_manifest()

    def validate_graph(
        self,
        payload: Any,
        subtitle_lines: Any = None,
        ass_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Validate graph topology, node connections, and property syntax."""
        try:
            graph_data = self._normalize_graph(payload)
            from domain.node_validator import GraphValidator

            validator = GraphValidator(
                graph_data,
                subtitle_lines=subtitle_lines,
                ass_path=ass_path,
            )
            issues = validator.validate()
            return {
                "success": True,
                "issues": issues,
                "has_critical": any(i.get("severity") == "critical" for i in issues),
                "has_warning": any(i.get("severity") == "warning" for i in issues),
                "total_issues": len(issues),
            }
        except Exception as exc:
            traceback.print_exc()
            return {
                "success": False,
                "error": str(exc),
                "issues": [],
                "has_critical": False,
                "has_warning": False,
                "total_issues": 0,
            }

    def estimate_workload(
        self,
        graph_payload: Any,
        temp_ass: Optional[str] = None,
        cached_parsed: Any = None,
    ) -> Dict[str, Any]:
        """Calculate instantaneous workload metrics and complexity estimation."""
        try:
            from domain.ass_parser import ASSParser
            from domain.node_engine import GraphEngine

            graph_data = self._normalize_graph(graph_payload)
            parsed_ass = None
            if temp_ass and os.path.isfile(temp_ass):
                try:
                    parsed_ass = ASSParser.read_file(temp_ass)
                except Exception:
                    parsed_ass = None
            if not parsed_ass or not parsed_ass.dialogues:
                parsed_ass = cached_parsed
            if not parsed_ass or not parsed_ass.dialogues:
                preview_ass = os.path.join(self._user_data_dir_provider(), "preview_base.ass")
                if not os.path.isfile(preview_ass):
                    preview_ass = PREVIEW_BASE_ASS
                if os.path.isfile(preview_ass):
                    try:
                        parsed_ass = ASSParser.read_file(preview_ass)
                    except Exception:
                        pass

            if parsed_ass and parsed_ass.dialogues:
                styles, dialogues, res_x, res_y, frame_duration = parsed_ass
                source_meta = parsed_ass.to_source_metadata(source_kind="generation")
                engine = GraphEngine(
                    graph_data,
                    res_x,
                    res_y,
                    frame_duration,
                    video_x_correct_factor=source_meta.video_x_correct_factor,
                    source_metadata=source_meta,
                )
                est = engine.estimate_workload(dialogues, styles, allow_fallback_select_all=True)
                try:
                    from infrastructure.ass_telemetry_engine import GLOBAL_TELEMETRY_MANAGER

                    last_tel = GLOBAL_TELEMETRY_MANAGER.get_last_result()
                    if (
                        isinstance(last_tel, dict)
                        and last_tel.get("success")
                        and isinstance(last_tel.get("summary"), dict)
                    ):
                        summary = last_tel["summary"]
                        est["last_telemetry_peak_ms"] = summary.get("peak_ms", 0.0)
                        est["last_telemetry_budget_pct"] = summary.get("budget_usage_pct", 0.0)
                        tel_peak_objs = summary.get("peak_objects")
                        if tel_peak_objs is not None:
                            try:
                                est["last_telemetry_peak_objects"] = int(tel_peak_objs)
                            except Exception:
                                pass
                except Exception:
                    pass
                return est

            return {
                "estimated_lines": 0,
                "input_lines": 0,
                "base_units": 0,
                "output_nodes_count": 0,
                "complexity": "Baja",
                "complexity_color": "#34d399",
                "is_heavy": False,
            }
        except Exception as exc:
            print(f"[Pyxis Error in estimate_workload] {exc}", flush=True)
            return {
                "estimated_lines": 0,
                "input_lines": 0,
                "base_units": 0,
                "output_nodes_count": 0,
                "complexity": "Desconocida",
                "complexity_color": "#94a3b8",
                "error": str(exc),
            }

    def process_graph(
        self,
        payload: Any,
        temp_ass: str,
        result_file: str,
        session_service: Optional[SessionService] = None,
        on_engine_active: Optional[Callable[[Any], None]] = None,
        cached_parsed: Any = None,
    ) -> Dict[str, Any]:
        """Execute GraphEngine over input ASS dialogues and write result_file atomically."""
        try:
            graph_data = self._normalize_graph(payload)
            if session_service is not None:
                try:
                    session_service.save_session(graph_data)
                except Exception as se:
                    print(f"[Pyxis Warning] save_session non-critical: {se}", flush=True)

            def report_progress(data: Any) -> None:
                try:
                    if isinstance(data, dict):
                        self._event_sink.emit("generation.progress", data)
                    else:
                        self._event_sink.emit("generation.progress", int(float(data)))
                except Exception:
                    pass

            from domain.ass_parser import ASSParser
            from infrastructure.audio_engine import AudioEngine
            from infrastructure.audio_preprocessor import AudioPreprocessor
            from domain.node_engine import GraphEngine

            parsed_ass = None
            if temp_ass and os.path.isfile(temp_ass):
                parsed_ass = ASSParser.read_file(temp_ass)
            if (not parsed_ass or not parsed_ass.dialogues) and cached_parsed is not None:
                parsed_ass = cached_parsed
            if parsed_ass is None:
                parsed_ass = ASSParser.read_file(temp_ass)
            styles, dialogues, res_x, res_y, frame_duration = parsed_ass
            default_audio_source = getattr(parsed_ass, "audio_file", "") or getattr(
                parsed_ass, "video_file", ""
            )

            for node in graph_data.get("nodes", []):
                n_type = str(node.get("type", ""))
                if (
                    "Audio" in n_type
                    or "audio" in n_type.lower()
                    or "Waveform" in n_type
                    or "Modulador" in n_type
                ):
                    node_audio = str(node.get("properties", {}).get("audio_path", "")).strip()
                    src_to_check = node_audio if node_audio else default_audio_source
                    if src_to_check:
                        try:
                            report_progress({"percent": 5, "phase": "Processing..."})
                            wav_path = AudioPreprocessor.ensure_audio_wav(
                                src_to_check,
                                progress_callback=lambda msg: report_progress(
                                    {"percent": 12, "phase": "Processing..."}
                                ),
                            )
                            report_progress({"percent": 18, "phase": "Processing..."})
                            AudioEngine.load_wav(wav_path)
                            report_progress({"percent": 24, "phase": "Processing..."})
                        except Exception as ae:
                            print(f"[Pyxis Warning Audio Preprocessor] {ae}", flush=True)

            source_meta = parsed_ass.to_source_metadata(source_kind="generation")
            engine = GraphEngine(
                graph_data,
                res_x,
                res_y,
                frame_duration,
                default_audio_source=default_audio_source,
                video_x_correct_factor=source_meta.video_x_correct_factor,
                source_metadata=source_meta,
            )
            self._active_engine = engine
            if on_engine_active is not None:
                on_engine_active(engine)

            generated_lines = engine.process(
                dialogues,
                styles,
                progress_callback=report_progress,
                check_cancel_callback=lambda: getattr(engine, "is_cancelled", False),
            )

            if getattr(engine, "is_cancelled", False):
                print("[Pyxis] Generation aborted by cancellation.", flush=True)
                return {"success": False, "cancelled": True, "lines_generated": 0}

            generated_count = len(generated_lines)
            out_dir = os.path.dirname(result_file)
            if out_dir:
                os.makedirs(out_dir, exist_ok=True)
            with open(result_file, "w", encoding="utf-8") as result_handle:
                if hasattr(engine, "used_line_indices") and engine.used_line_indices:
                    idx_str = ",".join(str(x) for x in sorted(engine.used_line_indices))
                    result_handle.write(f"#PYXIS_USED_IDX: {idx_str}\n")
                result_handle.writelines(generated_lines)
                result_handle.flush()
                os.fsync(result_handle.fileno())

            if session_service is not None:
                session_service.release_lock()

            return {"success": True, "cancelled": False, "lines_generated": generated_count}
        except Exception:
            err_trace = traceback.format_exc()
            if result_file:
                debug_file = result_file + "_debug.log"
                try:
                    with open(debug_file, "w", encoding="utf-8") as error_file:
                        error_file.write(err_trace)
                        error_file.flush()
                        os.fsync(error_file.fileno())
                except Exception:
                    pass
            print(f"[Pyxis Error in process_graph] {err_trace}", flush=True)
            return {"success": False, "error": err_trace, "lines_generated": 0}
        finally:
            self._active_engine = None
            if on_engine_active is not None:
                on_engine_active(None)

    def cancel_generation(self) -> Dict[str, bool]:
        """Cancel active GraphEngine processing and abort multiprocessing worker pools."""
        engine = self._active_engine
        if engine is not None:
            engine.is_cancelled = True
            shared_flag = getattr(engine, "shared_cancel_flag", None)
            if shared_flag is not None:
                try:
                    shared_flag.value = True
                except Exception:
                    pass
        from domain.node_engine import abort_global_multiprocessing
        abort_global_multiprocessing()
        return {"success": True, "cancelled": True}
