"""Unit tests for SessionService and GraphService."""

import json
import tempfile
import unittest
from pathlib import Path

from services.graph_service import GraphService
from services.session_service import SessionService
from tests.helpers import FakeEventSink, PYXIS_ROOT, make_minimal_graph, write_minimal_ass


class TestSessionAndGraphServices(unittest.TestCase):
    """Verify IPC session management, lock cleanup, manifest, validation, estimation, and GraphEngine execution."""

    def test_session_service_roundtrip_locks_and_ipc_update(self):
        """Ensure SessionService saves/reads session JSON, releases locks, and rotates IPC paths."""
        with tempfile.TemporaryDirectory(prefix="pyxis_sess_test_") as tmp_dir:
            tmp_path = Path(tmp_dir)
            lock_1 = tmp_path / "run1.lock"
            lock_2 = tmp_path / "run2.lock"
            lock_1.write_text("1", encoding="utf-8")
            lock_2.write_text("2", encoding="utf-8")
            session_file = tmp_path / "session.json"

            svc = SessionService(
                temp_ass=str(tmp_path / "in1.ass"),
                result_file=str(tmp_path / "out1.ass"),
                session_file=str(session_file),
                aegisub_version="3.4.2",
                lock_file=str(lock_1),
            )
            self.assertEqual(svc.get_session_graph(), "")

            graph = make_minimal_graph()
            self.assertTrue(svc.save_session(graph))
            loaded = json.loads(svc.get_session_graph())
            self.assertEqual(len(loaded["nodes"]), 1)

            svc.update_ipc_paths(
                temp_ass=str(tmp_path / "in2.ass"),
                result_file=str(tmp_path / "out2.ass"),
                lock_file=str(lock_2),
                aegisub_version="3.4.3",
            )
            self.assertFalse(lock_1.exists())
            self.assertTrue(lock_2.exists())
            self.assertEqual(svc.aegisub_version, "3.4.3")

            svc.release_lock()
            self.assertFalse(lock_2.exists())
            self.assertIsNone(svc.lock_file)

    def test_graph_service_manifest_validation_and_estimation(self):
        """Ensure GraphService returns manifest, validates valid/invalid graphs, and estimates workload."""
        with tempfile.TemporaryDirectory(prefix="pyxis_graph_val_") as tmp_dir:
            tmp_path = Path(tmp_dir)
            ass_path = write_minimal_ass(tmp_path, "input.ass")

            svc = GraphService()
            manifest_raw = svc.get_manifest()
            self.assertIsInstance(manifest_raw, str)
            manifest = json.loads(manifest_raw)
            self.assertIn("data_nodes", manifest)
            self.assertIn("system_nodes", manifest)
            self.assertIn("System", manifest["system_nodes"])
            self.assertIn("Basics", manifest["data_nodes"])

            valid_graph = make_minimal_graph()
            val_ok = svc.validate_graph(valid_graph, ass_path=str(ass_path))
            self.assertTrue(val_ok["success"])
            self.assertFalse(val_ok["has_critical"])

            invalid_graph = {"nodes": [], "links": []}
            val_bad = svc.validate_graph(invalid_graph, ass_path=str(ass_path))
            self.assertTrue(val_bad["success"])
            self.assertTrue(val_bad["has_critical"])

            est = svc.estimate_workload(valid_graph, temp_ass=str(ass_path))
            self.assertIn("estimated_lines", est)
            self.assertEqual(est["input_lines"], 1)
            self.assertGreater(est["estimated_lines"], 0)

    def test_graph_service_process_graph_and_progress_events(self):
        """Ensure process_graph writes #PYXIS_USED_IDX, generates lines, releases lock, and emits progress."""
        with tempfile.TemporaryDirectory(prefix="pyxis_graph_proc_") as tmp_dir:
            tmp_path = Path(tmp_dir)
            ass_path = write_minimal_ass(tmp_path, "input.ass")
            result_path = tmp_path / "result.ass"
            session_path = tmp_path / "session.json"
            lock_path = tmp_path / "active.lock"
            lock_path.write_text("locked", encoding="utf-8")

            session_svc = SessionService(
                temp_ass=str(ass_path),
                result_file=str(result_path),
                session_file=str(session_path),
                lock_file=str(lock_path),
            )
            sink = FakeEventSink()
            graph_svc = GraphService(event_sink=sink)

            graph = make_minimal_graph()
            res = graph_svc.process_graph(
                graph,
                temp_ass=str(ass_path),
                result_file=str(result_path),
                session_service=session_svc,
            )

            self.assertTrue(res["success"], msg=res.get("error"))
            self.assertFalse(res["cancelled"])
            self.assertGreater(res["lines_generated"], 0)

            self.assertTrue(result_path.is_file())
            result_text = result_path.read_text(encoding="utf-8")
            self.assertIn("#PYXIS_USED_IDX:", result_text)
            self.assertIn("Dialogue:", result_text)
            self.assertTrue(session_path.is_file())
            self.assertFalse(lock_path.exists())

            progress_events = [ev for ev in sink.events if ev[0] == "generation.progress"]
            self.assertGreater(len(progress_events), 0)

    def test_graph_service_cancel_generation_sets_flag(self):
        """Ensure cancel_generation marks active engine cancelled and returns status."""
        class _DummyFlag:
            def __init__(self):
                self.value = False

        class _DummyEngine:
            def __init__(self):
                self.is_cancelled = False
                self.shared_cancel_flag = _DummyFlag()

        svc = GraphService()
        dummy = _DummyEngine()
        svc._active_engine = dummy
        res = svc.cancel_generation()
        self.assertEqual(res, {"success": True, "cancelled": True})
        self.assertTrue(dummy.is_cancelled)
        self.assertTrue(dummy.shared_cancel_flag.value)

    def test_no_gui_imports_in_t04_services(self):
        """Ensure session_service and graph_service contain zero webview or tkinter imports."""
        src_dir = PYXIS_ROOT / "src"
        for rel in ("services/session_service.py", "services/graph_service.py"):
            content = (src_dir / rel).read_text(encoding="utf-8")
            self.assertNotIn("import webview", content)
            self.assertNotIn("import tkinter", content)


if __name__ == "__main__":
    unittest.main()
