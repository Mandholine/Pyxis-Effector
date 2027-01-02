"""Flask REST + SSE local API server factory strictly adhering to contracts.py."""

from __future__ import annotations

import hmac
import os
import re
import threading
import traceback
from typing import Optional

from flask import Flask, Response, jsonify, request, send_from_directory, stream_with_context
from werkzeug.exceptions import HTTPException
from werkzeug.serving import WSGIRequestHandler, make_server

from api.contracts import TRANSPORT_POLICY
from api.openapi import DOCS_PATHS, openapi_bp
from api.routes import ALL_V1_BLUEPRINTS
from api.routes.helpers import json_error
from api.sse_event_sink import SSEEventSink
from version import PYXIS_CLIENT_AUTH, PYXIS_FULL_VERSION, PYXIS_VERSION

DEFAULT_FLASK_HOST = TRANSPORT_POLICY.bind_host
DEFAULT_FLASK_PORT = 5000

_LOOPBACK_HOST = r"(127\.0\.0\.1|localhost|\[::1\])"
_LOOPBACK_ORIGIN_RE = re.compile(rf"^https?://{_LOOPBACK_HOST}(:\d+)?$", re.IGNORECASE)
_UPDATE_PREFIX = f"{TRANSPORT_POLICY.api_prefix}/update/"


def _is_loopback_origin(origin: Optional[str]) -> bool:
    return bool(origin and _LOOPBACK_ORIGIN_RE.match(origin.strip()))


def _is_allowed_host(host: str, bind_host: str) -> bool:
    """Loopback or the configured bind host, so a foreign name resolving here is refused."""
    if ":" in bind_host and not bind_host.startswith("["):
        bind_host = f"[{bind_host}]"
    return bool(re.fullmatch(rf"({_LOOPBACK_HOST}|{re.escape(bind_host)})(:\d+)?", host, re.IGNORECASE))


def _resolve_ui_dir() -> str:
    """Resolve PyxisNodes/ui directory via infrastructure.paths without hardcoded paths."""
    try:
        from infrastructure.paths import get_ui_path

        index_path = get_ui_path("index.html")
        if os.path.isfile(index_path):
            return os.path.dirname(os.path.abspath(index_path))
    except Exception:
        pass
    src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidate = os.path.abspath(os.path.join(src_dir, "..", "ui"))
    if os.path.isdir(candidate):
        return candidate
    return os.path.abspath(os.path.join(src_dir, "ui"))


def _build_default_api(
    temp_ass: Optional[str] = None,
    result_file: Optional[str] = None,
    session_file: Optional[str] = None,
    aegisub_version: str = "unknown",
    lock_file: Optional[str] = None,
    event_sink: Optional[SSEEventSink] = None,
):
    from api.facade import PyxisAPI
    from infrastructure.paths import get_user_data_dir

    user_temp_dir = os.path.join(get_user_data_dir(), "temp")
    os.makedirs(user_temp_dir, exist_ok=True)
    return PyxisAPI(
        temp_ass or os.path.join(user_temp_dir, "pyxis_temp.ass"),
        result_file or os.path.join(user_temp_dir, "pyxis_result.txt"),
        session_file or os.path.join(user_temp_dir, "pyxis_session.json"),
        aegisub_version=aegisub_version,
        lock_file=lock_file,
        event_sink=event_sink,
    )


