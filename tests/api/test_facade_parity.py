"""Architecture & parity tests for PyxisAPI facade in src/api/facade.py and slim main.py."""

import sys
import types
import unittest
from pathlib import Path

from api.facade import PyxisAPI
from tests.helpers import FakeDialogProvider, FakeEventSink, SRC_DIR


EXPECTED_78_PUBLIC_METHODS = (
    # Section 4.1 A (13)
    "release_lock",
    "get_version_info",
    "get_console_logs",
    "clear_console_logs",
    "log_js_error",
    "log_js_info",
    "log_player_event",
    "send_bug_report",
    "open_external_url",
    "shutdown_daemon",
    "complete_and_hide",
    "cleanup_temp_files",
    "clean_temp_cache",
    # Section 4.1 B (17)
    "get_user_config",
    "save_user_config",
    "get_ui_zoom",
    "set_ui_zoom",
    "step_ui_zoom",
    "attach_webview2_zoom_guard",
    "apply_ui_zoom",
    "get_bg_image_data",
    "get_bg_media_data",
    "select_bg_media",
    "select_bg_image",
    "get_custom_themes",
    "save_custom_themes",
    "save_custom_theme",
    "delete_custom_theme",
    "export_theme_dialog",
    "import_theme_dialog",
    # Section 4.1 C (11)
    "template_store",
    "list_templates",
    "load_template",
    "save_template",
    "save_template_as",
    "delete_template",
    "toggle_favorite",
    "export_template",
    "import_template",
    "get_code_templates",
    "save_code_templates",
    # Section 4.1 D (8)
    "get_manifest",
    "get_session_graph",
    "save_session",
    "validate_graph",
    "validate_script_syntax",
    "estimate_workload_api",
    "process_graph",
    "cancel_generation",
    # Section 4.1 E (5)
    "select_image_dialog",
    "get_image_file_data_url",
    "trace_image_api",
    "sample_pixels_api",
    "preview_animation_api",
    # Section 4.1 F (20)
    "check_ffmpeg_status",
    "start_ffmpeg_download",
    "get_ffmpeg_download_progress",
    "invalidate_aegisub_cache",
    "prewarm_aegisub_preview",
    "invalidate_preview_base_cache",
    "ensure_preview_base_ass",
    "get_preview_info",
    "get_preview_video_data_url",
    "get_preview_audio_data_url",
    "get_preview_source_bundle",
    "get_preview_fonts_map",
    "get_initial_base_ass",
    "generate_preview_ass",
    "cancel_preview_ass",
    "render_preview_hardsub",
    "run_ass_telemetry",
    "get_last_telemetry",
    "cancel_ass_telemetry",
    "clear_ass_telemetry",
    # Section 4.1 G (4)
    "get_docs_toc",
    "get_doc_chapter",
    "get_node_doc",
    "get_doc_image",
)


class FacadeParityTests(unittest.TestCase):
    """Ensure PyxisAPI keeps all 78 public methods and src/main.py stays a thin bootstrap."""

    def test_pyxis_api_preserves_all_78_public_methods(self):
        self.assertEqual(len(EXPECTED_78_PUBLIC_METHODS), 78)
        missing = [name for name in EXPECTED_78_PUBLIC_METHODS if not callable(getattr(PyxisAPI, name, None))]
        self.assertEqual(missing, [], f"Missing PyxisAPI methods: {missing}")

    def test_main_py_is_slim_and_reexports_pyxis_api(self):
        main_path = Path(SRC_DIR) / "main.py"
        lines = main_path.read_text(encoding="utf-8").splitlines()
        self.assertLess(len(lines), 350, f"main.py exceeded 350 lines: {len(lines)}")

        if "webview" not in sys.modules:
            sys.modules["webview"] = types.ModuleType("webview")
        import main as main_mod

        self.assertIs(main_mod.PyxisAPI, PyxisAPI)
        self.assertTrue(callable(main_mod.main))

    def test_facade_delegates_dialogs_and_shell_ports_via_injection(self):
        api = PyxisAPI.__new__(PyxisAPI)
        api._dialog_provider = FakeDialogProvider(open_result="", save_result="")
        api._event_sink = FakeEventSink()
        fake_shell = types.SimpleNamespace(
            open_external_url=lambda url: url.startswith("https://"),
            hide_window=lambda: None,
            close_window=lambda: None,
        )
        api._os_shell = fake_shell

        self.assertEqual(api.select_image_dialog(), "")
        self.assertTrue(api.open_external_url("https://pyxis.example"))
        self.assertFalse(api.open_external_url("ftp://bad"))

    def test_facade_all_lazy_service_getters_instantiate_cleanly(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            api = PyxisAPI(
                temp_ass=str(Path(tmpdir) / "t.ass"),
                result_file=str(Path(tmpdir) / "r.txt"),
                session_file=str(Path(tmpdir) / "s.json"),
                aegisub_version="test",
            )
            getters = [
                "_get_session_service",
                "_get_graph_service",
                "_get_font_preview_service",
                "_get_media_pipeline_service",
                "_get_preview_ass_service",
                "_get_telemetry_service",
                "_get_template_service",
                "_get_docs_service",
                "_get_diagnostics_service",
                "_get_media_tools_service",
                "_get_temp_storage_service",
                "_get_media_background_service",
                "_get_config_service",
                "_get_theme_service",
                "_get_code_template_service",
                "_get_asset_preview_service",
                "_get_script_validation_service",
            ]
            for getter_name in getters:
                svc = getattr(api, getter_name)()
                self.assertIsNotNone(svc, f"{getter_name} returned None")


if __name__ == "__main__":
    unittest.main()
