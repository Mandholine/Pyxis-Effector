"""Contract coverage, security, SSE push, and E2E HTTP tests for the Flask /api/v1 server."""

from __future__ import annotations

import json
import os
import re
import tempfile
import unittest

import requests

from api import (
    CompositeEventSink,
    PyxisHTTPClient,
    PyxisHTTPError,
    SSEEventSink,
    contracts,
    create_flask_app,
    start_flask_api_server,
)
from api.facade import PyxisAPI
from tests.helpers import FakeDialogProvider, FakeEventSink, make_minimal_ass, make_minimal_graph
from version import PYXIS_CLIENT_AUTH

_CONTRACT_PARAM_RE = re.compile(r"\{[a-zA-Z0-9_]+\}")
_FLASK_PARAM_RE = re.compile(r"<(?:[a-zA-Z0-9_]+:)?[a-zA-Z0-9_]+>")


def _normalize_route_pattern(path: str) -> str:
    return _FLASK_PARAM_RE.sub("{param}", _CONTRACT_PARAM_RE.sub("{param}", path))


class FlaskAPIContractAndSecurityTests(unittest.TestCase):
    """Verify 100% REST contract coverage, X-Pyxis-Client-Auth enforcement, loopback CORS, and SSE."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        temp_ass = os.path.join(cls._tmpdir.name, "test.ass")
        with open(temp_ass, "w", encoding="utf-8") as f:
            f.write(make_minimal_ass())
        cls.sse_sink = SSEEventSink()
        cls.fake_sink = FakeEventSink()
        cls.composite_sink = CompositeEventSink(cls.fake_sink, cls.sse_sink)
        cls.api = PyxisAPI(
            temp_ass,
            os.path.join(cls._tmpdir.name, "result.txt"),
            os.path.join(cls._tmpdir.name, "session.json"),
            aegisub_version="test-3.4",
            lock_file=os.path.join(cls._tmpdir.name, "pyxis.lock"),
            dialog_provider=FakeDialogProvider(),
            event_sink=cls.composite_sink,
        )
        cls.app = create_flask_app(api=cls.api, event_sink=cls.sse_sink, serve_ui=True)
        cls.client = cls.app.test_client()
        cls.auth_headers = {contracts.TRANSPORT_POLICY.auth_header: PYXIS_CLIENT_AUTH}

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmpdir.cleanup()

    def test_100_percent_rest_endpoints_registered_in_flask(self):
        registered = set()
        for rule in self.app.url_map.iter_rules():
            norm_path = _normalize_route_pattern(rule.rule)
            for method in rule.methods:
                if method in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                    registered.add((method, norm_path))

        missing = []
        for ep in contracts.REST_ENDPOINTS:
            key = (ep.method.upper(), _normalize_route_pattern(ep.path))
            if key not in registered:
                missing.append(f"{ep.method} {ep.path}")

        self.assertEqual(missing, [], f"Contracts missing from Flask url_map: {missing}")

    def test_auth_enforcement_and_401_unauthorized(self):
        resp_missing = self.client.get("/api/v1/system/version")
        self.assertEqual(resp_missing.status_code, 401)
        self.assertEqual(resp_missing.get_json(), {"error": "unauthorized"})

        resp_wrong = self.client.get("/api/v1/system/version", headers={contracts.TRANSPORT_POLICY.auth_header: "bad-token"})
        self.assertEqual(resp_wrong.status_code, 401)
        self.assertEqual(resp_wrong.get_json(), {"error": "unauthorized"})

        resp_ok_header = self.client.get("/api/v1/system/version", headers=self.auth_headers)
        self.assertEqual(resp_ok_header.status_code, 200)
        self.assertIn("version", resp_ok_header.get_json())

        resp_ok_query = self.client.get(f"/api/v1/system/version?auth={PYXIS_CLIENT_AUTH}")
        self.assertEqual(resp_ok_query.status_code, 200)

    def test_loopback_only_cors_policy(self):
        for origin in ("http://127.0.0.1:5000", "http://localhost:5173", "http://[::1]:8080"):
            resp = self.client.get("/api/v1/system/version", headers={**self.auth_headers, "Origin": origin})
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), origin)
            self.assertIn("Origin", resp.headers.get("Vary", ""))

        evil = self.client.get("/api/v1/system/version", headers={**self.auth_headers, "Origin": "https://evil.example"})
        self.assertEqual(evil.status_code, 200)
        self.assertIsNone(evil.headers.get("Access-Control-Allow-Origin"))

    def test_sse_event_sink_broadcasts_canonical_push_events(self):
        q = self.sse_sink.subscribe()
        try:
            self.composite_sink.emit("ui.zoom", {"zoom": 1.25})
            frame = q.get(timeout=1.0)
            self.assertIn("event: ui.zoom\n", frame)
            self.assertIn('"zoom": 1.25', frame)
            self.assertIn(("ui.zoom", {"zoom": 1.25}), self.fake_sink.events)
        finally:
            self.sse_sink.unsubscribe(q)

    def test_error_status_codes(self):
        r404 = self.client.get("/api/v1/non-existent-route", headers=self.auth_headers)
        self.assertEqual(r404.status_code, 404)

        r400 = self.client.post("/api/v1/graph/validate-script", headers=self.auth_headers, json={})
        self.assertEqual(r400.status_code, 400)
        self.assertIn("error", r400.get_json())


class FlaskAPIEndToEndTests(unittest.TestCase):
    """Run a real threaded Flask server on loopback and exercise PyxisHTTPClient end-to-end."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        temp_ass = os.path.join(cls._tmpdir.name, "test.ass")
        with open(temp_ass, "w", encoding="utf-8") as f:
            f.write(make_minimal_ass())
        cls.sse_sink = SSEEventSink()
        cls.api = PyxisAPI(
            temp_ass,
            os.path.join(cls._tmpdir.name, "result.txt"),
            os.path.join(cls._tmpdir.name, "session.json"),
            aegisub_version="test-3.4",
            lock_file=os.path.join(cls._tmpdir.name, "pyxis.lock"),
            dialog_provider=FakeDialogProvider(),
            event_sink=cls.sse_sink,
        )
        cls.server = start_flask_api_server(
            api=cls.api,
            event_sink=cls.sse_sink,
            host="127.0.0.1",
            port=0,
            serve_ui=True,
        )
        cls.http = PyxisHTTPClient(base_url=cls.server.base_url, timeout=15.0)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.http.close()
        cls.server.stop()
        cls._tmpdir.cleanup()

    def test_health_version_and_static_ui(self):
        health = self.http.health()
        self.assertEqual(health["status"], "ok")
        self.assertGreaterEqual(health["endpoints_count"], 50)

        ver = self.http.get_version_info()
        self.assertIn("version", ver)
        self.assertIn("full_version", ver)

        resp_html = requests.get(f"{self.server.base_url}/", timeout=5)
        self.assertEqual(resp_html.status_code, 200)
        self.assertIn("api_client.js", resp_html.text)

        resp_js = requests.get(f"{self.server.base_url}/api_client.js", timeout=5)
        self.assertEqual(resp_js.status_code, 200)
        self.assertIn("X-Pyxis-Client-Auth", resp_js.text)

    def test_config_zoom_and_logs_over_http(self):
        cfg = self.http.get_user_config()
        self.assertIsInstance(cfg, dict)

        zoom_set = self.http.set_ui_zoom(1.25)
        self.assertTrue(zoom_set.get("success"))
        self.assertAlmostEqual(zoom_set["ui_zoom"], 1.25)

        zoom_get = self.http.get_ui_zoom()
        self.assertAlmostEqual(zoom_get["ui_zoom"], 1.25)

        self.http.clear_console_logs()
        self.assertEqual(self.http.log_js_info("flask-v1-e2e"), {"ok": True})
        logs = self.http.get_console_logs()
        self.assertTrue(logs.get("success"))
        self.assertTrue(any("flask-v1-e2e" in line for line in logs.get("logs", [])))

    def test_docs_graph_manifest_and_script_validation_over_http(self):
        toc = self.http.get_docs_toc(lang="es")
        self.assertIsInstance(toc, dict)
        self.assertTrue(toc.get("success"))

        manifest_raw = self.http.get_manifest()
        parsed = json.loads(manifest_raw) if isinstance(manifest_raw, str) else manifest_raw
        self.assertIsInstance(parsed, dict)

        valid_py = self.http.validate_script_syntax("a = 1 + 2", language="Python")
        self.assertTrue(valid_py.get("valid"))

        invalid_py = self.http.validate_script_syntax("def broken(:", language="Python")
        self.assertFalse(invalid_py.get("valid"))

        graph = make_minimal_graph()
        val = self.http.validate_graph(graph)
        self.assertIsInstance(val, dict)

        est = self.http.estimate_workload(graph)
        self.assertIsInstance(est, dict)
        self.assertIn("estimated_lines", est)

    def test_http_client_raises_on_404_and_401(self):
        with self.assertRaises(PyxisHTTPError) as ctx404:
            self.http._request("GET", "/api/v1/does-not-exist")
        self.assertEqual(ctx404.exception.status_code, 404)

        bad_client = PyxisHTTPClient(base_url=self.server.base_url, auth_token="invalid", timeout=5.0)
        try:
            with self.assertRaises(PyxisHTTPError) as ctx401:
                bad_client.get_version_info()
            self.assertEqual(ctx401.exception.status_code, 401)
        finally:
            bad_client.close()


if __name__ == "__main__":
    unittest.main()
