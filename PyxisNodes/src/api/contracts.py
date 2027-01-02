"""Canonical local API, shell, event, dialog, and daemon contract catalog for Pyxis Effector."""

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Set, Tuple

from version import PYXIS_CLIENT_AUTH, PYXIS_VERSION


@dataclass(frozen=True)
class TransportPolicy:
    """Baseline transport and header authentication parameters for local Pyxis IPC."""

    bind_host: str = "127.0.0.1"
    daemon_port: int = 28723
    api_prefix: str = "/api/v1"
    auth_header: str = "X-Pyxis-Client-Auth"
    auth_query_param: str = "auth"
    loopback_only: bool = True
    client_auth_token: str = PYXIS_CLIENT_AUTH
    protocol_version: str = PYXIS_VERSION


@dataclass(frozen=True)
class RestEndpointContract:
    """Contract descriptor for a local REST v1 endpoint mapped to a service or shell handler."""

    method: str
    path: str
    service_handler: str
    facade_methods: Tuple[str, ...]
    api_client_methods: Tuple[str, ...]
    request_schema: str
    response_schema: str
    auth_required: bool = True
    loopback_only: bool = True
    requires_shell_dialog: bool = False
    dialog_operation: Optional[str] = None
    emitted_events: Tuple[str, ...] = ()


@dataclass(frozen=True)
class PushEventContract:
    """Contract descriptor for an asynchronous backend-to-frontend event channel."""

    channel_id: str
    event_name: str
    producer: str
    js_listener: str
    payload_schema: str
    auth_required: bool = True
    loopback_only: bool = True


@dataclass(frozen=True)
class DialogContract:
    """Contract descriptor for a native file picker delegated to IDialogProvider."""

    flow_name: str
    operation: str
    signature: str
    paired_rest_endpoint: str
    filters: str


@dataclass(frozen=True)
class ShellActionContract:
    """Contract descriptor for desktop window and operating-system shell operations."""

    action: str
    facade_methods: Tuple[str, ...]
    port_interface: str
    endpoint: str
    payload_schema: str


@dataclass(frozen=True)
class DaemonEndpointContract:
    """Contract descriptor for the loopback PyxisDaemonServer HTTP service (:28723)."""

    method: str
    path: str
    handler: str
    request_schema: str
    response_schema: str
    auth_required: bool = True
    loopback_only: bool = True
    supports_byte_ranges: bool = False


TRANSPORT_POLICY = TransportPolicy()


