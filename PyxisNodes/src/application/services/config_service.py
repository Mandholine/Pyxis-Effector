# -*- coding: utf-8 -*-
"""User configuration, custom themes, code templates, script validation, and temp cache management."""

import json
import os
import re
import sys
import traceback
import webview
from paths import get_user_data_dir
from infrastructure.filesystem import atomic_write as _atomic_write


class ConfigServiceMixin:
    """User configuration, custom themes, code templates, script validation, and temp cache management."""

    def _get_config_path(self):
        """Resolves the absolute path to user_config.json under the user's APPDATA directory."""
        pyxis_config_dir = get_user_data_dir()
        os.makedirs(pyxis_config_dir, exist_ok=True)
        return os.path.join(pyxis_config_dir, "user_config.json")

    def _get_bg_media_dir(self):
        """Resolves the directory storing background video and poster assets."""
        bg_media_dir = os.path.join(get_user_data_dir(), "bg_media")
        os.makedirs(bg_media_dir, exist_ok=True)
        return bg_media_dir

    def _get_audios_dir(self):
        """Resolves the dedicated directory storing cached browser-compatible audio assets."""
        audios_dir = os.path.join(get_user_data_dir(), "audios")
        os.makedirs(audios_dir, exist_ok=True)
        return audios_dir

    def _get_bg_image_path(self):
        """Resolves the active background image path (preferring WebP over PNG)."""
        pyxis_config_dir = get_user_data_dir()
        os.makedirs(pyxis_config_dir, exist_ok=True)
        webp_path = os.path.join(pyxis_config_dir, "bg_image.webp")
        png_path = os.path.join(pyxis_config_dir, "bg_image.png")
        if not os.path.exists(webp_path) and os.path.exists(png_path):
            return png_path
        return webp_path

    def _get_default_back_path(self):
        """Locates the default bundled background image across multiple candidate paths."""
        script_dir = os.path.dirname(os.path.abspath(__file__))
        pyxis_config_dir = get_user_data_dir()
        candidates = [
            os.path.join(script_dir, "..", "web", "default_back.webp"),
            os.path.join(script_dir, "web", "default_back.webp"),
            os.path.join(script_dir, "..", "default_back.webp"),
            os.path.join(script_dir, "default_back.webp"),
            os.path.join(pyxis_config_dir, "default_back.webp")
        ]
        for c in candidates:
            if os.path.isfile(c):
                return c
        return None

    def _get_bg_media_info(self):
        """Inspects and returns metadata regarding active background video or image.

        Returns:
            dict[str, Any]: Dictionary detailing `has_bg`, `media_type` ('video',
                'image', or 'none'), loopback media streaming URLs, poster URLs,
                or base64 data URLs.
        """
        pyxis_config_dir = get_user_data_dir()
        bg_media_dir = os.path.join(pyxis_config_dir, "bg_media")

        poster_path = os.path.join(bg_media_dir, "bg_poster.webp")
        active_video = None
        for ext in [".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v"]:
            v_check = os.path.join(bg_media_dir, f"bg_video{ext}")
            if os.path.exists(v_check):
                active_video = v_check
                break

        webp_path = os.path.join(pyxis_config_dir, "bg_image.webp")
        png_path = os.path.join(pyxis_config_dir, "bg_image.png")
        active_image = webp_path if os.path.exists(webp_path) else (png_path if os.path.exists(png_path) else None)

        if active_video:
            mtime = int(os.path.getmtime(active_video) * 1000) if os.path.exists(active_video) else 0
            v_url = self._build_media_file_url(active_video, timestamp=mtime)
            p_mtime = int(os.path.getmtime(poster_path) * 1000) if os.path.exists(poster_path) else 0
            p_url = self._build_media_file_url(poster_path, timestamp=p_mtime) if os.path.exists(poster_path) else ""
            return {
                "has_bg": True,
                "media_type": "video",
                "video_url": v_url,
                "poster_url": p_url,
                "data_url": "",
                "is_default": False
            }
        elif active_image:
            try:
                import base64
                import mimetypes
                mime_type, _ = mimetypes.guess_type(active_image)
                mime_type = mime_type or ("image/webp" if active_image.endswith(".webp") else "image/png")
                with open(active_image, "rb") as img_file:
                    encoded = base64.b64encode(img_file.read()).decode("utf-8")
                data_url = f"data:{mime_type};base64,{encoded}"
                return {
                    "has_bg": True,
                    "media_type": "image",
                    "video_url": "",
                    "poster_url": "",
                    "data_url": data_url,
                    "is_default": False
                }
            except Exception as e:
                print("Pyxis: error encoding background image", e)

        no_bg = False
        try:
            config_path = self._get_config_path()
            if os.path.exists(config_path):
                with open(config_path, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                    no_bg = bool(cfg.get("no_bg", False))
        except Exception:
            pass

        if not no_bg:
            default_back = self._get_default_back_path()
            if default_back:
                try:
                    import base64
                    with open(default_back, "rb") as img_file:
                        encoded = base64.b64encode(img_file.read()).decode("utf-8")
                    data_url = f"data:image/webp;base64,{encoded}"
                    return {
                        "has_bg": True,
                        "media_type": "image",
                        "video_url": "",
                        "poster_url": "",
                        "data_url": data_url,
                        "is_default": True
                    }
                except Exception as e:
                    print("Pyxis: error encoding default background", e)

        return {
            "has_bg": False,
            "media_type": "none",
            "video_url": "",
            "poster_url": "",
            "data_url": "",
            "is_default": False
        }

    def get_user_config(self):
        """Loads and returns user configuration settings merged with default values.

        Reads from `%APPDATA%/PyxisNodes/user_config.json`, backfilling missing
        attributes with defaults (theme, grid snapping, undo steps, background
        media opacity and mode, language, telemetry scales).

        Returns:
            dict[str, Any]: Merged configuration dictionary.
        """
        config = {
            "theme": "teal",
            "grid_mode": 1,
            "undo_steps": 30,
            "bg_image_mode": "cover",
            "bg_image_opacity": 0.85,
            "has_bg_image": False,
            "bg_media_type": "none",
            "convert_video": True,
            "daemon_mode": True,
            "language": "es",
            "active_template_id": None,
            "active_template_name": None,
            "telemetry_scales": {
                "render_ms": "auto",
                "total_kb": "auto",
                "largest_kb": "auto",
                "objects": "auto"
            },
            "telemetry_active_metrics": {
                "render_ms": True,
                "total_kb": True,
                "largest_kb": False,
                "objects": False
            }
        }
        try:
            config_path = self._get_config_path()
            if os.path.exists(config_path):
                with open(config_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        config.update(loaded)

            bg_info = self._get_bg_media_info()
            config["has_bg_image"] = bg_info["has_bg"]
            config["bg_media_type"] = bg_info["media_type"]
            config["is_default_bg"] = bg_info.get("is_default", False)
        except Exception as e:
            print("Pyxis: error reading user_config", e)
        return config

    def get_bg_image_data(self):
        """Retrieves base64 data URL for the configured background image.

        Returns:
            str: Base64 data URL or empty string if no image background is configured.
        """
        try:
            info = self._get_bg_media_info()
            return info.get("data_url", "")
        except Exception as e:
            print("Pyxis: error getting background image data", e)
        return ""

    def get_bg_media_data(self):
        """Retrieves the complete background media information dictionary.

        Returns:
            dict[str, Any]: Media metadata dictionary.
        """
        try:
            return self._get_bg_media_info()
        except Exception as e:
            print("Pyxis: error getting background media data", e)
            return {"has_bg": False, "media_type": "none", "video_url": "", "poster_url": "", "data_url": "", "is_default": False}

    def save_user_config(self, payload):
        """Persists updated user settings atomically to user_config.json.

        Supports removal of existing background assets when requested, validates
        theme identifiers and telemetry scales, persists configuration atomically,
        and dynamically updates daemon mode on the active daemon server.

        Args:
            payload (dict | str): Updated configuration dictionary or JSON string.

        Returns:
            bool: True if configuration was successfully persisted, False otherwise.
        """
        try:
            config_data = payload if isinstance(payload, dict) else json.loads(payload)
            is_removing_bg = bool(config_data.get("remove_bg_image", False) or config_data.get("remove_bg_media", False))
            
            if is_removing_bg:
                pyxis_config_dir = get_user_data_dir()
                bg_media_dir = os.path.join(pyxis_config_dir, "bg_media")

                for f in ["bg_image.webp", "bg_image.png"]:
                    p = os.path.join(pyxis_config_dir, f)
                    if os.path.exists(p):
                        try: os.remove(p)
                        except OSError: pass
                for ext in [".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v"]:
                    p = os.path.join(bg_media_dir, f"bg_video{ext}")
                    if os.path.exists(p):
                        try: os.remove(p)
                        except OSError: pass
                poster_p = os.path.join(bg_media_dir, "bg_poster.webp")
                if os.path.exists(poster_p):
                    try: os.remove(poster_p)
                    except OSError: pass

            config_path = self._get_config_path()
            existing_config = {}
            if os.path.exists(config_path):
                try:
                    with open(config_path, "r", encoding="utf-8") as f:
                        loaded_existing = json.load(f)
                        if isinstance(loaded_existing, dict):
                            existing_config = loaded_existing
                except Exception:
                    pass

            is_daemon = bool(config_data["daemon_mode"]) if "daemon_mode" in config_data else bool(existing_config.get("daemon_mode", True))
            saved_theme = config_data.get("theme", existing_config.get("theme", "teal"))
            if saved_theme in ["obsidian", "cyber", "slate", "nordic"]:
                saved_theme = "teal"

            if is_removing_bg:
                no_bg = True
            elif "no_bg" in config_data:
                no_bg = bool(config_data["no_bg"])
            elif "has_bg_image" in config_data:
                if config_data["has_bg_image"] is True:
                    no_bg = False
                elif config_data["has_bg_image"] is False:
                    no_bg = True
                else:
                    no_bg = bool(existing_config.get("no_bg", False))
            else:
                no_bg = bool(existing_config.get("no_bg", False))

            if no_bg:
                bg_info = {"has_bg": False, "media_type": "none", "is_default": False}
            else:
                bg_info = self._get_bg_media_info()

            active_tpl_id = config_data.get("active_template_id", existing_config.get("active_template_id", None))
            active_tpl_name = config_data.get("active_template_name", existing_config.get("active_template_name", None))
            if "active_template_id" in config_data and config_data["active_template_id"] is None:
                active_tpl_id = None
                active_tpl_name = None

            grid_mode = config_data["grid_mode"] if "grid_mode" in config_data else existing_config.get("grid_mode", 1)
            try:
                grid_mode = int(grid_mode)
            except (ValueError, TypeError):
                grid_mode = 1

            undo_steps = config_data["undo_steps"] if "undo_steps" in config_data else existing_config.get("undo_steps", 30)
            try:
                undo_steps = int(undo_steps)
            except (ValueError, TypeError):
                undo_steps = 30

            bg_image_mode = config_data["bg_image_mode"] if "bg_image_mode" in config_data else existing_config.get("bg_image_mode", "cover")
            
            bg_image_opacity = config_data["bg_image_opacity"] if "bg_image_opacity" in config_data else existing_config.get("bg_image_opacity", 0.85)
            try:
                bg_image_opacity = float(bg_image_opacity)
            except (ValueError, TypeError):
                bg_image_opacity = 0.85

            convert_video = bool(config_data["convert_video"]) if "convert_video" in config_data else bool(existing_config.get("convert_video", True))
            language = config_data.get("language", existing_config.get("language", "es"))
            window_state = config_data.get("window_state", existing_config.get("window_state", getattr(self, "_saved_window_state", {})))

            default_tel_scales = {
                "render_ms": "auto",
                "total_kb": "auto",
                "largest_kb": "auto",
                "objects": "auto"
            }
            raw_tel_scales = config_data.get("telemetry_scales", existing_config.get("telemetry_scales", default_tel_scales))
            telemetry_scales = dict(default_tel_scales)
            if isinstance(raw_tel_scales, dict):
                for k in default_tel_scales:
                    if k in raw_tel_scales and raw_tel_scales[k] is not None:
                        telemetry_scales[k] = str(raw_tel_scales[k])

            default_tel_metrics = {
                "render_ms": True,
                "total_kb": True,
                "largest_kb": False,
                "objects": False
            }
            raw_tel_metrics = config_data.get("telemetry_active_metrics", existing_config.get("telemetry_active_metrics", default_tel_metrics))
            telemetry_active_metrics = dict(default_tel_metrics)
            if isinstance(raw_tel_metrics, dict):
                for k in default_tel_metrics:
                    if k in raw_tel_metrics:
                        telemetry_active_metrics[k] = bool(raw_tel_metrics[k])

            clean_config = {
                "theme": saved_theme,
                "grid_mode": grid_mode,
                "undo_steps": undo_steps,
                "bg_image_mode": bg_image_mode,
                "bg_image_opacity": bg_image_opacity,
                "has_bg_image": bg_info["has_bg"],
                "bg_media_type": bg_info["media_type"],
                "is_default_bg": bg_info.get("is_default", False),
                "no_bg": no_bg,
                "convert_video": convert_video,
                "daemon_mode": is_daemon,
                "language": language,
                "window_state": window_state,
                "active_template_id": active_tpl_id,
                "active_template_name": active_tpl_name,
                "telemetry_scales": telemetry_scales,
                "telemetry_active_metrics": telemetry_active_metrics
            }
            if "dependency_check" in existing_config:
                clean_config["dependency_check"] = existing_config["dependency_check"]

            _atomic_write(config_path, json.dumps(clean_config, ensure_ascii=False, indent=2))

            if hasattr(self, "_daemon_server") and self._daemon_server:
                self._daemon_server.daemon_mode = is_daemon

            return True
        except Exception as e:
            print("Pyxis: error saving user_config", e)
            return False

    def _get_themes_dir(self):
        """Resolves the directory storing individual user theme JSON files."""
        pyxis_themes_dir = os.path.join(get_user_data_dir(), "themes")
        os.makedirs(pyxis_themes_dir, exist_ok=True)
        return pyxis_themes_dir

    def _get_custom_themes_path(self):
        """Resolves the path to the consolidated custom_themes.json file."""
        pyxis_config_dir = get_user_data_dir()
        os.makedirs(pyxis_config_dir, exist_ok=True)
        return os.path.join(pyxis_config_dir, "custom_themes.json")

    def get_custom_themes(self):
        """Loads and aggregates all custom UI themes from disk.

        Scans both the legacy consolidated `custom_themes.json` and the dedicated
        `themes/` folder, tagging each theme with `isCustom: True`.

        Returns:
            dict[str, dict[str, Any]]: Mapping of theme IDs to theme definitions.
        """
        themes = {}
        try:
            path = self._get_custom_themes_path()
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    c_data = json.load(f)
                    if isinstance(c_data, dict):
                        for k, v in c_data.items():
                            if isinstance(v, dict) and v.get("id"):
                                v["isCustom"] = True
                                themes[v["id"]] = v

            themes_dir = self._get_themes_dir()
            if os.path.exists(themes_dir):
                for fname in os.listdir(themes_dir):
                    if fname.lower().endswith(".json"):
                        fpath = os.path.join(themes_dir, fname)
                        try:
                            with open(fpath, "r", encoding="utf-8") as f:
                                t_data = json.load(f)
                                if isinstance(t_data, dict) and t_data.get("id"):
                                    t_data["isCustom"] = True
                                    themes[t_data["id"]] = t_data
                        except Exception as fe:
                            print(f"Pyxis: error loading individual theme {fname}: {fe}")
        except Exception as e:
            print("Pyxis: error reading custom_themes", e)
        return themes

    def save_custom_themes(self, payload):
        """Persists multiple custom themes to disk atomically.

        Args:
            payload (dict | str): Theme mapping or JSON string.

        Returns:
            bool: True if themes were saved successfully, False on error.
        """
        try:
            themes = payload if isinstance(payload, dict) else json.loads(payload)
            themes_dir = self._get_themes_dir()
            for t_id, t_data in themes.items():
                if isinstance(t_data, dict) and t_data.get("id"):
                    t_data["isCustom"] = True
                    safe_fn = "".join(c for c in t_id if c.isalnum() or c in ("-", "_")) + ".json"
                    _atomic_write(os.path.join(themes_dir, safe_fn), json.dumps(t_data, ensure_ascii=False, indent=2))

            path = self._get_custom_themes_path()
            _atomic_write(path, json.dumps(themes, ensure_ascii=False, indent=2))
            return True
        except Exception as e:
            print("Pyxis: error saving custom_themes", e)
            return False

    def save_custom_theme(self, payload):
        """Saves or updates a single custom UI theme atomically.

        Writes both an individual file in `%APPDATA%/PyxisNodes/themes/` and
        synchronises the entry in `custom_themes.json`.

        Args:
            payload (dict | str): Theme dictionary or JSON string containing 'id'.

        Returns:
            bool: True if the theme was saved, False otherwise.
        """
        try:
            theme_data = payload if isinstance(payload, dict) else json.loads(payload)
            theme_id = theme_data.get("id")
            if not theme_id:
                return False
            theme_data["isCustom"] = True
            
            themes_dir = self._get_themes_dir()
            safe_fn = "".join(c for c in theme_id if c.isalnum() or c in ("-", "_")) + ".json"
            ind_path = os.path.join(themes_dir, safe_fn)
            _atomic_write(ind_path, json.dumps(theme_data, ensure_ascii=False, indent=2))

            path = self._get_custom_themes_path()
            themes = {}
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        themes = json.load(f)
                except Exception:
                    themes = {}
            themes[theme_id] = theme_data
            _atomic_write(path, json.dumps(themes, ensure_ascii=False, indent=2))
            return True
        except Exception as e:
            print("Pyxis: error saving custom_theme", e)
            return False

    def delete_custom_theme(self, theme_id):
        """Deletes a custom theme from both the consolidated file and individual storage.

        Args:
            theme_id (str): Unique theme identifier to delete.

        Returns:
            bool: True if deletion succeeded, False otherwise.
        """
        try:
            path = self._get_custom_themes_path()
            themes = {}
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        themes = json.load(f)
                except Exception:
                    themes = {}
            if theme_id in themes:
                del themes[theme_id]
                _atomic_write(path, json.dumps(themes, ensure_ascii=False, indent=2))

            themes_dir = self._get_themes_dir()
            if os.path.exists(themes_dir):
                safe_fn = "".join(c for c in theme_id if c.isalnum() or c in ("-", "_")) + ".json"
                ind_path = os.path.join(themes_dir, safe_fn)
                if os.path.exists(ind_path):
                    try:
                        os.remove(ind_path)
                    except Exception:
                        pass

                for fname in list(os.listdir(themes_dir)):
                    if fname.lower().endswith(".json"):
                        fpath = os.path.join(themes_dir, fname)
                        try:
                            with open(fpath, "r", encoding="utf-8") as f:
                                data = json.load(f)
                            if isinstance(data, dict) and data.get("id") == theme_id:
                                os.remove(fpath)
                        except Exception:
                            pass

            return True
        except Exception as e:
            print("Pyxis: error deleting custom_theme", e)
            return False

    @staticmethod
    def cleanup_temp_files(max_age_hours=72, force_all=False):
        """Deletes temporary files and cache fragments older than max_age_hours (default 72h).

        Purges expired files from `temp_cache`, `temp`, `fonts`, and preview
        media files in `bg_media` (`preview_bg_*`, `export_bg_*`).

        Args:
            max_age_hours (int, optional): Cut-off threshold in hours. Defaults to 72.
            force_all (bool, optional): If True, unlinks all files regardless of age.

        Returns:
            dict[str, Any]: Summary containing `cleaned_files` count and `freed_bytes`.
        """
        import time
        try:
            pyxis_dir = get_user_data_dir()
            if not os.path.exists(pyxis_dir):
                return {"cleaned_files": 0, "freed_bytes": 0}

            now = time.time()
            cutoff_sec = max_age_hours * 3600
            cleaned_files = 0
            freed_bytes = 0

            def _is_expired(fp):
                if force_all:
                    return True
                try:
                    mt = os.path.getmtime(fp)
                    try:
                        at = os.path.getatime(fp)
                    except Exception:
                        at = mt
                    last_used = max(mt, at)
                    return (now - last_used > cutoff_sec)
                except Exception:
                    return False

            temp_cache_dir = os.path.join(pyxis_dir, "temp_cache")
            if os.path.isdir(temp_cache_dir):
                for fname in os.listdir(temp_cache_dir):
                    fpath = os.path.join(temp_cache_dir, fname)
                    if os.path.isfile(fpath):
                        try:
                            if _is_expired(fpath):
                                size = os.path.getsize(fpath)
                                os.remove(fpath)
                                cleaned_files += 1
                                freed_bytes += size
                        except Exception:
                            pass

            temp_dir = os.path.join(pyxis_dir, "temp")
            if os.path.isdir(temp_dir):
                for root, dirs, files in os.walk(temp_dir):
                    for fname in files:
                        fpath = os.path.join(root, fname)
                        if os.path.isfile(fpath):
                            try:
                                if _is_expired(fpath):
                                    size = os.path.getsize(fpath)
                                    os.remove(fpath)
                                    cleaned_files += 1
                                    freed_bytes += size
                            except Exception:
                                pass

            fonts_dir = os.path.join(pyxis_dir, "fonts")
            if os.path.isdir(fonts_dir):
                for fname in os.listdir(fonts_dir):
                    fpath = os.path.join(fonts_dir, fname)
                    if os.path.isfile(fpath):
                        try:
                            if _is_expired(fpath):
                                size = os.path.getsize(fpath)
                                os.remove(fpath)
                                cleaned_files += 1
                                freed_bytes += size
                        except Exception:
                            pass

            bg_media_dir = os.path.join(pyxis_dir, "bg_media")
            if os.path.isdir(bg_media_dir):
                for fname in os.listdir(bg_media_dir):
                    if not (fname.startswith("preview_bg_") or fname.startswith("export_bg_") or fname.startswith("preview_compat_")):
                        continue
                    fpath = os.path.join(bg_media_dir, fname)
                    if os.path.isfile(fpath):
                        try:
                            if _is_expired(fpath):
                                size = os.path.getsize(fpath)
                                os.remove(fpath)
                                cleaned_files += 1
                                freed_bytes += size
                        except Exception:
                            pass

            audios_dir = os.path.join(pyxis_dir, "audios")
            if os.path.isdir(audios_dir):
                for fname in os.listdir(audios_dir):
                    fpath = os.path.join(audios_dir, fname)
                    if os.path.isfile(fpath):
                        try:
                            if _is_expired(fpath):
                                size = os.path.getsize(fpath)
                                os.remove(fpath)
                                cleaned_files += 1
                                freed_bytes += size
                        except Exception:
                            pass

            if cleaned_files > 0:
                print(f"[Pyxis Auto-Cleanup] Purga completada (> {max_age_hours}h): {cleaned_files} archivos eliminados, {freed_bytes / (1024*1024):.2f} MB liberados.", flush=True)

            return {"cleaned_files": cleaned_files, "freed_bytes": freed_bytes}
        except Exception as e:
            print(f"[Pyxis Auto-Cleanup Error] {e}", flush=True)
            return {"cleaned_files": 0, "freed_bytes": 0, "error": str(e)}

    def clean_temp_cache(self, max_age_hours=72, force_all=False):
        """Convenience alias for cleanup_temp_files."""
        return self.cleanup_temp_files(max_age_hours=max_age_hours, force_all=force_all)

    def export_theme_dialog(self, payload):
        """Displays a native file save dialogue to export a theme JSON document.

        Uses PyWebView's `create_file_dialog` with Tkinter fallback if webview
        dialogues are unavailable.

        Args:
            payload (dict | str): Theme data to export.

        Returns:
            dict[str, Any]: Status dictionary containing `success`, exported `path`,
                or `cancelled` flag.
        """
        try:
            theme = payload if isinstance(payload, dict) else json.loads(payload)
            theme_name = theme.get("name", "Tema_Pyxis").replace(" ", "_")
            default_fn = f"{theme_name}.json"

            save_path = None
            if hasattr(webview, "windows") and webview.windows:
                window = webview.windows[0]
                save_flag = getattr(webview, 'FileDialog', None).SAVE if hasattr(webview, 'FileDialog') else webview.SAVE_DIALOG
                result = window.create_file_dialog(
                    save_flag,
                    save_filename=default_fn,
                    file_types=("Pyxis Theme File (*.json)", "All Files (*.*)"),
                )
                if result:
                    save_path = result if isinstance(result, str) else result[0]

            if not save_path:
                try:
                    import tkinter as tk
                    from tkinter import filedialog
                    root = tk.Tk()
                    root.withdraw()
                    root.attributes("-topmost", True)
                    save_path = filedialog.asksaveasfilename(
                        title="Export Pyxis Theme",
                        defaultextension=".json",
                        initialfile=default_fn,
                        filetypes=[("Pyxis Theme File", "*.json"), ("All Files", "*.*")]
                    )
                    root.destroy()
                except Exception as e:
                    print("[Pyxis export theme tkinter warning]", e, flush=True)

            if not save_path:
                return {"success": False, "cancelled": True}

            _atomic_write(save_path, json.dumps(theme, ensure_ascii=False, indent=2))
            return {"success": True, "path": save_path, "theme_name": theme.get("name")}
        except Exception as e:
            print("[Pyxis export_theme_dialog error]", e, flush=True)
            return {"success": False, "error": str(e)}

    def import_theme_dialog(self):
        """Displays a native file open dialogue to import a theme JSON document.

        Validates the structure of the loaded theme, assigns a fallback ID if missing,
        marks `isCustom: True`, and persists to custom themes storage.

        Returns:
            dict[str, Any]: Status dictionary containing imported `theme` or `cancelled` flag.
        """
        try:
            import time
            open_path = None
            if hasattr(webview, "windows") and webview.windows:
                window = webview.windows[0]
                open_flag = getattr(webview, 'FileDialog', None).OPEN if hasattr(webview, 'FileDialog') else webview.OPEN_DIALOG
                result = window.create_file_dialog(
                    open_flag,
                    file_types=("Pyxis Theme File (*.json)", "All Files (*.*)"),
                    allow_multiple=False
                )
                if result:
                    open_path = result if isinstance(result, str) else result[0]

            if not open_path:
                try:
                    import tkinter as tk
                    from tkinter import filedialog
                    root = tk.Tk()
                    root.withdraw()
                    root.attributes("-topmost", True)
                    open_path = filedialog.askopenfilename(
                        title="Import Pyxis Theme",
                        filetypes=[("Pyxis Theme File", "*.json"), ("All Files", "*.*")]
                    )
                    root.destroy()
                except Exception as e:
                    print("[Pyxis import theme tkinter warning]", e, flush=True)

            if not open_path or not os.path.exists(open_path):
                return {"success": False, "cancelled": True}

            with open(open_path, "r", encoding="utf-8") as f:
                theme_data = json.load(f)

            if not isinstance(theme_data, dict) or ("canvasBg" not in theme_data and "categories" not in theme_data and "name" not in theme_data):
                return {"success": False, "error": "File does not contain a valid Pyxis theme structure"}

            if "id" not in theme_data or not theme_data["id"]:
                theme_data["id"] = f"imported_{int(time.time() * 1000)}"
            theme_data["isCustom"] = True

            self.save_custom_theme(theme_data)
            return {"success": True, "theme": theme_data}
        except Exception as e:
            print("[Pyxis import_theme_dialog error]", e, flush=True)
            return {"success": False, "error": str(e)}

    def _get_code_templates_path(self):
        """Resolves the path to the user code snippet templates configuration file."""
        pyxis_config_dir = get_user_data_dir()
        os.makedirs(pyxis_config_dir, exist_ok=True)
        return os.path.join(pyxis_config_dir, "user_code_templates.json")

    def get_code_templates(self):
        """Loads and returns user code snippet presets from user_code_templates.json.

        Returns:
            dict[str, Any]: Dictionary of code templates.
        """
        try:
            path = self._get_code_templates_path()
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception as e:
            print("Pyxis: error reading user_code_templates", e)
        return {}

    def save_code_templates(self, payload):
        """Persists user code snippet presets atomically to user_code_templates.json.

        Args:
            payload (dict | str): Presets dictionary or JSON string.

        Returns:
            bool: True if saved successfully, False on error.
        """
        try:
            templates = payload if isinstance(payload, dict) else json.loads(payload)
            path = self._get_code_templates_path()
            _atomic_write(path, json.dumps(templates, ensure_ascii=False, indent=2))
            return True
        except Exception as e:
            print("Pyxis: error saving user_code_templates", e)
            return False

    def validate_script_syntax(self, script, language="Python"):
        """Validates the syntax of Python or Lua user script snippets.

        Applies regex pre-processing to handle Pyxis-specific shorthand unit
        suffixes (such as `40Line`, `40ms`, `10f`, `5r`, `40li`) preventing
        false-positive parse failures. Uses Python's `ast.parse` for Python
        code and `lupa.LuaRuntime` for Lua scripts (with fallback to client-side
        JS verification if `lupa` is not installed).

        Args:
            script (str): Script text to validate.
            language (str, optional): Target language ("Python" or "Lua"). Defaults to "Python".

        Returns:
            dict[str, Any]: Validation result containing `valid: bool`, optional
                `line: int`, and `error: str | None`.
        """
        script_str = str(script or "").strip()
        if not script_str:
            return {"valid": True, "error": None}

        lang = str(language or "Python").strip().lower()
        if lang == "python":
            import ast
            # Preprocess code to handle implicit multiplication and unit suffixes (e.g., 40Line -> 40 * Line, 40ms -> 40 * ms)
            # so ast.parse does not raise false positive 'invalid decimal literal' for Pyxis shorthand expressions.
            sanitized_str = re.sub(r'(?<!0[xXbBoO])(\b\d+(?:\.\d+)?)(?![eE][+-]?\d+)([a-zA-Z_]\w*)', r'\1 * \2', script_str)
            try:
                ast.parse(sanitized_str, "<pyxis_script>", "exec")
                return {"valid": True, "error": None}
            except SyntaxError as se:
                msg = f"SyntaxError line {se.lineno}: {se.msg}"
                return {"valid": False, "line": se.lineno, "error": msg}
            except Exception as e:
                return {"valid": False, "line": 1, "error": str(e)}
        elif lang == "lua":
            try:
                import lupa
                # Preprocess Pyxis shorthand unit suffixes (e.g., 10f -> (10 * 40.0), 5r -> (5 * 1.0), 40li -> 40 * li)
                # so lupa compiler does not flag Pyxis shorthand units as syntax errors.
                sanitized_str = re.sub(r'(?<![a-zA-Z0-9_])([+-]?\d+(?:\.\d+)?)\s*(li|lo|m1|m2|l1|l2)\b', r'\1 * \2', script_str)
                sanitized_str = re.sub(r'(?<![a-zA-Z0-9_])([+-]?\d+(?:\.\d+)?)\s*f\b', r'(\1 * 40.0)', sanitized_str)
                sanitized_str = re.sub(r'(?<![a-zA-Z0-9_])([+-]?\d+(?:\.\d+)?)\s*r\b', r'(\1 * 1.0)', sanitized_str)

                lua = lupa.LuaRuntime()
                lua.execute(f"function _pyxis_syntax_chk()\n{sanitized_str}\nend")
                return {"valid": True, "error": None}
            except (ImportError, ModuleNotFoundError):
                # Defer Lua syntax checking to frontend JS validator if lupa is missing
                return {"valid": True, "error": None}
            except Exception as le:
                err_str = str(le)
                m_line = re.search(r':(\d+):', err_str)
                raw_line = int(m_line.group(1)) if m_line else 1
                line_num = max(1, raw_line - 1)
                clean_err = re.sub(r'^.*?:\d+:\s*', '', err_str)
                clean_err = clean_err.replace("_pyxis_syntax_chk", "script")
                return {"valid": False, "line": line_num, "error": f"Lua Error line {line_num}: {clean_err}"}
        return {"valid": True, "error": None}

