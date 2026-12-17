"""Unit tests for TemplateService, DocsService, DiagnosticsService, MediaToolsService, and TempStorageService."""

import json
import os
import tempfile
import time
import types
import unittest
from pathlib import Path

from services.diagnostics_service import DiagnosticsService
from services.docs_service import DocsService
from services.logging_service import LoggingService
from services.media_tools_service import MediaToolsService
from services.temp_storage_service import TempStorageService
from services.template_service import TemplateService
from tests.helpers import PYXIS_ROOT, make_minimal_graph


class TestTemplateDocsDiagnosticsServices(unittest.TestCase):
    """Verify templates, docs, offline bug reports, FFmpeg tools, and temp cleanup."""

    def test_template_service_crud_and_import_export_in_sandbox(self):
        """Ensure TemplateService loads real system templates and manages user templates in sandbox."""
        with tempfile.TemporaryDirectory(prefix="pyxis_tpl_test_") as tmp_dir:
            svc = TemplateService(
                system_templates_dir=str(PYXIS_ROOT / "templates"),
                user_data_dir_provider=lambda: tmp_dir,
                aegisub_version="test-3.4",
            )
            initial_list = svc.list_templates()
            self.assertIsInstance(initial_list, list)

            graph = make_minimal_graph()
            meta = svc.save_template("My Effect", "Test comment", graph)
            tpl_id = meta["template_id"]
            self.assertEqual(meta["name"], "My Effect")

            loaded = svc.load_template(tpl_id)
            self.assertEqual(loaded["metadata"]["template_id"], tpl_id)
            self.assertEqual(len(loaded["graph"]["nodes"]), 1)

            fav = svc.toggle_favorite(tpl_id)
            self.assertTrue(fav)

            export_path = Path(tmp_dir) / "exported_tpl.json"
            self.assertTrue(svc.export_template_to_path(tpl_id, str(export_path)))
            self.assertTrue(export_path.is_file())

            payload_path = Path(tmp_dir) / "external_save.json"
            ext_meta = svc.save_template_payload_to_path(graph, str(payload_path))
            self.assertIsNotNone(ext_meta)
            self.assertTrue(ext_meta["template_id"].startswith("external_"))
            self.assertTrue(payload_path.is_file())

            imported_meta = svc.import_template_from_path(str(payload_path))
            self.assertIsNotNone(imported_meta)
            self.assertNotEqual(imported_meta["template_id"], ext_meta["template_id"])

            self.assertTrue(svc.delete_template(tpl_id))
            self.assertTrue(svc.delete_template(imported_meta["template_id"]))

    def test_docs_service_real_docs_and_bom_resilience(self):
        """Ensure DocsService indexes real docs/ chapters, node sections, and images."""
        docs_root = PYXIS_ROOT / "docs"
        svc = DocsService(docs_root_dir=str(docs_root))

        toc_es = svc.get_docs_toc("es")
        self.assertTrue(toc_es["success"])
        self.assertGreaterEqual(len(toc_es["toc"]), 10)

        toc_en = svc.get_docs_toc("en")
        self.assertTrue(toc_en["success"])
        self.assertEqual(len(toc_en["toc"]), len(toc_es["toc"]))

        chapter = svc.get_doc_chapter("03 Basics.md", "en")
        self.assertTrue(chapter["success"])
        self.assertTrue(chapter["content"].startswith("# "))

        node_doc = svc.get_node_doc("System/Output", "en")
        self.assertTrue(node_doc["success"])
        self.assertTrue(node_doc["found"])
        self.assertIn("System/Output", node_doc["content"])

        img_dir = docs_root / "img"
        pngs = sorted(img_dir.glob("*.png")) if img_dir.is_dir() else []
        if pngs:
            img_res = svc.get_doc_image(pngs[0].name)
            self.assertTrue(img_res["success"])
            self.assertTrue(img_res["data_url"].startswith("data:image/png;base64,"))

        missing_img = svc.get_doc_image("__nonexistent_asset__.png")
        self.assertFalse(missing_img["success"])

    def test_diagnostics_service_offline_submit_and_cooldown(self):
        """Ensure DiagnosticsService validates, sends via mock transport, and enforces cooldown."""
        sent_requests = []
        fake_clock = [100.0]

        def fake_transport(url, data, headers, timeout):
            sent_requests.append((url, json.loads(data.decode("utf-8")), headers, timeout))
            return 200, json.dumps({"success": True})

        svc = DiagnosticsService(
            logging_service=LoggingService(),
            aegisub_version_provider=lambda: "3.4.2",
            worker_url="https://example.invalid/report",
            transport_fn=fake_transport,
            time_fn=lambda: fake_clock[0],
        )

        bad_res = svc.send_bug_report({"intent": "", "failure": "x"})
        self.assertFalse(bad_res["success"])

        ok_res = svc.send_bug_report({"intent": "Render line", "failure": "Crash", "resolution": "1080p"})
        self.assertTrue(ok_res["success"])
        self.assertEqual(len(sent_requests), 1)
        self.assertEqual(sent_requests[0][1]["diagnostics"]["aegisub"], "3.4.2")
        self.assertIn("X-Pyxis-Client-Auth", sent_requests[0][2])

        # Immediate second submission triggers 15-second cooldown
        fake_clock[0] = 105.0
        cooldown_res = svc.send_bug_report({"intent": "Again", "failure": "Same"})
        self.assertFalse(cooldown_res["success"])
        self.assertTrue(cooldown_res.get("cooldown"))

        # After cooldown expires, submission succeeds
        fake_clock[0] = 120.0
        ok_res_2 = svc.send_bug_report({"intent": "Again", "failure": "Same"})
        self.assertTrue(ok_res_2["success"])
        self.assertEqual(len(sent_requests), 2)

    def test_media_tools_service_with_mock_downloader(self):
        """Ensure MediaToolsService wraps status, download trigger, and progress."""
        started = []
        fake_dl = types.SimpleNamespace(
            check_ffmpeg_availability=lambda: {"available": True, "path": "ffmpeg"},
            start_download=lambda: started.append(True),
            get_download_state=lambda: {"status": "done", "progress": 100},
        )
        svc = MediaToolsService(downloader=fake_dl)
        self.assertEqual(svc.check_ffmpeg_status(), {"available": True, "path": "ffmpeg"})
        self.assertEqual(svc.start_ffmpeg_download(), {"success": True})
        self.assertEqual(started, [True])
        self.assertEqual(svc.get_ffmpeg_download_progress(), {"status": "done", "progress": 100})

    def test_temp_storage_service_cleanup_in_sandbox(self):
        """Ensure TempStorageService removes expired/forced temp files and keeps active bg media."""
        with tempfile.TemporaryDirectory(prefix="pyxis_temp_test_") as tmp_dir:
            svc = TempStorageService(user_data_dir_provider=lambda: tmp_dir)
            temp_dir = Path(svc.get_temp_dir())
            self.assertTrue(temp_dir.is_dir())

            temp_cache = Path(tmp_dir) / "temp_cache"
            bg_media = Path(tmp_dir) / "bg_media"
            temp_cache.mkdir(parents=True, exist_ok=True)
            bg_media.mkdir(parents=True, exist_ok=True)

            old_cache = temp_cache / "old.dat"
            old_cache.write_bytes(b"12345")
            old_ts = time.time() - (100 * 3600)
            os.utime(old_cache, (old_ts, old_ts))

            preview_bg = bg_media / "preview_bg_1.mp4"
            preview_bg.write_bytes(b"123456")
            os.utime(preview_bg, (old_ts, old_ts))

            active_bg = bg_media / "bg_video.mp4"
            active_bg.write_bytes(b"keep-me")
            os.utime(active_bg, (old_ts, old_ts))

            summary = svc.cleanup_temp_files(max_age_hours=72, force_all=False)
            self.assertEqual(summary["cleaned_files"], 2)
            self.assertEqual(summary["freed_bytes"], 11)
            self.assertFalse(old_cache.exists())
            self.assertFalse(preview_bg.exists())
            self.assertTrue(active_bg.exists())

    def test_no_gui_imports_in_t03_services(self):
        """Ensure template, docs, and diagnostics service modules remain pure Python without webview or tkinter."""
        src_dir = PYXIS_ROOT / "src"
        for rel in (
            "services/template_service.py",
            "services/docs_service.py",
            "services/diagnostics_service.py",
            "services/media_tools_service.py",
            "services/temp_storage_service.py",
        ):
            content = (src_dir / rel).read_text(encoding="utf-8")
            self.assertNotIn("import webview", content)
            self.assertNotIn("import tkinter", content)


if __name__ == "__main__":
    unittest.main()
