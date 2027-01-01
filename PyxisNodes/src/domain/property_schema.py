# Pyxis Effector - Plugin for Aegisub
# Copyright (C) 2026 @mandholine, @effector2, @pholguinc
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation version 3.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

"""Canonical Property Classification Schema & Centralised Field Evaluator (SSOT).

Serves as the Single Source of Truth shared between the Graph Execution Engine
(`node_engine.py`) and the Static Graph Validator (`node_validator.py`).

Classification Modes:
    - "A"             : Single Type A Python/Pyxis math/AST expression.
    - "A_LIST"        : Comma-separated Type A expressions.
    - "A_SEMI_NUM"    : Semicolon/comma-separated Type A numeric expressions.
    - "BEZIER_POINTS" : ASSDraw vector OR semicolon-separated x,y expression pairs.
    - "VAR_REF"       : Variable/attribute reference resolved via _eval_sys_var.
    - "B"             : Type B ASS override tags / template string evaluated via eval_string_template.
    - "SHAPE"         : Type B ASSDraw vector or shape preset (single).
    - "SHAPE_LIST"    : Type B comma-separated ASSDraw vectors / shape presets.
    - "COLOR"         : Single colour literal (&H...&, #RRGGBB, rgb(...)) OR context variable reference.
    - "COLOR_LIST"    : Top-level comma-separated list of COLOR items.
    - "TEXT_REF"      : Quoted literal ("text" / 'text') passes as-is; unquoted text resolves as a
                        context/system variable or expression (preserving unresolvable literals).
    - "C"             : Type C literal pass-through (paths, enums, plain text, delimiters).
    - "LAZY"          : Deferred evaluation controlled exclusively by the owning node
                        (e.g. conditional branches that must not execute when inactive).
    - "SPECIAL"       : Delegated to a node-specific evaluator / validator routine.
"""

from __future__ import annotations

import ast
from collections import OrderedDict
import re
from typing import Any, Dict, List, Optional, Pattern, Tuple

_COMPILED_EXPR_CACHE: "OrderedDict[str, Any]" = OrderedDict()
_MAX_COMPILED_EXPR_CACHE = 1024
_SIMPLE_NUMBER_RE = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$")
_ASS_COLOR_RE = re.compile(r"^&[hH][0-9a-fA-F]{6,8}&?$")
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{3,8}$")

# Lazy module-level cache for domain evaluators (avoids repeated imports inside hot loops).
_CACHED_EVALUATORS: Dict[str, Any] = {}

