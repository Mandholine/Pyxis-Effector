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

"""Pyxis Effector Daemon — Local IPC Micro-Server and Background Session Service.

Coordinates inter-process communication between Aegisub automation scripts (Lua/C++)
and the active PyWebView graphical user interface over a dedicated loopback HTTP socket.
Provides media byte-range streaming for WebAssembly playback engines (JASSUB/ArtPlayer),
session state persistence, parent process lifecycle tracking, and graceful termination.
"""

import hmac
import json
import os
import subprocess
import sys
import time
import threading
import urllib.request
from urllib.parse import parse_qs, urlparse
try:
    from http.server import ThreadingHTTPServer as HTTPServer, BaseHTTPRequestHandler
except ImportError:
    from http.server import HTTPServer, BaseHTTPRequestHandler

try:
    from version import PYXIS_CLIENT_AUTH, PYXIS_VERSION
except ImportError:
    PYXIS_VERSION = "1.1.8"
    PYXIS_CLIENT_AUTH = "pyxis-beta-1.1.8-client"

try:
    from services.interfaces import NullEventSink
except ImportError:
    class NullEventSink:  # type: ignore[no-redef]
        """No-op fallback event sink."""

        def emit(self, event_name, payload=None):
            return None

PYXIS_DAEMON_PORT = 28723
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _resolve_allowed_loopback_origin(origin):
    """Return the validated loopback Origin header string, or None if not allowed."""
    if not origin or not isinstance(origin, str):
        return None
    try:
        parsed = urlparse(origin.strip())
    except Exception:
        return None
    if parsed.scheme not in ("http", "https"):
        return None
    host = (parsed.hostname or "").lower()
    if host not in _LOOPBACK_HOSTS:
        return None
    return origin.strip()


