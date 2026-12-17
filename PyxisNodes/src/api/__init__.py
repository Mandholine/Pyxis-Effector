"""API boundary contracts, compatibility facade, IPC daemon, and Flask REST + SSE server."""

from api.flask_app import (
    DEFAULT_FLASK_HOST,
    DEFAULT_FLASK_PORT,
    FlaskAPIServer,
    create_flask_app,
    start_flask_api_server,
)
from api.http_client import DEFAULT_API_URL, PyxisHTTPClient, PyxisHTTPError
from api.sse_event_sink import CompositeEventSink, SSEEventSink

__all__ = [
    "CompositeEventSink",
    "DEFAULT_API_URL",
    "DEFAULT_FLASK_HOST",
    "DEFAULT_FLASK_PORT",
    "FlaskAPIServer",
    "PyxisHTTPClient",
    "PyxisHTTPError",
    "SSEEventSink",
    "create_flask_app",
    "start_flask_api_server",
]
