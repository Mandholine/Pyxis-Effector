"""Diagnostic telemetry assembly and bug report submission service."""

import json
import os
import platform
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Optional, Tuple

from services.logging_service import LoggingService
from version import PYXIS_CLIENT_AUTH, PYXIS_VERSION


_DEFAULT_BUG_REPORT_WORKER_URL = "https://pyxis-bugs-reports.mandholine.workers.dev"


def _default_http_post(
    url: str,
    data: bytes,
    headers: Dict[str, str],
    timeout: float,
) -> Tuple[int, str]:
    """Send an HTTP POST request and return (status_code, response_text)."""
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.getcode(), response.read().decode("utf-8")


class DiagnosticsService:
    """Service collecting runtime diagnostics and submitting user bug reports."""

    def __init__(
        self,
        logging_service: Optional[LoggingService] = None,
        aegisub_version_provider: Optional[Callable[[], str]] = None,
        worker_url: Optional[str] = None,
        transport_fn: Optional[Callable[[str, bytes, Dict[str, str], float], Tuple[int, str]]] = None,
        time_fn: Callable[[], float] = time.time,
        cooldown_seconds: float = 15.0,
    ) -> None:
        """Initialize diagnostics service with injectable logging, clock, and HTTP transport."""
        self._logging_service = logging_service or LoggingService()
        self._aegisub_version_provider = aegisub_version_provider
        self._worker_url = worker_url
        self._transport_fn = transport_fn or _default_http_post
        self._time_fn = time_fn
        self._cooldown_seconds = float(cooldown_seconds)
        self._last_bug_report_time: Optional[float] = None

    def send_bug_report(self, payload: Any) -> Dict[str, Any]:
        """Validate, enrich with diagnostics, and submit a structured bug report."""
        now = float(self._time_fn())
        if (
            self._last_bug_report_time is not None
            and (now - self._last_bug_report_time < self._cooldown_seconds)
        ):
            remaining = int(self._cooldown_seconds - (now - self._last_bug_report_time))
            return {
                "success": False,
                "error": f"Cooldown active. Please wait {remaining} seconds.",
                "cooldown": True,
            }

        if not isinstance(payload, dict):
            return {"success": False, "error": "Invalid payload format"}

        intent = str(payload.get("intent") or "").strip()
        failure = str(payload.get("failure") or "").strip()
        if not intent or not failure:
            return {"success": False, "error": "Intent and failure descriptions are required"}

        worker_url = (
            payload.get("worker_url")
            or self._worker_url
            or os.environ.get("PYXIS_BUG_REPORT_WORKER_URL")
            or _DEFAULT_BUG_REPORT_WORKER_URL
        )

        gpu_info = "Unknown"
        try:
            from infrastructure import gpu_engine
            gpu_info = gpu_engine.get_gpu_manager().backend
        except Exception:
            pass

        aegisub_ver = (
            self._aegisub_version_provider()
            if self._aegisub_version_provider is not None
            else "unknown"
        )
        include_diag = payload.get("include_diagnostics", True)
        diagnostics = {
            "engine_version": PYXIS_VERSION,
            "os": f"{platform.system()} {platform.release()} ({platform.architecture()[0]})",
            "python": platform.python_version(),
            "aegisub": aegisub_ver,
            "gpu_backend": gpu_info,
            "resolution": payload.get("resolution", "unknown"),
            "devtools_logs": payload.get("devtools_logs") if include_diag else [],
            "backend_logs": self._logging_service.get_recent_backend_logs(100) if include_diag else [],
        }

        full_payload = {
            "intent": intent,
            "failure": failure,
            "image_base64": payload.get("image_base64"),
            "diagnostics": diagnostics,
        }

        try:
            req_data = json.dumps(full_payload).encode("utf-8")
            headers = {
                "Content-Type": "application/json",
                "User-Agent": f"Pyxis-Effector/{PYXIS_VERSION}",
                "X-Pyxis-Client-Auth": PYXIS_CLIENT_AUTH,
            }
            status_code, resp_text = self._transport_fn(worker_url, req_data, headers, 15.0)
            try:
                resp_json = json.loads(resp_text)
            except Exception:
                resp_json = {"success": status_code == 200}

            if resp_json.get("success"):
                self._last_bug_report_time = now
                return {"success": True}
            return {
                "success": False,
                "error": resp_json.get("error", f"Worker returned status {status_code}"),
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
        except Exception as exc:
            return {"success": False, "error": str(exc)}