NODE_PROPERTY_SPECS: Dict[str, Dict[str, str]] = {
    # Audio (2)
    "Audio/Modulator": {
        "audio_path": "C", "tag_name": "C", "mode": "C",
        "min_val": "A", "max_val": "A", "gain": "A", "step_ms": "A",
        "smoothing": "A", "min_hz": "A", "max_hz": "A",
        "start_time": "A", "end_time": "A",
    },
    "Audio/Waveform": {
        "audio_path": "C", "mode": "C", "anchor": "C",
        "width": "A", "height": "A", "samples": "A", "gain": "A",
        "thickness": "A", "scale": "A", "min_hz": "A", "max_hz": "A",
        "smoothing": "A", "start_time": "A", "end_time": "A",
    },
    # Basics (12)
    "Basics/Builder": {
        "expandable": "C", "inject_r": "C", "mode": "C", "sub_mode": "C",
        "split_by": "C", "source": "C", "repeat": "SPECIAL",
        "custom_text": "B", "delim": "C",
        "shape_layout": "C", "shape_split_mode": "C",
    },
    "Basics/Color Picker": {"colors": "COLOR_LIST", "formats": "C"},
    "Basics/Concatenate": {"expandable": "C", "mode": "C", "separator": "C"},
    "Basics/Dynamic Format": {"format": "C", "expandable": "C"},
    "Basics/Math": {
        "expandable": "C",
        "category": "C", "operation": "C",
        "seq_mode": "C", "get": "C", "axis": "C", "matrix_op": "C",
        "sign": "C", "cycle": "C", "reals": "C", "is_row": "C",
        "in1": "A", "in2": "A",
        "decimal": "A", "min_val": "A", "max_val": "A", "step": "A",
        "n": "A", "n1": "A", "n2": "A", "tolerance": "A",
        "counter": "A", "a": "A", "b": "A", "c": "A", "init": "A",
        "accel": "A", "size": "A", "angle": "A", "radius": "A",
        "c1": "A", "c2": "A", "c3": "A", "c4": "A",
        "defx": "A", "defy": "A", "shape": "SHAPE",
        "value": "C", "num": "C", "num1": "C", "num2": "C",
        "range": "C", "t": "C", "values": "C",
        "p1": "C", "p2": "C", "p3": "C", "s1": "C", "s2": "C", "p": "C",
        "coefficients": "C", "matrix": "C", "matrix_a": "C", "matrix_b": "C",
        "angles": "C", "val": "C", "fmt": "C",
    },
    "Basics/MultiRandom": {
        "mode": "C", "min": "A", "max": "A", "step": "A",
        "options": "TEXT_REF", "counter": "A", "total": "A", "iterator": "VAR_REF",
    },
    "Basics/MultiTag": {"tag_type": "C", "type": "C"},
    "Basics/Number": {"value": "SPECIAL"},
    "Basics/Once": {"mode": "C", "iterator": "VAR_REF"},
    "Basics/Only": {"condition": "SPECIAL", "mode": "C"},
    "Basics/String": {"value": "SPECIAL"},
    "Basics/Text": {"operation": "C", "start": "A", "length": "A"},
    # Functions (16)
    "Functions/Animation": {
        "mode": "C", "frames": "SHAPE_LIST", "step_ms": "A",
        "start_time": "A", "end_time": "A", "alpha_tag": "B",
        "order": "C", "anchor": "C", "base": "A",
    },
    "Functions/Bezier Curve": {
        "p0": "A_LIST", "p1": "A_LIST", "p2": "A_LIST", "p3": "A_LIST",
        "t": "A", "subdivs": "A", "mode": "C", "shape": "SHAPE",
        "points": "BEZIER_POINTS", "origin": "A_LIST", "traj_mode": "C",
        "dist_range": "A_LIST", "seed": "A", "loops": "A",
    },
    "Functions/Clip Gradient": {
        "cols": "A", "rows": "A", "angle": "A", "padding": "A",
        "pad_top": "A", "pad_bottom": "A", "pad_left": "A", "pad_right": "A",
        "overlap": "A", "order": "C", "out_mode": "C",
    },
    "Functions/Color Gradient": {
        "prog": "A", "colors_str": "COLOR_LIST", "total": "A",
        "accel": "A", "tag_type": "C",
    },
    "Functions/Colorset": {
        "tag_type": "C", "stops": "COLOR_LIST",
    },
    "Functions/Conditioner": {
        "condition": "SPECIAL", "if_true": "LAZY", "if_false": "LAZY",
    },
    "Functions/Glitter": {
        "expandable": "C", "start_time": "A", "end_time": "A",
        "density": "A", "mode": "C", "seed": "A",
        "tags": "B", "mins": "A", "maxs": "A",
        "radius_x": "A", "radius_y": "A", "subdivs": "A",
    },
    "Functions/IMG to pixels": {
        "image_path": "C", "particle_shape": "SHAPE",
        "frame_idx": "A", "frame": "A", "step": "A",
        "alpha_threshold": "A", "scale": "A",
        "anchor": "C", "order": "C",
    },
    "Functions/Interpolator": {
        "iterator": "SPECIAL", "total": "SPECIAL",
        "accel": "SPECIAL", "v1": "SPECIAL", "v2": "SPECIAL",
    },
    "Functions/Move by Tags": {
        "mode": "C",
        "input_interpret": "C",
        "path_sample_mode": "C",
        "order": "C",
        "tags": "B",
        "path_data": "SHAPE_LIST",
        "sample_value": "A",
        "start_time": "A",
        "t1_list": "A_LIST",
        "t2_list": "A_LIST",
        "accel_list": "A_LIST",
        "extra_tags_list": "B",
        "dx": "A",
        "dy": "A",
        "dur": "A",
        "seed": "A",
        "t1": "A",
        "t2": "A",
        "accel": "A",
        "extra_tags": "B",
        "close_path": "C",
    },
    "Functions/Move by Return": {
        "mode": "C",
        "input_interpret": "C",
        "path_sample_mode": "C",
        "order": "C",
        "text": "SPECIAL",
        "path_data": "SHAPE_LIST",
        "sample_value": "A",
        "start_time": "A",
        "t1_list": "A_LIST",
        "t2_list": "A_LIST",
        "accel_list": "A_LIST",
        "extra_tags_list": "B",
        "dx": "A",
        "dy": "A",
        "dur": "A",
        "seed": "A",
        "t1": "A",
        "t2": "A",
        "accel": "A",
        "extra_tags": "B",
        "close_path": "C",
    },
    "Functions/Move by Shadtrick": {
        "mode": "C",
        "input_interpret": "C",
        "path_sample_mode": "C",
        "order": "C",
        "tags": "B",
        "path_data": "SHAPE_LIST",
        "min_shad": "A",
        "sample_value": "A",
        "start_time": "A",
        "t1_list": "A_LIST",
        "t2_list": "A_LIST",
        "accel_list": "A_LIST",
        "extra_tags_list": "B",
        "dx": "A",
        "dy": "A",
        "dur": "A",
        "seed": "A",
        "t1": "A",
        "t2": "A",
        "accel": "A",
        "extra_tags": "B",
        "close_path": "C",
    },
    "Functions/Particles": {
        "shape": "SHAPE", "particle_shape": "SHAPE", "density": "A",
        "redraw_dist": "A", "seed": "A", "scale": "A",
        "mode": "C", "anchor": "C", "order": "C", "close_path": "C", "outer_only": "C",
    },
    "Functions/Polar to Cartesian": {
        "x": "A", "y": "A", "angle": "A", "radius": "A",
    },
    "Functions/Tag Manipulator": {
        "mode": "C", "tags": "B", "target_tag": "C",
    },
    "Functions/Tag Oscillator": {
        "start_time": "A_LIST", "end_time": "A_LIST", "step_ms": "A", "trans_ms": "A",
        "duty_cycle": "A", "tags": "B", "accel": "A",
        "dilat_step_ms": "A", "dilat_trans_ms": "A", "offset_seq_ms": "A",
        "custom_trans_in_mid": "B", "rhythm_pattern": "A_SEMI_NUM", "mode": "C", "order_mode": "C",
    },
    "Functions/Text on Path": {
        "shape": "SHAPE", "mode": "C", "offset": "A",
        "extra_angle": "A", "subdivs": "A",
    },
    "Functions/Text to Shape": {
        "text": "TEXT_REF", "font_name": "TEXT_REF", "font_size": "A", "scale": "A",
    },
    # Loops (3)
    "Loops/Main Loop": {"iterator": "C", "blank_mode": "C", "preserve_tags": "C"},
    "Loops/MaxLoop": {
        "mode": "C", "iterations": "SPECIAL", "step_ms": "SPECIAL",
        "start_time": "SPECIAL", "end_time": "SPECIAL", "var_name": "SPECIAL",
    },
    "Loops/Module": {"iter": "SPECIAL", "total": "SPECIAL", "sub_m": "SPECIAL"},
    # Shape (13)
    "Shape/Array": {
        "mode": "C", "out_mode": "C", "anchor": "C", "order": "C",
        "scale": "A", "t": "A", "cols": "A", "rows": "A",
        "spacing_x": "A", "spacing_y": "A", "explosion": "A", "tags": "B",
        "rings": "A", "count_per_ring": "A", "radius": "A", "radius_step": "A",
        "rotate_step": "A", "count": "A", "turns": "A", "max_radius": "A",
        "angle_step": "A", "area_width": "A", "area_height": "A",
        "seed": "A", "formation": "SHAPE",
    },
    "Shape/Clipper": {
        "mode": "C", "shape_a": "SHAPE", "shape_b": "SHAPE",
        "delta": "A", "post_offset": "A", "subj_fill": "C", "clip_fill": "C",
        "join_type": "C", "end_type": "C", "miter_limit": "A",
        "arc_tolerance": "A", "clean_dist": "A", "strictly_simple": "A",
        "reverse_subj": "A", "reverse_clip": "A", "anchor": "C",
        "out_mode": "C", "scale": "A",
    },
    "Shape/Concentric Borders": {
        "shape": "SHAPE", "mode": "C", "loop_count": "A",
        "separation": "A_LIST", "overlap": "A",
        "out_mode": "C", "anchor": "C",
    },
    "Shape/Filter": {
        "mode": "C", "expr_x": "SPECIAL", "expr_y": "SPECIAL",
        "t": "A", "subdivs": "A", "anchor": "C",
    },
    "Shape/IMG to Shape": {
        "image_path": "C", "frame_idx": "A", "threshold": "A",
        "tolerance": "A", "alphamax": "A", "opttoler": "A",
        "out_scale": "A", "out_w": "A", "out_h": "A",
        "offset_x": "A", "offset_y": "A", "img_scale": "A",
        "bin_mode": "C", "mode": "C", "anchor": "C",
        "invert": "C", "invert_img": "C",
    },
    "Shape/Library": {"category": "C", "shape": "C"},
    "Shape/Manipulator": {
        "mode": "C", "anchor": "C", "axis": "C", "t": "A",
        "scale_x": "A", "scale_y": "A", "angle": "A",
        "skew_x": "A", "skew_y": "A", "density": "A", "offset_border": "A",
        "factor": "A", "offset_x": "A", "offset_y": "A",
        "angle_x": "A", "angle_y": "A", "angle_z": "A", "delta": "A",
    },
    "Shape/Multi": {
        "mode": "C", "size": "A", "width": "A", "height": "A",
        "anchor": "C", "order": "C", "px": "A", "space": "A",
        "separation": "A", "angle": "A", "t": "A", "tags": "B",
        "loop_mode": "C", "out_mode": "C", "dx": "A", "dy": "A",
        "sides": "A", "rings": "A", "n_layers": "A", "bord": "A",
        "length": "A", "parts": "A", "r_out": "A", "r_in": "A",
        "r_hole": "A", "slant": "A", "size1": "A", "size2": "A",
        "loop": "A", "fold_w": "A",
    },
    "Shape/Reveal": {
        "mode": "C", "shape": "SHAPE", "guide_path": "SHAPE", "iris_shape": "SHAPE",
        "progress": "A", "angle": "A", "edge_style": "C", "amplitude": "A",
        "frequency": "A", "subdivs": "A", "slats": "A", "stagger": "A",
        "drops": "A", "cols": "A", "rows": "A", "bias": "A", "dot_shape": "C",
        "cells": "A", "brush_width": "A", "order": "C", "island_mode": "C",
        "seed": "A", "anchor": "C", "out_mode": "C", "action": "C",
        "path_mode": "C", "subpath_offset": "A",
    },
    "Shape/Slicer": {
        "mode": "C", "out_mode": "C", "anchor": "C", "order": "C",
        "overlap": "A", "accel": "A", "cols": "A", "rows": "A",
        "size_x": "A", "size_y": "A", "scale_x": "A", "scale_y": "A",
        "offset_x": "A", "offset_y": "A", "angle": "A",
        "text_scale": "A", "pre_offset": "A",
    },
    "Shape/Stroke": {
        "width": "A", "join_mode": "C", "cap_mode": "C", "miter_limit": "A",
    },
    "Shape/Transform": {
        "mode": "C", "anchor": "C", "axis": "C", "t": "A",
        "ratio": "A", "inflate_mode": "C",
        "angle_x": "A", "angle_y": "A", "radius": "A",
        "corner_mode": "C", "bend": "A", "curve": "A", "step_px": "A",
        "target_shape": "SHAPE", "mid_shape": "SHAPE", "energy": "A",
        "cut_mode": "C", "split_side": "C", "interp_mode": "C",
        "cut_size_x": "A", "cut_size_y": "A", "cut_pattern_shape": "SHAPE",
    },
    "Shape/Union & Divide": {
        "mode": "C", "fill_type": "C", "clean_self_intersect": "A",
        "anchor": "C", "order": "C", "shape": "SHAPE", "shape_b": "SHAPE",
        "tags": "B", "accel": "A", "tagmode": "C",
    },
    "Shape/Walker": {
        "progress": "A", "start_t": "A", "mode": "C",
        "invert": "C", "subdivs": "A", "close_path": "C",
    },
    # System (4)
    "System/Benchmark Math": {"iterations": "A", "complexity": "C"},
    "System/Output": {
        "apply_to": "C", "queue_id": "C", "queue_order": "C",
        "origin_align": "C", "layer": "A", "enabled": "C", "tree_folded": "C",
    },
    "System/Previewer": {"output_ids": "C", "render_mode": "C", "disabled_outputs": "C"},
    "System/Script Code": {"language": "C", "script": "SPECIAL", "inputs_count": "C"},
    # Time (15)
    "Time/Duration": {"start_time": "A", "end_time": "A"},
    "Time/Format ASS Time": {"time": "A"},
    "Time/Frame to Time": {
        "format": "C", "source": "C", "frames": "A",
        "frame_dur": "A", "iter_name": "VAR_REF",
    },
    "Time/Ipol": {"dur_ms": "A", "points": "A_LIST", "accel": "A"},
    "Time/Lead In": {"delay_ms": "A"},
    "Time/Lead Out": {"delay_ms": "A"},
    "Time/Loop 1": {"delay_ms": "A", "mode": "C"},
    "Time/Loop 2": {"delay_ms": "A", "mode": "C"},
    "Time/Middle 1": {"delay_ms": "A"},
    "Time/Middle 2": {"delay_ms": "A"},
    "Time/Offset": {"base": "A", "offset_ms": "A"},
    "Time/Parse ASS Time": {"ass_time": "TEXT_REF"},
    "Time/Retime": {
        "phase": "C", "tags": "B", "offset_in": "A", "offset_out": "A",
        "accel": "A", "custom_start": "A", "custom_end": "A",
    },
    "Time/Synced": {
        "mode": "C", "progression_const": "A", "fade_dur": "A",
        "max_added_time": "A", "delay_ms": "A", "max_gap_threshold": "A",
    },
    "Time/Time to Frame": {
        "mode": "C", "source": "C", "time": "A", "frame_dur": "A",
    },
    # Variables (4)
    "Variables/Define Vars": {"variables": "SPECIAL"},
    "Variables/Get Var": {"var_name": "VAR_REF"},
    "Variables/Memory": {"mode": "C", "key": "TEXT_REF", "value": "B", "default": "B"},
    "Variables/Sys Var": {"var_name": "VAR_REF"},
}