REST_ENDPOINTS: Tuple[RestEndpointContract, ...] = (
    # System, Diagnostics & Session Lifecycle
    RestEndpointContract(
        method="GET",
        path="/api/v1/system/version",
        service_handler="version.get_version_info",
        facade_methods=("get_version_info",),
        api_client_methods=("system.getVersionInfo",),
        request_schema="None",
        response_schema='{"version": str, "stage": str, "full_version": str, "client_auth": str, ...}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/system/cleanup-temp",
        service_handler="TempStorageService.cleanup_temp_files",
        facade_methods=("cleanup_temp_files", "clean_temp_cache"),
        api_client_methods=("system.cleanupTempFiles", "system.cleanTempCache"),
        request_schema='{"max_age_hours"?: int, "force_all"?: bool}',
        response_schema='{"cleaned_files": int, "freed_bytes": int, "error"?: str}',
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/diagnostics/logs",
        service_handler="LoggingService.get_console_logs",
        facade_methods=("get_console_logs",),
        api_client_methods=("diagnostics.getConsoleLogs",),
        request_schema="None",
        response_schema='{"success": bool, "logs": list[str], "error"?: str}',
    ),
    RestEndpointContract(
        method="DELETE",
        path="/api/v1/diagnostics/logs",
        service_handler="LoggingService.clear_console_logs",
        facade_methods=("clear_console_logs",),
        api_client_methods=("diagnostics.clearConsoleLogs",),
        request_schema="None",
        response_schema='{"success": bool, "error"?: str}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/diagnostics/client-log",
        service_handler="LoggingService.log_js_error / log_js_info",
        facade_methods=("log_js_error", "log_js_info"),
        api_client_methods=("diagnostics.logJsError", "diagnostics.logJsInfo"),
        request_schema='{"level": "error" | "info", "message": str}',
        response_schema='{"ok": true}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/diagnostics/player-event",
        service_handler="LoggingService.log_player_event",
        facade_methods=("log_player_event",),
        api_client_methods=("diagnostics.logPlayerEvent",),
        request_schema='{"message": str}',
        response_schema='{"ok": true}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/diagnostics/bug-report",
        service_handler="DiagnosticsService.send_bug_report",
        facade_methods=("send_bug_report",),
        api_client_methods=("diagnostics.sendBugReport",),
        request_schema='{"intent": str, "failure": str, "image_base64"?: str, "resolution"?: str, "devtools_logs"?: list, "include_diagnostics"?: bool}',
        response_schema='{"success": bool, "cooldown"?: bool, "error"?: str}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/shell/open-url",
        service_handler="IOsShell.open_external_url",
        facade_methods=("open_external_url",),
        api_client_methods=("shell.openExternalUrl",),
        request_schema='{"url": str}',
        response_schema='{"ok": bool}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/session/release-lock",
        service_handler="SessionService.release_lock",
        facade_methods=("release_lock",),
        api_client_methods=("session.releaseLock",),
        request_schema="None",
        response_schema='{"ok": true}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/session/complete",
        service_handler="SessionService.release_lock + IOsShell.hide_window",
        facade_methods=("complete_and_hide",),
        api_client_methods=("session.completeAndHide",),
        request_schema="None",
        response_schema='{"ok": bool}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/session/shutdown",
        service_handler="PyxisDaemonServer.shutdown",
        facade_methods=("shutdown_daemon",),
        api_client_methods=("session.shutdownDaemon",),
        request_schema="None",
        response_schema='{"status": "shutting_down"}',
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/session/graph",
        service_handler="SessionService.get_session_graph",
        facade_methods=("get_session_graph",),
        api_client_methods=("session.getGraph",),
        request_schema="None",
        response_schema="str (serialized graph JSON)",
    ),
    RestEndpointContract(
        method="PUT",
        path="/api/v1/session/graph",
        service_handler="SessionService.save_session",
        facade_methods=("save_session",),
        api_client_methods=("session.save",),
        request_schema="GraphPayload (dict | str)",
        response_schema='{"ok": bool}',
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/update/check",
        service_handler="Updater.check",
        facade_methods=("check_update",),
        api_client_methods=("update.check",),
        request_schema="None",
        response_schema='{"enabled": bool, "available": bool, "current": str, "latest": str | None, "notes_url": str | None, "last_result": dict | None, "error": str | None}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/update/download",
        service_handler="Updater.start_download",
        facade_methods=("download_update",),
        api_client_methods=("update.download",),
        request_schema="None",
        response_schema='{"phase": str, "progress": int, "error": str | None}',
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/update/status",
        service_handler="Updater.status",
        facade_methods=("get_update_status",),
        api_client_methods=("update.status",),
        request_schema="None",
        response_schema='{"phase": str, "progress": int, "error": str | None}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/update/install",
        service_handler="Updater.install",
        facade_methods=("install_update",),
        api_client_methods=("update.install",),
        request_schema="None",
        response_schema='{"ok": bool, "error": str | None}',
    ),
    # Configuration, Zoom, Background Media & Themes
    RestEndpointContract(
        method="GET",
        path="/api/v1/config",
        service_handler="ConfigService.get_user_config",
        facade_methods=("get_user_config",),
        api_client_methods=("config.getUserConfig",),
        request_schema="None",
        response_schema="UserConfig dict",
    ),
    RestEndpointContract(
        method="PATCH",
        path="/api/v1/config",
        service_handler="ConfigService.save_user_config",
        facade_methods=("save_user_config",),
        api_client_methods=("config.saveUserConfig",),
        request_schema="Partial UserConfig dict",
        response_schema='{"ok": bool}',
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/config/zoom",
        service_handler="ConfigService.get_ui_zoom",
        facade_methods=("get_ui_zoom",),
        api_client_methods=("config.getUiZoom",),
        request_schema="None",
        response_schema='{"ui_zoom": float}',
    ),
    RestEndpointContract(
        method="PUT",
        path="/api/v1/config/zoom",
        service_handler="ConfigService.set_ui_zoom",
        facade_methods=("set_ui_zoom",),
        api_client_methods=("config.setUiZoom",),
        request_schema='{"zoom": float}',
        response_schema='{"success": true, "ui_zoom": float}',
        emitted_events=("ui.zoom",),
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/config/zoom/step",
        service_handler="ConfigService.step_ui_zoom",
        facade_methods=("step_ui_zoom",),
        api_client_methods=("config.stepUiZoom",),
        request_schema='{"delta": int}',
        response_schema='{"success": true, "ui_zoom": float}',
        emitted_events=("ui.zoom",),
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/config/bg-media/image",
        service_handler="MediaBackgroundService.get_bg_image_data",
        facade_methods=("get_bg_image_data",),
        api_client_methods=("config.getBgImageData",),
        request_schema="None",
        response_schema="str (data URL)",
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/config/bg-media",
        service_handler="MediaBackgroundService.get_bg_media_data",
        facade_methods=("get_bg_media_data",),
        api_client_methods=("config.getBgMediaData",),
        request_schema="None",
        response_schema='{"has_bg": bool, "media_type": str, "video_url": str, "poster_url": str, "data_url": str, "is_default": bool}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/config/bg-media",
        service_handler="MediaBackgroundService.apply_bg_media_from_path",
        facade_methods=("select_bg_media", "select_bg_image"),
        api_client_methods=("config.selectBgMedia", "config.selectBgImage"),
        request_schema='{"file_path": str, "convert_video": bool}',
        response_schema='{"success": bool, "media_type": str, "video_url"?: str, "poster_url"?: str, "data_url"?: str, "cancelled"?: bool, "error"?: str}',
        requires_shell_dialog=True,
        dialog_operation="open_file",
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/themes",
        service_handler="ThemeService.get_custom_themes",
        facade_methods=("get_custom_themes",),
        api_client_methods=("themes.getCustom",),
        request_schema="None",
        response_schema="dict[theme_id, ThemePayload]",
    ),
    RestEndpointContract(
        method="PUT",
        path="/api/v1/themes",
        service_handler="ThemeService.save_custom_themes",
        facade_methods=("save_custom_themes",),
        api_client_methods=("themes.saveCustomAll",),
        request_schema="dict[theme_id, ThemePayload]",
        response_schema='{"ok": bool}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/themes",
        service_handler="ThemeService.save_custom_theme",
        facade_methods=("save_custom_theme",),
        api_client_methods=("themes.saveCustom",),
        request_schema="ThemePayload",
        response_schema='{"ok": bool}',
    ),
    RestEndpointContract(
        method="DELETE",
        path="/api/v1/themes/{theme_id}",
        service_handler="ThemeService.delete_custom_theme",
        facade_methods=("delete_custom_theme",),
        api_client_methods=("themes.deleteCustom",),
        request_schema="Path parameter theme_id",
        response_schema='{"ok": bool}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/themes/export",
        service_handler="ThemeService.export_theme_to_path",
        facade_methods=("export_theme_dialog",),
        api_client_methods=("themes.exportDialog",),
        request_schema='{"theme": ThemePayload, "save_path": str}',
        response_schema='{"success": bool, "path"?: str, "theme_name"?: str, "cancelled"?: bool, "error"?: str}',
        requires_shell_dialog=True,
        dialog_operation="save_file",
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/themes/import",
        service_handler="ThemeService.import_theme_from_path",
        facade_methods=("import_theme_dialog",),
        api_client_methods=("themes.importDialog",),
        request_schema='{"open_path": str}',
        response_schema='{"success": bool, "theme"?: ThemePayload, "cancelled"?: bool, "error"?: str}',
        requires_shell_dialog=True,
        dialog_operation="open_file",
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/code-templates",
        service_handler="CodeTemplateService.get_code_templates",
        facade_methods=("get_code_templates",),
        api_client_methods=("templates.getCodeTemplates",),
        request_schema="None",
        response_schema="dict[str, Any]",
    ),
    RestEndpointContract(
        method="PUT",
        path="/api/v1/code-templates",
        service_handler="CodeTemplateService.save_code_templates",
        facade_methods=("save_code_templates",),
        api_client_methods=("templates.saveCodeTemplates",),
        request_schema="dict[str, Any]",
        response_schema='{"ok": bool}',
    ),
    # Graph Templates & Built-in Documentation
    RestEndpointContract(
        method="GET",
        path="/api/v1/templates",
        service_handler="TemplateService.list_templates",
        facade_methods=("list_templates", "template_store"),
        api_client_methods=("templates.list",),
        request_schema="None",
        response_schema="list[TemplateMetadata]",
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/templates/{template_id}",
        service_handler="TemplateService.load_template",
        facade_methods=("load_template",),
        api_client_methods=("templates.load",),
        request_schema="Path parameter template_id",
        response_schema='{"metadata": dict, "graph": dict}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/templates",
        service_handler="TemplateService.save_template",
        facade_methods=("save_template",),
        api_client_methods=("templates.save",),
        request_schema='{"name": str, "comment": str, "payload": dict, "template_id"?: str}',
        response_schema="TemplateMetadata",
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/templates/export-file",
        service_handler="TemplateService.save_template_payload_to_path",
        facade_methods=("save_template_as",),
        api_client_methods=("templates.saveAs",),
        request_schema='{"payload": dict, "save_path": str}',
        response_schema="TemplateMetadata | null",
        requires_shell_dialog=True,
        dialog_operation="save_file",
    ),
    RestEndpointContract(
        method="DELETE",
        path="/api/v1/templates/{template_id}",
        service_handler="TemplateService.delete_template",
        facade_methods=("delete_template",),
        api_client_methods=("templates.delete",),
        request_schema="Path parameter template_id",
        response_schema='{"ok": bool}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/templates/{template_id}/favorite",
        service_handler="TemplateService.toggle_favorite",
        facade_methods=("toggle_favorite",),
        api_client_methods=("templates.toggleFavorite",),
        request_schema="Path parameter template_id",
        response_schema='{"is_favorite": bool}',
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/templates/{template_id}/export",
        service_handler="TemplateService.export_template_to_path",
        facade_methods=("export_template",),
        api_client_methods=("templates.export",),
        request_schema="Path parameter template_id + save_path",
        response_schema='{"ok": bool}',
        requires_shell_dialog=True,
        dialog_operation="save_file",
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/templates/import",
        service_handler="TemplateService.import_template_from_path",
        facade_methods=("import_template",),
        api_client_methods=("templates.import",),
        request_schema='{"load_path": str}',
        response_schema="TemplateMetadata | null",
        requires_shell_dialog=True,
        dialog_operation="open_file",
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/docs/toc",
        service_handler="DocsService.get_docs_toc",
        facade_methods=("get_docs_toc",),
        api_client_methods=("docs.getToc",),
        request_schema="Query ?lang=es|en",
        response_schema='{"success": bool, "toc": list[ChapterInfo], "error"?: str}',
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/docs/chapter/{filename}",
        service_handler="DocsService.get_doc_chapter",
        facade_methods=("get_doc_chapter",),
        api_client_methods=("docs.getChapter",),
        request_schema="Path filename + query ?lang=es|en",
        response_schema='{"success": bool, "filename"?: str, "content"?: str, "error"?: str}',
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/docs/node",
        service_handler="DocsService.get_node_doc",
        facade_methods=("get_node_doc",),
        api_client_methods=("docs.getNodeDoc",),
        request_schema="Query ?type=...&lang=es|en",
        response_schema='{"success": bool, "found": bool, "node_type"?: str, "chapter_file"?: str, "anchor"?: str, "content"?: str}',
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/docs/image/{name}",
        service_handler="DocsService.get_doc_image",
        facade_methods=("get_doc_image",),
        api_client_methods=("docs.getImage",),
        request_schema="Path parameter name",
        response_schema='{"success": bool, "data_url"?: str, "error"?: str}',
    ),
    # Graph Validation, Execution & Asset Preview
    RestEndpointContract(
        method="GET",
        path="/api/v1/nodes/manifest",
        service_handler="GraphService.get_manifest",
        facade_methods=("get_manifest",),
        api_client_methods=("graph.getManifest",),
        request_schema="None",
        response_schema="str (JSON node manifest)",
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/graph/validate",
        service_handler="GraphService.validate_graph",
        facade_methods=("validate_graph",),
        api_client_methods=("graph.validate",),
        request_schema="GraphPayload (dict | str)",
        response_schema='{"success": bool, "issues": list[dict], "has_critical": bool, "has_warning": bool, "total_issues": int, "error"?: str}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/graph/validate-script",
        service_handler="ScriptValidationService.validate_script_syntax",
        facade_methods=("validate_script_syntax",),
        api_client_methods=("graph.validateScriptSyntax",),
        request_schema='{"script": str, "language"?: "Python" | "Lua"}',
        response_schema='{"valid": bool, "line"?: int, "error": str | null}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/graph/estimate",
        service_handler="GraphService.estimate_workload",
        facade_methods=("estimate_workload_api",),
        api_client_methods=("graph.estimateWorkload",),
        request_schema="GraphPayload (dict | str)",
        response_schema='{"estimated_lines": int, "input_lines": int, "base_units": int, "output_nodes_count": int, "complexity": str, "is_heavy": bool}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/graph/process",
        service_handler="GraphService.process_graph",
        facade_methods=("process_graph",),
        api_client_methods=("graph.process",),
        request_schema="GraphPayload (dict | str)",
        response_schema='{"success": bool, "cancelled"?: bool, "lines_generated": int, "error"?: str}',
        emitted_events=("generation.progress",),
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/graph/cancel",
        service_handler="GraphService.cancel_generation",
        facade_methods=("cancel_generation",),
        api_client_methods=("graph.cancelGeneration",),
        request_schema="None",
        response_schema='{"success": true, "cancelled": true}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/assets/select-image",
        service_handler="IDialogProvider.open_file + AssetPreviewService.get_image_file_data_url",
        facade_methods=("select_image_dialog",),
        api_client_methods=("assets.selectImageDialog",),
        request_schema="None",
        response_schema='{"success": bool, "path"?: str, "data_url"?: str, "cancelled"?: bool}',
        requires_shell_dialog=True,
        dialog_operation="open_file",
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/assets/image-data",
        service_handler="AssetPreviewService.get_image_file_data_url",
        facade_methods=("get_image_file_data_url",),
        api_client_methods=("assets.getImageFileDataUrl",),
        request_schema="Query ?path=<file_path>",
        response_schema="str (base64 data URL)",
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/geometry/trace-image",
        service_handler="AssetPreviewService.trace_image_api",
        facade_methods=("trace_image_api",),
        api_client_methods=("assets.traceImage",),
        request_schema="dict (IMG to Shape properties)",
        response_schema='{"shape": str, "width"?: int, "height"?: int, "points"?: int, "error"?: str}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/geometry/sample-pixels",
        service_handler="AssetPreviewService.sample_pixels_api",
        facade_methods=("sample_pixels_api",),
        api_client_methods=("assets.samplePixels",),
        request_schema="dict (IMG to pixels properties)",
        response_schema='{"pixels_points": list, "total_pixels": int, "total_frames": int, "frame_index": int, "error"?: str}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/animation/preview",
        service_handler="AssetPreviewService.preview_animation_api",
        facade_methods=("preview_animation_api",),
        api_client_methods=("assets.previewAnimation",),
        request_schema="dict (Animation node properties)",
        response_schema='{"frames": list[str], "total_frames": int, "error"?: str}',
    ),
    # Media Tools, Preview Pipeline & Telemetry
    RestEndpointContract(
        method="GET",
        path="/api/v1/tools/ffmpeg/status",
        service_handler="MediaToolsService.check_ffmpeg_status",
        facade_methods=("check_ffmpeg_status",),
        api_client_methods=("assets.checkFfmpegStatus",),
        request_schema="None",
        response_schema='{"available": bool, ...}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/tools/ffmpeg/download",
        service_handler="MediaToolsService.start_ffmpeg_download",
        facade_methods=("start_ffmpeg_download",),
        api_client_methods=("assets.startFfmpegDownload",),
        request_schema="None",
        response_schema='{"success": bool, "error"?: str}',
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/tools/ffmpeg/progress",
        service_handler="MediaToolsService.get_ffmpeg_download_progress",
        facade_methods=("get_ffmpeg_download_progress",),
        api_client_methods=("assets.getFfmpegDownloadProgress",),
        request_schema="None",
        response_schema='{"status": str, "progress": float, "error"?: str}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/preview/cache/invalidate-aegisub",
        service_handler="MediaPipelineService.invalidate_aegisub_cache",
        facade_methods=("invalidate_aegisub_cache",),
        api_client_methods=("preview.invalidateAegisubCache",),
        request_schema="{}",
        response_schema='{"invalidated": true}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/preview/prewarm",
        service_handler="MediaPipelineService.prewarm_aegisub_preview",
        facade_methods=("prewarm_aegisub_preview",),
        api_client_methods=("preview.prewarmAegisub",),
        request_schema="{}",
        response_schema='{"started": bool}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/preview/cache/invalidate-base",
        service_handler="PreviewAssService.invalidate_preview_base_cache",
        facade_methods=("invalidate_preview_base_cache",),
        api_client_methods=("preview.invalidateBaseCache",),
        request_schema="{}",
        response_schema='{"invalidated": true}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/preview/ensure-base",
        service_handler="PreviewAssService.ensure_preview_base_ass",
        facade_methods=("ensure_preview_base_ass",),
        api_client_methods=(),
        request_schema="{}",
        response_schema="str | None (path to preview_base.ass)",
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/preview/info",
        service_handler="MediaPipelineService.get_preview_info",
        facade_methods=("get_preview_info",),
        api_client_methods=("preview.getInfo",),
        request_schema='{"source"?: str, "target_output_id"?: Any, "payload"?: dict}',
        response_schema="PreviewInfo dict",
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/preview/video-url",
        service_handler="MediaPipelineService.get_preview_video_data_url",
        facade_methods=("get_preview_video_data_url",),
        api_client_methods=("preview.getVideoDataUrl",),
        request_schema='{"source"?: str, "target_output_id"?: Any, "payload"?: dict}',
        response_schema="str (daemon /media_file URL)",
        emitted_events=("preview.loading", "preview.progress"),
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/preview/audio-url",
        service_handler="MediaPipelineService.get_preview_audio_data_url",
        facade_methods=("get_preview_audio_data_url",),
        api_client_methods=("preview.getAudioDataUrl",),
        request_schema='{"source"?: str, "target_output_id"?: Any, "payload"?: dict}',
        response_schema="str (daemon /media_file URL or empty)",
        emitted_events=("preview.loading", "preview.progress"),
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/preview/source-bundle",
        service_handler="MediaPipelineService.get_preview_source_bundle",
        facade_methods=("get_preview_source_bundle",),
        api_client_methods=("preview.getSourceBundle",),
        request_schema='{"source"?: str, "target_output_id"?: Any, "payload"?: dict, "last_fonts_hash"?: str | null}',
        response_schema='{"info": dict | null, "video_url": str, "audio_url": str, "fonts_map": dict | null, "fonts_hash": str | null, "base_ass": str, "cancelled": bool}',
        emitted_events=("preview.loading", "preview.progress"),
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/preview/fonts",
        service_handler="FontPreviewService.get_preview_fonts_map",
        facade_methods=("get_preview_fonts_map",),
        api_client_methods=("preview.getFontsMap",),
        request_schema="Query ?source=base|aegisub",
        response_schema='dict[font_name, {"http_url": str, "path": str, "mime": str}]',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/preview/initial-ass",
        service_handler="PreviewAssService.get_initial_base_ass",
        facade_methods=("get_initial_base_ass",),
        api_client_methods=("preview.getInitialBaseAss",),
        request_schema='{"source"?: str, "target_output_id"?: Any, "payload"?: dict}',
        response_schema="str (ASS script content)",
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/preview/generate-ass",
        service_handler="PreviewAssService.generate_preview_ass",
        facade_methods=("generate_preview_ass",),
        api_client_methods=("preview.generateAss",),
        request_schema='{"payload": dict, "target_output_id"?: Any, "out_filename"?: str, "preview_res_x"?: int, "preview_res_y"?: int, "source"?: str, "for_hardsub"?: bool}',
        response_schema='{"success": bool, "content"?: str, "clip_start_sec"?: float, "clip_end_sec"?: float, "cancelled"?: bool, "error"?: str}',
        emitted_events=("preview.progress",),
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/preview/cancel",
        service_handler="PreviewAssService.cancel_preview_ass",
        facade_methods=("cancel_preview_ass",),
        api_client_methods=("preview.cancelAss",),
        request_schema="{}",
        response_schema='{"success": true, "cancelled": true}',
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/preview/hardsub",
        service_handler="PreviewAssService.render_preview_hardsub_to_path",
        facade_methods=("render_preview_hardsub",),
        api_client_methods=("preview.renderHardsub",),
        request_schema='{"payload": dict, "save_path": str, "target_output_id"?: Any, "out_filename"?: str, "source"?: str}',
        response_schema='{"success": bool, "saved_path"?: str, "data_url"?: str, "cancelled"?: bool, "error"?: str}',
        requires_shell_dialog=True,
        dialog_operation="save_file",
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/telemetry/run",
        service_handler="TelemetryService.run_ass_telemetry",
        facade_methods=("run_ass_telemetry",),
        api_client_methods=("telemetry.run",),
        request_schema='{"payload"?: dict, "target_output_id"?: Any, "source"?: str, "force_regenerate"?: bool, "clip_start_ms"?: int, "clip_end_ms"?: int}',
        response_schema="TelemetrySummary dict",
    ),
    RestEndpointContract(
        method="GET",
        path="/api/v1/telemetry/last",
        service_handler="TelemetryService.get_last_telemetry",
        facade_methods=("get_last_telemetry",),
        api_client_methods=("telemetry.getLast",),
        request_schema="None",
        response_schema="TelemetrySummary dict",
    ),
    RestEndpointContract(
        method="POST",
        path="/api/v1/telemetry/cancel",
        service_handler="TelemetryService.cancel_ass_telemetry",
        facade_methods=("cancel_ass_telemetry",),
        api_client_methods=("telemetry.cancel",),
        request_schema="{}",
        response_schema='{"success": bool, "error"?: str}',
    ),
    RestEndpointContract(
        method="DELETE",
        path="/api/v1/telemetry/cache",
        service_handler="TelemetryService.clear_ass_telemetry",
        facade_methods=("clear_ass_telemetry",),
        api_client_methods=("telemetry.clear",),
        request_schema="None",
        response_schema='{"success": bool, "error"?: str}',
    ),
)


