"""Structural guards for layer boundaries, decoupling, contracts, packaging, and portability."""

import ast
import os
import re
import sys
import unittest
from pathlib import Path

from api import contracts
from tests.api.test_facade_parity import EXPECTED_78_PUBLIC_METHODS
from tests.helpers import (
    FakeDialogProvider,
    FakeEventSink,
    MIGRATION_ROOT,
    PYXIS_ROOT,
    SRC_DIR,
    TESTS_DIR,
    WEB_DIR,
    make_minimal_ass,
    make_minimal_graph,
)


_WIN_DRIVE_RE = re.compile(r"""(?:^|[\s"'(=])[A-Za-z]:\\(?![nrt"'\\])""")
_UNIX_USERS_RE = re.compile(r"""(?:/Users/|/home/)""")
_CLIENT_METHOD_DEF_RE = re.compile(
    r"""var\s+(system|config|session|graph|templates|themes|preview|telemetry|docs|assets|diagnostics|shell)\s*=\s*\{(.*?)\};""",
    re.DOTALL,
)
_MEMBER_FN_RE = re.compile(r"""^\s*([a-zA-Z0-9_]+)\s*:\s*function\b""", re.MULTILINE)


class TestLayerBoundariesAndPortability(unittest.TestCase):
    """Verify architectural layer boundaries, packaging readiness, sandbox isolation, and portability."""

    def test_workspace_relative_paths_exist(self):
        """Ensure core relative directories exist under MIGRATION_ROOT."""
        self.assertTrue(MIGRATION_ROOT.is_dir())
        self.assertTrue(PYXIS_ROOT.is_dir())
        self.assertTrue(SRC_DIR.is_dir())
        self.assertTrue(WEB_DIR.is_dir())
        self.assertTrue(TESTS_DIR.is_dir())
        self.assertTrue((MIGRATION_ROOT / "tools" / "build_release.py").is_file())

    def test_zero_hardcoded_absolute_paths_across_migrated_tree(self):
        """Ensure runner, tests, new architecture packages, api_client.js, and tools have no hardcoded local paths."""
        files_to_scan = [
            MIGRATION_ROOT / "run_tests.py",
            WEB_DIR / "api_client.js",
            SRC_DIR / "pyxis_daemon.py",
        ]
        for subdir in (
            TESTS_DIR,
            SRC_DIR / "engine",
            SRC_DIR / "services",
            SRC_DIR / "shell",
            SRC_DIR / "api",
            MIGRATION_ROOT / "tools",
        ):
            if subdir.is_dir():
                files_to_scan.extend(sorted(subdir.rglob("*.py")))

        offenders = []
        seen = set()
        for file_path in files_to_scan:
            if file_path in seen or not file_path.is_file():
                continue
            seen.add(file_path)
            text = file_path.read_text(encoding="utf-8")
            for line_no, line in enumerate(text.splitlines(), start=1):
                if file_path.name == "test_layer_boundaries.py" and (
                    "_WIN_DRIVE_RE" in line or "_UNIX_USERS_RE" in line
                ):
                    continue
                if _WIN_DRIVE_RE.search(line) or _UNIX_USERS_RE.search(line):
                    rel = file_path.relative_to(MIGRATION_ROOT)
                    offenders.append(f"{rel.as_posix()}:{line_no}: {line.strip()}")

        self.assertEqual(
            offenders,
            [],
            msg="Hardcoded absolute paths found:\n" + "\n".join(offenders),
        )

    def test_zero_webview_or_tkinter_imports_in_services_and_domain(self):
        """Ensure pure service, domain/engine, and contracts modules never import webview or tkinter."""
        forbidden_roots = {"webview", "tkinter", "_tkinter"}
        candidate_files = []
        for folder in (SRC_DIR / "engine", SRC_DIR / "services", SRC_DIR / "nodes"):
            if folder.is_dir():
                candidate_files.extend(sorted(folder.rglob("*.py")))
        for module_name in (
            "node_engine.py",
            "string_evaluator.py",
            "node_validator.py",
            "nodes_library.py",
            "paths.py",
            "version.py",
            "pyxis_daemon.py",
        ):
            candidate_files.append(SRC_DIR / module_name)
        candidate_files.append(SRC_DIR / "api" / "contracts.py")

        offenders = []
        for file_path in candidate_files:
            if not file_path.is_file():
                continue
            tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        root_pkg = alias.name.split(".", 1)[0]
                        if root_pkg in forbidden_roots:
                            rel = file_path.relative_to(MIGRATION_ROOT)
                            offenders.append(f"{rel.as_posix()}:{node.lineno} imports {alias.name}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    root_pkg = node.module.split(".", 1)[0]
                    if root_pkg in forbidden_roots:
                        rel = file_path.relative_to(MIGRATION_ROOT)
                        offenders.append(f"{rel.as_posix()}:{node.lineno} imports {node.module}")

        self.assertEqual(
            offenders,
            [],
            msg="Forbidden UI imports detected in domain/service layer:\n" + "\n".join(offenders),
        )

        daemon_text = (SRC_DIR / "pyxis_daemon.py").read_text(encoding="utf-8")
        self.assertNotIn(".evaluate_js(", daemon_text)
        self.assertNotIn("Access-Control-Allow-Origin\", \"*\"", daemon_text)

    def test_zero_pywebview_mentions_outside_api_client_and_libs(self):
        """Verify frontend decoupling: zero direct pywebview references outside web/api_client.js and web/libs/."""
        offenders = []
        for path in sorted(WEB_DIR.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in {".js", ".html", ".css"}:
                continue
            rel = path.relative_to(WEB_DIR)
            if rel.parts and rel.parts[0] == "libs":
                continue
            if rel.as_posix() == "api_client.js":
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for line_no, line in enumerate(text.splitlines(), start=1):
                if "pywebview" in line.lower():
                    offenders.append(f"{rel.as_posix()}:{line_no}: {line.strip()}")

        self.assertEqual(offenders, [], msg="Residual pywebview references:\n" + "\n".join(offenders))

    def test_full_contract_reconnection_coverage(self):
        """Ensure 100% contract coverage across PyxisAPI, web/api_client.js, contracts.py, and registry docs."""
        api_client_source = (WEB_DIR / "api_client.js").read_text(encoding="utf-8")
        client_methods = []
        for ns_match in _CLIENT_METHOD_DEF_RE.finditer(api_client_source):
            namespace = ns_match.group(1)
            for fn_match in _MEMBER_FN_RE.finditer(ns_match.group(2)):
                client_methods.append(f"{namespace}.{fn_match.group(1)}")

        coverage = contracts.validate_contract_coverage(
            EXPECTED_78_PUBLIC_METHODS,
            api_client_methods=client_methods,
        )
        self.assertEqual(coverage["missing_facade_methods"], [])
        self.assertEqual(coverage["missing_api_client_methods"], [])

        registry_text = (MIGRATION_ROOT / "API_CONTRACT_REGISTRY.md").read_text(encoding="utf-8")
        for ep in contracts.REST_ENDPOINTS:
            self.assertIn(ep.path, registry_text)
        for dep in contracts.DAEMON_ENDPOINTS:
            self.assertIn(dep.path, registry_text)

    def test_build_release_includes_new_architecture_packages(self):
        """Verify tools/build_release.py declares and stages src/services, src/shell, src/api, and api_client.js."""
        tools_dir = str(MIGRATION_ROOT / "tools")
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        import build_release  # noqa: PLC0415

        expected = {
            "src/engine/__init__.py",
            "src/engine/registry.py",
            "src/services/__init__.py",
            "src/shell/__init__.py",
            "src/api/__init__.py",
            "src/api/contracts.py",
            "src/api/facade.py",
            "web/api_client.js",
        }
        declared = {p.as_posix() for p in build_release.REQUIRED_STAGE_ARTIFACTS}
        self.assertEqual(expected, declared)
        for rel in build_release.REQUIRED_STAGE_ARTIFACTS:
            self.assertTrue((PYXIS_ROOT / rel).is_file(), f"Missing release artifact: {rel.as_posix()}")

    def test_sandbox_env_isolation(self):
        """Ensure test runner isolates APPDATA and XDG_DATA_HOME in a temp directory."""
        appdata = os.environ.get("APPDATA", "")
        xdg = os.environ.get("XDG_DATA_HOME", "")
        self.assertIn("pyxis_migration_test_", appdata)
        self.assertIn("pyxis_migration_test_", xdg)
        self.assertTrue(Path(appdata).is_dir())
        self.assertTrue(Path(xdg).is_dir())

    def test_helpers_factories_and_mocks(self):
        """Ensure minimal factories and mock doubles behave as expected."""
        ass_text = make_minimal_ass()
        self.assertIn("[Script Info]", ass_text)
        self.assertIn("Dialogue:", ass_text)

        graph = make_minimal_graph()
        self.assertEqual(len(graph["nodes"]), 1)
        self.assertEqual(graph["nodes"][0]["type"], "System/Output")

        sink = FakeEventSink()
        sink.emit("ui.zoom", {"zoom": 1.25})
        self.assertEqual(sink.events, [("ui.zoom", {"zoom": 1.25})])

        dialog = FakeDialogProvider(open_result="sample.png", save_result="out.mp4")
        self.assertEqual(dialog.open_file(title="Open"), "sample.png")
        self.assertEqual(dialog.save_file(title="Save"), "out.mp4")
        self.assertEqual(len(dialog.calls), 2)


if __name__ == "__main__":
    unittest.main()
