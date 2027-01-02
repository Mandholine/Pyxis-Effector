"""Python HTTP client for the canonical Pyxis Effector /api/v1 Flask REST API."""

from __future__ import annotations

import os
from typing import Any, Dict, Optional
from urllib.parse import quote

import requests

from api.contracts import TRANSPORT_POLICY

DEFAULT_API_URL = f"http://{TRANSPORT_POLICY.bind_host}:5000"


class PyxisHTTPError(RuntimeError):
    """Raised when an HTTP call to the Pyxis /api/v1 Flask API fails."""

    def __init__(self, message: str, status_code: Optional[int] = None, payload: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


class PyxisHTTPClient:
    """Lightweight requests-based client implementing all canonical /api/v1 contracts."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        auth_token: Optional[str] = None,
        timeout: float = 120.0,
    ) -> None:
        raw_url = base_url or os.environ.get("PYXIS_API_URL") or DEFAULT_API_URL
        self.base_url = raw_url.rstrip("/")
        self.auth_token = auth_token if auth_token is not None else TRANSPORT_POLICY.client_auth_token
        self.timeout = timeout
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Accept": "application/json",
                TRANSPORT_POLICY.auth_header: self.auth_token,
            }
        )

    def close(self) -> None:
        self._session.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        json_body: Any = None,
        timeout: Optional[float] = None,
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
            raise PyxisHTTPError(f"HTTP request failed ({method} {url}): {exc}") from exc

        try:
            data = resp.json()
        except ValueError as exc:
            if not resp.ok:
                raise PyxisHTTPError(
                    f"HTTP {resp.status_code} from {method} {path}: {resp.text[:200]}",
                    status_code=resp.status_code,
                ) from exc
            return resp.text

        if not resp.ok:
            msg = data.get("error", f"HTTP {resp.status_code}") if isinstance(data, dict) else str(data)
            raise PyxisHTTPError(msg, status_code=resp.status_code, payload=data)
        return data

    # --- Health ---
    def health(self, timeout: float = 5.0) -> Dict[str, Any]:
        return self._request("GET", "/api/v1/health", timeout=timeout)

    # --- System, Diagnostics, Shell & Session ---
    def get_version_info(self):
        return self._request("GET", "/api/v1/system/version")

    def cleanup_temp_files(self, max_age_hours: int = 72, force_all: bool = False):
        return self._request(
            "POST",
            "/api/v1/system/cleanup-temp",
            json_body={"max_age_hours": max_age_hours, "force_all": force_all},
        )

    clean_temp_cache = cleanup_temp_files

    def get_console_logs(self):
        return self._request("GET", "/api/v1/diagnostics/logs")

    def clear_console_logs(self):
        return self._request("DELETE", "/api/v1/diagnostics/logs")

    def log_js_error(self, message: str):
        return self._request("POST", "/api/v1/diagnostics/client-log", json_body={"level": "error", "message": message})

    def log_js_info(self, message: str):
        return self._request("POST", "/api/v1/diagnostics/client-log", json_body={"level": "info", "message": message})

    def log_player_event(self, message: str):
        return self._request("POST", "/api/v1/diagnostics/player-event", json_body={"message": message})

    def send_bug_report(self, payload: Dict[str, Any]):
        return self._request("POST", "/api/v1/diagnostics/bug-report", json_body=payload)

    def open_external_url(self, url: str):
        return self._request("POST", "/api/v1/shell/open-url", json_body={"url": url})

    def release_lock(self):
        return self._request("POST", "/api/v1/session/release-lock")

    def complete_and_hide(self):
        return self._request("POST", "/api/v1/session/complete")

    def check_update(self):
        return self._request("GET", "/api/v1/update/check")

    def download_update(self):
        return self._request("POST", "/api/v1/update/download")

    def get_update_status(self):
        return self._request("GET", "/api/v1/update/status")

    def install_update(self):
        return self._request("POST", "/api/v1/update/install")

    def shutdown_daemon(self):
        return self._request("POST", "/api/v1/session/shutdown")

    def get_session_graph(self):
        return self._request("GET", "/api/v1/session/graph")

    def save_session(self, payload: Any):
        return self._request("PUT", "/api/v1/session/graph", json_body=payload)

    # --- Config, Zoom, Background Media, Themes & Code Templates ---
    def get_user_config(self):
        return self._request("GET", "/api/v1/config")

    def save_user_config(self, payload: Dict[str, Any]):
        return self._request("PATCH", "/api/v1/config", json_body=payload)

    def get_ui_zoom(self):
        return self._request("GET", "/api/v1/config/zoom")

    def set_ui_zoom(self, zoom: float):
        return self._request("PUT", "/api/v1/config/zoom", json_body={"zoom": zoom})

    def step_ui_zoom(self, delta: int):
        return self._request("POST", "/api/v1/config/zoom/step", json_body={"delta": delta})

    def get_bg_image_data(self):
        return self._request("GET", "/api/v1/config/bg-media/image")

    def get_bg_media_data(self):
        return self._request("GET", "/api/v1/config/bg-media")

    def apply_bg_media(self, file_path: Optional[str] = None, convert_video: bool = True):
        body: Dict[str, Any] = {"convert_video": convert_video}
        if file_path is not None:
            body["file_path"] = file_path
        return self._request("POST", "/api/v1/config/bg-media", json_body=body)

    def get_custom_themes(self):
        return self._request("GET", "/api/v1/themes")

    def save_custom_themes(self, payload: Dict[str, Any]):
        return self._request("PUT", "/api/v1/themes", json_body=payload)

    def save_custom_theme(self, payload: Dict[str, Any]):
        return self._request("POST", "/api/v1/themes", json_body=payload)

    def delete_custom_theme(self, theme_id: str):
        return self._request("DELETE", f"/api/v1/themes/{quote(str(theme_id), safe='')}")

    def export_theme(self, theme: Dict[str, Any], save_path: Optional[str] = None):
        body: Dict[str, Any] = {"theme": theme}
        if save_path is not None:
            body["save_path"] = save_path
        return self._request("POST", "/api/v1/themes/export", json_body=body)

    def import_theme(self, open_path: Optional[str] = None):
        body = {"open_path": open_path} if open_path is not None else {}
        return self._request("POST", "/api/v1/themes/import", json_body=body)

    def get_code_templates(self):
        return self._request("GET", "/api/v1/code-templates")

    def save_code_templates(self, payload: Dict[str, Any]):
        return self._request("PUT", "/api/v1/code-templates", json_body=payload)

    # --- Templates & Docs ---
    def list_templates(self):
        return self._request("GET", "/api/v1/templates")

    def load_template(self, template_id: str):
        return self._request("GET", f"/api/v1/templates/{quote(str(template_id), safe='')}")

    def save_template(self, name: str, comment: str, payload: Dict[str, Any], template_id: Optional[str] = None):
        return self._request(
            "POST",
            "/api/v1/templates",
            json_body={"name": name, "comment": comment, "payload": payload, "template_id": template_id},
        )

    def save_template_as(self, payload: Dict[str, Any], save_path: Optional[str] = None, default_name: Optional[str] = None):
        body: Dict[str, Any] = {"payload": payload}
        if save_path is not None:
            body["save_path"] = save_path
        if default_name is not None:
            body["default_name"] = default_name
        return self._request("POST", "/api/v1/templates/export-file", json_body=body)

    def delete_template(self, template_id: str):
        return self._request("DELETE", f"/api/v1/templates/{quote(str(template_id), safe='')}")

    def toggle_favorite(self, template_id: str):
        return self._request("POST", f"/api/v1/templates/{quote(str(template_id), safe='')}/favorite")

    def export_template(self, template_id: str, save_path: Optional[str] = None):
        return self._request(
            "GET",
            f"/api/v1/templates/{quote(str(template_id), safe='')}/export",
            params={"save_path": save_path},
        )

    def import_template(self, load_path: Optional[str] = None):
        body = {"load_path": load_path} if load_path is not None else {}
        return self._request("POST", "/api/v1/templates/import", json_body=body)

    def get_docs_toc(self, lang: Optional[str] = None):
        return self._request("GET", "/api/v1/docs/toc", params={"lang": lang})

    def get_doc_chapter(self, filename: str, lang: Optional[str] = None):
        return self._request("GET", f"/api/v1/docs/chapter/{quote(str(filename), safe='')}", params={"lang": lang})

    def get_node_doc(self, node_type: str, lang: Optional[str] = None):
        return self._request("GET", "/api/v1/docs/node", params={"type": node_type, "lang": lang})

    def get_doc_image(self, name: str):
        return self._request("GET", f"/api/v1/docs/image/{quote(str(name), safe='')}")

    # --- Graph & Assets ---
    def get_manifest(self):
        return self._request("GET", "/api/v1/nodes/manifest")

    def validate_graph(self, payload: Any):
        return self._request("POST", "/api/v1/graph/validate", json_body=payload)

    def validate_script_syntax(self, script: str, language: str = "Python"):
        return self._request("POST", "/api/v1/graph/validate-script", json_body={"script": script, "language": language})

    def estimate_workload(self, graph_payload: Any):
        return self._request("POST", "/api/v1/graph/estimate", json_body=graph_payload)

    def process_graph(self, payload: Any):
        return self._request("POST", "/api/v1/graph/process", json_body=payload)

    def cancel_generation(self):
        return self._request("POST", "/api/v1/graph/cancel")

    def select_image_dialog(self):
        return self._request("POST", "/api/v1/assets/select-image")

    def get_image_file_data_url(self, file_path: str):
        return self._request("GET", "/api/v1/assets/image-data", params={"path": file_path})

    def trace_image(self, node_props: Dict[str, Any]):
        return self._request("POST", "/api/v1/geometry/trace-image", json_body=node_props)

    def sample_pixels(self, node_props: Dict[str, Any]):
        return self._request("POST", "/api/v1/geometry/sample-pixels", json_body=node_props)

    def preview_animation(self, node_props: Dict[str, Any]):
        return self._request("POST", "/api/v1/animation/preview", json_body=node_props)

    # --- FFmpeg Tools, Preview & Telemetry ---
    def check_ffmpeg_status(self):
        return self._request("GET", "/api/v1/tools/ffmpeg/status")

    def start_ffmpeg_download(self):
        return self._request("POST", "/api/v1/tools/ffmpeg/download")

    def get_ffmpeg_download_progress(self):
        return self._request("GET", "/api/v1/tools/ffmpeg/progress")

    def invalidate_aegisub_cache(self):
        return self._request("POST", "/api/v1/preview/cache/invalidate-aegisub", json_body={})

    def prewarm_aegisub_preview(self):
        return self._request("POST", "/api/v1/preview/prewarm", json_body={})

    def invalidate_preview_base_cache(self):
        return self._request("POST", "/api/v1/preview/cache/invalidate-base", json_body={})

    def ensure_preview_base_ass(self):
        return self._request("POST", "/api/v1/preview/ensure-base", json_body={})

    def get_preview_info(self, source: str = "base", target_output_id: Any = None, payload: Any = None):
        return self._request(
            "POST",
            "/api/v1/preview/info",
            json_body={"source": source, "target_output_id": target_output_id, "payload": payload},
        )

    def get_preview_video_url(self, source: str = "base", target_output_id: Any = None, payload: Any = None):
        return self._request(
            "POST",
            "/api/v1/preview/video-url",
            json_body={"source": source, "target_output_id": target_output_id, "payload": payload},
        )

    def get_preview_audio_url(self, source: str = "base", target_output_id: Any = None, payload: Any = None):
        return self._request(
            "POST",
            "/api/v1/preview/audio-url",
            json_body={"source": source, "target_output_id": target_output_id, "payload": payload},
        )

    def get_preview_source_bundle(
        self,
        source: str = "base",
        target_output_id: Any = None,
        payload: Any = None,
        last_fonts_hash: Optional[str] = None,
    ):
        return self._request(
            "POST",
            "/api/v1/preview/source-bundle",
            json_body={
                "source": source,
                "target_output_id": target_output_id,
                "payload": payload,
                "last_fonts_hash": last_fonts_hash,
            },
        )

    def get_preview_fonts_map(self, source: str = "base"):
        return self._request("GET", "/api/v1/preview/fonts", params={"source": source})

    def get_initial_base_ass(self, source: str = "base", target_output_id: Any = None, payload: Any = None):
        return self._request(
            "POST",
            "/api/v1/preview/initial-ass",
            json_body={"source": source, "target_output_id": target_output_id, "payload": payload},
        )

    def generate_preview_ass(
        self,
        payload: Any,
        target_output_id: Any = None,
        out_filename: str = "preview_dummy.ass",
        preview_res_x: Optional[int] = None,
        preview_res_y: Optional[int] = None,
        source: str = "base",
        for_hardsub: bool = False,
    ):
        return self._request(
            "POST",
            "/api/v1/preview/generate-ass",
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
        return self._request("POST", "/api/v1/preview/cancel", json_body={})

    def render_preview_hardsub(
        self,
        payload: Any,
        save_path: Optional[str] = None,
        target_output_id: Any = None,
        out_filename: Optional[str] = None,
        source: str = "base",
    ):
        body: Dict[str, Any] = {
            "payload": payload,
            "target_output_id": target_output_id,
            "out_filename": out_filename,
            "source": source,
        }
        if save_path is not None:
            body["save_path"] = save_path
        return self._request("POST", "/api/v1/preview/hardsub", json_body=body)

    def run_ass_telemetry(
        self,
        payload: Any = None,
        target_output_id: Any = None,
        source: str = "base",
        force_regenerate: bool = False,
        clip_start_ms: Optional[int] = None,
        clip_end_ms: Optional[int] = None,
    ):
        return self._request(
            "POST",
            "/api/v1/telemetry/run",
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
        return self._request("GET", "/api/v1/telemetry/last")

    def cancel_ass_telemetry(self):
        return self._request("POST", "/api/v1/telemetry/cancel", json_body={})

    def clear_ass_telemetry(self):
        return self._request("DELETE", "/api/v1/telemetry/cache")
