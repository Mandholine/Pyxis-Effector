# -*- coding: utf-8 -*-
"""End-to-end tests for the Pyxis Effector Flask REST API and HTTP clients."""

from __future__ import annotations

import inspect
import os
import pathlib
import re
import sys
import tempfile
import types
import unittest

SRC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src"))
WEB_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "web"))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

if "webview" not in sys.modules:
    try:
        import webview  # noqa: F401
    except ValueError:
        sys.modules["webview"] = types.ModuleType("webview")

from api import create_app, start_api_server
from api_client import PyxisAPIClient, PyxisAPIError
from interfaces.pywebview_api import PyxisAPI


class TestFlaskAPISurface(unittest.TestCase):
    """Verify full method parity across PyxisAPI, Flask routes, PyxisAPIClient, and web/api_client.js."""

    def test_client_parity_with_pyxis_api(self):
        service_methods = {
            name
            for name, _ in inspect.getmembers(PyxisAPI, predicate=inspect.isfunction)
            if not name.startswith("_")
        }
        py_client_methods = {
            name
            for name, _ in inspect.getmembers(PyxisAPIClient, predicate=inspect.isfunction)
            if not name.startswith("_")
        }
        js_text = (pathlib.Path(WEB_DIR) / "api_client.js").read_text(encoding="utf-8")
        js_client_methods = set(re.findall(r"^\s+([a-zA-Z0-9_]+)\s*:\s*function\s*\(", js_text, re.MULTILINE))

        self.assertEqual(sorted(service_methods - py_client_methods), [])
        self.assertEqual(sorted(service_methods - js_client_methods), [])

    def test_no_direct_pywebview_api_calls_remain_in_web_js(self):
        for js_file in pathlib.Path(WEB_DIR).rglob("*.js"):
            if "libs" in js_file.parts or js_file.name == "api_client.js":
                continue
            text = js_file.read_text(encoding="utf-8", errors="ignore")
            self.assertNotIn(
                "pywebview.api",
                text,
                f"Direct pywebview.api call still present in {js_file.name}",
            )


class TestFlaskAPIEndToEnd(unittest.TestCase):
    """Start a real local Flask API server and exercise key endpoints via PyxisAPIClient over HTTP."""

    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory()
        temp_ass = os.path.join(cls._tmpdir.name, "test.ass")
        result_file = os.path.join(cls._tmpdir.name, "result.txt")
        session_file = os.path.join(cls._tmpdir.name, "session.json")
        lock_file = os.path.join(cls._tmpdir.name, "pyxis.lock")
        cls.service = PyxisAPI(temp_ass, result_file, session_file, "test-3.4", lock_file=lock_file)
        cls.server = start_api_server(cls.service, host="127.0.0.1", port=0, serve_web=True)
        cls.client = PyxisAPIClient(base_url=cls.server.base_url, timeout=15.0)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        cls.server.stop()
        cls._tmpdir.cleanup()

    def test_health_and_static_web_serving(self):
        health = self.client.health()
        self.assertTrue(health["ok"])
        self.assertEqual(health["status"], "ok")
        self.assertGreaterEqual(health["endpoints_count"], 65)

        import requests

        resp_html = requests.get(f"{self.server.base_url}/", timeout=5)
        self.assertEqual(resp_html.status_code, 200)
        self.assertIn("api_client.js", resp_html.text)

        resp_js = requests.get(f"{self.server.base_url}/api_client.js", timeout=5)
        self.assertEqual(resp_js.status_code, 200)
        self.assertIn("PyxisApiClient", resp_js.text)

    def test_session_version_manifest_and_logs(self):
        ver = self.client.get_version_info()
        self.assertIsInstance(ver, dict)
        self.assertIn("version", ver)

        import json

        manifest = self.client.get_manifest()
        self.assertIsInstance(manifest, (dict, str))
        parsed_manifest = json.loads(manifest) if isinstance(manifest, str) else manifest
        self.assertIsInstance(parsed_manifest, dict)

        self.client.clear_console_logs()
        self.client.log_js_info("flask-api-e2e-ping")
        logs = self.client.get_console_logs()
        self.assertIsInstance(logs, dict)
        self.assertTrue(logs.get("success"))
        self.assertTrue(any("flask-api-e2e-ping" in entry for entry in logs.get("logs", [])))

    def test_config_and_script_validation(self):
        cfg = self.client.get_user_config()
        self.assertIsInstance(cfg, dict)

        valid_py = self.client.validate_script_syntax("x = 1 + 2", language="Python")
        self.assertIsInstance(valid_py, dict)
        self.assertTrue(valid_py.get("valid", True))

        invalid_py = self.client.validate_script_syntax("def broken(:", language="Python")
        self.assertIsInstance(invalid_py, dict)
        self.assertFalse(invalid_py.get("valid", True))

    def test_docs_and_fonts_endpoints(self):
        toc = self.client.get_docs_toc(lang="es")
        self.assertIsInstance(toc, dict)
        self.assertIn("toc", toc)

        fonts = self.client.get_preview_fonts_map(source="base")
        self.assertIsInstance(fonts, dict)

    def test_graph_validate_and_estimate(self):
        empty_graph = {"nodes": [], "links": []}
        val_res = self.client.validate_graph(empty_graph)
        self.assertIsInstance(val_res, dict)

        est_res = self.client.estimate_workload_api(empty_graph)
        self.assertIsInstance(est_res, dict)
        self.assertIn("estimated_lines", est_res)

    def test_media_and_telemetry_endpoints(self):
        ffmpeg_status = self.client.check_ffmpeg_status()
        self.assertIsInstance(ffmpeg_status, dict)

        last_tel = self.client.get_last_telemetry()
        self.assertIsInstance(last_tel, dict)

    def test_error_status_codes(self):
        app = create_app(service=self.service, serve_web=True)
        test_client = app.test_client()

        r404 = test_client.get("/api/does-not-exist")
        self.assertEqual(r404.status_code, 404)
        self.assertFalse(r404.get_json()["ok"])

        r400 = test_client.post("/api/config/validate-script", json={})
        self.assertEqual(r400.status_code, 400)
        self.assertFalse(r400.get_json()["ok"])

        with self.assertRaises(PyxisAPIError) as ctx:
            self.client._request("GET", "/api/unknown-route")
        self.assertEqual(ctx.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
