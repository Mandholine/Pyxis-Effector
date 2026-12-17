# -*- coding: utf-8 -*-
"""Flask Blueprint for Graph Validation, Workload Estimation, Execution, and Cancellation."""

from __future__ import annotations

from flask import Blueprint

from api.helpers import get_json_body, get_service, ok

graph_bp = Blueprint("graph_api", __name__)


@graph_bp.route("/api/graph/process", methods=["POST"])
def process_graph():
    body = get_json_body(required=True)
    payload = body.get("payload", body)
    return ok(get_service().process_graph(payload))


@graph_bp.route("/api/graph/validate", methods=["POST"])
def validate_graph():
    body = get_json_body(required=True)
    payload = body.get("payload", body)
    return ok(get_service().validate_graph(payload))


@graph_bp.route("/api/graph/estimate", methods=["POST"])
def estimate_workload_api():
    body = get_json_body(required=True)
    graph_payload = body.get("graph_payload", body.get("payload", body))
    return ok(get_service().estimate_workload_api(graph_payload))


@graph_bp.route("/api/graph/cancel", methods=["POST"])
def cancel_generation():
    return ok(get_service().cancel_generation())
