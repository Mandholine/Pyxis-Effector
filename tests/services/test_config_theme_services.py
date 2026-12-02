"""Unit tests for ConfigService, ThemeService, MediaBackgroundService, and CodeTemplateService."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from services.code_template_service import CodeTemplateService
from services.config_service import (
    ConfigService,
    _compute_next_ui_zoom,
    _normalize_ui_zoom,
    _to_int_or_default,
)
from services.media_background_service import MediaBackgroundService
from services.theme_service import ThemeService
from tests.helpers import FakeEventSink


class TestConfigThemeMediaCodeServices(unittest.TestCase):
    """Verify roundtrip persistence, zoom events, theme CRUD, bg media, and code templates."""

    def test_zoom_and_int_helpers(self):
        """Ensure zoom clamping, stepping, and integer coercion behave deterministically."""
        self.assertEqual(_normalize_ui_zoom(None), 1.0)
        self.assertEqual(_normalize_ui_zoom(True), 1.0)
        self.assertEqual(_normalize_ui_zoom("bad"), 1.0)
        self.assertEqual(_normalize_ui_zoom(0.1), 0.5)
        self.assertEqual(_normalize_ui_zoom(5.0), 2.5)
        self.assertEqual(_compute_next_ui_zoom(1.0, 1), 1.1)
        self.assertEqual(_compute_next_ui_zoom(1.0, -1), 0.9)
        self.assertEqual(_compute_next_ui_zoom(1.5, 0), 1.0)
        self.assertEqual(_to_int_or_default(" 42 "), 42)
        self.assertEqual(_to_int_or_default("3.9"), 3)
        self.assertIsNone(_to_int_or_default("", None))
        self.assertEqual(_to_int_or_default("nope", 7), 7)

    def test_config_service_roundtrip_and_zoom_event_emission(self):
        """Ensure ConfigService persists user_config.json and emits ui.zoom via IEventSink."""
        with tempfile.TemporaryDirectory(prefix="pyxis_cfg_test_") as tmp_dir:
            sink = FakeEventSink()
            daemon_states = []
            cfg_svc = ConfigService(
                event_sink=sink,
                user_data_dir_provider=lambda: tmp_dir,
                on_daemon_mode_changed=lambda flag: daemon_states.append(flag),
            )

            initial = cfg_svc.get_user_config()
            self.assertEqual(initial["theme"], "teal")
            self.assertEqual(initial["ui_zoom"], 1.0)

            res_zoom = cfg_svc.set_ui_zoom(1.25)
            self.assertEqual(res_zoom, {"success": True, "ui_zoom": 1.25})
            self.assertEqual(sink.events[-1], ("ui.zoom", {"zoom": 1.25}))

            res_step = cfg_svc.step_ui_zoom(1)
            self.assertEqual(res_step, {"success": True, "ui_zoom": 1.5})
            self.assertEqual(sink.events[-1], ("ui.zoom", {"zoom": 1.5}))

            self.assertTrue(
                cfg_svc.save_user_config({"theme": "crimson", "daemon_mode": False, "language": "en"})
            )
            self.assertEqual(daemon_states[-1], False)

            reloaded_svc = ConfigService(user_data_dir_provider=lambda: tmp_dir)
            reloaded = reloaded_svc.get_user_config()
            self.assertEqual(reloaded["theme"], "crimson")
            self.assertEqual(reloaded["language"], "en")
            self.assertEqual(reloaded["daemon_mode"], False)
            self.assertEqual(reloaded["ui_zoom"], 1.5)

    def test_theme_service_crud_and_import_export_in_sandbox(self):
        """Ensure ThemeService supports save, batch save, list, delete, export, and import."""
        with tempfile.TemporaryDirectory(prefix="pyxis_theme_test_") as tmp_dir:
            svc = ThemeService(user_data_dir_provider=lambda: tmp_dir)
            self.assertEqual(svc.get_custom_themes(), {})

            theme_a = {"id": "custom_a", "name": "Aurora", "canvasBg": "#101018"}
            self.assertTrue(svc.save_custom_theme(theme_a))
            loaded = svc.get_custom_themes()
            self.assertIn("custom_a", loaded)
            self.assertTrue(loaded["custom_a"]["isCustom"])

            export_path = Path(tmp_dir) / "exported" / "aurora.json"
            exp_res = svc.export_theme_to_path(theme_a, str(export_path))
            self.assertTrue(exp_res["success"])
            self.assertTrue(export_path.is_file())

            self.assertTrue(svc.delete_custom_theme("custom_a"))
            self.assertNotIn("custom_a", svc.get_custom_themes())

            # Import back without an id to verify fallback ID assignment
            raw_import = {"name": "Imported Theme", "categories": {"Basics": "#4B4B4B"}}
            import_file = Path(tmp_dir) / "import_me.json"
            import_file.write_text(json.dumps(raw_import), encoding="utf-8")

            imp_res = svc.import_theme_from_path(str(import_file))
            self.assertTrue(imp_res["success"])
            self.assertTrue(imp_res["theme"]["isCustom"])
            self.assertTrue(imp_res["theme"]["id"].startswith("imported_"))
            self.assertIn(imp_res["theme"]["id"], svc.get_custom_themes())

            cancel_res = svc.import_theme_from_path(None)
            self.assertEqual(cancel_res, {"success": False, "cancelled": True})

    def test_media_background_service_image_apply_and_purge(self):
        """Ensure MediaBackgroundService optimizes images, reports metadata, and purges bad MP4s."""
        with tempfile.TemporaryDirectory(prefix="pyxis_bg_test_") as tmp_dir:
            svc = MediaBackgroundService(user_data_dir_provider=lambda: tmp_dir)

            src_img = Path(tmp_dir) / "source.png"
            Image.new("RGB", (64, 64), color=(20, 120, 200)).save(src_img, "PNG")

            apply_res = svc.apply_bg_media_from_path(str(src_img))
            self.assertTrue(apply_res["success"])
            self.assertEqual(apply_res["media_type"], "image")
            self.assertTrue(apply_res["has_bg"])
            self.assertTrue(apply_res["data_url"].startswith("data:image/"))

            info = svc.get_bg_media_data()
            self.assertTrue(info["has_bg"])
            self.assertEqual(info["media_type"], "image")
            self.assertEqual(svc.get_bg_image_data(), info["data_url"])

            # Create a corrupted mp4 and verify purge removes it
            bg_media_dir = Path(svc._get_bg_media_dir())
            corrupt_mp4 = bg_media_dir / "bad.mp4"
            corrupt_mp4.write_bytes(b"not-an-mp4")
            svc._purge_corrupted_bg_media()
            self.assertFalse(corrupt_mp4.exists())

            # Clear media via clear_bg_media and save_user_config(no_bg=True)
            svc.clear_bg_media()
            self.assertFalse((Path(tmp_dir) / "bg_image.webp").exists())

    def test_code_template_service_roundtrip(self):
        """Ensure CodeTemplateService persists and reloads code templates in sandbox."""
        with tempfile.TemporaryDirectory(prefix="pyxis_codetpl_test_") as tmp_dir:
            svc = CodeTemplateService(user_data_dir_provider=lambda: tmp_dir)
            self.assertEqual(svc.get_code_templates(), {})

            payload = {"fade_in": {"language": "Python", "code": "result = 1"}}
            self.assertTrue(svc.save_code_templates(payload))
            self.assertEqual(svc.get_code_templates(), payload)

    def test_no_gui_imports_in_t02_services(self):
        """Ensure configuration and theme service modules remain pure Python without webview or tkinter."""
        src_dir = Path(__file__).resolve().parents[2] / "PyxisNodes" / "src"
        for rel in (
            "services/config_service.py",
            "services/media_background_service.py",
            "services/theme_service.py",
            "services/code_template_service.py",
        ):
            content = (src_dir / rel).read_text(encoding="utf-8")
            self.assertNotIn("import webview", content)
            self.assertNotIn("import tkinter", content)


if __name__ == "__main__":
    unittest.main()