def create_flask_app(
    api=None,
    *,
    event_sink: Optional[SSEEventSink] = None,
    auth_token: Optional[str] = None,
    serve_ui: bool = True,
    temp_ass: Optional[str] = None,
    result_file: Optional[str] = None,
    session_file: Optional[str] = None,
    aegisub_version: str = "unknown",
    lock_file: Optional[str] = None,
) -> Flask:
    """Create a Flask application implementing all /api/v1 REST and SSE contracts.

    Security guarantees (per API_CONTRACT_REGISTRY.md):
    - Every ``/api/v1/*`` endpoint validates ``X-Pyxis-Client-Auth`` (or ``?auth=``
      on GET/SSE streams) using constant-time comparison, returning HTTP 401
      ``{"error": "unauthorized"}`` on mismatch.
    - ``/api/v1/update/*`` accepts the header only and sends no CORS headers.
    - Any request whose ``Host`` is neither loopback nor ``PYXIS_BIND_HOST``
      gets HTTP 403.
    - CORS headers reflect ONLY exact loopback origins (``127.0.0.1``,
      ``localhost``, ``[::1]``) with ``Vary: Origin``; wildcard ``*`` is never sent.
    """
    app = Flask(__name__, static_folder=None)
    app.config["JSON_SORT_KEYS"] = False

    sse_sink = event_sink if event_sink is not None else SSEEventSink()
    expected_token = auth_token if auth_token is not None else PYXIS_CLIENT_AUTH

    bound_api = (
        api
        if api is not None
        else _build_default_api(
            temp_ass=temp_ass,
            result_file=result_file,
            session_file=session_file,
            aegisub_version=aegisub_version,
            lock_file=lock_file,
            event_sink=sse_sink,
        )
    )

    app.config["PYXIS_API"] = bound_api
    app.config["PYXIS_SSE_SINK"] = sse_sink
    app.config["PYXIS_AUTH_TOKEN"] = expected_token
    app.config["PYXIS_BIND_HOST"] = DEFAULT_FLASK_HOST  # whoever binds elsewhere sets it

    for bp in ALL_V1_BLUEPRINTS:
        app.register_blueprint(bp)
    app.register_blueprint(openapi_bp)
    app.config["PYXIS_UI_DIR"] = _resolve_ui_dir()

    @app.before_request
    def _enforce_client_auth():
        if not _is_allowed_host(request.environ.get("HTTP_HOST", ""), app.config["PYXIS_BIND_HOST"]):
            return jsonify({"error": "forbidden host"}), 403
        if request.method == "OPTIONS":
            return Response("", status=204)
        if not request.path.startswith(f"{TRANSPORT_POLICY.api_prefix}/"):
            return None

        provided = request.headers.get(TRANSPORT_POLICY.auth_header)
        if not provided and request.method == "GET" and not request.path.startswith(_UPDATE_PREFIX):
            provided = request.args.get(TRANSPORT_POLICY.auth_query_param)

        if not provided or not hmac.compare_digest(str(provided), str(expected_token)):
            return jsonify({"error": "unauthorized"}), 401
        return None

    @app.after_request
    def _apply_loopback_cors(response: Response) -> Response:
        origin = request.headers.get("Origin")
        # The docs are same-origin only, even for other loopback ports.
        is_docs = request.path.startswith(DOCS_PATHS)
        if _is_loopback_origin(origin) and not is_docs and not request.path.startswith(_UPDATE_PREFIX):
            response.headers["Access-Control-Allow-Origin"] = origin.strip()
            response.headers["Vary"] = "Origin"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = (
                f"Content-Type, {TRANSPORT_POLICY.auth_header}, Range"
            )
        return response

    @app.route("/api/v1/health", methods=["GET"])
    def health():
        v1_routes = sorted(
            {
                rule.rule
                for rule in app.url_map.iter_rules()
                if rule.rule.startswith(f"{TRANSPORT_POLICY.api_prefix}/")
            }
        )
        return (
            jsonify(
                {
                    "status": "ok",
                    "service": "pyxis-effector-flask-api",
                    "version": PYXIS_VERSION,
                    "full_version": PYXIS_FULL_VERSION,
                    "pid": os.getpid(),
                    "endpoints_count": len(v1_routes),
                }
            ),
            200,
        )

    @app.route("/api/v1/events", methods=["GET"])
    def sse_events():
        return Response(
            stream_with_context(sse_sink.stream()),
            mimetype="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    @app.errorhandler(ValueError)
    def _handle_value_error(exc: ValueError):
        return json_error(str(exc), 400)

    @app.errorhandler(FileNotFoundError)
    def _handle_not_found(exc: FileNotFoundError):
        return json_error(str(exc), 404)

    @app.errorhandler(HTTPException)
    def _handle_http_exc(exc: HTTPException):
        return json_error(exc.description or exc.name, exc.code or 500)

    @app.errorhandler(Exception)
    def _handle_unexpected(exc: Exception):
        print(f"[Pyxis Flask API Error] {exc}\n{traceback.format_exc()}", flush=True)
        return json_error(str(exc), 500)

    if serve_ui:
        ui_dir = app.config["PYXIS_UI_DIR"]

        @app.route("/", methods=["GET"])
        def _serve_index():
            resp = send_from_directory(ui_dir, "index.html")
            resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            resp.headers["Pragma"] = "no-cache"
            resp.headers["Expires"] = "0"
            return resp

        @app.route("/<path:filename>", methods=["GET"])
        def _serve_ui_asset(filename: str):
            if filename.startswith("api/"):
                return json_error(f"Unknown API endpoint: /{filename}", 404)
            resp = send_from_directory(ui_dir, filename)
            resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            resp.headers["Pragma"] = "no-cache"
            resp.headers["Expires"] = "0"
            return resp

    return app


_QUIET_POLLING_PATHS = (
    "/api/v1/diagnostics/logs",
    "/api/v1/health",
)


class _QuietPollingRequestHandler(WSGIRequestHandler):
    """Suppresses noisy HTTP 200 access logs for high-frequency polling endpoints."""

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        if str(code) == "200" and getattr(self, "command", "") == "GET":
            raw_path = (getattr(self, "path", "") or "").split("?", 1)[0]
            if raw_path in _QUIET_POLLING_PATHS:
                return
        super().log_request(code, size)


class FlaskAPIServer:
    """Threaded loopback Werkzeug server hosting the Pyxis Flask REST + SSE API."""

    def __init__(
        self,
        app: Flask,
        host: str = DEFAULT_FLASK_HOST,
        port: int = DEFAULT_FLASK_PORT,
    ) -> None:
        self.app = app
        app.config["PYXIS_BIND_HOST"] = host
        self.host = host
        self.requested_port = port
        self.actual_port = port
        self._server = None
        self._thread: Optional[threading.Thread] = None
        self.running = False

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.actual_port}"

    def start(self) -> str:
        if self.running:
            return self.base_url
        try:
            self._server = make_server(
                self.host,
                self.requested_port,
                self.app,
                threaded=True,
                request_handler=_QuietPollingRequestHandler,
            )
        except OSError:
            self._server = make_server(
                self.host,
                0,
                self.app,
                threaded=True,
                request_handler=_QuietPollingRequestHandler,
            )
        self.actual_port = int(self._server.server_port)
        self.running = True
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="pyxis-flask-api-v1",
            daemon=True,
        )
        self._thread.start()
        print(
            f"[Pyxis Flask API] Listening on {self.base_url} (PID: {os.getpid()})",
            flush=True,
        )
        return self.base_url

    def stop(self) -> None:
        if not self.running:
            return
        self.running = False
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None


def start_flask_api_server(
    api=None,
    *,
    event_sink: Optional[SSEEventSink] = None,
    host: str = DEFAULT_FLASK_HOST,
    port: int = DEFAULT_FLASK_PORT,
    serve_ui: bool = True,
    auth_token: Optional[str] = None,
) -> FlaskAPIServer:
    """Construct the Flask API app and start it in a background daemon thread."""
    app = create_flask_app(
        api=api,
        event_sink=event_sink,
        serve_ui=serve_ui,
        auth_token=auth_token,
    )
    server = FlaskAPIServer(app, host=host, port=port)
    server.start()
    return server
