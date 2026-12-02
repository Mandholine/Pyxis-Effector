# -*- coding: utf-8 -*-
# Pyxis Effector - Plugin for Aegisub
# Copyright (C) 2026 @mandholine, @effector2, @pholguinc
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation version 3.

"""PyWebView JS-Python API facade (Interfaces / Delivery layer).

Composes the application-layer services into the single ``PyxisAPI`` object
exposed to the PyWebView frontend via ``window.pywebview.api.*``.
"""

from __future__ import annotations

import os
import threading

from paths import TEMPLATES_DIR, get_user_data_dir

from application.services.config_service import ConfigServiceMixin
from application.services.docs_service import DocsServiceMixin
from application.services.font_service import FontServiceMixin
from application.services.graph_service import GraphServiceMixin
from application.services.image_service import ImageServiceMixin
from application.services.media_service import MediaServiceMixin
from application.services.preview_service import PreviewServiceMixin
from application.services.session_service import SessionServiceMixin
from application.services.telemetry_service import TelemetryServiceMixin


class PyxisAPI(
    SessionServiceMixin,
    ConfigServiceMixin,
    DocsServiceMixin,
    FontServiceMixin,
    ImageServiceMixin,
    TelemetryServiceMixin,
    GraphServiceMixin,
    MediaServiceMixin,
    PreviewServiceMixin,
):
    """Primary JavaScript-Python bridge exposed to the PyWebView graphical interface.

    Acts as a thin delivery-layer facade composing cohesive application services:
    - ``SessionServiceMixin``: session persistence, templates, logs, bug reports
    - ``ConfigServiceMixin``: user config, custom themes, code templates, temp cleanup
    - ``DocsServiceMixin``: documentation TOC, chapter & node doc serving
    - ``FontServiceMixin``: preview font resolution & GDI font extraction
    - ``ImageServiceMixin``: image tracing, pixel sampling & animation preview
    - ``TelemetryServiceMixin``: ASS rendering telemetry lifecycle
    - ``GraphServiceMixin``: graph normalization, validation, estimation & execution
    - ``MediaServiceMixin``: FFmpeg discovery/download, HW encoding & media transcoding
    - ``PreviewServiceMixin``: Aegisub source caching, preview ASS & hardsub rendering
    """

    def __init__(self, temp_ass, result_file, session_file, aegisub_version="unknown", lock_file=None):
        """Initialise the Pyxis API bridge instance with session parameters."""
        self.temp_ass = temp_ass
        self.result_file = result_file
        self.session_file = session_file
        self.aegisub_version = aegisub_version
        self.lock_file = lock_file
        self._initial_lock_file = lock_file
        self._daemon_server = None
        self.system_templates_dir = TEMPLATES_DIR
        self.user_templates_dir = os.path.join(get_user_data_dir(), "templates")
        os.makedirs(self.user_templates_dir, exist_ok=True)
        self.templates_dir = self.user_templates_dir
        self._store = None
        self._active_engine = None
        self._cached_preview_base_info = None
        self._load_and_cache_preview_base()
        self._cached_docs_toc = None
        self._cached_node_map = None

        self._clip_lock = threading.RLock()
        self._aegisub_source_lock = threading.RLock()
        self._preview_base_lock = threading.RLock()
        self._aegisub_prewarm_lock = threading.Lock()
        self._aegisub_prewarm_key = None

        try:
            threading.Thread(
                target=self.cleanup_temp_files,
                kwargs={"max_age_hours": 72},
                daemon=True,
            ).start()
            threading.Thread(target=self._purge_corrupted_bg_media, daemon=True).start()
        except Exception as e:
            print(f"[Pyxis] Error starting background maintenance threads: {e}", flush=True)