PUSH_EVENT_CONTRACTS: Tuple[PushEventContract, ...] = (
    PushEventContract(
        channel_id="push.ui.zoom",
        event_name="ui.zoom",
        producer="ConfigService.set_ui_zoom / ConfigService.step_ui_zoom / Win32ZoomGuard",
        js_listener="window.__pyxis_apply_ui_zoom(zoom)",
        payload_schema='{"zoom": float}',
    ),
    PushEventContract(
        channel_id="push.generation.progress",
        event_name="generation.progress",
        producer="GraphService.process_graph",
        js_listener="window.__pyxis_on_progress(data)",
        payload_schema='int | {"percent": int, "phase"?: str}',
    ),
    PushEventContract(
        channel_id="push.preview.loading",
        event_name="preview.loading",
        producer="MediaPipelineService.report_audio_conversion_loading",
        js_listener="window.__pyxis_set_preview_loading(isLoading, msgKey)",
        payload_schema='{"is_loading": bool, "message_key": str}',
    ),
    PushEventContract(
        channel_id="push.preview.progress.audio",
        event_name="preview.progress",
        producer="MediaPipelineService.report_audio_conversion_progress",
        js_listener="window.__pyxis_on_preview_progress(data)",
        payload_schema='{"percent": int, "speed"?: str}',
    ),
    PushEventContract(
        channel_id="push.preview.progress.ass",
        event_name="preview.progress",
        producer="PreviewAssService.generate_preview_ass",
        js_listener="window.__pyxis_on_preview_progress(data)",
        payload_schema='int | {"percent": int, "phase"?: str}',
    ),
    PushEventContract(
        channel_id="push.session.suspended",
        event_name="session.suspended",
        producer="WindowManager.build_window_handlers (closing in daemon_mode)",
        js_listener="window.PyxisNodePlayerManager.suspendForDaemon()",
        payload_schema="null",
    ),
    PushEventContract(
        channel_id="push.session.reopened",
        event_name="session.reopened",
        producer="PyxisDaemonServer.reopen_session",
        js_listener="window.PyxisNodePlayerManager.resumeFromDaemon() + window.__pyxis_reload_subtitles()",
        payload_schema="null",
    ),
)


