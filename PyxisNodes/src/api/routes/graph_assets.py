"""Flask Blueprint for Node Manifest, Graph Engine, Script Validation, and Asset Preview (/api/v1)."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from api.routes.helpers import get_api, get_json_body, json_error

graph_assets_bp = Blueprint("pyxis_v1_graph_assets", __name__)


@graph_assets_bp.route("/api/v1/nodes/manifest", methods=["GET"])
def get_manifest():
    return jsonify(get_api().get_manifest()), 200


@graph_assets_bp.route("/api/v1/graph/validate", methods=["POST"])
def validate_graph():
    body = get_json_body(required=True, allow_any_type=True)
    payload = body.get("payload", body) if isinstance(body, dict) and "payload" in body and "nodes" not in body else body
    return jsonify(get_api().validate_graph(payload)), 200


@graph_assets_bp.route("/api/v1/graph/validate-script", methods=["POST"])
def validate_script_syntax():
    body = get_json_body(required=True)
    if "script" not in body:
        return json_error("Missing required field: 'script'", 400)
    return jsonify(get_api().validate_script_syntax(body["script"], language=body.get("language", "Python"))), 200


@graph_assets_bp.route("/api/v1/graph/estimate", methods=["POST"])
def estimate_workload():
    body = get_json_body(required=True, allow_any_type=True)
    payload = (
        body.get("graph_payload", body.get("payload", body))
        if isinstance(body, dict) and ("graph_payload" in body or ("payload" in body and "nodes" not in body))
        else body
    )
    return jsonify(get_api().estimate_workload_api(payload)), 200


@graph_assets_bp.route("/api/v1/graph/process", methods=["POST"])
def process_graph():
    body = get_json_body(required=True, allow_any_type=True)
    payload = body.get("payload", body) if isinstance(body, dict) and "payload" in body and "nodes" not in body else body
    return jsonify(get_api().process_graph(payload)), 200


@graph_assets_bp.route("/api/v1/graph/cancel", methods=["POST"])
def cancel_generation():
    return jsonify(get_api().cancel_generation()), 200


@graph_assets_bp.route("/api/v1/assets/select-image", methods=["POST"])
def select_image_dialog():
    return jsonify(get_api().select_image_dialog()), 200


@graph_assets_bp.route("/api/v1/assets/image-data", methods=["GET"])
def get_image_file_data_url():
    file_path = request.args.get("path")
    if not file_path:
        return json_error("Missing required query parameter: 'path'", 400)
    return jsonify({"data_url": get_api().get_image_file_data_url(file_path)}), 200


@graph_assets_bp.route("/api/v1/geometry/trace-image", methods=["POST"])
def trace_image():
    body = get_json_body(required=True)
    return jsonify(get_api().trace_image_api(body)), 200


@graph_assets_bp.route("/api/v1/geometry/sample-pixels", methods=["POST"])
def sample_pixels():
    body = get_json_body(required=True)
    return jsonify(get_api().sample_pixels_api(body)), 200


@graph_assets_bp.route("/api/v1/animation/preview", methods=["POST"])
def preview_animation():
    body = get_json_body(required=True)
    return jsonify(get_api().preview_animation_api(body)), 200
