"""Flask Blueprint for System, Diagnostics, Shell, and Session Lifecycle (/api/v1)."""

from __future__ import annotations

from flask import Blueprint, jsonify

from api.routes.helpers import get_api, get_json_body, json_error

system_bp = Blueprint("pyxis_v1_system", __name__)


@system_bp.route("/api/v1/system/version", methods=["GET"])
def get_version_info():
    return jsonify(get_api().get_version_info()), 200


@system_bp.route("/api/v1/update/check", methods=["GET"])
def check_update():
    return jsonify(get_api().check_update()), 200


@system_bp.route("/api/v1/update/download", methods=["POST"])
def download_update():
    return jsonify(get_api().download_update()), 200


@system_bp.route("/api/v1/update/status", methods=["GET"])
def get_update_status():
    return jsonify(get_api().get_update_status()), 200


@system_bp.route("/api/v1/update/install", methods=["POST"])
def install_update():
    return jsonify(get_api().install_update()), 200


@system_bp.route("/api/v1/system/cleanup-temp", methods=["POST"])
def cleanup_temp_files():
    body = get_json_body(required=False)
    max_age_hours = body.get("max_age_hours", 72)
    force_all = bool(body.get("force_all", False))
    return jsonify(get_api().cleanup_temp_files(max_age_hours=max_age_hours, force_all=force_all)), 200


@system_bp.route("/api/v1/diagnostics/logs", methods=["GET"])
def get_console_logs():
    return jsonify(get_api().get_console_logs()), 200


@system_bp.route("/api/v1/diagnostics/logs", methods=["DELETE"])
def clear_console_logs():
    return jsonify(get_api().clear_console_logs()), 200


@system_bp.route("/api/v1/diagnostics/client-log", methods=["POST"])
def post_client_log():
    body = get_json_body(required=True)
    level = str(body.get("level", "info")).strip().lower()
    if "message" not in body:
        return json_error("Missing required field: 'message'", 400)
    message = body["message"]
    if level == "error":
        get_api().log_js_error(message)
    else:
        get_api().log_js_info(message)
    return jsonify({"ok": True}), 200


@system_bp.route("/api/v1/diagnostics/player-event", methods=["POST"])
def post_player_event():
    body = get_json_body(required=True)
    if "message" not in body:
        return json_error("Missing required field: 'message'", 400)
    get_api().log_player_event(body["message"])
    return jsonify({"ok": True}), 200


@system_bp.route("/api/v1/diagnostics/bug-report", methods=["POST"])
def send_bug_report():
    body = get_json_body(required=True)
    return jsonify(get_api().send_bug_report(body)), 200


@system_bp.route("/api/v1/shell/open-url", methods=["POST"])
def open_external_url():
    body = get_json_body(required=True)
    url = body.get("url")
    if not url:
        return json_error("Missing required field: 'url'", 400)
    return jsonify({"ok": bool(get_api().open_external_url(url))}), 200


@system_bp.route("/api/v1/session/release-lock", methods=["POST"])
def release_lock():
    get_api().release_lock()
    return jsonify({"ok": True}), 200


@system_bp.route("/api/v1/session/complete", methods=["POST"])
def complete_and_hide():
    return jsonify({"ok": bool(get_api().complete_and_hide())}), 200


@system_bp.route("/api/v1/session/shutdown", methods=["POST"])
def shutdown_daemon():
    get_api().shutdown_daemon()
    return jsonify({"status": "shutting_down"}), 200


@system_bp.route("/api/v1/session/graph", methods=["GET"])
def get_session_graph():
    return jsonify(get_api().get_session_graph()), 200


@system_bp.route("/api/v1/session/graph", methods=["PUT"])
def save_session_graph():
    body = get_json_body(required=True, allow_any_type=True)
    payload = body.get("payload", body) if isinstance(body, dict) and "payload" in body and "nodes" not in body else body
    return jsonify({"ok": bool(get_api().save_session(payload))}), 200
