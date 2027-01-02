"""PyxisAPI Python-JS bridge facade delegating domain logic to pure services and UI actions to shell ports."""

import json
import os
import threading
import time
from typing import Any, Optional

from infrastructure.paths import PYXIS_ROOT_DIR, TEMPLATES_DIR, get_user_data_dir
from infrastructure.updater import Updater
from services.asset_preview_service import AssetPreviewService
from services.code_template_service import CodeTemplateService
from services.config_service import (
    ConfigService,
    _UI_ZOOM_DEFAULT,
    _compute_next_ui_zoom,
    _normalize_ui_zoom,
    _to_int_or_default,
)
from services.diagnostics_service import DiagnosticsService
from services.docs_service import DocsService
from services.font_preview_service import FontPreviewService
from services.graph_service import GraphService
from services.interfaces import IDialogProvider, IEventSink, IOsShell
from services.logging_service import LoggingService
from services.media_background_service import MediaBackgroundService
from services.media_pipeline_service import (
    MediaPipelineService,
    _BROWSER_AUDIO_CODECS as _SVC_BROWSER_AUDIO_CODECS,
)
from services.media_tools_service import MediaToolsService
from services.preview_ass_service import PreviewAssService
from services.script_validation_service import ScriptValidationService
from services.session_service import SessionService
from services.telemetry_service import TelemetryService
from services.temp_storage_service import TempStorageService
from services.template_service import TemplateService
from services.theme_service import ThemeService
from shell.dialog_provider import CompositeDialogProvider, PyWebViewDialogProvider
from shell.event_sink import PyWebViewEventSink
from shell.os_shell import DesktopOsShell
from shell.win32_hooks import Win32ZoomGuard

try:
    from version import (
        PYXIS_APP_ID,
        PYXIS_CLIENT_AUTH,
        PYXIS_FULL_VERSION,
        PYXIS_STAGE,
        PYXIS_VERSION as PYXIS_ENGINE_VERSION,
        PYXIS_VERSION_STRING,
    )
except ImportError:
    PYXIS_ENGINE_VERSION = "1.1.4"
    PYXIS_APP_ID = "Mandholine.Pyxis.NodeEngine.1.1.4"
    PYXIS_CLIENT_AUTH = "pyxis-beta-1.1.4-client"
    PYXIS_STAGE = "Beta"
    PYXIS_FULL_VERSION = "Beta v1.1.4"
    PYXIS_VERSION_STRING = "v1.1.4"


