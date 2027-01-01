"""User configuration and persistent UI zoom management service."""

import json
import math
import os
from typing import Any, Callable, Dict, Optional

from infrastructure.paths import get_user_data_dir
from services.interfaces import IEventSink, NullEventSink
from services.io_utils import atomic_write


_UI_ZOOM_DEFAULT = 1.0
_UI_ZOOM_MIN = 0.5
_UI_ZOOM_MAX = 2.5
_UI_ZOOM_STEPS = (0.5, 0.67, 0.75, 0.8, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0, 2.25, 2.5)
_VALID_CANVAS_DRAG_MODES = ("select", "pan")


def _normalize_canvas_drag_mode(value: Any, default: str = "select") -> str:
    """Normalize persisted canvas left-drag mode to 'select' or 'pan'."""
    if value is None:
        return default
    raw = str(value).strip().lower()
    return raw if raw in _VALID_CANVAS_DRAG_MODES else default


def _normalize_ui_zoom(value: Any, default: float = _UI_ZOOM_DEFAULT) -> float:
    """Normalize and clamp a UI zoom factor within safe supported bounds.

    Args:
        value: Raw zoom factor value from config or IPC input.
        default: Fallback zoom factor if value is invalid.

    Returns:
        Clamped zoom factor rounded to 4 decimal places.
    """
    if value is None or isinstance(value, bool):
        return float(default)
    try:
        zoom = float(value)
    except (ValueError, TypeError):
        return float(default)
    if not math.isfinite(zoom) or zoom <= 0.0:
        return float(default)
    zoom = max(_UI_ZOOM_MIN, min(_UI_ZOOM_MAX, zoom))
    return round(zoom, 4)


def _compute_next_ui_zoom(current_zoom: float, delta: Any) -> float:
    """Compute the next discrete UI zoom step or reset to default.

    Args:
        current_zoom: Current active UI zoom factor.
        delta: Direction (> 0 zoom in, < 0 zoom out, 0 reset to 1.0).

    Returns:
        Target UI zoom factor.
    """
    cur = _normalize_ui_zoom(current_zoom)
    try:
        direction = int(delta)
    except (ValueError, TypeError):
        direction = 0
    if direction == 0:
        return _UI_ZOOM_DEFAULT
    if direction > 0:
        for step in _UI_ZOOM_STEPS:
            if step > cur + 1e-4:
                return step
        return _UI_ZOOM_STEPS[-1]
    for step in reversed(_UI_ZOOM_STEPS):
        if step < cur - 1e-4:
            return step
    return _UI_ZOOM_STEPS[0]


def _to_int_or_default(value: Any, default: Optional[int] = None) -> Optional[int]:
    """Safely convert an arbitrary scalar value to an integer with a fallback.

    Args:
        value: Input value to parse.
        default: Fallback value if conversion fails or input is empty.

    Returns:
        Parsed integer or default value.
    """
    if value is None:
        return default
    if isinstance(value, int):
        return value
    try:
        text = str(value).strip()
        if not text:
            return default
        return int(float(text))
    except Exception:
        return default


