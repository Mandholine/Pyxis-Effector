"""Unit tests for WindowManager lifecycle hooks and geometry persistence."""

import json
import os
import tempfile
import types
import unittest
from unittest import mock

from shell.window_manager import WindowManager
from tests.helpers import FakeEventSink


class _EventSlot:
    def __init__(self) -> None:
        self.handlers = []

    def __iadd__(self, fn):
        self.handlers.append(fn)
        return self


class _FakeEvents:
    def __init__(self) -> None:
        self.before_show = _EventSlot()
        self.shown = _EventSlot()
        self.loaded = _EventSlot()
        self.maximized = _EventSlot()
        self.restored = _EventSlot()
        self.resized = _EventSlot()
        self.closing = _EventSlot()


class _FakeWindow:
    def __init__(self, width=1280, height=720) -> None:
        self.title = "Pyxis Node Engine Test"
        self.width = width
        self.height = height
        self.x = 40
        self.y = 50
        self.events = _FakeEvents()
        self.hidden = False
        self.maximized_called = False

    def hide(self) -> None:
        self.hidden = True

    def maximize(self) -> None:
        self.maximized_called = True


class WindowManagerTests(unittest.TestCase):
    """Verify WindowManager event attachment, geometry persistence, and daemon vs exit close."""

    def test_window_handlers_daemon_hide_and_exit_close(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = os.path.join(tmpdir, "user_config.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump({"daemon_mode": True, "theme": "dark"}, f)

            api = types.SimpleNamespace(
                _saved_window_state={},
                _is_handling_closing=False,
                _suppress_zoom_events=False,
                _get_config_path=lambda: cfg_path,
                get_user_config=lambda: json.loads(open(cfg_path, "r", encoding="utf-8").read()),
                attach_webview2_zoom_guard=mock.MagicMock(),
                apply_ui_zoom=mock.MagicMock(),
                cancel_generation=mock.MagicMock(),
                release_lock=mock.MagicMock(),
                shutdown_daemon=mock.MagicMock(),
            )
            win = _FakeWindow(width=1440, height=900)
            sink = FakeEventSink()
            wm = WindowManager(event_sink=sink, async_daemon_hide=False, daemon_hide_delay=0.0)
            handlers = wm.attach_window_events(api, win, saved_win_state={"maximized": True})

            with mock.patch("shell.window_manager.apply_pyxis_window_icon"), mock.patch(
                "shell.window_manager.set_winforms_window_icon"
            ):
                handlers["before_show"]()
                handlers["shown"]()
                handlers["loaded"]()
                handlers["resized"](1600, 950)

            self.assertTrue(win.maximized_called)
            api.attach_webview2_zoom_guard.assert_called()
            api.apply_ui_zoom.assert_called()

            with mock.patch("shell.window_manager.get_win32_window_state", return_value={
                "maximized": False, "width": 1600, "height": 950, "x": 10, "y": 20
            }):
                keep_hidden = handlers["closing"]()

            self.assertFalse(keep_hidden)
            self.assertTrue(win.hidden)
            self.assertIn(("session.suspended", None), sink.events)
            saved_cfg = json.loads(open(cfg_path, "r", encoding="utf-8").read())
            self.assertEqual(saved_cfg["window_state"]["width"], 1600)

            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump({"daemon_mode": False}, f)
            with mock.patch("shell.window_manager.get_win32_window_state", return_value=None), mock.patch(
                "domain.node_engine.abort_global_multiprocessing"
            ) as abort_mock:
                allow_close = handlers["closing"]()
            self.assertTrue(allow_close)
            api.shutdown_daemon.assert_called_once()
            abort_mock.assert_called_once()


if __name__ == "__main__":
    unittest.main()
