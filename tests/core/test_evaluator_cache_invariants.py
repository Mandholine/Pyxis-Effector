# -*- coding: utf-8 -*-
"""Regression tests for evaluator/engine cache invalidation and zero-behavior-change optimisations."""

import os
import sys
import unittest
from types import SimpleNamespace

_PYXIS_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "PyxisNodes"))
_SRC_DIR = os.path.join(_PYXIS_ROOT, "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from domain import node_engine
from domain.node_engine import GraphEngine, _apply_set_vars_to_context_helper, _eval_num_expr
from domain.string_evaluator import (
    _AST_EXPR_CACHE,
    clear_string_eval_cache,
    eval_python_expr,
    eval_string_template,
    expand_custom_dark_tags,
)


class TestEvaluatorCacheInvariants(unittest.TestCase):
    """Verifies live context mutations, style cache isolation, and cache clearing."""

    def test_context_mutation_after_initial_eval_is_never_stale(self):
        """Mutating/overwriting variables in Define Vars or context updates subsequent string_evaluator calls."""
        ctx = {
            "l": SimpleNamespace(i=1, layer=0, actor="Lead"),
            "line": SimpleNamespace(i=1, layer=0, actor="Lead", start_time=0, end_time=1000),
            "syl": SimpleNamespace(i=1, syl_start=0, syl_end=200, start_time=0, end_time=200, dur=200, width=50, text="ka"),
            "fx": SimpleNamespace(dur=1000),
        }
        ctx["active_unit"] = ctx["syl"]
        ctx["active_line"] = ctx["line"]

        _apply_set_vars_to_context_helper('offset = syl.width + 10\ntag_var = "\\blur2"', ctx)
        self.assertEqual(eval_string_template("(offset)-(tag_var)", ctx), r"60-\blur2")
        self.assertEqual(_eval_num_expr("syl.width", ctx), 50.0)
        self.assertEqual(eval_python_expr("syl.text", ctx), "ka")

        # Overwrite injected variable and system field on the same context object
        _apply_set_vars_to_context_helper('offset = 999\ntag_var = "\\bord5"\ndur = 450', ctx)
        self.assertEqual(eval_string_template("(offset)-(tag_var)-(dur)", ctx), r"999-\bord5-450")
        self.assertEqual(_eval_num_expr("offset", ctx), 999.0)

    def test_style_props_cache_respects_active_line_and_styleref_changes(self):
        """Changing active line or styleref on the same context dict updates Dark Tag restorations."""
        style_a = SimpleNamespace(
            scale_x=100.0, scale_y=100.0, fontsize=40.0, fontname="Arial",
            color1="&H00112233&", color2="&H000000FF&", color3="&H00000000&", color4="&H00000000&",
            alpha1="&H00&", alpha2="&H00&", alpha3="&H00&", alpha4="&H00&",
            spacing=0, outline=2, shadow=0, angle=0, align=2, bold=False, italic=False, underline=False, strikeout=False,
        )
        style_b = SimpleNamespace(
            scale_x=150.0, scale_y=80.0, fontsize=60.0, fontname="Impact",
            color1="&H00AABBCC&", color2="&H000000FF&", color3="&H00000000&", color4="&H00000000&",
            alpha1="&H00&", alpha2="&H00&", alpha3="&H00&", alpha4="&H00&",
            spacing=0, outline=4, shadow=1, angle=0, align=5, bold=True, italic=False, underline=False, strikeout=False,
        )
        line_a = SimpleNamespace(styleref=style_a, style_name="Default")
        line_b = SimpleNamespace(styleref=style_b, style_name="Alt")
        ctx = {"line": line_a, "active_line": line_a}

        self.assertEqual(expand_custom_dark_tags(r"\c~\fscxy~", ctx), r"\c&H112233&\fscx100\fscy100")

        # Switch active line & styleref on the same context dict
        ctx["line"] = line_b
        ctx["active_line"] = line_b
        self.assertEqual(expand_custom_dark_tags(r"\c~\fscxy~", ctx), r"\c&HAABBCC&\fscx150\fscy80")

    def test_clear_string_eval_cache_clears_all_expression_and_engine_caches(self):
        """clear_string_eval_cache clears AST, Define Vars parsed, and Basics/Number parts caches."""
        ctx = {"syl": SimpleNamespace(i=2, width=30)}
        ctx["active_unit"] = ctx["syl"]

        eval_python_expr("syl.i + 5", ctx)
        _apply_set_vars_to_context_helper("x = 1 + 2", ctx)
        node_engine._eval_number_node_value({"value": "10, syl.i"}, ctx)

        self.assertGreater(len(_AST_EXPR_CACHE), 0)
        self.assertGreater(len(node_engine._DEFVARS_PARSED_CACHE), 0)
        self.assertGreater(len(node_engine._NUMBER_NODE_PARTS_CACHE), 0)

        clear_string_eval_cache()

        self.assertEqual(len(_AST_EXPR_CACHE), 0)
        self.assertEqual(len(node_engine._DEFVARS_PARSED_CACHE), 0)
        self.assertEqual(len(node_engine._NUMBER_NODE_PARTS_CACHE), 0)


if __name__ == "__main__":
    unittest.main()