_RE_DYNAMIC_IN_PORT = re.compile(r"^In\d+$")

NODE_DYNAMIC_PROPERTY_PATTERNS: Dict[str, Tuple[Tuple[Pattern[str], str], ...]] = {
    "Basics/Concatenate": ((_RE_DYNAMIC_IN_PORT, "B"),),
    "Basics/Dynamic Format": ((_RE_DYNAMIC_IN_PORT, "B"),),
}


def get_property_mode(node_type: str, prop_key: str) -> Optional[str]:
    """Returns the canonical classification mode for a node property key.

    Checks static property specs first, then dynamic property regex patterns
    (e.g. `In1..InN` on `Basics/Concatenate` and `Basics/Dynamic Format`).

    Args:
        node_type: Canonical `Category/Name` node type string.
        prop_key: Property key name.

    Returns:
        Classification mode string (e.g. "A", "B", "C", "LAZY", "SPECIAL") or None.
    """
    spec = NODE_PROPERTY_SPECS.get(node_type)
    if spec is not None and prop_key in spec:
        return spec[prop_key]
    patterns = NODE_DYNAMIC_PROPERTY_PATTERNS.get(node_type)
    if patterns:
        for pat, mode in patterns:
            if pat.match(prop_key):
                return mode
    return None


def clean_inline_newlines(val: Any) -> str:
    """Strips physical line breaks (`\\r\\n`, `\\r`, `\\n`) while preserving literal ASS `\\n`/`\\N`."""
    if val is None:
        return ""
    return str(val).replace("\r\n", "").replace("\r", "").replace("\n", "")


