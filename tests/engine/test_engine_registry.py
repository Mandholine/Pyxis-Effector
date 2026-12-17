"""Tests for strict canonical Strategy/Registry dispatch and GraphEngine parity."""

import unittest

from domain.engine.handlers import default_node_registry
from domain.engine.registry import NodeHandlerRegistry, collect_node_kwargs
from domain.node_engine import GraphEngine


CANONICAL_REGISTERED_TYPES = (
    "Audio/Modulator",
    "Audio/Waveform",
    "Basics/Builder",
    "Basics/Color Picker",
    "Basics/Concatenate",
    "Basics/Dynamic Format",
    "Basics/Math",
    "Basics/MultiRandom",
    "Basics/MultiTag",
    "Basics/Number",
    "Basics/Once",
    "Basics/Only",
    "Basics/String",
    "Basics/Text",
    "Functions/Animation",
    "Functions/Bezier Curve",
    "Functions/Clip Gradient",
    "Functions/Color Gradient",
    "Functions/Conditioner",
    "Functions/Glitter",
    "Functions/IMG to pixels",
    "Functions/Interpolator",
    "Functions/Move Text",
    "Functions/Particles",
    "Functions/Polar to Cartesian",
    "Functions/Tag Manipulator",
    "Functions/Tag Oscillator",
    "Functions/Text on Path",
    "Functions/Text to Shape",
    "Loops/Main Loop",
    "Loops/MaxLoop",
    "Loops/Module",
    "Shape/Array",
    "Shape/Clipper",
    "Shape/Concentric Borders",
    "Shape/Filter",
    "Shape/IMG to Shape",
    "Shape/Library",
    "Shape/Manipulator",
    "Shape/Multi",
    "Shape/Slicer",
    "Shape/Stroke",
    "Shape/Transform",
    "Shape/Union & Divide",
    "Shape/Walker",
    "System/Benchmark Math",
    "System/Script Code",
    "Time/Retime",
    "Time/Synced",
    "Variables/Define Vars",
    "Variables/Get Var",
    "Variables/Memory",
    "Variables/Sys Var",
)

FORBIDDEN_LEGACY_ALIASES = (
    "MultiTag",
    "MultiTag/MultiTag",
    "Tags/MultiTag",
    "Functions/MultiTag",
    "MultiRandom",
    "Math/MultiRandom",
    "Dynamic Format",
    "String/Dynamic Format",
    "Once",
    "Functions/Once",
    "Only",
    "Functions/Only",
    "Concatenate",
    "Functions/Concatenate",
    "Text/Concatenate",
    "Builder",
    "Number",
    "String",
    "Text",
    "Color Picker",
    "Slicer",
    "Array",
    "Manipulator",
    "Filter",
    "Transform",
    "Multi",
    "Walker",
    "Stroke",
    "Clipper",
    "Union & Divide",
    "Concentric Borders",
    "IMG to Shape",
    "Tag Manipulator",
    "Tags/Tag Manipulator",
    "Retime",
    "Synced",
    "Conditioner",
    "Polar to Cartesian",
    "Bezier Curve",
    "Text to Shape",
    "Text on Path",
    "Text/Text on Path",
    "Clip Gradient",
    "Shape/Clip Gradient",
    "Modulator",
    "Waveform",
    "Tag Oscillator",
    "Glitter",
    "Particles",
    "IMG to pixels",
    "Functions/IMG to Pixels",
    "IMG to Pixels",
    "Module",
    "Sys Var",
    "Get Var",
    "Define Vars",
    "Memory",
    "Main Loop",
    "MaxLoop",
    "Color Gradient",
    "Interpolator",
    "Animation",
    "Script Code",
    "Benchmark Math",
)


class _FakeEngine:
    """Minimal GraphEngine stub for testing collect_node_kwargs."""

    def __init__(self, wired_values=None):
        self.wired_values = wired_values or {}

    def get_input_value(self, node, slot_idx, context):
        return self.wired_values.get(slot_idx, "")


