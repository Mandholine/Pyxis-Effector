"""Desktop PyWebView window bootstrap, geometry persistence, and daemon lifecycle manager."""

import json
import os
import sys
import threading
import time
import traceback
from typing import Any, Callable, Dict, Optional

from infrastructure.paths import get_user_data_dir
from services.interfaces import IEventSink
from services.io_utils import atomic_write
from shell.event_sink import PyWebViewEventSink
from shell.win32_hooks import (
    apply_app_user_model_id,
    apply_pyxis_window_icon,
    disable_windows_power_throttling,
    get_win32_window_state,
    set_winforms_window_icon,
)


class WindowManager:
    """Orchestrates PyWebView window creation, lifecycle hooks, geometry persistence, and daemon handoff."""

    def __init__(
        self,
        event_sink: Optional[IEventSink] = None,
        script_dir: Optional[str] = None,
        async_daemon_hide: bool = True,
        daemon_hide_delay: float = 0.03,
    ) -> None:
        self._event_sink: IEventSink = event_sink if event_sink is not None else PyWebViewEventSink()
        self._script_dir = script_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self._async_daemon_hide = async_daemon_hide
        self._daemon_hide_delay = daemon_hide_delay

    def resolve_html_path(self) -> str:
        """Resolve ui/index.html path with cache-busting modification timestamp query parameter."""
        try:
            from infrastructure.paths import get_ui_path

            html_path = get_ui_path("index.html")
        except Exception:
            html_path = os.path.join(self._script_dir, "..", "ui", "index.html")
            if not os.path.exists(html_path):
                html_path = os.path.join(self._script_dir, "ui", "index.html")
        if os.path.exists(html_path):
            return html_path + f"?v={int(os.path.getmtime(html_path))}"
        return html_path

    @staticmethod
    def apply_uncached_bottle_headers() -> None:
        """Prevent PyWebView's Bottle HTTP server from serving stale cached local web assets."""
        try:
            import bottle

            orig_static_file = bottle.static_file

            def _pyxis_uncached_static_file(*args: Any, **kwargs: Any) -> Any:
                res = orig_static_file(*args, **kwargs)
                if hasattr(res, "headers"):
                    res.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
                    res.headers["Pragma"] = "no-cache"
                    res.headers["Expires"] = "0"
                return res

            bottle.static_file = _pyxis_uncached_static_file
        except Exception:
            pass

    @staticmethod
    def apply_webview2_browser_args() -> None:
        """Configure EdgeChromium / WebView2 CLI flags on Windows."""
        if sys.platform != "win32":
            return
        os.environ["PYWEBVIEW_GUI"] = "edgechromium"
        wv2_browser_args = (
            "--disable-features=HardwareMediaKeyHandling,MediaSessionService "
            "--disable-component-update "
            "--disable-spell-checking "
            "--disable-http-cache "
            "--disk-cache-size=1"
        )
        os.environ["COREWEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = wv2_browser_args
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = wv2_browser_args

    @staticmethod
    def persist_window_state(api: Any, window: Any) -> Optional[Dict[str, Any]]:
        """Persist current window geometry and maximized state into user_config.json."""
        win_state: Optional[Dict[str, Any]] = None
        if sys.platform == "win32":
            win_state = get_win32_window_state(window)
        else:
            try:
                saved_attr = getattr(api, "_saved_window_state", {})
                win_state = {
                    "maximized": bool(saved_attr.get("maximized", False) if isinstance(saved_attr, dict) else False),
                    "width": getattr(window, "width", 1280),
                    "height": getattr(window, "height", 720),
                    "x": getattr(window, "x", 100),
                    "y": getattr(window, "y", 100),
                }
            except Exception as e:
                print(f"[Pyxis Window State Save Error POSIX] {e}", flush=True)

        if not win_state:
            return None

        api._saved_window_state = win_state
        try:
            cfg_path = api._get_config_path()
            if os.path.exists(cfg_path):
                with open(cfg_path, "r", encoding="utf-8") as f:
                    saved_cfg = json.load(f)
                if isinstance(saved_cfg, dict):
                    saved_cfg["window_state"] = win_state
                    atomic_write(cfg_path, json.dumps(saved_cfg, indent=2))
        except Exception as e:
            print(f"[Pyxis Window State Save Error] {e}", flush=True)
        return win_state

    def build_window_handlers(
        self,
        api: Any,
        window: Any,
        saved_win_state: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Callable[..., Any]]:
        """Build PyWebView event handlers governing zoom guards, geometry tracking, and daemon close."""

        def _on_before_show() -> None:
            api.attach_webview2_zoom_guard(window)

        def _on_window_shown() -> None:
            disable_windows_power_throttling()
            api.attach_webview2_zoom_guard(window)
            apply_pyxis_window_icon(script_dir=self._script_dir)
            set_winforms_window_icon(window, script_dir=self._script_dir)
            if isinstance(saved_win_state, dict) and saved_win_state.get("maximized"):
                try:
                    window.maximize()
                except Exception:
                    pass
            api.apply_ui_zoom(notify_bounds=True)

        def _on_window_loaded() -> None:
            api.attach_webview2_zoom_guard(window)
            api.apply_ui_zoom()
            if not getattr(api, "_pool_prewarm_started", False):
                api._pool_prewarm_started = True

                def _bg_prewarm_pool() -> None:
                    try:
                        from domain.node_engine import prewarm_persistent_pool

                        prewarm_persistent_pool()
                    except Exception:
                        pass

                threading.Thread(target=_bg_prewarm_pool, name="pyxis-pool-prewarm", daemon=True).start()

        def _on_window_maximized() -> None:
            if not hasattr(api, "_saved_window_state") or not isinstance(api._saved_window_state, dict):
                api._saved_window_state = {}
            api._saved_window_state["maximized"] = True

        def _on_window_restored() -> None:
            if not hasattr(api, "_saved_window_state") or not isinstance(api._saved_window_state, dict):
                api._saved_window_state = {}
            api._saved_window_state["maximized"] = False

        def _on_window_resized(width: int, height: int) -> None:
            if not hasattr(api, "_saved_window_state") or not isinstance(api._saved_window_state, dict):
                api._saved_window_state = {}
            if not api._saved_window_state.get("maximized"):
                api._saved_window_state["width"] = width
                api._saved_window_state["height"] = height

        def _on_closing() -> bool:
            if getattr(api, "_is_handling_closing", False):
                return False
            api._is_handling_closing = True
            try:
                try:
                    api.cancel_generation()
                except Exception:
                    pass
                try:
                    api.release_lock()
                except Exception:
                    pass

                self.persist_window_state(api, window)
                config = api.get_user_config()
                is_daemon = config.get("daemon_mode", True)

                if is_daemon:
                    api._suppress_zoom_events = True

                    def _daemon_cleanup() -> None:
                        if self._daemon_hide_delay > 0:
                            time.sleep(self._daemon_hide_delay)
                        try:
                            window.hide()
                        except Exception:
                            pass
                        try:
                            self._event_sink.emit("session.suspended", None)
                        except Exception:
                            pass
                        api._suppress_zoom_events = False

                    if self._async_daemon_hide:
                        threading.Thread(target=_daemon_cleanup, daemon=True).start()
                    else:
                        _daemon_cleanup()

                    api._is_handling_closing = False
                    return False

                try:
                    api.shutdown_daemon()
                except Exception:
                    pass
                from domain.node_engine import abort_global_multiprocessing

                abort_global_multiprocessing()
                api._is_handling_closing = False
                return True
            except Exception as e:
                print(f"[Pyxis on_closing Error] {e}", flush=True)
                api._is_handling_closing = False
                return True

        return {
            "before_show": _on_before_show,
            "shown": _on_window_shown,
            "loaded": _on_window_loaded,
            "maximized": _on_window_maximized,
            "restored": _on_window_restored,
            "resized": _on_window_resized,
            "closing": _on_closing,
        }

    def attach_window_events(self, api: Any, window: Any, saved_win_state: Optional[Dict[str, Any]] = None) -> Dict[str, Callable[..., Any]]:
        """Create and bind all PyWebView event callbacks onto window.events."""
        handlers = self.build_window_handlers(api, window, saved_win_state=saved_win_state)
        window.events.before_show += handlers["before_show"]
        window.events.shown += handlers["shown"]
        window.events.loaded += handlers["loaded"]
        window.events.maximized += handlers["maximized"]
        window.events.restored += handlers["restored"]
        window.events.resized += handlers["resized"]
        window.events.closing += handlers["closing"]
        return handlers

    def run_desktop_app(
        self,
        api_factory: Callable[..., Any],
        temp_ass: str,
        result_file: str,
        lock_file: Optional[str],
        session_file: str,
        aegisub_version: str = "unknown",
        aegisub_pid: Optional[int] = None,
        engine_version: str = "1.1.4",
        app_id: str = "Mandholine.Pyxis.NodeEngine.1.1.4",
        deps_checker: Optional[Callable[[str], bool]] = None,
        webview_module: Any = None,
        daemon_factory: Any = None,
    ) -> int:
        """Execute full desktop PyWebView application lifecycle including daemon handoff."""
        apply_app_user_model_id(app_id)
        if webview_module is None:
            import webview as webview_module  # type: ignore[no-redef]

        api = None
        flask_server = None
        http_client = None
        try:
            from urllib.parse import urlparse
            from api.flask_app import DEFAULT_FLASK_HOST, DEFAULT_FLASK_PORT, start_flask_api_server
            from api.http_client import PyxisHTTPClient
            from api.sse_event_sink import CompositeEventSink, SSEEventSink

            sse_sink = SSEEventSink()
            composite_sink = CompositeEventSink(self._event_sink, sse_sink)
            self._event_sink = composite_sink

            api = api_factory(
                temp_ass,
                result_file,
                session_file,
                aegisub_version,
                lock_file=lock_file,
                event_sink=composite_sink,
            )
            self.apply_webview2_browser_args()

            env_api_url = os.environ.get("PYXIS_API_URL", "").strip()
            parsed_api = urlparse(env_api_url) if env_api_url else None
            api_host = os.environ.get("PYXIS_API_HOST") or (
                parsed_api.hostname if parsed_api and parsed_api.hostname else DEFAULT_FLASK_HOST
            )
            api_port_env = os.environ.get("PYXIS_API_PORT")
            api_port = (
                int(api_port_env)
                if (api_port_env and api_port_env.isdigit())
                else (parsed_api.port if parsed_api and parsed_api.port else DEFAULT_FLASK_PORT)
            )
            flask_server = start_flask_api_server(
                api=api,
                event_sink=sse_sink,
                host=api_host,
                port=api_port,
                serve_ui=True,
            )
            http_client = PyxisHTTPClient(base_url=flask_server.base_url)
            os.environ["PYXIS_API_URL"] = flask_server.base_url

            if deps_checker is None:
                from infrastructure.dependency_checker import ensure_dependencies as deps_checker
            if not deps_checker(api._get_config_path()):
                try:
                    http_client.release_lock()
                except Exception:
                    if hasattr(api, "release_lock"):
                        api.release_lock()
                return 1

            raw_html = self.resolve_html_path()
            query_suffix = raw_html.split("?", 1)[1] if "?" in raw_html else ""
            html_url = f"{flask_server.base_url}/index.html" + (f"?{query_suffix}" if query_suffix else "")
            initial_config = http_client.get_user_config()
            saved_win_state = initial_config.get("window_state", {})
            init_width = 1280
            init_height = 720
            if isinstance(saved_win_state, dict):
                w_val = saved_win_state.get("width")
                h_val = saved_win_state.get("height")
                if isinstance(w_val, int) and isinstance(h_val, int) and w_val >= 680 and h_val >= 420:
                    init_width = w_val
                    init_height = h_val

            window = webview_module.create_window(
                title=f"Pyxis Node Engine {engine_version}",
                url=html_url,
                width=init_width,
                height=init_height,
                min_size=(680, 420),
                background_color="#121212",
            )
            api._window = window
            self.attach_window_events(api, window, saved_win_state=saved_win_state)

            if daemon_factory is None:
                from api.ipc_server import PyxisDaemonServer as daemon_factory
            daemon_server = daemon_factory(main_api=api, window=window, event_sink=composite_sink)
            daemon_server.aegisub_pid = aegisub_pid
            daemon_server.start()
            api._daemon_server = daemon_server

            webview_module.settings["OPEN_DEVTOOLS_IN_DEBUG"] = False
            storage_path = os.path.join(get_user_data_dir(), "webview_storage")
            os.makedirs(storage_path, exist_ok=True)

            start_kwargs: Dict[str, Any] = {
                "debug": True,
                "http_server": False,
                "storage_path": storage_path,
                "private_mode": False,
            }
            if sys.platform == "win32":
                os.environ["PYWEBVIEW_GUI"] = "edgechromium"
                start_kwargs["gui"] = "edgechromium"

            webview_module.start(**start_kwargs)
            return 0
        except Exception:
            debug_file = result_file + "_debug.log"
            try:
                with open(debug_file, "w", encoding="utf-8") as error_file:
                    error_file.write(traceback.format_exc())
            except OSError:
                pass
            return 1
        finally:
            try:
                if http_client is not None:
                    try:
                        http_client.release_lock()
                    except Exception:
                        if api is not None and hasattr(api, "release_lock"):
                            api.release_lock()
                    http_client.close()
                elif api is not None and hasattr(api, "release_lock"):
                    api.release_lock()
                elif lock_file and os.path.exists(lock_file):
                    os.remove(lock_file)
            except OSError:
                pass
            if flask_server is not None:
                flask_server.stop()