class PyxisDaemonHandler(BaseHTTPRequestHandler):
    """HTTP request handler for the Pyxis Effector IPC daemon micro-service.

    Endpoints (authenticated via X-Pyxis-Client-Auth header or ?auth= query parameter):
        - GET /status: Returns JSON payload with PID, version, and daemon operational state.
        - GET /media_file, /bg_media/: Streams local video, audio, and font files supporting HTTP 206
          Partial Content byte-range requests for canvas media players.
        - POST /reopen: Restores and foregrounds the graphical session with updated Aegisub state.
        - POST /shutdown: Triggers asynchronous graceful shutdown of daemon and webview processes.
        - OPTIONS: Handles loopback CORS pre-flight validation.
    """
    daemon_context = None

    def log_message(self, format, *args):
        pass

    def _write_loopback_cors_headers(self):
        """Write strict loopback-scoped CORS headers when an allowed Origin is present."""
        allowed_origin = _resolve_allowed_loopback_origin(self.headers.get("Origin"))
        if allowed_origin:
            self.send_header("Access-Control-Allow-Origin", allowed_origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Pyxis-Client-Auth, Range")
            self.send_header("Access-Control-Expose-Headers", "Content-Range, Accept-Ranges, Content-Length")
        return allowed_origin

    def _extract_auth_token(self):
        """Extract client authentication token from request header or query string."""
        header_token = self.headers.get("X-Pyxis-Client-Auth")
        if header_token:
            return header_token.strip()
        try:
            params = parse_qs(urlparse(self.path).query)
            query_token = params.get("auth", [None])[0]
            if query_token:
                return query_token.strip()
        except Exception:
            pass
        return None

    def _is_authorized(self):
        """Validate the incoming request token against the active daemon PYXIS_CLIENT_AUTH token."""
        expected = getattr(self.daemon_context, "auth_token", None) or PYXIS_CLIENT_AUTH
        provided = self._extract_auth_token()
        if not provided or not expected:
            return False
        return hmac.compare_digest(str(provided), str(expected))

    def _send_unauthorized(self):
        """Send HTTP 401 Unauthorized JSON payload for missing or mismatched auth tokens."""
        self._send_json({"error": "unauthorized"}, code=401)

    def _send_json(self, data, code=200):
        """Serialise and transmit a JSON response with loopback-scoped CORS headers.

        Args:
            data: Python dictionary or serialisable object to send as JSON.
            code: HTTP response status code (default 200).
        """
        try:
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self._write_loopback_cors_headers()
            self.end_headers()
            self.wfile.write(json.dumps(data).encode("utf-8"))
        except (ConnectionError, BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass

    def do_OPTIONS(self):
        """Handle loopback CORS pre-flight requests for local media and control routes."""
        try:
            raw_origin = self.headers.get("Origin")
            if raw_origin and _resolve_allowed_loopback_origin(raw_origin) is None:
                self.send_response(403)
                self.end_headers()
                return
            self.send_response(204)
            self._write_loopback_cors_headers()
            self.end_headers()
        except (ConnectionError, BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass

    def do_GET(self):
        """Handle HTTP GET endpoints for daemon status and byte-range media streaming.

        Media Streaming Pipeline:
            - Validates PYXIS_CLIENT_AUTH via header or query token before serving any resource.
            - Extracts file path from query parameters ('/media_file?path=...') or background media
              cache directory ('/bg_media/<filename>').
            - Inspects incoming 'Range' HTTP header (e.g. 'bytes=0-1048575').
            - If range is specified, responds with HTTP 206 Partial Content using a 64 KB buffer.
        """
        if not self._is_authorized():
            self._send_unauthorized()
            return

        parsed = urlparse(self.path)
        route_path = parsed.path

        if route_path == "/status":
            self._send_json({
                "status": "ok",
                "version": PYXIS_VERSION,
                "pid": os.getpid(),
                "daemon_mode": getattr(self.daemon_context, "daemon_mode", True)
            })
        elif route_path == "/media_file" or route_path.startswith("/bg_media/"):
            try:
                file_path = None
                if route_path.startswith("/bg_media/"):
                    f_name = os.path.basename(route_path.replace("/bg_media/", "", 1).strip())
                    try:
                        from infrastructure.paths import get_user_data_dir
                        user_data_dir = get_user_data_dir()
                    except Exception:
                        appdata_dir = os.environ.get("APPDATA") or os.path.expanduser("~")
                        user_data_dir = os.path.join(appdata_dir, "PyxisNodes")
                    bg_dir = os.path.realpath(os.path.join(user_data_dir, "bg_media"))
                    candidate_path = os.path.realpath(os.path.join(bg_dir, f_name))
                    if f_name and candidate_path.startswith(bg_dir + os.sep):
                        file_path = candidate_path
                else:
                    params = parse_qs(parsed.query)
                    file_path = params.get("path", [None])[0]

                if file_path and os.path.isfile(file_path):
                    import mimetypes
                    ext = os.path.splitext(file_path)[1].lower()
                    font_mimes = {
                        ".ttf": "font/ttf",
                        ".otf": "font/otf",
                        ".ttc": "font/collection",
                        ".woff": "font/woff",
                        ".woff2": "font/woff2",
                        ".dfont": "application/octet-stream",
                    }
                    is_font_asset = ext in font_mimes
                    if is_font_asset:
                        mime_type = font_mimes[ext]
                    else:
                        mime_type, _ = mimetypes.guess_type(file_path)
                        mime_type = mime_type or "video/mp4"
                    cache_header = "public, max-age=3600" if is_font_asset else "no-cache, no-store, must-revalidate"
                    file_size = os.path.getsize(file_path)

                    range_header = self.headers.get("Range")
                    if range_header:
                        bytes_range = range_header.replace("bytes=", "").split("-")
                        start = int(bytes_range[0]) if bytes_range[0] else 0
                        end = int(bytes_range[1]) if len(bytes_range) > 1 and bytes_range[1] else file_size - 1

                        if start >= file_size or start < 0 or (end is not None and end < start):
                            self.send_response(416)
                            self.send_header("Content-Range", f"bytes */{file_size}")
                            self.send_header("Accept-Ranges", "bytes")
                            self.end_headers()
                            return

                        end = min(end, file_size - 1)
                        chunk_size = end - start + 1

                        self.send_response(206)
                        self.send_header("Content-Type", mime_type)
                        self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
                        self.send_header("Content-Length", str(chunk_size))
                        self.send_header("Accept-Ranges", "bytes")
                        self.send_header("Cache-Control", cache_header)
                        self._write_loopback_cors_headers()
                        self.end_headers()

                        with open(file_path, "rb") as f:
                            f.seek(start)
                            remaining = chunk_size
                            buffer_size = 65536
                            while remaining > 0:
                                to_read = min(buffer_size, remaining)
                                chunk_data = f.read(to_read)
                                if not chunk_data:
                                    break
                                self.wfile.write(chunk_data)
                                remaining -= len(chunk_data)
                    else:
                        self.send_response(200)
                        self.send_header("Content-Type", mime_type)
                        self.send_header("Content-Length", str(file_size))
                        self.send_header("Accept-Ranges", "bytes")
                        self.send_header("Cache-Control", cache_header)
                        self._write_loopback_cors_headers()
                        self.end_headers()

                        with open(file_path, "rb") as f:
                            buffer_size = 65536
                            while True:
                                chunk_data = f.read(buffer_size)
                                if not chunk_data:
                                    break
                                self.wfile.write(chunk_data)
                    return
            except (ConnectionError, BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                return
            except OSError as e:
                if getattr(e, "winerror", None) in (10053, 10054, 10058) or getattr(e, "errno", None) in (10053, 10054, 32, 104, 108):
                    return
                print(f"[Pyxis Daemon Media Stream Error] {e}", flush=True)
            except Exception as e:
                print(f"[Pyxis Daemon Media Stream Error] {e}", flush=True)
            try:
                self.send_error(404, "File Not Found")
            except Exception:
                pass
        else:
            self._send_json({"error": "not_found"}, 404)

    def do_POST(self):
        """Handle HTTP POST control commands (/reopen, /shutdown) issued by Aegisub automation."""
        if not self._is_authorized():
            self._send_unauthorized()
            return

        parsed = urlparse(self.path)
        route_path = parsed.path

        content_length = int(self.headers.get("Content-Length", 0))
        body_bytes = self.rfile.read(content_length) if content_length > 0 else b"{}"
        try:
            payload = json.loads(body_bytes.decode("utf-8"))
        except Exception:
            payload = {}

        if route_path == "/reopen":
            if self.daemon_context and hasattr(self.daemon_context, "reopen_session"):
                success = self.daemon_context.reopen_session(payload)
                self._send_json({"status": "reopened" if success else "error"})
            else:
                self._send_json({"status": "error", "message": "no context"}, 500)

        elif route_path == "/shutdown":
            self._send_json({"status": "shutting_down"})
            if self.daemon_context and hasattr(self.daemon_context, "shutdown"):
                threading.Thread(target=self.daemon_context.shutdown, daemon=True).start()
        else:
            self._send_json({"error": "not_found"}, 404)


class PyxisDaemonServer:
    """Daemon server manager maintaining the background HTTP listener and IPC lifecycle.

    Maintains session persistence when the PyWebView window is minimised or hidden,
    supervises the parent Aegisub process to prevent orphan background instances,
    and handles native Win32 window restoration and foreground activation.
    """

    def __init__(self, main_api=None, window=None, event_sink=None, auth_token=None):
        """Initialise the daemon server with references to the facade, window, and event sink.

        Args:
            main_api: PyxisAPI facade instance exposing application state and services.
            window: Window handle hosting the graphical frontend canvas.
            event_sink: Optional IEventSink implementation used to dispatch session.reopened.
            auth_token: Optional expected X-Pyxis-Client-Auth token (defaults to PYXIS_CLIENT_AUTH).
        """
        self.main_api = main_api
        self.window = window
        self._event_sink = event_sink
        self.auth_token = auth_token or PYXIS_CLIENT_AUTH
        self.server = None
        self.server_thread = None
        self.aegisub_pid = None
        self.daemon_mode = True
        self.running = False
        self._is_shutting_down = False
        self.actual_port = PYXIS_DAEMON_PORT

    def _resolve_event_sink(self):
        """Return injected IEventSink, facade event sink, or a lazily constructed PyWebViewEventSink."""
        if self._event_sink is not None:
            return self._event_sink
        if self.main_api is not None and getattr(self.main_api, "_event_sink", None) is not None:
            return self.main_api._event_sink
        if self.window is not None:
            try:
                from shell.event_sink import PyWebViewEventSink

                return PyWebViewEventSink(window_provider=lambda: self.window)
            except Exception:
                pass
        return NullEventSink()

    def start(self, port=PYXIS_DAEMON_PORT):
        """Bind and start the multi-threaded HTTP server thread on localhost.

        Args:
            port: Port integer to bind (default PYXIS_DAEMON_PORT = 28723).
        """
        if self.running:
            return
        PyxisDaemonHandler.daemon_context = self
        try:
            try:
                from infrastructure.process_utils import start_parent_watchdog
                start_parent_watchdog()
            except Exception:
                pass

            try:
                self.server = HTTPServer(("127.0.0.1", port), PyxisDaemonHandler)
            except OSError:
                self.server = HTTPServer(("127.0.0.1", 0), PyxisDaemonHandler)
            self.actual_port = int(self.server.server_address[1])
            self.server.daemon_threads = True
            self.running = True
            self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
            self.server_thread.start()
            print(f"[Pyxis Daemon] Server listening on http://127.0.0.1:{self.actual_port} (PID: {os.getpid()})", flush=True)

            threading.Thread(target=self._monitor_aegisub_pid, daemon=True).start()
        except Exception as e:
            print(f"[Pyxis Daemon Warning] Could not bind port {port}: {e}", flush=True)

    def _monitor_aegisub_pid(self):
        """Background watchdog thread monitoring the parent Aegisub process liveness.

        If Aegisub terminates or crashes, triggers automatic daemon shutdown to prevent
        lingering background processes.
        """
        while self.running:
            time.sleep(1.0)
            if self.aegisub_pid:
                if not self.is_pid_alive(self.aegisub_pid):
                    print(f"[Pyxis Daemon] Aegisub (PID {self.aegisub_pid}) has closed. Shutting down daemon server.", flush=True)
                    self.shutdown()
                    break

    @staticmethod
    def is_pid_alive(pid):
        """Determine whether a specific process identifier is currently running across platforms.

        Employs psutil inspection if available. On POSIX (Linux/macOS), checks process existence
        via os.kill(pid, 0). On Windows, falls back to Win32 kernel32.OpenProcess and
        kernel32.GetExitCodeProcess with STILL_ACTIVE (259) status verification.

        Args:
            pid: Numeric process identifier.

        Returns:
            True if process is alive and active, False otherwise.
        """
        if not pid:
            return True
        try:
            int_pid = int(pid)
        except (ValueError, TypeError):
            return False

        if int_pid <= 0:
            return False

        try:
            import psutil
            if psutil.pid_exists(int_pid):
                proc = psutil.Process(int_pid)
                return proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE
            return False
        except Exception:
            pass

        if os.name != "nt":
            try:
                os.kill(int_pid, 0)
                return True
            except PermissionError:
                return True
            except (ProcessLookupError, ValueError, OSError):
                return False

        try:
            import ctypes
            from ctypes import wintypes
            kernel32 = ctypes.windll.kernel32
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259

            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int_pid)
            if not handle:
                return False
            exit_code = wintypes.DWORD()
            success = kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
            kernel32.CloseHandle(handle)
            if success:
                return exit_code.value == STILL_ACTIVE
            return False
        except Exception:
            return False

    def reopen_session(self, payload):
        """Restores and synchronises a Pyxis session when reopened from Aegisub.

        Updates file paths, session references, and Aegisub metadata inside
        the active `main_api` instance, invalidates caches, restores window
        dimensions and visibility, brings the window to the foreground via
        Win32 API calls, and triggers client-side JavaScript reload routines.

        Args:
            payload (dict): Serialised session payload containing paths to
                temporary ASS scripts, output result files, lock files,
                session data, Aegisub version, and calling process ID.

        Returns:
            bool: True if the session was successfully reopened and resumed,
                False otherwise.
        """
        if not self.window:
            return False

        try:
            temp_ass = payload.get("temp_ass")
            result_file = payload.get("result_file")
            lock_file = payload.get("lock_file")
            session_file = payload.get("session_file")
            aegisub_version = payload.get("aegisub_version", "unknown")
            aegisub_pid = payload.get("aegisub_pid")

            if aegisub_pid:
                self.aegisub_pid = aegisub_pid

            if self.main_api:
                if getattr(self.main_api, "lock_file", None) and self.main_api.lock_file != lock_file:
                    if hasattr(self.main_api, "release_lock"):
                        try:
                            self.main_api.release_lock()
                        except Exception:
                            pass

                self.main_api.temp_ass = temp_ass or self.main_api.temp_ass
                self.main_api.result_file = result_file or self.main_api.result_file
                self.main_api.lock_file = lock_file or getattr(self.main_api, "lock_file", None)
                self.main_api.session_file = session_file or self.main_api.session_file
                self.main_api.aegisub_version = aegisub_version or self.main_api.aegisub_version
                if hasattr(self.main_api, "invalidate_aegisub_cache"):
                    self.main_api.invalidate_aegisub_cache()
                else:
                    self.main_api._cached_aegisub_info = None

                try:
                    from infrastructure.dependency_checker import ensure_dependencies
                    if hasattr(self.main_api, "_get_config_path"):
                        ensure_dependencies(self.main_api._get_config_path(), interactive=False)
                except Exception:
                    pass
                if hasattr(self.main_api, "invalidate_preview_base_cache"):
                    self.main_api.invalidate_preview_base_cache()
                else:
                    self.main_api._cached_preview_base_info = None

            if self.main_api and hasattr(self.main_api, "_suppress_zoom_events"):
                self.main_api._suppress_zoom_events = True

            try:
                saved_state = getattr(self.main_api, "_saved_window_state", None)
                if not saved_state and hasattr(self.main_api, "get_user_config"):
                    try:
                        cfg = self.main_api.get_user_config()
                        saved_state = cfg.get("window_state")
                    except Exception:
                        pass

                is_max = bool(saved_state and saved_state.get("maximized"))

                self.window.show()
                if is_max:
                    self.window.maximize()
                else:
                    self.window.restore()
                    if saved_state and saved_state.get("width") and saved_state.get("height"):
                        try:
                            self.window.resize(saved_state["width"], saved_state["height"])
                        except Exception:
                            pass
            except Exception as e:
                print(f"[Pyxis Daemon Warning Window Reopen] {e}", flush=True)

            if self.window and getattr(self.window, "title", None):
                self.bring_to_foreground(self.window.title, is_maximized=is_max)

            if self.main_api and hasattr(self.main_api, "apply_ui_zoom"):
                try:
                    self.main_api.apply_ui_zoom(notify_bounds=True)
                except Exception as e:
                    print(f"[Pyxis Daemon Warning Zoom Reapply] {e}", flush=True)

                def _deferred_zoom_reapply():
                    try:
                        if self.main_api and hasattr(self.main_api, "apply_ui_zoom"):
                            self.main_api.apply_ui_zoom(notify_bounds=True)
                    except Exception:
                        pass
                    finally:
                        if self.main_api and hasattr(self.main_api, "_suppress_zoom_events"):
                            self.main_api._suppress_zoom_events = False

                threading.Timer(0.12, _deferred_zoom_reapply).start()
            elif self.main_api and hasattr(self.main_api, "_suppress_zoom_events"):
                self.main_api._suppress_zoom_events = False

            try:
                self._resolve_event_sink().emit("session.reopened", None)
            except Exception as e:
                print(f"[Pyxis Daemon Warning JS Reload] {e}", flush=True)

            return True
        except Exception as e:
            print(f"[Pyxis Daemon Error Reopen] {e}", flush=True)
            return False

    @classmethod
    def bring_to_foreground(cls, title=None, is_maximized=False):
        """Forces the Pyxis window to the foreground across platforms.

        On macOS, activates the application using Cocoa AppKit or osascript fallback.
        On Linux, activates the window using wmctrl or xdotool.
        On Windows, enumerates top-level windows matching the current process ID and window
        title, sets window icons, attaches thread input to bypass focus restrictions,
        restores/maximises the window, and sets z-order positioning.

        Args:
            title (str, optional): Target window title to match. Defaults to None.
            is_maximized (bool, optional): Whether the window should be maximised
                instead of normally shown/restored. Defaults to False.

        Returns:
            bool: True if the window was located and successfully brought to the
                foreground, False otherwise.
        """
        if sys.platform == "darwin":
            try:
                import AppKit
                AppKit.NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
                return True
            except Exception:
                pass
            try:
                my_pid = os.getpid()
                script = f'tell application "System Events" to set frontmost of first process whose unix id is {my_pid} to true'
                res = subprocess.run(
                    ["osascript", "-e", script],
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=2,
                )
                return res.returncode == 0
            except Exception:
                return False

        if os.name != "nt":
            import shutil
            target_title = str(title) if title else "Pyxis Node Engine"
            if shutil.which("wmctrl"):
                try:
                    res = subprocess.run(
                        ["wmctrl", "-a", target_title],
                        check=False,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=2,
                    )
                    if res.returncode == 0:
                        return True
                except Exception:
                    pass
            if shutil.which("xdotool"):
                try:
                    res = subprocess.run(
                        ["xdotool", "search", "--name", target_title, "windowactivate"],
                        check=False,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=2,
                    )
                    if res.returncode == 0:
                        return True
                except Exception:
                    pass
            return False

        try:
            import ctypes
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            con_hwnd = kernel32.GetConsoleWindow() if hasattr(kernel32, "GetConsoleWindow") else None

            my_pid = os.getpid()
            found_hwnd = None

            WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
            def enum_windows_callback(hwnd, lParam):
                nonlocal found_hwnd
                if con_hwnd and hwnd == con_hwnd:
                    return True
                cls_buff = ctypes.create_unicode_buffer(64)
                user32.GetClassNameW(hwnd, cls_buff, 64)
                if cls_buff.value == "ConsoleWindowClass":
                    return True
                lpdwProcessId = ctypes.c_ulong()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(lpdwProcessId))
                if lpdwProcessId.value == my_pid:
                    length = user32.GetWindowTextLengthW(hwnd)
                    if length > 0:
                        buff = ctypes.create_unicode_buffer(length + 1)
                        user32.GetWindowTextW(hwnd, buff, length + 1)
                        if (title and (buff.value == title or str(title) in buff.value)) or "Pyxis Node Engine" in buff.value:
                            found_hwnd = hwnd
                            return False
                return True

            cb = WNDENUMPROC(enum_windows_callback)
            user32.EnumWindows(cb, 0)

            if not found_hwnd and title:
                found_hwnd = user32.FindWindowW(None, str(title))

            if not found_hwnd:
                return False

            try:
                try:
                    from infrastructure.paths import get_ui_path
                    ico_path = get_ui_path("icon.ico")
                except Exception:
                    script_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                    ico_path = os.path.join(script_dir, "..", "ui", "icon.ico")
                    if not os.path.exists(ico_path):
                        ico_path = os.path.join(script_dir, "ui", "icon.ico")
                if os.path.exists(ico_path):
                    from ctypes import wintypes
                    WM_SETICON = 0x0080
                    ICON_SMALL = 0
                    ICON_BIG = 1
                    LR_LOADFROMFILE = 0x0010
                    IMAGE_ICON = 1

                    user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
                    user32.LoadImageW.restype = wintypes.HANDLE

                    sm_cx = user32.GetSystemMetrics(49) or 16
                    sm_cy = user32.GetSystemMetrics(50) or 16
                    big_cx = user32.GetSystemMetrics(11) or 32
                    big_cy = user32.GetSystemMetrics(12) or 32

                    h_icon_big = user32.LoadImageW(None, ico_path, IMAGE_ICON, big_cx, big_cy, LR_LOADFROMFILE)
                    h_icon_small = user32.LoadImageW(None, ico_path, IMAGE_ICON, sm_cx, sm_cy, LR_LOADFROMFILE)

                    if h_icon_big:
                        prev_big = user32.SendMessageW(found_hwnd, WM_SETICON, ICON_BIG, h_icon_big)
                        if prev_big and prev_big != h_icon_big:
                            user32.DestroyIcon(prev_big)
                    if h_icon_small:
                        prev_small = user32.SendMessageW(found_hwnd, WM_SETICON, ICON_SMALL, h_icon_small)
                        if prev_small and prev_small != h_icon_small:
                            user32.DestroyIcon(prev_small)
            except Exception:
                pass

            SW_MAXIMIZE = 3
            SW_SHOW = 5
            SW_RESTORE = 9
            HWND_TOPMOST = -1
            HWND_NOTOPMOST = -2
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_SHOWWINDOW = 0x0040

            fore_thread = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
            app_thread = kernel32.GetCurrentThreadId()

            attached = False
            if fore_thread != app_thread and fore_thread != 0:
                attached = user32.AttachThreadInput(fore_thread, app_thread, True)

            try:
                if is_maximized or user32.IsZoomed(found_hwnd):
                    user32.ShowWindow(found_hwnd, SW_MAXIMIZE)
                elif user32.IsIconic(found_hwnd):
                    user32.ShowWindow(found_hwnd, SW_RESTORE)
                else:
                    user32.ShowWindow(found_hwnd, SW_SHOW)

                user32.SetForegroundWindow(found_hwnd)
                user32.BringWindowToTop(found_hwnd)
            finally:
                if attached:
                    user32.AttachThreadInput(fore_thread, app_thread, False)

            user32.SetWindowPos(found_hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
            user32.SetWindowPos(found_hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
            return True
        except Exception as e:
            print(f"[Pyxis Daemon Warning Focus] {e}", flush=True)
            return False

    def shutdown(self):
        """Terminates the daemon server and safely shuts down Pyxis.

        Releases file locks held by the API, stops the underlying HTTP server,
        destroys webview windows, and schedules a deferred hard termination
        (`os._exit(0)`) to cleanly release OS handles.
        """
        if self._is_shutting_down:
            return
        self._is_shutting_down = True
        self.running = False

        if self.main_api and hasattr(self.main_api, "release_lock"):
            try:
                self.main_api.release_lock()
            except Exception:
                pass

        if self.server:
            try:
                self.server.shutdown()
                self.server.server_close()
            except Exception:
                pass

        def _deferred_exit():
            time.sleep(0.1)
            if self.window:
                try:
                    self.window.destroy()
                except Exception:
                    pass
            os._exit(0)

        threading.Thread(target=_deferred_exit, daemon=True).start()


def check_daemon_running(port=PYXIS_DAEMON_PORT, auth_token=None):
    """Probes the loopback daemon port to verify if an active daemon is running.

    Issues an authenticated HTTP GET request to `http://127.0.0.1:<port>/status`
    with a strict 0.5-second timeout.

    Args:
        port (int, optional): Loopback TCP port to check. Defaults to
            PYXIS_DAEMON_PORT (28723).
        auth_token (str, optional): Client auth token header override. Defaults to
            PYXIS_CLIENT_AUTH.

    Returns:
        dict | None: The status dictionary returned by the daemon if reachable
            and healthy, or None if the server is offline or times out.
    """
    try:
        url = f"http://127.0.0.1:{port}/status"
        token = auth_token or PYXIS_CLIENT_AUTH
        req = urllib.request.Request(
            url,
            headers={"X-Pyxis-Client-Auth": token},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=0.5) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                return data
    except Exception:
        pass
    return None


def notify_daemon_reopen(payload, port=PYXIS_DAEMON_PORT, auth_token=None):
    """Sends an authenticated reopen payload to a running daemon instance via HTTP POST.

    Communicates with `http://127.0.0.1:<port>/reopen` to restore and focus
    the existing Pyxis window with new session parameters from Aegisub.

    Args:
        payload (dict): Serialised session parameters including script paths,
            result destinations, and calling Aegisub PID.
        port (int, optional): Loopback TCP port of the daemon. Defaults to
            PYXIS_DAEMON_PORT (28723).
        auth_token (str, optional): Client auth token header override. Defaults to
            PYXIS_CLIENT_AUTH.

    Returns:
        bool: True if the daemon acknowledged and restored the session,
            False on connection failure or error response.
    """
    try:
        url = f"http://127.0.0.1:{port}/reopen"
        data_bytes = json.dumps(payload).encode("utf-8")
        token = auth_token or PYXIS_CLIENT_AUTH
        req = urllib.request.Request(
            url,
            data=data_bytes,
            headers={
                "Content-Type": "application/json",
                "X-Pyxis-Client-Auth": token,
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=1.0) as resp:
            if resp.status == 200:
                res = json.loads(resp.read().decode("utf-8"))
                return res.get("status") == "reopened"
    except Exception as e:
        print(f"[Pyxis Notify Daemon Error] {e}", flush=True)
    return False


