"""Decoupling and contract verification tests for PyxisApiClient and web/index.html."""

import re
import unittest

from api.facade import PyxisAPI
from tests.helpers import PYXIS_ROOT, WEB_DIR
from version import PYXIS_VERSION


_CALL_METHOD_RE = re.compile(r"""\bcall\(\s*["']([a-zA-Z0-9_]+)["']""")
_SCRIPT_SRC_RE = re.compile(r"""<script[^>]+src=["']([^"']+)["']""", re.IGNORECASE)
_QUERY_VER_RE = re.compile(r"""\?v=([0-9]+\.[0-9]+\.[0-9]+(?:[a-zA-Z0-9._-]*)?)""")


class TestApiClientDecoupling(unittest.TestCase):
    """Ensure web frontend consumes backend solely via PyxisApiClient with synced assets."""

    def test_zero_pywebview_references_outside_api_client_and_libs(self):
        """Scan web JS/HTML/CSS files and reject any direct pywebview mention outside api_client.js."""
        offenders = []
        allowed_files = {"api_client.js"}
        extensions = {".js", ".html", ".css"}

        for path in sorted(WEB_DIR.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in extensions:
                continue
            rel = path.relative_to(WEB_DIR)
            if rel.parts and rel.parts[0] == "libs":
                continue
            if rel.as_posix() in allowed_files:
                continue

            content = path.read_text(encoding="utf-8", errors="ignore")
            for line_no, line in enumerate(content.splitlines(), start=1):
                if "pywebview" in line.lower():
                    offenders.append(f"{rel.as_posix()}:{line_no}: {line.strip()}")

        self.assertEqual(
            offenders,
            [],
            msg="Direct pywebview references found outside api_client.js:\n" + "\n".join(offenders),
        )

    def test_api_client_loaded_after_version_js_before_consumers(self):
        """Verify index.html loads api_client.js immediately after version.js and before UI modules."""
        index_html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
        scripts = [src.split("?")[0] for src in _SCRIPT_SRC_RE.findall(index_html)]

        self.assertIn("version.js", scripts)
        self.assertIn("api_client.js", scripts)
        ver_idx = scripts.index("version.js")
        client_idx = scripts.index("api_client.js")
        self.assertEqual(client_idx, ver_idx + 1, "api_client.js must load immediately after version.js")

        consumers = [
            "i18n.js",
            "theme_manager.js",
            "help_viewer.js",
            "canvas_controller.js",
            "ui_modal_pickers.js",
            "code_editor.js",
            "nodes/basics_nodes.js",
            "nodes/shape_nodes.js",
            "nodes/functions_nodes.js",
            "nodes/nodes_common.js",
            "debug_console.js",
            "session_persistence.js",
            "template_library.js",
            "preview_manager.js",
            "bug_report.js",
        ]
        for module in consumers:
            self.assertIn(module, scripts, f"Expected consumer script missing from index.html: {module}")
            self.assertGreater(
                scripts.index(module),
                client_idx,
                f"Consumer script {module} must load after api_client.js",
            )

    def test_index_html_query_versions_match_backend_version(self):
        """Ensure every ?v= query string in web/index.html matches src/version.py PYXIS_VERSION."""
        index_html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
        matches = _QUERY_VER_RE.findall(index_html)
        self.assertGreater(len(matches), 0, "No ?v= cache-busting query strings found in index.html")
        mismatched = [ver for ver in matches if ver != PYXIS_VERSION]
        self.assertEqual(
            mismatched,
            [],
            msg=f"Version query strings out of sync with PYXIS_VERSION ({PYXIS_VERSION}): {mismatched}",
        )

    def test_api_client_backend_methods_exist_on_pyxis_api_facade(self):
        """Verify every RPC method invoked by api_client.js resolves to a method on PyxisAPI."""
        api_client_js = (WEB_DIR / "api_client.js").read_text(encoding="utf-8")
        invoked_methods = sorted(set(_CALL_METHOD_RE.findall(api_client_js)))
        self.assertGreaterEqual(len(invoked_methods), 50)

        missing = [name for name in invoked_methods if not callable(getattr(PyxisAPI, name, None))]
        self.assertEqual(
            missing,
            [],
            msg=f"Methods called in api_client.js missing on PyxisAPI facade: {missing}",
        )


if __name__ == "__main__":
    unittest.main()
