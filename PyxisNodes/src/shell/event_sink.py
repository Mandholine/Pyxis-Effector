"""Single PyWebView IEventSink translator dispatching canonical events to evaluate_js."""

import json
import threading
from typing import Any, Callable, Optional


def _default_window_provider() -> Any:
    import webview

    if getattr(webview, "windows", None):
        return webview.windows[0]
    return None


class PyWebViewEventSink:
    """Translate canonical backend events into frontend JavaScript callbacks."""

    def __init__(
        self,
        window_provider: Optional[Callable[[], Any]] = None,
        async_dispatch: bool = True,
        on_audio_loading_provider: Optional[Callable[[], Optional[Callable[[bool, str], Any]]]] = None,
        on_audio_progress_provider: Optional[Callable[[], Optional[Callable[[int, str], Any]]]] = None,
    ) -> None:
        self._window_provider = window_provider or _default_window_provider
        self._async_dispatch = async_dispatch
        self._on_audio_loading_provider = on_audio_loading_provider
        self._on_audio_progress_provider = on_audio_progress_provider

    def _eval_js(self, js_code: str, background: bool = False) -> None:
        window = self._window_provider()
        if window is None or not hasattr(window, "evaluate_js"):
            return
        if background and self._async_dispatch:
            threading.Thread(target=lambda: window.evaluate_js(js_code), daemon=True).start()
            return
        try:
            window.evaluate_js(js_code)
        except Exception:
            pass

    def emit(self, event_name: str, payload: Any = None) -> None:
        """Dispatch a typed backend event to its registered frontend JS handler."""
        if event_name == "ui.zoom":
            zoom_val = payload.get("zoom", 1.0) if isinstance(payload, dict) else float(payload)
            self._eval_js(
                f"if (window.__pyxis_apply_ui_zoom) window.__pyxis_apply_ui_zoom({float(zoom_val)});"
            )
            return

        if event_name == "generation.progress":
            if isinstance(payload, dict):
                js_arg = json.dumps(payload)
            else:
                js_arg = str(int(float(payload)))
            self._eval_js(
                f"if (typeof window.__pyxis_on_progress === 'function') window.__pyxis_on_progress({js_arg});"
            )
            return

        if event_name == "preview.loading":
            data = payload if isinstance(payload, dict) else {}
            is_loading = bool(data.get("is_loading", False))
            message_key = str(data.get("message_key", "preview.converting_audio"))
            cb = self._on_audio_loading_provider() if self._on_audio_loading_provider else None
            if callable(cb):
                try:
                    cb(is_loading, message_key)
                except Exception:
                    pass
            js_val = "true" if is_loading else "false"
            js_code = (
                f"if (typeof window.__pyxis_set_preview_loading === 'function') {{"
                f"  window.__pyxis_set_preview_loading({js_val}, '{message_key}');"
                f"}} else if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.setAllPlayersLoading === 'function') {{"
                f"  window.PyxisNodePlayerManager.setAllPlayersLoading({js_val}, '{message_key}');"
                f"}} else if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.setPlayerLoading === 'function') {{"
                f"  const nid = window.__pyxis_active_preview_node_id || Object.keys(window.PyxisNodePlayerManager.activePlayers || {{}})[0];"
                f"  if (nid) window.PyxisNodePlayerManager.setPlayerLoading(nid, {js_val}, '{message_key}');"
                f"}}"
            )
            self._eval_js(js_code, background=True)
            return

        if event_name == "preview.progress":
            if isinstance(payload, dict):
                pct = int(payload.get("percent", 0))
                speed = str(payload.get("speed", ""))
                js_str = json.dumps(payload)
            else:
                pct = int(float(payload)) if payload is not None else 0
                speed = ""
                js_str = str(pct)
            cb = self._on_audio_progress_provider() if self._on_audio_progress_provider else None
            if callable(cb):
                try:
                    cb(pct, speed)
                except Exception:
                    pass
            js_code = (
                f"if (typeof window.__pyxis_on_preview_progress === 'function') {{"
                f"  window.__pyxis_on_preview_progress({js_str});"
                f"}}"
            )
            self._eval_js(js_code, background=True)
            return

        if event_name == "session.suspended":
            self._eval_js(
                "if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.suspendForDaemon === 'function') window.PyxisNodePlayerManager.suspendForDaemon();"
            )
            return

        if event_name == "session.reopened":
            self._eval_js(
                "if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.resumeFromDaemon === 'function') window.PyxisNodePlayerManager.resumeFromDaemon(); if (window.__pyxis_reload_subtitles) window.__pyxis_reload_subtitles();"
            )
            return
