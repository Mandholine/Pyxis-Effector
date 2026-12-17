"""Unit tests for shell file dialog and OS shell adapters."""

import sys
import types
import unittest
from unittest import mock

from services.interfaces import IDialogProvider, IOsShell
from shell.dialog_provider import (
    CompositeDialogProvider,
    PyWebViewDialogProvider,
    TkinterDialogProvider,
    _parse_tk_filetypes,
)
from shell.os_shell import DesktopOsShell


class DialogProviderTests(unittest.TestCase):
    """Verify IDialogProvider conformance, filter parsing, PyWebView, and fallback behavior."""

    def test_parse_tk_filetypes_converts_semicolon_filters(self):
        parsed = _parse_tk_filetypes(("Images (*.png;*.jpg)", "All Files (*.*)"))
        self.assertEqual(parsed, [("Images", "*.png *.jpg"), ("All Files", "*.*")])
        self.assertEqual(_parse_tk_filetypes(None), [("All Files", "*.*")])

    def test_pywebview_dialog_provider_open_and_save(self):
        fake_window = mock.MagicMock()
        fake_window.create_file_dialog.side_effect = [["C:/chosen/a.png"], "C:/chosen/b.json", None]

        fake_wv = types.SimpleNamespace(OPEN_DIALOG=10, SAVE_DIALOG=30, windows=[fake_window])
        with mock.patch.dict(sys.modules, {"webview": fake_wv}):
            provider = PyWebViewDialogProvider(window_provider=lambda: fake_window)
            self.assertIsInstance(provider, IDialogProvider)
            self.assertEqual(provider.open_file(file_types=("Images (*.png)",)), "C:/chosen/a.png")
            self.assertEqual(
                provider.save_file(default_filename="theme.json", file_types=("JSON (*.json)",)),
                "C:/chosen/b.json",
            )
            self.assertIsNone(provider.open_file())

    def test_composite_provider_falls_back_when_primary_unavailable(self):
        primary = PyWebViewDialogProvider(window_provider=lambda: None)
        fallback = mock.MagicMock(spec=TkinterDialogProvider)
        fallback.open_file.return_value = "D:/fallback/img.png"
        fallback.save_file.return_value = "D:/fallback/out.mp4"

        comp = CompositeDialogProvider(primary=primary, fallback=fallback)
        self.assertIsInstance(comp, IDialogProvider)
        self.assertEqual(comp.open_file(title="Open"), "D:/fallback/img.png")
        self.assertEqual(comp.save_file(default_filename="clip.mp4"), "D:/fallback/out.mp4")


class DesktopOsShellTests(unittest.TestCase):
    """Verify DesktopOsShell URL whitelisting and window hide/close behavior."""

    def test_open_external_url_and_window_controls(self):
        opened = []
        fake_win = mock.MagicMock()
        exited = []
        shell = DesktopOsShell(
            window_provider=lambda: fake_win,
            url_opener=lambda u: opened.append(u),
            exit_fn=lambda code: exited.append(code),
        )
        self.assertIsInstance(shell, IOsShell)
        self.assertTrue(shell.open_external_url("https://example.com"))
        self.assertTrue(shell.open_external_url("mailto:dev@example.com"))
        self.assertFalse(shell.open_external_url("javascript:alert(1)"))
        self.assertFalse(shell.open_external_url("file:///C:/secret.txt"))
        self.assertEqual(opened, ["https://example.com", "mailto:dev@example.com"])

        shell.hide_window()
        fake_win.hide.assert_called_once()
        shell.close_window()
        fake_win.destroy.assert_called_once()

        headless = DesktopOsShell(window_provider=lambda: None, exit_fn=lambda code: exited.append(code))
        headless.close_window()
        self.assertEqual(exited, [0])


if __name__ == "__main__":
    unittest.main()