def _get_evaluators() -> Dict[str, Any]:
    """Lazily cache domain evaluator functions once per process."""
    if not _CACHED_EVALUATORS:
        from domain.string_evaluator import eval_pyxis_expr, eval_string_template
        from domain.node_engine import _eval_sys_var
        from domain.utils import parse_color_to_rgb, rgb_to_ass_color
        _CACHED_EVALUATORS["eval_string_template"] = eval_string_template
        _CACHED_EVALUATORS["eval_pyxis_expr"] = eval_pyxis_expr
        _CACHED_EVALUATORS["eval_sys_var"] = _eval_sys_var
        _CACHED_EVALUATORS["parse_color_to_rgb"] = parse_color_to_rgb
        _CACHED_EVALUATORS["rgb_to_ass_color"] = rgb_to_ass_color
    return _CACHED_EVALUATORS


def split_top_level(raw: Any, sep: str = ",") -> List[str]:
    """Split a string by `sep` only at bracket/quote depth 0 (preserving expressions like `syl.dur / 2 + 10`)."""
    s = "" if raw is None else str(raw)
    if not s:
        return []
    parts: List[str] = []
    start = 0
    depth = 0
    quote: Optional[str] = None
    escaped = False
    for i, ch in enumerate(s):
        if escaped:
            escaped = False
            continue
        if quote is not None:
            if ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            continue
        if ch in ('"', "'"):
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth > 0:
                depth -= 1
        elif ch == sep and depth == 0:
            parts.append(s[start:i].strip())
            start = i + 1
    parts.append(s[start:].strip())
    return parts


