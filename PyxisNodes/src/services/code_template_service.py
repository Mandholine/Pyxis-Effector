"""User code snippet template storage service."""

import json
import os
from typing import Any, Callable, Dict

from infrastructure.paths import get_user_data_dir
from services.io_utils import atomic_write


class CodeTemplateService:
    """Service managing persistence of user script snippet presets."""

    def __init__(self, user_data_dir_provider: Callable[[], str] = get_user_data_dir) -> None:
        """Initialize the code template service."""
        self._user_data_dir_provider = user_data_dir_provider

    def _get_code_templates_path(self) -> str:
        """Resolve the path to user_code_templates.json."""
        pyxis_config_dir = self._user_data_dir_provider()
        os.makedirs(pyxis_config_dir, exist_ok=True)
        return os.path.join(pyxis_config_dir, "user_code_templates.json")

    def get_code_templates(self) -> Dict[str, Any]:
        """Load and return user code snippet presets."""
        try:
            path = self._get_code_templates_path()
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                    return data if isinstance(data, dict) else {}
        except Exception as exc:
            print("Pyxis: error reading user_code_templates", exc)
        return {}

    def save_code_templates(self, payload: Any) -> bool:
        """Persist user code snippet presets atomically."""
        try:
            templates = payload if isinstance(payload, dict) else json.loads(payload)
            path = self._get_code_templates_path()
            atomic_write(path, json.dumps(templates, ensure_ascii=False, indent=2))
            return True
        except Exception as exc:
            print("Pyxis: error saving user_code_templates", exc)
            return False