DIALOG_CONTRACTS: Tuple[DialogContract, ...] = (
    DialogContract(
        flow_name="export_theme_dialog",
        operation="save_file",
        signature="save_file(title, default_filename, file_types, initial_dir)",
        paired_rest_endpoint="POST /api/v1/themes/export",
        filters="Pyxis Theme JSON (*.json)",
    ),
    DialogContract(
        flow_name="import_theme_dialog",
        operation="open_file",
        signature="open_file(title, file_types, initial_dir)",
        paired_rest_endpoint="POST /api/v1/themes/import",
        filters="Pyxis Theme JSON (*.json)",
    ),
    DialogContract(
        flow_name="select_bg_media",
        operation="open_file",
        signature="open_file(title, file_types, initial_dir)",
        paired_rest_endpoint="POST /api/v1/config/bg-media",
        filters="Images & Videos (*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.gif;*.mp4;*.mkv;*.mov;*.webm;*.avi)",
    ),
    DialogContract(
        flow_name="select_bg_image",
        operation="open_file",
        signature="open_file(title, file_types, initial_dir)",
        paired_rest_endpoint="POST /api/v1/config/bg-media",
        filters="Background media delegate to select_bg_media(convert_video=True)",
    ),
    DialogContract(
        flow_name="select_image_dialog",
        operation="open_file",
        signature="open_file(title, file_types, initial_dir)",
        paired_rest_endpoint="POST /api/v1/assets/select-image",
        filters="Image Files (*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.tga;*.gif)",
    ),
    DialogContract(
        flow_name="save_template_as",
        operation="save_file",
        signature="save_file(title, default_filename, file_types, initial_dir)",
        paired_rest_endpoint="POST /api/v1/templates/export-file",
        filters="Pyxis Template (*.pyxis;*.json)",
    ),
    DialogContract(
        flow_name="export_template",
        operation="save_file",
        signature="save_file(title, default_filename, file_types, initial_dir)",
        paired_rest_endpoint="GET /api/v1/templates/{template_id}/export",
        filters="Pyxis Template (*.pyxis;*.json)",
    ),
    DialogContract(
        flow_name="import_template",
        operation="open_file",
        signature="open_file(title, file_types, initial_dir)",
        paired_rest_endpoint="POST /api/v1/templates/import",
        filters="Pyxis Template (*.pyxis;*.json)",
    ),
    DialogContract(
        flow_name="_select_save_video_path",
        operation="save_file",
        signature="save_file(title, default_filename, file_types, initial_dir)",
        paired_rest_endpoint="POST /api/v1/preview/hardsub",
        filters="MP4 Video (*.mp4)",
    ),
)


