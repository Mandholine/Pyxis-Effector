# -*- coding: utf-8 -*-
"""Flask Blueprint for Documentation endpoints."""

from __future__ import annotations

from flask import Blueprint, request

from api.helpers import err, get_service, ok

docs_bp = Blueprint("docs_api", __name__)


@docs_bp.route("/api/docs/toc", methods=["GET"])
def get_docs_toc():
    lang = request.args.get("lang")
    return ok(get_service().get_docs_toc(lang=lang))


@docs_bp.route("/api/docs/chapter", methods=["GET"])
def get_doc_chapter():
    filename = request.args.get("filename")
    if not filename:
        return err("Missing required query parameter: 'filename'", 400)
    lang = request.args.get("lang")
    return ok(get_service().get_doc_chapter(filename, lang=lang))


@docs_bp.route("/api/docs/image", methods=["GET"])
def get_doc_image():
    name = request.args.get("name")
    if not name:
        return err("Missing required query parameter: 'name'", 400)
    return ok(get_service().get_doc_image(name))


@docs_bp.route("/api/docs/node", methods=["GET"])
def get_node_doc():
    node_type = request.args.get("node_type")
    if not node_type:
        return err("Missing required query parameter: 'node_type'", 400)
    lang = request.args.get("lang")
    return ok(get_service().get_node_doc(node_type, lang=lang))
