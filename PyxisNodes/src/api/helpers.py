# -*- coding: utf-8 -*-
"""Shared Flask request/response helpers for the Pyxis Effector REST API."""

from __future__ import annotations

from typing import Any

from flask import current_app, jsonify, request


def get_service():
    """Return the active PyxisAPI application service instance bound to the Flask app."""
    service = current_app.config.get("PYXIS_SERVICE")
    if service is None:
        raise RuntimeError("PYXIS_SERVICE is not configured on the Flask application.")
    return service


def get_json_body(*, required: bool = False) -> dict[str, Any]:
    """Parse and return the incoming JSON request body as a dict.

    Raises:
        ValueError: If the body is malformed JSON, missing when required,
            or not a JSON object.
    """
    raw = request.get_data(cache=True)
    if not raw or not raw.strip():
        if required:
            raise ValueError("Request body must contain a JSON object.")
        return {}

    data = request.get_json(silent=True)
    if data is None:
        raise ValueError("Invalid JSON request body.")
    if not isinstance(data, dict):
        raise ValueError("JSON request body must be an object.")
    return data


def ok(result: Any = None, status: int = 200):
    """Build a uniform JSON success response."""
    return jsonify({"ok": True, "result": result}), status


def err(message: str, status: int = 400, details: Any = None):
    """Build a uniform JSON error response."""
    payload: dict[str, Any] = {"ok": False, "error": str(message)}
    if details is not None:
        payload["details"] = details
    return jsonify(payload), status
