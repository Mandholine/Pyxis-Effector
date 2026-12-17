"""Flask Blueprint for Configuration, UI Zoom, Background Media, Themes, and Code Templates (/api/v1)."""

from __future__ import annotations

from flask import Blueprint, jsonify

from api.routes.helpers import get_api, get_json_body, json_error

config_bp = Blueprint("pyxis_v1_config", __name__)


@config_bp.route("/api/v1/config", methods=["GET"])
def get_user_config():
    return jsonify(get_api().get_user_config()), 200


@config_bp.route("/api/v1/config", methods=["PATCH"])
def save_user_config():
    body = get_json_body(required=True)
    return jsonify({"ok": bool(get_api().save_user_config(body))}), 200


@config_bp.route("/api/v1/config/zoom", methods=["GET"])
def get_ui_zoom():
    zoom = get_api().get_ui_zoom()
    if isinstance(zoom, dict) and "ui_zoom" in zoom:
        return jsonify(zoom), 200
    return jsonify({"ui_zoom": float(zoom)}), 200


@config_bp.route("/api/v1/config/zoom", methods=["PUT"])
def set_ui_zoom():
    body = get_json_body(required=True)
    if "zoom" not in body:
        return json_error("Missing required field: 'zoom'", 400)
    return jsonify(get_api().set_ui_zoom(body["zoom"])), 200


@config_bp.route("/api/v1/config/zoom/step", methods=["POST"])
def step_ui_zoom():
    body = get_json_body(required=True)
    if "delta" not in body:
        return json_error("Missing required field: 'delta'", 400)
    return jsonify(get_api().step_ui_zoom(body["delta"])), 200


@config_bp.route("/api/v1/config/bg-media/image", methods=["GET"])
def get_bg_image_data():
    return jsonify(get_api().get_bg_image_data()), 200


@config_bp.route("/api/v1/config/bg-media", methods=["GET"])
def get_bg_media_data():
    return jsonify(get_api().get_bg_media_data()), 200


@config_bp.route("/api/v1/config/bg-media", methods=["POST"])
def apply_or_select_bg_media():
    body = get_json_body(required=False)
    convert_video = bool(body.get("convert_video", True))
    file_path = body.get("file_path")
    api = get_api()
    if file_path:
        return jsonify(api._get_media_bg_service().apply_bg_media_from_path(file_path, convert_video=convert_video)), 200
    return jsonify(api.select_bg_media(convert_video=convert_video)), 200


@config_bp.route("/api/v1/themes", methods=["GET"])
def get_custom_themes():
    return jsonify(get_api().get_custom_themes()), 200


@config_bp.route("/api/v1/themes", methods=["PUT"])
def save_custom_themes():
    body = get_json_body(required=True)
    return jsonify({"ok": bool(get_api().save_custom_themes(body))}), 200


@config_bp.route("/api/v1/themes", methods=["POST"])
def save_custom_theme():
    body = get_json_body(required=True)
    return jsonify({"ok": bool(get_api().save_custom_theme(body))}), 200


@config_bp.route("/api/v1/themes/<path:theme_id>", methods=["DELETE"])
def delete_custom_theme(theme_id: str):
    return jsonify({"ok": bool(get_api().delete_custom_theme(theme_id))}), 200


@config_bp.route("/api/v1/themes/export", methods=["POST"])
def export_theme():
    body = get_json_body(required=True)
    api = get_api()
    theme = body.get("theme", body)
    save_path = body.get("save_path")
    if save_path:
        return jsonify(api._get_theme_service().export_theme_to_path(theme, save_path)), 200
    return jsonify(api.export_theme_dialog(theme)), 200


@config_bp.route("/api/v1/themes/import", methods=["POST"])
def import_theme():
    body = get_json_body(required=False)
    api = get_api()
    open_path = body.get("open_path")
    if open_path:
        return jsonify(api._get_theme_service().import_theme_from_path(open_path)), 200
    return jsonify(api.import_theme_dialog()), 200


@config_bp.route("/api/v1/code-templates", methods=["GET"])
def get_code_templates():
    return jsonify(get_api().get_code_templates()), 200


@config_bp.route("/api/v1/code-templates", methods=["PUT"])
def save_code_templates():
    body = get_json_body(required=True)
    return jsonify({"ok": bool(get_api().save_code_templates(body))}), 200