SHELL_ACTION_CONTRACTS: Tuple[ShellActionContract, ...] = (
    ShellActionContract(
        action="open_external_url",
        facade_methods=("open_external_url",),
        port_interface="IOsShell.open_external_url(url)",
        endpoint="POST /api/v1/shell/open-url",
        payload_schema='{"url": str} -> {"ok": bool}',
    ),
    ShellActionContract(
        action="hide_window",
        facade_methods=("complete_and_hide",),
        port_interface="IOsShell.hide_window()",
        endpoint="Internal shell action (daemon_mode)",
        payload_schema="None -> None",
    ),
    ShellActionContract(
        action="close_window",
        facade_methods=(),
        port_interface="IOsShell.close_window()",
        endpoint="Internal shell action",
        payload_schema="None -> None",
    ),
    ShellActionContract(
        action="attach_webview2_zoom_guard",
        facade_methods=("attach_webview2_zoom_guard",),
        port_interface="Win32ZoomGuard.attach(window)",
        endpoint="Internal shell action (win32)",
        payload_schema="WindowHandle -> None",
    ),
    ShellActionContract(
        action="apply_ui_zoom",
        facade_methods=("apply_ui_zoom",),
        port_interface="Win32ZoomGuard.apply(window, notify_bounds) + IEventSink",
        endpoint="Internal shell action + ui.zoom event",
        payload_schema='{"zoom"?: float, "notify_bounds"?: bool} -> float',
    ),
)


