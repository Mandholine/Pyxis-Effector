# -*- coding: utf-8 -*-
"""Flask Blueprint for Font Resolution endpoints."""

from __future__ import annotations

from flask import Blueprint, request

from api.helpers import get_service, ok

fonts_bp = Blueprint("fonts_api", __name__)


@fonts_bp.route("/api/fonts/preview-map", methods=["GET"])
def get_preview_fonts_map():
    source = request.args.get("source", "base")
    return ok(get_service().get_preview_fonts_map(source=source))
