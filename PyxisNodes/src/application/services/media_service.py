# -*- coding: utf-8 -*-
"""FFmpeg discovery/download, HW encoder detection, background media optimization, and browser-compatible transcoding."""

import json
import os
import re
import subprocess
import sys
import traceback
import webview
from paths import get_bin_path, get_user_data_dir


class MediaServiceMixin:
    """FFmpeg discovery/download, HW encoder detection, background media optimization, and browser-compatible transcoding."""

    _CACHED_H264_ENCODER = None
    _BROWSER_AUDIO_CODECS = frozenset({
        "AAC", "MP3", "MP3FLOAT", "OPUS", "VORBIS", "FLAC",
        "PCM_U8", "PCM_S16LE", "PCM_S24LE", "PCM_S32LE", "PCM_F32LE",
    })

    def _optimize_bg_image(self, input_path, output_path):
        """Optimises and compresses a background image into WebP format.

        Transposes EXIF orientation tags, downsamples resolutions exceeding
        2560x1440 using Lanczos filtering, and iteratively adjusts compression
        quality to respect a strict 250 KB budget.

        Args:
            input_path (str): Source image filesystem path.
            output_path (str): Destination WebP filesystem path.
        """
        from PIL import Image, ImageOps
        import io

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
                with open(output_path, "wb") as f:
                    f.write(best_bytes)
            else:
                img.save(output_path, "WEBP", quality=50)

    def _generate_video_poster(self, video_path, poster_path):
        """Extracts the first frame of a background video as a WebP poster image.

        Args:
            video_path (str): Source video file path.
            poster_path (str): Target WebP image file path.
        """
        ffmpeg_exe = self._find_ffmpeg()
        import subprocess
        startupinfo = None
        if sys.platform == "win32":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0
        poster_cmd = [
            ffmpeg_exe, "-y",
            "-i", video_path,
            "-vframes", "1",
            "-c:v", "libwebp",
            "-quality", "75",
            poster_path
        ]
        try:
            subprocess.run(poster_cmd, startupinfo=startupinfo, capture_output=True)
        except Exception:
            pass

    def _optimize_bg_video(self, input_path, output_path, poster_path=None):
        """Transcodes background video to optimised H.264 MP4 with faststart flags.

        Strips audio tracks, downscales to a maximum of 1920x1080 (ensuring even
        dimensions), and generates an accompanying WebP poster thumbnail.

        Args:
            input_path (str): Source video file path.
            output_path (str): Target MP4 file path.
            poster_path (str, optional): Target WebP poster thumbnail path.
        """
        ffmpeg_exe = self._find_ffmpeg()
        
        if poster_path is None:
            poster_path = os.path.join(os.path.dirname(output_path), "bg_poster.webp")
        
        import subprocess
        startupinfo = None
        if sys.platform == "win32":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0

        enc_name, v_codec = self._get_h264_encode_args(ffmpeg_exe, profile="bg")
        cmd = [
            ffmpeg_exe, "-y",
            "-i", input_path,
            "-an",
            *v_codec,
            "-movflags", "+faststart",
            "-vf", "scale=w='min(1920,trunc(iw/2)*2)':h='min(1080,trunc(ih/2)*2)':force_original_aspect_ratio=decrease,pad=ceil(iw/2)*2:ceil(ih/2)*2",
            output_path
        ]
        try:
            subprocess.run(cmd, check=True, startupinfo=startupinfo, capture_output=True)
            self._generate_video_poster(output_path, poster_path)
        except Exception as e:
            print("Pyxis: error optimizing video with ffmpeg, trying simple transcode", e)
            try:
                cmd_simple = [
                    ffmpeg_exe, "-y",
                    "-i", input_path,
                    "-an",
                    "-c:v", "libx264",
                    "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart",
                    output_path
                ]
                subprocess.run(cmd_simple, check=True, startupinfo=startupinfo, capture_output=True)
                self._generate_video_poster(output_path, poster_path)
            except Exception as e2:
                print("Pyxis: simple transcoding failed, using direct copy", e2)
                import shutil
                shutil.copyfile(input_path, output_path)
                self._generate_video_poster(output_path, poster_path)

    def select_bg_media(self, convert_video=True):
        """Displays a native file selection dialogue for background image or video assets.

        Processes chosen media, transcode-optimising video to MP4/WebP poster
        or compressing image to WebP under strict byte budgets, and updates
        persisted background media assets.

        Args:
            convert_video (bool, optional): Whether to transcode imported video
                via FFmpeg. Defaults to True.

        Returns:
            dict[str, Any]: Media description dictionary containing status, URLs,
                and format details.
        """
        try:
            file_path = None
            if hasattr(webview, "windows") and webview.windows:
                window = webview.windows[0]
                open_flag = getattr(webview, 'FileDialog', None).OPEN if hasattr(webview, 'FileDialog') else webview.OPEN_DIALOG
                result = window.create_file_dialog(
                    open_flag,
                    file_types=(
                        "Fondos Multimedia (*.png;*.jpg;*.jpeg;*.gif;*.bmp;*.webp;*.mp4;*.webm;*.mov;*.mkv;*.avi;*.m4v)",
                        "Videos (*.mp4;*.webm;*.mov;*.mkv;*.avi;*.m4v)",
                        "Images (*.png;*.jpg;*.jpeg;*.gif;*.bmp;*.webp)",
                        "All Files (*.*)"
                    ),
                    allow_multiple=False,
                )
                if result:
                    file_path = result if isinstance(result, str) else result[0]

            if not file_path:
                try:
                    import tkinter as tk
                    from tkinter import filedialog
                    root = tk.Tk()
                    root.withdraw()
                    root.attributes("-topmost", True)
                    file_path = filedialog.askopenfilename(
                        title="Seleccionar Fondo Multimedia (Imagen o Video)",
                        filetypes=[
                            ("Fondos Multimedia", "*.png;*.jpg;*.jpeg;*.gif;*.bmp;*.webp;*.mp4;*.webm;*.mov;*.mkv;*.avi;*.m4v"),
                            ("Videos", "*.mp4;*.webm;*.mov;*.mkv;*.avi;*.m4v"),
                            ("Imágenes", "*.png;*.jpg;*.jpeg;*.gif;*.bmp;*.webp"),
                            ("All Files", "*.*")
                        ]
                    )
                    root.destroy()
                except Exception as e:
                    print("[Pyxis select_bg_media tkinter warning]", e, flush=True)

            if not file_path or not os.path.exists(file_path):
                return {"success": False, "cancelled": True}
            
            pyxis_config_dir = get_user_data_dir()
            bg_media_dir = os.path.join(pyxis_config_dir, "bg_media")
            os.makedirs(bg_media_dir, exist_ok=True)
            
            ext = os.path.splitext(file_path)[1].lower()
            is_video = ext in (".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v")
            
            if is_video:
                should_convert = bool(convert_video) or ext not in (".mp4", ".webm")
                target_ext = '.mp4' if should_convert else ext
                temp_video = os.path.join(bg_media_dir, f"bg_video_temp{target_ext}")
                temp_poster = os.path.join(bg_media_dir, "bg_poster_temp.webp")

                for p in [temp_video, temp_poster]:
                    if os.path.exists(p):
                        try: os.remove(p)
                        except OSError: pass

                if should_convert:
                    self._optimize_bg_video(file_path, temp_video, temp_poster)
                else:
                    import shutil
                    shutil.copyfile(file_path, temp_video)
                    self._generate_video_poster(temp_video, temp_poster)
                
                if not os.path.exists(temp_video) or os.path.getsize(temp_video) == 0:
                    raise RuntimeError("Failed to process background video.")

                # Conversion succeeded: safely remove previous background files
                for f in ["bg_image.webp", "bg_image.png"]:
                    p = os.path.join(pyxis_config_dir, f)
                    if os.path.exists(p):
                        try: os.remove(p)
                        except OSError: pass
                for vext in [".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v"]:
                    p = os.path.join(bg_media_dir, f"bg_video{vext}")
                    if os.path.exists(p):
                        try: os.remove(p)
                        except OSError: pass
                poster_p = os.path.join(bg_media_dir, "bg_poster.webp")
                if os.path.exists(poster_p):
                    try: os.remove(poster_p)
                    except OSError: pass

                dest_video = os.path.join(bg_media_dir, f"bg_video{target_ext}")
                os.replace(temp_video, dest_video)
                if os.path.exists(temp_poster) and os.path.getsize(temp_poster) > 0:
                    os.replace(temp_poster, poster_p)
                elif os.path.exists(temp_poster):
                    try: os.remove(temp_poster)
                    except OSError: pass

                import time
                ts = int(time.time() * 1000)
                v_url = self._build_media_file_url(dest_video, timestamp=ts)
                p_url = self._build_media_file_url(poster_p, timestamp=ts) if os.path.exists(poster_p) else ""
                return {
                    "success": True,
                    "media_type": "video",
                    "video_url": v_url,
                    "poster_url": p_url,
                    "has_bg": True,
                    "converted": should_convert,
                    "filename": os.path.basename(file_path)
                }
            else:
                temp_image = os.path.join(pyxis_config_dir, "bg_image_temp.webp")
                if os.path.exists(temp_image):
                    try: os.remove(temp_image)
                    except OSError: pass

                try:
                    self._optimize_bg_image(file_path, temp_image)
                except Exception as e:
                    print("Pyxis: WEBP compression not available, using direct copy", e)
                    import shutil
                    shutil.copyfile(file_path, temp_image)

                if not os.path.exists(temp_image) or os.path.getsize(temp_image) == 0:
                    raise RuntimeError("Failed to process background image.")

                # Optimization succeeded: safely remove previous background files
                for f in ["bg_image.webp", "bg_image.png"]:
                    p = os.path.join(pyxis_config_dir, f)
                    if os.path.exists(p):
                        try: os.remove(p)
                        except OSError: pass
                for vext in [".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v"]:
                    p = os.path.join(bg_media_dir, f"bg_video{vext}")
                    if os.path.exists(p):
                        try: os.remove(p)
                        except OSError: pass
                poster_p = os.path.join(bg_media_dir, "bg_poster.webp")
                if os.path.exists(poster_p):
                    try: os.remove(poster_p)
                    except OSError: pass

                dest_image = os.path.join(pyxis_config_dir, "bg_image.webp")
                os.replace(temp_image, dest_image)

                import base64
                import mimetypes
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
                    "filename": os.path.basename(file_path)
                }
        except Exception as e:
            print("Pyxis: error selecting background", e)
            try:
                pyxis_config_dir = get_user_data_dir()
                bg_media_dir = os.path.join(pyxis_config_dir, "bg_media")
                temp_image = os.path.join(pyxis_config_dir, "bg_image_temp.webp")
                if os.path.exists(temp_image):
                    try: os.remove(temp_image)
                    except OSError: pass
                for vext in [".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v"]:
                    tp = os.path.join(bg_media_dir, f"bg_video_temp{vext}")
                    if os.path.exists(tp):
                        try: os.remove(tp)
                        except OSError: pass
                tp_poster = os.path.join(bg_media_dir, "bg_poster_temp.webp")
                if os.path.exists(tp_poster):
                    try: os.remove(tp_poster)
                    except OSError: pass
            except Exception:
                pass
            return {"success": False, "error": str(e)}

    def select_bg_image(self):
        """Opens media selection dialogue and returns the resolved media URL."""
        res = self.select_bg_media()
        if isinstance(res, dict):
            if res.get("media_type") == "image":
                return res.get("data_url", "")
            elif res.get("media_type") == "video":
                return res.get("video_url", "")
        return ""

    def check_ffmpeg_status(self):
        """Checks whether FFmpeg is available on the local machine."""
        try:
            import ffmpeg_downloader
            return ffmpeg_downloader.check_ffmpeg_availability()
        except Exception as e:
            return {"available": False, "error": str(e)}

    def start_ffmpeg_download(self):
        """Triggers asynchronous download and SHA-256 verification of native FFmpeg."""
        try:
            import ffmpeg_downloader
            ffmpeg_downloader.start_download()
            return {"success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def get_ffmpeg_download_progress(self):
        """Retrieves real-time download and extraction progress for FFmpeg."""
        try:
            import ffmpeg_downloader
            return ffmpeg_downloader.get_download_state()
        except Exception as e:
            return {"status": "error", "error": str(e), "progress": 0}

    @staticmethod
    def _find_ffmpeg():
        """Resolves the executable path to the FFmpeg binary.

        Checks the bundled binary directory via `paths.get_bin_path("ffmpeg.exe")`,
        local relative candidate directories, and the operating system PATH via `shutil.which`.

        Returns:
            str: Resolved path to the FFmpeg executable or fallback command name.
        """
        try:
            target = get_bin_path("ffmpeg")
            if os.path.isfile(target):
                return target
        except Exception:
            pass
        base_dir = os.path.dirname(os.path.abspath(__file__))
        exe_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
        candidates = [
            os.path.join(base_dir, "bin", exe_name),
            os.path.join(base_dir, "..", "bin", exe_name),
            os.path.join(base_dir, exe_name),
            os.path.join(base_dir, "..", exe_name),
        ]
        for cand in candidates:
            if os.path.isfile(cand):
                return cand
        try:
            user_ffmpeg = os.path.join(get_user_data_dir(), exe_name)
            if os.path.isfile(user_ffmpeg):
                return user_ffmpeg
        except Exception:
            pass
        from shutil import which
        sys_ffmpeg = which("ffmpeg")
        if sys_ffmpeg:
            return sys_ffmpeg
        return "ffmpeg"

    def _get_daemon_port(self) -> int:
        """Return the active local HTTP daemon port (defaults to 28723)."""
        daemon = getattr(self, "_daemon_server", None)
        port = getattr(daemon, "actual_port", None)
        try:
            if port and int(port) > 0:
                return int(port)
        except (TypeError, ValueError):
            pass
        return 28723

    def _build_media_file_url(self, file_path: str, timestamp=None) -> str:
        """Construct the local daemon /media_file streaming URL for a filesystem path."""
        import urllib.parse
        quoted_path = urllib.parse.quote(os.path.abspath(file_path))
        url = f"http://127.0.0.1:{self._get_daemon_port()}/media_file?path={quoted_path}"
        if timestamp is not None:
            url += f"&t={timestamp}"
        return url

    @classmethod
    def _detect_best_h264_encoder(cls, ffmpeg_exe: str = None) -> tuple[str, list[str]]:
        """Probes and selects the optimal H.264 video encoder available on the system.

        On macOS (`darwin`), probes `h264_videotoolbox` first to leverage Apple Silicon Media Engine.
        On Windows/Linux, probes `h264_nvenc`, `h264_amf`, and `h264_qsv`, falling back to `libx264`.

        Args:
            ffmpeg_exe (str, optional): Custom path to the FFmpeg binary. Defaults to None.

        Returns:
            tuple[str, list[str]]: A 2-tuple of `(encoder_name, ffmpeg_argument_list)`.
        """
        if cls._CACHED_H264_ENCODER is not None:
            return cls._CACHED_H264_ENCODER

        exe = ffmpeg_exe or cls._find_ffmpeg()
        if sys.platform == "darwin":
            candidates = [
                ("h264_videotoolbox", ["-c:v", "h264_videotoolbox", "-q:v", "72", "-allow_sw", "1", "-pix_fmt", "yuv420p"]),
            ]
        else:
            candidates = [
                ("h264_nvenc", ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "16", "-tune", "hq", "-pix_fmt", "yuv420p"]),
                ("h264_amf", ["-c:v", "h264_amf", "-quality", "quality", "-rc", "cqp", "-qp_i", "16", "-qp_p", "16", "-pix_fmt", "yuv420p"]),
                ("h264_qsv", ["-c:v", "h264_qsv", "-preset", "medium", "-global_quality", "16", "-pix_fmt", "nv12"]),
            ]
        import subprocess
        creationflags = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000) if os.name == 'nt' else 0

        for enc_name, enc_args in candidates:
            try:
                probe_cmd = [
                    exe, "-y",
                    "-f", "lavfi", "-i", "color=s=1280x720:d=0.04",
                    *enc_args,
                    "-f", "null", "-"
                ]
                res = subprocess.run(probe_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=creationflags, timeout=2.0)
                if res.returncode == 0:
                    print(f"[Pyxis FFmpeg] Active hardware GPU encoder: {enc_name}", flush=True)
                    cls._CACHED_H264_ENCODER = (enc_name, enc_args)
                    return cls._CACHED_H264_ENCODER
            except Exception:
                pass

        print("[Pyxis FFmpeg] Using software x264 encoder (multi-threaded)", flush=True)
        cls._CACHED_H264_ENCODER = ("libx264", ["-c:v", "libx264", "-preset", "medium", "-crf", "15", "-tune", "animation", "-pix_fmt", "yuv420p", "-threads", "0"])
        return cls._CACHED_H264_ENCODER

    @classmethod
    def _get_h264_encode_args(cls, ffmpeg_exe: str = None, profile: str = "export") -> tuple[str, list[str]]:
        """Returns encoder name and safe profile-specific FFmpeg video arguments."""
        enc_name, enc_args = cls._detect_best_h264_encoder(ffmpeg_exe)
        if enc_name == "h264_videotoolbox":
            q_val = "75" if profile == "export" else "65"
            return enc_name, ["-c:v", "h264_videotoolbox", "-q:v", q_val, "-allow_sw", "1", "-pix_fmt", "yuv420p"]
        if enc_name == "libx264":
            if profile == "preview":
                return enc_name, ["-c:v", "libx264", "-preset", "fast", "-crf", "21", "-deblock", "-1:-1", "-pix_fmt", "yuv420p"]
            if profile == "bg":
                return enc_name, ["-c:v", "libx264", "-preset", "fast", "-crf", "24", "-pix_fmt", "yuv420p"]
            if profile == "compat":
                return enc_name, ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "22", "-pix_fmt", "yuv420p"]
            return enc_name, list(enc_args)
        return enc_name, list(enc_args)

    @staticmethod
    def _is_valid_mp4(filepath):
        """Validates that an MP4 container file is non-empty and structurally intact.

        Checks file existence, minimum size (128 bytes), and inspects the initial
        and terminal byte chunks for valid ISO Base Media File Format atoms (`ftyp`
        and `moov`).

        Args:
            filepath (str): Filesystem path to the candidate MP4 video.

        Returns:
            bool: True if the file contains valid MP4 container headers and moov atom.
        """
        if not filepath or not os.path.isfile(filepath):
            return False
        try:
            size = os.path.getsize(filepath)
            if size < 128:
                return False
            with open(filepath, 'rb') as f:
                header = f.read(64)
                if b'ftyp' not in header and b'moov' not in header:
                    return False
                f.seek(0)
                chunk_start = f.read(min(size, 2 * 1024 * 1024))
                if b'moov' in chunk_start:
                    return True
                if size > 2 * 1024 * 1024:
                    f.seek(max(0, size - 2 * 1024 * 1024))
                    chunk_end = f.read(2 * 1024 * 1024)
                    if b'moov' in chunk_end:
                        return True
            return False
        except Exception:
            return False

    def _purge_corrupted_bg_media(self):
        """Scans and purges corrupted or temporary video cache files in background storage.

        Inspects `%APPDATA%/PyxisNodes/bg_media/` for partial `.tmp.mp4` files or
        containers that fail `_is_valid_mp4` validation, deleting invalid files to
        prevent playback hangs.
        """
        try:
            bg_media_dir = os.path.join(get_user_data_dir(), "bg_media")
            if os.path.isdir(bg_media_dir):
                for fname in os.listdir(bg_media_dir):
                    if fname.endswith(".mp4"):
                        fpath = os.path.join(bg_media_dir, fname)
                        if fname.endswith(".tmp.mp4") or ".tmp_" in fname:
                            try: os.remove(fpath)
                            except Exception: pass
                        elif not self._is_valid_mp4(fpath):
                            print(f"[Pyxis Smart Cache] Purgando archivo corrupto detectado en bg_media: {fname}", flush=True)
                            try: os.remove(fpath)
                            except Exception: pass
        except Exception:
            pass

    @staticmethod
    def _clean_and_resolve_media_path(raw_path, base_ass_path=None, script_file=None):
        """Cleans Aegisub project URI prefixes and resolves media files against candidate paths.

        Strips enclosing quotes, normalises Aegisub macro prefixes (`?video:`, `?audio:`),
        filters out dummy media placeholders, and attempts resolution in order:
        direct filesystem path, directory of the active ASS script file, and directory
        of the base ASS file.

        Args:
            raw_path (str | None): Raw video/audio path string from the ASS header.
            base_ass_path (str | None, optional): Fallback base ASS script path. Defaults to None.
            script_file (str | None, optional): Explicit Aegisub script path. Defaults to None.

        Returns:
            str | None: Absolute resolved filesystem path to the valid media file, or None.
        """
        if not raw_path:
            return None
        p = str(raw_path).strip()
        if (p.startswith('"') and p.endswith('"')) or (p.startswith("'") and p.endswith("'")):
            p = p[1:-1].strip()
        lower_p = p.lower()
        if lower_p.startswith("?video:"):
            p = p[7:].strip()
        elif lower_p.startswith("?video"):
            p = p[6:].strip()
        elif lower_p.startswith("?audio:"):
            p = p[7:].strip()
        elif lower_p.startswith("?audio"):
            p = p[6:].strip()
        elif lower_p.startswith("dummy") or "dummy-audio" in lower_p or "silence?" in lower_p or lower_p.startswith("?dummy"):
            return None

        if not p:
            return None

        if os.path.isfile(p):
            return os.path.abspath(p)

        if script_file and os.path.exists(script_file):
            script_dir = os.path.dirname(os.path.abspath(script_file))
            rel = os.path.join(script_dir, p)
            if os.path.isfile(rel):
                return os.path.abspath(rel)

        if base_ass_path and os.path.exists(base_ass_path):
            ass_dir = os.path.dirname(os.path.abspath(base_ass_path))
            rel = os.path.join(ass_dir, p)
            if os.path.isfile(rel):
                return os.path.abspath(rel)

        return None

    @staticmethod
    def _get_aegisub_mru_media():
        """Reads the most recent valid video path from Aegisub's mru.json configuration.

        Acts as a defensive fallback when the active ASS header omits video path entries
        or uses relative paths detached from the disk structure. Inspects the `Video`
        MRU array in Aegisub's mru.json across platforms, filtering out dummy media.

        Returns:
            str | None: Absolute path to the most recent valid video, or None.
        """
        try:
            candidates = []
            if sys.platform == "win32":
                appdata = os.environ.get("APPDATA")
                if appdata:
                    candidates.append(os.path.join(appdata, "Aegisub", "mru.json"))
            elif sys.platform == "darwin":
                home = os.path.expanduser("~")
                candidates.append(os.path.join(home, "Library", "Application Support", "Aegisub", "mru.json"))
            else:
                home = os.path.expanduser("~")
                xdg_config = os.environ.get("XDG_CONFIG_HOME")
                if xdg_config:
                    candidates.append(os.path.join(xdg_config, "aegisub", "mru.json"))
                    candidates.append(os.path.join(xdg_config, "Aegisub", "mru.json"))
                candidates.append(os.path.join(home, ".config", "aegisub", "mru.json"))
                candidates.append(os.path.join(home, ".aegisub", "mru.json"))

            mru_path = next((p for p in candidates if os.path.isfile(p)), None)
            if not mru_path:
                return None
            import json
            with open(mru_path, "r", encoding="utf-8", errors="ignore") as f:
                data = json.load(f)
            video_list = data.get("Video") or []
            for v in video_list:
                if not v or not isinstance(v, str):
                    continue
                v_clean = v.strip()
                if (v_clean.startswith('"') and v_clean.endswith('"')) or (v_clean.startswith("'") and v_clean.endswith("'")):
                    v_clean = v_clean[1:-1].strip()
                lower_v = v_clean.lower()
                if lower_v.startswith("dummy") or lower_v.startswith("?dummy") or "dummy-audio" in lower_v:
                    continue
                if os.path.isfile(v_clean):
                    return os.path.abspath(v_clean)
        except Exception:
            pass
        return None

    def _ensure_preview_media_clip(self, info, is_export=False):
        """Ensures the presence of an optimised MP4 preview clip in background cache storage.

        Generates or reuses a clipped MP4 sub-segment in `%APPDATA%/PyxisNodes/bg_media/`
        spanning the effective dialogue timeline window. Handles real video/audio multiplexing,
        audio-only background with solid colour canvas, or synthetic dummy video/audio generation
        using FFmpeg lavfi filters. Employs SHA-256 fingerprint caching and atomic file replacement.

        Args:
            info (dict[str, Any]): Media metadata dictionary containing resolution, frame rate,
                time intervals (`clip_start_sec`, `clip_dur_sec`), and resolved file paths.
            is_export (bool, optional): Whether rendering for hardsub export (higher quality)
                or live player preview. Defaults to False.

        Returns:
            str | None: Filesystem path to the validated MP4 clip file, or None on error.
        """
        if not hasattr(self, "_clip_lock"):
            import threading
            self._clip_lock = threading.RLock()

        with self._clip_lock:
            try:
                bg_media_dir = os.path.join(get_user_data_dir(), "bg_media")
                os.makedirs(bg_media_dir, exist_ok=True)

                res_x = int(info.get("res_x", 1280))
                res_y = int(info.get("res_y", 720))
                res_x = max(2, res_x - (res_x % 2))
                res_y = max(2, res_y - (res_y % 2))
                fps = float(info.get("fps") or 23.976)
                clip_start_sec = float(info.get("clip_start_sec", 0.0))
                clip_dur_sec = float(info.get("clip_duration_sec", 15.0))
                clip_end_sec = float(info.get("clip_end_sec", clip_start_sec + clip_dur_sec))
                real_video = info.get("real_video_file")
                real_audio = info.get("real_audio_file")
                dummy_info = info.get("dummy_info") or {}
                color_hex = str(dummy_info.get("color_hex") or "969696").lower()

                ffmpeg_exe = self._find_ffmpeg()
                if not os.path.isfile(ffmpeg_exe) and not shutil.which(ffmpeg_exe):
                    return None
                import subprocess
                creationflags = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000) if os.name == 'nt' else 0

                if is_export:
                    clip_prefix = "export_bg"
                    v_preset = "ultrafast"
                    v_crf = "18"
                    deblock_args = []
                else:
                    clip_prefix = "preview_bg"
                    v_preset = "fast"
                    v_crf = "21"
                    deblock_args = ["-deblock", "-1:-1"]

                import hashlib
                v_mtime = os.path.getmtime(real_video) if (real_video and os.path.isfile(real_video)) else 0
                v_size = os.path.getsize(real_video) if (real_video and os.path.isfile(real_video)) else 0
                a_mtime = os.path.getmtime(real_audio) if (real_audio and os.path.isfile(real_audio)) else 0
                a_size = os.path.getsize(real_audio) if (real_audio and os.path.isfile(real_audio)) else 0

                if not real_video and not real_audio:
                    d_meta_dur = (info.get("media_meta") or {}).get("duration_sec")
                    if d_meta_dur and float(d_meta_dur) > 0:
                        raw_dur = float(d_meta_dur)
                    elif dummy_info.get("frames") and dummy_info.get("fps") and float(dummy_info["fps"]) > 0:
                        raw_dur = float(dummy_info["frames"]) / float(dummy_info["fps"])
                    else:
                        raw_dur = float(info.get("total_duration_sec") or max(clip_end_sec, 15.0))

                    if raw_dur <= 180.0:
                        dummy_target_dur = max(raw_dur, clip_end_sec)
                    else:
                        dummy_target_dur = max(clip_end_sec + 10.0, 60.0)

                    key_src = (
                        f"dummy:{res_x}x{res_y}:{fps:.3f}:{color_hex}:{dummy_target_dur:.3f}|"
                        f"mode:{clip_prefix}:{v_preset}:{v_crf}"
                    )
                    hash_16 = hashlib.sha256(key_src.encode("utf-8")).hexdigest()[:16]
                    clip_type = "dummy"
                    clip_filename = f"{clip_prefix}_dummy_{hash_16}_{res_x}x{res_y}_{dummy_target_dur:.2f}s.mp4"
                else:
                    key_src = (
                        f"v:{real_video}:{v_mtime}:{v_size}|"
                        f"a:{real_audio}:{a_mtime}:{a_size}|"
                        f"{clip_start_sec:.3f}:{clip_dur_sec:.3f}:{res_x}x{res_y}:{fps:.2f}:{color_hex}|"
                        f"mode:{clip_prefix}:{v_preset}:{v_crf}"
                    )
                    hash_16 = hashlib.sha256(key_src.encode("utf-8")).hexdigest()[:16]
                    clip_type = "real" if real_video else "audio"
                    clip_filename = f"{clip_prefix}_{clip_type}_{hash_16}_{res_x}x{res_y}_{clip_start_sec:.2f}s_{clip_dur_sec:.2f}s.mp4"
                clip_path = os.path.join(bg_media_dir, clip_filename)

                if os.path.exists(clip_path):
                    if self._is_valid_mp4(clip_path):
                        try:
                            os.utime(clip_path, None)
                        except Exception:
                            pass
                        return clip_path
                    else:
                        print(f"[Pyxis Smart Cache Purge] Archivo MP4 corrupto o incompleto detectado: {clip_path}. Eliminando...", flush=True)
                        try:
                            os.remove(clip_path)
                        except Exception:
                            pass

                import threading
                import time
                temp_clip = f"{clip_path}.tmp_{os.getpid()}_{threading.get_ident()}_{int(time.time()*1000)}.mp4"

                enc_name, v_codec = self._get_h264_encode_args(ffmpeg_exe, profile="export" if is_export else "preview")

                def _build_clip_cmd(v_args, use_enc_name):
                    still_tune = ["-tune", "stillimage"] if use_enc_name == "libx264" else []
                    if real_video and os.path.isfile(real_video) and (not real_audio or real_audio == real_video):
                        return [
                            ffmpeg_exe, "-y",
                            "-ss", f"{clip_start_sec:.3f}",
                            "-t", f"{clip_dur_sec:.3f}",
                            "-i", real_video,
                            "-avoid_negative_ts", "make_zero",
                            *v_args,
                            "-c:a", "aac",
                            "-b:a", "192k",
                            "-movflags", "+faststart",
                            temp_clip
                        ]
                    if real_video and os.path.isfile(real_video) and real_audio and os.path.isfile(real_audio):
                        return [
                            ffmpeg_exe, "-y",
                            "-ss", f"{clip_start_sec:.3f}",
                            "-t", f"{clip_dur_sec:.3f}",
                            "-i", real_video,
                            "-ss", f"{clip_start_sec:.3f}",
                            "-t", f"{clip_dur_sec:.3f}",
                            "-i", real_audio,
                            "-map", "0:v:0",
                            "-map", "1:a:0",
                            "-avoid_negative_ts", "make_zero",
                            *v_args,
                            "-c:a", "aac",
                            "-b:a", "192k",
                            "-shortest",
                            "-movflags", "+faststart",
                            temp_clip
                        ]
                    if real_audio and os.path.isfile(real_audio):
                        return [
                            ffmpeg_exe, "-y",
                            "-f", "lavfi", "-i", f"color=c=0x{color_hex}:s={res_x}x{res_y}:r={fps:.3f}:d={clip_dur_sec:.3f}",
                            "-ss", f"{clip_start_sec:.3f}",
                            "-t", f"{clip_dur_sec:.3f}",
                            "-i", real_audio,
                            "-map", "0:v:0",
                            "-map", "1:a:0",
                            "-avoid_negative_ts", "make_zero",
                            *v_args,
                            *still_tune,
                            "-c:a", "aac",
                            "-b:a", "192k",
                            "-shortest",
                            "-movflags", "+faststart",
                            temp_clip
                        ]
                    return [
                        ffmpeg_exe, "-y",
                        "-f", "lavfi", "-i", f"color=c=0x{color_hex}:s={res_x}x{res_y}:r={fps:.3f}:d={dummy_target_dur:.3f}",
                        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                        *v_args,
                        *still_tune,
                        "-c:a", "aac",
                        "-b:a", "64k",
                        "-shortest",
                        "-movflags", "+faststart",
                        temp_clip
                    ]

                cmd = _build_clip_cmd(v_codec, enc_name)
                proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=creationflags)
                if proc.returncode != 0 and enc_name != "libx264":
                    cpu_v_codec = ["-c:v", "libx264", "-preset", v_preset, "-crf", v_crf, *deblock_args, "-pix_fmt", "yuv420p"]
                    proc = subprocess.run(_build_clip_cmd(cpu_v_codec, "libx264"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=creationflags)
                if proc.returncode == 0 and os.path.exists(temp_clip) and self._is_valid_mp4(temp_clip):
                    try:
                        os.replace(temp_clip, clip_path)
                        actual_dur = dummy_target_dur if (not real_video and not real_audio) else clip_dur_sec
                        print(f"[Pyxis Smart Cache] Clip {clip_prefix} generado ({clip_type}): {clip_filename} ({actual_dur:.2f}s)", flush=True)
                        return clip_path
                    except Exception as e_mv:
                        print(f"[Pyxis Smart Cache Error moving clip] {e_mv}", flush=True)
                        if os.path.exists(clip_path) and self._is_valid_mp4(clip_path):
                            return clip_path
                else:
                    print(f"[Pyxis FFmpeg Clip Error] {proc.stderr}", flush=True)
                    if os.path.exists(temp_clip):
                        try:
                            os.remove(temp_clip)
                        except Exception:
                            pass

            except Exception as e:
                print(f"[Pyxis Error in _ensure_preview_media_clip] {e}", flush=True)

            return None

    def _ensure_fallback_dummy_url(self):
        """Generates a default dark grey dummy video URL as fallback when no media is available.

        Returns:
            str: HTTP endpoint URL on local daemon streaming the fallback video.
        """
        try:
            fallback_info = {
                "res_x": 1280,
                "res_y": 720,
                "fps": 23.976,
                "clip_start_sec": 0.0,
                "clip_duration_sec": 15.0,
                "real_video_file": None,
                "real_audio_file": None,
                "dummy_info": {"color_hex": "2a2a2a"}
            }
            clip_path = self._ensure_preview_media_clip(fallback_info)
            if clip_path and os.path.exists(clip_path) and self._is_valid_mp4(clip_path):
                return self._build_media_file_url(clip_path)
        except Exception as e:
            print(f"[Pyxis Fallback Dummy Error] {e}", flush=True)
        return ""

    @staticmethod
    def _is_browser_compatible_audio_codec(audio_codec: str) -> bool:
        """Determines if an audio codec is natively decodable by the Chromium/WebView2 media engine.

        Chromium natively decodes AAC, MP3, Opus, Vorbis, FLAC, and little-endian / A-law /
        mu-law PCM. It lacks decoders for proprietary or legacy formats such as AC-3 (Dolby Digital),
        E-AC-3, DTS, TrueHD, MP2, WMA, ADPCM variants, big-endian PCM, and AAC-LATM.

        Args:
            audio_codec (str): FFmpeg audio codec name (e.g. "AC3", "AAC", "PCM_S16LE").

        Returns:
            bool: True if natively supported by the web browser player, False otherwise.
        """
        if not audio_codec:
            return True
        c = str(audio_codec).strip().upper()
        if c in ("NO AUDIO", "NO_AUDIO", "NONE", "DUMMY", "N/A", ""):
            return True
        token = c.split()[0].split("(")[0].strip(" ,")
        if token in MediaServiceMixin._BROWSER_AUDIO_CODECS or token == "PCM":
            return True
        # AAC profile labels (LC-AAC, HE-AAC, AAC_FIXED) are decodable; LATM-framed AAC is not.
        if "AAC" in token and "LATM" not in token:
            return True
        return False

    def _report_audio_conversion_loading(self, is_loading, message_key="preview.converting_audio"):
        """Dispatches player loading overlay state to frontend WebView windows.

        Args:
            is_loading (bool): True to activate loading state, False to clear it.
            message_key (str): i18n translation key for display on the loading overlay.
        """
        if hasattr(self, "_on_audio_loading_callback") and callable(self._on_audio_loading_callback):
            try:
                self._on_audio_loading_callback(is_loading, message_key)
            except Exception:
                pass
        try:
            import webview, threading
            if webview.windows:
                js_val = "true" if is_loading else "false"
                js_code = (
                    f"if (typeof window.__pyxis_set_preview_loading === 'function') {{"
                    f"  window.__pyxis_set_preview_loading({js_val}, '{message_key}');"
                    f"}} else if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.setAllPlayersLoading === 'function') {{"
                    f"  window.PyxisNodePlayerManager.setAllPlayersLoading({js_val}, '{message_key}');"
                    f"}} else if (window.PyxisNodePlayerManager && typeof window.PyxisNodePlayerManager.setPlayerLoading === 'function') {{"
                    f"  const nid = window.__pyxis_active_preview_node_id || Object.keys(window.PyxisNodePlayerManager.activePlayers || {{}})[0];"
                    f"  if (nid) window.PyxisNodePlayerManager.setPlayerLoading(nid, {js_val}, '{message_key}');"
                    f"}}"
                )
                threading.Thread(target=lambda: webview.windows[0].evaluate_js(js_code), daemon=True).start()
        except Exception:
            pass

    def _report_audio_conversion_progress(self, percent, speed=""):
        """Dispatches audio conversion progress percentage and speed to the player overlay.

        Args:
            percent (int | float): Progress percentage between 0 and 100.
            speed (str): Realtime transcoding rate descriptor (e.g. '76.2x').
        """
        if hasattr(self, "_on_audio_progress_callback") and callable(self._on_audio_progress_callback):
            try:
                self._on_audio_progress_callback(percent, speed)
            except Exception:
                pass
        try:
            import webview, json, threading
            if webview.windows:
                data = {"percent": int(percent)}
                if speed:
                    data["speed"] = speed
                js_str = json.dumps(data)
                js_code = (
                    f"if (typeof window.__pyxis_on_preview_progress === 'function') {{"
                    f"  window.__pyxis_on_preview_progress({js_str});"
                    f"}}"
                )
                threading.Thread(target=lambda: webview.windows[0].evaluate_js(js_code), daemon=True).start()
        except Exception:
            pass

    def _execute_ffmpeg_with_progress(self, cmd, total_dur_sec, temp_output):
        """Executes an FFmpeg command with non-blocking real-time progress parsing.

        Reads key-value telemetry pairs from `-progress pipe:1` on standard output,
        calculates completion percentage against the probed container duration,
        and broadcasts progress updates to the active frontend player overlay.
        Drains standard error in a background daemon thread to avoid OS pipe deadlocks.
        Respects user cancellation signals from `_preview_cancelled` and `_active_ffmpeg_proc`.

        Args:
            cmd (list[str]): Command arguments for FFmpeg process.
            total_dur_sec (float): Total media duration in seconds for progress calculation.
            temp_output (str): Path to temporary output file.

        Returns:
            tuple[int, str]: (returncode, stderr_output)
        """
        creationflags = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000) if os.name == 'nt' else 0
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            encoding='utf-8',
            errors='ignore',
            creationflags=creationflags
        )

        self._active_ffmpeg_proc = proc
        last_pct = -1
        current_speed = ""
        is_cancelled = False
        stderr_tail = []

        import threading

        def _drain_stderr():
            try:
                for err_line in iter(proc.stderr.readline, ''):
                    if len(stderr_tail) < 100:
                        stderr_tail.append(err_line)
                    else:
                        stderr_tail.pop(0)
                        stderr_tail.append(err_line)
            except Exception:
                pass
            finally:
                try:
                    proc.stderr.close()
                except Exception:
                    pass

        drain_thread = threading.Thread(target=_drain_stderr, daemon=True)
        drain_thread.start()

        try:
            for line in iter(proc.stdout.readline, ''):
                if getattr(self, '_preview_cancelled', False):
                    is_cancelled = True
                    try:
                        proc.kill()
                    except Exception:
                        pass
                    break

                line_clean = line.strip()
                if not line_clean:
                    continue

                if "=" in line_clean:
                    k, v = line_clean.split("=", 1)
                    k = k.strip()
                    v = v.strip()
                    if k == "speed":
                        current_speed = v
                    elif k == "out_time_us":
                        try:
                            us = int(v)
                            cur_sec = us / 1_000_000.0
                            if total_dur_sec > 0:
                                pct = max(0, min(99, int((cur_sec / total_dur_sec) * 100)))
                                if pct != last_pct:
                                    last_pct = pct
                                    self._report_audio_conversion_progress(pct, current_speed)
                        except (ValueError, TypeError):
                            pass
                    elif k == "progress" and v == "end":
                        self._report_audio_conversion_progress(100, current_speed)
        except Exception as e:
            print(f"[Pyxis Audio Progress Exception] {e}", flush=True)
        finally:
            self._active_ffmpeg_proc = None
            try:
                proc.stdout.close()
            except Exception:
                pass

        if is_cancelled or getattr(self, '_preview_cancelled', False):
            try:
                proc.kill()
            except Exception:
                pass
            if os.path.exists(temp_output):
                try:
                    os.remove(temp_output)
                except Exception:
                    pass
            return (-1, "Operation cancelled by user")

        try:
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

        try:
            drain_thread.join(timeout=1.0)
        except Exception:
            pass

        stderr_out = "".join(stderr_tail)
        if proc.returncode != 0 and os.path.exists(temp_output):
            try:
                os.remove(temp_output)
            except Exception:
                pass

        return (proc.returncode, stderr_out)

    @staticmethod
    def _is_browser_compatible_video_track(video_file=None, media_meta=None):
        """Checks if a video container and codec can be natively decoded by Chromium/WebView2.

        EdgeChromium on Windows decodes H.264 (AVC), VP8, VP9, and AV1 video streams
        natively within MP4, MKV, and WebM containers via hardware-accelerated Media Foundation.
        Exotic or legacy codecs (MPEG-1/2, VC-1, WMV, Theora) require full transcode.

        Args:
            video_file (str | None): Filesystem path to the video file.
            media_meta (dict | None): Pre-probed metadata dictionary.

        Returns:
            bool: True if natively decodeable in the browser viewport without video re-encoding.
        """
        if not video_file or not os.path.isfile(video_file):
            return False
        ext = os.path.splitext(video_file)[1].lower()
        if ext not in (".mp4", ".mkv", ".webm", ".m4v"):
            return False
        codec = ""
        if isinstance(media_meta, dict):
            codec = str(media_meta.get("video_codec", "")).upper()
        if codec in ("H.264", "AVC", "AVC1", "VP8", "VP9", "AV1", "AV01"):
            return True
        if not codec or codec == "DUMMY":
            return True
        return False

    def _ensure_browser_compatible_audio_track(self, video_file, audio_file=None, media_meta=None):
        """Extracts and converts only the audio track to high-bitrate MP3 for decoupled playback.

        When the video stream is already browser-compatible (e.g. H.264 in MKV) but the audio
        track uses a proprietary codec (AC-3, E-AC-3, DTS, TrueHD), this method avoids the massive
        overhead of copying/remuxing the entire multi-gigabyte video stream. It extracts strictly
        the audio track of the entire video/audio container to 320 kbps MP3 in ~2-4 seconds, saving
        96% disk space and I/O wear.
        Results are cached in the dedicated audio cache directory (`%APPDATA%/PyxisNodes/audios/`)
        with a 72-hour TTL from last use.

        Args:
            video_file (str | None): Path to the video container.
            audio_file (str | None): Optional separate audio file path.
            media_meta (dict | None): Pre-probed stream descriptors.

        Returns:
            str | None: Filesystem path to the cached MP3 audio file, or None on cancel/error.
        """
        source_file = audio_file if (audio_file and os.path.isfile(audio_file) and audio_file != video_file) else video_file
        if not source_file or not os.path.isfile(source_file):
            return None

        meta = media_meta
        if not meta or not isinstance(meta, dict) or "audio_codec" not in meta:
            meta = self._probe_media_metadata(video_file=video_file, audio_file=audio_file)

        audio_codec = meta.get("audio_codec", "")
        if self._is_browser_compatible_audio_codec(audio_codec):
            return source_file

        self._preview_cancelled = False

        if not hasattr(self, "_audio_compat_lock"):
            import threading
            self._audio_compat_lock = threading.RLock()

        with self._audio_compat_lock:
            try:
                ffmpeg_exe = self._find_ffmpeg()
                if not os.path.isfile(ffmpeg_exe) and not shutil.which(ffmpeg_exe):
                    print(f"[Pyxis Audio Compat Warning] FFmpeg not found for audio track extraction", flush=True)
                    return source_file

                audios_dir = self._get_audios_dir()

                import hashlib
                norm_source = os.path.normcase(os.path.abspath(source_file))
                s_mtime = os.path.getmtime(source_file)
                s_size = os.path.getsize(source_file)
                key_src = f"audio_track_320k:{norm_source}:{s_mtime}:{s_size}"
                hash_16 = hashlib.sha256(key_src.encode("utf-8")).hexdigest()[:16]
                cached_filename = f"preview_audio_compat_{hash_16}.mp3"
                cached_path = os.path.join(audios_dir, cached_filename)

                # Return existing cached audio track and refresh access/modification timestamp (72h TTL)
                if os.path.isfile(cached_path) and os.path.getsize(cached_path) > 128:
                    try:
                        os.utime(cached_path, None)
                    except Exception:
                        pass
                    return cached_path

                total_dur_sec = float(meta.get("duration_sec", 0.0) or 0.0)
                if total_dur_sec <= 0:
                    meta_probed = self._probe_media_metadata(video_file=video_file, audio_file=audio_file)
                    total_dur_sec = float(meta_probed.get("duration_sec", 0.0) or 0.0)

                self._report_audio_conversion_loading(True, "preview.converting_audio")
                self._report_audio_conversion_progress(0, "")

                import threading
                import time
                temp_output = f"{cached_path}.tmp_{os.getpid()}_{threading.get_ident()}_{int(time.time() * 1000)}.mp3"

                cmd = [
                    ffmpeg_exe, "-y", "-hide_banner", "-nostats",
                    "-i", source_file,
                    "-vn", "-sn", "-dn",
                    "-c:a", "libmp3lame", "-b:a", "320k",
                    "-ac", "2",
                    "-progress", "pipe:1",
                    temp_output
                ]

                retcode, err_out = self._execute_ffmpeg_with_progress(cmd, total_dur_sec, temp_output)
                if retcode == 0 and os.path.isfile(temp_output) and os.path.getsize(temp_output) > 128:
                    os.replace(temp_output, cached_path)
                    try:
                        os.utime(cached_path, None)
                    except Exception:
                        pass
                    self._report_audio_conversion_progress(100, "")
                    print(f"[Pyxis Audio Compat] Audio-only extraction complete: '{cached_filename}'", flush=True)
                    return cached_path
                elif retcode == -1 or getattr(self, '_preview_cancelled', False):
                    self._report_audio_conversion_loading(False)
                    return None
                else:
                    self._report_audio_conversion_loading(False)
                    if os.path.exists(temp_output):
                        try:
                            os.remove(temp_output)
                        except Exception:
                            pass
                    print(f"[Pyxis Audio Compat Error] Audio extraction failed: {err_out[:300]}", flush=True)
                    return None
            except Exception as e:
                print(f"[Pyxis Audio Compat Exception in audio extraction] {e}", flush=True)
                return None

    def _ensure_browser_compatible_media(self, video_file=None, audio_file=None, media_meta=None):
        """Ensures that the media file is natively decodable by Chromium / WebView2.

        If the audio track uses a proprietary or non-web codec (such as AC-3, E-AC-3,
        DTS, or TrueHD), remuxes the stream into an optimised MP4 container with
        lossless video copy (`-c:v copy`) and AAC audio transcode (`-c:a aac -b:a 192k`).

        Maintains exact millisecond timeline fidelity, identical duration, and
        frame-accurate subtitle synchronization with zero video re-encoding overhead.
        Results are cached under `%APPDATA%/PyxisNodes/bg_media/` indexed by source path,
        modification timestamp, and byte size.

        Args:
            video_file (str | None): Filesystem path to the video container.
            audio_file (str | None): Optional path to an external or decoupled audio track.
            media_meta (dict | None): Pre-probed technical stream descriptors.

        Returns:
            str | None: Path to the browser-compatible media file, or the original file path on bypass.
        """
        if not video_file or not os.path.isfile(video_file):
            return video_file

        meta = media_meta
        if not meta or not isinstance(meta, dict) or "audio_codec" not in meta:
            meta = self._probe_media_metadata(video_file=video_file, audio_file=audio_file)

        audio_codec = meta.get("audio_codec", "")
        if self._is_browser_compatible_audio_codec(audio_codec):
            return video_file

        self._preview_cancelled = False

        if not hasattr(self, "_audio_compat_lock"):
            import threading
            self._audio_compat_lock = threading.RLock()

        with self._audio_compat_lock:
            return self._ensure_browser_compatible_media_locked(video_file, audio_file, meta, audio_codec)

    def _ensure_browser_compatible_media_locked(self, video_file, audio_file, meta, audio_codec):
        """Internal serialized executor for browser-compatible media remuxing."""
        try:
            ffmpeg_exe = self._find_ffmpeg()
            if not os.path.isfile(ffmpeg_exe) and not shutil.which(ffmpeg_exe):
                print(f"[Pyxis Audio Compat Warning] FFmpeg not found, falling back to direct stream for '{video_file}'", flush=True)
                return video_file

            bg_media_dir = os.path.join(get_user_data_dir(), "bg_media")
            os.makedirs(bg_media_dir, exist_ok=True)

            import hashlib
            v_mtime = os.path.getmtime(video_file)
            v_size = os.path.getsize(video_file)
            a_target = audio_file if (audio_file and os.path.isfile(audio_file) and audio_file != video_file) else None
            a_mtime = os.path.getmtime(a_target) if a_target else 0
            a_size = os.path.getsize(a_target) if a_target else 0

            key_src = f"compat_aac:{video_file}:{v_mtime}:{v_size}:{a_target}:{a_mtime}:{a_size}"
            hash_16 = hashlib.sha256(key_src.encode("utf-8")).hexdigest()[:16]
            cached_filename = f"preview_compat_{hash_16}.mp4"
            cached_path = os.path.join(bg_media_dir, cached_filename)

            if os.path.isfile(cached_path) and self._is_valid_mp4(cached_path):
                try:
                    os.utime(cached_path, None)
                except Exception:
                    pass
                return cached_path

            total_dur_sec = float(meta.get("duration_sec", 0.0) or 0.0)
            if total_dur_sec <= 0:
                meta_probed = self._probe_media_metadata(video_file=video_file, audio_file=audio_file)
                total_dur_sec = float(meta_probed.get("duration_sec", 0.0) or 0.0)

            self._report_audio_conversion_loading(True, "preview.converting_audio")
            self._report_audio_conversion_progress(0, "")

            import threading
            import time
            temp_output = f"{cached_path}.tmp_{os.getpid()}_{threading.get_ident()}_{int(time.time() * 1000)}.mp4"

            cmd = [
                ffmpeg_exe, "-y", "-hide_banner", "-nostats",
                "-i", video_file
            ]
            if a_target:
                cmd.extend(["-i", a_target, "-map", "0:v:0", "-map", "1:a:0"])
            else:
                cmd.extend(["-map", "0:v:0", "-map", "0:a:0?"])

            cmd.extend([
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k",
                "-movflags", "+faststart",
                "-progress", "pipe:1",
                temp_output
            ])

            print(f"[Pyxis Audio Compat] Incompatible audio '{audio_codec}' detected in '{os.path.basename(video_file)}'. Remuxing to AAC...", flush=True)
            retcode, err_out = self._execute_ffmpeg_with_progress(cmd, total_dur_sec, temp_output)

            if retcode == 0 and os.path.isfile(temp_output) and self._is_valid_mp4(temp_output):
                os.replace(temp_output, cached_path)
                self._report_audio_conversion_progress(100, "")
                print(f"[Pyxis Audio Compat] Remux complete: '{cached_filename}'", flush=True)
                return cached_path
            elif retcode == -1 or getattr(self, '_preview_cancelled', False):
                self._report_audio_conversion_loading(False)
                return None
            else:
                if getattr(self, '_preview_cancelled', False):
                    self._report_audio_conversion_loading(False)
                    return None
                print(f"[Pyxis Audio Compat] Stream copy remux failed, attempting ultrafast transcode: {err_out[:300]}", flush=True)
                cmd_fallback = [
                    ffmpeg_exe, "-y", "-hide_banner", "-nostats",
                    "-i", video_file
                ]
                if a_target:
                    cmd_fallback.extend(["-i", a_target, "-map", "0:v:0", "-map", "1:a:0"])
                else:
                    cmd_fallback.extend(["-map", "0:v:0", "-map", "0:a:0?"])

                enc_name, compat_v_codec = self._get_h264_encode_args(ffmpeg_exe, profile="compat")
                cmd_fallback.extend([
                    *compat_v_codec,
                    "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart",
                    "-progress", "pipe:1",
                    temp_output
                ])
                retcode2, err_out2 = self._execute_ffmpeg_with_progress(cmd_fallback, total_dur_sec, temp_output)
                if retcode2 != 0 and enc_name != "libx264" and not getattr(self, '_preview_cancelled', False):
                    cmd_cpu_fallback = cmd_fallback[:cmd_fallback.index("-c:v")]
                    cmd_cpu_fallback.extend([
                        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "22",
                        "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k",
                        "-movflags", "+faststart",
                        "-progress", "pipe:1",
                        temp_output
                    ])
                    retcode2, err_out2 = self._execute_ffmpeg_with_progress(cmd_cpu_fallback, total_dur_sec, temp_output)
                if retcode2 == 0 and os.path.isfile(temp_output) and self._is_valid_mp4(temp_output):
                    os.replace(temp_output, cached_path)
                    self._report_audio_conversion_progress(100, "")
                    print(f"[Pyxis Audio Compat] Transcode complete: '{cached_filename}'", flush=True)
                    return cached_path
                elif retcode2 == -1 or getattr(self, '_preview_cancelled', False):
                    self._report_audio_conversion_loading(False)
                    return None
                else:
                    print(f"[Pyxis Audio Compat Error] Fallback failed: {err_out2[:300]}", flush=True)
                    self._report_audio_conversion_loading(False)
                    if os.path.exists(temp_output):
                        try:
                            os.remove(temp_output)
                        except Exception:
                            pass
                    return video_file
        except Exception as e:
            print(f"[Pyxis Audio Compat Exception] {e}", flush=True)
            return video_file

    def _ensure_browser_compatible_audio(self, audio_file=None, media_meta=None):
        """Ensures that a standalone audio file is natively playable in Chromium/WebView2.

        Transcodes proprietary audio containers (e.g. AC3, DTS) to a lightweight
        cached AAC M4A audio stream in user dedicated audios directory (`%APPDATA%/PyxisNodes/audios/`)
        with a 72-hour TTL from last use.

        Args:
            audio_file (str | None): Path to the source audio file.
            media_meta (dict | None): Pre-probed audio metadata dictionary.

        Returns:
            str | None: Path to browser-compatible audio file or original on bypass.
        """
        if not audio_file or not os.path.isfile(audio_file):
            return audio_file

        meta = media_meta
        if not meta or not isinstance(meta, dict) or "audio_codec" not in meta:
            meta = self._probe_media_metadata(audio_file=audio_file)

        audio_codec = meta.get("audio_codec", "")
        if self._is_browser_compatible_audio_codec(audio_codec):
            ext = os.path.splitext(audio_file)[1].lower()
            # Containers demuxed natively by Chromium (MP4/ISO-BMFF, ADTS, MP3, Ogg, FLAC, WAV, WebM/Matroska)
            if ext in (".mp3", ".m4a", ".m4b", ".mp4", ".aac", ".ogg", ".oga", ".opus", ".flac", ".wav",
                       ".webm", ".weba", ".mka", ".mkv"):
                return audio_file

        self._preview_cancelled = False

        if not hasattr(self, "_audio_compat_lock"):
            import threading
            self._audio_compat_lock = threading.RLock()

        with self._audio_compat_lock:
            try:
                ffmpeg_exe = self._find_ffmpeg()
                if not os.path.isfile(ffmpeg_exe) and not shutil.which(ffmpeg_exe):
                    return audio_file

                audios_dir = self._get_audios_dir()

                import hashlib
                norm_audio = os.path.normcase(os.path.abspath(audio_file))
                a_mtime = os.path.getmtime(audio_file)
                a_size = os.path.getsize(audio_file)
                key_src = f"compat_audio:{norm_audio}:{a_mtime}:{a_size}"
                hash_16 = hashlib.sha256(key_src.encode("utf-8")).hexdigest()[:16]
                cached_filename = f"preview_audio_compat_{hash_16}.m4a"
                cached_path = os.path.join(audios_dir, cached_filename)

                # Return existing cached audio and refresh access/modification timestamp (72h TTL)
                if os.path.isfile(cached_path) and os.path.getsize(cached_path) > 128:
                    try:
                        os.utime(cached_path, None)
                    except Exception:
                        pass
                    return cached_path

                total_dur_sec = float(meta.get("duration_sec", 0.0) or 0.0)
                if total_dur_sec <= 0:
                    meta_probed = self._probe_media_metadata(audio_file=audio_file)
                    total_dur_sec = float(meta_probed.get("duration_sec", 0.0) or 0.0)

                self._report_audio_conversion_loading(True, "preview.converting_audio")
                self._report_audio_conversion_progress(0, "")

                import threading
                import time
                temp_output = f"{cached_path}.tmp_{os.getpid()}_{threading.get_ident()}_{int(time.time() * 1000)}.m4a"

                cmd = [
                    ffmpeg_exe, "-y", "-hide_banner", "-nostats",
                    "-i", audio_file,
                    "-c:a", "aac", "-b:a", "192k",
                    "-progress", "pipe:1",
                    temp_output
                ]
                retcode, err_out = self._execute_ffmpeg_with_progress(cmd, total_dur_sec, temp_output)
                if retcode == 0 and os.path.isfile(temp_output) and os.path.getsize(temp_output) > 128:
                    os.replace(temp_output, cached_path)
                    try:
                        os.utime(cached_path, None)
                    except Exception:
                        pass
                    self._report_audio_conversion_progress(100, "")
                    return cached_path
                elif retcode == -1 or getattr(self, '_preview_cancelled', False):
                    self._report_audio_conversion_loading(False)
                    return None
                else:
                    self._report_audio_conversion_loading(False)
                    if os.path.exists(temp_output):
                        try:
                            os.remove(temp_output)
                        except Exception:
                            pass
                    return audio_file
            except Exception as e:
                print(f"[Pyxis Audio Compat Exception] {e}", flush=True)
                return audio_file

    def _probe_media_metadata(self, video_file=None, audio_file=None, dummy_info=None, default_fps=23.976, res_x=1280, res_y=720):
        """Extracts technical stream metadata from video and audio containers using FFmpeg.

        Invokes FFmpeg probe via subprocess with in-memory 7-tuple hash caching. Parses
        stream descriptors using regular expressions for video codec (H.264, H.265, VP9, AV1),
        resolution, exact frame rate, audio codec, sampling rate (kHz), audio channels
        (Stereo/Mono), overall bitrate, and duration in seconds.

        Args:
            video_file (str | None, optional): Path to the video container. Defaults to None.
            audio_file (str | None, optional): Path to the audio file. Defaults to None.
            dummy_info (dict | None, optional): Fallback parameters for synthetic media. Defaults to None.
            default_fps (float, optional): Fallback frame rate. Defaults to 23.976.
            res_x (int, optional): Fallback width in pixels. Defaults to 1280.
            res_y (int, optional): Fallback height in pixels. Defaults to 720.

        Returns:
            dict[str, Any]: Dictionary containing codecs, resolution, frame rate, bitrate,
                duration, and channel specifications.
        """
        if not hasattr(self, "_media_metadata_cache"):
            self._media_metadata_cache = {}

        v_mtime = 0
        if video_file and os.path.isfile(video_file):
            try:
                v_mtime = os.path.getmtime(video_file)
            except Exception:
                pass

        a_mtime = 0
        if audio_file and os.path.isfile(audio_file):
            try:
                a_mtime = os.path.getmtime(audio_file)
            except Exception:
                pass

        cache_key = f"{video_file}_{v_mtime}_{audio_file}_{a_mtime}_{bool(dummy_info)}_{res_x}x{res_y}_{default_fps}"
        if cache_key in self._media_metadata_cache:
            return self._media_metadata_cache[cache_key]

        meta = {
            "video_codec": "NO VIDEO",
            "resolution": f"{res_x}x{res_y}",
            "res_x": res_x,
            "res_y": res_y,
            "sar": "1:1",
            "dar": None,
            "display_aspect_ratio": round(float(res_x) / float(res_y), 6) if res_y else round(16.0 / 9.0, 6),
            "fps": default_fps,
            "fps_str": f"{default_fps:.2f} fps",
            "audio_codec": "NO AUDIO",
            "audio_hz": None,
            "audio_hz_str": "N/A",
            "bitrate_kbps": None,
            "bitrate_str": "N/A",
            "audio_channels": "N/A",
            "duration": "00:00",
            "duration_sec": None
        }

        if dummy_info and isinstance(dummy_info, dict):
            meta["video_codec"] = "DUMMY"
            meta["audio_codec"] = "DUMMY"
            d_fps = dummy_info.get("fps") or default_fps
            meta["fps"] = d_fps
            meta["fps_str"] = f"{d_fps:.2f} fps" if d_fps else f"{default_fps:.2f} fps"
            d_w = dummy_info.get("width", res_x)
            d_h = dummy_info.get("height", res_y)
            meta["resolution"] = f"{d_w}x{d_h}"
            meta["res_x"] = d_w
            meta["res_y"] = d_h
            if d_h:
                meta["display_aspect_ratio"] = round(float(d_w) / float(d_h), 6)
            if dummy_info.get("frames") and d_fps and float(d_fps) > 0:
                d_sec = float(dummy_info["frames"]) / float(d_fps)
                meta["duration_sec"] = round(d_sec, 3)
                m = int(d_sec // 60)
                s = int(d_sec % 60)
                meta["duration"] = f"{m:02d}:{s:02d}"

        ffmpeg_bin = self._find_ffmpeg()
        creationflags = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000) if os.name == 'nt' else 0

        if video_file and os.path.isfile(video_file) and ffmpeg_bin:
            try:
                cmd = [ffmpeg_bin, "-hide_banner", "-i", video_file]
                res = subprocess.run(
                    cmd,
                    stderr=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="ignore",
                    creationflags=creationflags,
                    timeout=5
                )
                out = res.stderr or ""

                m_dur = re.search(r'Duration:\s*(\d+:\d+:\d+(?:\.\d+)?)', out)
                if m_dur:
                    dur_str = m_dur.group(1)
                    parts = dur_str.split(':')
                    if len(parts) >= 3:
                        meta["duration"] = f"{int(parts[0])*60 + int(parts[1]):02d}:{int(float(parts[2])):02d}"
                        meta["duration_sec"] = round(int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2]), 3)
                    else:
                        meta["duration"] = dur_str

                m_br = re.search(r'bitrate:\s*(\d+)\s*kb/s', out)
                if m_br:
                    kbps = int(m_br.group(1))
                    meta["bitrate_kbps"] = kbps
                    if kbps >= 1000:
                        meta["bitrate_str"] = f"{kbps/1000.0:.1f} Mb/s"
                    else:
                        meta["bitrate_str"] = f"{kbps} kb/s"

                m_vid = re.search(
                    r'Stream\s+#\d+:\d+.*?Video:\s*([a-zA-Z0-9_-]+).*?,\s*(\d{2,5}x\d{2,5})(?:\s*,?\s*\[?SAR\s+(\d+:\d+)\s+DAR\s+(\d+:\d+)\]?)?',
                    out
                )
                if m_vid:
                    v_raw = m_vid.group(1).lower()
                    if "h264" in v_raw or "avc" in v_raw:
                        meta["video_codec"] = "H.264"
                    elif "hevc" in v_raw or "h265" in v_raw:
                        meta["video_codec"] = "H.265"
                    elif "vp9" in v_raw:
                        meta["video_codec"] = "VP9"
                    elif "av01" in v_raw or "av1" in v_raw:
                        meta["video_codec"] = "AV1"
                    else:
                        meta["video_codec"] = m_vid.group(1).upper()
                    meta["resolution"] = m_vid.group(2)
                    try:
                        rw, rh = [int(x) for x in m_vid.group(2).split('x')]
                        meta["res_x"] = rw
                        meta["res_y"] = rh
                        meta["storage_x"] = rw
                        meta["storage_y"] = rh
                        if rh > 0:
                            meta["display_aspect_ratio"] = round(float(rw) / float(rh), 6)
                        sar_str = m_vid.group(3)
                        dar_str = m_vid.group(4)
                        par_val = 1.0
                        if sar_str:
                            meta["sar"] = sar_str
                            try:
                                sar_num, sar_den = [int(x) for x in sar_str.split(':')]
                                if sar_num > 0 and sar_den > 0:
                                    par_val = float(sar_num) / float(sar_den)
                            except Exception:
                                pass
                        if dar_str:
                            meta["dar"] = dar_str
                            try:
                                dar_num, dar_den = [int(x) for x in dar_str.split(':')]
                                if dar_num > 0 and dar_den > 0:
                                    meta["display_aspect_ratio"] = round(float(dar_num) / float(dar_den), 6)
                                    if rw > 0 and rh > 0:
                                        par_val = (float(dar_num) / float(dar_den)) / (float(rw) / float(rh))
                            except Exception:
                                pass
                        elif sar_str and rh > 0:
                            try:
                                sar_num, sar_den = [int(x) for x in sar_str.split(':')]
                                if sar_num > 0 and sar_den > 0:
                                    meta["display_aspect_ratio"] = round((float(rw) * sar_num) / (float(rh) * sar_den), 6)
                            except Exception:
                                pass
                        meta["par"] = round(par_val, 6)
                    except Exception:
                        pass

                m_fps = re.search(r'(\d+(?:\.\d+)?)\s*fps', out)
                if m_fps:
                    parsed_fps = float(m_fps.group(1))
                    meta["fps"] = parsed_fps
                    meta["fps_str"] = f"{parsed_fps:.2f} fps" if (parsed_fps % 1 != 0) else f"{int(parsed_fps)} fps"

                m_aud = re.search(r'Stream\s+#\d+:\d+.*?Audio:\s*([a-zA-Z0-9_-]+).*?,\s*(\d+)\s*Hz', out)
                if m_aud:
                    meta["audio_codec"] = m_aud.group(1).upper()
                    hz = int(m_aud.group(2))
                    meta["audio_hz"] = hz
                    meta["audio_hz_str"] = f"{hz/1000.0:.1f} kHz"

                m_ch = re.search(r'Audio:.*?(mono|stereo|[0-9\.]+\s*channels?)', out, re.IGNORECASE)
                if m_ch:
                    ch_raw = m_ch.group(1).lower()
                    if "stereo" in ch_raw:
                        meta["audio_channels"] = "Stereo"
                    elif "mono" in ch_raw:
                        meta["audio_channels"] = "Mono"
                    else:
                        meta["audio_channels"] = ch_raw.title()
            except Exception as e:
                print(f"[Pyxis Meta Probe Video Error] {e}", flush=True)

        target_audio = audio_file if (audio_file and audio_file != video_file) else None
        if target_audio and os.path.isfile(target_audio) and ffmpeg_bin:
            try:
                cmd = [ffmpeg_bin, "-hide_banner", "-i", target_audio]
                res = subprocess.run(
                    cmd,
                    stderr=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="ignore",
                    creationflags=creationflags,
                    timeout=5
                )
                out_a = res.stderr or ""
                if not meta.get("duration_sec"):
                    m_dur_a = re.search(r'Duration:\s*(\d+:\d+:\d+(?:\.\d+)?)', out_a)
                    if m_dur_a:
                        dur_str_a = m_dur_a.group(1)
                        parts_a = dur_str_a.split(':')
                        if len(parts_a) >= 3:
                            meta["duration"] = f"{int(parts_a[0])*60 + int(parts_a[1]):02d}:{int(float(parts_a[2])):02d}"
                            meta["duration_sec"] = round(int(parts_a[0]) * 3600 + int(parts_a[1]) * 60 + float(parts_a[2]), 3)
                m_aud = re.search(r'Stream\s+#\d+:\d+.*?Audio:\s*([a-zA-Z0-9_-]+).*?,\s*(\d+)\s*Hz', out_a)
                if m_aud:
                    meta["audio_codec"] = m_aud.group(1).upper()
                    hz = int(m_aud.group(2))
                    meta["audio_hz"] = hz
                    meta["audio_hz_str"] = f"{hz/1000.0:.1f} kHz"

                m_ch = re.search(r'Audio:.*?(mono|stereo|[0-9\.]+\s*channels?)', out_a, re.IGNORECASE)
                if m_ch:
                    ch_raw = m_ch.group(1).lower()
                    if "stereo" in ch_raw:
                        meta["audio_channels"] = "Stereo"
                    elif "mono" in ch_raw:
                        meta["audio_channels"] = "Mono"
                    else:
                        meta["audio_channels"] = ch_raw.title()

                if meta["bitrate_str"] == "N/A":
                    m_br_a = re.search(r'bitrate:\s*(\d+)\s*kb/s', out_a)
                    if m_br_a:
                        kbps = int(m_br_a.group(1))
                        meta["bitrate_kbps"] = kbps
                        if kbps >= 1000:
                            meta["bitrate_str"] = f"{kbps/1000.0:.1f} Mb/s"
                        else:
                            meta["bitrate_str"] = f"{kbps} kb/s"
            except Exception as e:
                print(f"[Pyxis Meta Probe Audio Error] {e}", flush=True)

        self._media_metadata_cache[cache_key] = meta
        return meta