def _compile_expr_cached(expr: str) -> Optional[Any]:
    """Return a cached compiled code object for a pure expression string (bounded LRU)."""
    hit = _COMPILED_EXPR_CACHE.get(expr)
    if hit is not None:
        _COMPILED_EXPR_CACHE.move_to_end(expr)
        return hit
    try:
        tree = ast.parse(expr, mode="eval")
        code_obj = compile(tree, "<pyxis_prop_expr>", "eval")
    except SyntaxError:
        return None
    _COMPILED_EXPR_CACHE[expr] = code_obj
    _COMPILED_EXPR_CACHE.move_to_end(expr)
    while len(_COMPILED_EXPR_CACHE) > _MAX_COMPILED_EXPR_CACHE:
        _COMPILED_EXPR_CACHE.popitem(last=False)
    return code_obj


def resolve_text_ref(raw_val: Any, context: Optional[Dict[str, Any]] = None) -> str:
    """Resolve a TEXT_REF field using the canonical rule:

    - Quoted literal ("text" or 'text'): strips outer quotes and returns immediately in O(1).
    - Unquoted text: attempts to evaluate as a context/system variable or expression (preserving
      original text only when it cannot be resolved, e.g. legacy unquoted font names or keys).
    """
    if raw_val is None:
        return ""
    s = clean_inline_newlines(raw_val).strip()
    if not s:
        return ""
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        return s[1:-1]
    if _SIMPLE_NUMBER_RE.match(s):
        return s
    if not isinstance(context, dict):
        return s

    evs = _get_evaluators()
    # Try direct context/system variable lookup first (fast-path for syl.text, line.color3, etc.).
    try:
        resolved_var = evs["eval_sys_var"](s, context)
        if resolved_var is not None and str(resolved_var) != "" and str(resolved_var) != s:
            return str(resolved_var)
        # eval_sys_var returns "" on unknown identifier in some branches; try compiled eval below.
    except Exception:
        pass

    # Fallback: evaluate pure Python/context expression (supports word.syls[1].text_stripped, etc.).
    code_obj = _compile_expr_cached(s)
    if code_obj is not None:
        try:
            safe_env = {"__builtins__": {"len": len, "min": min, "max": max, "abs": abs, "round": round, "int": int, "float": float, "str": str}}
            val = eval(code_obj, safe_env, context)
            if val is not None:
                return str(val)
        except Exception:
            pass

    return s


