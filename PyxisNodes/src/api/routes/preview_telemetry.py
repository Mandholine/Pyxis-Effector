"""Flask Blueprint for FFmpeg Tools, Preview Pipeline, Fonts, ASS Generation, and Telemetry (/api/v1)."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from api.routes.helpers import get_api, get_json_body

preview_telemetry_bp = Blueprint("pyxis_v1_preview_telemetry", __name__)


@preview_telemetry_bp.route("/api/v1/tools/ffmpeg/status", methods=["GET"])
def check_ffmpeg_status():
    return jsonify(get_api().check_ffmpeg_status()), 200


@preview_telemetry_bp.route("/api/v1/tools/ffmpeg/download", methods=["POST"])
def start_ffmpeg_download():
    return jsonify(get_api().start_ffmpeg_download()), 200


@preview_telemetry_bp.route("/api/v1/tools/ffmpeg/progress", methods=["GET"])
def get_ffmpeg_download_progress():
    return jsonify(get_api().get_ffmpeg_download_progress()), 200


@preview_telemetry_bp.route("/api/v1/preview/cache/invalidate-aegisub", methods=["POST"])
def invalidate_aegisub_cache():
    get_api().invalidate_aegisub_cache()
    return jsonify({"invalidated": True}), 200


@preview_telemetry_bp.route("/api/v1/preview/prewarm", methods=["POST"])
def prewarm_aegisub_preview():
    return jsonify({"started": bool(get_api().prewarm_aegisub_preview())}), 200


@preview_telemetry_bp.route("/api/v1/preview/cache/invalidate-base", methods=["POST"])
def invalidate_preview_base_cache():
    get_api().invalidate_preview_base_cache()
    return jsonify({"invalidated": True}), 200


@preview_telemetry_bp.route("/api/v1/preview/ensure-base", methods=["POST"])
def ensure_preview_base_ass():
    return jsonify(get_api().ensure_preview_base_ass()), 200


@preview_telemetry_bp.route("/api/v1/preview/info", methods=["POST"])
def get_preview_info():
    body = get_json_body(required=False)
    return (
        jsonify(
            get_api().get_preview_info(
                source=body.get("source", "base"),
                target_output_id=body.get("target_output_id"),
                payload=body.get("payload"),
            )
        ),
        200,
    )


@preview_telemetry_bp.route("/api/v1/preview/video-url", methods=["POST"])
def get_preview_video_url():
    body = get_json_body(required=False)
    url = get_api().get_preview_video_data_url(
        source=body.get("source", "base"),
        target_output_id=body.get("target_output_id"),
        payload=body.get("payload"),
    )
    return jsonify({"video_url": url}), 200


@preview_telemetry_bp.route("/api/v1/preview/audio-url", methods=["POST"])
def get_preview_audio_url():
    body = get_json_body(required=False)
    url = get_api().get_preview_audio_data_url(
        source=body.get("source", "base"),
        target_output_id=body.get("target_output_id"),
        payload=body.get("payload"),
    )
    return jsonify({"audio_url": url}), 200


@preview_telemetry_bp.route("/api/v1/preview/source-bundle", methods=["POST"])
def get_preview_source_bundle():
    body = get_json_body(required=False)
    return (
        jsonify(
            get_api().get_preview_source_bundle(
                source=body.get("source", "base"),
                target_output_id=body.get("target_output_id"),
                payload=body.get("payload"),
                last_fonts_hash=body.get("last_fonts_hash"),
            )
        ),
        200,
    )


@preview_telemetry_bp.route("/api/v1/preview/fonts", methods=["GET"])
def get_preview_fonts_map():
    source = request.args.get("source", "base")
    return jsonify(get_api().get_preview_fonts_map(source=source)), 200


@preview_telemetry_bp.route("/api/v1/preview/initial-ass", methods=["POST"])
def get_initial_base_ass():
    body = get_json_body(required=False)
    content = get_api().get_initial_base_ass(
        source=body.get("source", "base"),
        target_output_id=body.get("target_output_id"),
        payload=body.get("payload"),
    )
    return jsonify({"content": content}), 200


@preview_telemetry_bp.route("/api/v1/preview/generate-ass", methods=["POST"])
def generate_preview_ass():
    body = get_json_body(required=True)
    payload = body.get("payload", body)
    return (
        jsonify(
            get_api().generate_preview_ass(
                payload=payload,
                target_output_id=body.get("target_output_id"),
                out_filename=body.get("out_filename", "preview_dummy.ass"),
                preview_res_x=body.get("preview_res_x"),
                preview_res_y=body.get("preview_res_y"),
                source=body.get("source", "base"),
                for_hardsub=bool(body.get("for_hardsub", False)),
            )
        ),
        200,
    )


@preview_telemetry_bp.route("/api/v1/preview/cancel", methods=["POST"])
def cancel_preview_ass():
    return jsonify(get_api().cancel_preview_ass()), 200


@preview_telemetry_bp.route("/api/v1/preview/hardsub", methods=["POST"])
def render_preview_hardsub():
    body = get_json_body(required=True)
    api = get_api()
    payload = body.get("payload", body)
    save_path = body.get("save_path")
    if save_path:
        return (
            jsonify(
                api._get_preview_ass_service().render_preview_hardsub_to_path(
                    payload=payload,
                    save_path=save_path,
                    target_output_id=body.get("target_output_id"),
                    out_filename=body.get("out_filename"),
                    source=body.get("source", "base"),
                    base_ass_path=body.get("base_ass_path"),
                )
            ),
            200,
        )
    return (
        jsonify(
            api.render_preview_hardsub(
                payload=payload,
                target_output_id=body.get("target_output_id"),
                out_filename=body.get("out_filename"),
                source=body.get("source", "base"),
            )
        ),
        200,
    )


@preview_telemetry_bp.route("/api/v1/telemetry/run", methods=["POST"])
def run_ass_telemetry():
    body = get_json_body(required=False)
    return (
        jsonify(
            get_api().run_ass_telemetry(
                payload=body.get("payload"),
                target_output_id=body.get("target_output_id"),
                source=body.get("source", "base"),
                force_regenerate=bool(body.get("force_regenerate", False)),
                clip_start_ms=body.get("clip_start_ms"),
                clip_end_ms=body.get("clip_end_ms"),
            )
        ),
        200,
    )


@preview_telemetry_bp.route("/api/v1/telemetry/last", methods=["GET"])
def get_last_telemetry():
    return jsonify(get_api().get_last_telemetry()), 200


@preview_telemetry_bp.route("/api/v1/telemetry/cancel", methods=["POST"])
def cancel_ass_telemetry():
    return jsonify(get_api().cancel_ass_telemetry()), 200


@preview_telemetry_bp.route("/api/v1/telemetry/cache", methods=["DELETE"])
def clear_ass_telemetry():
    return jsonify(get_api().clear_ass_telemetry()), 200
