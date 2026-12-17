# -*- coding: utf-8 -*-
"""Graph normalization, validation, workload estimation, execution, and cancellation."""

import json
import os
import traceback
import webview
from paths import get_user_data_dir
from infrastructure.filesystem import atomic_write as _atomic_write, to_int_or_default as _to_int_or_default


class GraphServiceMixin:
    """Graph normalization, validation, workload estimation, execution, and cancellation."""

    @staticmethod
    def _normalize_graph(payload):
        """Validates and extracts the canonical graph structure from a serialised payload.

        Ensures the payload contains valid 'nodes' and 'links' collections, unwrapping
        nested graph containers if necessary.

        Args:
            payload (dict | str): Graph dictionary or JSON string.

        Returns:
            dict: Normalised graph dictionary containing 'nodes' and optional 'links'.

        Raises:
            ValueError: If the payload structure violates essential LiteGraph schema rules.
        """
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

    def estimate_workload_api(self, graph_payload):
        """Calculates instantaneous workload metrics and complexity estimation (< 1ms).

        Estimates total output line counts, base units, and rendering complexity
        indicators for the given graph before initiating full generation.

        Args:
            graph_payload (dict | str): Graph data structure.

        Returns:
            dict[str, Any]: Workload metrics including `estimated_lines`, `input_lines`,
                `base_units`, and complexity classifications.
        """
        try:
            from ass_parser import ASSParser
            from node_engine import GraphEngine
            graph_data = self._normalize_graph(graph_payload)
            parsed_ass = None
            if self.temp_ass and os.path.isfile(self.temp_ass):
                try:
                    parsed_ass = ASSParser.read_file(self.temp_ass)
                except Exception:
                    parsed_ass = None
            if not parsed_ass or not parsed_ass.dialogues:
                parsed_ass = getattr(self, '_cached_aegisub_parsed', None)
            if not parsed_ass or not parsed_ass.dialogues:
                preview_ass = os.path.join(get_user_data_dir(), "preview_base.ass")
                if not os.path.isfile(preview_ass):
                    script_dir = os.path.dirname(os.path.abspath(__file__))
                    preview_ass = os.path.join(script_dir, "..", "preview_base.ass")
                if os.path.isfile(preview_ass):
                    try:
                        parsed_ass = ASSParser.read_file(preview_ass)
                    except Exception:
                        pass

            if parsed_ass and parsed_ass.dialogues:
                styles, dialogues, res_x, res_y, frame_duration = parsed_ass
                engine = GraphEngine(graph_data, res_x, res_y, frame_duration, video_x_correct_factor=getattr(parsed_ass, 'video_x_correct_factor', 1.0))
                est = engine.estimate_workload(dialogues, styles, allow_fallback_select_all=True)
                try:
                    from ass_telemetry_engine import GLOBAL_TELEMETRY_MANAGER
                    last_tel = GLOBAL_TELEMETRY_MANAGER.get_last_result()
                    if isinstance(last_tel, dict) and last_tel.get("success") and isinstance(last_tel.get("summary"), dict):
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
            else:
                return {
                    "estimated_lines": 0,
                    "input_lines": 0,
                    "base_units": 0,
                    "output_nodes_count": 0,
                    "complexity": "Baja",
                    "complexity_color": "#34d399",
                    "is_heavy": False
                }
        except Exception as e:
            print(f"[Pyxis Error in estimate_workload_api] {e}", flush=True)
            return {
                "estimated_lines": 0,
                "input_lines": 0,
                "base_units": 0,
                "output_nodes_count": 0,
                "complexity": "Desconocida",
                "complexity_color": "#94a3b8",
                "error": str(e)
            }

    def cancel_generation(self):
        """Cancels active generation immediately across any thread or subprocess.

        Signals the active `GraphEngine` instance, updates the shared multiprocessing
        cancellation flag, and invokes `abort_global_multiprocessing()` to terminate
        worker pools.

        Returns:
            dict[str, bool]: Execution status mapping with `success` and `cancelled`.
        """
        print("[Pyxis] Cancellation requested by user from UI.", flush=True)
        self._preview_cancelled = True
        if getattr(self, '_active_engine', None) is not None:
            self._active_engine.is_cancelled = True
            if getattr(self._active_engine, 'shared_cancel_flag', None) is not None:
                try:
                    self._active_engine.shared_cancel_flag.value = True
                except Exception:
                    pass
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

    def validate_graph(self, payload):
        """Validates graph structure, node connections, and properties via GraphValidator.

        Inspects the deserialised graph for unconnected required inputs, type mismatches,
        cyclic dependencies, and variable syntax errors.

        Args:
            payload (dict | str): Graph data structure or JSON string.

        Returns:
            dict[str, Any]: Validation summary containing `success`, list of `issues`,
                `has_critical`, `has_warning`, and `total_issues`.
        """
        try:
            graph_data = self._normalize_graph(payload)
            from node_validator import GraphValidator
            cached_parsed = getattr(self, '_cached_aegisub_parsed', None)
            dialogues = getattr(cached_parsed, 'dialogues', None) if cached_parsed else None
            validator = GraphValidator(
                graph_data,
                subtitle_lines=dialogues,
                ass_path=self.temp_ass
            )
            issues = validator.validate()
            return {
                "success": True,
                "issues": issues,
                "has_critical": any(i.get("severity") == "critical" for i in issues),
                "has_warning": any(i.get("severity") == "warning" for i in issues),
                "total_issues": len(issues)
            }
        except Exception as e:
            import traceback
            traceback.print_exc()
            return {
                "success": False,
                "error": str(e),
                "issues": [],
                "has_critical": False,
                "has_warning": False,
                "total_issues": 0
            }

    def process_graph(self, payload):
        """Executes full node graph processing to generate ASS subtitle dialogue lines.

        Normalises the graph payload, creates an auto-save session checkpoint, scans
        for audio-dependent nodes to pre-convert and load PCM audio into `AudioEngine`,
        instantiates `GraphEngine`, and evaluates the pipeline over input subtitle
        dialogues and styles with real-time UI progress streaming.

        On successful completion, writes generated dialogue lines along with the
        `#PYXIS_USED_IDX` provenance header to `self.result_file`, flushes to disk via
        `os.fsync`, and releases the lock file. On failure, captures the traceback to
        a companion `_debug.log` file.

        Args:
            payload (dict | str): Graph structure and execution parameters.

        Returns:
            dict[str, Any]: Processing result containing `success`, `cancelled`,
                `lines_generated`, and optional `error` traceback.
        """
        try:
            graph_data = self._normalize_graph(payload)
            try:
                self.save_session(graph_data)
            except Exception as se:
                print(f"[Pyxis Warning] save_session non-critical: {se}", flush=True)

            def report_progress(data):
                try:
                    if webview.windows:
                        if isinstance(data, dict):
                            import json
                            js_str = json.dumps(data)
                            webview.windows[0].evaluate_js(
                                f"if (typeof window.__pyxis_on_progress === 'function') window.__pyxis_on_progress({js_str});"
                            )
                        else:
                            pct_val = int(float(data))
                            webview.windows[0].evaluate_js(
                                f"if (typeof window.__pyxis_on_progress === 'function') window.__pyxis_on_progress({pct_val});"
                            )
                except Exception:
                    pass

            from ass_parser import ASSParser
            from node_engine import GraphEngine
            from audio_preprocessor import AudioPreprocessor
            from audio_engine import AudioEngine

            parsed_ass = ASSParser.read_file(self.temp_ass)
            styles, dialogues, res_x, res_y, frame_duration = parsed_ass
            default_audio_source = getattr(parsed_ass, "audio_file", "") or getattr(parsed_ass, "video_file", "")

            for n in graph_data.get("nodes", []):
                n_type = str(n.get("type", ""))
                if "Audio" in n_type or "audio" in n_type.lower() or "Waveform" in n_type or "Modulador" in n_type:
                    node_audio = str(n.get("properties", {}).get("audio_path", "")).strip()
                    src_to_check = node_audio if node_audio else default_audio_source
                    if src_to_check:
                        try:
                            report_progress({"percent": 5, "phase": "Processing..."})
                            wav_path = AudioPreprocessor.ensure_audio_wav(
                                src_to_check,
                                progress_callback=lambda msg: report_progress({"percent": 12, "phase": "Processing..."})
                            )
                            report_progress({"percent": 18, "phase": "Processing..."})
                            AudioEngine.load_wav(wav_path)
                            report_progress({"percent": 24, "phase": "Processing..."})
                        except Exception as ae:
                            print(f"[Pyxis Warning Audio Preprocessor] {ae}", flush=True)

            video_x_correct = getattr(parsed_ass, 'video_x_correct_factor', 1.0)
            engine = GraphEngine(graph_data, res_x, res_y, frame_duration, default_audio_source=default_audio_source, video_x_correct_factor=video_x_correct)
            self._active_engine = engine
            generated_lines = engine.process(
                dialogues,
                styles,
                progress_callback=report_progress,
                check_cancel_callback=lambda: getattr(engine, 'is_cancelled', False)
            )

            if getattr(engine, 'is_cancelled', False):
                print("[Pyxis] Generation aborted by cancellation.", flush=True)
                return {"success": False, "cancelled": True, "lines_generated": 0}

            generated_count = len(generated_lines)
            with open(self.result_file, "w", encoding="utf-8") as result_file:
                if hasattr(engine, 'used_line_indices') and engine.used_line_indices:
                    idx_str = ",".join(str(x) for x in sorted(engine.used_line_indices))
                    result_file.write(f"#PYXIS_USED_IDX: {idx_str}\n")
                result_file.writelines(generated_lines)
                result_file.flush()
                os.fsync(result_file.fileno())

            self.release_lock()

            return {"success": True, "cancelled": False, "lines_generated": generated_count}
        except Exception:
            debug_file = self.result_file + "_debug.log"
            with open(debug_file, "w", encoding="utf-8") as error_file:
                error_file.write(traceback.format_exc())
                error_file.flush()
                os.fsync(error_file.fileno())
            print(f"[Pyxis Error in process_graph] {traceback.format_exc()}", flush=True)
            return {"success": False, "error": traceback.format_exc(), "lines_generated": 0}
        finally:
            self._active_engine = None

