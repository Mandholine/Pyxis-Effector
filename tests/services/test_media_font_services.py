"""Unit tests for MediaPipelineService and FontPreviewService."""

import io
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from services.font_preview_service import FontPreviewService
from services.media_pipeline_service import MediaPipelineService
from tests.helpers import FakeEventSink


class MediaPipelineServiceTests(unittest.TestCase):
    """Covers codec compatibility checks, path resolution, FFmpeg probing, progress events, and cache."""

    def test_audio_codec_compatibility_matrix(self):
        compatible = ["AAC", "HE-AAC", "MP3", "OPUS", "VORBIS", "FLAC", "PCM_S16LE", "NO AUDIO", "DUMMY", ""]
        for codec in compatible:
            self.assertTrue(MediaPipelineService.is_browser_compatible_audio_codec(codec), f"Expected compatible: {codec}")

        incompatible = ["AC3", "EAC3", "DTS", "TRUEHD", "MP2", "AAC_LATM", "WMAV2"]
        for codec in incompatible:
            self.assertFalse(
                MediaPipelineService.is_browser_compatible_audio_codec(codec), f"Expected incompatible: {codec}"
            )

    def test_video_track_compatibility_checks_extension_and_codec(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            mp4_file = os.path.join(tmpdir, "sample.mp4")
            avi_file = os.path.join(tmpdir, "sample.avi")
            with open(mp4_file, "wb") as f:
                f.write(b"0" * 16)
            with open(avi_file, "wb") as f:
                f.write(b"0" * 16)

            self.assertTrue(MediaPipelineService.is_browser_compatible_video_track(mp4_file, {"video_codec": "H.264"}))
            self.assertTrue(MediaPipelineService.is_browser_compatible_video_track(mp4_file, {"video_codec": "VP9"}))
            self.assertFalse(
                MediaPipelineService.is_browser_compatible_video_track(mp4_file, {"video_codec": "MPEG2VIDEO"})
            )
            self.assertFalse(MediaPipelineService.is_browser_compatible_video_track(avi_file, {"video_codec": "H.264"}))
            self.assertFalse(MediaPipelineService.is_browser_compatible_video_track(os.path.join(tmpdir, "missing.mp4")))

    def test_is_valid_mp4_and_clean_media_path(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            valid_mp4 = os.path.join(tmpdir, "valid.mp4")
            corrupt_mp4 = os.path.join(tmpdir, "corrupt.mp4")
            ass_dir = os.path.join(tmpdir, "sub")
            os.makedirs(ass_dir, exist_ok=True)
            ass_path = os.path.join(ass_dir, "episode.ass")
            rel_mkv = os.path.join(ass_dir, "episode.mkv")
            with open(valid_mp4, "wb") as f:
                f.write(b"\x00\x00\x00\x18ftypisom" + b"\x00" * 100 + b"moov" + b"\x00" * 40)
            with open(corrupt_mp4, "wb") as f:
                f.write(b"tiny")
            with open(ass_path, "w", encoding="utf-8") as f:
                f.write("[Script Info]\n")
            with open(rel_mkv, "wb") as f:
                f.write(b"mkv")

            self.assertTrue(MediaPipelineService.is_valid_mp4(valid_mp4))
            self.assertFalse(MediaPipelineService.is_valid_mp4(corrupt_mp4))

            self.assertEqual(
                MediaPipelineService.clean_and_resolve_media_path('"?video:episode.mkv"', script_file=ass_path),
                os.path.abspath(rel_mkv),
            )
            self.assertIsNone(MediaPipelineService.clean_and_resolve_media_path("?dummy:23.976:100:1280:720:0:0:0:"))

    def test_probe_media_metadata_parses_ffmpeg_stderr_and_caches(self):
        ffmpeg_stderr = (
            "Duration: 00:01:30.50, start: 0.000000, bitrate: 2500 kb/s\n"
            "Stream #0:0(und): Video: h264 (High), yuv420p, 1920x1080 [SAR 1:1 DAR 16:9], 23.98 fps, 23.98 tbr\n"
            "Stream #0:1(jpn): Audio: ac3, 48000 Hz, stereo, fltp, 192 kb/s\n"
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            video_file = os.path.join(tmpdir, "clip.mkv")
            with open(video_file, "wb") as f:
                f.write(b"data")

            sink = FakeEventSink()
            svc = MediaPipelineService(
                event_sink=sink,
                user_data_dir_provider=lambda: tmpdir,
                daemon_port_provider=lambda: 28755,
            )
            fake_proc = SimpleNamespace(stderr=ffmpeg_stderr, stdout="", returncode=1)
            with mock.patch("services.media_pipeline_service.subprocess.run", return_value=fake_proc) as run_mock:
                meta1 = svc.probe_media_metadata(video_file=video_file)
                meta2 = svc.probe_media_metadata(video_file=video_file)

            self.assertEqual(run_mock.call_count, 1)
            self.assertEqual(meta1["video_codec"], "H.264")
            self.assertEqual(meta1["resolution"], "1920x1080")
            self.assertAlmostEqual(meta1["fps"], 23.98, places=2)
            self.assertEqual(meta1["audio_codec"], "AC3")
            self.assertEqual(meta1["audio_hz"], 48000)
            self.assertEqual(meta1["audio_channels"], "Stereo")
            self.assertEqual(meta1["bitrate_str"], "2.5 Mb/s")
            self.assertEqual(meta1["duration"], "01:30")
            self.assertEqual(meta1, meta2)
            self.assertIn(":28755/media_file?path=", svc.build_media_file_url(video_file))

    def test_execute_ffmpeg_with_progress_emits_preview_events(self):
        sink = FakeEventSink()
        with tempfile.TemporaryDirectory() as tmpdir:
            svc = MediaPipelineService(event_sink=sink, user_data_dir_provider=lambda: tmpdir)
            out_tmp = os.path.join(tmpdir, "tmp_out.mp4")

            fake_proc = mock.MagicMock()
            fake_proc.stdout = io.StringIO("speed=12.5x\nout_time_us=5000000\nprogress=continue\nprogress=end\n")
            fake_proc.stderr = io.StringIO("")
            fake_proc.returncode = 0
            fake_proc.wait.return_value = 0

            with mock.patch("services.media_pipeline_service.subprocess.Popen", return_value=fake_proc):
                rc, stderr_out = svc.execute_ffmpeg_with_progress(["ffmpeg", "-i", "in.mkv"], 10.0, out_tmp)

            self.assertEqual(rc, 0)
            self.assertEqual(stderr_out, "")
            progress_events = [p for name, p in sink.events if name == "preview.progress"]
            self.assertIn({"percent": 50, "speed": "12.5x"}, progress_events)
            self.assertIn({"percent": 100, "speed": "12.5x"}, progress_events)

    def test_ensure_browser_compatible_media_remuxes_ac3_and_caches(self):
        sink = FakeEventSink()
        with tempfile.TemporaryDirectory() as tmpdir:
            video_file = os.path.join(tmpdir, "movie.mkv")
            with open(video_file, "wb") as f:
                f.write(b"mkv-payload")

            svc = MediaPipelineService(event_sink=sink, user_data_dir_provider=lambda: tmpdir)

            def _fake_exec(cmd, total_dur_sec, temp_output):
                os.makedirs(os.path.dirname(temp_output), exist_ok=True)
                with open(temp_output, "wb") as out_f:
                    out_f.write(b"\x00\x00\x00\x18ftypisom" + b"\x00" * 100 + b"moov" + b"\x00" * 40)
                return (0, "")

            with mock.patch.object(svc, "find_ffmpeg", return_value=video_file), mock.patch.object(
                svc, "execute_ffmpeg_with_progress", side_effect=_fake_exec
            ) as exec_mock:
                res1 = svc.ensure_browser_compatible_media(
                    video_file=video_file,
                    media_meta={"audio_codec": "AC3", "duration_sec": 12.0},
                )
                res2 = svc.ensure_browser_compatible_media(
                    video_file=video_file,
                    media_meta={"audio_codec": "AC3", "duration_sec": 12.0},
                )

            self.assertEqual(exec_mock.call_count, 1)
            self.assertTrue(res1.endswith(".mp4"))
            self.assertEqual(res1, res2)
            loading_events = [p for name, p in sink.events if name == "preview.loading"]
            self.assertTrue(any(ev.get("is_loading") is True for ev in loading_events))

    def test_t06_services_contain_zero_ui_imports(self):
        services_dir = Path(__file__).resolve().parents[2] / "PyxisNodes" / "src" / "services"
        for fname in ("font_preview_service.py", "media_pipeline_service.py"):
            content = (services_dir / fname).read_text(encoding="utf-8")
            self.assertNotIn("import webview", content)
            self.assertNotIn("import tkinter", content)


class FontPreviewServiceTests(unittest.TestCase):
    """Covers preview font map generation, MIME typing, caching, and invalidation."""

    def test_resolve_preview_fonts_from_info_caches_and_invalidates(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            font_path = os.path.join(tmpdir, "CustomFont.ttf")
            with open(font_path, "wb") as f:
                f.write(b"TTF_HEADER")

            current_hash = ["hash_v1"]
            svc = FontPreviewService(
                user_data_dir_provider=lambda: tmpdir,
                media_url_builder=lambda path, ts=None: f"http://127.0.0.1:28723/media_file?path={path}&t={ts}",
                preview_info_provider=lambda source="base": {
                    "source": source,
                    "font_name": "Custom Font",
                    "styles": {"Default": {"Fontname": "Custom Font"}},
                },
                preview_base_hash_provider=lambda: current_hash[0],
            )

            with mock.patch.object(svc, "find_font_file", return_value=font_path) as finder_mock:
                fmap1, fhash1 = svc.resolve_preview_fonts_from_info(
                    {"styles": {"Default": {"Fontname": "Custom Font"}}, "font_name": "Custom Font"},
                    source="base",
                )
                fmap2 = svc.get_preview_fonts_map(source="base")
                self.assertEqual(finder_mock.call_count, 1)
                self.assertEqual(fhash1, "base:hash_v1")
                self.assertIn("custom font", fmap1)
                self.assertIn("customfont", fmap1)
                self.assertEqual(fmap1["Custom Font"]["mime"], "font/ttf")
                self.assertIn("/media_file?path=", fmap1["Custom Font"]["http_url"])
                self.assertEqual(fmap1, fmap2)

                svc.invalidate_cache("base")
                svc.get_preview_fonts_map(source="base")
                self.assertEqual(finder_mock.call_count, 2)


if __name__ == "__main__":
    unittest.main()
