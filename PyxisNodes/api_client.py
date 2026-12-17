# -*- coding: utf-8 -*-
"""Root re-export bridge for PyxisNodes/src/api_client.py."""

from __future__ import annotations

import importlib.util
import os
import sys

_ROOT = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.join(_ROOT, "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

_src_client_path = os.path.join(_SRC, "api_client.py")
_spec = importlib.util.spec_from_file_location("pyxis_src_api_client", _src_client_path)
if _spec and _spec.loader:
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    DEFAULT_API_URL = _mod.DEFAULT_API_URL
    PyxisAPIClient = _mod.PyxisAPIClient
    PyxisAPIError = _mod.PyxisAPIError

__all__ = ["DEFAULT_API_URL", "PyxisAPIClient", "PyxisAPIError"]
