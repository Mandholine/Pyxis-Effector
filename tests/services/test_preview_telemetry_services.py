"""Unit tests for PreviewAssService and TelemetryService."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from services.interfaces import NullEventSink
from services.preview_ass_service import PreviewAssService
from services.telemetry_service import TelemetryService
from tests.helpers import FakeEventSink, write_minimal_ass


class PreviewAssServiceTests(unittest.TestCase):
    """Covers ASS time shifting, Output scoping, preview_base loading, preview generation, and cancel."""

    def test_parse_and_shift_ass_timestamps_and_lines(self):
        self.assertEqual(PreviewAssService.parse_ass_time("0:01:23.45"), 83450)
        self.assertEqual(PreviewAssService.shift_ass_timestamp("0:00:05.50", 2000), "0:00:03.50")
        self.assertEqual(PreviewAssService.shift_ass_timestamp("0:00:01.00", 5000), "0:00:00.00")

        diag = "Dialogue: 0,0:00:10.00,0:00:12.50,Default,,0,0,0,,{\\k50}Hello\n"
        shifted = PreviewAssService.shift_ass_line(diag, 2000)
        self.assertEqual(
            shifted,
            "Dialogue: 0,0:00:08.00,0:00:10.50,Default,,0,0,0,,{\\k50}Hello\n",
        )
        style_line = "Style: Default,Arial,40,&H00FFFFFF&\n"
        self.assertEqual(PreviewAssService.shift_ass_line(style_line, 2000), style_line)

    def test_matches_output_node_and_effective_dialogue_range(self):
        node1 = {
            "id": 10,
            "type": "System/Output",
            "title": "Output Main",
            "properties": {"output_id": "out_1", "apply_to": "All Lines"},
        }
        node2 = {
            "id": 20,
            "type": "System/Output",
            "title": "Output Secondary",
            "properties": {"output_id": "out_2", "apply_to": "Selected Lines"},
        }
        all_nodes = [node1, node2]

        self.assertTrue(PreviewAssService.matches_output_node(node1, ["10"], all_nodes))
        self.assertTrue(PreviewAssService.matches_output_node(node1, "out_1", all_nodes))
        self.assertTrue(PreviewAssService.matches_output_node(node2, "Output 2", all_nodes))
        self.assertTrue(PreviewAssService.matches_output_node(node2, "all", all_nodes))
        self.assertFalse(PreviewAssService.matches_output_node(node1, "999", all_nodes))

        svc = PreviewAssService()
        dialogues = [
            {"is_comment": False, "selected": False, "start_time": 10000, "end_time": 14000, "style": "Default"},
            {"is_comment": False, "selected": False, "start_time": 20000, "end_time": 25000, "style": "Default"},
        ]
        payload = {"nodes": [node1], "links": []}
        min_s, max_e, clip_s, clip_e, clip_d, clip_ms = svc.calculate_effective_dialogue_range(
            dialogues, payload=payload, target_output_id="10"
        )
        self.assertEqual((min_s, max_e), (10000, 25000))
        self.assertAlmostEqual(clip_s, 8.0)
        self.assertAlmostEqual(clip_e, 27.0)
        self.assertAlmostEqual(clip_d, 19.0)
        self.assertEqual(clip_ms, 8000)

    def test_load_preview_base_resolve_initial_ass_and_invalidate(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            master_ass = str(write_minimal_ass(Path(tmpdir), filename="master_preview.ass"))

            cleared_calls = []
            svc = PreviewAssService(
                user_data_dir_provider=lambda: tmpdir,
                probe_metadata_fn=lambda **kwargs: {"video_codec": "NO VIDEO", "duration_sec": 20.0},
                on_base_cache_cleared=lambda: cleared_calls.append(True),
                master_preview_ass_path=master_ass,
            )

            info1 = svc.load_and_cache_preview_base()
            info2 = svc.load_and_cache_preview_base()
            self.assertEqual(info1, info2)
            self.assertEqual(info1["source"], "base")
            self.assertEqual(info1["res_x"], 1920)
            self.assertEqual(info1["res_y"], 1080)
            self.assertIsNotNone(svc._preview_base_hash)

            initial_ass = svc.resolve_initial_ass_from_info({"path": info1["path"], "res_x": 1280, "res_y": 720})
            self.assertIn("PlayResX: 1280", initial_ass)
            self.assertIn("PlayResY: 720", initial_ass)

            svc.invalidate_preview_base_cache()
            self.assertIsNone(svc._cached_preview_base_info)
            self.assertEqual(cleared_calls, [True])

    def test_generate_preview_ass_for_hardsub_and_cancel(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ass_path = str(write_minimal_ass(Path(tmpdir), filename="sample.ass"))
            info = {
                "source": "base",
                "path": ass_path,
                "res_x": 1280,
                "res_y": 720,
                "fps": 23.976,
                "frame_dur": 41.708,
                "clip_start_sec": 0.5,
                "clip_end_sec": 7.0,
                "clip_duration_sec": 6.5,
                "clip_start_ms": 500,
                "styles": {"Default": {"Fontname": "Arial", "Fontsize": 48}},
                "dialogues": [],
                "ycbcr_matrix": "None",
                "scaled_border_and_shadow": True,
            }
            svc = PreviewAssService(
                event_sink=FakeEventSink(),
                user_data_dir_provider=lambda: tmpdir,
                preview_info_provider=lambda source, target_output_id, payload: info,
            )

            res = svc.generate_preview_ass(payload={"nodes": [], "links": []}, for_hardsub=True)
            self.assertTrue(res["success"])
            self.assertIn("Dialogue: 0,0:00:00.00,0:00:01.50", res["content"])

            with mock.patch("domain.node_engine.abort_global_multiprocessing") as abort_mock:
                cancel_res = svc.cancel_preview_ass()
            self.assertEqual(cancel_res, {"success": True, "cancelled": True})
            self.assertTrue(svc._preview_cancelled)
            self.assertEqual(abort_mock.call_count, 1)

    def test_t07_services_contain_zero_ui_imports(self):
        services_dir = Path(__file__).resolve().parents[2] / "PyxisNodes" / "src" / "services"
        for fname in ("preview_ass_service.py", "telemetry_service.py"):
            content = (services_dir / fname).read_text(encoding="utf-8")
            self.assertNotIn("import webview", content)
            self.assertNotIn("import tkinter", content)


class TelemetryServiceTests(unittest.TestCase):
    """Covers TelemetryService run, last-result retrieval, cancellation, and cleanup."""

    def test_telemetry_lifecycle_with_mock_manager(self):
        fake_manager = mock.MagicMock()
        fake_manager.run_telemetry.return_value = {"success": True, "peak_lines": 12, "max_ms": 4.2}
        fake_manager.get_last_result.side_effect = [{"success": True, "peak_lines": 12}, None]

        preview_svc = PreviewAssService(event_sink=NullEventSink())
        preview_svc._last_preview_ass_content = "[Script Info]\nPlayResX: 1280\nPlayResY: 720\n"
        preview_svc._last_preview_ass_info = {
            "source": "base",
            "res_x": 1280,
            "res_y": 720,
            "fps": 23.976,
            "clip_start_ms": 0,
            "clip_end_ms": 5000,
        }

        svc = TelemetryService(preview_ass_service=preview_svc, telemetry_manager=fake_manager)
        run_res = svc.run_ass_telemetry(source="base")
        self.assertEqual(run_res["peak_lines"], 12)
        fake_manager.run_telemetry.assert_called_once()

        self.assertEqual(svc.get_last_telemetry(), {"success": True, "peak_lines": 12})
        self.assertEqual(svc.get_last_telemetry(), {"success": False, "empty": True})

        self.assertEqual(svc.cancel_ass_telemetry(), {"success": True})
        fake_manager.cancel_active.assert_called_once()

        self.assertEqual(svc.clear_ass_telemetry(), {"success": True})
        self.assertIsNone(preview_svc._last_preview_ass_content)
        self.assertIsNone(preview_svc._last_preview_ass_info)
        fake_manager.clear_last_result.assert_called_once()


if __name__ == "__main__":
    unittest.main()
