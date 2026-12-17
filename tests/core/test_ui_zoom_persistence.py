"""
Unit tests for persistent UI zoom handling across cold restarts and daemon reopen cycles:
- Zoom factor clamping and discrete step calculations (`_normalize_ui_zoom`, `_compute_next_ui_zoom`).
- Soft persistence of `ui_zoom` in `user_config.json` via `PyxisAPI.set_ui_zoom` / `step_ui_zoom` / `save_user_config`.
- Preservation of `ui_zoom` across partial config updates and fresh `PyxisAPI` instances (non-daemon restarts).
- Re-application of UI zoom with bounds notification inside `PyxisDaemonServer.reopen_session`.
"""

import json
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import MagicMock, patch

SRC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "PyxisNodes", "src"))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

if "webview" not in sys.modules:
    try:
        import webview  # noqa: F401
    except ValueError:
        sys.modules["webview"] = types.ModuleType("webview")

from api.facade import PyxisAPI
from api.ipc_server import PyxisDaemonServer
from services.config_service import _compute_next_ui_zoom, _normalize_ui_zoom


class TestUiZoomPersistence(unittest.TestCase):
    """Verify UI zoom normalization, config persistence, and daemon restore guarantees."""

    def _make_api(self, cfg_path):
        api = PyxisAPI.__new__(PyxisAPI)
        api.temp_ass = None
        api.result_file = None
        api.session_file = None
        api.aegisub_version = "test"
        api.lock_file = None
        api._initial_lock_file = None
        api._daemon_server = None
        api._store = None
        api._active_engine = None
        api._cached_preview_base_info = None
        api._zoom_lock = threading.Lock()
        api._window = None
        api._suppress_zoom_events = False
        api._zoom_guard_attached = False
        api._get_config_path = lambda: cfg_path
        api._get_bg_media_info = lambda: {"has_bg": False, "media_type": "none", "is_default": False}
        api._ui_zoom = _normalize_ui_zoom(api.get_user_config().get("ui_zoom", 1.0))
        return api

    def test_normalize_and_step_ui_zoom(self):
        """Zoom helpers clamp invalid inputs and step cleanly across Chromium levels."""
        self.assertEqual(_normalize_ui_zoom(None), 1.0)
        self.assertEqual(_normalize_ui_zoom(True), 1.0)
        self.assertEqual(_normalize_ui_zoom("bad"), 1.0)
        self.assertEqual(_normalize_ui_zoom(float("nan")), 1.0)
        self.assertEqual(_normalize_ui_zoom(-2.0), 1.0)
        self.assertEqual(_normalize_ui_zoom(0.1), 0.5)
        self.assertEqual(_normalize_ui_zoom(9.0), 2.5)
        self.assertEqual(_normalize_ui_zoom(1.25), 1.25)

        self.assertEqual(_compute_next_ui_zoom(1.0, 1), 1.1)
        self.assertEqual(_compute_next_ui_zoom(1.1, 1), 1.25)
        self.assertEqual(_compute_next_ui_zoom(1.0, -1), 0.9)
        self.assertEqual(_compute_next_ui_zoom(0.9, -1), 0.8)
        self.assertEqual(_compute_next_ui_zoom(0.8, -1), 0.75)
        self.assertEqual(_compute_next_ui_zoom(1.5, 0), 1.0)
        self.assertEqual(_compute_next_ui_zoom(2.5, 1), 2.5)
        self.assertEqual(_compute_next_ui_zoom(0.5, -1), 0.5)

    def test_ui_zoom_persists_across_restarts_and_partial_saves(self):
        """Setting UI zoom persists across cold restarts and survives unrelated save_user_config calls."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_path = os.path.join(tmp_dir, "user_config.json")
            api1 = self._make_api(cfg_path)
            self.assertEqual(api1.get_ui_zoom(), 1.0)

            with patch.object(api1, "apply_ui_zoom", return_value=True) as mock_apply:
                res1 = api1.step_ui_zoom(1)
                self.assertTrue(res1["success"])
                self.assertEqual(res1["ui_zoom"], 1.1)
                mock_apply.assert_called_once_with(1.1)

                res2 = api1.step_ui_zoom(1)
                self.assertEqual(res2["ui_zoom"], 1.25)

            # Unrelated partial config update must preserve ui_zoom
            self.assertTrue(api1.save_user_config({"theme": "violet", "daemon_mode": False}))

            with open(cfg_path, "r", encoding="utf-8") as fp:
                disk_cfg = json.load(fp)
            self.assertEqual(disk_cfg["ui_zoom"], 1.25)
            self.assertEqual(disk_cfg["theme"], "violet")

            # Simulate closing without daemon and reopening a brand-new PyxisAPI instance
            api2 = self._make_api(cfg_path)
            self.assertEqual(api2.get_ui_zoom(), 1.25)
            self.assertEqual(api2.get_user_config()["ui_zoom"], 1.25)

            # Reset via Ctrl+0 equivalent
            with patch.object(api2, "apply_ui_zoom", return_value=True):
                res_reset = api2.step_ui_zoom(0)
                self.assertEqual(res_reset["ui_zoom"], 1.0)

            api3 = self._make_api(cfg_path)
            self.assertEqual(api3.get_ui_zoom(), 1.0)

    def test_daemon_reopen_session_reapplies_ui_zoom(self):
        """Daemon reopen_session keeps and re-applies persisted UI zoom after showing the window."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_path = os.path.join(tmp_dir, "user_config.json")
            api = self._make_api(cfg_path)
            with patch.object(api, "apply_ui_zoom", return_value=True):
                api.set_ui_zoom(1.5)

            fake_window = MagicMock()
            fake_window.title = "Pyxis Node Engine Test"
            daemon = PyxisDaemonServer(main_api=api, window=fake_window)

            apply_calls = []
            with patch.object(api, "apply_ui_zoom", side_effect=lambda *a, **kw: apply_calls.append((a, kw)) or True), \
                 patch.object(daemon, "bring_to_foreground", return_value=True):
                ok = daemon.reopen_session({"aegisub_version": "3.4.2"})
                self.assertTrue(ok)
                # Wait briefly for deferred zoom reapply timer (120ms)
                time.sleep(0.22)

            self.assertGreaterEqual(len(apply_calls), 2)
            self.assertEqual(apply_calls[0][1].get("notify_bounds"), True)
            self.assertFalse(api._suppress_zoom_events)
            fake_window.show.assert_called_once()


if __name__ == "__main__":
    unittest.main()
