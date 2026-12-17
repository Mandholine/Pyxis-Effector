# -*- coding: utf-8 -*-
"""Flask Blueprint for Session, Templates, Console Logs, and System Lifecycle endpoints."""

from __future__ import annotations

from flask import Blueprint

from api.helpers import err, get_json_body, get_service, ok

session_bp = Blueprint("session_api", __name__)


@session_bp.route("/api/session/graph", methods=["GET"])
def get_session_graph():
    return ok(get_service().get_session_graph())


@session_bp.route("/api/session/save", methods=["POST"])
def save_session():
    body = get_json_body(required=True)
    payload = body.get("payload", body)
    return ok(get_service().save_session(payload))


@session_bp.route("/api/session/manifest", methods=["GET"])
def get_manifest():
    return ok(get_service().get_manifest())


@session_bp.route("/api/session/version", methods=["GET"])
def get_version_info():
    return ok(get_service().get_version_info())


@session_bp.route("/api/session/logs", methods=["GET"])
def get_console_logs():
    return ok(get_service().get_console_logs())


@session_bp.route("/api/session/logs", methods=["DELETE"])
@session_bp.route("/api/session/logs/clear", methods=["POST"])
def clear_console_logs():
    return ok(get_service().clear_console_logs())


@session_bp.route("/api/session/logs/js-error", methods=["POST"])
def log_js_error():
    body = get_json_body(required=True)
    if "msg" not in body:
        return err("Missing required field: 'msg'", 400)
    return ok(get_service().log_js_error(body["msg"]))


@session_bp.route("/api/session/logs/js-info", methods=["POST"])
def log_js_info():
    body = get_json_body(required=True)
    if "msg" not in body:
        return err("Missing required field: 'msg'", 400)
    return ok(get_service().log_js_info(body["msg"]))


@session_bp.route("/api/session/logs/player-event", methods=["POST"])
def log_player_event():
    body = get_json_body(required=True)
    if "msg" not in body:
        return err("Missing required field: 'msg'", 400)
    return ok(get_service().log_player_event(body["msg"]))


@session_bp.route("/api/templates", methods=["GET"])
def list_templates():
    return ok(get_service().list_templates())


@session_bp.route("/api/templates/<path:template_id>", methods=["GET"])
def load_template(template_id: str):
    return ok(get_service().load_template(template_id))


@session_bp.route("/api/templates", methods=["POST"])
def save_template():
    body = get_json_body(required=True)
    if "name" not in body or "payload" not in body:
        return err("Missing required fields: 'name' and 'payload'", 400)
    return ok(
        get_service().save_template(
            body["name"],
            body.get("comment", ""),
            body["payload"],
            body.get("template_id"),
        )
    )


@session_bp.route("/api/templates/save-as", methods=["POST"])
def save_template_as():
    body = get_json_body(required=True)
    payload = body.get("payload", body)
    return ok(get_service().save_template_as(payload, body.get("default_name")))


@session_bp.route("/api/templates/<path:template_id>", methods=["DELETE"])
def delete_template(template_id: str):
    return ok(get_service().delete_template(template_id))


@session_bp.route("/api/templates/<path:template_id>/favorite", methods=["POST"])
def toggle_favorite(template_id: str):
    return ok(get_service().toggle_favorite(template_id))


@session_bp.route("/api/templates/<path:template_id>/export", methods=["POST"])
def export_template(template_id: str):
    return ok(get_service().export_template(template_id))


@session_bp.route("/api/templates/import", methods=["POST"])
def import_template():
    return ok(get_service().import_template())


@session_bp.route("/api/system/bug-report", methods=["POST"])
def send_bug_report():
    body = get_json_body(required=True)
    payload = body.get("payload", body)
    return ok(get_service().send_bug_report(payload))


@session_bp.route("/api/system/open-url", methods=["POST"])
def open_external_url():
    body = get_json_body(required=True)
    url = body.get("url")
    if not url:
        return err("Missing required field: 'url'", 400)
    return ok(get_service().open_external_url(url))


@session_bp.route("/api/system/release-lock", methods=["POST"])
def release_lock():
    return ok(get_service().release_lock())


@session_bp.route("/api/system/complete-and-hide", methods=["POST"])
def complete_and_hide():
    return ok(get_service().complete_and_hide())


@session_bp.route("/api/system/shutdown-daemon", methods=["POST"])
def shutdown_daemon():
    return ok(get_service().shutdown_daemon())
