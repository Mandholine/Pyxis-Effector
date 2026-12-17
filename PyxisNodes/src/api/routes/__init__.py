# -*- coding: utf-8 -*-
"""Flask Blueprints exposing Pyxis Effector application services."""

from api.routes.config import config_bp
from api.routes.docs import docs_bp
from api.routes.fonts import fonts_bp
from api.routes.graph import graph_bp
from api.routes.images import images_bp
from api.routes.media import media_bp
from api.routes.preview import preview_bp
from api.routes.session import session_bp
from api.routes.telemetry import telemetry_bp

ALL_BLUEPRINTS = (
    session_bp,
    config_bp,
    docs_bp,
    fonts_bp,
    images_bp,
    telemetry_bp,
    graph_bp,
    media_bp,
    preview_bp,
)

__all__ = [
    "ALL_BLUEPRINTS",
    "session_bp",
    "config_bp",
    "docs_bp",
    "fonts_bp",
    "images_bp",
    "telemetry_bp",
    "graph_bp",
    "media_bp",
    "preview_bp",
]
