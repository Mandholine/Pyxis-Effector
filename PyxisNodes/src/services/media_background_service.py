"""Background media (image and video) storage, optimization, and metadata service."""

import base64
import io
import json
import mimetypes
import os
import shutil
import subprocess
import sys
import time
import urllib.parse
from typing import Any, Callable, Dict, List, Optional, Tuple

from infrastructure.paths import PYXIS_ROOT_DIR, SRC_DIR, UI_DIR, get_bin_path, get_user_data_dir

try:
    from version import PYXIS_CLIENT_AUTH
except ImportError:
    PYXIS_CLIENT_AUTH = "pyxis-beta-1.1.8-client"


_BG_VIDEO_EXTENSIONS = (".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v")


class MediaBackgroundService:
    """Service managing user background media assets, posters, and optimization."""

    def __init__(
        self,
        user_data_dir_provider: Callable[[], str] = get_user_data_dir,
        config_path_provider: Optional[Callable[[], str]] = None,
        media_url_builder: Optional[Callable[[str, Optional[int]], str]] = None,
        ffmpeg_finder: Optional[Callable[[], str]] = None,
        h264_args_provider: Optional[Callable[[str, str], Tuple[str, List[str]]]] = None,
        is_valid_mp4_fn: Optional[Callable[[str], bool]] = None,
    ) -> None:
        """Initialize background media service with injectable media and path helpers."""
        self._user_data_dir_provider = user_data_dir_provider
        self._config_path_provider = config_path_provider
        self._media_url_builder = media_url_builder
        self._ffmpeg_finder = ffmpeg_finder
        self._h264_args_provider = h264_args_provider
        self._is_valid_mp4_fn = is_valid_mp4_fn

    def _get_config_path(self) -> str:
        """Resolve the user configuration file path."""
        if self._config_path_provider is not None:
            return self._config_path_provider()
        pyxis_config_dir = self._user_data_dir_provider()
        os.makedirs(pyxis_config_dir, exist_ok=True)
        return os.path.join(pyxis_config_dir, "user_config.json")

    def _get_bg_media_dir(self) -> str:
        """Resolve and create the directory storing background video and poster assets."""
        bg_media_dir = os.path.join(self._user_data_dir_provider(), "bg_media")
        os.makedirs(bg_media_dir, exist_ok=True)
        return bg_media_dir

    def _get_audios_dir(self) -> str:
        """Resolve and create the directory storing cached browser-compatible audio assets."""
        audios_dir = os.path.join(self._user_data_dir_provider(), "audios")
        os.makedirs(audios_dir, exist_ok=True)
        return audios_dir

    def _get_bg_image_path(self) -> str:
        """Resolve the active background image path (preferring WebP over PNG)."""
        pyxis_config_dir = self._user_data_dir_provider()
        os.makedirs(pyxis_config_dir, exist_ok=True)
        webp_path = os.path.join(pyxis_config_dir, "bg_image.webp")
        png_path = os.path.join(pyxis_config_dir, "bg_image.png")
        if not os.path.exists(webp_path) and os.path.exists(png_path):
            return png_path
        return webp_path

    def _get_default_back_path(self) -> Optional[str]:
        """Locate the default bundled background image across candidate paths."""
        pyxis_config_dir = self._user_data_dir_provider()
        candidates = [
            os.path.join(UI_DIR, "default_back.webp"),
            os.path.join(SRC_DIR, "ui", "default_back.webp"),
            os.path.join(PYXIS_ROOT_DIR, "default_back.webp"),
            os.path.join(SRC_DIR, "default_back.webp"),
            os.path.join(pyxis_config_dir, "default_back.webp"),
        ]
        for candidate in candidates:
            if os.path.isfile(candidate):
                return candidate
        return None

    def _build_media_url(self, file_path: str, timestamp: Optional[int] = None) -> str:
        """Build a local media streaming URL using injected builder or default loopback port."""
        if self._media_url_builder is not None:
            return self._media_url_builder(file_path, timestamp)
        quoted_path = urllib.parse.quote(os.path.abspath(file_path))
        quoted_auth = urllib.parse.quote(PYXIS_CLIENT_AUTH)
        url = f"http://127.0.0.1:28723/media_file?path={quoted_path}&auth={quoted_auth}"
        if timestamp is not None:
            url += f"&t={timestamp}"
        return url

    def _find_ffmpeg_exe(self) -> str:
        """Resolve the FFmpeg executable path."""
        if self._ffmpeg_finder is not None:
            return self._ffmpeg_finder()
        return get_bin_path("ffmpeg")

    def _resolve_h264_encode_args(self, ffmpeg_exe: str) -> Tuple[str, List[str]]:
        """Resolve H.264 encoder arguments for background video transcoding."""
        if self._h264_args_provider is not None:
            return self._h264_args_provider(ffmpeg_exe, "bg")
        return "libx264", ["-c:v", "libx264", "-pix_fmt", "yuv420p"]

    @staticmethod
    def _default_is_valid_mp4(filepath: str) -> bool:
        """Validate that an MP4 container file contains ftyp/moov atoms."""
        if not filepath or not os.path.isfile(filepath):
            return False
        try:
            size = os.path.getsize(filepath)
            if size < 128:
                return False
            with open(filepath, "rb") as handle:
                header = handle.read(64)
                if b"ftyp" not in header and b"moov" not in header:
                    return False
                handle.seek(0)
                chunk_start = handle.read(min(size, 2 * 1024 * 1024))
                if b"moov" in chunk_start:
                    return True
                if size > 2 * 1024 * 1024:
                    handle.seek(max(0, size - 2 * 1024 * 1024))
                    chunk_end = handle.read(2 * 1024 * 1024)
                    if b"moov" in chunk_end:
                        return True
            return False
        except Exception:
            return False

    def clear_bg_media(self) -> None:
        """Delete any persisted background image, video, or poster files."""
        pyxis_config_dir = self._user_data_dir_provider()
        bg_media_dir = os.path.join(pyxis_config_dir, "bg_media")

        for filename in ("bg_image.webp", "bg_image.png"):
            path = os.path.join(pyxis_config_dir, filename)
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
        for ext in _BG_VIDEO_EXTENSIONS:
            path = os.path.join(bg_media_dir, f"bg_video{ext}")
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
        poster_path = os.path.join(bg_media_dir, "bg_poster.webp")
        if os.path.exists(poster_path):
            try:
                os.remove(poster_path)
            except OSError:
                pass

    def _get_bg_media_info(self) -> Dict[str, Any]:
        """Inspect and return metadata regarding active background video or image."""
        pyxis_config_dir = self._user_data_dir_provider()
        bg_media_dir = os.path.join(pyxis_config_dir, "bg_media")

        poster_path = os.path.join(bg_media_dir, "bg_poster.webp")
        active_video = None
        for ext in _BG_VIDEO_EXTENSIONS:
            candidate = os.path.join(bg_media_dir, f"bg_video{ext}")
            if os.path.exists(candidate):
                active_video = candidate
                break

        webp_path = os.path.join(pyxis_config_dir, "bg_image.webp")
        png_path = os.path.join(pyxis_config_dir, "bg_image.png")
        active_image = (
            webp_path
            if os.path.exists(webp_path)
            else (png_path if os.path.exists(png_path) else None)
        )

        if active_video:
            mtime = int(os.path.getmtime(active_video) * 1000) if os.path.exists(active_video) else 0
            v_url = self._build_media_url(active_video, mtime)
            p_mtime = int(os.path.getmtime(poster_path) * 1000) if os.path.exists(poster_path) else 0
            p_url = self._build_media_url(poster_path, p_mtime) if os.path.exists(poster_path) else ""
            return {
                "has_bg": True,
                "media_type": "video",
                "video_url": v_url,
                "poster_url": p_url,
                "data_url": "",
                "is_default": False,
            }

        if active_image:
            try:
                mime_type, _ = mimetypes.guess_type(active_image)
                mime_type = mime_type or ("image/webp" if active_image.endswith(".webp") else "image/png")
                with open(active_image, "rb") as img_file:
                    encoded = base64.b64encode(img_file.read()).decode("utf-8")
                return {
                    "has_bg": True,
                    "media_type": "image",
                    "video_url": "",
                    "poster_url": "",
                    "data_url": f"data:{mime_type};base64,{encoded}",
                    "is_default": False,
                }
            except Exception as exc:
                print("Pyxis: error encoding background image", exc)

        no_bg = False
        try:
            config_path = self._get_config_path()
            if os.path.exists(config_path):
                with open(config_path, "r", encoding="utf-8") as handle:
                    cfg = json.load(handle)
                    if isinstance(cfg, dict):
                        no_bg = bool(cfg.get("no_bg", False))
        except Exception:
            pass

        if not no_bg:
            default_back = self._get_default_back_path()
            if default_back:
                try:
                    with open(default_back, "rb") as img_file:
                        encoded = base64.b64encode(img_file.read()).decode("utf-8")
                    return {
                        "has_bg": True,
                        "media_type": "image",
                        "video_url": "",
                        "poster_url": "",
                        "data_url": f"data:image/webp;base64,{encoded}",
                        "is_default": True,
                    }
                except Exception as exc:
                    print("Pyxis: error encoding default background", exc)

        return {
            "has_bg": False,
            "media_type": "none",
            "video_url": "",
            "poster_url": "",
            "data_url": "",
            "is_default": False,
        }

    def get_bg_image_data(self) -> str:
        """Return base64 data URL for the configured background image, or empty string."""
        try:
            info = self._get_bg_media_info()
            return info.get("data_url", "")
        except Exception as exc:
            print("Pyxis: error getting background image data", exc)
            return ""

    def get_bg_media_data(self) -> Dict[str, Any]:
        """Return the complete background media metadata dictionary."""
        try:
            return self._get_bg_media_info()
        except Exception as exc:
            print("Pyxis: error getting background media data", exc)
            return {
                "has_bg": False,
                "media_type": "none",
                "video_url": "",
                "poster_url": "",
                "data_url": "",
                "is_default": False,
            }

    def _optimize_bg_image(self, input_path: str, output_path: str) -> None:
        """Optimize and compress a background image into WebP format under 250 KB."""
        from PIL import Image, ImageOps

        with Image.open(input_path) as img:
            try:
                img = ImageOps.exif_transpose(img)
            except Exception:
                pass

            max_w, max_h = 2560, 1440
            if img.width > max_w or img.height > max_h:
                try:
                    resampling = Image.Resampling.LANCZOS
                except AttributeError:
                    resampling = Image.LANCZOS
                img.thumbnail((max_w, max_h), resampling)

            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA" if "transparency" in img.info else "RGB")

            max_bytes = 250 * 1024
            quality = 80
            best_bytes = None

            while quality >= 30:
                buf = io.BytesIO()
                img.save(buf, "WEBP", quality=quality, method=4)
                data = buf.getvalue()
                if len(data) <= max_bytes:
                    best_bytes = data
                    break
                best_bytes = data
                quality -= 10

            if best_bytes:
                with open(output_path, "wb") as handle:
                    handle.write(best_bytes)
            else:
                img.save(output_path, "WEBP", quality=50)

    def _generate_video_poster(self, video_path: str, poster_path: str) -> None:
        """Extract the first frame of a background video as a WebP poster image."""
        ffmpeg_exe = self._find_ffmpeg_exe()
        startupinfo = None
        if sys.platform == "win32":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0
        poster_cmd = [
            ffmpeg_exe,
            "-y",
            "-i",
            video_path,
            "-vframes",
            "1",
            "-c:v",
            "libwebp",
            "-quality",
            "75",
            poster_path,
        ]
        try:
            subprocess.run(poster_cmd, startupinfo=startupinfo, capture_output=True)
        except Exception:
            pass

    def _optimize_bg_video(
        self,
        input_path: str,
        output_path: str,
        poster_path: Optional[str] = None,
    ) -> None:
        """Transcode background video to optimized H.264 MP4 with faststart and poster."""
        ffmpeg_exe = self._find_ffmpeg_exe()
        if poster_path is None:
            poster_path = os.path.join(os.path.dirname(output_path), "bg_poster.webp")

        startupinfo = None
        if sys.platform == "win32":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0

        _, v_codec = self._resolve_h264_encode_args(ffmpeg_exe)
        cmd = [
            ffmpeg_exe,
            "-y",
            "-i",
            input_path,
            "-an",
            *v_codec,
            "-movflags",
            "+faststart",
            "-vf",
            "scale=w='min(1920,trunc(iw/2)*2)':h='min(1080,trunc(ih/2)*2)':force_original_aspect_ratio=decrease,pad=ceil(iw/2)*2:ceil(ih/2)*2",
            output_path,
        ]
        try:
            subprocess.run(cmd, check=True, startupinfo=startupinfo, capture_output=True)
            self._generate_video_poster(output_path, poster_path)
        except Exception as exc:
            print("Pyxis: error optimizing video with ffmpeg, trying simple transcode", exc)
            try:
                cmd_simple = [
                    ffmpeg_exe,
                    "-y",
                    "-i",
                    input_path,
                    "-an",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    output_path,
                ]
                subprocess.run(cmd_simple, check=True, startupinfo=startupinfo, capture_output=True)
                self._generate_video_poster(output_path, poster_path)
            except Exception as exc2:
                print("Pyxis: simple transcoding failed, using direct copy", exc2)
                shutil.copyfile(input_path, output_path)
                self._generate_video_poster(output_path, poster_path)

    def _purge_corrupted_bg_media(self) -> None:
        """Scan and purge corrupted or temporary MP4 cache files in bg_media."""
        validator = self._is_valid_mp4_fn or self._default_is_valid_mp4
        try:
            bg_media_dir = os.path.join(self._user_data_dir_provider(), "bg_media")
            if os.path.isdir(bg_media_dir):
                for fname in os.listdir(bg_media_dir):
                    if fname.endswith(".mp4"):
                        fpath = os.path.join(bg_media_dir, fname)
                        if fname.endswith(".tmp.mp4") or ".tmp_" in fname:
                            try:
                                os.remove(fpath)
                            except Exception:
                                pass
                        elif not validator(fpath):
                            print(
                                f"[Pyxis Smart Cache] Purging corrupted file in bg_media: {fname}",
                                flush=True,
                            )
                            try:
                                os.remove(fpath)
                            except Exception:
                                pass
        except Exception:
            pass

    def apply_bg_media_from_path(
        self,
        file_path: Optional[str],
        convert_video: bool = True,
    ) -> Dict[str, Any]:
        """Process, optimize, and persist a selected background image or video file."""
        try:
            if not file_path or not os.path.exists(file_path):
                return {"success": False, "cancelled": True}

            pyxis_config_dir = self._user_data_dir_provider()
            bg_media_dir = os.path.join(pyxis_config_dir, "bg_media")
            os.makedirs(bg_media_dir, exist_ok=True)

            ext = os.path.splitext(file_path)[1].lower()
            is_video = ext in _BG_VIDEO_EXTENSIONS

            if is_video:
                should_convert = bool(convert_video) or ext not in (".mp4", ".webm")
                target_ext = ".mp4" if should_convert else ext
                temp_video = os.path.join(bg_media_dir, f"bg_video_temp{target_ext}")
                temp_poster = os.path.join(bg_media_dir, "bg_poster_temp.webp")

                for temp_path in (temp_video, temp_poster):
                    if os.path.exists(temp_path):
                        try:
                            os.remove(temp_path)
                        except OSError:
                            pass

                if should_convert:
                    self._optimize_bg_video(file_path, temp_video, temp_poster)
                else:
                    shutil.copyfile(file_path, temp_video)
                    self._generate_video_poster(temp_video, temp_poster)

                if not os.path.exists(temp_video) or os.path.getsize(temp_video) == 0:
                    raise RuntimeError("Failed to process background video.")

                self.clear_bg_media()

                dest_video = os.path.join(bg_media_dir, f"bg_video{target_ext}")
                poster_p = os.path.join(bg_media_dir, "bg_poster.webp")
                os.replace(temp_video, dest_video)
                if os.path.exists(temp_poster) and os.path.getsize(temp_poster) > 0:
                    os.replace(temp_poster, poster_p)
                elif os.path.exists(temp_poster):
                    try:
                        os.remove(temp_poster)
                    except OSError:
                        pass

                ts = int(time.time() * 1000)
                v_url = self._build_media_url(dest_video, ts)
                p_url = self._build_media_url(poster_p, ts) if os.path.exists(poster_p) else ""
                return {
                    "success": True,
                    "media_type": "video",
                    "video_url": v_url,
                    "poster_url": p_url,
                    "has_bg": True,
                    "converted": should_convert,
                    "filename": os.path.basename(file_path),
                }

            temp_image = os.path.join(pyxis_config_dir, "bg_image_temp.webp")
            if os.path.exists(temp_image):
                try:
                    os.remove(temp_image)
                except OSError:
                    pass

            try:
                self._optimize_bg_image(file_path, temp_image)
            except Exception as exc:
                print("Pyxis: WEBP compression not available, using direct copy", exc)
                shutil.copyfile(file_path, temp_image)

            if not os.path.exists(temp_image) or os.path.getsize(temp_image) == 0:
                raise RuntimeError("Failed to process background image.")

            self.clear_bg_media()

            dest_image = os.path.join(pyxis_config_dir, "bg_image.webp")
            os.replace(temp_image, dest_image)

            mime_type, _ = mimetypes.guess_type(dest_image)
            mime_type = mime_type or "image/webp"
            with open(dest_image, "rb") as img_file:
                encoded = base64.b64encode(img_file.read()).decode("utf-8")
            data_url = f"data:{mime_type};base64,{encoded}"
            return {
                "success": True,
                "media_type": "image",
                "video_url": "",
                "poster_url": "",
                "data_url": data_url,
                "has_bg": True,
                "converted": False,
                "filename": os.path.basename(file_path),
            }
        except Exception as exc:
            print("Pyxis: error selecting background", exc)
            try:
                pyxis_config_dir = self._user_data_dir_provider()
                bg_media_dir = os.path.join(pyxis_config_dir, "bg_media")
                temp_image = os.path.join(pyxis_config_dir, "bg_image_temp.webp")
                if os.path.exists(temp_image):
                    try:
                        os.remove(temp_image)
                    except OSError:
                        pass
                for vext in _BG_VIDEO_EXTENSIONS:
                    tp = os.path.join(bg_media_dir, f"bg_video_temp{vext}")
                    if os.path.exists(tp):
                        try:
                            os.remove(tp)
                        except OSError:
                            pass
                tp_poster = os.path.join(bg_media_dir, "bg_poster_temp.webp")
                if os.path.exists(tp_poster):
                    try:
                        os.remove(tp_poster)
                    except OSError:
                        pass
            except Exception:
                pass
            return {"success": False, "error": str(exc)}
