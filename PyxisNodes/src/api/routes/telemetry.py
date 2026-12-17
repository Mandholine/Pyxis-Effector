# -*- coding: utf-8 -*-
"""Flask Blueprint for ASS Rendering Telemetry endpoints."""

from __future__ import annotations

from flask import Blueprint

from api.helpers import get_json_body, get_service, ok

telemetry_bp = Blueprint("telemetry_api", __name__)


@telemetry_bp.route("/api/telemetry/run", methods=["POST"])
def run_ass_telemetry():
    body = get_json_body(required=False)
    return ok(
        get_service().run_ass_telemetry(
            payload=body.get("payload"),
            target_output_id=body.get("target_output_id"),
            source=body.get("source", "base"),
            force_regenerate=bool(body.get("force_regenerate", False)),
            clip_start_ms=body.get("clip_start_ms"),
            clip_end_ms=body.get("clip_end_ms"),
        )
    )


@telemetry_bp.route("/api/telemetry/last", methods=["GET"])
def get_last_telemetry():
    return ok(get_service().get_last_telemetry())


@telemetry_bp.route("/api/telemetry/cancel", methods=["POST"])
def cancel_ass_telemetry():
    return ok(get_service().cancel_ass_telemetry())


@telemetry_bp.route("/api/telemetry/clear", methods=["POST"])
@telemetry_bp.route("/api/telemetry", methods=["DELETE"])
def clear_ass_telemetry():
    return ok(get_service().clear_ass_telemetry())
