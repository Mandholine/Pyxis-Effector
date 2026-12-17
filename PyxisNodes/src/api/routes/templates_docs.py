"""Flask Blueprint for Graph Templates and Built-in Documentation (/api/v1)."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from api.routes.helpers import get_api, get_json_body, json_error

templates_docs_bp = Blueprint("pyxis_v1_templates_docs", __name__)


@templates_docs_bp.route("/api/v1/templates", methods=["GET"])
def list_templates():
    return jsonify(get_api().list_templates()), 200


@templates_docs_bp.route("/api/v1/templates/<path:template_id>", methods=["GET"])
def load_template(template_id: str):
    return jsonify(get_api().load_template(template_id)), 200


@templates_docs_bp.route("/api/v1/templates", methods=["POST"])
def save_template():
    body = get_json_body(required=True)
    if "name" not in body or "payload" not in body:
        return json_error("Missing required fields: 'name' and 'payload'", 400)
    return (
        jsonify(
            get_api().save_template(
                body["name"],
                body.get("comment", ""),
                body["payload"],
                body.get("template_id"),
            )
        ),
        200,
    )


@templates_docs_bp.route("/api/v1/templates/export-file", methods=["POST"])
def save_template_as():
    body = get_json_body(required=True)
    api = get_api()
    payload = body.get("payload", body)
    save_path = body.get("save_path")
    if save_path:
        return jsonify(api._get_template_service().save_template_payload_to_path(payload, save_path)), 200
    return jsonify(api.save_template_as(payload, body.get("default_name"))), 200


@templates_docs_bp.route("/api/v1/templates/<path:template_id>", methods=["DELETE"])
def delete_template(template_id: str):
    return jsonify({"ok": bool(get_api().delete_template(template_id))}), 200


@templates_docs_bp.route("/api/v1/templates/<path:template_id>/favorite", methods=["POST"])
def toggle_favorite(template_id: str):
    return jsonify({"is_favorite": bool(get_api().toggle_favorite(template_id))}), 200


@templates_docs_bp.route("/api/v1/templates/<path:template_id>/export", methods=["GET"])
def export_template(template_id: str):
    api = get_api()
    save_path = request.args.get("save_path")
    if not save_path and request.is_json:
        body = get_json_body(required=False)
        save_path = body.get("save_path")
    if save_path:
        return jsonify({"ok": bool(api._get_template_service().export_template_to_path(template_id, save_path))}), 200
    return jsonify({"ok": bool(api.export_template(template_id))}), 200


@templates_docs_bp.route("/api/v1/templates/import", methods=["POST"])
def import_template():
    body = get_json_body(required=False)
    api = get_api()
    load_path = body.get("load_path")
    if load_path:
        return jsonify(api._get_template_service().import_template_from_path(load_path)), 200
    return jsonify(api.import_template()), 200


@templates_docs_bp.route("/api/v1/docs/toc", methods=["GET"])
def get_docs_toc():
    lang = request.args.get("lang")
    return jsonify(get_api().get_docs_toc(lang=lang)), 200


@templates_docs_bp.route("/api/v1/docs/chapter/<path:filename>", methods=["GET"])
def get_doc_chapter(filename: str):
    lang = request.args.get("lang")
    return jsonify(get_api().get_doc_chapter(filename, lang=lang)), 200


@templates_docs_bp.route("/api/v1/docs/node", methods=["GET"])
def get_node_doc():
    node_type = request.args.get("type") or request.args.get("node_type")
    if not node_type:
        return json_error("Missing required query parameter: 'type'", 400)
    lang = request.args.get("lang")
    return jsonify(get_api().get_node_doc(node_type, lang=lang)), 200


@templates_docs_bp.route("/api/v1/docs/image/<path:name>", methods=["GET"])
def get_doc_image(name: str):
    return jsonify(get_api().get_doc_image(name)), 200
