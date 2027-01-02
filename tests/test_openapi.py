"""The API documentation must match the routes the application really serves."""

import json
import re

import pytest

import build_api_docs
from api.flask_app import create_flask_app
from api.openapi import DOCS, build_spec
from version import PYXIS_CLIENT_AUTH

PRIVATE_TOKEN = "private-token-never-shown"
PUBLIC_URLS = ("/docs", "/docs/init.js", "/docs/swagger-ui.css", "/docs/swagger-ui-bundle.js", "/openapi.json")


@pytest.fixture(scope="module")
def app():
    return create_flask_app(api=object(), auth_token=PRIVATE_TOKEN)


def documented():
    return {(method.upper(), path) for path, ops in build_spec()["paths"].items() for method in ops}


def test_every_route_is_documented_and_back(app):
    served = {
        (method, re.sub(r"<(?:\w+:)?(\w+)>", r"{\1}", rule.rule))
        for rule in app.url_map.iter_rules()
        if rule.rule.startswith("/api/v1/")
        for method in rule.methods - {"HEAD", "OPTIONS"}
    }
    assert documented() == served
    assert set(DOCS) == served


def test_path_parameters_are_declared():
    for path, ops in build_spec()["paths"].items():
        for operation in ops.values():
            declared = {p["name"] for p in operation.get("parameters", []) if p["in"] == "path"}
            assert declared == set(re.findall(r"{(\w+)}", path)), path


def test_spec_is_valid_openapi():
    validator = pytest.importorskip("openapi_spec_validator")
    validator.validate(json.loads(json.dumps(build_spec())))


def test_markdown_is_up_to_date():
    assert build_api_docs.OUTPUT.read_text(encoding="utf-8") == build_api_docs.render(), (
        "Run: python tools/build_api_docs.py"
    )


@pytest.mark.parametrize("url", PUBLIC_URLS)
def test_docs_are_public_without_token_or_cors(app, url):
    with app.test_client().get(url, headers={"Origin": "http://localhost:9999"}) as response:
        body = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "Access-Control-Allow-Origin" not in response.headers
        assert "default-src 'none'" in response.headers["Content-Security-Policy"]
    assert PRIVATE_TOKEN not in body
    assert PYXIS_CLIENT_AUTH not in body


def test_api_still_needs_the_token(app):
    assert app.test_client().get("/api/v1/health").status_code == 401
