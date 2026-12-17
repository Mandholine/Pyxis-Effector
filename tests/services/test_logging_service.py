"""Unit tests for LoggingService, _LogBufferStream, base interfaces, and atomic_write."""

import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

from services.interfaces import IDialogProvider, IEventSink, IOsShell, NullEventSink
from services.io_utils import atomic_write
from services.logging_service import LoggingService, _LogBufferStream


class TestLoggingServiceAndBasePorts(unittest.TestCase):
    """Verify ring-buffer logging, JS/player logging, base ports, and atomic writes."""

    def setUp(self):
        """Snapshot and clear the shared log buffer before each test."""
        self._saved_buffer = list(_LogBufferStream._buffer)
        self._saved_max = _LogBufferStream._max_buffer
        _LogBufferStream.clear()

    def tearDown(self):
        """Restore the shared log buffer state after each test."""
        _LogBufferStream._max_buffer = self._saved_max
        _LogBufferStream._buffer[:] = self._saved_buffer

    def test_log_buffer_stream_circular_capacity_and_mirroring(self):
        """Ensure _LogBufferStream enforces _max_buffer and mirrors writes."""
        mirror = io.StringIO()
        stream = _LogBufferStream(original_stream=mirror)
        _LogBufferStream._max_buffer = 3

        for idx in range(5):
            stream.write(f"line-{idx}\n")
        stream.flush()

        self.assertEqual(
            _LogBufferStream.get_logs(),
            ["line-2\n", "line-3\n", "line-4\n"],
        )
        self.assertEqual(
            mirror.getvalue(),
            "line-0\nline-1\nline-2\nline-3\nline-4\n",
        )

        snapshot = _LogBufferStream.get_logs()
        snapshot.append("mutated")
        self.assertEqual(len(_LogBufferStream.get_logs()), 3)

    def test_logging_service_console_get_and_clear(self):
        """Ensure LoggingService retrieves and clears console logs cleanly."""
        stream = _LogBufferStream()
        stream.write("hello console\n")

        service = LoggingService()
        res = service.get_console_logs()
        self.assertTrue(res["success"])
        self.assertEqual(res["logs"], ["hello console\n"])

        cleared = service.clear_console_logs()
        self.assertEqual(cleared, {"success": True})
        self.assertEqual(service.get_console_logs()["logs"], [])

    def test_logging_service_js_error_and_info_capture(self):
        """Ensure log_js_error and log_js_info emit tagged messages to stdout."""
        capture = io.StringIO()
        tee = _LogBufferStream(original_stream=capture)
        prev_stdout = sys.stdout
        sys.stdout = tee
        try:
            service = LoggingService()
            self.assertTrue(service.log_js_error("boom"))
            self.assertTrue(service.log_js_info("ready"))
        finally:
            sys.stdout = prev_stdout

        logs = _LogBufferStream.get_logs()
        joined = "".join(logs)
        self.assertIn("[Pyxis JS ERROR] boom", joined)
        self.assertIn("[Pyxis JS INFO] ready", joined)

    def test_logging_service_player_event_bounded_buffer(self):
        """Ensure log_player_event stores bounded entries without polluting console logs."""
        service = LoggingService(max_player_events=2)
        self.assertTrue(service.log_player_event("ev-1"))
        self.assertTrue(service.log_player_event("ev-2"))
        self.assertTrue(service.log_player_event("ev-3"))

        self.assertEqual(service.get_player_events(), ["ev-2", "ev-3"])
        self.assertEqual(_LogBufferStream.get_logs(), [])

        service.clear_player_events()
        self.assertEqual(service.get_player_events(), [])

    def test_atomic_write_in_sandbox(self):
        """Ensure atomic_write creates directories, overwrites atomically, and leaves no .tmp."""
        with tempfile.TemporaryDirectory(prefix="pyxis_atomic_test_") as tmp_dir:
            target = Path(tmp_dir) / "nested" / "dir" / "state.json"
            atomic_write(str(target), '{"a": 1}')
            self.assertTrue(target.is_file())
            self.assertEqual(target.read_text(encoding="utf-8"), '{"a": 1}')
            self.assertFalse(Path(str(target) + ".tmp").exists())

            atomic_write(str(target), '{"a": 2, "text": "Pyxis"}')
            self.assertEqual(target.read_text(encoding="utf-8"), '{"a": 2, "text": "Pyxis"}')
            self.assertFalse(Path(str(target) + ".tmp").exists())

    def test_base_interfaces_and_null_event_sink(self):
        """Ensure NullEventSink satisfies IEventSink and protocols are runtime checkable."""
        sink = NullEventSink()
        self.assertIsInstance(sink, IEventSink)
        self.assertIsNone(sink.emit("ui.zoom", {"zoom": 1.0}))
        self.assertTrue(hasattr(IDialogProvider, "open_file"))
        self.assertTrue(hasattr(IDialogProvider, "save_file"))
        self.assertTrue(hasattr(IOsShell, "open_external_url"))

    def test_no_gui_imports_in_layer_modules(self):
        """Ensure services.interfaces, logging_service, and io_utils do not import GUI libs."""
        src_dir = Path(__file__).resolve().parents[2] / "PyxisNodes" / "src"
        for rel in (
            "services/interfaces.py",
            "services/logging_service.py",
            "services/io_utils.py",
        ):
            content = (src_dir / rel).read_text(encoding="utf-8")
            self.assertNotIn("import webview", content)
            self.assertNotIn("import tkinter", content)


if __name__ == "__main__":
    unittest.main()
