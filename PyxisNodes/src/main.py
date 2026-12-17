# Pyxis Effector - Plugin for Aegisub
# Copyright (C) 2026 @mandholine, @effector2, @pholguinc
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation version 3.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.
# For any question you can visit: https://discord.gg/fsxRESeQZN

"""Pyxis Effector — Composition Root & PyWebView application bootstrap.

Wires infrastructure adapters, application services, and the ``PyxisAPI``
interface adapter, then launches the native PyWebView window and local IPC
daemon server.
"""

import atexit
import json
import os
import socketserver
import sys
import threading
import traceback
import wsgiref.simple_server

from paths import TEMPLATES_DIR, get_bin_path, get_user_data_dir  # noqa: F401

socketserver.TCPServer.request_queue_size = 256
wsgiref.simple_server.WSGIServer.request_queue_size = 256

from infrastructure.filesystem import (
    atomic_write as _atomic_write,
    to_int_or_default as _to_int_or_default,
)
from infrastructure.logging_buffer import (
    LogBufferStream as _LogBufferStream,
    install_log_buffer,
)
from infrastructure.window_lifecycle import (
    apply_pyxis_window_icon as _apply_pyxis_window_icon,
    cleanup_at_exit as _cleanup_at_exit,
    setup_windows_job_object as _setup_windows_job_object,
)

ORIGINAL_STDOUT, ORIGINAL_STDERR, GLOBAL_STDOUT_STREAM, GLOBAL_STDERR_STREAM = install_log_buffer()

import webview

try:
    import webview.http

    if hasattr(webview.http, "WSGIServer"):
        webview.http.WSGIServer.request_queue_size = 256
except Exception:
    pass

try:
    from version import (
        PYXIS_APP_ID,
        PYXIS_CLIENT_AUTH,
        PYXIS_FULL_VERSION,
        PYXIS_STAGE,
        PYXIS_VERSION as PYXIS_ENGINE_VERSION,
        PYXIS_VERSION_STRING,
    )
except ImportError:
    PYXIS_ENGINE_VERSION = "1.1.4"
    PYXIS_APP_ID = "Mandholine.Pyxis.NodeEngine.1.1.4"
    PYXIS_CLIENT_AUTH = "pyxis-beta-1.1.4-client"
    PYXIS_STAGE = "Beta"
    PYXIS_FULL_VERSION = "Beta v1.1.4"
    PYXIS_VERSION_STRING = "v1.1.4"

if sys.platform == "win32":
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(PYXIS_APP_ID)
    except Exception:
        pass

_GLOBAL_JOB_OBJECT = _setup_windows_job_object()
atexit.register(_cleanup_at_exit)

# Re-export the interface adapter so existing callers (`from main import PyxisAPI`) remain intact.
from interfaces.pywebview_api import PyxisAPI  # noqa: E402, F401


