# -*- coding: utf-8 -*-
"""Flask Blueprint for User Config, Custom Themes, Code Templates, Script Syntax, and Cache."""

from __future__ import annotations

from flask import Blueprint

from api.helpers import err, get_json_body, get_service, ok

config_bp = Blueprint("config_api", __name__)


@config_bp.route("/api/config/user", methods=["GET"])
def get_user_config():
    return ok(get_service().get_user_config())


@config_bp.route("/api/config/user", methods=["PUT", "POST"])
def save_user_config():
    body = get_json_body(required=True)
    payload = body.get("payload", body)
    return ok(get_service().save_user_config(payload))


@config_bp.route("/api/config/themes", methods=["GET"])
def get_custom_themes():
    return ok(get_service().get_custom_themes())


@config_bp.route("/api/config/themes", methods=["POST"])
def save_custom_theme():
    body = get_json_body(required=True)
    payload = body.get("payload", body)
    return ok(get_service().save_custom_theme(payload))


@config_bp.route("/api/config/themes", methods=["PUT"])
def save_custom_themes():
    body = get_json_body(required=True)
    payload = body.get("payload", body)
    return ok(get_service().save_custom_themes(payload))


@config_bp.route("/api/config/themes/<path:theme_id>", methods=["DELETE"])
def delete_custom_theme(theme_id: str):
    return ok(get_service().delete_custom_theme(theme_id))


@config_bp.route("/api/config/themes/export", methods=["POST"])
def export_theme_dialog():
    body = get_json_body(required=True)
    payload = body.get("payload", body)
    return ok(get_service().export_theme_dialog(payload))


@config_bp.route("/api/config/themes/import", methods=["POST"])
def import_theme_dialog():
    return ok(get_service().import_theme_dialog())


@config_bp.route("/api/config/code-templates", methods=["GET"])
def get_code_templates():
    return ok(get_service().get_code_templates())


@config_bp.route("/api/config/code-templates", methods=["PUT", "POST"])
def save_code_templates():
    body = get_json_body(required=True)
    payload = body.get("payload", body)
    return ok(get_service().save_code_templates(payload))


@config_bp.route("/api/config/bg-image", methods=["GET"])
def get_bg_image_data():
    return ok(get_service().get_bg_image_data())


@config_bp.route("/api/config/bg-media", methods=["GET"])
def get_bg_media_data():
    return ok(get_service().get_bg_media_data())


@config_bp.route("/api/config/validate-script", methods=["POST"])
def validate_script_syntax():
    body = get_json_body(required=True)
    if "script" not in body:
        return err("Missing required field: 'script'", 400)
    return ok(
        get_service().validate_script_syntax(
            body["script"],
            language=body.get("language", "Python"),
        )
    )


@config_bp.route("/api/config/cache/clean", methods=["POST"])
def clean_temp_cache():
    body = get_json_body(required=False)
    return ok(
        get_service().clean_temp_cache(
            max_age_hours=body.get("max_age_hours", 72),
            force_all=bool(body.get("force_all", False)),
        )
    )


@config_bp.route("/api/config/cache/cleanup-temp", methods=["POST"])
def cleanup_temp_files():
    body = get_json_body(required=False)
    return ok(
        get_service().cleanup_temp_files(
            max_age_hours=body.get("max_age_hours", 72),
            force_all=bool(body.get("force_all", False)),
        )
    )
