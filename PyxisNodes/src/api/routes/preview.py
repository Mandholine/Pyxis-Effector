# -*- coding: utf-8 -*-
"""Flask Blueprint for Preview Info, ASS Generation, Video/Audio URLs, and Hardsub Rendering."""

from __future__ import annotations

from flask import Blueprint, request

from api.helpers import get_json_body, get_service, ok

preview_bp = Blueprint("preview_api", __name__)


@preview_bp.route("/api/preview/info", methods=["GET", "POST"])
def get_preview_info():
    if request.method == "GET":
        source = request.args.get("source", "base")
        target_output_id = request.args.get("target_output_id")
        payload = None
    else:
        body = get_json_body(required=False)
        source = body.get("source", "base")
        target_output_id = body.get("target_output_id")
        payload = body.get("payload")
    return ok(
        get_service().get_preview_info(
            source=source,
            target_output_id=target_output_id,
            payload=payload,
        )
    )


@preview_bp.route("/api/preview/source-bundle", methods=["POST"])
def get_preview_source_bundle():
    body = get_json_body(required=False)
    return ok(
        get_service().get_preview_source_bundle(
            source=body.get("source", "base"),
            target_output_id=body.get("target_output_id"),
            payload=body.get("payload"),
            last_fonts_hash=body.get("last_fonts_hash"),
        )
    )


@preview_bp.route("/api/preview/base-ass", methods=["GET", "POST"])
def get_initial_base_ass():
    if request.method == "GET":
        source = request.args.get("source", "base")
        target_output_id = request.args.get("target_output_id")
        payload = None
    else:
        body = get_json_body(required=False)
        source = body.get("source", "base")
        target_output_id = body.get("target_output_id")
        payload = body.get("payload")
    return ok(
        get_service().get_initial_base_ass(
            source=source,
            target_output_id=target_output_id,
            payload=payload,
        )
    )


@preview_bp.route("/api/preview/ensure-base-ass", methods=["POST"])
def ensure_preview_base_ass():
    return ok(get_service().ensure_preview_base_ass())


@preview_bp.route("/api/preview/generate-ass", methods=["POST"])
def generate_preview_ass():
    body = get_json_body(required=True)
    payload = body.get("payload", body)
    return ok(
        get_service().generate_preview_ass(
            payload=payload,
            target_output_id=body.get("target_output_id"),
            out_filename=body.get("out_filename", "preview_dummy.ass"),
            preview_res_x=body.get("preview_res_x"),
            preview_res_y=body.get("preview_res_y"),
            source=body.get("source", "base"),
            for_hardsub=bool(body.get("for_hardsub", False)),
        )
    )


@preview_bp.route("/api/preview/cancel-ass", methods=["POST"])
def cancel_preview_ass():
    return ok(get_service().cancel_preview_ass())


@preview_bp.route("/api/preview/video-url", methods=["GET", "POST"])
def get_preview_video_data_url():
    if request.method == "GET":
        source = request.args.get("source", "base")
        target_output_id = request.args.get("target_output_id")
        payload = None
    else:
        body = get_json_body(required=False)
        source = body.get("source", "base")
        target_output_id = body.get("target_output_id")
        payload = body.get("payload")
    return ok(
        get_service().get_preview_video_data_url(
            source=source,
            target_output_id=target_output_id,
            payload=payload,
        )
    )


@preview_bp.route("/api/preview/audio-url", methods=["GET", "POST"])
def get_preview_audio_data_url():
    if request.method == "GET":
        source = request.args.get("source", "base")
        target_output_id = request.args.get("target_output_id")
        payload = None
    else:
        body = get_json_body(required=False)
        source = body.get("source", "base")
        target_output_id = body.get("target_output_id")
        payload = body.get("payload")
    return ok(
        get_service().get_preview_audio_data_url(
            source=source,
            target_output_id=target_output_id,
            payload=payload,
        )
    )


@preview_bp.route("/api/preview/render-hardsub", methods=["POST"])
def render_preview_hardsub():
    body = get_json_body(required=True)
    payload = body.get("payload", body)
    return ok(
        get_service().render_preview_hardsub(
            payload=payload,
            target_output_id=body.get("target_output_id"),
            out_filename=body.get("out_filename"),
            source=body.get("source", "base"),
        )
    )


@preview_bp.route("/api/preview/prewarm-aegisub", methods=["POST"])
def prewarm_aegisub_preview():
    return ok(get_service().prewarm_aegisub_preview())


@preview_bp.route("/api/preview/cache/invalidate-aegisub", methods=["POST"])
def invalidate_aegisub_cache():
    return ok(get_service().invalidate_aegisub_cache())


@preview_bp.route("/api/preview/cache/invalidate-base", methods=["POST"])
def invalidate_preview_base_cache():
    return ok(get_service().invalidate_preview_base_cache())
