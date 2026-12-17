# -*- coding: utf-8 -*-
"""HTTP client for the Pyxis Effector Flask REST API.

All application operations are invoked over HTTP against ``PYXIS_API_URL``
(default ``http://127.0.0.1:5000``) rather than calling service functions directly.
"""

from __future__ import annotations

import os
from typing import Any, Optional
from urllib.parse import quote

import requests

DEFAULT_API_URL = "http://127.0.0.1:5000"


class PyxisAPIError(RuntimeError):
    """Raised when an HTTP call to the Pyxis Flask API fails."""

    def __init__(self, message: str, status_code: Optional[int] = None, payload: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


class PyxisAPIClient:
    """Lightweight HTTP client mirroring the complete Pyxis Effector API surface."""

    def __init__(self, base_url: Optional[str] = None, timeout: float = 120.0):
        raw_url = base_url or os.environ.get("PYXIS_API_URL") or DEFAULT_API_URL
        self.base_url = raw_url.rstrip("/")
        self.timeout = timeout
        self._session = requests.Session()
        self._session.headers.update({"Accept": "application/json"})

    def close(self) -> None:
        self._session.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[dict[str, Any]] = None,
        json_body: Any = None,
        timeout: Optional[float] = None,
        unwrap: bool = True,
    ) -> Any:
        url = f"{self.base_url}{path}"
        clean_params = {k: v for k, v in (params or {}).items() if v is not None}
        try:
            resp = self._session.request(
                method=method.upper(),
                url=url,
                params=clean_params or None,
                json=json_body,
                timeout=self.timeout if timeout is None else timeout,
            )
        except requests.RequestException as exc:
            raise PyxisAPIError(f"HTTP request failed ({method} {url}): {exc}") from exc

        try:
            data = resp.json()
        except ValueError as exc:
            if not resp.ok:
                raise PyxisAPIError(
                    f"HTTP {resp.status_code} from {method} {path}: {resp.text[:200]}",
                    status_code=resp.status_code,
                ) from exc
            return resp.text

        if not resp.ok or (isinstance(data, dict) and data.get("ok") is False):
            msg = data.get("error", f"HTTP {resp.status_code}") if isinstance(data, dict) else str(data)
            raise PyxisAPIError(msg, status_code=resp.status_code, payload=data)

        if unwrap and isinstance(data, dict) and "result" in data and data.get("ok") is True:
            return data["result"]
        return data

    # --- Health ---
    def health(self, timeout: float = 5.0) -> dict[str, Any]:
        return self._request("GET", "/api/health", timeout=timeout, unwrap=False)

    # --- Session, Templates, Logs & System ---
    def get_session_graph(self):
        return self._request("GET", "/api/session/graph")

    def save_session(self, payload):
        return self._request("POST", "/api/session/save", json_body={"payload": payload})

    def get_manifest(self):
        return self._request("GET", "/api/session/manifest")

    def get_version_info(self):
        return self._request("GET", "/api/session/version")

    def get_console_logs(self):
        return self._request("GET", "/api/session/logs")

    def clear_console_logs(self):
        return self._request("DELETE", "/api/session/logs")

    def log_js_error(self, msg):
        return self._request("POST", "/api/session/logs/js-error", json_body={"msg": msg})

    def log_js_info(self, msg):
        return self._request("POST", "/api/session/logs/js-info", json_body={"msg": msg})

    def log_player_event(self, msg):
        return self._request("POST", "/api/session/logs/player-event", json_body={"msg": msg})

    def list_templates(self):
        return self._request("GET", "/api/templates")

    def load_template(self, template_id):
        return self._request("GET", f"/api/templates/{quote(str(template_id), safe='')}")

    def save_template(self, name, comment, payload, template_id=None):
        return self._request(
            "POST",
            "/api/templates",
            json_body={
                "name": name,
                "comment": comment,
                "payload": payload,
                "template_id": template_id,
            },
        )

    def save_template_as(self, payload, default_name=None):
        return self._request(
            "POST",
            "/api/templates/save-as",
            json_body={"payload": payload, "default_name": default_name},
        )

    def delete_template(self, template_id):
        return self._request("DELETE", f"/api/templates/{quote(str(template_id), safe='')}")

    def toggle_favorite(self, template_id):
        return self._request("POST", f"/api/templates/{quote(str(template_id), safe='')}/favorite")

    def export_template(self, template_id):
        return self._request("POST", f"/api/templates/{quote(str(template_id), safe='')}/export")

    def import_template(self):
        return self._request("POST", "/api/templates/import")

    def send_bug_report(self, payload):
        return self._request("POST", "/api/system/bug-report", json_body={"payload": payload})

    def open_external_url(self, url):
        return self._request("POST", "/api/system/open-url", json_body={"url": url})

    def release_lock(self):
        return self._request("POST", "/api/system/release-lock")

    def complete_and_hide(self):
        return self._request("POST", "/api/system/complete-and-hide")

    def shutdown_daemon(self):
        return self._request("POST", "/api/system/shutdown-daemon")

    # --- Config, Themes, Code Templates, Script Syntax & Cache ---
    def get_user_config(self):
        return self._request("GET", "/api/config/user")

    def save_user_config(self, payload):
        return self._request("PUT", "/api/config/user", json_body={"payload": payload})

    def get_custom_themes(self):
        return self._request("GET", "/api/config/themes")

    def save_custom_theme(self, payload):
        return self._request("POST", "/api/config/themes", json_body={"payload": payload})

    def save_custom_themes(self, payload):
        return self._request("PUT", "/api/config/themes", json_body={"payload": payload})

    def delete_custom_theme(self, theme_id):
        return self._request("DELETE", f"/api/config/themes/{quote(str(theme_id), safe='')}")

    def export_theme_dialog(self, payload):
        return self._request("POST", "/api/config/themes/export", json_body={"payload": payload})

    def import_theme_dialog(self):
        return self._request("POST", "/api/config/themes/import")

    def get_code_templates(self):
        return self._request("GET", "/api/config/code-templates")

    def save_code_templates(self, payload):
        return self._request("PUT", "/api/config/code-templates", json_body={"payload": payload})

    def get_bg_image_data(self):
        return self._request("GET", "/api/config/bg-image")

    def get_bg_media_data(self):
        return self._request("GET", "/api/config/bg-media")

    def validate_script_syntax(self, script, language="Python"):
        return self._request(
            "POST",
            "/api/config/validate-script",
            json_body={"script": script, "language": language},
        )

    def clean_temp_cache(self, max_age_hours=72, force_all=False):
        return self._request(
            "POST",
            "/api/config/cache/clean",
            json_body={"max_age_hours": max_age_hours, "force_all": force_all},
        )

    def cleanup_temp_files(self, max_age_hours=72, force_all=False):
        return self._request(
            "POST",
            "/api/config/cache/cleanup-temp",
            json_body={"max_age_hours": max_age_hours, "force_all": force_all},
        )

    # --- Documentation ---
    def get_docs_toc(self, lang=None):
        return self._request("GET", "/api/docs/toc", params={"lang": lang})

    def get_doc_chapter(self, filename, lang=None):
        return self._request("GET", "/api/docs/chapter", params={"filename": filename, "lang": lang})

    def get_doc_image(self, name):
        return self._request("GET", "/api/docs/image", params={"name": name})

    def get_node_doc(self, node_type, lang=None):
        return self._request("GET", "/api/docs/node", params={"node_type": node_type, "lang": lang})

    # --- Fonts ---
    def get_preview_fonts_map(self, source="base"):
        return self._request("GET", "/api/fonts/preview-map", params={"source": source})

    # --- Images ---
    def trace_image_api(self, node_props):
        return self._request("POST", "/api/images/trace", json_body={"node_props": node_props})

    def sample_pixels_api(self, node_props):
        return self._request("POST", "/api/images/sample-pixels", json_body={"node_props": node_props})

    def preview_animation_api(self, node_props):
        return self._request("POST", "/api/images/preview-animation", json_body={"node_props": node_props})

    def get_image_file_data_url(self, file_path):
        return self._request("POST", "/api/images/data-url", json_body={"file_path": file_path})

    def select_image_dialog(self):
        return self._request("POST", "/api/images/select-dialog")

    # --- Telemetry ---
    def run_ass_telemetry(
        self,
        payload=None,
        target_output_id=None,
        source="base",
        force_regenerate=False,
        clip_start_ms=None,
        clip_end_ms=None,
    ):
        return self._request(
            "POST",
            "/api/telemetry/run",
            json_body={
                "payload": payload,
                "target_output_id": target_output_id,
                "source": source,
                "force_regenerate": force_regenerate,
                "clip_start_ms": clip_start_ms,
                "clip_end_ms": clip_end_ms,
            },
        )

    def get_last_telemetry(self):
        return self._request("GET", "/api/telemetry/last")

    def cancel_ass_telemetry(self):
        return self._request("POST", "/api/telemetry/cancel")

    def clear_ass_telemetry(self):
        return self._request("POST", "/api/telemetry/clear")

    # --- Graph ---
    def process_graph(self, payload):
        return self._request("POST", "/api/graph/process", json_body={"payload": payload})

    def validate_graph(self, payload):
        return self._request("POST", "/api/graph/validate", json_body={"payload": payload})

    def estimate_workload_api(self, graph_payload):
        return self._request("POST", "/api/graph/estimate", json_body={"graph_payload": graph_payload})

    def cancel_generation(self):
        return self._request("POST", "/api/graph/cancel")

    # --- Media & FFmpeg ---
    def check_ffmpeg_status(self):
        return self._request("GET", "/api/media/ffmpeg/status")

    def start_ffmpeg_download(self):
        return self._request("POST", "/api/media/ffmpeg/download")

    def get_ffmpeg_download_progress(self):
        return self._request("GET", "/api/media/ffmpeg/download-progress")

    def select_bg_image(self):
        return self._request("POST", "/api/media/select-bg-image")

    def select_bg_media(self, convert_video=True):
        return self._request("POST", "/api/media/select-bg-media", json_body={"convert_video": convert_video})

    # --- Preview ---
    def get_preview_info(self, source="base", target_output_id=None, payload=None):
        return self._request(
            "POST",
            "/api/preview/info",
            json_body={"source": source, "target_output_id": target_output_id, "payload": payload},
        )

    def get_preview_source_bundle(
        self,
        source="base",
        target_output_id=None,
        payload=None,
        last_fonts_hash=None,
    ):
        return self._request(
            "POST",
            "/api/preview/source-bundle",
            json_body={
                "source": source,
                "target_output_id": target_output_id,
                "payload": payload,
                "last_fonts_hash": last_fonts_hash,
            },
        )

    def get_initial_base_ass(self, source="base", target_output_id=None, payload=None):
        return self._request(
            "POST",
            "/api/preview/base-ass",
            json_body={"source": source, "target_output_id": target_output_id, "payload": payload},
        )

    def ensure_preview_base_ass(self):
        return self._request("POST", "/api/preview/ensure-base-ass")

    def generate_preview_ass(
        self,
        payload,
        target_output_id=None,
        out_filename="preview_dummy.ass",
        preview_res_x=None,
        preview_res_y=None,
        source="base",
        for_hardsub=False,
    ):
        return self._request(
            "POST",
            "/api/preview/generate-ass",
            json_body={
                "payload": payload,
                "target_output_id": target_output_id,
                "out_filename": out_filename,
                "preview_res_x": preview_res_x,
                "preview_res_y": preview_res_y,
                "source": source,
                "for_hardsub": for_hardsub,
            },
        )

    def cancel_preview_ass(self):
        return self._request("POST", "/api/preview/cancel-ass")

    def get_preview_video_data_url(self, source="base", target_output_id=None, payload=None):
        return self._request(
            "POST",
            "/api/preview/video-url",
            json_body={"source": source, "target_output_id": target_output_id, "payload": payload},
        )

    def get_preview_audio_data_url(self, source="base", target_output_id=None, payload=None):
        return self._request(
            "POST",
            "/api/preview/audio-url",
            json_body={"source": source, "target_output_id": target_output_id, "payload": payload},
        )

    def render_preview_hardsub(self, payload, target_output_id=None, out_filename=None, source="base"):
        return self._request(
            "POST",
            "/api/preview/render-hardsub",
            json_body={
                "payload": payload,
                "target_output_id": target_output_id,
                "out_filename": out_filename,
                "source": source,
            },
        )

    def prewarm_aegisub_preview(self):
        return self._request("POST", "/api/preview/prewarm-aegisub")

    def invalidate_aegisub_cache(self):
        return self._request("POST", "/api/preview/cache/invalidate-aegisub")

    def invalidate_preview_base_cache(self):
        return self._request("POST", "/api/preview/cache/invalidate-base")
