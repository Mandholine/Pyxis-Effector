"""Unit tests for AssetPreviewService and ScriptValidationService."""

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from services.asset_preview_service import AssetPreviewService
from services.script_validation_service import ScriptValidationService
from tests.helpers import PYXIS_ROOT


class TestAssetAndScriptServices(unittest.TestCase):
    """Verify data URL encoding, image tracing, pixel sampling, animation preview, and script syntax checks."""

    def test_asset_preview_data_url_trace_sample_and_animation(self):
        """Ensure AssetPreviewService handles synthetic PNGs and Animation shape lists in sandbox."""
        with tempfile.TemporaryDirectory(prefix="pyxis_asset_test_") as tmp_dir:
            tmp_path = Path(tmp_dir)
            img_path = tmp_path / "square.png"
            img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
            for y in range(8, 24):
                for x in range(8, 24):
                    img.putpixel((x, y), (255, 80, 40, 255))
            img.save(img_path, "PNG")

            svc = AssetPreviewService()

            data_url = svc.get_image_file_data_url(str(img_path))
            self.assertTrue(data_url.startswith("data:image/png;base64,"))
            self.assertEqual(svc.get_image_file_data_url(str(tmp_path / "missing.png")), "")

            sampled = svc.sample_pixels_api(
                {"image_path": str(img_path), "step": "2", "alpha_threshold": "128"}
            )
            self.assertGreater(sampled["total_pixels"], 0)
            self.assertGreater(len(sampled["pixels_points"]), 0)
            self.assertEqual(sampled["img_width"], 32)
            self.assertEqual(sampled["img_height"], 32)

            traced = svc.trace_image_api(
                {"image_path": str(img_path), "mode": "potrace", "threshold": "128"}
            )
            self.assertIn("shape", traced)

            anim = svc.preview_animation_api(
                {"frames": "m 0 0 l 10 0 10 10 0 10; m 0 0 l 20 0 20 20 0 20", "anchor": "relative"}
            )
            self.assertEqual(anim["total_frames"], 2)
            self.assertEqual(len(anim["frames"]), 2)

    def test_script_validation_service_python_and_lua(self):
        """Ensure ScriptValidationService validates valid/invalid Python and Lua with Pyxis unit shorthands."""
        svc = ScriptValidationService()

        self.assertEqual(svc.validate_script_syntax("", "Python"), {"valid": True, "error": None})
        self.assertEqual(
            svc.validate_script_syntax("result = 40ms + 10Line", "Python"),
            {"valid": True, "error": None},
        )
        py_bad = svc.validate_script_syntax("if True\n    x = 1", "Python")
        self.assertFalse(py_bad["valid"])
        self.assertIn("SyntaxError", py_bad["error"])

        lua_ok = svc.validate_script_syntax("local x = 10f + 5r + 40li\nreturn x", "Lua")
        self.assertTrue(lua_ok["valid"])

        try:
            import lupa  # noqa: F401
            has_lupa = True
        except ImportError:
            has_lupa = False

        if has_lupa:
            lua_bad = svc.validate_script_syntax("local x =\nreturn x", "Lua")
            self.assertFalse(lua_bad["valid"])
            self.assertIn("Lua Error", lua_bad["error"])

    def test_no_gui_imports_in_t05_services(self):
        """Ensure asset_preview_service and script_validation_service do not import GUI libs."""
        src_dir = PYXIS_ROOT / "src"
        for rel in (
            "services/asset_preview_service.py",
            "services/script_validation_service.py",
        ):
            content = (src_dir / rel).read_text(encoding="utf-8")
            self.assertNotIn("import webview", content)
            self.assertNotIn("import tkinter", content)


if __name__ == "__main__":
    unittest.main()