DAEMON_ENDPOINTS: Tuple[DaemonEndpointContract, ...] = (
    DaemonEndpointContract(
        method="GET",
        path="/status",
        handler="PyxisDaemonHandler.do_GET",
        request_schema="Header X-Pyxis-Client-Auth or ?auth=<token>",
        response_schema='{"status": "ok", "version": str, "pid": int, "daemon_mode": bool}',
        auth_required=True,
        loopback_only=True,
        supports_byte_ranges=False,
    ),
    DaemonEndpointContract(
        method="GET",
        path="/media_file",
        handler="PyxisDaemonHandler.do_GET",
        request_schema="Query ?path=<file_path>&auth=<token> (+ optional Range header)",
        response_schema="Binary video/audio/font stream (HTTP 200 or 206 Partial Content, 64 KB buffer)",
        auth_required=True,
        loopback_only=True,
        supports_byte_ranges=True,
    ),
    DaemonEndpointContract(
        method="GET",
        path="/bg_media/{filename}",
        handler="PyxisDaemonHandler.do_GET",
        request_schema="Path <filename> inside user bg_media dir + X-Pyxis-Client-Auth or ?auth=<token>",
        response_schema="Binary image/video stream (HTTP 200 or 206 Partial Content)",
        auth_required=True,
        loopback_only=True,
        supports_byte_ranges=True,
    ),
    DaemonEndpointContract(
        method="POST",
        path="/reopen",
        handler="PyxisDaemonHandler.do_POST -> PyxisDaemonServer.reopen_session",
        request_schema='Header X-Pyxis-Client-Auth + {"temp_ass": str, "result_file": str, "lock_file": str, "session_file": str, "aegisub_version": str, "aegisub_pid": int}',
        response_schema='{"status": "reopened" | "error"} (emits session.reopened via IEventSink)',
        auth_required=True,
        loopback_only=True,
        supports_byte_ranges=False,
    ),
    DaemonEndpointContract(
        method="POST",
        path="/shutdown",
        handler="PyxisDaemonHandler.do_POST -> PyxisDaemonServer.shutdown",
        request_schema="Header X-Pyxis-Client-Auth or ?auth=<token>",
        response_schema='{"status": "shutting_down"}',
        auth_required=True,
        loopback_only=True,
        supports_byte_ranges=False,
    ),
)


