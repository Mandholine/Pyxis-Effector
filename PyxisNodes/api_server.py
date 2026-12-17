#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Standalone Flask REST API launcher for Pyxis Effector.

Usage:
    python api_server.py [--host 127.0.0.1] [--port 5000] [--debug]
"""

from __future__ import annotations

import argparse
import os
import sys
from urllib.parse import urlparse

_ROOT = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.join(_ROOT, "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from api.app import DEFAULT_API_HOST, DEFAULT_API_PORT, create_app  # noqa: E402


def _default_host_port() -> tuple[str, int]:
    env_url = os.environ.get("PYXIS_API_URL", "").strip()
    host = os.environ.get("PYXIS_API_HOST", "").strip()
    port_str = os.environ.get("PYXIS_API_PORT", "").strip()
    if env_url:
        parsed = urlparse(env_url)
        if not host and parsed.hostname:
            host = parsed.hostname
        if not port_str and parsed.port:
            port_str = str(parsed.port)
    return (
        host or DEFAULT_API_HOST,
        int(port_str) if port_str.isdigit() else DEFAULT_API_PORT,
    )


def main() -> None:
    default_host, default_port = _default_host_port()
    parser = argparse.ArgumentParser(description="Pyxis Effector Flask REST API Server")
    parser.add_argument("--host", default=default_host, help=f"Bind host (default: {default_host})")
    parser.add_argument("--port", type=int, default=default_port, help=f"Bind port (default: {default_port})")
    parser.add_argument("--debug", action="store_true", help="Enable Flask debug mode")
    parser.add_argument("--no-web", action="store_true", help="Disable static frontend serving")
    args = parser.parse_args()

    app = create_app(serve_web=not args.no_web)
    print(
        f"[Pyxis Flask API] Starting server at http://{args.host}:{args.port}",
        flush=True,
    )
    app.run(host=args.host, port=args.port, debug=args.debug, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()
