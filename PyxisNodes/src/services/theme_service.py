"""Custom UI theme storage, CRUD, and import/export service."""

import json
import os
import time
from typing import Any, Callable, Dict, Optional

from infrastructure.paths import get_user_data_dir
from services.io_utils import atomic_write


class ThemeService:
    """Service managing user-created UI themes and JSON import/export."""

    def __init__(self, user_data_dir_provider: Callable[[], str] = get_user_data_dir) -> None:
        """Initialize the theme service with a user data directory provider."""
        self._user_data_dir_provider = user_data_dir_provider

    def _get_themes_dir(self) -> str:
        """Resolve and create the directory storing individual user theme JSON files."""
        pyxis_themes_dir = os.path.join(self._user_data_dir_provider(), "themes")
        os.makedirs(pyxis_themes_dir, exist_ok=True)
        return pyxis_themes_dir

    def _get_custom_themes_path(self) -> str:
        """Resolve the path to the consolidated custom_themes.json file."""
        pyxis_config_dir = self._user_data_dir_provider()
        os.makedirs(pyxis_config_dir, exist_ok=True)
        return os.path.join(pyxis_config_dir, "custom_themes.json")

    def get_custom_themes(self) -> Dict[str, Dict[str, Any]]:
        """Load and aggregate all custom UI themes from consolidated and per-theme files."""
        themes: Dict[str, Dict[str, Any]] = {}
        try:
            path = self._get_custom_themes_path()
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as handle:
                    c_data = json.load(handle)
                    if isinstance(c_data, dict):
                        for _, val in c_data.items():
                            if isinstance(val, dict) and val.get("id"):
                                val["isCustom"] = True
                                themes[val["id"]] = val

            themes_dir = self._get_themes_dir()
            if os.path.exists(themes_dir):
                for fname in os.listdir(themes_dir):
                    if fname.lower().endswith(".json"):
                        fpath = os.path.join(themes_dir, fname)
                        try:
                            with open(fpath, "r", encoding="utf-8") as handle:
                                t_data = json.load(handle)
                                if isinstance(t_data, dict) and t_data.get("id"):
                                    t_data["isCustom"] = True
                                    themes[t_data["id"]] = t_data
                        except Exception as fe:
                            print(f"Pyxis: error loading individual theme {fname}: {fe}")
        except Exception as exc:
            print("Pyxis: error reading custom_themes", exc)
        return themes

    def save_custom_themes(self, payload: Any) -> bool:
        """Persist multiple custom themes atomically to disk."""
        try:
            themes = payload if isinstance(payload, dict) else json.loads(payload)
            themes_dir = self._get_themes_dir()
            for t_id, t_data in themes.items():
                if isinstance(t_data, dict) and t_data.get("id"):
                    t_data["isCustom"] = True
                    safe_fn = "".join(c for c in t_id if c.isalnum() or c in ("-", "_")) + ".json"
                    atomic_write(
                        os.path.join(themes_dir, safe_fn),
                        json.dumps(t_data, ensure_ascii=False, indent=2),
                    )

            path = self._get_custom_themes_path()
            atomic_write(path, json.dumps(themes, ensure_ascii=False, indent=2))
            return True
        except Exception as exc:
            print("Pyxis: error saving custom_themes", exc)
            return False

    def save_custom_theme(self, payload: Any) -> bool:
        """Save or update a single custom UI theme atomically."""
        try:
            theme_data = payload if isinstance(payload, dict) else json.loads(payload)
            theme_id = theme_data.get("id")
            if not theme_id:
                return False
            theme_data["isCustom"] = True

            themes_dir = self._get_themes_dir()
            safe_fn = "".join(c for c in theme_id if c.isalnum() or c in ("-", "_")) + ".json"
            ind_path = os.path.join(themes_dir, safe_fn)
            atomic_write(ind_path, json.dumps(theme_data, ensure_ascii=False, indent=2))

            path = self._get_custom_themes_path()
            themes: Dict[str, Any] = {}
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as handle:
                        loaded = json.load(handle)
                        if isinstance(loaded, dict):
                            themes = loaded
                except Exception:
                    themes = {}
            themes[theme_id] = theme_data
            atomic_write(path, json.dumps(themes, ensure_ascii=False, indent=2))
            return True
        except Exception as exc:
            print("Pyxis: error saving custom_theme", exc)
            return False

    def delete_custom_theme(self, theme_id: str) -> bool:
        """Delete a custom theme from consolidated and individual file storage."""
        try:
            path = self._get_custom_themes_path()
            themes: Dict[str, Any] = {}
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as handle:
                        loaded = json.load(handle)
                        if isinstance(loaded, dict):
                            themes = loaded
                except Exception:
                    themes = {}
            if theme_id in themes:
                del themes[theme_id]
                atomic_write(path, json.dumps(themes, ensure_ascii=False, indent=2))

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
                            with open(fpath, "r", encoding="utf-8") as handle:
                                data = json.load(handle)
                            if isinstance(data, dict) and data.get("id") == theme_id:
                                os.remove(fpath)
                        except Exception:
                            pass

            return True
        except Exception as exc:
            print("Pyxis: error deleting custom_theme", exc)
            return False

    def export_theme_to_path(self, payload: Any, save_path: Optional[str]) -> Dict[str, Any]:
        """Export a theme payload to an explicit filesystem path."""
        try:
            theme = payload if isinstance(payload, dict) else json.loads(payload)
            if not save_path:
                return {"success": False, "cancelled": True}
            atomic_write(save_path, json.dumps(theme, ensure_ascii=False, indent=2))
            return {"success": True, "path": save_path, "theme_name": theme.get("name")}
        except Exception as exc:
            print("[Pyxis export_theme_to_path error]", exc, flush=True)
            return {"success": False, "error": str(exc)}

    def import_theme_from_path(self, open_path: Optional[str]) -> Dict[str, Any]:
        """Load, validate, and persist a theme JSON file from an explicit path."""
        try:
            if not open_path or not os.path.exists(open_path):
                return {"success": False, "cancelled": True}

            with open(open_path, "r", encoding="utf-8") as handle:
                theme_data = json.load(handle)

            if not isinstance(theme_data, dict) or (
                "canvasBg" not in theme_data
                and "categories" not in theme_data
                and "name" not in theme_data
            ):
                return {
                    "success": False,
                    "error": "File does not contain a valid Pyxis theme structure",
                }

            if "id" not in theme_data or not theme_data["id"]:
                theme_data["id"] = f"imported_{int(time.time() * 1000)}"
            theme_data["isCustom"] = True

            self.save_custom_theme(theme_data)
            return {"success": True, "theme": theme_data}
        except Exception as exc:
            print("[Pyxis import_theme_from_path error]", exc, flush=True)
            return {"success": False, "error": str(exc)}
