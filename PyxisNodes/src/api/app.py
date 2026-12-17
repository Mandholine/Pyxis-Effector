# -*- coding: utf-8 -*-
"""Flask application factory and threaded local server wrapper for Pyxis Effector."""

from __future__ import annotations

import os
import threading
import traceback
from typing import Optional

from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS
from werkzeug.exceptions import HTTPException
from werkzeug.serving import make_server

from api.helpers import err
from api.routes import ALL_BLUEPRINTS

try:
    from version import PYXIS_FULL_VERSION, PYXIS_VERSION
except ImportError:
    PYXIS_VERSION = "1.1.8"
    PYXIS_FULL_VERSION = "v1.1.8"

DEFAULT_API_HOST = "127.0.0.1"
DEFAULT_API_PORT = 5000


def _resolve_web_dir() -> str:
    """Resolve the absolute path to the PyxisNodes/web static frontend directory."""
    try:
        from paths import get_web_path

        index_path = get_web_path("index.html")
        if os.path.isfile(index_path):
            return os.path.dirname(os.path.abspath(index_path))
    except Exception:
        pass
    src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidate = os.path.abspath(os.path.join(src_dir, "..", "web"))
    if os.path.isdir(candidate):
        return candidate
    return os.path.abspath(os.path.join(src_dir, "web"))


def _build_default_service(
    temp_ass: Optional[str] = None,
    result_file: Optional[str] = None,
    session_file: Optional[str] = None,
    aegisub_version: str = "unknown",
    lock_file: Optional[str] = None,
):
    """Instantiate a default PyxisAPI service backed by user data temp paths."""
    from interfaces.pywebview_api import PyxisAPI
    from paths import get_user_data_dir

    user_temp_dir = os.path.join(get_user_data_dir(), "temp")
    os.makedirs(user_temp_dir, exist_ok=True)
    return PyxisAPI(
        temp_ass or os.path.join(user_temp_dir, "pyxis_temp.ass"),
        result_file or os.path.join(user_temp_dir, "pyxis_result.txt"),
        session_file or os.path.join(user_temp_dir, "pyxis_session.json"),
        aegisub_version=aegisub_version,
        lock_file=lock_file,
    )


def create_app(
    service=None,
    *,
    temp_ass: Optional[str] = None,
    result_file: Optional[str] = None,
    session_file: Optional[str] = None,
    aegisub_version: str = "unknown",
    lock_file: Optional[str] = None,
    serve_web: bool = True,
) -> Flask:
    """Create and configure the Pyxis Effector Flask REST API application.

    Args:
        service: Pre-configured ``PyxisAPI`` instance. If omitted, a default
            instance is constructed using the provided or default file paths.
        temp_ass: Optional path to the Aegisub temporary ASS script.
        result_file: Optional path to the Aegisub output result file.
        session_file: Optional path to the persisted session JSON file.
        aegisub_version: Aegisub version string.
        lock_file: Optional path to the Aegisub lock file.
        serve_web: Whether to serve static frontend assets from ``PyxisNodes/web``.

    Returns:
        Configured ``flask.Flask`` instance.
    """
    app = Flask(__name__, static_folder=None)
    app.config["JSON_SORT_KEYS"] = False
    app.config["PYXIS_SERVICE"] = (
        service
        if service is not None
        else _build_default_service(
            temp_ass=temp_ass,
            result_file=result_file,
            session_file=session_file,
            aegisub_version=aegisub_version,
            lock_file=lock_file,
        )
    )

    CORS(app, resources={r"/*": {"origins": "*"}})

    for bp in ALL_BLUEPRINTS:
        app.register_blueprint(bp)

    @app.route("/api/health", methods=["GET"])
    def health():
        api_routes = sorted(
            {
                rule.rule
                for rule in app.url_map.iter_rules()
                if rule.rule.startswith("/api/")
            }
        )
        return (
            jsonify(
                {
                    "ok": True,
                    "status": "ok",
                    "service": "pyxis-effector-api",
                    "version": PYXIS_VERSION,
                    "full_version": PYXIS_FULL_VERSION,
                    "pid": os.getpid(),
                    "endpoints_count": len(api_routes),
                }
            ),
            200,
        )

    @app.errorhandler(ValueError)
    def handle_value_error(exc: ValueError):
        return err(str(exc), 400)

    @app.errorhandler(FileNotFoundError)
    def handle_not_found_error(exc: FileNotFoundError):
        return err(str(exc), 404)

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc: HTTPException):
        return err(exc.description or exc.name, exc.code or 500)

    @app.errorhandler(Exception)
    def handle_unexpected_error(exc: Exception):
        print(f"[Pyxis Flask API Error] {exc}\n{traceback.format_exc()}", flush=True)
        return err(str(exc), 500)

    if serve_web:
        web_dir = _resolve_web_dir()

        @app.route("/", methods=["GET"])
        def serve_index():
            resp = send_from_directory(web_dir, "index.html")
            resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            resp.headers["Pragma"] = "no-cache"
            resp.headers["Expires"] = "0"
            return resp

        @app.route("/<path:filename>", methods=["GET"])
        def serve_web_asset(filename: str):
            if filename.startswith("api/"):
                return err(f"Unknown API endpoint: /{filename}", 404)
            resp = send_from_directory(web_dir, filename)
            resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            resp.headers["Pragma"] = "no-cache"
            resp.headers["Expires"] = "0"
            return resp

    return app


class FlaskAPIServer:
    """Threaded Werkzeug server wrapper for hosting the Flask API alongside PyWebView."""

    def __init__(self, app: Flask, host: str = DEFAULT_API_HOST, port: int = DEFAULT_API_PORT):
        self.app = app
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
        """Bind and start the threaded HTTP server in a background daemon thread."""
        if self.running:
            return self.base_url
        try:
            self._server = make_server(self.host, self.requested_port, self.app, threaded=True)
        except OSError:
            self._server = make_server(self.host, 0, self.app, threaded=True)
        self.actual_port = int(self._server.server_port)
        self.running = True
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="pyxis-flask-api",
            daemon=True,
        )
        self._thread.start()
        print(
            f"[Pyxis Flask API] Listening on {self.base_url} (PID: {os.getpid()})",
            flush=True,
        )
        return self.base_url

    def stop(self) -> None:
        """Stop the background Werkzeug server cleanly."""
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


def start_api_server(
    service=None,
    *,
    host: str = DEFAULT_API_HOST,
    port: int = DEFAULT_API_PORT,
    serve_web: bool = True,
) -> FlaskAPIServer:
    """Create the Flask app and start it in a background thread."""
    app = create_app(service=service, serve_web=serve_web)
    server = FlaskAPIServer(app, host=host, port=port)
    server.start()
    return server