class PyxisAPI:
    """Primary JavaScript-Python bridge facade exposing all 78 frontend methods cleanly."""

    _CACHED_H264_ENCODER = None
    _BROWSER_AUDIO_CODECS = _SVC_BROWSER_AUDIO_CODECS

    def __init__(
        self,
        temp_ass: str,
        result_file: str,
        session_file: str,
        aegisub_version: str = "unknown",
        lock_file: Optional[str] = None,
        dialog_provider: Optional[IDialogProvider] = None,
        os_shell: Optional[IOsShell] = None,
        event_sink: Optional[IEventSink] = None,
    ) -> None:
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
        self._logging_service = LoggingService()
        self._media_bg_service = None
        self._config_service = None
        self._theme_service = None
        self._code_template_service = None
        self._template_service = None
        self._docs_service = None
        self._diagnostics_service = None
        self._media_tools_service = None
        self._temp_storage_service = None
        self._session_service = None
        self._graph_service = None
        self._asset_preview_service = None
        self._script_validation_service = None
        self._font_preview_service = None
        self._media_pipeline_service = None
        self._preview_ass_service = None
        self._telemetry_service = None
        self._updater = None

        self._dialog_provider: Optional[IDialogProvider] = dialog_provider
        self._webview_dialog_provider: Optional[PyWebViewDialogProvider] = None
        self._os_shell: Optional[IOsShell] = os_shell
        self._event_sink: Optional[IEventSink] = event_sink
        self._zoom_guard: Optional[Win32ZoomGuard] = None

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
        self._zoom_lock = threading.Lock()
        self._window = None
        self._suppress_zoom_events = False
        self._zoom_guard_attached = False
        self._ui_zoom = _normalize_ui_zoom(self.get_user_config().get("ui_zoom", _UI_ZOOM_DEFAULT))

        try:
            threading.Thread(target=self.cleanup_temp_files, kwargs={"max_age_hours": 72}, daemon=True).start()
            threading.Thread(target=self._purge_corrupted_bg_media, daemon=True).start()
        except Exception as e:
            print(f"[Pyxis] Error starting background maintenance threads: {e}", flush=True)

    # ------------------------------------------------------------------
    # Shell port getters (compatible with PyxisAPI.__new__(PyxisAPI))
    # ------------------------------------------------------------------

    def _active_window_provider(self) -> Any:
        win = getattr(self, "_window", None)
        if win is not None:
            return win
        try:
            import webview

            if getattr(webview, "windows", None):
                return webview.windows[0]
        except Exception:
            pass
        return None

    def _get_event_sink(self) -> IEventSink:
        sink = getattr(self, "_event_sink", None)
        if sink is None:
            sink = PyWebViewEventSink(
                window_provider=self._active_window_provider,
                on_audio_loading_provider=lambda: getattr(self, "_on_audio_loading_callback", None),
                on_audio_progress_provider=lambda: getattr(self, "_on_audio_progress_callback", None),
            )
            self._event_sink = sink
        return sink

    def _get_dialog_provider(self, allow_tk_fallback: bool = True) -> IDialogProvider:
        injected = getattr(self, "_dialog_provider", None)
        if injected is not None:
            return injected
        if allow_tk_fallback:
            provider = CompositeDialogProvider(
                primary=PyWebViewDialogProvider(window_provider=self._active_window_provider)
            )
            self._dialog_provider = provider
            return provider
        pv = getattr(self, "_webview_dialog_provider", None)
        if pv is None:
            pv = PyWebViewDialogProvider(window_provider=self._active_window_provider)
            self._webview_dialog_provider = pv
        return pv

    def _get_os_shell(self) -> IOsShell:
        shell = getattr(self, "_os_shell", None)
        if shell is None:
            shell = DesktopOsShell(window_provider=self._active_window_provider)
            self._os_shell = shell
        return shell

    def _get_zoom_guard(self) -> Win32ZoomGuard:
        guard = getattr(self, "_zoom_guard", None)
        if guard is None:
            guard = Win32ZoomGuard(zoom_provider=lambda: float(getattr(self, "_ui_zoom", _UI_ZOOM_DEFAULT)))
            self._zoom_guard = guard
        guard.suppress_zoom_events = bool(getattr(self, "_suppress_zoom_events", False))
        guard.zoom_guard_attached = bool(getattr(self, "_zoom_guard_attached", False))
        return guard

    # ------------------------------------------------------------------
    # Lazy service getters & synchronization
    # ------------------------------------------------------------------

    def _get_session_service(self):
        """Returns or lazily creates the SessionService synchronised with facade paths."""
        svc = getattr(self, "_session_service", None)
        if svc is None:
            svc = SessionService(
                temp_ass=getattr(self, "temp_ass", None),
                result_file=getattr(self, "result_file", None),
                session_file=getattr(self, "session_file", None),
                aegisub_version=getattr(self, "aegisub_version", "unknown"),
                lock_file=getattr(self, "lock_file", None),
                normalize_graph_fn=GraphService._normalize_graph,
            )
            self._session_service = svc
        else:
            svc.temp_ass = getattr(self, "temp_ass", svc.temp_ass)
            svc.result_file = getattr(self, "result_file", svc.result_file)
            svc.session_file = getattr(self, "session_file", svc.session_file)
            svc.aegisub_version = getattr(self, "aegisub_version", svc.aegisub_version)
            svc.lock_file = getattr(self, "lock_file", svc.lock_file)
            if getattr(self, "_initial_lock_file", None):
                svc._initial_lock_file = self._initial_lock_file
        return svc

    def _get_graph_service(self):
        """Returns or lazily creates the GraphService wired to IEventSink."""
        svc = getattr(self, "_graph_service", None)
        if svc is None:
            svc = GraphService(event_sink=self._get_event_sink())
            self._graph_service = svc
        return svc

    def _get_font_preview_service(self):
        """Returns or lazily creates FontPreviewService bound to facade providers."""
        svc = getattr(self, "_font_preview_service", None)
        if svc is None:
            svc = FontPreviewService(
                user_data_dir_provider=get_user_data_dir,
                media_url_builder=self._build_media_file_url,
                preview_info_provider=lambda source="base": self.get_preview_info(source=source),
                aegisub_hash_provider=lambda: (
                    getattr(self, "_aegisub_temp_hash", None)
                    or (
                        self._media_pipeline_service._aegisub_temp_hash
                        if getattr(self, "_media_pipeline_service", None) is not None
                        else None
                    )
                ),
                preview_base_hash_provider=lambda: getattr(self, "_preview_base_hash", None),
            )
            self._font_preview_service = svc
        return svc

    def _sync_aegisub_cache_attrs(self, svc):
        """Synchronizes Aegisub cache attributes on PyxisAPI from MediaPipelineService."""
        self._cached_aegisub_info = svc._cached_aegisub_info
        self._cached_aegisub_parsed = svc._cached_aegisub_parsed
        self._aegisub_temp_hash = svc._aegisub_temp_hash
        self._aegisub_temp_stat = svc._aegisub_temp_stat
        self._aegisub_temp_mtime = svc._aegisub_temp_mtime
        self._aegisub_temp_path = svc._aegisub_temp_path
        self._aegisub_target_output_id = svc._aegisub_target_output_id
        self._aegisub_prewarm_key = svc._aegisub_prewarm_key
        self._aegisub_scope_sig = svc._aegisub_scope_sig
        self._aegisub_media_sig = svc._aegisub_media_sig

    def _get_media_pipeline_service(self):
        """Returns or lazily creates MediaPipelineService."""
        svc = getattr(self, "_media_pipeline_service", None)
        if svc is None:
            api_self = self

            def _clear_preview_ass_cache():
                api_self._last_preview_ass_content = None
                api_self._last_preview_ass_info = None
                psvc = getattr(api_self, "_preview_ass_service", None)
                if psvc is not None:
                    psvc._last_preview_ass_content = None
                    psvc._last_preview_ass_info = None

            svc = MediaPipelineService(
                event_sink=self._get_event_sink(),
                user_data_dir_provider=get_user_data_dir,
                audios_dir_provider=lambda: api_self._get_audios_dir(),
                daemon_port_provider=lambda: api_self._get_daemon_port(),
                temp_ass_provider=lambda: getattr(api_self, "temp_ass", None),
                font_preview_service=api_self._get_font_preview_service(),
                scope_signature_fn=lambda payload, target_output_id: api_self._compute_output_scope_signature(
                    payload=payload, target_output_id=target_output_id
                ),
                dialogue_range_fn=lambda dialogues, payload, target_output_id: api_self._calculate_effective_dialogue_range(
                    dialogues, payload=payload, target_output_id=target_output_id
                ),
                preview_base_loader_fn=lambda: api_self._load_and_cache_preview_base(),
                resolve_initial_ass_fn=lambda info, source: api_self._resolve_initial_ass_from_info(info, source=source),
                cancel_check=lambda: bool(getattr(api_self, "_preview_cancelled", False)),
                on_aegisub_cache_cleared=_clear_preview_ass_cache,
            )
            self._media_pipeline_service = svc
        return svc

    def _sync_preview_ass_cache_attrs(self, svc):
        """Synchronizes PreviewAssService cache attributes onto PyxisAPI."""
        self._cached_preview_base_info = svc._cached_preview_base_info
        self._preview_base_hash = svc._preview_base_hash
        self._preview_base_stat = svc._preview_base_stat
        self._last_preview_ass_content = svc._last_preview_ass_content
        self._last_preview_ass_info = svc._last_preview_ass_info
        self._active_preview_engine = svc._active_preview_engine

    def _get_preview_ass_service(self):
        """Returns or lazily creates PreviewAssService wired to media and session providers."""
        svc = getattr(self, "_preview_ass_service", None)
        if svc is None:
            api_self = self
            svc = PreviewAssService(
                event_sink=self._get_event_sink(),
                user_data_dir_provider=get_user_data_dir,
                preview_info_provider=lambda source="base", target_output_id=None, payload=None: api_self.get_preview_info(
                    source=source, target_output_id=target_output_id, payload=payload
                ),
                probe_metadata_fn=lambda **kw: api_self._probe_media_metadata(**kw),
                ffmpeg_finder=lambda: api_self._find_ffmpeg(),
                h264_encoder_detector=lambda exe=None: api_self._detect_best_h264_encoder(exe),
                session_graph_provider=lambda: api_self.get_session_graph(),
                normalize_graph_fn=self._normalize_graph,
                clean_media_path_fn=lambda raw_path, base_ass_path=None, script_file=None: api_self._clean_and_resolve_media_path(
                    raw_path, base_ass_path=base_ass_path, script_file=script_file
                ),
                aegisub_parsed_provider=lambda: getattr(api_self, "_cached_aegisub_parsed", None),
                media_cancel_fn=lambda: (
                    api_self._media_pipeline_service.cancel_active_media()
                    if getattr(api_self, "_media_pipeline_service", None) is not None
                    else api_self._report_audio_conversion_loading(False)
                ),
                on_base_cache_cleared=lambda: api_self._get_font_preview_service().invalidate_cache("base"),
                logger_fn=lambda msg: api_self.log_player_event(msg),
            )
            self._preview_ass_service = svc
        return svc

    def _get_telemetry_service(self):
        """Returns or lazily creates TelemetryService bound to PreviewAssService."""
        svc = getattr(self, "_telemetry_service", None)
        if svc is None:
            api_self = self
            svc = TelemetryService(
                preview_ass_service=api_self._get_preview_ass_service(),
                preview_info_provider=lambda source="base", target_output_id=None, payload=None: api_self.get_preview_info(
                    source=source, target_output_id=target_output_id, payload=payload
                ),
                normalize_graph_fn=self._normalize_graph,
                logger_fn=lambda msg: api_self.log_player_event(msg),
            )
            self._telemetry_service = svc
        return svc

    def _get_template_service(self):
        """Returns or lazily creates the TemplateService bound to the facade dirs."""
        svc = getattr(self, "_template_service", None)
        if svc is None:
            svc = TemplateService(
                system_templates_dir=getattr(self, "system_templates_dir", TEMPLATES_DIR),
                aegisub_version=getattr(self, "aegisub_version", "unknown"),
                normalize_graph_fn=self._normalize_graph,
            )
            self._template_service = svc
            self._store = svc.template_store
        return svc

    def _get_docs_service(self):
        """Returns or lazily creates the DocsService instance."""
        svc = getattr(self, "_docs_service", None)
        if svc is None:
            svc = DocsService()
            self._docs_service = svc
        return svc

    def _get_diagnostics_service(self):
        """Returns or lazily creates the DiagnosticsService instance."""
        svc = getattr(self, "_diagnostics_service", None)
        if svc is None:
            svc = DiagnosticsService(
                logging_service=getattr(self, "_logging_service", LoggingService()),
                aegisub_version_provider=lambda: getattr(self, "aegisub_version", "unknown"),
            )
            self._diagnostics_service = svc
        return svc

    def _get_media_tools_service(self):
        """Returns or lazily creates the MediaToolsService instance."""
        svc = getattr(self, "_media_tools_service", None)
        if svc is None:
            svc = MediaToolsService()
            self._media_tools_service = svc
        return svc

    def _get_temp_storage_service(self):
        """Returns or lazily creates the TempStorageService instance."""
        svc = getattr(self, "_temp_storage_service", None)
        if svc is None:
            svc = TempStorageService()
            self._temp_storage_service = svc
        return svc

    def _update_daemon_mode(self, is_daemon):
        """Updates window closing behavior when daemon_mode setting changes."""
        return {"daemon_mode": bool(is_daemon), "applied": True}

    def _get_media_background_service(self):
        """Returns or lazily creates the MediaBackgroundService wired to facade helpers."""
        svc = getattr(self, "_media_bg_service", None)
        if svc is None:
            svc = MediaBackgroundService(
                config_path_provider=self._get_config_path,
                media_url_builder=self._build_media_file_url,
                ffmpeg_finder=self._find_ffmpeg,
                h264_args_provider=self._get_h264_encode_args,
                is_valid_mp4_fn=self._is_valid_mp4,
            )
            self._media_bg_service = svc
        return svc

    def _get_config_service(self):
        """Returns or lazily creates the ConfigService wired to facade hooks."""
        svc = getattr(self, "_config_service", None)
        if svc is None:
            svc = ConfigService(
                bg_info_provider=self._get_bg_media_info,
                config_path_provider=self._get_config_path,
                on_daemon_mode_changed=self._update_daemon_mode,
            )
            self._config_service = svc
        return svc

    def _get_theme_service(self):
        """Returns or lazily creates the ThemeService instance."""
        svc = getattr(self, "_theme_service", None)
        if svc is None:
            svc = ThemeService()
            self._theme_service = svc
        return svc

    def _get_code_template_service(self):
        """Returns or lazily creates the CodeTemplateService instance."""
        svc = getattr(self, "_code_template_service", None)
        if svc is None:
            svc = CodeTemplateService()
            self._code_template_service = svc
        return svc

    def _get_asset_preview_service(self):
        """Returns or lazily creates the AssetPreviewService instance."""
        svc = getattr(self, "_asset_preview_service", None)
        if svc is None:
            svc = AssetPreviewService(
                preview_base_info_provider=lambda: getattr(self, "_cached_preview_base_info", None),
            )
            self._asset_preview_service = svc
        return svc

    def _get_script_validation_service(self):
        """Returns or lazily creates the ScriptValidationService instance."""
        svc = getattr(self, "_script_validation_service", None)
        if svc is None:
            svc = ScriptValidationService()
            self._script_validation_service = svc
        return svc

    # ------------------------------------------------------------------
    # Public & internal methods preserved 1:1 on PyxisAPI facade
    # ------------------------------------------------------------------

    def release_lock(self):
        """Atomically and reliably releases the lock file for Aegisub on Windows."""
        svc = self._get_session_service()
        svc.release_lock()
        self.lock_file = svc.lock_file

    def get_version_info(self):
        """Returns the canonical Pyxis engine version information dictionary."""
        return {
            "version": PYXIS_ENGINE_VERSION,
            "stage": PYXIS_STAGE,
            "version_string": PYXIS_VERSION_STRING,
            "full_version": PYXIS_FULL_VERSION,
            "app_id": PYXIS_APP_ID,
        }

    def _get_updater(self):
        if getattr(self, "_updater", None) is None:
            self._updater = Updater(
                PYXIS_ROOT_DIR, PYXIS_ENGINE_VERSION, os.path.join(get_user_data_dir(), "update_result.json")
            )
        return self._updater

    def check_update(self):
        """Compare the running version with the latest GitHub release."""
        return self._get_updater().check()

    def download_update(self):
        """Download, verify and stage the latest release in the background."""
        return self._get_updater().start_download()

    def get_update_status(self):
        return self._get_updater().status()

    def install_update(self):
        """Hand the staged release to the helper process and close the application."""
        try:
            self._get_updater().install(os.getpid())
        except Exception as e:
            return {"ok": False, "error": str(e)}
        threading.Timer(0.8, self.shutdown_daemon).start()  # let the HTTP response leave first
        return {"ok": True, "error": None}

    def get_console_logs(self):
        """Returns the accumulated in-memory log buffer for the integrated debug console."""
        return self._logging_service.get_console_logs()

    def clear_console_logs(self):
        """Clears the accumulated in-memory log buffer."""
        return self._logging_service.clear_console_logs()

    def send_bug_report(self, payload):
        """Transmits a structured bug report payload to the Cloudflare Worker proxy."""
        return self._get_diagnostics_service().send_bug_report(payload)

    def open_external_url(self, url):
        """Safely opens a web URL or mailto link in the OS default browser or mail client."""
        return self._get_os_shell().open_external_url(url)

    def template_store(self):
        """Lazily instantiates or returns the singleton TemplateStore manager."""
        return self._get_template_service().template_store

    def _get_config_path(self):
        """Resolves the absolute path to user_config.json under the user data directory."""
        pyxis_config_dir = get_user_data_dir()
        os.makedirs(pyxis_config_dir, exist_ok=True)
        return os.path.join(pyxis_config_dir, "user_config.json")

    def _get_bg_media_dir(self):
        return self._get_media_background_service()._get_bg_media_dir()

    def _get_audios_dir(self):
        return self._get_media_background_service()._get_audios_dir()

    def _get_bg_image_path(self):
        return self._get_media_background_service()._get_bg_image_path()

    def _get_default_back_path(self):
        return self._get_media_background_service()._get_default_back_path()

    def _get_bg_media_info(self):
        return self._get_media_background_service()._get_bg_media_info()

    def get_user_config(self):
        """Loads and returns user configuration settings merged with default values."""
        cfg = self._get_config_service().get_user_config()
        self._ui_zoom = cfg.get("ui_zoom", _UI_ZOOM_DEFAULT)
        return cfg

    def get_bg_image_data(self):
        """Retrieves base64 data URL for the configured background image."""
        return self._get_media_background_service().get_bg_image_data()

    def get_bg_media_data(self):
        """Retrieves the complete background media information dictionary."""
        return self._get_media_background_service().get_bg_media_data()

    def save_user_config(self, payload):
        """Persists updated user settings atomically to user_config.json."""
        cfg = self._get_config_service()
        cfg._ui_zoom = getattr(self, "_ui_zoom", cfg._ui_zoom)
        ok = cfg.save_user_config(payload)
        self._ui_zoom = cfg.get_ui_zoom()
        return ok

    def get_ui_zoom(self):
        """Returns the persisted UI zoom factor for the current user session."""
        return float(getattr(self, "_ui_zoom", self._get_config_service().get_ui_zoom()))

    def set_ui_zoom(self, zoom):
        """Sets, persists, and applies the UI zoom factor across restarts and daemon cycles."""
        cfg = self._get_config_service()
        cfg._ui_zoom = getattr(self, "_ui_zoom", _UI_ZOOM_DEFAULT)
        res = cfg.set_ui_zoom(zoom)
        self._ui_zoom = res["ui_zoom"]
        self.apply_ui_zoom(res["ui_zoom"])
        return res

    def step_ui_zoom(self, delta):
        """Steps the UI zoom factor up, down, or resets it to 1.0."""
        current = getattr(self, "_ui_zoom", _UI_ZOOM_DEFAULT)
        target_zoom = _compute_next_ui_zoom(current, delta)
        return self.set_ui_zoom(target_zoom)

    def _run_on_winforms_ui(self, fn):
        """Executes a callable safely on the WinForms STA UI thread when on Windows."""
        return self._get_zoom_guard().run_on_winforms_ui(self._active_window_provider(), fn)

    def _configure_webview2_zoom_controller(self, wv, form=None, notify_bounds=False):
        """Applies zoom lock settings and syncs WebView2 ZoomFactor on the UI thread."""
        guard = self._get_zoom_guard()
        ok = guard.configure_webview2_zoom_controller(
            wv,
            form=form,
            notify_bounds=notify_bounds,
            target_zoom=float(getattr(self, "_ui_zoom", _UI_ZOOM_DEFAULT)),
        )
        self._suppress_zoom_events = guard.suppress_zoom_events
        return ok

    def attach_webview2_zoom_guard(self, window=None):
        """Attaches WebView2 zoom persistence and prevents involuntary scale resets on Windows."""
        if window is not None:
            self._window = window
        guard = self._get_zoom_guard()
        ok = guard.attach(self._active_window_provider())
        self._zoom_guard_attached = guard.zoom_guard_attached
        self._suppress_zoom_events = guard.suppress_zoom_events
        return ok

    def apply_ui_zoom(self, zoom=None, notify_bounds=False):
        """Applies the active or specified UI zoom factor to the WebView runtime."""
        target_zoom = (
            _normalize_ui_zoom(zoom, default=getattr(self, "_ui_zoom", _UI_ZOOM_DEFAULT))
            if zoom is not None
            else float(getattr(self, "_ui_zoom", _UI_ZOOM_DEFAULT))
        )
        guard = self._get_zoom_guard()
        ok = guard.apply_zoom(self._active_window_provider(), target_zoom, notify_bounds=notify_bounds)
        self._suppress_zoom_events = guard.suppress_zoom_events
        return ok

    def _get_themes_dir(self):
        return self._get_theme_service()._get_themes_dir()

    def _get_custom_themes_path(self):
        return self._get_theme_service()._get_custom_themes_path()

    def get_custom_themes(self):
        """Loads and aggregates all custom UI themes from disk."""
        return self._get_theme_service().get_custom_themes()

    def save_custom_themes(self, payload):
        """Persists multiple custom themes to disk atomically."""
        return self._get_theme_service().save_custom_themes(payload)

    def save_custom_theme(self, payload):
        """Saves or updates a single custom UI theme atomically."""
        return self._get_theme_service().save_custom_theme(payload)

    def delete_custom_theme(self, theme_id):
        """Deletes a custom theme from both the consolidated file and individual storage."""
        return self._get_theme_service().delete_custom_theme(theme_id)

    @staticmethod
    def cleanup_temp_files(max_age_hours=72, force_all=False):
        """Deletes temporary files and cache fragments older than max_age_hours (default 72h)."""
        return TempStorageService().cleanup_temp_files(max_age_hours=max_age_hours, force_all=force_all)

    def clean_temp_cache(self, max_age_hours=72, force_all=False):
        """Facade wrapper forwarding to TempStorageService.cleanup_temp_files."""
        return self._get_temp_storage_service().cleanup_temp_files(
            max_age_hours=max_age_hours, force_all=force_all
        )

    def export_theme_dialog(self, payload):
        """Displays a native file save dialogue to export a theme JSON document."""
        try:
            theme = payload if isinstance(payload, dict) else json.loads(payload)
            theme_name = theme.get("name", "Tema_Pyxis").replace(" ", "_")
            default_fn = f"{theme_name}.json"
            save_path = self._get_dialog_provider(allow_tk_fallback=True).save_file(
                title="Export Pyxis Theme",
                default_filename=default_fn,
                file_types=("Pyxis Theme File (*.json)", "All Files (*.*)"),
            )
            if not save_path:
                return {"success": False, "cancelled": True}
            return self._get_theme_service().export_theme_to_path(theme, save_path)
        except Exception as e:
            print("[Pyxis export_theme_dialog error]", e, flush=True)
            return {"success": False, "error": str(e)}

    def import_theme_dialog(self):
        """Displays a native file open dialogue to import a theme JSON document."""
        try:
            open_path = self._get_dialog_provider(allow_tk_fallback=True).open_file(
                title="Import Pyxis Theme",
                file_types=("Pyxis Theme File (*.json)", "All Files (*.*)"),
            )
            return self._get_theme_service().import_theme_from_path(open_path)
        except Exception as e:
            print("[Pyxis import_theme_dialog error]", e, flush=True)
            return {"success": False, "error": str(e)}

    def _get_code_templates_path(self):
        return self._get_code_template_service()._get_code_templates_path()

    def get_code_templates(self):
        """Loads and returns user code snippet presets from user_code_templates.json."""
        return self._get_code_template_service().get_code_templates()

    def save_code_templates(self, payload):
        """Persists user code snippet presets atomically to user_code_templates.json."""
        return self._get_code_template_service().save_code_templates(payload)

    def validate_script_syntax(self, script, language="Python"):
        """Validates the syntax of Python or Lua user script snippets."""
        return self._get_script_validation_service().validate_script_syntax(script, language=language)

    def _optimize_bg_image(self, input_path, output_path):
        return self._get_media_background_service()._optimize_bg_image(input_path, output_path)

    def _generate_video_poster(self, video_path, poster_path):
        return self._get_media_background_service()._generate_video_poster(video_path, poster_path)

    def _optimize_bg_video(self, input_path, output_path, poster_path=None):
        return self._get_media_background_service()._optimize_bg_video(
            input_path, output_path, poster_path=poster_path
        )

    def select_bg_media(self, convert_video=True):
        """Displays a native file selection dialogue for background image or video assets."""
        try:
            file_path = self._get_dialog_provider(allow_tk_fallback=True).open_file(
                title="Seleccionar Fondo Multimedia (Imagen o Video)",
                file_types=(
                    "Fondos Multimedia (*.png;*.jpg;*.jpeg;*.gif;*.bmp;*.webp;*.mp4;*.webm;*.mov;*.mkv;*.avi;*.m4v)",
                    "Videos (*.mp4;*.webm;*.mov;*.mkv;*.avi;*.m4v)",
                    "Images (*.png;*.jpg;*.jpeg;*.gif;*.bmp;*.webp)",
                    "All Files (*.*)",
                ),
            )
            return self._get_media_background_service().apply_bg_media_from_path(
                file_path, convert_video=convert_video
            )
        except Exception as e:
            print("Pyxis: error selecting background", e)
            return {"success": False, "error": str(e)}

    def select_bg_image(self):
        """Opens media selection dialogue and returns the resolved media URL."""
        res = self.select_bg_media()
        if isinstance(res, dict):
            if res.get("media_type") == "image":
                return res.get("data_url", "")
            if res.get("media_type") == "video":
                return res.get("video_url", "")
        return ""

    def select_image_dialog(self):
        """Displays a native file dialogue to pick a raster image file for nodes."""
        try:
            file_path = self._get_dialog_provider(allow_tk_fallback=False).open_file(
                title="Select Image",
                file_types=("Images (*.png;*.jpg;*.jpeg;*.gif;*.bmp;*.webp)", "All Files (*.*)"),
            )
            if not file_path or not os.path.exists(file_path):
                return ""
            return os.path.abspath(file_path)
        except Exception as e:
            print("Pyxis: error opening image selection dialog", e)
            return ""

    def log_js_error(self, msg):
        """Logs an error message originating from the frontend JavaScript context."""
        return self._logging_service.log_js_error(msg)

    def log_js_info(self, msg):
        """Logs an informational message originating from frontend JavaScript."""
        return self._logging_service.log_js_info(msg)

    def get_manifest(self):
        """Returns the registered node manifest dictionary for the frontend node palette."""
        return self._get_graph_service().get_manifest()

    def get_session_graph(self):
        """Loads and returns the active graph session JSON string from session_file."""
        return self._get_session_service().get_session_graph()

    def save_session(self, payload):
        """Persists the current canvas graph state atomically into session_file."""
        return self._get_session_service().save_session(payload)

    def save_template(self, name, comment, payload, template_id=None):
        """Saves or updates a template in user templates storage."""
        return self._get_template_service().save_template(
            name, comment, payload, template_id=template_id
        )

    def save_template_as(self, payload, default_name=None):
        """Displays a native save file dialogue to export the graph to a custom location."""
        try:
            suggested_name = str(default_name or "template").strip()
            if not suggested_name.lower().endswith(".json"):
                suggested_name += ".json"
            save_path = self._get_dialog_provider(allow_tk_fallback=False).save_file(
                title="Save Template As",
                default_filename=suggested_name,
                file_types=("Pyxis Template (*.json)", "All Files (*.*)"),
            )
            if not save_path:
                return None
            return self._get_template_service().save_template_payload_to_path(payload, save_path)
        except Exception as error:
            print("Pyxis: error saving to file", error)
            raise ValueError(f"Could not save file: {error}")

    def list_templates(self):
        """Returns the sorted list of all available system and user templates."""
        return self._get_template_service().list_templates()

    def load_template(self, template_id):
        """Loads and parses a template document by identifier."""
        return self._get_template_service().load_template(template_id)

    def delete_template(self, template_id):
        """Deletes a user-created template file from disk."""
        return self._get_template_service().delete_template(template_id)

    def toggle_favorite(self, template_id):
        """Toggles the favourite bookmark flag of the target template."""
        return self._get_template_service().toggle_favorite(template_id)

    def export_template(self, template_id):
        """Exports an existing template to an external JSON file via save file dialogue."""
        try:
            svc = self._get_template_service()
            document = svc.template_store.load_template(str(template_id))
            meta = document.get("metadata", {})
            tpl_name = meta.get("name", "template")
            clean_name = svc.template_store._clean_name(tpl_name) or "template"
            suggested_name = f"{clean_name}.json"
            save_path = self._get_dialog_provider(allow_tk_fallback=False).save_file(
                title="Export Template",
                default_filename=suggested_name,
                file_types=("Pyxis Template (*.json)", "All Files (*.*)"),
            )
            if not save_path:
                return False
            return svc.export_template_to_path(template_id, save_path)
        except Exception as error:
            print("Pyxis: error exporting template", error)
            return False

    def import_template(self):
        """Imports an external template JSON file into the user's template library."""
        try:
            load_path = self._get_dialog_provider(allow_tk_fallback=False).open_file(
                title="Import Template",
                file_types=("Pyxis Template (*.json)", "All Files (*.*)"),
            )
            if not load_path:
                return None
            return self._get_template_service().import_template_from_path(load_path)
        except Exception as error:
            print("Pyxis: error importing template", error)
            raise ValueError(f"Could not import template: {error}")

    def estimate_workload_api(self, graph_payload):
        """Calculates instantaneous workload metrics and complexity estimation (< 1ms)."""
        return self._get_graph_service().estimate_workload(
            graph_payload,
            temp_ass=getattr(self, "temp_ass", None),
            cached_parsed=getattr(self, "_cached_aegisub_parsed", None),
        )

    def cancel_generation(self):
        """Cancels active generation immediately across any thread or subprocess."""
        print("[Pyxis] Cancellation requested by user from UI.", flush=True)
        self._preview_cancelled = True
        if getattr(self, "_media_pipeline_service", None) is not None:
            self._media_pipeline_service.set_cancelled(True)
        if getattr(self, "_preview_ass_service", None) is not None:
            self._preview_ass_service._preview_cancelled = True
        if getattr(self, "_active_engine", None) is not None:
            self._active_engine.is_cancelled = True
            if getattr(self._active_engine, "shared_cancel_flag", None) is not None:
                try:
                    self._active_engine.shared_cancel_flag.value = True
                except Exception:
                    pass
        if getattr(self, "_active_preview_engine", None) is not None:
            self._active_preview_engine.is_cancelled = True
            if getattr(self._active_preview_engine, "shared_cancel_flag", None) is not None:
                try:
                    self._active_preview_engine.shared_cancel_flag.value = True
                except Exception:
                    pass
        return self._get_graph_service().cancel_generation()

    def cancel_preview_ass(self):
        """Cancels active preview ASS generation and background FFmpeg media processing immediately."""
        self._preview_cancelled = True
        proc = getattr(self, "_active_ffmpeg_proc", None)
        if proc and proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass
        self._active_ffmpeg_proc = None
        if getattr(self, "_active_preview_engine", None) is not None:
            self._active_preview_engine.is_cancelled = True
            if getattr(self._active_preview_engine, "shared_cancel_flag", None) is not None:
                try:
                    self._active_preview_engine.shared_cancel_flag.value = True
                except Exception:
                    pass
        return self._get_preview_ass_service().cancel_preview_ass()

    def complete_and_hide(self):
        """Hides the active window in daemon mode or triggers daemon shutdown."""
        self.release_lock()
        config = self.get_user_config()
        is_daemon = config.get("daemon_mode", True)
        if is_daemon and self._active_window_provider() is not None:
            self._get_os_shell().hide_window()
        else:
            self.shutdown_daemon()
        return {"success": True}

    def validate_graph(self, payload):
        """Validates graph structure, node connections, and properties via GraphValidator."""
        cached_parsed = getattr(self, "_cached_aegisub_parsed", None)
        dialogues = getattr(cached_parsed, "dialogues", None) if cached_parsed else None
        return self._get_graph_service().validate_graph(
            payload,
            subtitle_lines=dialogues,
            ass_path=self.temp_ass,
        )

    def process_graph(self, payload):
        """Executes full node graph processing to generate ASS subtitle dialogue lines."""
        session_svc = self._get_session_service()

        def _on_engine(engine):
            self._active_engine = engine

        res = self._get_graph_service().process_graph(
            payload,
            temp_ass=getattr(self, "temp_ass", None),
            result_file=getattr(self, "result_file", None),
            session_service=session_svc,
            on_engine_active=_on_engine,
            cached_parsed=getattr(self, "_cached_aegisub_parsed", None),
        )
        self.lock_file = session_svc.lock_file
        return res

    def get_image_file_data_url(self, file_path):
        """Loads an image from disk, resizes thumbnails if needed, and returns a Data URL."""
        return self._get_asset_preview_service().get_image_file_data_url(file_path)

    def trace_image_api(self, node_props):
        """Traces raster image contours into vector shape primitives using Potrace."""
        return self._get_asset_preview_service().trace_image_api(node_props)

    def sample_pixels_api(self, node_props):
        """Samples raster image pixels or animated frame grids for Functions/IMG to pixels."""
        return self._get_asset_preview_service().sample_pixels_api(node_props)

    def preview_animation_api(self, node_props):
        """Computes animated frame geometry previews for the Functions/Animation node."""
        return self._get_asset_preview_service().preview_animation_api(node_props)

    def check_ffmpeg_status(self):
        """Checks whether the FFmpeg binary is available and executable on this host."""
        return self._get_media_tools_service().check_ffmpeg_status()

    def start_ffmpeg_download(self):
        """Initiates background asynchronous downloading and extraction of FFmpeg."""
        return self._get_media_tools_service().start_ffmpeg_download()

    def get_ffmpeg_download_progress(self):
        """Polls live progress percentages and status for an active FFmpeg download."""
        return self._get_media_tools_service().get_ffmpeg_download_progress()

    @staticmethod
    def _find_ffmpeg():
        return MediaPipelineService(user_data_dir_provider=get_user_data_dir).find_ffmpeg()

    def _get_daemon_port(self) -> int:
        daemon = getattr(self, "_daemon_server", None)
        port = getattr(daemon, "actual_port", None)
        try:
            if port and int(port) > 0:
                return int(port)
        except (TypeError, ValueError):
            pass
        return 28723

    def _build_media_file_url(self, file_path: str, timestamp=None) -> str:
        return self._get_media_pipeline_service().build_media_file_url(file_path, timestamp=timestamp)

    @classmethod
    def _detect_best_h264_encoder(cls, ffmpeg_exe: str = None) -> tuple[str, list[str]]:
        if cls._CACHED_H264_ENCODER is not None:
            return cls._CACHED_H264_ENCODER
        res = MediaPipelineService.detect_best_h264_encoder(ffmpeg_exe or cls._find_ffmpeg())
        cls._CACHED_H264_ENCODER = res
        return res

    @classmethod
    def _get_h264_encode_args(cls, ffmpeg_exe: str = None, profile: str = "export") -> tuple[str, list[str]]:
        if cls._CACHED_H264_ENCODER is not None:
            MediaPipelineService._CACHED_H264_ENCODER = cls._CACHED_H264_ENCODER
        res = MediaPipelineService.get_h264_encode_args(ffmpeg_exe or cls._find_ffmpeg(), profile=profile)
        cls._CACHED_H264_ENCODER = MediaPipelineService._CACHED_H264_ENCODER
        return res

    @staticmethod
    def _shift_ass_timestamp(time_str: str, shift_ms: int) -> str:
        return PreviewAssService.shift_ass_timestamp(time_str, shift_ms)

    @classmethod
    def _shift_ass_line(cls, line_str: str, shift_ms: int) -> str:
        return PreviewAssService.shift_ass_line(line_str, shift_ms)

    @staticmethod
    def _is_valid_mp4(filepath):
        return MediaPipelineService.is_valid_mp4(filepath)

    def _purge_corrupted_bg_media(self):
        return self._get_media_background_service()._purge_corrupted_bg_media()

    @staticmethod
    def _clean_and_resolve_media_path(raw_path, base_ass_path=None, script_file=None):
        return MediaPipelineService.clean_and_resolve_media_path(
            raw_path, base_ass_path=base_ass_path, script_file=script_file
        )

    @staticmethod
    def _get_aegisub_mru_media():
        return MediaPipelineService.get_aegisub_mru_media()

    def _ensure_preview_media_clip(self, info, is_export=False):
        return self._get_media_pipeline_service().ensure_preview_media_clip(info, is_export=is_export)

    def _matches_output_node(self, node, target_ids, all_output_nodes=None):
        return PreviewAssService.matches_output_node(node, target_ids, all_output_nodes=all_output_nodes)

    def _resolve_window_outputs(self, payload=None, target_output_id=None):
        return self._get_preview_ass_service().resolve_window_outputs(
            payload=payload, target_output_id=target_output_id
        )

    def _compute_output_scope_signature(self, payload=None, target_output_id=None):
        return self._get_preview_ass_service().compute_output_scope_signature(
            payload=payload, target_output_id=target_output_id
        )

    def _calculate_effective_dialogue_range(self, dialogues, payload=None, target_output_id=None):
        return self._get_preview_ass_service().calculate_effective_dialogue_range(
            dialogues, payload=payload, target_output_id=target_output_id
        )

    def _get_aegisub_source_lock(self):
        return self._get_media_pipeline_service()._aegisub_source_lock

    def _get_aegisub_prewarm_lock(self):
        return self._get_media_pipeline_service()._aegisub_prewarm_lock

    def invalidate_aegisub_cache(self):
        """Invalidates all cached Aegisub project state, parsed dialogues, and telemetry results."""
        svc = self._get_media_pipeline_service()
        svc.invalidate_aegisub_cache()
        self._sync_aegisub_cache_attrs(svc)

    def prewarm_aegisub_preview(self):
        """Asynchronously pre-parses and probes Aegisub media metadata in a daemon thread."""
        svc = self._get_media_pipeline_service()
        started = svc.prewarm_aegisub_preview()
        self._aegisub_prewarm_key = svc._aegisub_prewarm_key
        return started

    def _load_and_cache_aegisub_source(self, payload=None, target_output_id=None, force_reload=False):
        svc = self._get_media_pipeline_service()
        res = svc.load_and_cache_aegisub_source(
            payload=payload, target_output_id=target_output_id, force_reload=force_reload
        )
        self._sync_aegisub_cache_attrs(svc)
        return res

    def _ensure_fallback_dummy_url(self):
        return self._get_media_pipeline_service().ensure_fallback_dummy_url()

    @staticmethod
    def _is_browser_compatible_audio_codec(audio_codec: str) -> bool:
        return MediaPipelineService.is_browser_compatible_audio_codec(audio_codec)

    def _report_audio_conversion_loading(self, is_loading, message_key="preview.converting_audio"):
        return self._get_media_pipeline_service().report_audio_conversion_loading(
            is_loading, message_key=message_key
        )

    def _report_audio_conversion_progress(self, percent, speed=""):
        return self._get_media_pipeline_service().report_audio_conversion_progress(percent, speed=speed)

    def _execute_ffmpeg_with_progress(self, cmd, total_dur_sec, temp_output):
        return self._get_media_pipeline_service().execute_ffmpeg_with_progress(
            cmd, total_dur_sec, temp_output
        )

    @staticmethod
    def _is_browser_compatible_video_track(video_file=None, media_meta=None):
        return MediaPipelineService.is_browser_compatible_video_track(
            video_file=video_file, media_meta=media_meta
        )

    def _ensure_browser_compatible_audio_track(self, video_file, audio_file=None, media_meta=None):
        self._preview_cancelled = False
        svc = self._get_media_pipeline_service()
        svc.set_cancelled(False)
        res = svc.ensure_browser_compatible_audio_track(
            video_file, audio_file=audio_file, media_meta=media_meta
        )
        if svc._preview_cancelled:
            self._preview_cancelled = True
        return res

    def _ensure_browser_compatible_media(self, video_file=None, audio_file=None, media_meta=None):
        self._preview_cancelled = False
        svc = self._get_media_pipeline_service()
        svc.set_cancelled(False)
        res = svc.ensure_browser_compatible_media(
            video_file=video_file, audio_file=audio_file, media_meta=media_meta
        )
        if svc._preview_cancelled:
            self._preview_cancelled = True
        return res

    def _ensure_browser_compatible_media_locked(self, video_file, audio_file, meta, audio_codec):
        return self._get_media_pipeline_service()._ensure_browser_compatible_media_locked(
            video_file, audio_file, meta, audio_codec
        )

    def _ensure_browser_compatible_audio(self, audio_file=None, media_meta=None):
        self._preview_cancelled = False
        svc = self._get_media_pipeline_service()
        svc.set_cancelled(False)
        res = svc.ensure_browser_compatible_audio(audio_file=audio_file, media_meta=media_meta)
        if svc._preview_cancelled:
            self._preview_cancelled = True
        return res

    def _resolve_preview_video_url_from_info(self, info):
        svc = self._get_media_pipeline_service()
        url = svc.resolve_preview_video_url_from_info(info)
        if svc._preview_cancelled:
            self._preview_cancelled = True
        return url

    def _resolve_preview_audio_url_from_info(self, info):
        svc = self._get_media_pipeline_service()
        url = svc.resolve_preview_audio_url_from_info(info)
        if svc._preview_cancelled:
            self._preview_cancelled = True
        return url

    def get_preview_video_data_url(self, source="base", target_output_id=None, payload=None):
        """Resolves the streaming HTTP URL for the preview video."""
        self._preview_cancelled = False
        svc = self._get_media_pipeline_service()
        svc.set_cancelled(False)
        url = svc.get_preview_video_data_url(
            source=source, target_output_id=target_output_id, payload=payload
        )
        self._sync_aegisub_cache_attrs(svc)
        if svc._preview_cancelled:
            self._preview_cancelled = True
        return url

    def get_preview_audio_data_url(self, source="base", target_output_id=None, payload=None):
        """Resolves the streaming HTTP URL for the preview audio track."""
        svc = self._get_media_pipeline_service()
        url = svc.get_preview_audio_data_url(
            source=source, target_output_id=target_output_id, payload=payload
        )
        self._sync_aegisub_cache_attrs(svc)
        return url

    def get_preview_source_bundle(self, source="base", target_output_id=None, payload=None, last_fonts_hash=None):
        """Atomically resolves preview metadata, media URLs, font map, and initial ASS script."""
        self._preview_cancelled = False
        svc = self._get_media_pipeline_service()
        svc.set_cancelled(False)
        bundle = svc.get_preview_source_bundle(
            source=source,
            target_output_id=target_output_id,
            payload=payload,
            last_fonts_hash=last_fonts_hash,
        )
        self._sync_aegisub_cache_attrs(svc)
        if bundle.get("cancelled") or svc._preview_cancelled:
            self._preview_cancelled = True
        return bundle

    def _probe_media_metadata(self, video_file=None, audio_file=None, dummy_info=None, default_fps=23.976, res_x=1280, res_y=720):
        return self._get_media_pipeline_service().probe_media_metadata(
            video_file=video_file,
            audio_file=audio_file,
            dummy_info=dummy_info,
            default_fps=default_fps,
            res_x=res_x,
            res_y=res_y,
        )

    def get_preview_info(self, source="base", target_output_id=None, payload=None):
        """Compiles complete runtime preview parameters, styles, dialogues, and media paths."""
        svc = self._get_media_pipeline_service()
        info = svc.get_preview_info(source=source, target_output_id=target_output_id, payload=payload)
        self._sync_aegisub_cache_attrs(svc)
        return info

    def _get_temp_dir(self):
        return self._get_temp_storage_service().get_temp_dir()

    def log_player_event(self, msg):
        """Records a diagnostic player event entry in the logging service."""
        return self._logging_service.log_player_event(msg)

    def _extract_font_data_from_gdi(self, font_name: str):
        return self._get_font_preview_service().extract_font_data_from_gdi(font_name)

    def _find_font_file(self, font_name: str):
        return self._get_font_preview_service().find_font_file(font_name)

    def _resolve_font_file_uncached(self, font_name: str, font_name_clean: str):
        return self._get_font_preview_service().resolve_font_file_uncached(font_name, font_name_clean)

    def _resolve_preview_fonts_from_info(self, info, source="base"):
        return self._get_font_preview_service().resolve_preview_fonts_from_info(info, source=source)

    def get_preview_fonts_map(self, source="base"):
        """Compiles lightweight HTTP font asset descriptors for preview subtitles."""
        return self._get_font_preview_service().get_preview_fonts_map(source=source)

    def invalidate_preview_base_cache(self):
        """Invalidates in-memory caches and telemetry buffers for the base preview subtitle file."""
        svc = self._get_preview_ass_service()
        svc.invalidate_preview_base_cache()
        self._sync_preview_ass_cache_attrs(svc)

    def ensure_preview_base_ass(self):
        """Ensures the existence of preview_base.ass in the user application data directory."""
        return self._get_preview_ass_service().ensure_preview_base_ass()

    @staticmethod
    def _parse_ass_time(t_str: str) -> int:
        return PreviewAssService.parse_ass_time(t_str)

    def _load_and_cache_preview_base(self, force_reload=False):
        svc = self._get_preview_ass_service()
        res = svc.load_and_cache_preview_base(force_reload=force_reload)
        self._sync_preview_ass_cache_attrs(svc)
        return res

    def _resolve_initial_ass_from_info(self, info, source="base"):
        return self._get_preview_ass_service().resolve_initial_ass_from_info(info, source=source)

    def get_initial_base_ass(self, source="base", target_output_id=None, payload=None):
        """Retrieves and prepares the raw initial ASS script text for player initialisation."""
        return self._get_preview_ass_service().get_initial_base_ass(
            source=source, target_output_id=target_output_id, payload=payload
        )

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
        """Generates an Advanced SubStation Alpha preview script from the current node graph."""
        self._preview_cancelled = False
        svc = self._get_preview_ass_service()
        res = svc.generate_preview_ass(
            payload,
            target_output_id=target_output_id,
            out_filename=out_filename,
            preview_res_x=preview_res_x,
            preview_res_y=preview_res_y,
            source=source,
            for_hardsub=for_hardsub,
        )
        self._sync_preview_ass_cache_attrs(svc)
        if isinstance(res, dict) and res.get("cancelled"):
            self._preview_cancelled = True
        return res

    def run_ass_telemetry(
        self,
        payload=None,
        target_output_id=None,
        source="base",
        force_regenerate=False,
        clip_start_ms=None,
        clip_end_ms=None,
    ):
        """Executes multi-worker libass profiler telemetry on the active preview subtitle script."""
        res = self._get_telemetry_service().run_ass_telemetry(
            payload=payload,
            target_output_id=target_output_id,
            source=source,
            force_regenerate=force_regenerate,
            clip_start_ms=clip_start_ms,
            clip_end_ms=clip_end_ms,
        )
        if getattr(self, "_preview_ass_service", None) is not None:
            self._sync_preview_ass_cache_attrs(self._preview_ass_service)
        return res

    def get_last_telemetry(self):
        """Retrieves the most recent completed libass telemetry payload from in-memory cache."""
        return self._get_telemetry_service().get_last_telemetry()

    def cancel_ass_telemetry(self):
        """Terminates any active libass profiler worker background processes immediately."""
        return self._get_telemetry_service().cancel_ass_telemetry()

    def clear_ass_telemetry(self):
        """Purges cached preview ASS script buffers and resets in-memory telemetry results."""
        res = self._get_telemetry_service().clear_ass_telemetry()
        if getattr(self, "_preview_ass_service", None) is not None:
            self._sync_preview_ass_cache_attrs(self._preview_ass_service)
        else:
            self._last_preview_ass_content = None
            self._last_preview_ass_info = None
        return res

    def _select_save_video_path(self, default_filename="hardsub_clip.mp4"):
        """Displays a native save file dialog to select the destination MP4 clip path."""
        return self._get_dialog_provider(allow_tk_fallback=True).save_file(
            title="Save Hardsub Video Clip",
            default_filename=default_filename,
            file_types=("MP4 Video (*.mp4)", "All files (*.*)"),
        )

    def render_preview_hardsub(self, payload, target_output_id=None, out_filename=None, source="base"):
        """Renders an exported MP4 video clip with burned-in hardsub subtitles using FFmpeg."""
        try:
            clock_num = int(time.time() * 1000) % 1000000
            default_fn = out_filename or f"Effect_{clock_num:06d}.mp4"
            save_path = self._select_save_video_path(default_filename=default_fn)
            if not save_path:
                return {"success": False, "cancelled": True, "message": "Rendering cancelled by user"}
            return self._get_preview_ass_service().render_preview_hardsub_to_path(
                payload,
                save_path,
                target_output_id=target_output_id,
                out_filename=out_filename,
                source=source,
                base_ass_path=getattr(self, "base_ass_path", None),
            )
        except Exception as err:
            print(f"[Pyxis Error in render_preview_hardsub] {err}", flush=True)
            return {"success": False, "error": str(err)}

    def _get_docs_dir(self, lang=None):
        return self._get_docs_service()._get_docs_dir(lang)

    def _build_docs_index(self, lang=None, force=False):
        return self._get_docs_service()._build_docs_index(lang, force=force)

    def get_docs_toc(self, lang=None):
        """Retrieves the complete Table of Contents of the Pyxis technical manual."""
        return self._get_docs_service().get_docs_toc(lang)

    def get_doc_chapter(self, filename, lang=None):
        """Reads and returns the complete markdown content of a specific manual chapter."""
        return self._get_docs_service().get_doc_chapter(filename, lang)

    def get_node_doc(self, node_type, lang=None):
        """Extracts the contextual documentation section for a single canonical node type."""
        return self._get_docs_service().get_node_doc(node_type, lang)

    def get_doc_image(self, name):
        """Locates and encodes a documentation asset image into a base64 Data URL."""
        return self._get_docs_service().get_doc_image(name)

    def shutdown_daemon(self):
        """Gracefully shuts down the background daemon server and closes GUI windows."""
        try:
            self.release_lock()
            if hasattr(self, "_daemon_server") and self._daemon_server:
                self._daemon_server.shutdown()
            else:
                self._get_os_shell().close_window()
        except Exception:
            self._get_os_shell().close_window()

    @staticmethod
    def _normalize_graph(payload):
        return GraphService._normalize_graph(payload)