def resolve_color_value(raw_val: Any, context: Optional[Dict[str, Any]] = None, default: str = "&HFFFFFF&") -> str:
    """Resolve a COLOR field (literal hex/ASS colour or context variable like `line.color3`) to '&HBBGGRR&'."""
    if raw_val is None:
        return default
    s = clean_inline_newlines(raw_val).strip()
    if not s:
        return default
    # Strip quotes if user passed a quoted colour literal.
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        s = s[1:-1].strip()
        if not s:
            return default
    if _ASS_COLOR_RE.match(s):
        return (s if s.endswith("&") else s + "&").upper()

    evs = _get_evaluators()
    if _HEX_COLOR_RE.match(s):
        r, g, b = evs["parse_color_to_rgb"](s)
        return evs["rgb_to_ass_color"](r, g, b)

    # Resolve context variable or expression (e.g. line.color3, syl.color1, word['n'].color1).
    resolved = resolve_text_ref(s, context).strip()
    if not resolved:
        return default
    if _ASS_COLOR_RE.match(resolved):
        return (resolved if resolved.endswith("&") else resolved + "&").upper()
    if resolved == s and not resolved.lower().startswith("rgb"):
        # Unresolved bare identifier (e.g. typo) falls back to canonical default colour.
        return default
    r, g, b = evs["parse_color_to_rgb"](resolved)
    return evs["rgb_to_ass_color"](r, g, b)