def all_documented_facade_methods() -> Set[str]:
    """Return every PyxisAPI public method covered across REST, Shell, and Dialog contracts."""
    covered: Set[str] = set()
    for endpoint in REST_ENDPOINTS:
        covered.update(endpoint.facade_methods)
    for action in SHELL_ACTION_CONTRACTS:
        covered.update(action.facade_methods)
    for dialog in DIALOG_CONTRACTS:
        if not dialog.flow_name.startswith("_"):
            covered.add(dialog.flow_name)
    return covered


def all_documented_api_client_methods() -> Set[str]:
    """Return every dotted PyxisApiClient method covered in REST_ENDPOINTS."""
    covered: Set[str] = set()
    for endpoint in REST_ENDPOINTS:
        covered.update(endpoint.api_client_methods)
    return covered


def find_contracts_for_facade_method(method_name: str) -> List[RestEndpointContract]:
    """Return all REST contracts matching the given PyxisAPI facade method name."""
    return [c for c in REST_ENDPOINTS if method_name in c.facade_methods]


def validate_contract_coverage(
    facade_methods: Iterable[str],
    api_client_methods: Optional[Iterable[str]] = None,
) -> Dict[str, List[str]]:
    """Compute missing PyxisAPI or PyxisApiClient coverage against the canonical contract catalog."""
    covered_facade = all_documented_facade_methods()
    missing_facade = sorted(m for m in facade_methods if m not in covered_facade)

    missing_client: List[str] = []
    if api_client_methods is not None:
        covered_client = all_documented_api_client_methods()
        missing_client = sorted(m for m in api_client_methods if m not in covered_client)

    return {
        "missing_facade_methods": missing_facade,
        "missing_api_client_methods": missing_client,
    }
