"""Shared request parsing and response helpers for Flask v1 API Blueprints."""

from __future__ import annotations

from typing import Any

from flask import current_app, jsonify, request


def get_api():
    """Return the active PyxisAPI facade bound to the current Flask application."""
    api = current_app.config.get("PYXIS_API")
    if api is None:
        raise RuntimeError("PYXIS_API is not configured on the Flask application.")
    return api


def get_json_body(*, required: bool = False, allow_any_type: bool = False) -> Any:
    """Parse JSON body from the active request, raising ValueError on malformed input."""
    raw = request.get_data(cache=True)
    if not raw or not raw.strip():
        if required:
            raise ValueError("Request body must contain valid JSON.")
        return {}
    data = request.get_json(silent=True)
    if data is None:
        raise ValueError("Invalid JSON request body.")
    if not allow_any_type and not isinstance(data, dict):
        raise ValueError("JSON request body must be a JSON object.")
    return data


def json_error(message: str, status: int = 400):
    """Build a standard JSON error response."""
    return jsonify({"error": str(message)}), status