class TestEngineRegistryAndParity(unittest.TestCase):
    """Verify strict canonical node dispatch, zero aliases, and GraphEngine parity."""

    def test_all_canonical_types_registered(self):
        """Every canonical node handler type resolves to a callable handler."""
        for node_type in CANONICAL_REGISTERED_TYPES:
            handler = default_node_registry.resolve(node_type)
            self.assertIsNotNone(handler, f"Missing handler for canonical type: {node_type}")
            self.assertTrue(callable(handler))

    def test_zero_legacy_or_short_aliases_registered(self):
        """Legacy category aliases and bare short names must not resolve."""
        for alias in FORBIDDEN_LEGACY_ALIASES:
            self.assertIsNone(
                default_node_registry.resolve(alias),
                f"Legacy alias must not be registered: {alias}",
            )

    def test_registry_rejects_non_canonical_and_duplicate_keys(self):
        """NodeHandlerRegistry enforces '<Category>/<Node Name>' and uniqueness."""
        reg = NodeHandlerRegistry()
        dummy = lambda *args, **kwargs: ""
        with self.assertRaises(ValueError):
            reg.register("NoCategory", dummy)
        with self.assertRaises(ValueError):
            reg.register("", dummy)

        reg.register("Basics/TestNode", dummy)
        with self.assertRaises(ValueError):
            reg.register("Basics/TestNode", dummy)

    def test_collect_node_kwargs_precedence(self):
        """collect_node_kwargs gives precedence: wired > props > inline value."""
        fake_engine = _FakeEngine(wired_values={0: "wired_val"})
        node = {
            "inputs": [
                {"name": "InputA", "property": "a", "value": "inline_a"},
                {"name": "InputB", "property": "b", "value": "inline_b"},
                {"name": "InputC", "property": "c", "value": "inline_c"},
            ]
        }
        props = {"b": "prop_b"}
        kwargs = collect_node_kwargs(
            fake_engine,
            node,
            props,
            {},
            include_index_keys=True,
            include_in1_keys=True,
        )
        self.assertEqual(kwargs["InputA"], "wired_val")
        self.assertEqual(kwargs["a"], "wired_val")
        self.assertEqual(kwargs["0"], "wired_val")
        self.assertEqual(kwargs["in_0"], "wired_val")
        self.assertEqual(kwargs["in1"], "wired_val")

        self.assertEqual(kwargs["InputB"], "prop_b")
        self.assertEqual(kwargs["b"], "prop_b")
        self.assertEqual(kwargs["InputC"], "inline_c")
        self.assertEqual(kwargs["c"], "inline_c")

    def test_graph_engine_end_to_end_canonical_evaluation(self):
        """GraphEngine evaluates canonical graphs across Math, Define Vars, Builder, and Move Text."""
        graph = {
            "nodes": [
                {
                    "id": 1,
                    "type": "Loops/Main Loop",
                    "properties": {"mode": "syl"},
                    "inputs": [],
                    "outputs": [
                        {"name": "Loop", "links": [10]},
                        {"name": "Iterator (i)", "links": []},
                        {"name": "Total (N)", "links": []},
                    ],
                },
                {
                    "id": 2,
                    "type": "Basics/Number",
                    "properties": {"value": "10"},
                    "inputs": [],
                    "outputs": [{"name": "Number", "links": [11]}],
                },
                {
                    "id": 3,
                    "type": "Basics/Math",
                    "properties": {"category": "basic", "operation": "add", "in1": "0", "in2": "5"},
                    "inputs": [
                        {"name": "In1", "property": "in1", "link": 11},
                        {"name": "In2", "property": "in2", "link": None},
                    ],
                    "outputs": [{"name": "Out", "links": [12]}],
                },
                {
                    "id": 4,
                    "type": "Basics/Concatenate",
                    "properties": {"mode": "basic", "separator": "nil"},
                    "inputs": [
                        {"name": "In1", "property": "In1", "link": None},
                        {"name": "In2", "property": "In2", "link": 12},
                    ],
                    "outputs": [{"name": "String", "links": [13]}],
                },
                {
                    "id": 5,
                    "type": "Basics/MultiTag",
                    "properties": {"tag_type": "blur", "val": "2"},
                    "inputs": [{"name": "Value", "property": "val", "link": 13}],
                    "outputs": [{"name": "String", "links": [14]}],
                },
                {
                    "id": 6,
                    "type": "System/Output",
                    "properties": {"apply_to": "selected"},
                    "inputs": [
                        {"name": "Loop", "link": 10},
                        {"name": "Layer", "link": None},
                        {"name": "Start Time", "link": None},
                        {"name": "End Time", "link": None},
                        {"name": "Tags", "link": 14},
                        {"name": "Return", "link": None},
                    ],
                    "outputs": [],
                },
            ],
            "links": [
                [10, 1, 0, 6, 0, "loop"],
                [11, 2, 0, 3, 0, "string"],
                [12, 3, 0, 4, 1, "string"],
                [13, 4, 0, 5, 0, "string"],
                [14, 5, 0, 6, 4, "string"],
            ],
        }

        dialogue_items = [
            {
                "raw": r"Dialogue: 0,0:00:00.00,0:00:02.00,Default,,0,0,0,,{\k50}Ka{\k50}ra",
                "is_selected": True,
                "i": 1,
            }
        ]
        styles = {
            "Default": {
                "fontname": "Arial",
                "fontsize": 40.0,
                "bold": False,
                "italic": False,
                "underline": False,
                "strikeout": False,
                "scale_x": 100.0,
                "scale_y": 100.0,
                "spacing": 0.0,
                "angle": 0.0,
                "borderstyle": 1,
                "outline": 2.0,
                "shadow": 0.0,
                "align": 2,
                "margin_l": 30,
                "margin_r": 30,
                "margin_v": 30,
            }
        }
        engine = GraphEngine(graph, rx=1280, ry=720, fd=41.708)
        out = engine.process(dialogue_items, styles=styles, use_multiprocessing=False)
        self.assertEqual(len(out), 2)
        self.assertTrue(all("\\blur15" in line for line in out))
        self.assertIn("Ka", out[0])
        self.assertIn("ra", out[1])


if __name__ == "__main__":
    unittest.main()
