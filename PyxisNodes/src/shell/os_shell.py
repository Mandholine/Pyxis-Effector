"""OS shell integration provider implementing IOsShell for desktop execution."""

import sys
import webbrowser
from typing import Any, Callable, Optional


def _default_window_provider() -> Any:
    import webview

    if getattr(webview, "windows", None):
        return webview.windows[0]
    return None


class DesktopOsShell:
    """Implements IOsShell actions: safe external URL opening and desktop window hide/close."""

    _ALLOWED_PREFIXES = ("https://", "http://", "mailto:")

    def __init__(
        self,
        window_provider: Optional[Callable[[], Any]] = None,
        url_opener: Optional[Callable[[str], Any]] = None,
        exit_fn: Optional[Callable[[int], Any]] = None,
    ) -> None:
        self._window_provider = window_provider or _default_window_provider
        self._url_opener = url_opener or webbrowser.open
        self._exit_fn = exit_fn or sys.exit

    def open_external_url(self, url: str) -> bool:
        """Open a validated URL (https://, http://, or mailto:) in the default OS handler."""
        try:
            url_str = str(url or "").strip()
            if any(url_str.startswith(prefix) for prefix in self._ALLOWED_PREFIXES):
                self._url_opener(url_str)
                return True
        except Exception:
            pass
        return False

    def hide_window(self) -> None:
        """Hide the active desktop window without shutting down a daemon session."""
        window = self._window_provider()
        if window is not None and hasattr(window, "hide"):
            try:
                window.hide()
            except Exception:
                pass

    def close_window(self) -> None:
        """Destroy the active desktop window, or exit the process when headless."""
        window = self._window_provider()
        if window is not None and hasattr(window, "destroy"):
            try:
                window.destroy()
                return
            except Exception:
                pass
        self._exit_fn(0)
