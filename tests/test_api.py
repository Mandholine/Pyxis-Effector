"""Smoke tests: the application boots, answers its API and processes the sample graph."""

import json
import shutil

import pytest

from api.flask_app import create_flask_app, start_flask_api_server
from api.http_client import PyxisHTTPClient
from conftest import NODES_DIR

TOKEN = "test-token"
AUTH = {"X-Pyxis-Client-Auth": TOKEN}


@pytest.fixture()
def client(tmp_path):
    temp_ass = tmp_path / "pyxis_temp.ass"
    shutil.copy(NODES_DIR / "preview_base.ass", temp_ass)
    app = create_flask_app(
        auth_token=TOKEN,
        temp_ass=str(temp_ass),
        result_file=str(tmp_path / "result.txt"),
        session_file=str(tmp_path / "session.json"),
    )
    return app.test_client()


def sample_graph():
    path = NODES_DIR / "templates" / "Example_Simple_Effect.json"
    return json.loads(path.read_text(encoding="utf-8"))["graph"]


def test_rejects_missing_token(client):
    assert client.get("/api/v1/health").status_code == 401


def test_health(client):
    response = client.get("/api/v1/health", headers=AUTH)
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"


def test_ui_is_served(client):
    assert client.get("/").status_code == 200


@pytest.mark.parametrize("host, allowed", [
    ("127.0.0.1", True), ("127.0.0.1:5000", True), ("localhost:5000", True), ("LOCALHOST", True),
    ("[::1]", True), ("[::1]:5000", True), ("evil.example", False), ("evil.example:5000", False),
    ("localhost.evil.example", False), ("127.0.0.1@evil.example", False), ("", False),
])
def test_only_local_host_names_are_served(client, host, allowed):
    for path in ("/", "/api/v1/health"):
        status = client.get(path, headers=AUTH, environ_overrides={"HTTP_HOST": host}).status_code
        assert status == (200 if allowed else 403), path


def test_configured_bind_host_is_served(client):
    client.application.config["PYXIS_BIND_HOST"] = "192.168.0.5"
    assert client.get("/", environ_overrides={"HTTP_HOST": "192.168.0.5:5000"}).status_code == 200


def test_real_server_serves_the_ui_and_the_client():
    server = start_flask_api_server(api=object(), port=0, auth_token=TOKEN)
    try:
        client = PyxisHTTPClient(base_url=server.base_url, auth_token=TOKEN)
        assert client.health()["status"] == "ok"
        assert "<html" in client._request("GET", "/index.html").lower()
    finally:
        server.stop()


def test_manifest_covers_sample_graph(client):
    response = client.get("/api/v1/nodes/manifest", headers=AUTH)
    assert response.status_code == 200
    # The catalogue travels as a JSON string; the UI parses it again.
    manifest = json.loads(response.get_json())
    known = {
        f"{category}/{name}"
        for group in manifest.values()
        for category, nodes in group.items()
        for name in nodes
    }
    assert {node["type"] for node in sample_graph()["nodes"]} <= known


def test_process_sample_graph(client, tmp_path):
    response = client.post("/api/v1/graph/process", headers=AUTH, json=sample_graph())
    assert response.status_code == 200, response.get_data(as_text=True)
    assert response.get_json()["success"] is True
    result = (tmp_path / "result.txt").read_text(encoding="utf-8-sig")
    generated = [line for line in result.splitlines() if line.startswith("Dialogue:") and ",pyxis_fx," in line]
    # The sample effect splits one source line into many.
    assert len(generated) > 1
    assert response.get_json()["lines_generated"] == len(generated)
