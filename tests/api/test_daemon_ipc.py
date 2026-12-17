"""Live HTTP integration tests for PyxisDaemonServer on an ephemeral loopback port in sandbox."""

import json
import os
import tempfile
import types
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

from api import ipc_server as pyxis_daemon
from api.ipc_server import (
    PyxisDaemonServer,
    check_daemon_running,
    notify_daemon_reopen,
)
from tests.helpers import FakeEventSink
from version import PYXIS_CLIENT_AUTH, PYXIS_VERSION


class _FakeWindowWithoutEvalJs:
    """Fake window handle omitting evaluate_js to verify daemon emits via IEventSink."""

    def __init__(self) -> None:
        self.title = "Pyxis Test Window"
        self.shown = False
        self.restored = False
        self.maximized = False
        self.resized = None

    def show(self) -> None:
        self.shown = True

    def restore(self) -> None:
        self.restored = True

    def maximize(self) -> None:
        self.maximized = True

    def resize(self, width: int, height: int) -> None:
        self.resized = (width, height)


def _raw_request(url: str, method: str = "GET", headers=None, data: bytes = None):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read()


class DaemonIpcTests(unittest.TestCase):
    """Verify daemon loopback auth enforcement, scoped CORS, IEventSink reopen, and range streaming."""

    def setUp(self) -> None:
        self.sink = FakeEventSink()
        self.fake_window = _FakeWindowWithoutEvalJs()
        self.aegisub_cache_invalidated = False
        self.base_cache_invalidated = False

        test_case = self

        def _inv_aegi():
            test_case.aegisub_cache_invalidated = True

        def _inv_base():
            test_case.base_cache_invalidated = True

        self.main_api = types.SimpleNamespace(
            temp_ass="initial.ass",
            result_file="initial_res.txt",
            lock_file=None,
            session_file="initial_session.json",
            aegisub_version="unknown",
            _suppress_zoom_events=False,
            _saved_window_state={"maximized": False, "width": 1200, "height": 700},
            invalidate_aegisub_cache=_inv_aegi,
            invalidate_preview_base_cache=_inv_base,
            apply_ui_zoom=mock.MagicMock(),
            release_lock=mock.MagicMock(),
        )
        self.daemon = PyxisDaemonServer(
            main_api=self.main_api,
            window=self.fake_window,
            event_sink=self.sink,
            auth_token=PYXIS_CLIENT_AUTH,
        )
        with mock.patch("api.ipc_server.PyxisDaemonServer._monitor_aegisub_pid"):
            self.daemon.start(port=0)
        self.port = self.daemon.actual_port
        self.base_url = f"http://127.0.0.1:{self.port}"

    def tearDown(self) -> None:
        self.daemon.running = False
        if self.daemon.server is not None:
            try:
                self.daemon.server.shutdown()
                self.daemon.server.server_close()
            except Exception:
                pass

    def test_status_requires_valid_client_auth_token(self):
        status_no_auth, _, body_no_auth = _raw_request(f"{self.base_url}/status")
        self.assertEqual(status_no_auth, 401)
        self.assertEqual(json.loads(body_no_auth.decode("utf-8"))["error"], "unauthorized")

        status_bad_auth, _, _ = _raw_request(
            f"{self.base_url}/status",
            headers={"X-Pyxis-Client-Auth": "wrong-token"},
        )
        self.assertEqual(status_bad_auth, 401)

        info = check_daemon_running(port=self.port)
        self.assertIsNotNone(info)
        self.assertEqual(info["status"], "ok")
        self.assertEqual(info["version"], PYXIS_VERSION)

    def test_cors_allows_loopback_origin_only_and_never_wildcard(self):
        st_loop, hdr_loop, _ = _raw_request(
            f"{self.base_url}/status",
            method="OPTIONS",
            headers={"Origin": "http://127.0.0.1:51234"},
        )
        self.assertEqual(st_loop, 204)
        self.assertEqual(hdr_loop.get("Access-Control-Allow-Origin"), "http://127.0.0.1:51234")
        self.assertNotEqual(hdr_loop.get("Access-Control-Allow-Origin"), "*")

        st_ext, hdr_ext, _ = _raw_request(
            f"{self.base_url}/status",
            method="OPTIONS",
            headers={"Origin": "https://example.com"},
        )
        self.assertEqual(st_ext, 403)
        self.assertIsNone(hdr_ext.get("Access-Control-Allow-Origin"))

        st_get_ext, hdr_get_ext, _ = _raw_request(
            f"{self.base_url}/status",
            headers={"Origin": "https://example.com", "X-Pyxis-Client-Auth": PYXIS_CLIENT_AUTH},
        )
        self.assertEqual(st_get_ext, 200)
        self.assertIsNone(hdr_get_ext.get("Access-Control-Allow-Origin"))

    def test_reopen_uses_event_sink_without_evaluate_js_and_requires_auth(self):
        payload = {
            "temp_ass": "next.ass",
            "result_file": "next_result.txt",
            "lock_file": "next_lock.txt",
            "session_file": "next_session.json",
            "aegisub_version": "3.4.2",
            "aegisub_pid": os.getpid(),
        }

        status_unauth, _, _ = _raw_request(
            f"{self.base_url}/reopen",
            method="POST",
            headers={"Content-Type": "application/json"},
            data=json.dumps(payload).encode("utf-8"),
        )
        self.assertEqual(status_unauth, 401)

        with mock.patch.object(pyxis_daemon.PyxisDaemonServer, "bring_to_foreground", return_value=True):
            reopened = notify_daemon_reopen(payload, port=self.port)

        self.assertTrue(reopened)
        self.assertTrue(self.fake_window.shown)
        self.assertTrue(self.fake_window.restored)
        self.assertEqual(self.main_api.temp_ass, "next.ass")
        self.assertEqual(self.main_api.result_file, "next_result.txt")
        self.assertTrue(self.aegisub_cache_invalidated)
        self.assertTrue(self.base_cache_invalidated)
        self.assertIn(("session.reopened", None), self.sink.events)

    def test_media_and_bg_media_streaming_enforce_auth_and_support_ranges(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            sample_file = os.path.join(tmpdir, "clip.bin")
            with open(sample_file, "wb") as f:
                f.write(b"0123456789ABCDEF")

            quoted_path = urllib.parse.quote(sample_file)
            quoted_auth = urllib.parse.quote(PYXIS_CLIENT_AUTH)

            unauth_status, _, _ = _raw_request(f"{self.base_url}/media_file?path={quoted_path}")
            self.assertEqual(unauth_status, 401)

            range_status, range_hdrs, range_body = _raw_request(
                f"{self.base_url}/media_file?path={quoted_path}&auth={quoted_auth}",
                headers={"Range": "bytes=2-6", "Origin": "http://localhost:8080"},
            )
            self.assertEqual(range_status, 206)
            self.assertEqual(range_body, b"23456")
            self.assertEqual(range_hdrs.get("Content-Range"), "bytes 2-6/16")
            self.assertEqual(range_hdrs.get("Access-Control-Allow-Origin"), "http://localhost:8080")

            appdata_dir = os.environ["APPDATA"]
            bg_dir = os.path.join(appdata_dir, "PyxisNodes", "bg_media")
            os.makedirs(bg_dir, exist_ok=True)
            bg_file = os.path.join(bg_dir, "bg_sample.png")
            with open(bg_file, "wb") as f:
                f.write(b"PNGDATA")

            bg_status, _, bg_body = _raw_request(
                f"{self.base_url}/bg_media/bg_sample.png",
                headers={"X-Pyxis-Client-Auth": PYXIS_CLIENT_AUTH},
            )
            self.assertEqual(bg_status, 200)
            self.assertEqual(bg_body, b"PNGDATA")

            trav_status, _, _ = _raw_request(
                f"{self.base_url}/bg_media/../user_config.json",
                headers={"X-Pyxis-Client-Auth": PYXIS_CLIENT_AUTH},
            )
            self.assertEqual(trav_status, 404)


if __name__ == "__main__":
    unittest.main()
