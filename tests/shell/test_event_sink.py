"""Unit tests for PyWebViewEventSink canonical event -> JS dispatch translation."""

import unittest

from services.interfaces import IEventSink
from shell.event_sink import PyWebViewEventSink


class _FakeWindow:
    def __init__(self) -> None:
        self.scripts = []

    def evaluate_js(self, script: str) -> None:
        self.scripts.append(script)


class PyWebViewEventSinkTests(unittest.TestCase):
    """Verify canonical backend events translate cleanly to expected JS handlers."""

    def test_emits_all_canonical_events(self):
        fake_win = _FakeWindow()
        loading_calls = []
        progress_calls = []

        sink = PyWebViewEventSink(
            window_provider=lambda: fake_win,
            async_dispatch=False,
            on_audio_loading_provider=lambda: (lambda is_loading, key: loading_calls.append((is_loading, key))),
            on_audio_progress_provider=lambda: (lambda pct, spd: progress_calls.append((pct, spd))),
        )
        self.assertIsInstance(sink, IEventSink)

        sink.emit("ui.zoom", {"zoom": 1.25})
        sink.emit("generation.progress", {"percent": 42, "phase": "render"})
        sink.emit("preview.loading", {"is_loading": True, "message_key": "preview.converting_audio"})
        sink.emit("preview.progress", {"percent": 80, "speed": "10.0x"})
        sink.emit("session.suspended", None)
        sink.emit("session.reopened", None)

        self.assertEqual(loading_calls, [(True, "preview.converting_audio")])
        self.assertEqual(progress_calls, [(80, "10.0x")])
        self.assertEqual(len(fake_win.scripts), 6)
        self.assertIn("__pyxis_apply_ui_zoom(1.25)", fake_win.scripts[0])
        self.assertIn("__pyxis_on_progress", fake_win.scripts[1])
        self.assertIn('"percent": 42', fake_win.scripts[1])
        self.assertIn("__pyxis_set_preview_loading(true, 'preview.converting_audio')", fake_win.scripts[2])
        self.assertIn("__pyxis_on_preview_progress", fake_win.scripts[3])
        self.assertIn("suspendForDaemon()", fake_win.scripts[4])
        self.assertIn("resumeFromDaemon()", fake_win.scripts[5])
        self.assertIn("__pyxis_reload_subtitles", fake_win.scripts[5])


if __name__ == "__main__":
    unittest.main()
