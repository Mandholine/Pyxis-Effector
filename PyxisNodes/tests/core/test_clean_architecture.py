# -*- coding: utf-8 -*-
"""Clean Architecture boundary, registry dispatch, and API surface tests."""

import ast
import os
import pathlib
import re
import sys
import tempfile
import types
import unittest

SRC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src"))
WEB_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "web"))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

if "webview" not in sys.modules:
    try:
        import webview  # noqa: F401
    except ValueError:
        sys.modules["webview"] = types.ModuleType("webview")

import domain
import main as pyxis_main
import application.engine.handlers  # noqa: F401 - populates default_node_registry
from application.engine.registry import NodeHandlerRegistry, default_node_registry
from infrastructure.filesystem import atomic_write, to_int_or_default
from infrastructure.logging_buffer import LogBufferStream
from interfaces.pywebview_api import PyxisAPI


class TestCleanArchitecture(unittest.TestCase):
    """Verify Clean Architecture layer separation, API compatibility, and Strategy dispatch."""

    def test_domain_layer_has_no_ui_or_interface_dependencies(self):
        """Domain layer must not import interfaces, webview, or subprocess."""
        domain_dir = pathlib.Path(SRC_DIR) / "domain"
        forbidden = {"webview", "interfaces", "subprocess", "PyxisAPI"}
        for py_file in domain_dir.glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        root = alias.name.split(".")[0]
                        self.assertNotIn(root, forbidden, f"{py_file.name} imports forbidden {root}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    root = node.module.split(".")[0]
                    self.assertNotIn(root, forbidden, f"{py_file.name} imports forbidden {root}")

    def test_domain_reexports_core_entities(self):
        """Domain package exposes core ASS domain entities."""
        for symbol in ("PyxisLine", "PyxisUnit", "StyleRef", "InkMetrics", "InkNamespace"):
            self.assertTrue(hasattr(domain, symbol), f"domain missing {symbol}")

    def test_pyxis_api_exposes_all_frontend_bridge_methods(self):
        """Every PyxisApiClient.<method> referenced in web/*.js must exist on PyxisAPI and PyxisAPIClient."""
        from api_client import PyxisAPIClient

        self.assertIs(pyxis_main.PyxisAPI, PyxisAPI)
        api_calls = set()
        for js_file in pathlib.Path(WEB_DIR).rglob("*.js"):
            if "libs" in js_file.parts or js_file.name == "api_client.js":
                continue
            text = js_file.read_text(encoding="utf-8", errors="ignore")
            api_calls.update(re.findall(r"PyxisApiClient\.([a-zA-Z0-9_]+)", text))

        self.assertGreaterEqual(len(api_calls), 50)
        missing_service = sorted(m for m in api_calls if not hasattr(PyxisAPI, m))
        missing_client = sorted(m for m in api_calls if not hasattr(PyxisAPIClient, m))
        self.assertEqual(missing_service, [], f"PyxisAPI missing frontend API methods: {missing_service}")
        self.assertEqual(missing_client, [], f"PyxisAPIClient missing frontend API methods: {missing_client}")

    def test_node_handler_registry_dispatch_and_extensibility(self):
        """NodeHandlerRegistry resolves exact types, short names, suffixes, and custom handlers."""
        reg = NodeHandlerRegistry()
        reg.register(lambda *a: "exact", types=["Test/Exact"])
        reg.register(lambda *a: "short", names=["ShortName"])
        reg.register(lambda *a: "suffix", suffixes=["/CustomLoop"])

        self.assertEqual(reg.resolve("Test/Exact")(), "exact")
        self.assertEqual(reg.resolve("Any/ShortName", "ShortName")(), "short")
        self.assertEqual(reg.resolve("Loops/CustomLoop")(), "suffix")
        self.assertIsNone(reg.resolve("Unknown/Node", "Node"))

    def test_default_node_registry_covers_core_categories(self):
        """Default registry is populated with built-in handlers across all node categories."""
        expected_types = [
            "MultiTag",
            "Basics/Math",
            "Basics/Number",
            "Basics/String",
            "Basics/Builder",
            "Basics/Color Picker",
            "Shape/Slicer",
            "Shape/Clipper",
            "Shape/Array",
            "Functions/Bezier Curve",
            "Functions/Interpolator",
            "Functions/Particles",
            "Audio/Waveform",
            "Audio/Modulator",
            "Variables/Get Var",
            "Variables/Define Vars",
            "Loops/Main Loop",
            "Loops/MaxLoop",
            "System/Script Code",
        ]
        for node_type in expected_types:
            short_name = node_type.rsplit("/", 1)[-1]
            self.assertIsNotNone(
                default_node_registry.resolve(node_type, short_name),
                f"default_node_registry missing handler for {node_type}",
            )

    def test_composition_root_and_dispatcher_remain_modular(self):
        """Guardrail ensuring main.py and _evaluate_data_node_body stay decomposed."""
        main_lines = (pathlib.Path(SRC_DIR) / "main.py").read_text(encoding="utf-8").splitlines()
        self.assertLess(len(main_lines), 500, "src/main.py should remain a slim composition root")

        ne_tree = ast.parse((pathlib.Path(SRC_DIR) / "node_engine.py").read_text(encoding="utf-8"))
        ge_cls = next(n for n in ne_tree.body if isinstance(n, ast.ClassDef) and n.name == "GraphEngine")
        eval_fn = next(m for m in ge_cls.body if isinstance(m, ast.FunctionDef) and m.name == "_evaluate_data_node_body")
        eval_len = (eval_fn.end_lineno or eval_fn.lineno) - eval_fn.lineno + 1
        self.assertLess(eval_len, 50, "_evaluate_data_node_body should stay a thin Strategy dispatcher")

    def test_infrastructure_filesystem_and_log_buffer(self):
        """Infrastructure adapters work cleanly without UI or engine dependencies."""
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "nested", "data.txt")
            atomic_write(target, "pyxis-clean-arch")
            self.assertEqual(pathlib.Path(target).read_text(encoding="utf-8"), "pyxis-clean-arch")

        self.assertEqual(to_int_or_default("42", 0), 42)
        self.assertEqual(to_int_or_default("42.8", 0), 42)
        self.assertEqual(to_int_or_default("", 7), 7)
        self.assertEqual(to_int_or_default(None, 9), 9)

        stream = LogBufferStream(original_stream=None)
        LogBufferStream.clear()
        stream.write("hello")
        self.assertEqual(LogBufferStream.get_logs(), ["hello"])
        LogBufferStream.clear()


if __name__ == "__main__":
    unittest.main()