class ConfigService:
    """Service managing user_config.json persistence and UI zoom state."""

    def __init__(
        self,
        event_sink: Optional[IEventSink] = None,
        bg_info_provider: Optional[Callable[[], Dict[str, Any]]] = None,
        clear_bg_media_cb: Optional[Callable[[], None]] = None,
        user_data_dir_provider: Callable[[], str] = get_user_data_dir,
        config_path_provider: Optional[Callable[[], str]] = None,
        on_daemon_mode_changed: Optional[Callable[[bool], None]] = None,
        window_state_provider: Optional[Callable[[], Dict[str, Any]]] = None,
    ) -> None:
        """Initialize the configuration service with optional dependency hooks."""
        self._event_sink: IEventSink = event_sink if event_sink is not None else NullEventSink()
        self._bg_info_provider = bg_info_provider
        self._clear_bg_media_cb = clear_bg_media_cb
        self._user_data_dir_provider = user_data_dir_provider
        self._config_path_provider = config_path_provider
        self._on_daemon_mode_changed = on_daemon_mode_changed
        self._window_state_provider = window_state_provider
        self._ui_zoom: float = _UI_ZOOM_DEFAULT

    def _get_config_path(self) -> str:
        """Resolve the path to user_config.json inside the user data directory."""
        if self._config_path_provider is not None:
            return self._config_path_provider()
        pyxis_config_dir = self._user_data_dir_provider()
        os.makedirs(pyxis_config_dir, exist_ok=True)
        return os.path.join(pyxis_config_dir, "user_config.json")

    def _default_bg_info(self) -> Dict[str, Any]:
        """Return background metadata from provider or a safe empty default."""
        if self._bg_info_provider is not None:
            return self._bg_info_provider()
        return {"has_bg": False, "media_type": "none", "is_default": False}

    def get_user_config(self) -> Dict[str, Any]:
        """Load and return user configuration merged with canonical defaults."""
        config: Dict[str, Any] = {
            "theme": "teal",
            "grid_mode": 1,
            "canvas_drag_mode": "select",
            "undo_steps": 30,
            "bg_image_mode": "cover",
            "bg_image_opacity": 0.85,
            "has_bg_image": False,
            "bg_media_type": "none",
            "convert_video": True,
            "daemon_mode": True,
            "reduced_canvas_animations": False,
            "language": "es",
            "ui_zoom": _UI_ZOOM_DEFAULT,
            "active_template_id": None,
            "active_template_name": None,
            "telemetry_scales": {
                "render_ms": "auto",
                "total_kb": "auto",
                "largest_kb": "auto",
                "objects": "auto",
            },
            "telemetry_active_metrics": {
                "render_ms": True,
                "total_kb": True,
                "largest_kb": False,
                "objects": False,
            },
        }
        try:
            config_path = self._get_config_path()
            if os.path.exists(config_path):
                with open(config_path, "r", encoding="utf-8") as handle:
                    loaded = json.load(handle)
                    if isinstance(loaded, dict):
                        config.update(loaded)

            config["ui_zoom"] = _normalize_ui_zoom(config.get("ui_zoom", _UI_ZOOM_DEFAULT))
            config["canvas_drag_mode"] = _normalize_canvas_drag_mode(config.get("canvas_drag_mode", "select"))
            self._ui_zoom = config["ui_zoom"]
            bg_info = self._default_bg_info()
            config["has_bg_image"] = bg_info["has_bg"]
            config["bg_media_type"] = bg_info["media_type"]
            config["is_default_bg"] = bg_info.get("is_default", False)
        except Exception as exc:
            print("Pyxis: error reading user_config", exc)
        return config

    def save_user_config(self, payload: Any) -> bool:
        """Persist updated user settings atomically to user_config.json."""
        try:
            config_data = payload if isinstance(payload, dict) else json.loads(payload)
            is_removing_bg = bool(
                config_data.get("remove_bg_image", False)
                or config_data.get("remove_bg_media", False)
            )

            if is_removing_bg and self._clear_bg_media_cb is not None:
                self._clear_bg_media_cb()
            elif is_removing_bg:
                pyxis_config_dir = self._user_data_dir_provider()
                bg_media_dir = os.path.join(pyxis_config_dir, "bg_media")
                for filename in ("bg_image.webp", "bg_image.png"):
                    path = os.path.join(pyxis_config_dir, filename)
                    if os.path.exists(path):
                        try:
                            os.remove(path)
                        except OSError:
                            pass
                for ext in (".mp4", ".webm", ".mov", ".mkv", ".avi", ".m4v"):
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

            config_path = self._get_config_path()
            existing_config: Dict[str, Any] = {}
            if os.path.exists(config_path):
                try:
                    with open(config_path, "r", encoding="utf-8") as handle:
                        loaded_existing = json.load(handle)
                        if isinstance(loaded_existing, dict):
                            existing_config = loaded_existing
                except Exception:
                    pass

            is_daemon = (
                bool(config_data["daemon_mode"])
                if "daemon_mode" in config_data
                else bool(existing_config.get("daemon_mode", True))
            )
            reduced_canvas_animations = (
                bool(config_data["reduced_canvas_animations"])
                if "reduced_canvas_animations" in config_data
                else bool(existing_config.get("reduced_canvas_animations", False))
            )
            saved_theme = config_data.get("theme", existing_config.get("theme", "teal"))
            if saved_theme in ("obsidian", "cyber", "slate", "nordic"):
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
                bg_info: Dict[str, Any] = {"has_bg": False, "media_type": "none", "is_default": False}
            else:
                bg_info = self._default_bg_info()

            active_tpl_id = config_data.get(
                "active_template_id",
                existing_config.get("active_template_id", None),
            )
            active_tpl_name = config_data.get(
                "active_template_name",
                existing_config.get("active_template_name", None),
            )
            if "active_template_id" in config_data and config_data["active_template_id"] is None:
                active_tpl_id = None
                active_tpl_name = None

            grid_mode = (
                config_data["grid_mode"]
                if "grid_mode" in config_data
                else existing_config.get("grid_mode", 1)
            )
            try:
                grid_mode = int(grid_mode)
            except (ValueError, TypeError):
                grid_mode = 1

            canvas_drag_mode = _normalize_canvas_drag_mode(
                config_data["canvas_drag_mode"]
                if "canvas_drag_mode" in config_data
                else existing_config.get("canvas_drag_mode", "select")
            )

            undo_steps = (
                config_data["undo_steps"]
                if "undo_steps" in config_data
                else existing_config.get("undo_steps", 30)
            )
            try:
                undo_steps = int(undo_steps)
            except (ValueError, TypeError):
                undo_steps = 30

            bg_image_mode = config_data.get(
                "bg_image_mode",
                existing_config.get("bg_image_mode", "cover"),
            )

            bg_image_opacity = (
                config_data["bg_image_opacity"]
                if "bg_image_opacity" in config_data
                else existing_config.get("bg_image_opacity", 0.85)
            )
            try:
                bg_image_opacity = float(bg_image_opacity)
            except (ValueError, TypeError):
                bg_image_opacity = 0.85

            convert_video = (
                bool(config_data["convert_video"])
                if "convert_video" in config_data
                else bool(existing_config.get("convert_video", True))
            )
            language = config_data.get("language", existing_config.get("language", "es"))
            ui_zoom = _normalize_ui_zoom(
                config_data["ui_zoom"]
                if "ui_zoom" in config_data
                else existing_config.get("ui_zoom", self._ui_zoom)
            )
            self._ui_zoom = ui_zoom

            fallback_win_state = (
                self._window_state_provider() if self._window_state_provider is not None else {}
            )
            window_state = config_data.get(
                "window_state",
                existing_config.get("window_state", fallback_win_state),
            )

            default_tel_scales = {
                "render_ms": "auto",
                "total_kb": "auto",
                "largest_kb": "auto",
                "objects": "auto",
            }
            raw_tel_scales = config_data.get(
                "telemetry_scales",
                existing_config.get("telemetry_scales", default_tel_scales),
            )
            telemetry_scales = dict(default_tel_scales)
            if isinstance(raw_tel_scales, dict):
                for key in default_tel_scales:
                    if key in raw_tel_scales and raw_tel_scales[key] is not None:
                        telemetry_scales[key] = str(raw_tel_scales[key])

            default_tel_metrics = {
                "render_ms": True,
                "total_kb": True,
                "largest_kb": False,
                "objects": False,
            }
            raw_tel_metrics = config_data.get(
                "telemetry_active_metrics",
                existing_config.get("telemetry_active_metrics", default_tel_metrics),
            )
            telemetry_active_metrics = dict(default_tel_metrics)
            if isinstance(raw_tel_metrics, dict):
                for key in default_tel_metrics:
                    if key in raw_tel_metrics:
                        telemetry_active_metrics[key] = bool(raw_tel_metrics[key])

            clean_config: Dict[str, Any] = {
                "theme": saved_theme,
                "grid_mode": grid_mode,
                "canvas_drag_mode": canvas_drag_mode,
                "undo_steps": undo_steps,
                "bg_image_mode": bg_image_mode,
                "bg_image_opacity": bg_image_opacity,
                "has_bg_image": bg_info["has_bg"],
                "bg_media_type": bg_info["media_type"],
                "is_default_bg": bg_info.get("is_default", False),
                "no_bg": no_bg,
                "convert_video": convert_video,
                "daemon_mode": is_daemon,
                "reduced_canvas_animations": reduced_canvas_animations,
                "language": language,
                "ui_zoom": ui_zoom,
                "window_state": window_state,
                "active_template_id": active_tpl_id,
                "active_template_name": active_tpl_name,
                "telemetry_scales": telemetry_scales,
                "telemetry_active_metrics": telemetry_active_metrics,
            }
            if "dependency_check" in existing_config:
                clean_config["dependency_check"] = existing_config["dependency_check"]

            atomic_write(config_path, json.dumps(clean_config, ensure_ascii=False, indent=2))

            if self._on_daemon_mode_changed is not None:
                self._on_daemon_mode_changed(is_daemon)

            return True
        except Exception as exc:
            print("Pyxis: error saving user_config", exc)
            return False

    def get_ui_zoom(self) -> float:
        """Return the active UI zoom factor for the current session."""
        return float(self._ui_zoom)

    def set_ui_zoom(self, zoom: Any) -> Dict[str, Any]:
        """Clamp, persist, and broadcast a new UI zoom factor."""
        target_zoom = _normalize_ui_zoom(zoom, default=self._ui_zoom)
        self._ui_zoom = target_zoom
        self.save_user_config({"ui_zoom": target_zoom})
        self._event_sink.emit("ui.zoom", {"zoom": target_zoom})
        return {"success": True, "ui_zoom": target_zoom}

    def step_ui_zoom(self, delta: Any) -> Dict[str, Any]:
        """Step the UI zoom factor up, down, or reset it to 1.0."""
        target_zoom = _compute_next_ui_zoom(self._ui_zoom, delta)
        return self.set_ui_zoom(target_zoom)
