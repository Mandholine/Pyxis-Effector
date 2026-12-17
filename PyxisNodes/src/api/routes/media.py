# -*- coding: utf-8 -*-
"""Flask Blueprint for FFmpeg Management and Background Media Selection endpoints."""

from __future__ import annotations

from flask import Blueprint

from api.helpers import get_json_body, get_service, ok

media_bp = Blueprint("media_api", __name__)


@media_bp.route("/api/media/ffmpeg/status", methods=["GET"])
def check_ffmpeg_status():
    return ok(get_service().check_ffmpeg_status())


@media_bp.route("/api/media/ffmpeg/download", methods=["POST"])
def start_ffmpeg_download():
    return ok(get_service().start_ffmpeg_download())


@media_bp.route("/api/media/ffmpeg/download-progress", methods=["GET"])
def get_ffmpeg_download_progress():
    return ok(get_service().get_ffmpeg_download_progress())


@media_bp.route("/api/media/select-bg-image", methods=["POST"])
def select_bg_image():
    return ok(get_service().select_bg_image())


@media_bp.route("/api/media/select-bg-media", methods=["POST"])
def select_bg_media():
    body = get_json_body(required=False)
    convert_video = bool(body.get("convert_video", True))
    return ok(get_service().select_bg_media(convert_video=convert_video))
