# -*- coding: utf-8 -*-
"""Session persistence, template repository facade, diagnostics, and bug reporting."""

import json
import os
import sys
import traceback
import uuid
import webview
from datetime import datetime, timezone
from paths import TEMPLATES_DIR, get_user_data_dir
from infrastructure.filesystem import atomic_write as _atomic_write
from infrastructure.logging_buffer import LogBufferStream as _LogBufferStream

try:
    from version import (
        PYXIS_VERSION as PYXIS_ENGINE_VERSION,
        PYXIS_APP_ID,
        PYXIS_CLIENT_AUTH,
        PYXIS_STAGE,
        PYXIS_FULL_VERSION,
        PYXIS_VERSION_STRING,
    )
except ImportError:
    PYXIS_ENGINE_VERSION = "1.1.4"
    PYXIS_APP_ID = "Mandholine.Pyxis.NodeEngine.1.1.4"
    PYXIS_CLIENT_AUTH = "pyxis-beta-1.1.4-client"
    PYXIS_STAGE = "Beta"
    PYXIS_FULL_VERSION = "Beta v1.1.4"
    PYXIS_VERSION_STRING = "v1.1.4"


class SessionServiceMixin:
    """Session persistence, template repository facade, diagnostics, and bug reporting."""

    def release_lock(self):
        """Atomically and reliably releases the lock file for Aegisub on Windows.

        Includes retries with micro-pauses (up to 6 attempts) to prevent
        WinError 32 sharing collisions when the calling Lua macro in Aegisub
        is concurrently polling the file.
        """
        targets = []
        if hasattr(self, "lock_file") and self.lock_file:
            targets.append(self.lock_file)
        if hasattr(self, "_initial_lock_file") and self._initial_lock_file:
            targets.append(self._initial_lock_file)

        for path in set(targets):
            if not path or not os.path.exists(path):
                continue
            for attempt in range(6):
                try:
                    os.remove(path)
                    break
                except OSError:
                    import time
                    time.sleep(0.02)
        self.lock_file = None

    def get_version_info(self):
        """Returns the canonical Pyxis engine version information dictionary.

        Returns:
            dict: Structured dictionary with version, stage, full_version, and app_id.
        """
        return {
            "version": PYXIS_ENGINE_VERSION,
            "stage": PYXIS_STAGE,
            "version_string": PYXIS_VERSION_STRING,
            "full_version": PYXIS_FULL_VERSION,
            "app_id": PYXIS_APP_ID,
        }

    def get_console_logs(self):
        """Returns the accumulated in-memory log buffer for the integrated debug console.

        Returns:
            dict[str, Any]: Dictionary containing status flag and list of log strings.
        """
        try:
            return {
                "success": True,
                "logs": _LogBufferStream.get_logs()
            }
        except Exception as e:
            return {"success": False, "error": str(e), "logs": []}

    def clear_console_logs(self):
        """Clears the accumulated in-memory log buffer.

        Returns:
            dict[str, Any]: Status dictionary indicating operation success or error.
        """
        try:
            _LogBufferStream.clear()
            return {"success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def send_bug_report(self, payload):
        """Transmits a structured bug report payload to the Cloudflare Worker proxy.

        Enforces a 15-second client-side cooldown to prevent duplicate submissions,
        assembles diagnostic telemetry (engine version, OS, Python runtime, Aegisub
        version, GPU backend, screen resolution, backend logs), and dispatches an
        HTTP POST request.

        Args:
            payload (dict): Submission data containing user intent, failure
                description, optional base64 canvas screenshot, and diagnostic options.

        Returns:
            dict[str, Any]: Result dictionary with `success`, optional `cooldown`,
                or error details.
        """
        import json
        import time
        import urllib.request
        import urllib.error
        import platform

        if not hasattr(self, "_last_bug_report_time"):
            self._last_bug_report_time = 0.0

        now = time.time()
        # Cooldown de 15 segundos para evitar envíos dobles o accidentales
        if now - self._last_bug_report_time < 15.0:
            remaining = int(15.0 - (now - self._last_bug_report_time))
            return {
                "success": False,
                "error": f"Cooldown active. Please wait {remaining} seconds.",
                "cooldown": True
            }

        if not isinstance(payload, dict):
            return {"success": False, "error": "Invalid payload format"}

        intent = str(payload.get("intent") or "").strip()
        failure = str(payload.get("failure") or "").strip()
        if not intent or not failure:
            return {"success": False, "error": "Intent and failure descriptions are required"}

        worker_url = payload.get("worker_url") or getattr(self, "_bug_report_worker_url", None)
        if not worker_url:
            worker_url = os.environ.get("PYXIS_BUG_REPORT_WORKER_URL") or "https://pyxis-bugs-reports.mandholine.workers.dev"

        gpu_info = "Unknown"
        try:
            import gpu_engine
            gpu_info = gpu_engine.get_gpu_manager().backend
        except Exception:
            pass

        diagnostics = {
            "engine_version": PYXIS_ENGINE_VERSION,
            "os": f"{platform.system()} {platform.release()} ({platform.architecture()[0]})",
            "python": platform.python_version(),
            "aegisub": getattr(self, "aegisub_version", "unknown"),
            "gpu_backend": gpu_info,
            "resolution": payload.get("resolution", "unknown"),
            "devtools_logs": payload.get("devtools_logs") if payload.get("include_diagnostics", True) else [],
            "backend_logs": _LogBufferStream.get_logs()[-100:] if payload.get("include_diagnostics", True) else [],
        }

        full_payload = {
            "intent": intent,
            "failure": failure,
            "image_base64": payload.get("image_base64"),
            "diagnostics": diagnostics,
        }

        try:
            req_data = json.dumps(full_payload).encode("utf-8")
            req = urllib.request.Request(
                worker_url,
                data=req_data,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": f"Pyxis-Effector/{PYXIS_ENGINE_VERSION}",
                    "X-Pyxis-Client-Auth": PYXIS_CLIENT_AUTH,
                },
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=15) as response:
                status_code = response.getcode()
                resp_text = response.read().decode("utf-8")
                try:
                    resp_json = json.loads(resp_text)
                except Exception:
                    resp_json = {"success": status_code == 200}

                if resp_json.get("success"):
                    self._last_bug_report_time = now
                    return {"success": True}
                else:
                    return {
                        "success": False,
                        "error": resp_json.get("error", f"Worker returned status {status_code}")
                    }
        except urllib.error.HTTPError as he:
            err_body = ""
            try:
                err_body = he.read().decode("utf-8")
                err_json = json.loads(err_body)
                if "error" in err_json:
                    err_body = err_json["error"]
            except Exception:
                pass
            return {"success": False, "error": f"HTTP {he.code}: {err_body or he.reason}"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def open_external_url(self, url):
        """Safely opens a web URL or mailto link in the OS default browser or mail client.

        Args:
            url (str): Target URL starting with http://, https://, or mailto:.

        Returns:
            bool: True if launched successfully, False if blocked or invalid.
        """
        import webbrowser
        try:
            url_str = str(url or "").strip()
            if url_str.startswith("https://") or url_str.startswith("http://") or url_str.startswith("mailto:"):
                webbrowser.open(url_str)
                return True
        except Exception:
            pass
        return False

    @property
    def template_store(self):
        """Provides a lazily-instantiated TemplateStore singleton instance."""
        if self._store is None:
            from template_store import TemplateStore
            self._store = TemplateStore(
                templates_dir=self.system_templates_dir,
                aegisub_version=self.aegisub_version,
                user_templates_dir=self.user_templates_dir,
            )
        return self._store

    def log_js_error(self, msg):
        """Logs an error message originating from the frontend JavaScript context."""
        print(f"[Pyxis JS ERROR] {msg}", flush=True)
        return True

    def log_js_info(self, msg):
        """Logs an informational message originating from frontend JavaScript."""
        print(f"[Pyxis JS INFO] {msg}", flush=True)
        return True

    def get_manifest(self):
        """Returns the registered node manifest dictionary for the frontend node palette."""
        from decorators import get_manifest
        import nodes_library
        return get_manifest()

    def get_session_graph(self):
        """Loads and returns the active graph session JSON string from session_file."""
        try:
            with open(self.session_file, "r", encoding="utf-8") as file_handle:
                return file_handle.read()
        except (FileNotFoundError, OSError):
            return ""

    def save_session(self, payload):
        """Persists the current canvas graph state atomically into session_file.

        Args:
            payload (dict | str): Graph data structure or JSON string.

        Returns:
            bool: True if session state was persisted, False on error.
        """
        try:
            graph_data = self._normalize_graph(payload)
            _atomic_write(
                self.session_file,
                json.dumps(graph_data, ensure_ascii=False, separators=(",", ":"), default=str),
            )
            return True
        except Exception as e:
            print(f"[Pyxis Warning] Could not save temporary session file ({e})", flush=True)
            try:
                dir_name = os.path.dirname(self.session_file)
                if dir_name:
                    os.makedirs(dir_name, exist_ok=True)
                with open(self.session_file, "w", encoding="utf-8") as f:
                    json.dump(graph_data, f, ensure_ascii=False, default=str)
                return True
            except Exception:
                return False

    def save_template(self, name, comment, payload, template_id=None):
        """Saves or updates a template in user templates storage.

        Args:
            name (str): Template display name.
            comment (str): Template description or instructions.
            payload (dict | str): Graph structure.
            template_id (str, optional): Target template identifier.

        Returns:
            dict[str, Any]: Saved template metadata dictionary.
        """
        graph_data = self._normalize_graph(payload)
        metadata = self.template_store.save_template(
            name, comment, graph_data, template_id=str(template_id) if template_id else None
        )
        return metadata

    def save_template_as(self, payload, default_name=None):
        """Displays a native save file dialogue to export the graph to a custom location.

        Args:
            payload (dict | str): Graph data structure.
            default_name (str, optional): Suggested file name. Defaults to "template".

        Returns:
            dict[str, Any] | None: Metadata of exported template, or None if cancelled.
        """
        try:
            graph_data = self._normalize_graph(payload)
            window = webview.windows[0]
            suggested_name = str(default_name or "template").strip()
            if not suggested_name.lower().endswith(".json"):
                suggested_name += ".json"
            save_flag = getattr(webview, 'FileDialog', None).SAVE if hasattr(webview, 'FileDialog') else webview.SAVE_DIALOG
            result = window.create_file_dialog(
                save_flag,
                file_types=("Pyxis Template (*.json)", "All Files (*.*)"),
                save_filename=suggested_name,
            )
            if not result:
                return None
            save_path = result if isinstance(result, str) else result[0]
            if not save_path:
                return None

            clean_name = os.path.splitext(os.path.basename(save_path))[0]
            now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
            metadata = {
                "template_id": f"external_{uuid.uuid4().hex[:8]}",
                "name": clean_name,
                "comment": "Saved to external file",
                "created_at": now,
                "updated_at": now,
                "aegisub_version": self.template_store.aegisub_version,
                "os": self.template_store._os_description(),
                "pyxis_engine_version": PYXIS_ENGINE_VERSION,
                "node_count": len(graph_data.get("nodes", [])),
                "node_types": self.template_store._node_types(graph_data),
                "is_favorite": False,
            }
            document = {
                "schema_version": 1,
                "metadata": metadata,
                "graph": graph_data,
            }
            _atomic_write(save_path, json.dumps(document, ensure_ascii=False, indent=2))
            return metadata
        except Exception as error:
            print("Pyxis: error saving to file", error)
            raise ValueError(f"Could not save file: {error}")

    def list_templates(self):
        """Returns the sorted list of all available system and user templates."""
        return self.template_store.list_templates()

    def load_template(self, template_id):
        """Loads and parses a template document by identifier.

        Args:
            template_id (str): Unique template identifier.

        Returns:
            dict[str, Any]: Dictionary containing `metadata` and `graph`.
        """
        document = self.template_store.load_template(str(template_id))
        return {
            "metadata": document.get("metadata", {}),
            "graph": document["graph"],
        }

    def delete_template(self, template_id):
        """Deletes a user-created template file from disk.

        Args:
            template_id (str): Unique identifier of template to delete.

        Returns:
            bool: True upon successful deletion.
        """
        self.template_store.delete_template(str(template_id))
        return True

    def toggle_favorite(self, template_id):
        """Toggles the favourite bookmark flag of the target template.

        Args:
            template_id (str): Unique template identifier.

        Returns:
            bool: Updated favourite status.
        """
        return self.template_store.toggle_favorite(str(template_id))

    def export_template(self, template_id):
        """Exports an existing template to an external JSON file via save file dialogue.

        Args:
            template_id (str): Unique template identifier.

        Returns:
            bool: True if exported, False if cancelled or on error.
        """
        try:
            document = self.template_store.load_template(str(template_id))
            meta = document.get("metadata", {})
            tpl_name = meta.get("name", "template")
            clean_name = self.template_store._clean_name(tpl_name) or "template"
            suggested_name = f"{clean_name}.json"
            window = webview.windows[0]
            save_flag = getattr(webview, 'FileDialog', None).SAVE if hasattr(webview, 'FileDialog') else webview.SAVE_DIALOG
            result = window.create_file_dialog(
                save_flag,
                file_types=("Pyxis Template (*.json)", "All Files (*.*)"),
                save_filename=suggested_name,
            )
            if not result:
                return False
            save_path = result if isinstance(result, str) else result[0]
            if not save_path:
                return False
            _atomic_write(save_path, json.dumps(document, ensure_ascii=False, indent=2))
            return True
        except Exception as error:
            print("Pyxis: error exporting template", error)
            return False

    def import_template(self):
        """Imports an external template JSON file into the user's template library.

        Returns:
            dict[str, Any] | None: Metadata of imported template, or None if cancelled.
        """
        try:
            window = webview.windows[0]
            save_flag = getattr(webview, 'FileDialog', None).OPEN if hasattr(webview, 'FileDialog') else webview.OPEN_DIALOG
            result = window.create_file_dialog(
                save_flag,
                file_types=("Pyxis Template (*.json)", "All Files (*.*)"),
                allow_multiple=False,
            )
            if not result:
                return None
            load_path = result if isinstance(result, str) else result[0]
            if not load_path or not os.path.exists(load_path):
                return None
            with open(load_path, "r", encoding="utf-8") as f:
                document = json.load(f)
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

            name = metadata.get("name") or os.path.splitext(os.path.basename(load_path))[0] or "Template Importado"
            comment = metadata.get("comment", "Imported from file")
            new_metadata = self.template_store.save_template(name, comment, graph)
            return new_metadata
        except Exception as error:
            print("Pyxis: error importing template", error)
            raise ValueError(f"Could not import template: {error}")

    def complete_and_hide(self):
        """Hides the PyWebView window or shuts down the daemon upon completion.

        Releases the IPC lock file and either hides the primary webview window (if running
        in daemon mode) or triggers complete daemon shutdown.

        Returns:
            dict[str, bool]: Execution status with `success=True`.
        """
        self.release_lock()

        config = self.get_user_config()
        is_daemon = config.get("daemon_mode", True)
        if is_daemon and webview.windows:
            try:
                webview.windows[0].hide()
            except Exception:
                pass
        else:
            self.shutdown_daemon()
        return {"success": True}

    def log_player_event(self, msg):
        """Appends a diagnostic player event entry with timestamp to player_debug.log.

        Args:
            msg (str): Informational or diagnostic message from the media player subsystem.

        Returns:
            bool: True if logged successfully, False on I/O error.
        """

    def shutdown_daemon(self):
        """Gracefully shuts down the background daemon server and closes GUI windows.

        Releases the Aegisub lock file, terminates the HTTP/WebSocket daemon listener, and
        destroys the native PyWebView window.
        """
        try:
            self.release_lock()
            if hasattr(self, "_daemon_server") and self._daemon_server:
                self._daemon_server.shutdown()
            elif webview.windows:
                webview.windows[0].destroy()
        except Exception:
            sys.exit(0)