def resolve_color_list_value(raw_val: Any, context: Optional[Dict[str, Any]] = None, default: str = "&HFFFFFF&") -> str:
    """Resolve a COLOR_LIST field (comma-separated colours or variables) into ASS '&HBBGGRR&' items."""
    if raw_val is None:
        return ""
    if isinstance(raw_val, list):
        return ",".join(resolve_color_value(item, context, default=default) for item in raw_val)
    items = [tok for tok in split_top_level(raw_val, ",") if tok != ""]
    return ",".join(resolve_color_value(tok, context, default=default) for tok in items)


def resolve_property_value(
    node_type: str,
    prop_key: str,
    raw_val: Any,
    context: Optional[Dict[str, Any]] = None,
    *,
    node_id: Any = None,
    force_mode: Optional[str] = None,
) -> Any:
    """Evaluates a single inline node property according to its canonical schema mode.

    Args:
        node_type: Canonical `Category/Name` node type string.
        prop_key: Property key name.
        raw_val: Raw inline property value stored on the node.
        context: Active DAG runtime context dictionary.
        node_id: Optional node identifier for stochastic callsite isolation.
        force_mode: Optional explicit mode override (used by LAZY nodes once a branch is selected).

    Returns:
        Evaluated value according to schema mode, or pass-through for Type C / LAZY.
    """
    if raw_val is None:
        return ""
    mode = force_mode or get_property_mode(node_type, prop_key)
    if mode in (None, "C", "LAZY"):
        return raw_val

    if mode == "COLOR_LIST":
        return resolve_color_list_value(raw_val, context)

    cleaned = clean_inline_newlines(raw_val)
    if not cleaned:
        return ""

    if mode == "COLOR":
        return resolve_color_value(cleaned, context)

    if mode == "TEXT_REF":
        return resolve_text_ref(cleaned, context)

    evs = _get_evaluators()

    if mode == "B":
        prev_label = None
        has_prev_label = False
        prev_nid = None
        has_prev_nid = False
        if isinstance(context, dict):
            has_prev_label = "_active_callsite_label" in context
            prev_label = context.get("_active_callsite_label")
            context["_active_callsite_label"] = f"prop:{prop_key}"
            if node_id is not None:
                has_prev_nid = "_active_node_id" in context
                prev_nid = context.get("_active_node_id")
                context["_active_node_id"] = node_id
        try:
            return evs["eval_string_template"](cleaned, context)
        finally:
            if isinstance(context, dict):
                if has_prev_label:
                    context["_active_callsite_label"] = prev_label
                else:
                    context.pop("_active_callsite_label", None)
                if node_id is not None:
                    if has_prev_nid:
                        context["_active_node_id"] = prev_nid
                    else:
                        context.pop("_active_node_id", None)

    if mode == "A":
        stripped = cleaned.strip()
        if _SIMPLE_NUMBER_RE.match(stripped):
            return stripped
        return evs["eval_pyxis_expr"](cleaned, context, default=cleaned)

    return raw_val


def resolve_port_or_prop(
    engine: Any,
    node: Dict[str, Any],
    port_idx: int,
    prop_key: str,
    context: Optional[Dict[str, Any]] = None,
    *,
    default: Any = "",
    force_mode: Optional[str] = None,
) -> Any:
    """Resolves a node input with strict priority: connected wire > evaluated inline property.

    When a wire is connected to `port_idx`, the inline property is never evaluated,
    preventing redundant computation, double evaluation, and phantom random draws.

    Args:
        engine: Active GraphEngine instance providing `get_input_value`.
        node: Node dictionary containing `id`, `type`, `inputs`, and `properties`.
        port_idx: Zero-based input port index.
        prop_key: Canonical inline property key name.
        context: Active DAG runtime context dictionary.
        default: Fallback value when neither wire nor inline property is set.
        force_mode: Optional explicit evaluation mode override for LAZY branches.

    Returns:
        Resolved port value from the upstream wire or the evaluated inline property.
    """
    inputs = node.get("inputs", [])
    has_link = isinstance(inputs, list) and port_idx < len(inputs) and inputs[port_idx].get("link") is not None
    if has_link:
        return engine.get_input_value(node, port_idx, context)

    props = node.get("properties", {}) if isinstance(node.get("properties"), dict) else {}
    raw_val = props.get(prop_key, default)
    if raw_val is None or raw_val == "":
        return default
    return resolve_property_value(
        str(node.get("type", "")),
        prop_key,
        raw_val,
        context,
        node_id=node.get("id"),
        force_mode=force_mode,
    )
