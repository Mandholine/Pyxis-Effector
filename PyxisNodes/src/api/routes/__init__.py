"""Flask Blueprints implementing all canonical /api/v1 REST contracts."""

from api.routes.config import config_bp
from api.routes.graph_assets import graph_assets_bp
from api.routes.preview_telemetry import preview_telemetry_bp
from api.routes.system import system_bp
from api.routes.templates_docs import templates_docs_bp

ALL_V1_BLUEPRINTS = (
    system_bp,
    config_bp,
    templates_docs_bp,
    graph_assets_bp,
    preview_telemetry_bp,
)

__all__ = [
    "ALL_V1_BLUEPRINTS",
    "system_bp",
    "config_bp",
    "templates_docs_bp",
    "graph_assets_bp",
    "preview_telemetry_bp",
]
