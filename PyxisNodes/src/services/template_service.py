"""Graph template library persistence, CRUD, and JSON import/export service."""

import json
import os
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

from infrastructure.paths import TEMPLATES_DIR, get_user_data_dir
from services.io_utils import atomic_write
from infrastructure.template_store import TemplateStore
from version import PYXIS_VERSION


class TemplateService:
    """Service wrapping TemplateStore and external template JSON import/export."""

    def __init__(
        self,
        system_templates_dir: str = TEMPLATES_DIR,
        user_data_dir_provider: Callable[[], str] = get_user_data_dir,
        aegisub_version: str = "unknown",
        normalize_graph_fn: Optional[Callable[[Any], Dict[str, Any]]] = None,
        store: Optional[TemplateStore] = None,
    ) -> None:
        """Initialize the template service with configurable directory and graph hooks."""
        self._system_templates_dir = system_templates_dir
        self._user_data_dir_provider = user_data_dir_provider
        self._aegisub_version = aegisub_version
        self._normalize_graph_fn = normalize_graph_fn
        self._store = store

    def _normalize_graph(self, payload: Any) -> Dict[str, Any]:
        """Normalize raw graph payload using injected normalizer or JSON parsing."""
        if self._normalize_graph_fn is not None:
            return self._normalize_graph_fn(payload)
        if isinstance(payload, dict):
            return payload
        if isinstance(payload, str):
            parsed = json.loads(payload)
            if isinstance(parsed, dict):
                return parsed
        raise ValueError("Graph payload must be a dictionary or JSON object string")

    @property
    def template_store(self) -> TemplateStore:
        """Return or lazily instantiate the underlying TemplateStore."""
        if self._store is None:
            user_templates_dir = os.path.join(self._user_data_dir_provider(), "templates")
            os.makedirs(user_templates_dir, exist_ok=True)
            self._store = TemplateStore(
                templates_dir=self._system_templates_dir,
                aegisub_version=self._aegisub_version,
                user_templates_dir=user_templates_dir,
            )
        return self._store

    def list_templates(self) -> List[Dict[str, Any]]:
        """Return the sorted list of available system and user templates."""
        return self.template_store.list_templates()

    def load_template(self, template_id: str) -> Dict[str, Any]:
        """Load and return a template's metadata and graph structure by ID."""
        document = self.template_store.load_template(str(template_id))
        return {
            "metadata": document.get("metadata", {}),
            "graph": document["graph"],
        }

    def save_template(
        self,
        name: str,
        comment: str,
        payload: Any,
        template_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Save or update a template in user templates storage."""
        graph_data = self._normalize_graph(payload)
        return self.template_store.save_template(
            name,
            comment,
            graph_data,
            template_id=str(template_id) if template_id else None,
        )

    def delete_template(self, template_id: str) -> bool:
        """Delete a user template file by identifier."""
        self.template_store.delete_template(str(template_id))
        return True

    def toggle_favorite(self, template_id: str) -> bool:
        """Toggle the favourite status of a template."""
        return self.template_store.toggle_favorite(str(template_id))

    def export_template_to_path(self, template_id: str, save_path: Optional[str]) -> bool:
        """Export an existing template document to an explicit filesystem path."""
        try:
            if not save_path:
                return False
            document = self.template_store.load_template(str(template_id))
            atomic_write(save_path, json.dumps(document, ensure_ascii=False, indent=2))
            return True
        except Exception as error:
            print("Pyxis: error exporting template", error)
            return False

    def save_template_payload_to_path(
        self,
        payload: Any,
        save_path: Optional[str],
    ) -> Optional[Dict[str, Any]]:
        """Write a graph payload as a standalone external template file."""
        if not save_path:
            return None
        graph_data = self._normalize_graph(payload)
        clean_name = os.path.splitext(os.path.basename(save_path))[0]
        now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        metadata: Dict[str, Any] = {
            "template_id": f"external_{uuid.uuid4().hex[:8]}",
            "name": clean_name,
            "comment": "Saved to external file",
            "created_at": now,
            "updated_at": now,
            "aegisub_version": self.template_store.aegisub_version,
            "os": self.template_store._os_description(),
            "pyxis_engine_version": PYXIS_VERSION,
            "node_count": len(graph_data.get("nodes", [])),
            "node_types": self.template_store._node_types(graph_data),
            "is_favorite": False,
        }
        document = {
            "schema_version": 1,
            "metadata": metadata,
            "graph": graph_data,
        }
        atomic_write(save_path, json.dumps(document, ensure_ascii=False, indent=2))
        return metadata

    def import_template_from_path(self, load_path: Optional[str]) -> Optional[Dict[str, Any]]:
        """Load and import an external template JSON file into user storage."""
        if not load_path or not os.path.exists(load_path):
            return None
        with open(load_path, "r", encoding="utf-8") as handle:
            document = json.load(handle)
        if not isinstance(document, dict):
            raise ValueError("Invalid file format (must be a JSON object)")
        if "graph" in document and isinstance(document["graph"], dict):
            graph = document["graph"]
            metadata = document.get("metadata", {})
        elif "nodes" in document and isinstance(document["nodes"], list):
            graph = document
            metadata = {}
        else:
            raise ValueError("Invalid file format (does not contain graph nodes)")

        name = (
            metadata.get("name")
            or os.path.splitext(os.path.basename(load_path))[0]
            or "Imported Template"
        )
        comment = metadata.get("comment", "Imported from file")
        return self.template_store.save_template(name, comment, graph)