def _persist_window_state(api, win_state):
    """Persist window geometry state into the user configuration file."""
    api._saved_window_state = win_state
    cfg_path = api._get_config_path()
    if os.path.exists(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as f:
            saved_cfg = json.load(f)
        if isinstance(saved_cfg, dict):
            saved_cfg["window_state"] = win_state
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(saved_cfg, f, indent=2)


def _find_window_hwnd_win32(window):
    """Locate the Win32 window handle (HWND) belonging to this process."""
    import ctypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    con_hwnd = kernel32.GetConsoleWindow() if hasattr(kernel32, "GetConsoleWindow") else None
    my_pid = os.getpid()
    found_hwnd = None
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def enum_cb(h, _l):
        nonlocal found_hwnd
        if con_hwnd and h == con_hwnd:
            return True
        cls_buff = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(h, cls_buff, 64)
        if cls_buff.value == "ConsoleWindowClass":
            return True
        lp = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(h, ctypes.byref(lp))
        if lp.value == my_pid:
            length = user32.GetWindowTextLengthW(h)
            if length > 0:
                buff = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(h, buff, length + 1)
                if (
                    buff.value == window.title
                    or (getattr(window, "title", None) and str(window.title) in buff.value)
                    or "Pyxis Node Engine" in buff.value
                ):
                    found_hwnd = h
                    return False
        return True

    user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
    if not found_hwnd and getattr(window, "title", None):
        found_hwnd = user32.FindWindowW(None, str(window.title))
    return found_hwnd


def main():
    """Main application bootstrap entry point for Pyxis Effector."""
    try:
        from process_utils import start_parent_watchdog

        start_parent_watchdog()
    except Exception:
        pass

    script_dir = os.path.dirname(os.path.abspath(__file__))
    user_temp_dir = os.path.join(get_user_data_dir(), "temp")
    os.makedirs(user_temp_dir, exist_ok=True)

    temp_ass = sys.argv[1] if len(sys.argv) > 1 else os.path.join(user_temp_dir, "pyxis_temp.ass")
    result_file = sys.argv[2] if len(sys.argv) > 2 else os.path.join(user_temp_dir, "pyxis_result.txt")
    lock_file = sys.argv[3] if len(sys.argv) > 3 else os.path.join(user_temp_dir, "pyxis_lock.txt")
    session_file = sys.argv[4] if len(sys.argv) > 4 else os.path.join(user_temp_dir, "pyxis_session.json")
    aegisub_version = sys.argv[5] if len(sys.argv) > 5 else "unknown"
    aegisub_pid = int(sys.argv[6]) if (len(sys.argv) > 6 and sys.argv[6].isdigit()) else None

    from pyxis_daemon import PyxisDaemonServer, check_daemon_running, notify_daemon_reopen

    daemon_info = check_daemon_running()
    if daemon_info:
        reopen_payload = {
            "temp_ass": temp_ass,
            "result_file": result_file,
            "lock_file": lock_file,
            "session_file": session_file,
            "aegisub_version": aegisub_version,
            "aegisub_pid": aegisub_pid,
        }
        if notify_daemon_reopen(reopen_payload):
            sys.exit(0)

    try:
        from urllib.parse import urlparse
        from api import DEFAULT_API_HOST, DEFAULT_API_PORT, start_api_server
        from api_client import PyxisAPIClient

        api = PyxisAPI(temp_ass, result_file, session_file, aegisub_version, lock_file=lock_file)

        env_api_url = os.environ.get("PYXIS_API_URL", "").strip()
        parsed_api = urlparse(env_api_url) if env_api_url else None
        api_host = os.environ.get("PYXIS_API_HOST") or (parsed_api.hostname if parsed_api and parsed_api.hostname else DEFAULT_API_HOST)
        api_port_env = os.environ.get("PYXIS_API_PORT")
        api_port = int(api_port_env) if (api_port_env and api_port_env.isdigit()) else (parsed_api.port if parsed_api and parsed_api.port else DEFAULT_API_PORT)

        flask_server = start_api_server(api, host=api_host, port=api_port, serve_web=True)
        api_client = PyxisAPIClient(base_url=flask_server.base_url)
        os.environ["PYXIS_API_URL"] = flask_server.base_url

        if sys.platform == "win32":
            os.environ["PYWEBVIEW_GUI"] = "edgechromium"

        from dependency_checker import ensure_dependencies

        if not ensure_dependencies(api._get_config_path()):
            try:
                api_client.release_lock()
            except Exception:
                pass
            sys.exit(1)

        try:
            from paths import get_web_path

            html_path = get_web_path("index.html")
        except Exception:
            html_path = os.path.join(script_dir, "..", "web", "index.html")
            if not os.path.exists(html_path):
                html_path = os.path.join(script_dir, "web", "index.html")

        cache_bust = int(os.path.getmtime(html_path)) if os.path.exists(html_path) else 0
        html_url = f"{flask_server.base_url}/index.html?v={cache_bust}"
        initial_config = api_client.get_user_config()
        saved_win_state = initial_config.get("window_state", {})
        init_width, init_height = 1280, 720
        if isinstance(saved_win_state, dict):
            w_val = saved_win_state.get("width")
            h_val = saved_win_state.get("height")
            if isinstance(w_val, int) and isinstance(h_val, int) and w_val >= 680 and h_val >= 420:
                init_width, init_height = w_val, h_val

        if sys.platform == "win32":
            wv2_browser_args = (
                "--disable-features=HardwareMediaKeyHandling,MediaSessionService "
                "--disable-component-update "
                "--disable-http-cache "
                "--disk-cache-size=1"
            )
            os.environ["COREWEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = wv2_browser_args
            os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = wv2_browser_args

        window = webview.create_window(
            title=f"Pyxis Node Engine {PYXIS_ENGINE_VERSION}",
            url=html_url,
            width=init_width,
            height=init_height,
            min_size=(680, 420),
            background_color="#121212",
        )

        def _on_window_shown():
            try:
                _apply_pyxis_window_icon()
            except Exception:
                pass
            if sys.platform == "win32":
                try:
                    try:
                        from paths import get_web_path

                        ico_path = get_web_path("icon.ico")
                    except Exception:
                        ico_path = os.path.join(script_dir, "..", "web", "icon.ico")
                        if not os.path.exists(ico_path):
                            ico_path = os.path.join(script_dir, "web", "icon.ico")
                    if os.path.exists(ico_path) and hasattr(window, "native") and window.native:
                        import importlib

                        clr = importlib.import_module("clr")
                        clr.AddReference("System.Drawing")
                        sys_drawing = importlib.import_module("System.Drawing")
                        window.native.Icon = getattr(sys_drawing, "Icon")(ico_path)
                except Exception:
                    pass
            if isinstance(saved_win_state, dict) and saved_win_state.get("maximized"):
                try:
                    window.maximize()
                except Exception:
                    pass

        window.events.shown += _on_window_shown

        def on_window_maximized():
            if not hasattr(api, "_saved_window_state") or not isinstance(api._saved_window_state, dict):
                api._saved_window_state = {}
            api._saved_window_state["maximized"] = True

        def on_window_restored():
            if not hasattr(api, "_saved_window_state") or not isinstance(api._saved_window_state, dict):
                api._saved_window_state = {}
            api._saved_window_state["maximized"] = False

        def on_window_resized(width, height):
            if not hasattr(api, "_saved_window_state") or not isinstance(api._saved_window_state, dict):
                api._saved_window_state = {}
            if not api._saved_window_state.get("maximized"):
                api._saved_window_state["width"] = width
                api._saved_window_state["height"] = height

        window.events.maximized += on_window_maximized
        window.events.restored += on_window_restored
        window.events.resized += on_window_resized

        daemon_server = PyxisDaemonServer(main_api=api, window=window, api_client=api_client)
        daemon_server.aegisub_pid = aegisub_pid
        daemon_server.start()
        api._daemon_server = daemon_server

        def on_closing():
            if getattr(api, "_is_handling_closing", False):
                return False
            api._is_handling_closing = True

            try:
                try:
                    api_client.cancel_generation()
                except Exception:
                    pass
                try:
                    api_client.release_lock()
                except Exception:
                    pass

                found_hwnd = None
                if sys.platform == "win32":
                    try:
                        import ctypes
                        from ctypes import wintypes

                        user32 = ctypes.windll.user32
                        found_hwnd = _find_window_hwnd_win32(window)
                        if found_hwnd:
                            is_maximized = bool(user32.IsZoomed(found_hwnd))
                            rect = wintypes.RECT()
                            user32.GetWindowRect(found_hwnd, ctypes.byref(rect))
                            _persist_window_state(
                                api,
                                {
                                    "maximized": is_maximized,
                                    "width": rect.right - rect.left,
                                    "height": rect.bottom - rect.top,
                                    "x": rect.left,
                                    "y": rect.top,
                                },
                            )
                    except Exception as e:
                        print(f"[Pyxis Window State Save Error] {e}", flush=True)
                else:
                    try:
                        _persist_window_state(
                            api,
                            {
                                "maximized": bool(getattr(api, "_saved_window_state", {}).get("maximized", False)),
                                "width": getattr(window, "width", 1280),
                                "height": getattr(window, "height", 720),
                                "x": getattr(window, "x", 100),
                                "y": getattr(window, "y", 100),
                            },
                        )
                    except Exception as e:
                        print(f"[Pyxis Window State Save Error POSIX] {e}", flush=True)

                config = api_client.get_user_config()
                if config.get("daemon_mode", True):
                    target_hwnd = found_hwnd

                    def _async_daemon_cleanup():
                        import time

                        time.sleep(0.03)
                        if sys.platform == "win32" and target_hwnd:
                            try:
                                import ctypes

                                ctypes.windll.user32.ShowWindow(target_hwnd, 0)
                            except Exception:
                                pass
                        try:
                            window.hide()
                        except Exception:
                            pass
                        try:
                            window.evaluate_js(
                                "if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.suspendForDaemon === 'function') "
                                "window.PyxisNodePlayerManager.suspendForDaemon();"
                            )
                        except Exception:
                            pass

                    threading.Thread(target=_async_daemon_cleanup, daemon=True).start()
                    api._is_handling_closing = False
                    return False

                try:
                    api_client.shutdown_daemon()
                except Exception:
                    pass
                from node_engine import abort_global_multiprocessing

                abort_global_multiprocessing()
                api._is_handling_closing = False
                return True
            except Exception as e:
                print(f"[Pyxis on_closing Error] {e}", flush=True)
                api._is_handling_closing = False
                return True

        window.events.closing += on_closing
        webview.settings["OPEN_DEVTOOLS_IN_DEBUG"] = False

        storage_path = os.path.join(get_user_data_dir(), "webview_storage")
        os.makedirs(storage_path, exist_ok=True)

        start_kwargs = {
            "debug": True,
            "http_server": False,
            "storage_path": storage_path,
            "private_mode": False,
        }
        if sys.platform == "win32":
            os.environ["PYWEBVIEW_GUI"] = "edgechromium"
            start_kwargs["gui"] = "edgechromium"

        webview.start(**start_kwargs)
    except Exception:
        debug_file = result_file + "_debug.log"
        try:
            with open(debug_file, "w", encoding="utf-8") as error_file:
                error_file.write(traceback.format_exc())
        except OSError:
            pass
    finally:
        try:
            if "api_client" in locals():
                try:
                    api_client.release_lock()
                except Exception:
                    pass
                api_client.close()
            elif "api" in locals() and hasattr(api, "release_lock"):
                api.release_lock()
            elif lock_file and os.path.exists(lock_file):
                os.remove(lock_file)
        except OSError:
            pass
        if "flask_server" in locals():
            flask_server.stop()


if __name__ == "__main__":
    main()
