# -*- coding: utf-8 -*-
"""Flask Blueprint for Image Tracing, Pixel Sampling, Animation Preview, and Image File endpoints."""

from __future__ import annotations

from flask import Blueprint, request

from api.helpers import err, get_json_body, get_service, ok

images_bp = Blueprint("images_api", __name__)


@images_bp.route("/api/images/trace", methods=["POST"])
def trace_image_api():
    body = get_json_body(required=True)
    node_props = body.get("node_props", body)
    return ok(get_service().trace_image_api(node_props))


@images_bp.route("/api/images/sample-pixels", methods=["POST"])
def sample_pixels_api():
    body = get_json_body(required=True)
    node_props = body.get("node_props", body)
    return ok(get_service().sample_pixels_api(node_props))


@images_bp.route("/api/images/preview-animation", methods=["POST"])
def preview_animation_api():
    body = get_json_body(required=True)
    node_props = body.get("node_props", body)
    return ok(get_service().preview_animation_api(node_props))


@images_bp.route("/api/images/data-url", methods=["GET", "POST"])
def get_image_file_data_url():
    if request.method == "GET":
        file_path = request.args.get("file_path")
    else:
        body = get_json_body(required=True)
        file_path = body.get("file_path")
    if not file_path:
        return err("Missing required field: 'file_path'", 400)
    return ok(get_service().get_image_file_data_url(file_path))


@images_bp.route("/api/images/select-dialog", methods=["POST"])
def select_image_dialog():
    return ok(get_service().select_image_dialog())
