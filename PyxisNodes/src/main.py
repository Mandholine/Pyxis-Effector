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

"""Pyxis Effector bootstrap entry point and compatibility re-exports."""

import atexit
import os
import socketserver
import sys
import wsgiref.simple_server

from api.facade import (
    PYXIS_APP_ID,
    PYXIS_CLIENT_AUTH,
    PYXIS_ENGINE_VERSION,
    PYXIS_FULL_VERSION,
    PYXIS_STAGE,
    PYXIS_VERSION_STRING,
    PyxisAPI,
)
from infrastructure.paths import get_user_data_dir
from services.config_service import (
    _compute_next_ui_zoom,
    _normalize_ui_zoom,
    _to_int_or_default,
)
from services.io_utils import atomic_write as _atomic_write
from services.logging_service import _LogBufferStream
from shell.win32_hooks import (
    apply_app_user_model_id as _apply_app_user_model_id,
    apply_pyxis_window_icon as _apply_pyxis_window_icon,
    disable_windows_power_throttling as _disable_windows_power_throttling,
    setup_windows_job_object as _setup_windows_job_object,
    suppress_multiprocessing_spawn_cursor as _suppress_multiprocessing_spawn_cursor,
)
from shell.window_manager import WindowManager

socketserver.TCPServer.request_queue_size = 256
wsgiref.simple_server.WSGIServer.request_queue_size = 256

ORIGINAL_STDOUT = sys.stdout
ORIGINAL_STDERR = sys.stderr
GLOBAL_STDOUT_STREAM = _LogBufferStream(ORIGINAL_STDOUT)
GLOBAL_STDERR_STREAM = _LogBufferStream(ORIGINAL_STDERR)

sys.stdout = GLOBAL_STDOUT_STREAM
sys.stderr = GLOBAL_STDERR_STREAM

import webview

try:
    import webview.http

    if hasattr(webview.http, "WSGIServer"):
        webview.http.WSGIServer.request_queue_size = 256
except Exception:
    pass

_apply_app_user_model_id(PYXIS_APP_ID)
_disable_windows_power_throttling()
_suppress_multiprocessing_spawn_cursor()
_GLOBAL_JOB_OBJECT = _setup_windows_job_object()


def _cleanup_at_exit():
    """At-exit handler ensuring all global multiprocessing worker pools are aborted."""
    try:
        from domain.node_engine import abort_global_multiprocessing

        abort_global_multiprocessing()
    except Exception:
        pass


atexit.register(_cleanup_at_exit)


def main():
    """Main application bootstrap entry point for Pyxis Effector."""
    try:
        from infrastructure.process_utils import start_parent_watchdog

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

    from api.ipc_server import check_daemon_running, notify_daemon_reopen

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

    manager = WindowManager(script_dir=script_dir)
    exit_code = manager.run_desktop_app(
        api_factory=PyxisAPI,
        temp_ass=temp_ass,
        result_file=result_file,
        lock_file=lock_file,
        session_file=session_file,
        aegisub_version=aegisub_version,
        aegisub_pid=aegisub_pid,
        engine_version=PYXIS_ENGINE_VERSION,
        app_id=PYXIS_APP_ID,
    )
    if exit_code:
        sys.exit(exit_code)


if __name__ == "__main__":
    main()
