"""
Unit tests for Previewer source-switching optimisations in MediaPipelineService:
- Atomic `get_preview_source_bundle` method (single `get_preview_info` evaluation,
  font-hash deduplication, unified audio bypass).
- `(abspath, mtime_ns, size)` stat fast-path in `load_and_cache_aegisub_source`.
- Idempotent, lock-safe `prewarm_aegisub_preview` and cache invalidation reset.
"""

import os
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

SRC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "PyxisNodes", "src"))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from services.font_preview_service import FontPreviewService
from services.media_pipeline_service import MediaPipelineService


SAMPLE_ASS = """[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,48,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,2,10,10,10,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:03.00,Default,,0,0,0,,Hello Pyxis
"""


class TestPreviewSourceSwitchingOptimisations(unittest.TestCase):
    """Verify atomic bundle, stat fast-path, and prewarm guarantees."""

    @staticmethod
    def _resolve_initial_ass(info, _source):
        path = (info or {}).get("path")
        if path and os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as fp:
                return fp.read()
        return ""

    def _make_media_service(self, temp_ass_path=None, fonts_service=None):
        return MediaPipelineService(
            temp_ass_provider=lambda: temp_ass_path,
            font_preview_service=fonts_service,
            resolve_initial_ass_fn=self._resolve_initial_ass,
        )

    def test_get_preview_source_bundle_single_info_and_font_dedup(self):
        """Bundle resolves get_preview_info once, skips unified audio, and omits unchanged fonts_map."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            video_file = os.path.join(tmp_dir, "clip.mp4")
            ass_file = os.path.join(tmp_dir, "sub.ass")
            with open(video_file, "wb") as fp:
                fp.write(b"fake-mp4-header")
            with open(ass_file, "w", encoding="utf-8") as fp:
                fp.write(SAMPLE_ASS)

            fonts_service = FontPreviewService(aegisub_hash_provider=lambda: "abc123hash")
            fonts_service._cached_fonts_map = {
                "aegisub:abc123hash": {"arial": {"http_url": "http://127.0.0.1/f/arial.ttf", "path": "arial.ttf", "mime": "font/ttf"}}
            }
            media = self._make_media_service(temp_ass_path=ass_file, fonts_service=fonts_service)

            fake_info = {
                "source": "aegisub",
                "has_aegisub": True,
                "path": ass_file,
                "res_x": 1280,
                "res_y": 720,
                "real_video_file": video_file,
                "real_audio_file": video_file,
                "media_meta": {"video_codec": "h264", "audio_codec": "aac"},
            }

            info_calls = []

            def fake_get_preview_info(source="base", target_output_id=None, payload=None):
                info_calls.append((source, target_output_id))
                return fake_info

            with patch.object(media, "get_preview_info", side_effect=fake_get_preview_info), \
                 patch.object(media, "ensure_browser_compatible_media", return_value=video_file), \
                 patch.object(media, "build_media_file_url", return_value="http://127.0.0.1/media/clip.mp4"):
                bundle1 = media.get_preview_source_bundle(source="aegisub", last_fonts_hash=None)
                self.assertEqual(len(info_calls), 1)
                self.assertEqual(bundle1["video_url"], "http://127.0.0.1/media/clip.mp4")
                self.assertEqual(bundle1["audio_url"], "")
                self.assertEqual(bundle1["fonts_hash"], "aegisub:abc123hash")
                self.assertIsNotNone(bundle1["fonts_map"])
                self.assertIn("PlayResX: 1280", bundle1["base_ass"])

                bundle2 = media.get_preview_source_bundle(source="aegisub", last_fonts_hash="aegisub:abc123hash")
                self.assertEqual(len(info_calls), 2)
                self.assertIsNone(bundle2["fonts_map"])
                self.assertEqual(bundle2["fonts_hash"], "aegisub:abc123hash")

    def test_aegisub_stat_fast_path_and_invalidation(self):
        """Unchanged stat returns cached info without re-parsing; content change invalidates cleanly."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            ass_file = os.path.join(tmp_dir, "active.ass")
            with open(ass_file, "w", encoding="utf-8") as fp:
                fp.write(SAMPLE_ASS)

            media = self._make_media_service(temp_ass_path=ass_file)
            with patch.object(media, "probe_media_metadata", return_value={"video_codec": "DUMMY", "audio_codec": ""}) as probe_mock:
                info1 = media.load_and_cache_aegisub_source()
                self.assertTrue(info1["has_aegisub"])
                self.assertEqual(probe_mock.call_count, 1)

                with patch("hashlib.sha256", side_effect=AssertionError("sha256 must not run when stat matches")):
                    info2 = media.load_and_cache_aegisub_source()
                self.assertIs(info2, info1)
                self.assertEqual(probe_mock.call_count, 1)

                # Modify file size and mtime
                with open(ass_file, "w", encoding="utf-8") as fp:
                    fp.write(SAMPLE_ASS + "Dialogue: 0,0:00:04.00,0:00:05.00,Default,,0,0,0,,Second\n")
                info3 = media.load_and_cache_aegisub_source()
                self.assertEqual(len(info3["dialogues"]), 2)

    def test_prewarm_idempotent_and_reset_on_invalidate(self):
        """prewarm_aegisub_preview runs once per stat key and re-arms on invalidate_aegisub_cache."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            ass_file = os.path.join(tmp_dir, "active.ass")
            with open(ass_file, "w", encoding="utf-8") as fp:
                fp.write(SAMPLE_ASS)

            media = self._make_media_service(temp_ass_path=ass_file)
            done_event = threading.Event()
            calls = []

            def fake_load(*args, **kwargs):
                calls.append(1)
                done_event.set()
                return {"has_aegisub": True}

            with patch.object(media, "load_and_cache_aegisub_source", side_effect=fake_load):
                self.assertTrue(media.prewarm_aegisub_preview())
                self.assertTrue(done_event.wait(timeout=2.0))
                self.assertFalse(media.prewarm_aegisub_preview())
                self.assertEqual(len(calls), 1)

                media.invalidate_aegisub_cache()
                done_event.clear()
                self.assertTrue(media.prewarm_aegisub_preview())
                self.assertTrue(done_event.wait(timeout=2.0))
                self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
