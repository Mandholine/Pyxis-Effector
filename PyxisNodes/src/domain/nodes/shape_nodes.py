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
# For any question you can visit: https://discord.gg/fsxRESeQZN

"""Vector shape library and shape manipulation nodes."""

import re
import math
import re
from collections import OrderedDict
import numpy as np
from domain.decorators import pyxis_node, NODE_REGISTRY
from domain.string_evaluator import merge_override_tags, tokenize_ass_tags, TagToken
from domain.clipper_engine import PyxisShapeStr

_SHAPE_BBOX_CACHE = OrderedDict()
_SHAPE_BBOX_MAX_CACHE = 2048

_PARSE_SEGMENTS_CACHE = OrderedDict()
_PARSE_SEGMENTS_MAX_CACHE = 1024

_WALKER_PARAM_CACHE = OrderedDict()
_WALKER_PARAM_MAX_CACHE = 1024

_CONCENTRIC_RINGS_CACHE = OrderedDict()
_CONCENTRIC_RINGS_MAX_CACHE = 512

_SHAPE_REDRAW_CACHE = OrderedDict()
_SHAPE_REDRAW_MAX_CACHE = 512

# Note: merge_override_tags, tokenize_ass_tags, and TagToken are imported from
# string_evaluator to maintain a single canonical source of truth for tag manipulation.


def split_shape_and_tags(val, override_tag: str = ""):
    """Splits an input string containing optional leading ASS tag blocks and vector drawing.

    Extracts leading ASS tag overrides (e.g. '{\\an7\\pos(100,200)\\p1}') from the ASSDraw
    drawing payload ('m 0 0...'). If no tags exist, returns an empty string for tags.
    If override_tag is provided, it is logically merged into the extracted tags block
    (e.g. \\pos overriding \\move or previous \\pos, preserving all other tags).

    Args:
        val (Any): Input object or string to be split.
        override_tag (str): Optional ASS override tag to logically merge into tags_prefix.

    Returns:
        tuple[str, str]: A pair of (tags_prefix, raw_drawing).
    """
    if val is None:
        return "", ""

    if isinstance(val, PyxisShapeStr) and val._tags_prefix is not None and val._raw_drawing is not None:
        tags_prefix = val._tags_prefix
        raw_drawing = val._raw_drawing
        if override_tag and str(override_tag).strip():
            tags_prefix = merge_override_tags(tags_prefix, override_tag)
        return tags_prefix, raw_drawing

    s = str(val).strip()
    if not s:
        return "", ""
    m = re.match(r'^((?:\{[^}]*\}\s*)+)(.*)$', s, re.DOTALL)
    if m:
        tags_prefix = m.group(1).rstrip() + " "
        raw_drawing = m.group(2).strip()
    else:
        tags_prefix = ""
        raw_drawing = s

    if override_tag and str(override_tag).strip():
        tags_prefix = merge_override_tags(tags_prefix, override_tag)

    return tags_prefix, raw_drawing


def _tokenize_shape_with_tags(drawing: str) -> list:
    """Tokenizes an ASSdraw string while isolating inline ASS override blocks {...} as atomic tokens."""
    s = str(drawing or "")
    if "{" not in s:
        return s.split()
    return re.findall(r'\{[^}]*\}|[^{}\s]+', s)


def _join_shape_tokens(tokens: list, trailing_space: bool = False) -> str:
    """Reconstructs an ASSdraw string from tokens while keeping inline {...} blocks compact without adjacent whitespace."""
    res = " ".join(tokens)
    if "{" in res:
        res = re.sub(r'\s*(\{[^}]*\})\s*', r'\1', res)
    return (res + " ") if trailing_space else res


def scale_shape_x(drawing: str, factor: float) -> str:
    """Scales X coordinates of an ASSdraw vector string by factor for anamorphic compensation."""
    if not drawing or abs(float(factor) - 1.0) < 1e-5:
        return drawing
    tags_prefix, raw_drawing = split_shape_and_tags(drawing)
    tokens = _tokenize_shape_with_tags(raw_drawing)
    out_tokens = []
    i = 0
    f_val = float(factor)
    while i < len(tokens):
        token = tokens[i]
        try:
            x_val = float(token)
            if i + 1 < len(tokens):
                try:
                    y_val = float(tokens[i + 1])
                    scaled_x = x_val * f_val
                    out_tokens.append(_format_num(scaled_x))
                    out_tokens.append(_format_num(y_val))
                    i += 2
                    continue
                except ValueError:
                    pass
            out_tokens.append(token)
            i += 1
        except ValueError:
            out_tokens.append(token)
            i += 1
    res = _join_shape_tokens(out_tokens, trailing_space=False)
    return f"{tags_prefix}{res}" if tags_prefix else res


import math


def get_shape_bbox_metrics(drawing: str):
    """
    Calculates or retrieves cached 2D axis-aligned bounding box and centroid metrics.

    Parses all numerical coordinate tokens in the ASSdraw drawing string and derives the
    extremum coordinates (min_x, min_y, max_x, max_y) and the geometric centre (cx, cy).
    Results are cached in `_SHAPE_BBOX_CACHE` using an LRU eviction policy (maximum 1024 entries).

    Parameters:
        drawing (str): ASSdraw command string containing coordinate tokens.

    Returns:
        tuple of float: (min_x, min_y, max_x, max_y, cx, cy)
            - min_x (float): Minimum horizontal bound.
            - min_y (float): Minimum vertical bound.
            - max_x (float): Maximum horizontal bound.
            - max_y (float): Maximum vertical bound.
            - cx (float): Horizontal centroid coordinate ((min_x + max_x) / 2.0).
            - cy (float): Vertical centroid coordinate ((min_y + max_y) / 2.0).
    """
    shp_key = str(drawing or "").strip()
    if not shp_key:
        return 0.0, 0.0, 0.0, 0.0, 0.0, 0.0

    if isinstance(drawing, PyxisShapeStr) and drawing._bbox is not None:
        b = drawing._bbox
        return b[0], b[1], b[2], b[3], b[4], b[5]

    if shp_key in _SHAPE_BBOX_CACHE:
        val = _SHAPE_BBOX_CACHE[shp_key]
        _SHAPE_BBOX_CACHE.move_to_end(shp_key)
        return val

    clean_key = re.sub(r'\{[^}]*\}', ' ', shp_key) if '{' in shp_key else shp_key
    tokens = clean_key.split()
    coords = []
    for token in tokens:
        try:
            coords.append(float(token))
        except ValueError:
            pass

    min_x, max_x = 0.0, 0.0
    min_y, max_y = 0.0, 0.0
    cx, cy = 0.0, 0.0

    if coords and len(coords) >= 2:
        xs = coords[0::2]
        ys = coords[1::2]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        cx = (min_x + max_x) / 2.0
        cy = (min_y + max_y) / 2.0

    res = (min_x, min_y, max_x, max_y, cx, cy)
    if isinstance(drawing, PyxisShapeStr):
        drawing._bbox = (min_x, min_y, max_x, max_y, cx, cy, max_x - min_x, max_y - min_y)
    if len(_SHAPE_BBOX_CACHE) >= _SHAPE_BBOX_MAX_CACHE:
        _SHAPE_BBOX_CACHE.popitem(last=False)
    _SHAPE_BBOX_CACHE[shp_key] = res
    return res


def resolve_shape_anchor(drawing, anchor="center", context=None):
    """
    Calculates canonical reference and base translation offsets for monolithic shapes.

    Determines translation vectors to align a monolithic ASSdraw shape with standard coordinate frames:
    - 'center': Centrally aligns bounding box around local (0, 0) [ref = (cx, cy), base = (0, 0)].
    - 'origin': Aligns top-left corner of ink bounding box to (0, 0) [ref = (min_x, min_y), base = (0, 0)].
    - 'absolute': Translates shape directly to video canvas coordinates [ref = (0, 0), base = (pos_x, pos_y)].
    - 'relative': Preserves native vertex coordinates without displacement [ref = (0, 0), base = (0, 0)].

    Parameters:
        drawing (str): Input ASSdraw vector command string.
        anchor (str): Canonical anchor mode identifier ('center', 'origin', 'absolute', 'relative').
        context (dict or None): Execution evaluation context providing active unit/line coordinates.

    Returns:
        tuple of float: (ref_x, ref_y, base_x, base_y, min_x, min_y, max_x, max_y, cx, cy)
            - ref_x, ref_y (float): Reference coordinate to subtract from drawing vertices.
            - base_x, base_y (float): Base coordinate to add to drawing vertices.
            - min_x, min_y, max_x, max_y (float): Bounding box limits.
            - cx, cy (float): Geometric centroid coordinates.
    """
    min_x, min_y, max_x, max_y, cx, cy = get_shape_bbox_metrics(drawing)

    pos_x, pos_y = resolve_unit_origin(context)

    anchor_str = str(anchor or "center").strip().lower()

    if anchor_str == "origin":
        ref_x, ref_y = min_x, min_y
        base_x, base_y = 0.0, 0.0
    elif anchor_str == "absolute":
        ref_x, ref_y = 0.0, 0.0
        base_x, base_y = pos_x, pos_y
    elif anchor_str == "relative":
        ref_x, ref_y = 0.0, 0.0
        base_x, base_y = 0.0, 0.0
    else:  # "center" fallback
        ref_x, ref_y = cx, cy
        base_x, base_y = 0.0, 0.0

    return ref_x, ref_y, base_x, base_y, min_x, min_y, max_x, max_y, cx, cy


def resolve_unit_origin(context=None, upstream_overridden=None, upstream_px=0.0, upstream_py=0.0):
    """Resolve the canonical parent screen-space origin ``(parent_x, parent_y)`` for shape and particle generators.

    Precedence:
        1. Explicit upstream position override (``upstream_overridden`` or ``context['pos_overridden']``).
        2. Output ``origin_align`` base coordinates (``context['_base_unit_x']``, ``context['_base_unit_y']``).
        3. Bound unit origin coordinates (``context['fx_pos_x']``, ``context['fx_pos_y']``).
        4. Unit / line geometric fallback (``center`` / ``x``, ``middle`` / ``y``, or ``0.0``).

    Args:
        context: Active DAG execution context dictionary.
        upstream_overridden: Optional boolean indicating whether an upstream node explicitly
            overrode ``pos_x`` / ``pos_y``; when ``None``, reads ``context.get('pos_overridden')``.
        upstream_px: Upstream X coordinate when ``upstream_overridden`` is ``True``.
        upstream_py: Upstream Y coordinate when ``upstream_overridden`` is ``True``.

    Returns:
        tuple[float, float]: Resolved ``(parent_x, parent_y)`` coordinates.
    """
    ctx = context if isinstance(context, dict) else {}
    if upstream_overridden is True:
        return float(upstream_px), float(upstream_py)
    if upstream_overridden is None and ctx.get("pos_overridden"):
        return float(ctx.get("pos_x", 0.0)), float(ctx.get("pos_y", 0.0))

    if "_base_unit_x" in ctx and "_base_unit_y" in ctx:
        return float(ctx["_base_unit_x"]), float(ctx["_base_unit_y"])
    if "fx_pos_x" in ctx and "fx_pos_y" in ctx:
        return float(ctx["fx_pos_x"]), float(ctx["fx_pos_y"])

    unit = ctx.get("active_unit") or ctx.get("char") or ctx.get("syl") or ctx.get("word")
    line = ctx.get("active_line") or ctx.get("line")
    if not line and unit is not None and hasattr(unit, "line"):
        line = getattr(unit, "line", None)

    px = float(getattr(unit, "center", getattr(unit, "x", getattr(line, "center", getattr(line, "x", 0.0))))) if (unit or line) else float(ctx.get("pos_x", ctx.get("x", 0.0)))
    py = float(getattr(unit, "middle", getattr(unit, "y", getattr(line, "middle", getattr(line, "y", 0.0))))) if (unit or line) else float(ctx.get("pos_y", ctx.get("y", 0.0)))
    return px, py


def resolve_piece_anchor(piece_code, piece_cx=0.0, piece_cy=0.0, parent_x=0.0, parent_y=0.0, anchor="pieces", context=None):
    """Calculates canonical Piece Anchor coordinates and shape transformations for segmented vector elements.

    This function governs the spatial projection and coordinate frame re-alignment of polygonal pieces
    generated by `Shape/Slicer`, `Shape/Array`, and `Shape/Union & Divide`. It translates the local centroid
    offset into absolute screen-space positioning while optionally recentring the vector path to origin (0, 0),
    ensuring seamless interoperability with ASS `\\pos(x, y)` positioning and `\\org(x, y)` rotation centres.

    Supported Canonical Anchor Modes:
        - 'pieces' (Default Canonical):
          Recentres the piece drawing to local (0, 0) by applying offset (-cx, -cy).
          Sets pos = (parent_x + cx, parent_y + cy), org = (pos_x, pos_y), has_org = True, pos_overridden = True.
          Each piece rotates and scales independently around its own geometric centroid.
        - 'relative':
          Keeps relative offsets to parent centre intact (drawing geometry remains unmodified).
          Sets pos = (parent_x, parent_y), org = (parent_x, parent_y), has_org = True, pos_overridden = False.
          Preserves global layout; rotation occurs around the parent unit centre.
        - 'parent_org':
          Recentres the piece drawing to local (0, 0) by applying offset (-cx, -cy).
          Sets pos = (parent_x + cx, parent_y + cy), org = (parent_x, parent_y), has_org = True, pos_overridden = True.
          The piece is positioned at its centroid but rotates around the common parent origin.
        - 'pos':
          Recentres the piece drawing to local (0, 0) by applying offset (-cx, -cy).
          Sets pos = (parent_x + cx, parent_y + cy), org = None (0, 0), has_org = False, pos_overridden = True.
          Omits the `\\org` tag, allowing default ASS origin inheritance.
        - 'absolute':
          Bakes absolute screen coordinates directly into the vector path via offset (+parent_x, +parent_y).
          Sets pos = (parent_x, parent_y), org = None (0, 0), has_org = False, pos_overridden = False.
          Drawings are rendered in absolute video canvas coordinates without requiring local translation.

    Args:
        piece_code (str): Raw ASSdraw command string of the individual polygonal segment.
        piece_cx (float): Horizontal centroid displacement relative to parent drawing bounding box centre.
        piece_cy (float): Vertical centroid displacement relative to parent drawing bounding box centre.
        parent_x (float): Base screen-space horizontal anchor of the parent unit or line.
        parent_y (float): Base screen-space vertical anchor of the parent unit or line.
        anchor (str): Canonical anchor mode identifier ('pieces', 'relative', 'parent_org', 'pos', 'absolute').
        context (dict | None): Active DAG evaluation context. If supplied, mutates spatial context keys in-place
            (`pos_x`, `pos_y`, `pos_overridden`, `has_org`, `x`, `y`, `org_x`, `org_y`, `fx_pos_x`, `fx_pos_y`).

    Returns:
        dict: Spatial transformation payload containing:
            - 'formatted_code' (str): Translated and transformed ASSdraw command string.
            - 'pos_x' (float): Target horizontal screen coordinate for `\\pos`.
            - 'pos_y' (float): Target vertical screen coordinate for `\\pos`.
            - 'org_x' (float): Target horizontal origin coordinate for `\\org`.
            - 'org_y' (float): Target vertical origin coordinate for `\\org`.
            - 'has_org' (bool): Whether an explicit `\\org` override must be injected.
            - 'pos_overridden' (bool): Whether local coordinates supersede unit defaults.
    """
    from domain.clipper_engine import ClipperEngine

    anchor_str = str(anchor or "pieces").strip().lower()
    raw_code = str(piece_code or "")
    cx = float(piece_cx or 0.0)
    cy = float(piece_cy or 0.0)
    px = float(parent_x or 0.0)
    py = float(parent_y or 0.0)
    abs_x = px + cx
    abs_y = py + cy

    if anchor_str == "absolute":
        formatted_code = ClipperEngine.transform_shape(raw_code, mode="Offset", offset_x=px, offset_y=py) if raw_code else ""
        pos_x = px
        pos_y = py
        org_x = 0.0
        org_y = 0.0
        has_org = False
        pos_overridden = False
    elif anchor_str == "relative":
        formatted_code = raw_code
        pos_x = px
        pos_y = py
        org_x = px
        org_y = py
        has_org = True
        pos_overridden = False
    elif anchor_str == "relative2":
        formatted_code = raw_code
        pos_x = px
        pos_y = py
        org_x = 0.0
        org_y = 0.0
        has_org = False
        pos_overridden = False
    elif anchor_str == "parent_org":
        formatted_code = ClipperEngine.transform_shape(raw_code, mode="Offset", offset_x=-cx, offset_y=-cy) if raw_code else ""
        pos_x = abs_x
        pos_y = abs_y
        org_x = px
        org_y = py
        has_org = True
        pos_overridden = True
    elif anchor_str == "pos":
        formatted_code = ClipperEngine.transform_shape(raw_code, mode="Offset", offset_x=-cx, offset_y=-cy) if raw_code else ""
        pos_x = abs_x
        pos_y = abs_y
        org_x = 0.0
        org_y = 0.0
        has_org = False
        pos_overridden = True
    else:  # "pieces" (default canonical)
        formatted_code = ClipperEngine.transform_shape(raw_code, mode="Offset", offset_x=-cx, offset_y=-cy) if raw_code else ""
        pos_x = abs_x
        pos_y = abs_y
        org_x = abs_x
        org_y = abs_y
        has_org = True
        pos_overridden = True

    if isinstance(context, dict):
        context['pos_x'] = pos_x
        context['pos_y'] = pos_y
        context['pos_overridden'] = pos_overridden
        context['has_org'] = has_org
        if pos_overridden:
            context['x'] = pos_x
            context['y'] = pos_y
            context['val_x'] = pos_x
            context['val_y'] = pos_y
            context['fx_pos_x'] = pos_x
            context['fx_pos_y'] = pos_y
        if has_org:
            if not context.get('org_overridden'):
                context['org_x'] = org_x
                context['org_y'] = org_y
                context['fx_org_x'] = org_x
                context['fx_org_y'] = org_y
            else:
                if 'defvars_org_x' in context:
                    context['org_x'] = context['defvars_org_x']
                    context['fx_org_x'] = context['defvars_org_x']
                if 'defvars_org_y' in context:
                    context['org_y'] = context['defvars_org_y']
                    context['fx_org_y'] = context['defvars_org_y']

    return {
        'formatted_code': formatted_code,
        'pos_x': pos_x,
        'pos_y': pos_y,
        'org_x': org_x,
        'org_y': org_y,
        'has_org': has_org,
        'pos_overridden': pos_overridden
    }


_SHAPE_MANIPULATOR_CACHE = OrderedDict()
_MAX_SHAPE_MANIPULATOR_CACHE = 512


def shape_manipulator(context, drawing="", scale_x=1.0, scale_y=1.0, rot=0.0, offset_x=0.0, offset_y=0.0, offset_border=0.0, mode="center", op_mode="scale", density=2.0, angle_x=0.0, angle_y=0.0, angle_z=0.0, axis=None, t=1.0, skew_x=0.0, skew_y=0.0, **kwargs):
    """Executes high-level vector manipulation operations across 8 specialised transformation modes.

    Acts as the primary geometric transformation dispatcher for `Shape/Manipulator`, routing
    the input drawing to specialised matrix routines, Clipper2 offset dilation, De Casteljau spline
    subdivision, 3D Euler rotation with perspective projection, or specular reflection.

    Transformation Modes (`op_mode`):
        - 'scale': Anamorphic or isotropic 2D scaling around the specified anchor.
        - 'borders': Polygonal inflation/erosion via Clipper2 geometric offset (`offset_border`).
        - 'deform': Coupled anisotropic scaling with Cartesian coordinate translation.
        - 'position': Planar 2D translation (`offset_x`, `offset_y`).
        - 'redraw': Adaptive chordal subdivision (factor > 0) or polyline simplification (factor < 0).
        - '3d_rotate': 3D Euler angular rotations (angles X, Y, Z) with perspective division.
        - 'reflect': Specular axis mirroring across designated pivot axes ('x', 'y', 'xy').
        - 'matrix': Master composite transformation pipeline chaining offset, redraw, scale,
          shear/skew, 3D rotation, reflection, and translation.

    Canonical Anchor Modes (`mode`):
        - 'center': Recentres shape around local (0, 0) [ref = (cx, cy), base = (0, 0)].
        - 'origin': Aligns top-left bounding box corner to local (0, 0) [ref = (min_x, min_y), base = (0, 0)].
        - 'absolute': Translates shape directly to screen/canvas coordinates [ref = (cx, cy), base = (pos_x, pos_y)].

    Args:
        context (dict | None): Active DAG evaluation context containing active unit and line metrics.
        drawing (str): Input ASSdraw command string or canonical preset shape identifier.
        scale_x (float): Horizontal scale factor (100.0 or 1.0 depending on input mode).
        scale_y (float): Vertical scale factor (100.0 or 1.0 depending on input mode).
        rot (float): 2D planar rotation angle in degrees.
        offset_x (float): Horizontal translation offset in pixels.
        offset_y (float): Vertical translation offset in pixels.
        offset_border (float): Clipper geometric offset delta in pixels (inflation/erosion).
        mode (str): Spatial anchor reference mode ('center', 'origin', 'absolute').
        op_mode (str): Transformation operation identifier ('scale', 'borders', 'deform', etc.).
        density (float): Spline subdivision density factor for redraw operations.
        angle_x (float): 3D Euler pitch angle in degrees (frx rotation equivalent).
        angle_y (float): 3D Euler yaw angle in degrees (fry rotation equivalent).
        angle_z (float): 3D Euler roll angle in degrees (frz rotation equivalent).
        axis (str | None): Reflection axis mode ('none', 'x', 'y', 'xy').
        t (float): Parametric interpolation factor [0.0, 1.0] for progressive blending.
        skew_x (float): Horizontal shear/skew coefficient.
        skew_y (float): Vertical shear/skew coefficient.
        **kwargs: Fallback property aliases for backwards-compatible parameter extraction.

    Returns:
        str: Transformed ASSdraw vector command string.
    """
    raw_shp = resolve_shape_value(drawing if drawing else kwargs.get("shape", ""), context)
    if not raw_shp:
        return ""

    tags_prefix, raw_shp = split_shape_and_tags(raw_shp)
    if not raw_shp:
        return tags_prefix.strip()

    from domain.node_engine import _eval_num_expr
    try:
        t_val = float(_eval_num_expr(t if t is not None else kwargs.get("t", 1.0), context, 1.0))
    except Exception:
        t_val = 1.0

    op = str(op_mode or kwargs.get("operation", kwargs.get("mode", "Scale"))).strip().lower()

    # Fast-path LRU cache when all parameters are already concrete scalars (respects progressive t)
    _manip_cache_key = None
    if (
        not kwargs
        and isinstance(scale_x, (int, float))
        and isinstance(scale_y, (int, float))
        and isinstance(rot, (int, float))
        and isinstance(offset_x, (int, float))
        and isinstance(offset_y, (int, float))
        and isinstance(offset_border, (int, float))
        and isinstance(density, (int, float))
        and isinstance(angle_x, (int, float))
        and isinstance(angle_y, (int, float))
        and isinstance(angle_z, (int, float))
        and isinstance(skew_x, (int, float))
        and isinstance(skew_y, (int, float))
    ):
        mode_norm = str(mode or "center").strip().lower()
        pos_key = None
        if mode_norm == "absolute" and isinstance(context, dict):
            px_c, py_c = resolve_unit_origin(context)
            pos_key = (round(px_c, 3), round(py_c, 3))
        from domain.source_metadata import get_video_x_correct_factor
        v_factor_key = round(get_video_x_correct_factor(context), 6)
        _manip_cache_key = (
            raw_shp, op, mode_norm, round(t_val, 6),
            round(float(scale_x), 6), round(float(scale_y), 6), round(float(rot), 6),
            round(float(offset_x), 6), round(float(offset_y), 6), round(float(offset_border), 6),
            round(float(density), 6), round(float(angle_x), 6), round(float(angle_y), 6),
            round(float(angle_z), 6), str(axis), round(float(skew_x), 6), round(float(skew_y), 6),
            pos_key, v_factor_key,
        )
        cached_res = _SHAPE_MANIPULATOR_CACHE.get(_manip_cache_key)
        if cached_res is not None:
            _SHAPE_MANIPULATOR_CACHE.move_to_end(_manip_cache_key)
            return (tags_prefix + cached_res) if cached_res else tags_prefix.strip()

    def _store_manip_cache(res_str):
        if _manip_cache_key is not None:
            if len(_SHAPE_MANIPULATOR_CACHE) >= _MAX_SHAPE_MANIPULATOR_CACHE:
                _SHAPE_MANIPULATOR_CACHE.popitem(last=False)
            _SHAPE_MANIPULATOR_CACHE[_manip_cache_key] = res_str
        return (tags_prefix + res_str) if res_str else tags_prefix.strip()

    if "matrix" in op or "matriz" in op:
        sx = scale_x if (scale_x is not None and str(scale_x).strip() != "") else kwargs.get("sx", kwargs.get("scale_x", 100.0))
        sy = scale_y if (scale_y is not None and str(scale_y).strip() != "") else kwargs.get("sy", kwargs.get("scale_y", 100.0))
        skx = skew_x if (skew_x is not None and str(skew_x).strip() != "") else kwargs.get("skx", kwargs.get("skew_x", 0.0))
        sky = skew_y if (skew_y is not None and str(skew_y).strip() != "") else kwargs.get("sky", kwargs.get("skew_y", 0.0))
        ax = angle_x if (angle_x is not None and str(angle_x).strip() != "") else kwargs.get("ang_x", kwargs.get("rotate_x", 0.0))
        ay = angle_y if (angle_y is not None and str(angle_y).strip() != "") else kwargs.get("ang_y", kwargs.get("rotate_y", 0.0))
        az = angle_z if (angle_z is not None and str(angle_z).strip() != "") else kwargs.get("ang_z", kwargs.get("rotate_z", kwargs.get("rot", kwargs.get("angle", rot))))
        ox = offset_x if (offset_x is not None and str(offset_x).strip() != "") else kwargs.get("off_x", 0.0)
        oy = offset_y if (offset_y is not None and str(offset_y).strip() != "") else kwargs.get("off_y", 0.0)
        ob = offset_border if (offset_border is not None and str(offset_border).strip() != "") else kwargs.get("off_border", kwargs.get("offset_border", kwargs.get("delta", 0.0)))
        ax_val = axis if axis is not None else kwargs.get("axis", "none")
        dens = kwargs.get("density", density if density not in (None, "", 2.0, "2.0", "2") else 0.0)
        res = _shape_matrix_transform(raw_shp, scale_x=sx, scale_y=sy, skew_x=skx, skew_y=sky,
                                      angle_x=ax, angle_y=ay, angle_z=az, offset_x=ox, offset_y=oy,
                                      offset_border=ob, axis=ax_val, density=dens, anchor=mode, t=t_val, context=context)
        return _store_manip_cache(res)
    elif "redibuj" in op or "redraw" in op:
        d = density if (density is not None and str(density).strip() != "") else kwargs.get("factor", 2.0)
        res = _shape_redraw_bezier(raw_shp, factor=d, anchor=mode, t=t_val, context=context)
        return _store_manip_cache(res)
    elif "giro" in op or "3d" in op or "rot" in op or "rotate" in op:
        ax = angle_x if (angle_x is not None and str(angle_x).strip() != "") else kwargs.get("ang_x", 0.0)
        ay = angle_y if (angle_y is not None and str(angle_y).strip() != "") else kwargs.get("ang_y", 0.0)
        az = angle_z if (angle_z is not None and str(angle_z).strip() != "") else kwargs.get("ang_z", kwargs.get("rot", kwargs.get("angle", rot)))
        res = _shape_rotate_3d(raw_shp, angle_x=ax, angle_y=ay, angle_z=az, anchor=mode, t=t_val, context=context)
        return _store_manip_cache(res)
    elif "refle" in op or "reflect" in op or "espejo" in op:
        ax_val = axis if axis is not None else kwargs.get("axis", "y")
        ox = offset_x if (offset_x is not None and str(offset_x).strip() != "") else kwargs.get("off_x", 0.0)
        oy = offset_y if (offset_y is not None and str(offset_y).strip() != "") else kwargs.get("off_y", 0.0)
        res = _shape_reflect(raw_shp, axis=ax_val, offset_x=ox, offset_y=oy, anchor=mode, t=t_val, context=context)
        return _store_manip_cache(res)

    delta = _eval_num_expr(offset_border, context, 0.0) if (offset_border is not None and offset_border != "") else 0.0
    delta = delta * t_val
    if abs(delta) > 0.0001:
        from domain.clipper_engine import ClipperEngine
        off_shp = ClipperEngine.offset_shape(raw_shp, delta)
        raw_shp = off_shp.strip() if off_shp else ""
        if not raw_shp:
            return tags_prefix.strip() if tags_prefix else ""

    raw_sx = _eval_num_expr(scale_x, context, 1.0) if scale_x != "" else 1.0
    raw_sy = _eval_num_expr(scale_y, context, 1.0) if scale_y != "" else 1.0
    rot_in = rot if (rot is not None and str(rot).strip() != "" and rot != 0.0) else (angle_z if (angle_z is not None and str(angle_z).strip() != "" and angle_z != 0.0) else kwargs.get("angle", kwargs.get("rot", 0.0)))
    raw_angle = _eval_num_expr(rot_in, context, 0.0) if rot_in != "" else 0.0
    raw_tx = _eval_num_expr(offset_x, context, 0.0) if offset_x != "" else 0.0
    raw_ty = _eval_num_expr(offset_y, context, 0.0) if offset_y != "" else 0.0

    sx = 1.0 + (raw_sx - 1.0) * t_val
    sy = 1.0 + (raw_sy - 1.0) * t_val
    angle = raw_angle * t_val
    tx = raw_tx * t_val
    ty = raw_ty * t_val

    rad = math.radians(angle)
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)

    tokens = _tokenize_shape_with_tags(raw_shp)
    ref_x, ref_y, base_x, base_y, _, _, _, _, _, _ = resolve_shape_anchor(raw_shp, anchor=mode, context=context)

    v_factor = 1.0
    if isinstance(context, dict):
        try:
            from domain.source_metadata import get_video_x_correct_factor
            v_factor = get_video_x_correct_factor(context)
        except Exception:
            v_factor = 1.0
    is_anamorphic = abs(v_factor - 1.0) > 1e-5 and v_factor > 0

    out_tokens = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        try:
            x_val = float(token)
            if i + 1 < len(tokens):
                try:
                    y_val = float(tokens[i + 1])
                    rel_x = ((x_val - ref_x) / v_factor if is_anamorphic else (x_val - ref_x)) * sx
                    rel_y = (y_val - ref_y) * sy

                    if angle != 0.0:
                        rot_x = rel_x * cos_a - rel_y * sin_a
                        rot_y = rel_x * sin_a + rel_y * cos_a
                    else:
                        rot_x = rel_x
                        rot_y = rel_y

                    final_x = base_x + (rot_x * v_factor if is_anamorphic else rot_x) + tx
                    final_y = base_y + rot_y + ty

                    fmt_x = int(final_x) if final_x.is_integer() else round(final_x, 2)
                    fmt_y = int(final_y) if final_y.is_integer() else round(final_y, 2)

                    out_tokens.append(str(fmt_x))
                    out_tokens.append(str(fmt_y))
                    i += 2
                    continue
                except ValueError:
                    pass
            out_tokens.append(token)
            i += 1
        except ValueError:
            out_tokens.append(token)
            i += 1

    res = _join_shape_tokens(out_tokens, trailing_space=True)
    return _store_manip_cache(res)


def _shape_matrix_transform(drawing, scale_x=100.0, scale_y=100.0, skew_x=0.0, skew_y=0.0,
                           angle_x=0.0, angle_y=0.0, angle_z=0.0, offset_x=0.0, offset_y=0.0,
                           offset_border=0.0, axis="none", density=0.0, anchor="center", t=1.0, context=None):
    """Executes the master composite spatial matrix pipeline for ASSdraw vector paths.

    Chains seven distinct geometric operations in a strictly ordered mathematical pipeline:
        1. Clipper Geometric Offset: Dilates or erodes polygon contours by `offset_border * t` via Clipper2.
        2. Redraw / Subdivision: Densifies (factor > 0) or simplifies (factor < 0) splines via `_shape_redraw_bezier`.
        3. Anamorphic Scale & Shear: Applies linear transform [x0, y0] = [rx*sx + ry*sk_x, rx*sk_y + ry*sy].
        4. 3D Euler Rotation: Computes sequential Tait-Bryan rotations around Z, X, and Y axes.
        5. Perspective Projection: Maps 3D coordinates to 2D via fov = dist / (dist + z) with dist = 1000.0 px.
        6. Specular Reflection: Inverts coordinates along designated axes ('none', 'x', 'y', 'xy') with t-blending.
        7. Anchor & Translation: Translates resulting geometry to base anchor coordinates plus (offset_x, offset_y).

    Args:
        drawing (str): Raw ASSdraw command string or canonical preset identifier.
        scale_x (float | str): Horizontal scale percentage or factor.
        scale_y (float | str): Vertical scale percentage or factor.
        skew_x (float | str): Horizontal shear/skew gradient.
        skew_y (float | str): Vertical shear/skew gradient.
        angle_x (float | str): Rotation around X axis (pitch) in degrees.
        angle_y (float | str): Rotation around Y axis (yaw) in degrees.
        angle_z (float | str): Rotation around Z axis (roll) in degrees.
        offset_x (float | str): Linear horizontal translation offset in pixels.
        offset_y (float | str): Linear vertical translation offset in pixels.
        offset_border (float | str): Dilation delta in pixels for Clipper polygon offsetting.
        axis (str): Specular reflection axis ('none', 'x', 'y', 'xy').
        density (float | str): Spline resampling density factor.
        anchor (str): Spatial anchor reference mode ('center', 'origin', 'absolute').
        t (float): Parametric interpolation progression factor in [0.0, 1.0].
        context (dict | None): Active DAG evaluation context.

    Returns:
        str: Fully transformed ASSdraw command string.
    """
    raw_shp = resolve_shape_value(drawing, context)
    if not raw_shp:
        return ""

    from domain.node_engine import _eval_num_expr
    try:
        t_val = float(_eval_num_expr(t if t is not None else 1.0, context, 1.0))
    except Exception:
        t_val = 1.0

    try:
        off_border_val = float(_eval_num_expr(offset_border, context, 0.0)) if (offset_border is not None and str(offset_border).strip() != "") else 0.0
    except Exception:
        off_border_val = 0.0

    delta = off_border_val * t_val
    if abs(delta) > 0.0001:
        from domain.clipper_engine import ClipperEngine
        off_shp = ClipperEngine.offset_shape(raw_shp, delta)
        raw_shp = off_shp.strip() if off_shp else ""
        if not raw_shp:
            return ""

    try:
        dens_val = float(_eval_num_expr(density, context, 0.0)) if density not in (None, "") else 0.0
    except Exception:
        dens_val = 0.0

    if abs(dens_val) > 1e-4 and t_val > 1e-4:
        raw_shp = _shape_redraw_bezier(raw_shp, factor=dens_val, anchor=anchor, t=t_val, context=context)
        if not raw_shp:
            return ""

    raw_sx = float(_eval_num_expr(scale_x, context, 100.0)) if scale_x not in (None, "") else 100.0
    raw_sy = float(_eval_num_expr(scale_y, context, 100.0)) if scale_y not in (None, "") else 100.0
    raw_skx = float(_eval_num_expr(skew_x, context, 0.0)) if skew_x not in (None, "") else 0.0
    raw_sky = float(_eval_num_expr(skew_y, context, 0.0)) if skew_y not in (None, "") else 0.0
    raw_ax = float(_eval_num_expr(angle_x, context, 0.0)) if angle_x not in (None, "") else 0.0
    raw_ay = float(_eval_num_expr(angle_y, context, 0.0)) if angle_y not in (None, "") else 0.0
    raw_az = float(_eval_num_expr(angle_z, context, 0.0)) if angle_z not in (None, "") else 0.0
    raw_tx = float(_eval_num_expr(offset_x, context, 0.0)) if offset_x not in (None, "") else 0.0
    raw_ty = float(_eval_num_expr(offset_y, context, 0.0)) if offset_y not in (None, "") else 0.0

    sx_factor = raw_sx / 100.0 if abs(raw_sx) > 5.0 and raw_sx != 1.0 else raw_sx
    sy_factor = raw_sy / 100.0 if abs(raw_sy) > 5.0 and raw_sy != 1.0 else raw_sy

    sx = 1.0 + (sx_factor - 1.0) * t_val
    sy = 1.0 + (sy_factor - 1.0) * t_val
    sk_x = raw_skx * t_val
    sk_y = raw_sky * t_val
    ax_deg = raw_ax * t_val
    ay_deg = raw_ay * t_val
    az_deg = raw_az * t_val
    tx = raw_tx * t_val
    ty = raw_ty * t_val

    axis_str = str(axis or "none").strip().lower()
    if "none" in axis_str or axis_str == "" or axis_str == "0":
        axis_mode = "none"
    elif "x" in axis_str and "y" not in axis_str:
        axis_mode = "x"
    elif "y" in axis_str and "x" not in axis_str:
        axis_mode = "y"
    else:
        axis_mode = "xy"

    rad_x = math.radians(ax_deg)
    rad_y = math.radians(ay_deg)
    rad_z = math.radians(az_deg)
    cos_x, sin_x = math.cos(rad_x), math.sin(rad_x)
    cos_y, sin_y = math.cos(rad_y), math.sin(rad_y)
    cos_z, sin_z = math.cos(rad_z), math.sin(rad_z)

    ref_x, ref_y, base_x, base_y, _, _, _, _, _, _ = resolve_shape_anchor(raw_shp, anchor=anchor, context=context)

    v_factor = 1.0
    if isinstance(context, dict):
        try:
            from domain.source_metadata import get_video_x_correct_factor
            v_factor = get_video_x_correct_factor(context)
        except Exception:
            v_factor = 1.0
    is_anamorphic = abs(v_factor - 1.0) > 1e-5 and v_factor > 0

    tokens = _tokenize_shape_with_tags(raw_shp)
    out_tokens = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        try:
            x_val = float(token)
            if i + 1 < len(tokens):
                try:
                    y_val = float(tokens[i + 1])
                    rx = (x_val - ref_x) / v_factor if is_anamorphic else (x_val - ref_x)
                    ry = y_val - ref_y

                    # 1. Scale & Skew
                    x0 = rx * sx + ry * sk_x
                    y0 = rx * sk_y + ry * sy

                    # 2. 3D Euler Rotation
                    if az_deg != 0.0:
                        x_z = x0 * cos_z - y0 * sin_z
                        y_z = x0 * sin_z + y0 * cos_z
                    else:
                        x_z = x0
                        y_z = y0

                    if ax_deg != 0.0:
                        y_x = y_z * cos_x
                        z_x = y_z * sin_x
                        x_x = x_z
                    else:
                        x_x = x_z
                        y_x = y_z
                        z_x = 0.0

                    if ay_deg != 0.0:
                        x_y = x_x * cos_y + z_x * sin_y
                        z_y = -x_x * sin_y + z_x * cos_y
                        y_y = y_x
                    else:
                        x_y = x_x
                        y_y = y_x
                        z_y = z_x

                    # 3. Perspective Projection
                    if z_y != 0.0:
                        dist = 1000.0
                        denom = dist + z_y
                        fov = dist / denom if denom > 1.0 else 1.0
                    else:
                        fov = 1.0

                    x_rot = x_y * fov
                    y_rot = y_y * fov

                    # 4. Specular Reflection
                    if axis_mode == "x":
                        x_refl = -x_rot
                        x_blend = x_rot + t_val * (x_refl - x_rot)
                        y_blend = y_rot
                    elif axis_mode == "y":
                        y_refl = -y_rot
                        x_blend = x_rot
                        y_blend = y_rot + t_val * (y_refl - y_rot)
                    elif axis_mode == "xy":
                        x_refl = -x_rot
                        y_refl = -y_rot
                        x_blend = x_rot + t_val * (x_refl - x_rot)
                        y_blend = y_rot + t_val * (y_refl - y_rot)
                    else:  # "none" (default for Matrix mode: leaves shape original/unmirrored)
                        x_blend = x_rot
                        y_blend = y_rot

                    # 5. Base anchor + offset
                    final_x = base_x + (x_blend * v_factor if is_anamorphic else x_blend) + tx
                    final_y = base_y + y_blend + ty

                    out_tokens.append(_format_num(final_x))
                    out_tokens.append(_format_num(final_y))
                    i += 2
                    continue
                except ValueError:
                    pass
            out_tokens.append(token)
            i += 1
        except ValueError:
            out_tokens.append(token)
            i += 1

    return _join_shape_tokens(out_tokens, trailing_space=True)


def _shape_redraw_bezier(drawing, factor=2.0, anchor="center", t=1.0, context=None):
    """
    Subdivides or simplifies an ASS vector drawing along Bézier curves and lines.

    Modes of operation based on the sign of factor:
    - factor > 0: Densifies and refines geometry by subdividing cubic Bézier curves
      via De Casteljau's algorithm and line segments into smaller sub-segments,
      preserving C1 parametric continuity and curvature fidelity.
    - factor < 0: Low-poly simplification by flattening cubic curves into discrete
      faceted polylines with fewer vertices according to the step threshold.

    An internal Least-Recently-Used (LRU) cache (_SHAPE_REDRAW_CACHE) memoises up to
    512 transformed drawings indexed by the shape string, factor, and interpolation value.

    Args:
        drawing (str | Any): ASS vector drawing string, variable reference, or node output.
        factor (float | str): Step distance threshold for subdivision or polygonisation.
            Evaluated via mathematical AST parser when passed as an expression.
        anchor (str): Reference anchor mode ('center' or 'origin').
        t (float | str): Interpolation factor in [0.0, 1.0]. Scales subdivision density.
        context (dict, optional): Node evaluation context containing active line, syllable,
            and global timeline variables.

    Returns:
        str: Re-sampled ASS vector drawing string with modified segment commands.
    """
    raw_shp = resolve_shape_value(drawing, context)
    if not raw_shp:
        return ""
    from domain.node_engine import _eval_num_expr
    try:
        f_val = float(_eval_num_expr(factor, context, 2.0))
    except Exception:
        f_val = 2.0

    try:
        t_val = float(_eval_num_expr(t, context, 1.0))
    except Exception:
        t_val = 1.0

    if abs(f_val) < 1e-6 or t_val <= 0.0001:
        return raw_shp

    redraw_key = (raw_shp.strip(), round(f_val, 4), round(t_val, 4))
    if redraw_key in _SHAPE_REDRAW_CACHE:
        val = _SHAPE_REDRAW_CACHE[redraw_key]
        _SHAPE_REDRAW_CACHE.move_to_end(redraw_key)
        return val

    contours = parse_assdraw_segments(raw_shp)
    if not contours:
        return raw_shp

    out_tokens = []

    for c in contours:
        start_pt = c.get('start', (0.0, 0.0))
        out_tokens.append(f"m {_format_num(start_pt[0])} {_format_num(start_pt[1])}")

        for seg in c.get('segments', []):
            stype = seg.get('type', 'l')
            if stype == 'l':
                p0 = seg['p0']
                p1 = seg['p1']
                length = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                if f_val > 0:
                    step = max(0.5, f_val / max(0.001, t_val))
                    n_parts = max(1, int(round(length / step))) if length > step else 1
                    if n_parts <= 1:
                        out_tokens.append(f"l {_format_num(p1[0])} {_format_num(p1[1])}")
                    else:
                        for k in range(1, n_parts + 1):
                            u = k / float(n_parts)
                            xk = p0[0] + u * (p1[0] - p0[0])
                            yk = p0[1] + u * (p1[1] - p0[1])
                            out_tokens.append(f"l {_format_num(xk)} {_format_num(yk)}")
                else:
                    out_tokens.append(f"l {_format_num(p1[0])} {_format_num(p1[1])}")

            elif stype in ('b', 'c'):
                p0, p1, p2, p3 = seg['p0'], seg['p1'], seg['p2'], seg['p3']
                sub_pts = []
                for s_idx in range(17):
                    u = s_idx / 16.0
                    us = 1.0 - u
                    bx = us**3 * p0[0] + 3 * us**2 * u * p1[0] + 3 * us * u**2 * p2[0] + u**3 * p3[0]
                    by = us**3 * p0[1] + 3 * us**2 * u * p1[1] + 3 * us * u**2 * p2[1] + u**3 * p3[1]
                    sub_pts.append((bx, by))

                b_len = sum(math.hypot(sub_pts[k+1][0] - sub_pts[k][0], sub_pts[k+1][1] - sub_pts[k][1]) for k in range(16))

                if f_val > 0:
                    step = max(0.5, f_val / max(0.001, t_val))
                    n_sub = max(1, int(round(b_len / step))) if b_len > step else 1
                    if n_sub <= 1:
                        out_tokens.append(f"b {_format_num(p1[0])} {_format_num(p1[1])} {_format_num(p2[0])} {_format_num(p2[1])} {_format_num(p3[0])} {_format_num(p3[1])}")
                    else:
                        cur_curve = seg
                        for k in range(1, n_sub):
                            frac = 1.0 / float(n_sub - k + 1)
                            left_s, right_s, _, _ = de_casteljau_split(cur_curve, frac)
                            lp1, lp2, lp3 = left_s['p1'], left_s['p2'], left_s['p3']
                            out_tokens.append(f"b {_format_num(lp1[0])} {_format_num(lp1[1])} {_format_num(lp2[0])} {_format_num(lp2[1])} {_format_num(lp3[0])} {_format_num(lp3[1])}")
                            cur_curve = right_s
                        rp1, rp2, rp3 = cur_curve['p1'], cur_curve['p2'], cur_curve['p3']
                        out_tokens.append(f"b {_format_num(rp1[0])} {_format_num(rp1[1])} {_format_num(rp2[0])} {_format_num(rp2[1])} {_format_num(rp3[0])} {_format_num(rp3[1])}")
                else:
                    step = max(1.0, abs(f_val))
                    n_poly = max(1, int(round(b_len / step)))
                    for k in range(1, n_poly + 1):
                        u = k / float(n_poly)
                        us = 1.0 - u
                        bx = us**3 * p0[0] + 3 * us**2 * u * p1[0] + 3 * us * u**2 * p2[0] + u**3 * p3[0]
                        by = us**3 * p0[1] + 3 * us**2 * u * p1[1] + 3 * us * u**2 * p2[1] + u**3 * p3[1]
                        out_tokens.append(f"l {_format_num(bx)} {_format_num(by)}")

    res_str = " ".join(out_tokens) + " "
    if len(_SHAPE_REDRAW_CACHE) >= _SHAPE_REDRAW_MAX_CACHE:
        _SHAPE_REDRAW_CACHE.popitem(last=False)
    _SHAPE_REDRAW_CACHE[redraw_key] = res_str
    return res_str


def _shape_rotate_3d(drawing, angle_x=0.0, angle_y=0.0, angle_z=0.0, anchor="center", t=1.0, context=None):
    """
    Applies 3D spatial rotation to an ASS vector drawing using Euler angles and perspective projection.

    Rotations match the intrinsic Tait-Bryan Z-X-Y order utilised by VSFilter ASS tags
    (\\frz, \\frx, \\fry). The coordinates are rotated around an anchor pivot point in 3D
    space, and projected onto the 2D plane via a pinhole perspective camera model:
        fov = dist / (dist + z)   where dist = 1000.0 px

    Mathematical formulation:
        1. Translation to local pivot:
           rx = x - ref_x,  ry = y - ref_y,  rz = 0
        2. Yaw (frz around Z axis):
           x0 = rx * cos(az) - ry * sin(az)
           y0 = rx * sin(az) + ry * cos(az)
        3. Pitch (frx around X axis):
           x1 = x0
           y1 = y0 * cos(ax)
           z1 = y0 * sin(ax)
        4. Roll (fry around Y axis):
           x2 = x1 * cos(ay) + z1 * sin(ay)
           y2 = y1
           z2 = -x1 * sin(ay) + z1 * cos(ay)
        5. Pinhole perspective projection:
           fov = 1000.0 / (1000.0 + z2) if (1000.0 + z2) > 1.0 else 1.0
           final_x = ref_x + x2 * fov
           final_y = ref_y + y2 * fov

    Args:
        drawing (str | Any): ASS vector drawing string, variable reference, or node output.
        angle_x (float | str): Rotation angle around X axis (pitch / frx) in degrees.
        angle_y (float | str): Rotation angle around Y axis (roll / fry) in degrees.
        angle_z (float | str): Rotation angle around Z axis (yaw / frz) in degrees.
        anchor (str): Spatial anchor reference ('center' or 'origin').
        t (float | str): Interpolation factor in [0.0, 1.0]. Scales angular velocity.
        context (dict, optional): Node evaluation context containing active line, syllable,
            and global timeline variables.

    Returns:
        str: 3D perspective-transformed ASS vector drawing string.
    """
    raw_shp = resolve_shape_value(drawing, context)
    if not raw_shp:
        return ""

    from domain.node_engine import _eval_num_expr
    try:
        t_val = float(_eval_num_expr(t, context, 1.0))
    except Exception:
        t_val = 1.0

    ax_deg = float(_eval_num_expr(angle_x, context, 0.0)) * t_val
    ay_deg = float(_eval_num_expr(angle_y, context, 0.0)) * t_val
    az_deg = float(_eval_num_expr(angle_z, context, 0.0)) * t_val
    if ax_deg == 0.0 and ay_deg == 0.0 and az_deg == 0.0:
        return raw_shp

    tokens = _tokenize_shape_with_tags(raw_shp)
    coords = []
    for token in tokens:
        if token.startswith("{"):
            continue
        try:
            coords.append(float(token))
        except ValueError:
            pass

    min_x, max_x = 0.0, 0.0
    min_y, max_y = 0.0, 0.0
    cx, cy = 0.0, 0.0

    if coords and len(coords) >= 2:
        xs = coords[0::2]
        ys = coords[1::2]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        cx = (min_x + max_x) / 2.0
        cy = (min_y + max_y) / 2.0

    anchor_str = str(anchor or "center").strip().lower()
    if anchor_str == "origin":
        ref_x, ref_y = min_x, min_y
    else:
        ref_x, ref_y = cx, cy

    v_factor = 1.0
    if isinstance(context, dict):
        try:
            from domain.source_metadata import get_video_x_correct_factor
            v_factor = get_video_x_correct_factor(context)
        except Exception:
            v_factor = 1.0
    is_anamorphic = abs(v_factor - 1.0) > 1e-5 and v_factor > 0

    rad_x = math.radians(ax_deg)
    rad_y = math.radians(ay_deg)
    rad_z = math.radians(az_deg)
    cos_x, sin_x = math.cos(rad_x), math.sin(rad_x)
    cos_y, sin_y = math.cos(rad_y), math.sin(rad_y)
    cos_z, sin_z = math.cos(rad_z), math.sin(rad_z)

    out_tokens = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        try:
            x_val = float(token)
            if i + 1 < len(tokens):
                try:
                    y_val = float(tokens[i + 1])
                    rx = (x_val - ref_x) / v_factor if is_anamorphic else (x_val - ref_x)
                    ry = y_val - ref_y

                    if az_deg != 0.0:
                        x0 = rx * cos_z - ry * sin_z
                        y0 = rx * sin_z + ry * cos_z
                    else:
                        x0 = rx
                        y0 = ry

                    if ax_deg != 0.0:
                        y1 = y0 * cos_x
                        z1 = y0 * sin_x
                        x1 = x0
                    else:
                        x1 = x0
                        y1 = y0
                        z1 = 0.0

                    if ay_deg != 0.0:
                        x2 = x1 * cos_y + z1 * sin_y
                        z2 = -x1 * sin_y + z1 * cos_y
                        y2 = y1
                    else:
                        x2 = x1
                        y2 = y1
                        z2 = z1

                    if z2 != 0.0:
                        dist = 1000.0
                        denom = dist + z2
                        fov = dist / denom if denom > 1.0 else 1.0
                    else:
                        fov = 1.0

                    final_x = ref_x + (x2 * fov * v_factor if is_anamorphic else x2 * fov)
                    final_y = ref_y + y2 * fov

                    out_tokens.append(_format_num(final_x))
                    out_tokens.append(_format_num(final_y))
                    i += 2
                    continue
                except ValueError:
                    pass
            out_tokens.append(token)
            i += 1
        except ValueError:
            out_tokens.append(token)
            i += 1

    return _join_shape_tokens(out_tokens, trailing_space=True)


def _shape_reflect(drawing, axis="y", offset_x=0.0, offset_y=0.0, anchor="center", t=1.0, context=None):
    """
    Applies specular symmetry reflection across Cartesian axes with optional pivot displacement.

    Supports directional reflection along X, Y, or dual XY axes relative to a calculated
    anchor reference (centre or origin) plus an arbitrary pivot offset (offset_x, offset_y).
    The transformation can be smoothly interpolated between the identity drawing (t = 0.0)
    and fully reflected geometry (t = 1.0).

    Mathematical formulation:
        1. Pivot calculation:
           ref_x, ref_y = (cx, cy) if anchor == 'center' else (min_x, min_y)
           piv_x = ref_x + offset_x
           piv_y = ref_y + offset_y
        2. Reflected coordinates (refl_x, refl_y):
           axis == 'x':  refl_x = 2.0 * piv_x - x,  refl_y = y
           axis == 'y':  refl_x = x,                refl_y = 2.0 * piv_y - y
           axis == 'xy': refl_x = 2.0 * piv_x - x,  refl_y = 2.0 * piv_y - y
        3. Linear interpolation with factor t:
           final_x = x + t * (refl_x - x)
           final_y = y + t * (refl_y - y)

    Args:
        drawing (str | Any): ASS vector drawing string, variable reference, or node output.
        axis (str): Symmetry reflection axis ('x', 'y', 'xy', or 'none').
        offset_x (float | str): Horizontal displacement of the symmetry axis relative to anchor.
        offset_y (float | str): Vertical displacement of the symmetry axis relative to anchor.
        anchor (str): Spatial anchor reference ('center' or 'origin').
        t (float | str): Interpolation factor in [0.0, 1.0]. Blends original and reflected coordinates.
        context (dict, optional): Node evaluation context containing active line, syllable,
            and global timeline variables.

    Returns:
        str: Reflected ASS vector drawing string.
    """
    raw_shp = resolve_shape_value(drawing, context)
    if not raw_shp:
        return ""

    from domain.node_engine import _eval_num_expr
    try:
        t_val = float(_eval_num_expr(t, context, 1.0))
    except Exception:
        t_val = 1.0

    if abs(t_val) < 1e-6:
        return raw_shp

    off_x = float(_eval_num_expr(offset_x, context, 0.0))
    off_y = float(_eval_num_expr(offset_y, context, 0.0))

    tokens = _tokenize_shape_with_tags(raw_shp)
    coords = []
    for token in tokens:
        if token.startswith("{"):
            continue
        try:
            coords.append(float(token))
        except ValueError:
            pass

    min_x, max_x = 0.0, 0.0
    min_y, max_y = 0.0, 0.0
    cx, cy = 0.0, 0.0

    if coords and len(coords) >= 2:
        xs = coords[0::2]
        ys = coords[1::2]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        cx = (min_x + max_x) / 2.0
        cy = (min_y + max_y) / 2.0

    anchor_str = str(anchor or "center").strip().lower()
    if anchor_str == "origin":
        ref_x, ref_y = min_x, min_y
    else:
        ref_x, ref_y = cx, cy

    piv_x = ref_x + off_x
    piv_y = ref_y + off_y

    axis_str = str(axis or "y").strip().lower()
    if axis_str in ("none", "nada", "off", "0", ""):
        return raw_shp
    if "x" in axis_str and "y" not in axis_str:
        axis_mode = "x"
    elif "y" in axis_str and "x" not in axis_str:
        axis_mode = "y"
    else:
        axis_mode = "xy"

    out_tokens = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        try:
            x_val = float(token)
            if i + 1 < len(tokens):
                try:
                    y_val = float(tokens[i + 1])
                    if axis_mode == "x":
                        refl_x = 2.0 * piv_x - x_val
                        refl_y = y_val
                    elif axis_mode == "y":
                        refl_x = x_val
                        refl_y = 2.0 * piv_y - y_val
                    else:
                        refl_x = 2.0 * piv_x - x_val
                        refl_y = 2.0 * piv_y - y_val

                    final_x = x_val + t_val * (refl_x - x_val)
                    final_y = y_val + t_val * (refl_y - y_val)

                    out_tokens.append(_format_num(final_x))
                    out_tokens.append(_format_num(final_y))
                    i += 2
                    continue
                except ValueError:
                    pass
            out_tokens.append(token)
            i += 1
        except ValueError:
            out_tokens.append(token)
            i += 1

    return _join_shape_tokens(out_tokens, trailing_space=True)




def _shape_inflate(drawing, t=1.0, ratio=1.0, mode="circle", anchor="center", context=None):
    """
    Applies radial morphological deformation (spherification or bulging) to an ASS vector drawing.

    Pushes vertices outwards or inwards along vectors originating from the shape's geometric
    centre towards a circumscribed reference conic section (circle or aspect-adapted ellipse).
    The deformation magnitude is governed by the product of interpolation factor t and ratio k = t * ratio.

    Mathematical formulation:
        1. Geometric centre and radii:
           cx = (min_x + max_x) / 2.0,  cy = (min_y + max_y) / 2.0
           r1 = max(w, h) / 2.0 (for circle mode) or w / 2.0 (for ellipse mode)
           r2 = max(w, h) / 2.0 (for circle mode) or h / 2.0 (for ellipse mode)
        2. Angular projection for each vertex (x, y):
           dx = x - cx,  dy = y - cy,  dist = hypot(dx, dy)
           angle = atan2(dy, dx)
           denom = sqrt((r2 * cos(angle))^2 + (r1 * sin(angle))^2)
           target_radius = (r1 * r2) / denom
        3. Radial blending:
           new_dist = dist * (1.0 - k) + target_radius * k
           nx = cx + (dx / dist) * new_dist
           ny = cy + (dy / dist) * new_dist

    Args:
        drawing (str | Any): ASS vector drawing string, variable reference, or node output.
        t (float | str): Interpolation factor in [0.0, 1.0]. Evaluated via math AST.
        ratio (float | str): Bulge intensity multiplier.
        mode (str): Radial target mode ('circle' for isotropic, 'ellipse' for anisotropic).
        anchor (str): Spatial anchor reference ('center', 'origin', or 'absolute').
        context (dict, optional): Node evaluation context containing active line/syllable metrics.

    Returns:
        str: Spherified or bulged ASS vector drawing string.
    """
    if not drawing or not isinstance(drawing, str):
        return ""

    tokens = drawing.strip().split()
    if not tokens:
        return ""

    commands = []
    i = 0
    curr_cmd = 'm'
    coords = []

    while i < len(tokens):
        tok = tokens[i]
        if tok.isalpha() and tok.lower() in ('m', 'l', 'b', 's', 'p', 'c'):
            curr_cmd = tok.lower()
            i += 1
            if curr_cmd == 'c':
                commands.append(('c', []))
            continue
        try:
            x = float(tok)
            if i + 1 < len(tokens):
                y = float(tokens[i + 1])
                commands.append((curr_cmd, [x, y]))
                coords.append((x, y))
                i += 2
                continue
        except ValueError:
            pass
        i += 1

    if not coords:
        return drawing

    xs = [p[0] for p in coords]
    ys = [p[1] for p in coords]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    w = max_x - min_x
    h = max_y - min_y
    cx = (min_x + max_x) / 2.0
    cy = (min_y + max_y) / 2.0

    if w <= 1e-6 or h <= 1e-6:
        return drawing

    from domain.node_engine import _eval_num_expr
    t_val = _eval_num_expr(t, context, 1.0) if (t is not None and str(t).strip() != "") else 1.0
    ratio_val = _eval_num_expr(ratio, context, 1.0) if (ratio is not None and str(ratio).strip() != "") else 1.0

    k = t_val * ratio_val

    max_step = max(5.0, min(w, h) / 16.0)
    subdivided_cmds = []
    last_pt = None

    for cmd, pt in commands:
        if not pt:
            subdivided_cmds.append((cmd, pt))
            continue

        if last_pt is not None and cmd == 'l' and abs(k) > 0.001:
            dx = pt[0] - last_pt[0]
            dy = pt[1] - last_pt[1]
            dist = math.hypot(dx, dy)
            if dist > max_step:
                steps = int(math.ceil(dist / max_step))
                for s in range(1, steps):
                    frac = s / steps
                    subdivided_cmds.append(('l', [last_pt[0] + dx * frac, last_pt[1] + dy * frac]))

        subdivided_cmds.append((cmd, pt))
        last_pt = pt

    mode_str = str(mode or "circle").strip().lower()
    is_circle = (mode_str == "circle")
    diameter = math.sqrt((w * w + h * h) / 2.0)
    r1 = (diameter if is_circle else w) * math.sqrt(2.0) / 2.0
    r2 = (diameter if is_circle else h) * math.sqrt(2.0) / 2.0

    EPSILON = 1e-6

    inflated_pts = []
    for cmd, pt in subdivided_cmds:
        if not pt:
            inflated_pts.append((cmd, None))
            continue
        x, y = pt[0], pt[1]
        dx = x - cx
        dy = y - cy
        dist = math.hypot(dx, dy)
        if dist > EPSILON:
            angle = math.atan2(dy, dx)
            _cos = math.cos(angle)
            _sin = math.sin(angle)
            denom = math.sqrt(r2 * r2 * _cos * _cos + r1 * r1 * _sin * _sin)
            target_radius = (r1 * r2) / denom if denom > EPSILON else r1
            ux = dx / dist
            uy = dy / dist
            new_dist = dist * (1.0 - k) + target_radius * k
            nx = cx + ux * new_dist
            ny = cy + uy * new_dist
            inflated_pts.append((cmd, [nx, ny]))
        else:
            inflated_pts.append((cmd, [x, y]))

    all_new_x = [p[1][0] for p in inflated_pts if p[1]]
    all_new_y = [p[1][1] for p in inflated_pts if p[1]]
    new_min_x, new_max_x = min(all_new_x), max(all_new_x)
    new_min_y, new_max_y = min(all_new_y), max(all_new_y)
    new_cx = (new_min_x + new_max_x) / 2.0
    new_cy = (new_min_y + new_max_y) / 2.0

    anchor_str = str(anchor or "center").strip().lower()
    if anchor_str == "origin":
        off_x, off_y = -new_min_x, -new_min_y
    elif anchor_str == "absolute":
        pos_x, pos_y = 0.0, 0.0
        if isinstance(context, dict):
            unit = context.get('syl') or context.get('char') or context.get('word') or context.get('line') or context.get('active_unit')
            try: pos_x = float(context.get('fx_pos_x', getattr(unit, 'x', getattr(unit, 'center', getattr(context.get('line', None), 'x', 0.0)))))
            except: pos_x = 0.0
            try: pos_y = float(context.get('fx_pos_y', getattr(unit, 'y', getattr(unit, 'middle', getattr(context.get('line', None), 'y', 0.0)))))
            except: pos_y = 0.0
        off_x, off_y = pos_x, pos_y
    else:  # "center" fallback
        off_x, off_y = -new_cx, -new_cy

    out_tokens = []
    last_cmd = None
    for cmd, pt in inflated_pts:
        if not pt:
            out_tokens.append(cmd)
            last_cmd = cmd
            continue
        if cmd != last_cmd:
            out_tokens.append(cmd)
            last_cmd = cmd
        final_x = pt[0] + off_x
        final_y = pt[1] + off_y
        fmt_x = int(final_x) if final_x.is_integer() else round(final_x, 2)
        fmt_y = int(final_y) if final_y.is_integer() else round(final_y, 2)
        out_tokens.append(str(fmt_x))
        out_tokens.append(str(fmt_y))

    return " ".join(out_tokens) + " "




def _shape_skew(drawing, angle_x=0.0, angle_y=0.0, anchor="center", t=1.0, context=None, **kwargs):
    """
    Applies 2D angular planar shear (skew) to an ASS vector drawing with time modulation.

    Calculates non-orthogonal oblique projections across horizontal and vertical axes
    relative to a spatial anchor point (e.g., center, origin, or absolute screen position).
    Angles are clamped between -89.9° and +89.9° to prevent trigonometric singularities (tan(90°)).

    Mathematical formulation:
        1. Anchor resolution:
           (ref_x, ref_y, base_x, base_y) derived via resolve_shape_anchor
           rel_x = x - ref_x,  rel_y = y - ref_y
        2. Angular tangents with interpolation factor t:
           ax = max(-89.9, min(89.9, angle_x * t))
           ay = max(-89.9, min(89.9, angle_y * t))
           tan_x = tan(radians(ax)),  tan_y = tan(radians(ay))
        3. Affine shear mapping:
           nx = base_x + rel_x + rel_y * tan_x
           ny = base_y + rel_y + rel_x * tan_y

    Args:
        drawing (str | Any): ASS vector drawing string, variable reference, or node output.
        angle_x (float | str): Horizontal shear angle in degrees.
        angle_y (float | str): Vertical shear angle in degrees.
        anchor (str): Spatial anchor reference ('center', 'origin', 'relative', 'absolute').
        t (float | str): Interpolation factor in [0.0, 1.0]. Evaluated via math AST.
        context (dict, optional): Node evaluation context containing active line/syllable metrics.

    Returns:
        str: Sheared ASS vector drawing string.
    """
    if not drawing or not isinstance(drawing, str):
        return ""

    tokens = _tokenize_shape_with_tags(drawing.strip())
    if not tokens:
        return ""

    coords = []
    for tok in tokens:
        if tok.startswith("{"):
            continue
        try:
            coords.append(float(tok))
        except ValueError:
            pass

    if not coords or len(coords) < 2:
        return drawing

    xs = coords[0::2]
    ys = coords[1::2]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    cx = (min_x + max_x) / 2.0
    cy = (min_y + max_y) / 2.0

    from domain.node_engine import _eval_num_expr
    try:
        t_val = float(_eval_num_expr(t if t is not None else kwargs.get("t", 1.0), context, 1.0))
    except Exception:
        t_val = 1.0

    if abs(t_val) < 1e-6:
        return drawing

    ax_in = angle_x if (angle_x is not None and str(angle_x).strip() != "") else kwargs.get("angle_x", kwargs.get("angle", kwargs.get("ang_x", kwargs.get("skew_x", 0.0))))
    ay_in = angle_y if (angle_y is not None and str(angle_y).strip() != "") else kwargs.get("angle_y", kwargs.get("ang_y", kwargs.get("skew_y", 0.0)))

    try:
        if isinstance(ax_in, (int, float)):
            ax = float(ax_in)
        elif ax_in is not None and str(ax_in).strip() != "":
            ax = float(_eval_num_expr(ax_in, context, 0.0))
        else:
            ax = 0.0
    except Exception:
        ax = 0.0

    try:
        if isinstance(ay_in, (int, float)):
            ay = float(ay_in)
        elif ay_in is not None and str(ay_in).strip() != "":
            ay = float(_eval_num_expr(ay_in, context, 0.0))
        else:
            ay = 0.0
    except Exception:
        ay = 0.0

    ax = ax * t_val
    ay = ay * t_val

    if ax == 0.0 and ay == 0.0:
        return drawing

    anchor_str = str(anchor or "center").strip().lower()

    ax = max(-89.9, min(89.9, ax))
    ay = max(-89.9, min(89.9, ay))

    tan_x = math.tan(math.radians(ax))
    tan_y = math.tan(math.radians(ay))

    ref_x, ref_y, base_x, base_y, _, _, _, _, _, _ = resolve_shape_anchor(drawing, anchor=anchor, context=context)

    out_tokens = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        try:
            x_val = float(tok)
            if i + 1 < len(tokens):
                try:
                    y_val = float(tokens[i + 1])
                    rel_x = x_val - ref_x
                    rel_y = y_val - ref_y

                    nx = base_x + rel_x + rel_y * tan_x
                    ny = base_y + rel_y + rel_x * tan_y

                    if abs(nx) < 1e-9: nx = 0.0
                    if abs(ny) < 1e-9: ny = 0.0
                    rx = round(nx, 2)
                    ry = round(ny, 2)
                    fmt_x = int(rx) if rx.is_integer() else rx
                    fmt_y = int(ry) if ry.is_integer() else ry
                    out_tokens.append(str(fmt_x))
                    out_tokens.append(str(fmt_y))
                    i += 2
                    continue
                except ValueError:
                    pass
            out_tokens.append(tok)
            i += 1
        except ValueError:
            out_tokens.append(tok)
            i += 1

    return _join_shape_tokens(out_tokens, trailing_space=True)




def _shape_round_corners(drawing, radius=10.0, mode="Round", anchor="center", t=1.0, context=None, **kwargs):
    """
    Rounds or bevels polyhedral vertices of an ASS vector drawing with time modulation.

    Detects sharp corners between adjacent line segments and replaces the acute vertex
    with smooth cubic Bézier fillets ('Round'), flat chamfers ('Bevel'), or truncated miters ('Miter').
    Curvature arc length is clamped dynamically to avoid self-intersections when edges are shorter
    than the requested corner radius.

    Mathematical formulation:
        1. Effective fillet radius:
           effective_rad = radius * t
        2. Fillet cut points along adjacent segment edges:
           d0 = min(length_prev * 0.49, effective_rad)
           d1 = min(length_next * 0.49, effective_rad)
           p1 = ipol(p_curr, p_prev, d0 / length_prev)  (incoming fillet start)
           p4 = ipol(p_curr, p_next, d1 / length_next)  (outgoing fillet end)
        3. Spline / chamfer generation:
           - 'Bevel': straight line segment connecting p1 to p4.
           - 'Round': cubic Bézier fillet using control points at kappa ~ 0.42:
             p2 = ipol(p_curr, p_prev, 0.42 * t0)
             p3 = ipol(p_curr, p_next, 0.42 * t1)
             cmd = ('b', [p2, p3, p4])
           - 'Miter': bisector truncation midpoint.

    Args:
        drawing (str | Any): ASS vector drawing string, variable reference, or node output.
        radius (float | str): Fillet radius in pixels.
        mode (str): Corner geometry ('Round', 'Bevel', or 'Miter').
        anchor (str): Spatial anchor reference ('center', 'origin', 'relative', 'absolute').
        t (float | str): Interpolation factor in [0.0, 1.0]. Blends fillet radius.
        context (dict, optional): Node evaluation context containing active line/syllable metrics.

    Returns:
        str: Filleted or chamfered ASS vector drawing string.
    """
    if not drawing or not isinstance(drawing, str):
        return ""

    from domain.node_engine import _eval_num_expr
    try:
        t_val = float(_eval_num_expr(t if t is not None else kwargs.get("t", 1.0), context, 1.0))
    except Exception:
        t_val = 1.0

    if abs(t_val) < 1e-6:
        return drawing

    rad_raw = _eval_num_expr(radius, context, 10.0) if (radius is not None and radius != "") else 10.0
    rad = float(rad_raw) * t_val

    if abs(rad) < 1e-6:
        return drawing

    anchor_str = str(anchor or "center").strip().lower()

    tokens = drawing.strip().split()
    if not tokens:
        return ""

    contours = []
    curr_cmd = 'm'
    curr_contour = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.isalpha() and tok.lower() in ('m', 'l', 'b', 's', 'p', 'c'):
            curr_cmd = tok.lower()
            i += 1
            if curr_cmd == 'm' and curr_contour:
                contours.append(curr_contour)
                curr_contour = []
            if curr_cmd == 'c':
                curr_contour.append(('c', []))
            continue
        try:
            x = float(tok)
            if i + 1 < len(tokens):
                y = float(tokens[i + 1])
                curr_contour.append((curr_cmd, [x, y]))
                i += 2
                continue
        except ValueError:
            pass
        i += 1
    if curr_contour:
        contours.append(curr_contour)

    if not contours:
        return drawing

    mode_str = str(mode or "Round").strip().lower()
    is_bevel = mode_str in ("bevel", "bisel", "chaflan")
    is_miter = mode_str in ("miter", "square", "filoso", "lowpoly", "esquina", "recto", "facet", "faceta")
    negative = rad < 0
    abs_rad = abs(rad)

    def get_t(p0, p1, p2, r):
        d1 = math.hypot(p0[0] - p1[0], p0[1] - p1[1])
        d2 = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        dmin = min(d1, d2)
        if dmin < 1e-6:
            return 0.0, 0.0
        eff_r = min(r, 0.45 * dmin)
        return eff_r / d1, eff_r / d2

    def ipol(p_from, p_to, t):
        return [p_from[0] + (p_to[0] - p_from[0]) * t, p_from[1] + (p_to[1] - p_from[1]) * t]

    rounded_contours = []
    for contour in contours:
        pts = [c[1] for c in contour if c[1]]
        if len(pts) < 3:
            rounded_contours.append(contour)
            continue

        is_closed = True
        if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-4:
            pts.pop()

        n = len(pts)
        if n < 3:
            rounded_contours.append(contour)
            continue

        res_cmds = []
        if is_closed:
            t0_0, t1_0 = get_t(pts[-1], pts[0], pts[1], abs_rad)
            start_pt = ipol(pts[0], pts[1], t1_0)
            res_cmds.append(('m', start_pt))

            for j in range(1, n):
                p_prev = pts[j - 1]
                p_curr = pts[j]
                p_next = pts[(j + 1) % n]
                t0, t1 = get_t(p_prev, p_curr, p_next, abs_rad)

                p1 = ipol(p_curr, p_prev, t0)
                res_cmds.append(('l', p1))

                if is_bevel:
                    p2 = ipol(p_curr, p_next, t1)
                    res_cmds.append(('l', p2))
                elif is_miter:
                    p2 = ipol(p_curr, p_prev, 0.42 * t0)
                    p3 = ipol(p_curr, p_next, 0.42 * t1)
                    p4 = ipol(p_curr, p_next, t1)
                    if negative:
                        dx = p4[0] - p1[0]
                        dy = p4[1] - p1[1]
                        chord_len = math.hypot(dx, dy)
                        if chord_len > 1e-6:
                            nx = -dy / chord_len
                            ny = dx / chord_len
                            for cp in (p2, p3):
                                vx = cp[0] - p1[0]
                                vy = cp[1] - p1[1]
                                dot_n = vx * nx + vy * ny
                                cp[0] -= 2.0 * dot_n * nx
                                cp[1] -= 2.0 * dot_n * ny
                    p_mid = [
                        0.125 * p1[0] + 0.375 * p2[0] + 0.375 * p3[0] + 0.125 * p4[0],
                        0.125 * p1[1] + 0.375 * p2[1] + 0.375 * p3[1] + 0.125 * p4[1]
                    ]
                    res_cmds.append(('l', p_mid))
                    res_cmds.append(('l', p4))
                else:
                    p2 = ipol(p_curr, p_prev, 0.42 * t0)
                    p3 = ipol(p_curr, p_next, 0.42 * t1)
                    p4 = ipol(p_curr, p_next, t1)
                    if negative:
                        dx = p4[0] - p1[0]
                        dy = p4[1] - p1[1]
                        chord_len = math.hypot(dx, dy)
                        if chord_len > 1e-6:
                            nx = -dy / chord_len
                            ny = dx / chord_len
                            for cp in (p2, p3):
                                vx = cp[0] - p1[0]
                                vy = cp[1] - p1[1]
                                dot_n = vx * nx + vy * ny
                                cp[0] -= 2.0 * dot_n * nx
                                cp[1] -= 2.0 * dot_n * ny
                    res_cmds.append(('b', [p2[0], p2[1], p3[0], p3[1], p4[0], p4[1]]))

            p_prev = pts[-1]
            p_curr = pts[0]
            p_next = pts[1]
            t0, t1 = get_t(p_prev, p_curr, p_next, abs_rad)
            p1 = ipol(p_curr, p_prev, t0)
            res_cmds.append(('l', p1))
            if is_bevel:
                res_cmds.append(('l', start_pt))
            elif is_miter:
                p2 = ipol(p_curr, p_prev, 0.42 * t0)
                p3 = ipol(p_curr, p_next, 0.42 * t1)
                p4 = start_pt
                if negative:
                    dx = p4[0] - p1[0]
                    dy = p4[1] - p1[1]
                    chord_len = math.hypot(dx, dy)
                    if chord_len > 1e-6:
                        nx = -dy / chord_len
                        ny = dx / chord_len
                        for cp in (p2, p3):
                            vx = cp[0] - p1[0]
                            vy = cp[1] - p1[1]
                            dot_n = vx * nx + vy * ny
                            cp[0] -= 2.0 * dot_n * nx
                            cp[1] -= 2.0 * dot_n * ny
                p_mid = [
                    0.125 * p1[0] + 0.375 * p2[0] + 0.375 * p3[0] + 0.125 * p4[0],
                    0.125 * p1[1] + 0.375 * p2[1] + 0.375 * p3[1] + 0.125 * p4[1]
                ]
                res_cmds.append(('l', p_mid))
                res_cmds.append(('l', start_pt))
            else:
                p2 = ipol(p_curr, p_prev, 0.42 * t0)
                p3 = ipol(p_curr, p_next, 0.42 * t1)
                res_cmds.append(('b', [p2[0], p2[1], p3[0], p3[1], start_pt[0], start_pt[1]]))
        else:
            res_cmds.append(('m', pts[0]))
            for j in range(1, n - 1):
                p_prev = pts[j - 1]
                p_curr = pts[j]
                p_next = pts[j + 1]
                t0, t1 = get_t(p_prev, p_curr, p_next, abs_rad)
                p1 = ipol(p_curr, p_prev, t0)
                res_cmds.append(('l', p1))
                if is_bevel:
                    p2 = ipol(p_curr, p_next, t1)
                    res_cmds.append(('l', p2))
                elif is_miter:
                    p2 = ipol(p_curr, p_prev, 0.42 * t0)
                    p3 = ipol(p_curr, p_next, 0.42 * t1)
                    p4 = ipol(p_curr, p_next, t1)
                    p_mid = [
                        0.125 * p1[0] + 0.375 * p2[0] + 0.375 * p3[0] + 0.125 * p4[0],
                        0.125 * p1[1] + 0.375 * p2[1] + 0.375 * p3[1] + 0.125 * p4[1]
                    ]
                    res_cmds.append(('l', p_mid))
                    res_cmds.append(('l', p4))
                else:
                    p2 = ipol(p_curr, p_prev, 0.42 * t0)
                    p3 = ipol(p_curr, p_next, 0.42 * t1)
                    p4 = ipol(p_curr, p_next, t1)
                    res_cmds.append(('b', [p2[0], p2[1], p3[0], p3[1], p4[0], p4[1]]))
            res_cmds.append(('l', pts[-1]))

        rounded_contours.append(res_cmds)

    all_x = []
    all_y = []
    for contour in rounded_contours:
        for cmd, coords in contour:
            if coords:
                all_x.extend(coords[0::2])
                all_y.extend(coords[1::2])

    if not all_x:
        return drawing

    min_x, max_x = min(all_x), max(all_x)
    min_y, max_y = min(all_y), max(all_y)
    cx = (min_x + max_x) / 2.0
    cy = (min_y + max_y) / 2.0

    anchor_str = str(anchor or "center").strip().lower()
    if anchor_str == "origin":
        off_x, off_y = -min_x, -min_y
    elif anchor_str == "absolute":
        pos_x, pos_y = 0.0, 0.0
        if isinstance(context, dict):
            unit = context.get('syl') or context.get('char') or context.get('word') or context.get('line') or context.get('active_unit')
            try: pos_x = float(context.get('fx_pos_x', getattr(unit, 'x', getattr(unit, 'center', getattr(context.get('line', None), 'x', 0.0)))))
            except: pos_x = 0.0
            try: pos_y = float(context.get('fx_pos_y', getattr(unit, 'y', getattr(unit, 'middle', getattr(context.get('line', None), 'y', 0.0)))))
            except: pos_y = 0.0
        off_x, off_y = pos_x, pos_y
    else:  # "center" fallback
        off_x, off_y = -cx, -cy

    out_tokens = []
    for contour in rounded_contours:
        for cmd, coords in contour:
            out_tokens.append(cmd)
            for k in range(0, len(coords), 2):
                nx = coords[k] + off_x
                ny = coords[k + 1] + off_y
                if abs(nx) < 1e-9: nx = 0.0
                if abs(ny) < 1e-9: ny = 0.0
                fmt_x = int(nx) if nx.is_integer() else round(nx, 2)
                fmt_y = int(ny) if ny.is_integer() else round(ny, 2)
                out_tokens.append(str(fmt_x))
                out_tokens.append(str(fmt_y))

    return " ".join(out_tokens) + " "




def _shape_flexor(drawing, curve=None, t=1.0, bend=30.0, axis="x", anchor="center", context=None):
    """
    Deforms and bends an ASS vector drawing along an arbitrary guide spline or circular arc.

    Maps normalized Cartesian coordinates (u in [0, 1] along the bending axis) onto a target
    parametric trajectory sampled into uniform arc-length segments. Vertices are displaced
    perpendicularly to the local trajectory tangent by their transverse coordinate (v).

    Mathematical formulation:
        1. Coordinate normalization:
           u = (x - min_x) / width  (for axis == 'x')
           v = y - cy
        2. Trajectory evaluation at arc length s = u * total_length:
           (px, py, tangent_angle) = eval_curve(u)
        3. Orthogonal normal displacement:
           norm_angle = tangent_angle + pi / 2.0
           fx = px + v * cos(norm_angle)
           fy = py + v * sin(norm_angle)
        4. Temporal blend with factor t:
           final_x = x + t * (fx - x)
           final_y = y + t * (fy - y)

    Args:
        drawing (str | Any): ASS vector drawing string, variable reference, or node output.
        curve (str | float | None): Custom ASSdraw guide spline ('m ... b ...') or arc angle scalar in degrees.
        t (float | str): Interpolation factor in [0.0, 1.0]. Blends original and bent geometry.
        bend (float | str): Default arc bend angle when curve is a scalar value.
        axis (str): Primary progression axis ('x' for horizontal bending, 'y' for vertical).
        anchor (str): Spatial anchor reference ('center', 'origin', 'relative', 'absolute').
        context (dict, optional): Node evaluation context containing active line/syllable metrics.

    Returns:
        str: Non-linearly bent ASS vector drawing string.
    """
    if not drawing or not isinstance(drawing, str):
        return ""

    tokens = _tokenize_shape_with_tags(drawing.strip())
    if not tokens:
        return ""

    coords = []
    for tok in tokens:
        if tok.startswith("{"):
            continue
        try:
            coords.append(float(tok))
        except ValueError:
            pass

    if not coords or len(coords) < 2:
        return drawing

    xs = coords[0::2]
    ys = coords[1::2]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    w = max(1.0, max_x - min_x)
    h = max(1.0, max_y - min_y)
    cx = (min_x + max_x) / 2.0
    cy = (min_y + max_y) / 2.0

    from domain.node_engine import _eval_num_expr
    t_val = _eval_num_expr(t, context, 1.0) if (t is not None and t != "") else 1.0
    bend_val = _eval_num_expr(bend, context, 30.0) if (bend is not None and bend != "") else 30.0

    anchor_str = str(anchor or "center").strip().lower()

    subdivided = []
    i = 0
    curr_pt = None
    max_seg_len = 10.0

    while i < len(tokens):
        tok = tokens[i]
        if tok.isalpha() and tok.lower() in ('m', 'l', 'b', 's', 'p', 'c'):
            cmd = tok.lower()
            subdivided.append(cmd)
            i += 1
            if cmd == 'c':
                curr_pt = None
            continue
        try:
            x_val = float(tok)
            if i + 1 < len(tokens):
                y_val = float(tokens[i + 1])
                p_next = [x_val, y_val]
                if curr_pt is not None:
                    d = math.hypot(p_next[0] - curr_pt[0], p_next[1] - curr_pt[1])
                    if d > max_seg_len:
                        steps = int(math.ceil(d / max_seg_len))
                        for step in range(1, steps):
                            s = step / float(steps)
                            ix = curr_pt[0] + (p_next[0] - curr_pt[0]) * s
                            iy = curr_pt[1] + (p_next[1] - curr_pt[1]) * s
                            subdivided.append(str(round(ix, 2)))
                            subdivided.append(str(round(iy, 2)))
                subdivided.append(str(round(x_val, 2)))
                subdivided.append(str(round(y_val, 2)))
                curr_pt = p_next
                i += 2
                continue
        except ValueError:
            pass
        subdivided.append(tok)
        i += 1

    curve_str = str(curve or "").strip()
    is_custom_curve = curve_str.lower().startswith("m ") or curve_str.lower().startswith("m-") or curve_str.lower().startswith("m0")
    if not is_custom_curve and curve is not None and str(curve).strip() != "":
        try:
            bend_val = float(_eval_num_expr(curve, context, bend_val))
        except Exception:
            pass

    def sample_path(path_str):
        p_tokens = path_str.strip().split()
        cmds = []
        pi = 0
        p_cmd = 'm'
        while pi < len(p_tokens):
            ptok = p_tokens[pi]
            if ptok.isalpha() and ptok.lower() in ('m', 'l', 'b', 's', 'p', 'c'):
                p_cmd = ptok.lower()
                pi += 1
                continue
            try:
                px = float(ptok)
                if pi + 1 < len(p_tokens):
                    py = float(p_tokens[pi + 1])
                    cmds.append((p_cmd, px, py))
                    pi += 2
                    continue
            except ValueError:
                pass
            pi += 1

        if not cmds:
            return []

        samples = []
        c_pt = [cmds[0][1], cmds[0][2]]
        samples.append(c_pt)
        c_idx = 1
        while c_idx < len(cmds):
            c_type, cx_val, cy_val = cmds[c_idx]
            if c_type == 'm':
                c_pt = [cx_val, cy_val]
                samples.append(c_pt)
                c_idx += 1
            elif c_type == 'l':
                samples.append([cx_val, cy_val])
                c_pt = [cx_val, cy_val]
                c_idx += 1
            elif c_type == 'b':
                if c_idx + 2 < len(cmds):
                    p0 = c_pt
                    p1 = [cx_val, cy_val]
                    p2 = [cmds[c_idx+1][1], cmds[c_idx+1][2]]
                    p3 = [cmds[c_idx+2][1], cmds[c_idx+2][2]]
                    for step in range(1, 13):
                        st = step / 12.0
                        omt = 1.0 - st
                        bx = omt**3 * p0[0] + 3 * omt**2 * st * p1[0] + 3 * omt * st**2 * p2[0] + st**3 * p3[0]
                        by = omt**3 * p0[1] + 3 * omt**2 * st * p1[1] + 3 * omt * st**2 * p2[1] + st**3 * p3[1]
                        samples.append([bx, by])
                    c_pt = p3
                    c_idx += 3
                else:
                    samples.append([cx_val, cy_val])
                    c_pt = [cx_val, cy_val]
                    c_idx += 1
            else:
                samples.append([cx_val, cy_val])
                c_pt = [cx_val, cy_val]
                c_idx += 1
        return samples

    if is_custom_curve:
        samples = sample_path(curve_str)
    else:
        arch_h = (w * 0.4 * math.sin(math.radians(bend_val))) if abs(bend_val) <= 180 else (bend_val * 0.5)
        p0 = [min_x, cy]
        p1 = [min_x + w * 0.25, cy - arch_h * 1.3]
        p2 = [max_x - w * 0.25, cy - arch_h * 1.3]
        p3 = [max_x, cy]
        samples = []
        for step in range(0, 31):
            st = step / 30.0
            omt = 1.0 - st
            bx = omt**3 * p0[0] + 3 * omt**2 * st * p1[0] + 3 * omt * st**2 * p2[0] + st**3 * p3[0]
            by = omt**3 * p0[1] + 3 * omt**2 * st * p1[1] + 3 * omt * st**2 * p2[1] + st**3 * p3[1]
            samples.append([bx, by])

    if not samples or len(samples) < 2:
        return drawing

    cum_lens = [0.0]
    total_len = 0.0
    for si in range(1, len(samples)):
        total_len += math.hypot(samples[si][0] - samples[si-1][0], samples[si][1] - samples[si-1][1])
        cum_lens.append(total_len)

    def eval_curve(u):
        target = max(0.0, min(1.0, u)) * total_len
        si = 0
        while si < len(cum_lens) - 1 and cum_lens[si+1] < target:
            si += 1
        seg = cum_lens[si+1] - cum_lens[si]
        f = (target - cum_lens[si]) / seg if seg > 1e-6 else 0.0
        p_a = samples[si]
        p_b = samples[si+1]
        px = p_a[0] + (p_b[0] - p_a[0]) * f
        py = p_a[1] + (p_b[1] - p_a[1]) * f
        ang = math.atan2(p_b[1] - p_a[1], p_b[0] - p_a[0])
        return px, py, ang

    transformed_pts = []
    ti = 0
    axis_lower = str(axis or "x").strip().lower()
    while ti < len(subdivided):
        tok = subdivided[ti]
        try:
            x_val = float(tok)
            if ti + 1 < len(subdivided):
                try:
                    y_val = float(subdivided[ti + 1])
                    if axis_lower == "y":
                        u = (y_val - min_y) / h
                        v = x_val - cx
                        c_px, c_py, c_ang = eval_curve(u)
                        norm_ang = c_ang + math.pi / 2.0
                        fx = c_px + v * math.cos(norm_ang)
                        fy = c_py + v * math.sin(norm_ang)
                    else:
                        u = (x_val - min_x) / w
                        v = y_val - cy
                        c_px, c_py, c_ang = eval_curve(u)
                        norm_ang = c_ang + math.pi / 2.0
                        fx = c_px + v * math.cos(norm_ang)
                        fy = c_py + v * math.sin(norm_ang)

                    final_x = x_val * (1.0 - t_val) + fx * t_val
                    final_y = y_val * (1.0 - t_val) + fy * t_val
                    transformed_pts.append((final_x, final_y))
                    ti += 2
                    continue
                except ValueError:
                    pass
        except ValueError:
            pass
        ti += 1

    if not transformed_pts:
        return drawing

    all_tx = [p[0] for p in transformed_pts]
    all_ty = [p[1] for p in transformed_pts]
    n_min_x, n_max_x = min(all_tx), max(all_tx)
    n_min_y, n_max_y = min(all_ty), max(all_ty)
    n_cx = (n_min_x + n_max_x) / 2.0
    n_cy = (n_min_y + n_max_y) / 2.0

    anchor_str = str(anchor or "center").strip().lower()
    if anchor_str == "origin":
        off_x, off_y = -n_min_x, -n_min_y
    elif anchor_str == "absolute":
        pos_x, pos_y = 0.0, 0.0
        if isinstance(context, dict):
            unit = context.get('syl') or context.get('char') or context.get('word') or context.get('line') or context.get('active_unit')
            try: pos_x = float(context.get('fx_pos_x', getattr(unit, 'x', getattr(unit, 'center', getattr(context.get('line', None), 'x', 0.0)))))
            except: pos_x = 0.0
            try: pos_y = float(context.get('fx_pos_y', getattr(unit, 'y', getattr(unit, 'middle', getattr(context.get('line', None), 'y', 0.0)))))
            except: pos_y = 0.0
        off_x, off_y = pos_x, pos_y
    else:  # "center" fallback
        off_x, off_y = -n_cx, -n_cy

    out_tokens = []
    ti = 0
    pt_idx = 0
    while ti < len(subdivided):
        tok = subdivided[ti]
        try:
            x_val = float(tok)
            if ti + 1 < len(subdivided):
                try:
                    y_val = float(subdivided[ti + 1])
                    pt = transformed_pts[pt_idx]
                    pt_idx += 1
                    nx = pt[0] + off_x
                    ny = pt[1] + off_y
                    if abs(nx) < 1e-9: nx = 0.0
                    if abs(ny) < 1e-9: ny = 0.0
                    fmt_x = int(nx) if nx.is_integer() else round(nx, 2)
                    fmt_y = int(ny) if ny.is_integer() else round(ny, 2)
                    out_tokens.append(str(fmt_x))
                    out_tokens.append(str(fmt_y))
                    ti += 2
                    continue
                except ValueError:
                    pass
            out_tokens.append(tok)
            ti += 1
        except ValueError:
            out_tokens.append(tok)
            ti += 1

    return _join_shape_tokens(out_tokens, trailing_space=True)


_SHAPE_DISTORT_CONTOUR_CACHE = OrderedDict()
_MAX_SHAPE_DISTORT_CONTOUR_CACHE = 512


def _distort_cache_get(cache_key):
    """Retrieve a cached distort contour/partition payload with LRU refresh."""
    val = _SHAPE_DISTORT_CONTOUR_CACHE.get(cache_key)
    if val is not None:
        _SHAPE_DISTORT_CONTOUR_CACHE.move_to_end(cache_key)
    return val


def _distort_cache_put(cache_key, value):
    """Store a distort contour/partition payload under bounded LRU eviction."""
    _SHAPE_DISTORT_CONTOUR_CACHE[cache_key] = value
    _SHAPE_DISTORT_CONTOUR_CACHE.move_to_end(cache_key)
    while len(_SHAPE_DISTORT_CONTOUR_CACHE) > _MAX_SHAPE_DISTORT_CONTOUR_CACHE:
        _SHAPE_DISTORT_CONTOUR_CACHE.popitem(last=False)
    return value


def _distort_parse_ass_sparse_beziers(draw_str, close_contours=True):
    """Parse an ASSDraw string into lists of sparse cubic Bezier commands.

    When close_contours is True, any open contour whose last endpoint does not match its
    initial move point receives a closing linear Bezier segment so Clipper polygons and
    glyph outlines never lose their closing edge.
    """
    tokens = draw_str.strip().split()
    contours = []
    curr_cmds = []
    curr_cmd = 'm'
    i = 0
    last_pt = (0.0, 0.0)
    start_pt = None

    def _finalize_contour(cmds):
        if not cmds:
            return
        if close_contours and start_pt is not None and len(cmds) >= 2:
            if math.hypot(last_pt[0] - start_pt[0], last_pt[1] - start_pt[1]) > 1e-2:
                p0, p3 = last_pt, start_pt
                p1 = (p0[0] + (p3[0] - p0[0]) / 3.0, p0[1] + (p3[1] - p0[1]) / 3.0)
                p2 = (p0[0] + 2.0 * (p3[0] - p0[0]) / 3.0, p0[1] + 2.0 * (p3[1] - p0[1]) / 3.0)
                cmds.append(('b', p0, p1, p2, p3))
        contours.append(cmds)

    while i < len(tokens):
        tok = tokens[i]
        if tok.isalpha() and tok.lower() in ('m', 'l', 'b', 's', 'p', 'c'):
            curr_cmd = tok.lower()
            i += 1
            if curr_cmd == 'm' and curr_cmds:
                _finalize_contour(curr_cmds)
                curr_cmds = []
                start_pt = None
            continue
        try:
            if curr_cmd == 'm':
                x, y = float(tok), float(tokens[i + 1])
                last_pt = (x, y)
                start_pt = (x, y)
                curr_cmds.append(('m', (x, y)))
                i += 2
                curr_cmd = 'l'
            elif curr_cmd == 'l':
                x, y = float(tok), float(tokens[i + 1])
                p0, p3 = last_pt, (x, y)
                p1 = (p0[0] + (p3[0] - p0[0]) / 3.0, p0[1] + (p3[1] - p0[1]) / 3.0)
                p2 = (p0[0] + 2.0 * (p3[0] - p0[0]) / 3.0, p0[1] + 2.0 * (p3[1] - p0[1]) / 3.0)
                curr_cmds.append(('b', p0, p1, p2, p3))
                last_pt = p3
                i += 2
            elif curr_cmd == 'b':
                x1, y1 = float(tokens[i]), float(tokens[i + 1])
                x2, y2 = float(tokens[i + 2]), float(tokens[i + 3])
                x3, y3 = float(tokens[i + 4]), float(tokens[i + 5])
                p0 = last_pt
                p1, p2, p3 = (x1, y1), (x2, y2), (x3, y3)
                curr_cmds.append(('b', p0, p1, p2, p3))
                last_pt = p3
                i += 6
            else:
                i += 1
        except Exception:
            i += 1
    _finalize_contour(curr_cmds)
    return contours


def _distort_get_bezier_stats(bez_list):
    """Compute signed area, bbox centre, and bounding box of a Bezier contour."""
    pts = []
    for b in bez_list:
        if b[0] == 'm':
            pts.append(b[1])
        elif b[0] == 'b':
            p0, p1, p2, p3 = b[1], b[2], b[3], b[4]
            for step in range(1, 9):
                u = step / 8.0
                u2 = u * u
                u3 = u2 * u
                inv = 1.0 - u
                inv2 = inv * inv
                inv3 = inv2 * inv
                x = inv3 * p0[0] + 3.0 * inv2 * u * p1[0] + 3.0 * inv * u2 * p2[0] + u3 * p3[0]
                y = inv3 * p0[1] + 3.0 * inv2 * u * p1[1] + 3.0 * inv * u2 * p2[1] + u3 * p3[1]
                pts.append((x, y))
    n_pts = len(pts)
    if n_pts < 3:
        return 0.0, (0.0, 0.0), (0.0, 0.0, 0.0, 0.0)
    area = sum(pts[k][0] * pts[(k + 1) % n_pts][1] - pts[(k + 1) % n_pts][0] * pts[k][1] for k in range(n_pts)) / 2.0
    min_x = min(p[0] for p in pts)
    max_x = max(p[0] for p in pts)
    min_y = min(p[1] for p in pts)
    max_y = max(p[1] for p in pts)
    cx = (min_x + max_x) / 2.0
    cy = (min_y + max_y) / 2.0
    return area, (cx, cy), (min_x, max_x, min_y, max_y)


def _distort_ensure_bezier_winding(bez_list, should_be_cw):
    """Orient a Bezier contour clockwise (outer) or counter-clockwise (hole)."""
    area, _, _ = _distort_get_bezier_stats(bez_list)
    is_cw = area > 0
    if is_cw != should_be_cw:
        beziers_only = [b for b in bez_list if b[0] == 'b']
        rev_b = []
        for b in reversed(beziers_only):
            rev_b.append(('b', b[4], b[3], b[2], b[1]))
        start_pt = rev_b[0][1] if rev_b else (0.0, 0.0)
        return [('m', start_pt)] + rev_b
    return bez_list


def _distort_bezier_len(p0, p1, p2, p3):
    """Approximate arc length of a cubic Bezier segment."""
    chord = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
    poly = (
        math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        + math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        + math.hypot(p3[0] - p2[0], p3[1] - p2[1])
    )
    return (chord + poly) / 2.0


def _distort_split_bezier(p0, p1, p2, p3, u=0.5):
    """Subdivide a cubic Bezier segment at parameter u via De Casteljau."""
    p01 = (p0[0] + (p1[0] - p0[0]) * u, p0[1] + (p1[1] - p0[1]) * u)
    p12 = (p1[0] + (p2[0] - p1[0]) * u, p1[1] + (p2[1] - p1[1]) * u)
    p23 = (p2[0] + (p3[0] - p2[0]) * u, p2[1] + (p3[1] - p2[1]) * u)
    p012 = (p01[0] + (p12[0] - p01[0]) * u, p01[1] + (p12[1] - p01[1]) * u)
    p123 = (p12[0] + (p23[0] - p12[0]) * u, p12[1] + (p23[1] - p12[1]) * u)
    p0123 = (p012[0] + (p123[0] - p012[0]) * u, p012[1] + (p123[1] - p012[1]) * u)
    return ('b', p0, p01, p012, p0123), ('b', p0123, p123, p23, p3)


def _distort_equalize_beziers(bez_cmds, target_count):
    """Subdivide longest Bezier segments until contour has target_count segments."""
    res = [b for b in bez_cmds if b[0] == 'b']
    if not res:
        return []
    while len(res) < target_count:
        longest_idx = 0
        max_l = -1.0
        for idx, b in enumerate(res):
            seg_l = _distort_bezier_len(b[1], b[2], b[3], b[4])
            if seg_l > max_l:
                max_l = seg_l
                longest_idx = idx
        b = res[longest_idx]
        b1, b2 = _distort_split_bezier(b[1], b[2], b[3], b[4], 0.5)
        res = res[:longest_idx] + [b1, b2] + res[longest_idx + 1:]
    return res


def _distort_align_bezier_phase(bA, bB):
    """Find cyclic shift of bB minimising squared vertex distance to bA."""
    m_cnt = len(bA)
    if m_cnt < 2:
        return bA, bB
    best_dist = float('inf')
    best_shift = 0
    step_coarse = max(1, m_cnt // 16)
    for shift in range(0, m_cnt, step_coarse):
        cand = bB[shift:] + bB[:shift]
        d = sum((bA[k][1][0] - cand[k][1][0]) ** 2 + (bA[k][1][1] - cand[k][1][1]) ** 2 for k in range(0, m_cnt, max(1, m_cnt // 8)))
        if d < best_dist:
            best_dist = d
            best_shift = shift

    fine_start = max(0, best_shift - step_coarse * 2)
    fine_end = min(m_cnt, best_shift + step_coarse * 2 + 1)
    best_dist = float('inf')
    best_B = bB
    for shift in range(fine_start, fine_end):
        cand = bB[shift:] + bB[:shift]
        d = sum((bA[k][1][0] - cand[k][1][0]) ** 2 + (bA[k][1][1] - cand[k][1][1]) ** 2 for k in range(m_cnt))
        if d < best_dist:
            best_dist = d
            best_B = cand
    return bA, best_B


def _distort_group_bezier_islands(raw_beziers):
    """Group Bezier contours into outer islands with their enclosed holes."""
    data = []
    for b_list in raw_beziers:
        area, center, bbox = _distort_get_bezier_stats(b_list)
        data.append({'beziers': b_list, 'area': area, 'center': center, 'bbox': bbox})

    sorted_data = sorted(data, key=lambda c: abs(c['area']), reverse=True)
    outers = []
    holes = []
    for c in sorted_data:
        c_min_x, c_max_x, c_min_y, c_max_y = c['bbox']
        is_hole = False
        for parent in outers:
            p_min_x, p_max_x, p_min_y, p_max_y = parent['bbox']
            if p_min_x - 1.0 <= c_min_x and c_max_x <= p_max_x + 1.0 and p_min_y - 1.0 <= c_min_y and c_max_y <= p_max_y + 1.0:
                is_hole = True
                break
        if is_hole:
            holes.append(c)
        else:
            outers.append(c)

    outers.sort(key=lambda o: o['bbox'][0])

    islands = [{'outer': o, 'holes': []} for o in outers]
    for h in holes:
        h_cx, h_cy = h['center']
        best_isl = None
        for isl in islands:
            o_min_x, o_max_x, o_min_y, o_max_y = isl['outer']['bbox']
            if o_min_x - 3.0 <= h_cx <= o_max_x + 3.0 and o_min_y - 3.0 <= h_cy <= o_max_y + 3.0:
                best_isl = isl
                break
        if best_isl:
            best_isl['holes'].append(h)
        elif islands:
            islands[-1]['holes'].append(h)
    return islands


def _distort_closest_point_on_outline(isl, target_center):
    """Return the vertex on an island outer contour closest to target_center."""
    best_pt = None
    best_d = float('inf')
    for b in isl['outer']['beziers']:
        if b[0] == 'm':
            pt = b[1]
        elif b[0] == 'b':
            pt = b[4]
        else:
            continue
        d = (pt[0] - target_center[0]) ** 2 + (pt[1] - target_center[1]) ** 2
        if d < best_d:
            best_d = d
            best_pt = pt
    return best_pt if best_pt is not None else isl['outer']['center']


def _distort_beziers_to_assdraw(raw_contours):
    """Serialise a list of sparse Bezier contours back to an ASSDraw string."""
    parts = []
    for cnt in raw_contours:
        for cmd in cnt:
            if cmd[0] == 'm':
                parts.append(f"m {cmd[1][0]:.3f} {cmd[1][1]:.3f}")
            elif cmd[0] == 'b':
                _, _, p1, p2, p3 = cmd
                parts.append(f"b {p1[0]:.3f} {p1[1]:.3f} {p2[0]:.3f} {p2[1]:.3f} {p3[0]:.3f} {p3[1]:.3f}")
    return " ".join(parts)


def _distort_append_island_pair(pairs, isl_A, isl_B):
    """Append equalised outer and hole Bezier pairs between two matched islands."""
    oA_b = _distort_ensure_bezier_winding(isl_A['outer']['beziers'], should_be_cw=True)
    oB_b = _distort_ensure_bezier_winding(isl_B['outer']['beziers'], should_be_cw=True)
    m_o = max(len([b for b in oA_b if b[0] == 'b']), len([b for b in oB_b if b[0] == 'b']))
    if m_o > 0:
        eq_oA = _distort_equalize_beziers(oA_b, m_o)
        eq_oB = _distort_equalize_beziers(oB_b, m_o)
        eq_oA, eq_oB = _distort_align_bezier_phase(eq_oA, eq_oB)
        pairs.append(('normal', True, eq_oA, eq_oB))

    holes_A = isl_A['holes']
    holes_B = isl_B['holes']
    num_h = max(len(holes_A), len(holes_B))
    for h_idx in range(num_h):
        if h_idx < len(holes_A) and h_idx < len(holes_B):
            hA_b = _distort_ensure_bezier_winding(holes_A[h_idx]['beziers'], should_be_cw=False)
            hB_b = _distort_ensure_bezier_winding(holes_B[h_idx]['beziers'], should_be_cw=False)
            m_h = max(len([b for b in hA_b if b[0] == 'b']), len([b for b in hB_b if b[0] == 'b']))
            if m_h > 0:
                eq_hA = _distort_equalize_beziers(hA_b, m_h)
                eq_hB = _distort_equalize_beziers(hB_b, m_h)
                eq_hA, eq_hB = _distort_align_bezier_phase(eq_hA, eq_hB)
                pairs.append(('normal', False, eq_hA, eq_hB))
        elif h_idx < len(holes_A):
            hA_b = _distort_ensure_bezier_winding(holes_A[h_idx]['beziers'], should_be_cw=False)
            cx_hA, cy_hA = holes_A[h_idx]['center']
            dest_pt = _distort_closest_point_on_outline(isl_B, (cx_hA, cy_hA))
            eq_hA = [b for b in hA_b if b[0] == 'b']
            if eq_hA:
                coll_B = [('b', dest_pt, dest_pt, dest_pt, dest_pt) for _ in range(len(eq_hA))]
                pairs.append(('collapsing_hole', False, eq_hA, coll_B))
        else:
            hB_b = _distort_ensure_bezier_winding(holes_B[h_idx]['beziers'], should_be_cw=False)
            cx_hB, cy_hB = holes_B[h_idx]['center']
            origin_pt = _distort_closest_point_on_outline(isl_A, (cx_hB, cy_hB))
            eq_hB = [b for b in hB_b if b[0] == 'b']
            if eq_hB:
                coll_A = [('b', origin_pt, origin_pt, origin_pt, origin_pt) for _ in range(len(eq_hB))]
                pairs.append(('emerging_hole', False, coll_A, eq_hB))


def _distort_eval_cached_pairs(cached_data, drawing, t_val, s_px, energy_val, anchor, context):
    """Interpolate cached Bezier pairs at factor t_val and serialise to ASSDraw."""
    bbox_A = cached_data.get('bbox_A')
    bbox_B = cached_data.get('bbox_B')
    if bbox_A and bbox_B:
        cxA_c, cyA_c, wA_c, hA_c = bbox_A
        cxB_c, cyB_c, wB_c, hB_c = bbox_B
        cur_w = wA_c * (1.0 - t_val) + wB_c * t_val
        cur_h = hA_c * (1.0 - t_val) + hB_c * t_val
        cur_cx = cxA_c * (1.0 - t_val) + cxB_c * t_val
        cur_cy = cyA_c * (1.0 - t_val) + cyB_c * t_val
        scale_t_x = (cur_w / wA_c) if wA_c > 0.001 else 1.0
        scale_t_y = (cur_h / hA_c) if hA_c > 0.001 else 1.0

        def to_dyn_bbox(pt):
            return (cur_cx + (pt[0] - cxA_c) * scale_t_x, cur_cy + (pt[1] - cyA_c) * scale_t_y)
    else:
        def to_dyn_bbox(pt):
            return pt

    min_x, max_x = float('inf'), float('-inf')
    min_y, max_y = float('inf'), float('-inf')
    active_pairs = []
    has_pts = False

    for pair_type, is_outer, bA, bB in cached_data['pairs']:
        if 'collapsing' in pair_type and t_val >= 0.999:
            continue
        if 'emerging' in pair_type and t_val <= 0.001:
            continue
        m_len = min(len(bA), len(bB))
        if m_len == 0:
            continue
        p0_A = bA[0][1]
        p0_B = bB[0][1]
        p0_x = p0_A[0] * (1.0 - t_val) + p0_B[0] * t_val
        p0_y = p0_A[1] * (1.0 - t_val) + p0_B[1] * t_val
        p0_mapped = to_dyn_bbox((p0_x, p0_y))

        has_pts = True
        px0, py0 = p0_mapped
        if px0 < min_x: min_x = px0
        if px0 > max_x: max_x = px0
        if py0 < min_y: min_y = py0
        if py0 > max_y: max_y = py0

        wave_t = math.sin(math.pi * t_val) if (0.0 < t_val < 1.0) else 0.0

        segs = []
        for k in range(m_len):
            segA, segB = bA[k], bB[k]
            p1_raw_x = segA[2][0] * (1.0 - t_val) + segB[2][0] * t_val
            p1_raw_y = segA[2][1] * (1.0 - t_val) + segB[2][1] * t_val
            p2_raw_x = segA[3][0] * (1.0 - t_val) + segB[3][0] * t_val
            p2_raw_y = segA[3][1] * (1.0 - t_val) + segB[3][1] * t_val
            p3_raw_x = segA[4][0] * (1.0 - t_val) + segB[4][0] * t_val
            p3_raw_y = segA[4][1] * (1.0 - t_val) + segB[4][1] * t_val

            if wave_t > 0.0 and energy_val > 0.0:
                p0_seg_x = segA[1][0] * (1.0 - t_val) + segB[1][0] * t_val
                p0_seg_y = segA[1][1] * (1.0 - t_val) + segB[1][1] * t_val
                dx = p3_raw_x - p0_seg_x
                dy = p3_raw_y - p0_seg_y
                chord_l = math.hypot(dx, dy)
                if chord_l > 0.01:
                    nx = -dy / chord_l
                    ny = dx / chord_l
                    h1_x = p1_raw_x - p0_seg_x
                    h1_y = p1_raw_y - p0_seg_y
                    h2_x = p2_raw_x - p3_raw_x
                    h2_y = p2_raw_y - p3_raw_y

                    swell_norm = wave_t * energy_val * min(chord_l * 0.25, 25.0)
                    handle_scale = 1.0 + wave_t * energy_val * 0.35

                    p1_raw_x = p0_seg_x + h1_x * handle_scale + nx * swell_norm
                    p1_raw_y = p0_seg_y + h1_y * handle_scale + ny * swell_norm
                    p2_raw_x = p3_raw_x + h2_x * handle_scale + nx * swell_norm
                    p2_raw_y = p3_raw_y + h2_y * handle_scale + ny * swell_norm

            p1_m = to_dyn_bbox((p1_raw_x, p1_raw_y))
            p2_m = to_dyn_bbox((p2_raw_x, p2_raw_y))
            p3_m = to_dyn_bbox((p3_raw_x, p3_raw_y))

            for pmx, pmy in (p1_m, p2_m, p3_m):
                if pmx < min_x: min_x = pmx
                if pmx > max_x: max_x = pmx
                if pmy < min_y: min_y = pmy
                if pmy > max_y: max_y = pmy

            segs.append(('b', p0_mapped, p1_m, p2_m, p3_m))
            p0_mapped = p3_m
        active_pairs.append(segs)

    if not has_pts:
        return drawing

    n_min_x, n_max_x = min_x, max_x
    n_min_y, n_max_y = min_y, max_y
    n_cx = (n_min_x + n_max_x) / 2.0
    n_cy = (n_min_y + n_max_y) / 2.0

    anchor_str = str(anchor or "center").strip().lower()
    if anchor_str == "origin":
        off_x, off_y = -n_min_x, -n_min_y
    elif anchor_str == "absolute":
        pos_x, pos_y = 0.0, 0.0
        if isinstance(context, dict):
            unit = context.get('syl') or context.get('char') or context.get('word') or context.get('line') or context.get('active_unit')
            try:
                pos_x = float(context.get('fx_pos_x', getattr(unit, 'x', getattr(unit, 'center', getattr(context.get('line', None), 'x', 0.0)))))
            except Exception:
                pos_x = 0.0
            try:
                pos_y = float(context.get('fx_pos_y', getattr(unit, 'y', getattr(unit, 'middle', getattr(context.get('line', None), 'y', 0.0)))))
            except Exception:
                pos_y = 0.0
        off_x, off_y = pos_x, pos_y
    else:
        off_x, off_y = -n_cx, -n_cy

    def fmt_num(v):
        iv = int(v)
        return iv if v == iv else round(v, 2)

    out_parts = []
    if s_px > 0.05:
        for segs in active_pairs:
            if not segs:
                continue
            p0 = segs[0][1]
            out_parts.append(f'm {fmt_num(p0[0] + off_x)} {fmt_num(p0[1] + off_y)}')
            for seg in segs:
                p0, p1, p2, p3 = seg[1], seg[2], seg[3], seg[4]
                chord = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
                poly = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) + math.hypot(p2[0] - p1[0], p2[1] - p1[1]) + math.hypot(p3[0] - p2[0], p3[1] - p2[1])
                approx_l = (chord + poly) / 2.0
                steps = max(1, int(round(approx_l / s_px)))
                for s in range(1, steps + 1):
                    u = s / float(steps)
                    um = 1.0 - u
                    bx = um ** 3 * p0[0] + 3 * um ** 2 * u * p1[0] + 3 * um * u ** 2 * p2[0] + u ** 3 * p3[0]
                    by = um ** 3 * p0[1] + 3 * um ** 2 * u * p1[1] + 3 * um * u ** 2 * p2[1] + u ** 3 * p3[1]
                    out_parts.append(f'l {fmt_num(bx + off_x)} {fmt_num(by + off_y)}')
    else:
        for segs in active_pairs:
            if not segs:
                continue
            p0 = segs[0][1]
            out_parts.append(f'm {fmt_num(p0[0] + off_x)} {fmt_num(p0[1] + off_y)}')
            for seg in segs:
                _, p0, p1, p2, p3 = seg
                out_parts.append(f'b {fmt_num(p1[0] + off_x)} {fmt_num(p1[1] + off_y)} {fmt_num(p2[0] + off_x)} {fmt_num(p2[1] + off_y)} {fmt_num(p3[0] + off_x)} {fmt_num(p3[1] + off_y)}')

    return ' '.join(out_parts) + ' '


def _shape_distort_partition(
    drawing,
    target_shape="",
    t=1.0,
    step_px=0.0,
    anchor="center",
    energy=0.35,
    cut_mode="voronoi_seeded",
    split_side="auto",
    cut_size_x=0.0,
    cut_size_y=0.0,
    cut_pattern_shape="",
    interp_mode="linear",
    context=None,
    **kwargs
):
    """Bidirectional multi-engine partition morphing (Shape/Transform distort3).

    Partitions the shape with fewer islands (or the explicitly requested side) into N
    complementary fragments matching the islands of the opposite shape, using either
    exact centroid-seeded Voronoi clipping (`voronoi_seeded`) or any of the 23 procedural
    mesh generators from `ClipperEngine.slice_grid`.

    Args:
        drawing: Source ASSDraw vector string.
        target_shape: Target ASSDraw vector string.
        t: Morph progression factor in [0.0, 1.0].
        step_px: Equidistant arc-length resampling step in pixels (0.0 for analytical Beziers).
        anchor: Spatial anchor reference ('center', 'origin', 'relative', 'absolute').
        energy: Intermediate elastic wave amplitude during 0 < t < 1.
        cut_mode: Partitioning engine ('voronoi_seeded' or any Slicer engine mode).
        split_side: Which shape to partition ('auto', 'target', or 'source').
        context: Node evaluation context dictionary.

    Returns:
        str: Morphed ASSDraw vector string.
    """
    if not drawing or not isinstance(drawing, str):
        return ""
    if not target_shape or not isinstance(target_shape, str) or not target_shape.strip():
        return drawing

    from domain.node_engine import _eval_num_expr
    try:
        if isinstance(t, (int, float)):
            t_val = float(t)
        elif t is not None and str(t).strip() != "":
            t_val = float(_eval_num_expr(t, context, 1.0))
        else:
            t_val = 1.0
    except Exception:
        t_val = 1.0
    t_val = max(0.0, min(1.0, t_val))

    try:
        if isinstance(step_px, (int, float)):
            s_px = float(step_px)
        elif step_px is not None and str(step_px).strip() != "":
            s_px = float(_eval_num_expr(step_px, context, 0.0))
        else:
            s_px = 0.0
    except Exception:
        s_px = 0.0

    try:
        if isinstance(energy, (int, float)):
            energy_val = float(energy)
        elif energy is not None and str(energy).strip() != "":
            energy_val = float(_eval_num_expr(energy, context, 0.35))
        else:
            energy_val = 0.35
    except Exception:
        energy_val = 0.35
    energy_val = max(0.0, min(2.0, energy_val))

    cut_mode_norm = str(cut_mode or "voronoi_seeded").strip().lower() or "voronoi_seeded"
    split_side_norm = str(split_side or "auto").strip().lower() or "auto"
    if split_side_norm not in ("auto", "target", "source"):
        split_side_norm = "auto"

    try:
        csx_val = float(_eval_num_expr(cut_size_x, context, 0.0)) if (cut_size_x is not None and str(cut_size_x).strip() != "") else 0.0
    except Exception:
        csx_val = 0.0
    try:
        csy_val = float(_eval_num_expr(cut_size_y, context, 0.0)) if (cut_size_y is not None and str(cut_size_y).strip() != "") else 0.0
    except Exception:
        csy_val = 0.0
    csx_val = max(0.0, csx_val)
    csy_val = max(0.0, csy_val)
    pat_str = str(cut_pattern_shape or "").strip()

    cache_key = ("distort3", drawing, target_shape, s_px, cut_mode_norm, split_side_norm, round(csx_val, 4), round(csy_val, 4), pat_str)
    cached_data = _distort_cache_get(cache_key)

    if cached_data is None:
        raw_A = _distort_parse_ass_sparse_beziers(drawing)
        raw_B = _distort_parse_ass_sparse_beziers(target_shape)
        if not raw_A or not raw_B:
            return drawing

        all_pts_A = [p for cnt in raw_A for b in cnt if b[0] == 'b' for p in (b[1], b[4])]
        all_pts_B = [p for cnt in raw_B for b in cnt if b[0] == 'b' for p in (b[1], b[4])]
        if not all_pts_A or not all_pts_B:
            return drawing

        min_xA, max_xA = min(p[0] for p in all_pts_A), max(p[0] for p in all_pts_A)
        min_yA, max_yA = min(p[1] for p in all_pts_A), max(p[1] for p in all_pts_A)
        wA, hA = max(1.0, max_xA - min_xA), max(1.0, max_yA - min_yA)
        cxA, cyA = (min_xA + max_xA) / 2.0, (min_yA + max_yA) / 2.0

        min_xB, max_xB = min(p[0] for p in all_pts_B), max(p[0] for p in all_pts_B)
        min_yB, max_yB = min(p[1] for p in all_pts_B), max(p[1] for p in all_pts_B)
        wB, hB = max(1.0, max_xB - min_xB), max(1.0, max_yB - min_yB)
        cxB, cyB = (min_xB + max_xB) / 2.0, (min_yB + max_yB) / 2.0

        scale_x = wA / wB
        scale_y = hA / hB

        def transform_b_list(b_list):
            res = []
            for b in b_list:
                if b[0] == 'm':
                    res.append(('m', (cxA + (b[1][0] - cxB) * scale_x, cyA + (b[1][1] - cyB) * scale_y)))
                elif b[0] == 'b':
                    res.append((
                        'b',
                        (cxA + (b[1][0] - cxB) * scale_x, cyA + (b[1][1] - cyB) * scale_y),
                        (cxA + (b[2][0] - cxB) * scale_x, cyA + (b[2][1] - cyB) * scale_y),
                        (cxA + (b[3][0] - cxB) * scale_x, cyA + (b[3][1] - cyB) * scale_y),
                        (cxA + (b[4][0] - cxB) * scale_x, cyA + (b[4][1] - cyB) * scale_y),
                    ))
            return res

        scaled_raw_B = [transform_b_list(b_list) for b_list in raw_B]
        islands_A = _distort_group_bezier_islands(raw_A)
        islands_B = _distort_group_bezier_islands(scaled_raw_B)

        nA = len(islands_A)
        nB = len(islands_B)
        if nA == 0 or nB == 0:
            return drawing

        if nA == 1 and nB == 1:
            return _shape_distort(
                drawing,
                target_shape=target_shape,
                t=t_val,
                step_px=s_px,
                anchor=anchor,
                energy=energy_val,
                interp_mode=interp_mode,
                context=context,
            )

        if split_side_norm == "target" and nA > 1:
            effective_side = "target"
        elif split_side_norm == "source" and nB > 1:
            effective_side = "source"
        elif nA > nB:
            effective_side = "target"
        elif nB > nA:
            effective_side = "source"
        else:
            effective_side = "match_only"

        def match_centroids_greedy(centers_1, centers_2):
            """Match two equal-sized centroid sets greedily by ascending Euclidean distance."""
            cand = []
            for i1, c1 in enumerate(centers_1):
                for i2, c2 in enumerate(centers_2):
                    d2 = (c1[0] - c2[0]) ** 2 + (c1[1] - c2[1]) ** 2
                    cand.append((d2, i1, i2))
            cand.sort(key=lambda item: item[0])
            used_1 = set()
            used_2 = set()
            matched = []
            for _, i1, i2 in cand:
                if i1 not in used_1 and i2 not in used_2:
                    used_1.add(i1)
                    used_2.add(i2)
                    matched.append((i1, i2))
            return matched

        def partition_with_engine(shape_str_norm, seed_centers):
            """Cut shape_str_norm into len(seed_centers) regions using cut_mode_norm."""
            from domain.clipper_engine import ClipperEngine
            n_seeds = len(seed_centers)
            if cut_mode_norm == "voronoi_seeded":
                return ClipperEngine.partition_shape_by_seeds(shape_str_norm, seed_centers)

            if cut_mode_norm == "path_segments":
                target_segs = max(1, int(round(csx_val))) if csx_val > 0.0 else n_seeds
                seg_pieces = ClipperEngine.partition_shape_path_segments(
                    shape_str_norm,
                    num_segments=target_segs,
                    gap_px=csy_val,
                )
                if not seg_pieces:
                    return ClipperEngine.partition_shape_by_seeds(shape_str_norm, seed_centers)
                if len(seg_pieces) == n_seeds and csx_val <= 0.0:
                    # Match geodesic segments to seeds by spatial proximity.
                    seg_centers = []
                    for sp in seg_pieces:
                        sb = _distort_parse_ass_sparse_beziers(sp)
                        si = _distort_group_bezier_islands(sb)
                        seg_centers.append(si[0]['outer']['center'] if si else (0.0, 0.0))
                    out_ordered = [""] * n_seeds
                    for s_i, p_i in match_centroids_greedy(seed_centers, seg_centers):
                        out_ordered[s_i] = seg_pieces[p_i]
                    return out_ordered
                pieces = []
                for sp in seg_pieces:
                    sb = _distort_parse_ass_sparse_beziers(sp)
                    si = _distort_group_bezier_islands(sb)
                    ctr = si[0]['outer']['center'] if si else (0.0, 0.0)
                    pieces.append({"code": sp, "cx": ctr[0], "cy": ctr[1]})
            else:
                pieces = []
                has_explicit_size = (csx_val > 0.0 or csy_val > 0.0)
                if has_explicit_size:
                    if cut_mode_norm in ("grid", "web"):
                        cols_exp = max(1, int(round(csx_val))) if csx_val > 0.0 else 2
                        rows_exp = max(1, int(round(csy_val))) if csy_val > 0.0 else (3 if cut_mode_norm == "web" else 2)
                        cand_pieces = ClipperEngine.slice_grid(
                            shape_str_norm,
                            cols=cols_exp,
                            rows=rows_exp,
                            size_x=csx_val,
                            size_y=csy_val,
                            engine_mode=cut_mode_norm,
                            order="79",
                            pattern_shape=pat_str,
                        )
                    else:
                        cand_pieces = ClipperEngine.slice_grid(
                            shape_str_norm,
                            size_x=csx_val,
                            size_y=csy_val,
                            engine_mode=cut_mode_norm,
                            order="79",
                            pattern_shape=pat_str,
                        )
                    pieces = [p for p in (cand_pieces or []) if p.get("code")]
                else:
                    aspect = wA / max(1.0, hA)
                    base_cols = max(1, int(round(math.sqrt(n_seeds * aspect))))
                    base_rows = max(1, int(math.ceil(n_seeds / float(base_cols))))
                    for mult in (1.0, 1.5, 2.0, 3.0):
                        cols_try = max(1, int(round(base_cols * mult)))
                        rows_try = max(1, int(round(base_rows * mult)))
                        if cols_try * rows_try < n_seeds:
                            rows_try = max(rows_try, int(math.ceil(n_seeds / float(cols_try))))
                        cand_pieces = ClipperEngine.slice_grid(
                            shape_str_norm,
                            cols=cols_try,
                            rows=rows_try,
                            engine_mode=cut_mode_norm,
                            order="79",
                            pattern_shape=pat_str,
                        )
                        valid_pieces = [p for p in (cand_pieces or []) if p.get("code")]
                        if len(valid_pieces) > len(pieces):
                            pieces = valid_pieces
                        if len(pieces) >= n_seeds:
                            break

            if not pieces:
                return ClipperEngine.partition_shape_by_seeds(shape_str_norm, seed_centers)

            m_cells = len(pieces)
            cell_centers = [(float(p.get("cx", 0.0)), float(p.get("cy", 0.0))) for p in pieces]
            assigned_buckets = [[] for _ in range(n_seeds)]

            # Step 1: Assign closest unique cell to each seed (up to min(m_cells, n_seeds)).
            dist_pairs = []
            for s_idx, sc in enumerate(seed_centers):
                for c_idx, cc in enumerate(cell_centers):
                    d2 = (sc[0] - cc[0]) ** 2 + (sc[1] - cc[1]) ** 2
                    dist_pairs.append((d2, s_idx, c_idx))
            dist_pairs.sort(key=lambda item: item[0])
            used_seeds = set()
            used_cells = set()
            for _, s_idx, c_idx in dist_pairs:
                if s_idx not in used_seeds and c_idx not in used_cells:
                    used_seeds.add(s_idx)
                    used_cells.add(c_idx)
                    assigned_buckets[s_idx].append(pieces[c_idx]["code"])

            # Step 2: Merge any leftover cells (M > N) into their nearest seed bucket.
            for c_idx in range(m_cells):
                if c_idx in used_cells:
                    continue
                cc = cell_centers[c_idx]
                best_s = min(
                    range(n_seeds),
                    key=lambda si: (seed_centers[si][0] - cc[0]) ** 2 + (seed_centers[si][1] - cc[1]) ** 2,
                )
                assigned_buckets[best_s].append(pieces[c_idx]["code"])

            # Step 3: If M < N, assign each unassigned seed its nearest existing cell.
            for s_idx in range(n_seeds):
                if not assigned_buckets[s_idx]:
                    sc = seed_centers[s_idx]
                    best_c = min(
                        range(m_cells),
                        key=lambda ci: (cell_centers[ci][0] - sc[0]) ** 2 + (cell_centers[ci][1] - sc[1]) ** 2,
                    )
                    assigned_buckets[s_idx].append(pieces[best_c]["code"])

            merged = []
            for bucket in assigned_buckets:
                if len(bucket) == 1:
                    merged.append(bucket[0])
                elif len(bucket) > 1:
                    merged_str = ClipperEngine.merge_multiple_shapes(bucket)
                    merged.append(merged_str if merged_str else " ".join(bucket))
                else:
                    merged.append("")
            return merged

        pairs = []
        if effective_side == "match_only":
            centers_A = [isl['outer']['center'] for isl in islands_A]
            centers_B = [isl['outer']['center'] for isl in islands_B]
            for i_A, j_B in match_centroids_greedy(centers_A, centers_B):
                _distort_append_island_pair(pairs, islands_A[i_A], islands_B[j_B])
        else:
            cutting_target = (effective_side == "target")
            seed_islands = islands_A if cutting_target else islands_B
            cut_raw = scaled_raw_B if cutting_target else raw_A
            cut_islands_ref = islands_B if cutting_target else islands_A

            shape_to_cut_str = _distort_beziers_to_assdraw(cut_raw)
            seed_centers = [isl['outer']['center'] for isl in seed_islands]
            part_strings = partition_with_engine(shape_to_cut_str, seed_centers)

            for s_idx, seed_isl in enumerate(seed_islands):
                part_str = part_strings[s_idx] if s_idx < len(part_strings) else ""
                part_beziers = _distort_parse_ass_sparse_beziers(part_str) if part_str else []
                part_islands = _distort_group_bezier_islands(part_beziers) if part_beziers else []

                if not part_islands:
                    # Graceful collapse/emergence toward nearest contour vertex of the cut shape.
                    s_cx, s_cy = seed_isl['outer']['center']
                    nearest_ref = min(
                        cut_islands_ref,
                        key=lambda ri: (ri['outer']['center'][0] - s_cx) ** 2 + (ri['outer']['center'][1] - s_cy) ** 2,
                    )
                    fallback_pt = _distort_closest_point_on_outline(nearest_ref, (s_cx, s_cy))
                    s_outer = _distort_ensure_bezier_winding(seed_isl['outer']['beziers'], should_be_cw=True)
                    eq_s = [b for b in s_outer if b[0] == 'b']
                    if eq_s:
                        coll = [('b', fallback_pt, fallback_pt, fallback_pt, fallback_pt) for _ in range(len(eq_s))]
                        if cutting_target:
                            pairs.append(('collapsing_island', True, eq_s, coll))
                        else:
                            pairs.append(('emerging_island', True, coll, eq_s))
                    continue

                # Largest sub-fragment is paired 1-to-1 with the seed island.
                part_islands.sort(key=lambda pi: abs(pi['outer']['area']), reverse=True)
                primary_part = part_islands[0]
                if cutting_target:
                    _distort_append_island_pair(pairs, seed_isl, primary_part)
                else:
                    _distort_append_island_pair(pairs, primary_part, seed_isl)

                # Any secondary fragments produced in the same cell emerge/collapse from nearest seed edge.
                for extra_part in part_islands[1:]:
                    ex_cx, ex_cy = extra_part['outer']['center']
                    anchor_pt = _distort_closest_point_on_outline(seed_isl, (ex_cx, ex_cy))
                    ex_outer = _distort_ensure_bezier_winding(extra_part['outer']['beziers'], should_be_cw=True)
                    eq_ex = [b for b in ex_outer if b[0] == 'b']
                    if eq_ex:
                        coll_ex = [('b', anchor_pt, anchor_pt, anchor_pt, anchor_pt) for _ in range(len(eq_ex))]
                        if cutting_target:
                            pairs.append(('emerging_island', True, coll_ex, eq_ex))
                        else:
                            pairs.append(('collapsing_island', True, eq_ex, coll_ex))
                    for ex_hole in extra_part.get('holes', []):
                        h_b = _distort_ensure_bezier_winding(ex_hole['beziers'], should_be_cw=False)
                        eq_h = [b for b in h_b if b[0] == 'b']
                        if eq_h:
                            coll_h = [('b', anchor_pt, anchor_pt, anchor_pt, anchor_pt) for _ in range(len(eq_h))]
                            if cutting_target:
                                pairs.append(('emerging_hole', False, coll_h, eq_h))
                            else:
                                pairs.append(('collapsing_hole', False, eq_h, coll_h))

        cached_data = {
            'pairs': pairs,
            's_px': s_px,
            'bbox_A': (cxA, cyA, wA, hA),
            'bbox_B': (cxB, cyB, wB, hB),
            'is_partition': True,
        }
        _distort_cache_put(cache_key, cached_data)

    from domain.distort_interpolators import normalize_interp_mode, eval_distort_mode
    interp_mode_norm = normalize_interp_mode(interp_mode)
    if interp_mode_norm != "linear":
        return eval_distort_mode(interp_mode_norm, cache_key, cached_data, drawing, t_val, s_px, energy_val, anchor, context)
    return _distort_eval_cached_pairs(cached_data, drawing, t_val, s_px, energy_val, anchor, context)


def _shape_distort(drawing, target_shape="", t=1.0, step_px=0.0, anchor="center", energy=0.35, interp_mode="linear", context=None, **kwargs):
    """
    Deforms an ASS vector drawing toward the morphological contour of a target shape (vector morphing).

    Modes of interpolation:
    - Analytical C1 morphing (step_px == 0.0): Preserves native cubic Bézier segments ('b') and lines ('l'),
      matching segments proportionally across contours while modulating control point handles.
    - Arc-length resampled morphing (step_px >= 0.5): Discretises both shapes into dense polylines
      with equidistant point spacing according to step_px, guaranteeing smooth transitions between
      shapes with differing topologies or vertex counts.
    - Multi-contour topology handling: Supports hierarchical contour islands with proportional mapping
      (handling mitosis 1-to-many and fusion many-to-1).
    - Fluid elastic wave modulation: During intermediate phases (0.0 < t < 1.0), Bézier tangent handles
      modulate an elastic fluid displacement wave proportional to the energy parameter.

    Args:
        drawing (str | Any): Source ASS vector drawing string.
        target_shape (str | Any): Target ASS vector drawing string to morph into.
        t (float | str): Morphing progression factor in [0.0, 1.0].
        step_px (float | str): Discretisation step size in pixels (0.0 for analytical, >= 0.5 for resampled).
        anchor (str): Spatial anchor reference ('center', 'origin', 'relative', 'absolute').
        energy (float | str): Fluid elastic perturbation wave intensity during intermediate morphing.
        context (dict, optional): Node evaluation context containing active line/syllable metrics.

    Returns:
        str: Morphed ASS vector drawing string.
    """
    if not drawing or not isinstance(drawing, str):
        return ""

    if not target_shape or not isinstance(target_shape, str) or not target_shape.strip():
        return drawing

    from domain.node_engine import _eval_num_expr
    try:
        if isinstance(t, (int, float)):
            t_val = float(t)
        elif t is not None and str(t).strip() != "":
            t_val = float(_eval_num_expr(t, context, 1.0))
        else:
            t_val = 1.0
    except Exception:
        t_val = 1.0

    t_val = max(0.0, min(1.0, t_val))

    try:
        if isinstance(step_px, (int, float)):
            s_px = float(step_px)
        elif step_px is not None and str(step_px).strip() != "":
            s_px = float(_eval_num_expr(step_px, context, 0.0))
        else:
            s_px = 0.0
    except Exception:
        s_px = 0.0

    try:
        e_in = energy if energy is not None else kwargs.get("energy", kwargs.get("fluidez", kwargs.get("fluidity", 0.35)))
        if isinstance(e_in, (int, float)):
            energy_val = float(e_in)
        elif e_in is not None and str(e_in).strip() != "":
            energy_val = float(_eval_num_expr(e_in, context, 0.35))
        else:
            energy_val = 0.35
    except Exception:
        energy_val = 0.35

    energy_val = max(0.0, min(2.0, energy_val))

    anchor_str = str(anchor or "center").strip().lower()

    cache_key = (drawing, target_shape, s_px)
    cached_data = _distort_cache_get(cache_key)

    if cached_data is None:
        def parse_ass_sparse_beziers(draw_str):
            tokens = draw_str.strip().split()
            contours = []
            curr_cmds = []
            curr_cmd = 'm'
            i = 0
            last_pt = (0.0, 0.0)
            while i < len(tokens):
                tok = tokens[i]
                if tok.isalpha() and tok.lower() in ('m', 'l', 'b', 's', 'p', 'c'):
                    curr_cmd = tok.lower()
                    i += 1
                    if curr_cmd == 'm' and curr_cmds:
                        contours.append(curr_cmds)
                        curr_cmds = []
                    continue
                try:
                    if curr_cmd == 'm':
                        x, y = float(tok), float(tokens[i + 1])
                        last_pt = (x, y)
                        curr_cmds.append(('m', (x, y)))
                        i += 2
                        curr_cmd = 'l'
                    elif curr_cmd == 'l':
                        x, y = float(tok), float(tokens[i + 1])
                        p0, p3 = last_pt, (x, y)
                        p1 = (p0[0] + (p3[0] - p0[0]) / 3.0, p0[1] + (p3[1] - p0[1]) / 3.0)
                        p2 = (p0[0] + 2.0 * (p3[0] - p0[0]) / 3.0, p0[1] + 2.0 * (p3[1] - p0[1]) / 3.0)
                        curr_cmds.append(('b', p0, p1, p2, p3))
                        last_pt = p3
                        i += 2
                    elif curr_cmd == 'b':
                        x1, y1 = float(tokens[i]), float(tokens[i + 1])
                        x2, y2 = float(tokens[i + 2]), float(tokens[i + 3])
                        x3, y3 = float(tokens[i + 4]), float(tokens[i + 5])
                        p0 = last_pt
                        p1, p2, p3 = (x1, y1), (x2, y2), (x3, y3)
                        curr_cmds.append(('b', p0, p1, p2, p3))
                        last_pt = p3
                        i += 6
                    else:
                        i += 1
                except Exception:
                    i += 1
            if curr_cmds:
                contours.append(curr_cmds)
            return contours

        def get_bezier_stats(bez_list):
            pts = []
            for b in bez_list:
                if b[0] == 'm':
                    pts.append(b[1])
                elif b[0] == 'b':
                    p0, p1, p2, p3 = b[1], b[2], b[3], b[4]
                    for step in range(1, 9):
                        u = step / 8.0
                        u2 = u * u
                        u3 = u2 * u
                        inv = 1.0 - u
                        inv2 = inv * inv
                        inv3 = inv2 * inv
                        x = inv3 * p0[0] + 3.0 * inv2 * u * p1[0] + 3.0 * inv * u2 * p2[0] + u3 * p3[0]
                        y = inv3 * p0[1] + 3.0 * inv2 * u * p1[1] + 3.0 * inv * u2 * p2[1] + u3 * p3[1]
                        pts.append((x, y))
            N = len(pts)
            if N < 3:
                return 0.0, (0.0, 0.0), (0.0, 0.0, 0.0, 0.0)
            area = sum(pts[k][0] * pts[(k + 1) % N][1] - pts[(k + 1) % N][0] * pts[k][1] for k in range(N)) / 2.0
            min_x = min(p[0] for p in pts)
            max_x = max(p[0] for p in pts)
            min_y = min(p[1] for p in pts)
            max_y = max(p[1] for p in pts)
            cx = (min_x + max_x) / 2.0
            cy = (min_y + max_y) / 2.0
            return area, (cx, cy), (min_x, max_x, min_y, max_y)

        def ensure_bezier_winding(bez_list, should_be_cw):
            area, _, _ = get_bezier_stats(bez_list)
            is_cw = area > 0
            if is_cw != should_be_cw:
                beziers_only = [b for b in bez_list if b[0] == 'b']
                rev_b = []
                for b in reversed(beziers_only):
                    rev_b.append(('b', b[4], b[3], b[2], b[1]))
                start_pt = rev_b[0][1] if rev_b else (0.0, 0.0)
                return [('m', start_pt)] + rev_b
            return bez_list

        def bezier_len(p0, p1, p2, p3):
            chord = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
            poly = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) + math.hypot(p2[0] - p1[0], p2[1] - p1[1]) + math.hypot(p3[0] - p2[0], p3[1] - p2[1])
            return (chord + poly) / 2.0

        def split_bezier(p0, p1, p2, p3, u=0.5):
            p01 = (p0[0] + (p1[0] - p0[0]) * u, p0[1] + (p1[1] - p0[1]) * u)
            p12 = (p1[0] + (p2[0] - p1[0]) * u, p1[1] + (p2[1] - p1[1]) * u)
            p23 = (p2[0] + (p3[0] - p2[0]) * u, p2[1] + (p3[1] - p2[1]) * u)
            p012 = (p01[0] + (p12[0] - p01[0]) * u, p01[1] + (p12[1] - p01[1]) * u)
            p123 = (p12[0] + (p23[0] - p12[0]) * u, p12[1] + (p23[1] - p12[1]) * u)
            p0123 = (p012[0] + (p123[0] - p012[0]) * u, p012[1] + (p123[1] - p012[1]) * u)
            return ('b', p0, p01, p012, p0123), ('b', p0123, p123, p23, p3)

        def equalize_beziers(bez_cmds, target_count):
            res = [b for b in bez_cmds if b[0] == 'b']
            if not res:
                return []
            while len(res) < target_count:
                longest_idx = 0
                max_l = -1.0
                for idx, b in enumerate(res):
                    l = bezier_len(b[1], b[2], b[3], b[4])
                    if l > max_l:
                        max_l = l
                        longest_idx = idx
                b = res[longest_idx]
                b1, b2 = split_bezier(b[1], b[2], b[3], b[4], 0.5)
                res = res[:longest_idx] + [b1, b2] + res[longest_idx + 1:]
            return res

        def align_bezier_phase_fixed(bA, bB):
            M = len(bA)
            if M < 2:
                return bA, bB
            best_dist = float('inf')
            best_shift = 0
            step_coarse = max(1, M // 16)
            for shift in range(0, M, step_coarse):
                cand = bB[shift:] + bB[:shift]
                d = sum((bA[k][1][0] - cand[k][1][0])**2 + (bA[k][1][1] - cand[k][1][1])**2 for k in range(0, M, max(1, M // 8)))
                if d < best_dist:
                    best_dist = d
                    best_shift = shift

            fine_start = max(0, best_shift - step_coarse * 2)
            fine_end = min(M, best_shift + step_coarse * 2 + 1)
            best_dist = float('inf')
            best_B = bB
            for shift in range(fine_start, fine_end):
                cand = bB[shift:] + bB[:shift]
                d = sum((bA[k][1][0] - cand[k][1][0])**2 + (bA[k][1][1] - cand[k][1][1])**2 for k in range(M))
                if d < best_dist:
                    best_dist = d
                    best_B = cand
            return bA, best_B

        def group_bezier_islands(raw_beziers):
            data = []
            for b_list in raw_beziers:
                area, center, bbox = get_bezier_stats(b_list)
                data.append({'beziers': b_list, 'area': area, 'center': center, 'bbox': bbox})

            sorted_data = sorted(data, key=lambda c: abs(c['area']), reverse=True)
            outers = []
            holes = []
            for c in sorted_data:
                c_min_x, c_max_x, c_min_y, c_max_y = c['bbox']
                is_hole = False
                for parent in outers:
                    p_min_x, p_max_x, p_min_y, p_max_y = parent['bbox']
                    if p_min_x - 1.0 <= c_min_x and c_max_x <= p_max_x + 1.0 and p_min_y - 1.0 <= c_min_y and c_max_y <= p_max_y + 1.0:
                        is_hole = True
                        break
                if is_hole:
                    holes.append(c)
                else:
                    outers.append(c)

            outers.sort(key=lambda o: o['bbox'][0])

            islands = [{'outer': o, 'holes': []} for o in outers]
            for h in holes:
                h_cx, h_cy = h['center']
                best_isl = None
                for isl in islands:
                    o_min_x, o_max_x, o_min_y, o_max_y = isl['outer']['bbox']
                    if o_min_x - 3.0 <= h_cx <= o_max_x + 3.0 and o_min_y - 3.0 <= h_cy <= o_max_y + 3.0:
                        best_isl = isl
                        break
                if best_isl:
                    best_isl['holes'].append(h)
                elif islands:
                    islands[-1]['holes'].append(h)
            return islands

        def get_closest_point_on_outline(isl, target_center):
            best_pt = None
            best_d = float('inf')
            for b in isl['outer']['beziers']:
                if b[0] == 'm':
                    pt = b[1]
                    d = (pt[0] - target_center[0])**2 + (pt[1] - target_center[1])**2
                    if d < best_d:
                        best_d = d
                        best_pt = pt
                elif b[0] == 'b':
                    pt = b[4]
                    d = (pt[0] - target_center[0])**2 + (pt[1] - target_center[1])**2
                    if d < best_d:
                        best_d = d
                        best_pt = pt
            return best_pt if best_pt is not None else isl['outer']['center']

        raw_A = parse_ass_sparse_beziers(drawing)
        raw_B = parse_ass_sparse_beziers(target_shape)

        if not raw_A or not raw_B:
            return drawing

        all_pts_A = [p for cnt in raw_A for b in cnt if b[0] == 'b' for p in (b[1], b[4])]
        all_pts_B = [p for cnt in raw_B for b in cnt if b[0] == 'b' for p in (b[1], b[4])]
        if not all_pts_A or not all_pts_B:
            return drawing

        min_xA, max_xA = min(p[0] for p in all_pts_A), max(p[0] for p in all_pts_A)
        min_yA, max_yA = min(p[1] for p in all_pts_A), max(p[1] for p in all_pts_A)
        wA, hA = max(1.0, max_xA - min_xA), max(1.0, max_yA - min_yA)
        cxA, cyA = (min_xA + max_xA) / 2.0, (min_yA + max_yA) / 2.0

        min_xB, max_xB = min(p[0] for p in all_pts_B), max(p[0] for p in all_pts_B)
        min_yB, max_yB = min(p[1] for p in all_pts_B), max(p[1] for p in all_pts_B)
        wB, hB = max(1.0, max_xB - min_xB), max(1.0, max_yB - min_yB)
        cxB, cyB = (min_xB + max_xB) / 2.0, (min_yB + max_yB) / 2.0

        scale_x = wA / wB
        scale_y = hA / hB

        def transform_b_list(b_list):
            res = []
            for b in b_list:
                if b[0] == 'm':
                    px = cxA + (b[1][0] - cxB) * scale_x
                    py = cyA + (b[1][1] - cyB) * scale_y
                    res.append(('m', (px, py)))
                elif b[0] == 'b':
                    p0 = (cxA + (b[1][0] - cxB) * scale_x, cyA + (b[1][1] - cyB) * scale_y)
                    p1 = (cxA + (b[2][0] - cxB) * scale_x, cyA + (b[2][1] - cyB) * scale_y)
                    p2 = (cxA + (b[3][0] - cxB) * scale_x, cyA + (b[3][1] - cyB) * scale_y)
                    p3 = (cxA + (b[4][0] - cxB) * scale_x, cyA + (b[4][1] - cyB) * scale_y)
                    res.append(('b', p0, p1, p2, p3))
            return res

        scaled_raw_B = [transform_b_list(b_list) for b_list in raw_B]

        islands_A = group_bezier_islands(raw_A)
        islands_B = group_bezier_islands(scaled_raw_B)

        NA = len(islands_A)
        NB = len(islands_B)

        if NA == 0 or NB == 0:
            return drawing

        island_pairs_idx = []
        if NA <= NB:
            for j in range(NB):
                u_j = j / float(NB - 1) if NB > 1 else 0.0
                i = min(NA - 1, max(0, int(round(u_j * (NA - 1)))))
                island_pairs_idx.append((i, j))
        else:
            for i in range(NA):
                u_i = i / float(NA - 1) if NA > 1 else 0.0
                j = min(NB - 1, max(0, int(round(u_i * (NB - 1)))))
                island_pairs_idx.append((i, j))

        is_identical = []
        for i_A, j_B in island_pairs_idx:
            isl_A = islands_A[i_A]
            isl_B = islands_B[j_B]
            cx_A, cy_A = isl_A['outer']['center']
            cx_B, cy_B = isl_B['outer']['center']
            dist = ((cx_A - cx_B)**2 + (cy_A - cy_B)**2)**0.5
            is_identical.append(dist < 18.0)

        clusters = []
        curr_cl = []
        for idx, ident in enumerate(is_identical):
            if ident:
                curr_cl.append(idx)
            else:
                if curr_cl:
                    clusters.append(curr_cl)
                    curr_cl = []
        if curr_cl:
            clusters.append(curr_cl)

        for cl in clusters:
            cl_len = len(cl)
            if cl_len == 2:
                idx0, idx1 = cl[0], cl[1]
                t0 = island_pairs_idx[idx0][1]
                t1 = island_pairs_idx[idx1][1]
                island_pairs_idx[idx0] = (island_pairs_idx[idx0][0], t1)
                island_pairs_idx[idx1] = (island_pairs_idx[idx1][0], t0)
            elif cl_len > 2:
                targets = [island_pairs_idx[idx][1] for idx in cl]
                new_targets = list(targets)
                i = 0
                while i < cl_len:
                    rem = cl_len - i
                    if rem >= 4 or rem == 2:
                        new_targets[i] = targets[i + 1]
                        new_targets[i + 1] = targets[i]
                        i += 2
                    elif rem == 3:
                        new_targets[i] = targets[i + 1]
                        new_targets[i + 1] = targets[i + 2]
                        new_targets[i + 2] = targets[i]
                        i += 3
                    else:
                        new_targets[i - 1] = targets[i]
                        new_targets[i] = targets[i - 1]
                        i += 1
                for c_i, t_i in zip(cl, new_targets):
                    island_pairs_idx[c_i] = (island_pairs_idx[c_i][0], t_i)
            elif cl_len == 1 and len(island_pairs_idx) > 1:
                c_idx = cl[0]
                swap_idx = c_idx + 1 if (c_idx + 1 < len(island_pairs_idx)) else (c_idx - 1)
                t_curr = island_pairs_idx[c_idx][1]
                t_swap = island_pairs_idx[swap_idx][1]
                island_pairs_idx[c_idx] = (island_pairs_idx[c_idx][0], t_swap)
                island_pairs_idx[swap_idx] = (island_pairs_idx[swap_idx][0], t_curr)

        pairs = []
        for i_A, j_B in island_pairs_idx:
            isl_A = islands_A[i_A]
            isl_B = islands_B[j_B]

            oA_b = ensure_bezier_winding(isl_A['outer']['beziers'], should_be_cw=True)
            oB_b = ensure_bezier_winding(isl_B['outer']['beziers'], should_be_cw=True)
            M_o = max(len([b for b in oA_b if b[0] == 'b']), len([b for b in oB_b if b[0] == 'b']))
            eq_oA = equalize_beziers(oA_b, M_o)
            eq_oB = equalize_beziers(oB_b, M_o)
            eq_oA, eq_oB = align_bezier_phase_fixed(eq_oA, eq_oB)
            pairs.append(('normal', True, eq_oA, eq_oB))

            holes_A = isl_A['holes']
            holes_B = isl_B['holes']
            num_h = max(len(holes_A), len(holes_B))
            for h_idx in range(num_h):
                if h_idx < len(holes_A) and h_idx < len(holes_B):
                    hA_b = ensure_bezier_winding(holes_A[h_idx]['beziers'], should_be_cw=False)
                    hB_b = ensure_bezier_winding(holes_B[h_idx]['beziers'], should_be_cw=False)
                    M_h = max(len([b for b in hA_b if b[0] == 'b']), len([b for b in hB_b if b[0] == 'b']))
                    eq_hA = equalize_beziers(hA_b, M_h)
                    eq_hB = equalize_beziers(hB_b, M_h)
                    eq_hA, eq_hB = align_bezier_phase_fixed(eq_hA, eq_hB)
                    pairs.append(('normal', False, eq_hA, eq_hB))
                elif h_idx < len(holes_A):
                    hA_b = ensure_bezier_winding(holes_A[h_idx]['beziers'], should_be_cw=False)
                    cx_hA, cy_hA = holes_A[h_idx]['center']
                    dest_pt = get_closest_point_on_outline(isl_B, (cx_hA, cy_hA))
                    eq_hA = [b for b in hA_b if b[0] == 'b']
                    coll_B = [('b', dest_pt, dest_pt, dest_pt, dest_pt) for _ in range(len(eq_hA))]
                    pairs.append(('collapsing_hole', False, eq_hA, coll_B))
                else:
                    hB_b = ensure_bezier_winding(holes_B[h_idx]['beziers'], should_be_cw=False)
                    cx_hB, cy_hB = holes_B[h_idx]['center']
                    origin_pt = get_closest_point_on_outline(isl_A, (cx_hB, cy_hB))
                    eq_hB = [b for b in hB_b if b[0] == 'b']
                    coll_A = [('b', origin_pt, origin_pt, origin_pt, origin_pt) for _ in range(len(eq_hB))]
                    pairs.append(('emerging_hole', False, coll_A, eq_hB))

        cached_data = {
            'pairs': pairs,
            's_px': s_px,
            'bbox_A': (cxA, cyA, wA, hA),
            'bbox_B': (cxB, cyB, wB, hB)
        }
        _distort_cache_put(cache_key, cached_data)

    from domain.distort_interpolators import normalize_interp_mode, eval_distort_mode
    interp_mode_norm = normalize_interp_mode(interp_mode)
    if interp_mode_norm != "linear":
        return eval_distort_mode(interp_mode_norm, cache_key, cached_data, drawing, t_val, s_px, energy_val, anchor, context)

    bbox_A = cached_data.get('bbox_A')
    bbox_B = cached_data.get('bbox_B')
    if bbox_A and bbox_B:
        cxA_c, cyA_c, wA_c, hA_c = bbox_A
        cxB_c, cyB_c, wB_c, hB_c = bbox_B
        cur_w = wA_c * (1.0 - t_val) + wB_c * t_val
        cur_h = hA_c * (1.0 - t_val) + hB_c * t_val
        cur_cx = cxA_c * (1.0 - t_val) + cxB_c * t_val
        cur_cy = cyA_c * (1.0 - t_val) + cyB_c * t_val
        scale_t_x = (cur_w / wA_c) if wA_c > 0.001 else 1.0
        scale_t_y = (cur_h / hA_c) if hA_c > 0.001 else 1.0

        def to_dyn_bbox(pt):
            return (cur_cx + (pt[0] - cxA_c) * scale_t_x, cur_cy + (pt[1] - cyA_c) * scale_t_y)
    else:
        def to_dyn_bbox(pt):
            return pt

    min_x, max_x = float('inf'), float('-inf')
    min_y, max_y = float('inf'), float('-inf')
    active_pairs = []
    has_pts = False

    for pair_type, is_outer, bA, bB in cached_data['pairs']:
        if 'collapsing' in pair_type and t_val >= 0.999:
            continue
        if 'emerging' in pair_type and t_val <= 0.001:
            continue
        M = min(len(bA), len(bB))
        if M == 0:
            continue
        p0_A = bA[0][1]
        p0_B = bB[0][1]
        p0_x = p0_A[0] * (1.0 - t_val) + p0_B[0] * t_val
        p0_y = p0_A[1] * (1.0 - t_val) + p0_B[1] * t_val
        p0_mapped = to_dyn_bbox((p0_x, p0_y))

        has_pts = True
        px0, py0 = p0_mapped
        if px0 < min_x: min_x = px0
        if px0 > max_x: max_x = px0
        if py0 < min_y: min_y = py0
        if py0 > max_y: max_y = py0

        wave_t = math.sin(math.pi * t_val) if (0.0 < t_val < 1.0) else 0.0

        segs = []
        for k in range(M):
            segA, segB = bA[k], bB[k]
            p1_raw_x = segA[2][0] * (1.0 - t_val) + segB[2][0] * t_val
            p1_raw_y = segA[2][1] * (1.0 - t_val) + segB[2][1] * t_val
            p2_raw_x = segA[3][0] * (1.0 - t_val) + segB[3][0] * t_val
            p2_raw_y = segA[3][1] * (1.0 - t_val) + segB[3][1] * t_val
            p3_raw_x = segA[4][0] * (1.0 - t_val) + segB[4][0] * t_val
            p3_raw_y = segA[4][1] * (1.0 - t_val) + segB[4][1] * t_val

            if wave_t > 0.0 and energy_val > 0.0:
                p0_seg_x = segA[1][0] * (1.0 - t_val) + segB[1][0] * t_val
                p0_seg_y = segA[1][1] * (1.0 - t_val) + segB[1][1] * t_val
                dx = p3_raw_x - p0_seg_x
                dy = p3_raw_y - p0_seg_y
                chord_l = math.hypot(dx, dy)
                if chord_l > 0.01:
                    nx = -dy / chord_l
                    ny = dx / chord_l
                    h1_x = p1_raw_x - p0_seg_x
                    h1_y = p1_raw_y - p0_seg_y
                    h2_x = p2_raw_x - p3_raw_x
                    h2_y = p2_raw_y - p3_raw_y
                    
                    swell_norm = wave_t * energy_val * min(chord_l * 0.25, 25.0)
                    handle_scale = 1.0 + wave_t * energy_val * 0.35
                    
                    p1_raw_x = p0_seg_x + h1_x * handle_scale + nx * swell_norm
                    p1_raw_y = p0_seg_y + h1_y * handle_scale + ny * swell_norm
                    p2_raw_x = p3_raw_x + h2_x * handle_scale + nx * swell_norm
                    p2_raw_y = p3_raw_y + h2_y * handle_scale + ny * swell_norm

            p1_m = to_dyn_bbox((p1_raw_x, p1_raw_y))
            p2_m = to_dyn_bbox((p2_raw_x, p2_raw_y))
            p3_m = to_dyn_bbox((p3_raw_x, p3_raw_y))

            for pmx, pmy in (p1_m, p2_m, p3_m):
                if pmx < min_x: min_x = pmx
                if pmx > max_x: max_x = pmx
                if pmy < min_y: min_y = pmy
                if pmy > max_y: max_y = pmy

            segs.append(('b', p0_mapped, p1_m, p2_m, p3_m))
            p0_mapped = p3_m
        active_pairs.append(segs)

    if not has_pts:
        return drawing

    n_min_x, n_max_x = min_x, max_x
    n_min_y, n_max_y = min_y, max_y
    n_cx = (n_min_x + n_max_x) / 2.0
    n_cy = (n_min_y + n_max_y) / 2.0

    anchor_str = str(anchor or "center").strip().lower()
    if anchor_str == "origin":
        off_x, off_y = -n_min_x, -n_min_y
    elif anchor_str == "absolute":
        pos_x, pos_y = 0.0, 0.0
        if isinstance(context, dict):
            unit = context.get('syl') or context.get('char') or context.get('word') or context.get('line') or context.get('active_unit')
            try: pos_x = float(context.get('fx_pos_x', getattr(unit, 'x', getattr(unit, 'center', getattr(context.get('line', None), 'x', 0.0)))))
            except: pos_x = 0.0
            try: pos_y = float(context.get('fx_pos_y', getattr(unit, 'y', getattr(unit, 'middle', getattr(context.get('line', None), 'y', 0.0)))))
            except: pos_y = 0.0
        off_x, off_y = pos_x, pos_y
    else:  # "center" fallback
        off_x, off_y = -n_cx, -n_cy

    def fmt_num(v):
        iv = int(v)
        return iv if v == iv else round(v, 2)

    out_parts = []
    if s_px > 0.05:
        for segs in active_pairs:
            if not segs:
                continue
            p0 = segs[0][1]
            out_parts.append(f'm {fmt_num(p0[0] + off_x)} {fmt_num(p0[1] + off_y)}')
            for seg in segs:
                p0, p1, p2, p3 = seg[1], seg[2], seg[3], seg[4]
                chord = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
                poly = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) + math.hypot(p2[0] - p1[0], p2[1] - p1[1]) + math.hypot(p3[0] - p2[0], p3[1] - p2[1])
                approx_l = (chord + poly) / 2.0
                steps = max(1, int(round(approx_l / s_px)))
                for s in range(1, steps + 1):
                    u = s / float(steps)
                    um = 1.0 - u
                    bx = um**3 * p0[0] + 3 * um**2 * u * p1[0] + 3 * um * u**2 * p2[0] + u**3 * p3[0]
                    by = um**3 * p0[1] + 3 * um**2 * u * p1[1] + 3 * um * u**2 * p2[1] + u**3 * p3[1]
                    out_parts.append(f'l {fmt_num(bx + off_x)} {fmt_num(by + off_y)}')
    else:
        for segs in active_pairs:
            if not segs:
                continue
            p0 = segs[0][1]
            out_parts.append(f'm {fmt_num(p0[0] + off_x)} {fmt_num(p0[1] + off_y)}')
            for seg in segs:
                _, p0, p1, p2, p3 = seg
                out_parts.append(f'b {fmt_num(p1[0] + off_x)} {fmt_num(p1[1] + off_y)} {fmt_num(p2[0] + off_x)} {fmt_num(p2[1] + off_y)} {fmt_num(p3[0] + off_x)} {fmt_num(p3[1] + off_y)}')

    return ' '.join(out_parts) + ' '




_SHAPE_TRANSFORM_CACHE = OrderedDict()
_MAX_SHAPE_TRANSFORM_CACHE = 512


def shape_transform(context, drawing="", mode="inflate", t=None, ratio=1.0, inflate_mode="circle", anchor="center", angle_x=0.0, angle_y=0.0, radius=10.0, corner_mode="round", curve=None, bend_t=1.0, axis="x", target_shape="", mid_shape="", step_px=0.0, cut_mode="voronoi_seeded", split_side="auto", cut_size_x=0.0, cut_size_y=0.0, cut_pattern_shape="", interp_mode="linear", **kwargs):
    """
    Unified entry point for advanced non-native ASS geometric transformations.

    Dispatches input drawings across 7 specialised geometric manipulation algorithms:
    - 'Inflate': Radial spherification or bulging towards circular or elliptical bounds.
    - 'Skew': 2D angular planar shearing along X and Y axes with singularity protection.
    - 'Round Corners': Polyhedral vertex filleting via cubic Bézier curves, chamfers, or miters.
    - 'Flexor': Non-linear bending along parametric circular arcs or arbitrary ASSdraw splines.
    - 'Distort': Continuous 2-shape vector morphing with analytical C1 preservation or equidistant resampling.
    - 'Distort2': 3-stage piecewise vector morphing traversing source -> intermediate -> target geometry.
    - 'Distort3': Bidirectional multi-engine partition morphing splitting source or target across islands.

    Args:
        context (dict): Node evaluation context containing active line/syllable metrics.
        drawing (str | Any): ASS vector drawing string, variable reference, or node output.
        mode (str): Operational mode ('Inflate', 'Skew', 'Round Corners', 'Flexor', 'Distort', 'Distort2').
        t (float | str, optional): Interpolation factor in [0.0, 1.0]. Evaluated via math AST.
        ratio (float | str): Intensity ratio for radial inflation.
        inflate_mode (str): Conic target geometry for inflation ('circle' or 'ellipse').
        anchor (str): Spatial anchor reference ('center', 'origin', 'relative', 'absolute').
        angle_x (float | str): Horizontal shear angle in degrees for Skew mode.
        angle_y (float | str): Vertical shear angle in degrees for Skew mode.
        radius (float | str): Fillet radius in pixels for Round Corners mode.
        corner_mode (str): Corner style ('Round', 'Bevel', or 'Miter').
        curve (str | float | None): Guide spline or arc angle in degrees for Flexor mode.
        bend_t (float | str): Secondary bending factor for Flexor mode.
        axis (str): Primary axis of progression for Flexor mode ('x' or 'y').
        target_shape (str | Any): Target drawing for Distort/Distort2 morphing.
        mid_shape (str | Any): Intermediate keyframe drawing for Distort2 morphing.
        step_px (float | str): Equidistant arc-length resampling step in pixels for Distort.
        **kwargs: Fallback parameters and legacy property aliases.

    Returns:
        str: Transformed ASS vector drawing string.
    """
    raw_shp = resolve_shape_value(drawing, context)
    if not raw_shp:
        return ""

    tags_prefix, raw_shp = split_shape_and_tags(raw_shp)
    if not raw_shp:
        return tags_prefix.strip()

    mode_clean = str(mode or "Inflate").strip().lower()
    anchor_norm = str(anchor or "center").strip().lower()
    pos_key = None
    if anchor_norm == "absolute" and isinstance(context, dict):
        px_c, py_c = resolve_unit_origin(context)
        pos_key = (round(px_c, 3), round(py_c, 3))
    from domain.source_metadata import get_video_x_correct_factor
    v_factor_key = round(get_video_x_correct_factor(context), 6)

    def _cache_get(ck):
        if ck is None:
            return None
        hit = _SHAPE_TRANSFORM_CACHE.get(ck)
        if hit is not None:
            _SHAPE_TRANSFORM_CACHE.move_to_end(ck)
        return hit

    def _cache_put(ck, res_str):
        if ck is not None:
            if len(_SHAPE_TRANSFORM_CACHE) >= _MAX_SHAPE_TRANSFORM_CACHE:
                _SHAPE_TRANSFORM_CACHE.popitem(last=False)
            _SHAPE_TRANSFORM_CACHE[ck] = res_str
        return (tags_prefix + res_str) if res_str else tags_prefix.strip()

    if "inflate" in mode_clean or "inflar" in mode_clean:
        t_inf = t if (t is not None and str(t).strip() != "") else kwargs.get("t", 1.0)
        ratio_inf = ratio if (ratio is not None and str(ratio).strip() != "") else kwargs.get("ratio", 1.0)
        ck = None
        if isinstance(t_inf, (int, float)) and isinstance(ratio_inf, (int, float)):
            ck = ("inflate", raw_shp, anchor_norm, pos_key, v_factor_key, round(float(t_inf), 6), round(float(ratio_inf), 6), str(inflate_mode).strip().lower())
            hit = _cache_get(ck)
            if hit is not None:
                return (tags_prefix + hit) if hit else tags_prefix.strip()
        res = _shape_inflate(raw_shp, t=t_inf, ratio=ratio_inf, mode=inflate_mode, anchor=anchor, context=context)
        return _cache_put(ck, res)
    elif "skew" in mode_clean or "cizall" in mode_clean or "inclin" in mode_clean or "oblique" in mode_clean:
        t_skew = t if (t is not None and str(t).strip() != "") else kwargs.get("t", 1.0)
        ax = angle_x if (angle_x is not None and str(angle_x).strip() != "") else (kwargs.get("angle_x", kwargs.get("angle", kwargs.get("ang_x", kwargs.get("skew_x", 0.0)))))
        ay = angle_y if (angle_y is not None and str(angle_y).strip() != "") else (kwargs.get("angle_y", kwargs.get("ang_y", kwargs.get("skew_y", 0.0))))
        ck = None
        if not kwargs and isinstance(t_skew, (int, float)) and isinstance(ax, (int, float)) and isinstance(ay, (int, float)):
            ck = ("skew", raw_shp, anchor_norm, pos_key, v_factor_key, round(float(t_skew), 6), round(float(ax), 6), round(float(ay), 6))
            hit = _cache_get(ck)
            if hit is not None:
                return (tags_prefix + hit) if hit else tags_prefix.strip()
        res = _shape_skew(raw_shp, angle_x=ax, angle_y=ay, anchor=anchor, t=t_skew, context=context, **kwargs)
        return _cache_put(ck, res)
    elif "round" in mode_clean or "redond" in mode_clean or "corner" in mode_clean or "esquina" in mode_clean:
        t_rc = t if (t is not None and str(t).strip() != "") else kwargs.get("t", 1.0)
        r_val = radius if radius != 10.0 else kwargs.get("radius", 10.0)
        c_mode = corner_mode if corner_mode else kwargs.get("corner_mode", "Round")
        ck = None
        if not kwargs and isinstance(t_rc, (int, float)) and isinstance(r_val, (int, float)):
            ck = ("round", raw_shp, anchor_norm, pos_key, v_factor_key, round(float(t_rc), 6), round(float(r_val), 6), str(c_mode).strip().lower())
            hit = _cache_get(ck)
            if hit is not None:
                return (tags_prefix + hit) if hit else tags_prefix.strip()
        res = _shape_round_corners(raw_shp, radius=r_val, mode=c_mode, anchor=anchor, t=t_rc, context=context, **kwargs)
        return _cache_put(ck, res)
    elif "flex" in mode_clean or "curv" in mode_clean or "bend" in mode_clean:
        c_curve = curve if curve is not None else kwargs.get("curve", "30")
        b_t = t if (t is not None and str(t).strip() != "") else (bend_t if bend_t != 1.0 else kwargs.get("bend_t", kwargs.get("t", 1.0)))
        b_bend = kwargs.get("bend", 30.0)
        from domain.node_engine import _eval_num_expr
        try:
            if isinstance(c_curve, (int, float)):
                b_bend = float(c_curve)
            elif isinstance(c_curve, str) and not (c_curve.strip().lower().startswith("m ") or c_curve.strip().lower().startswith("m-") or c_curve.strip().lower().startswith("m0")):
                b_bend = float(_eval_num_expr(c_curve, context, 30.0))
        except Exception:
            pass
        ax = axis if axis else kwargs.get("axis", "x")
        ck = None
        if isinstance(b_t, (int, float)) and isinstance(b_bend, (int, float)):
            curve_key = str(c_curve) if isinstance(c_curve, str) and c_curve.strip().lower().startswith(("m ", "m-", "m0")) else round(float(b_bend), 6)
            ck = ("flexor", raw_shp, anchor_norm, pos_key, v_factor_key, round(float(b_t), 6), round(float(b_bend), 6), curve_key, str(ax).strip().lower())
            hit = _cache_get(ck)
            if hit is not None:
                return (tags_prefix + hit) if hit else tags_prefix.strip()
        res = _shape_flexor(raw_shp, curve=c_curve, t=b_t, bend=b_bend, axis=ax, anchor=anchor, context=context)
        return _cache_put(ck, res)
    elif mode_clean == "distort3":
        from domain.distort_interpolators import normalize_interp_mode
        tgt = target_shape if target_shape else kwargs.get("target_shape", "")
        tgt = resolve_shape_value(tgt, context)
        t_morph = t if (t is not None and str(t).strip() != "") else kwargs.pop("t", 1.0)
        s_px = step_px if (step_px is not None and str(step_px).strip() != "") else kwargs.pop("step_px", 0.0)
        e_val = kwargs.pop("energy", 0.35)
        cm_val = str(cut_mode if cut_mode else kwargs.pop("cut_mode", "voronoi_seeded")).strip().lower() or "voronoi_seeded"
        ss_val = str(split_side if split_side else kwargs.pop("split_side", "auto")).strip().lower() or "auto"
        im_val = normalize_interp_mode(interp_mode if interp_mode is not None else kwargs.pop("interp_mode", "linear"))
        csx_in = cut_size_x if (cut_size_x is not None and str(cut_size_x).strip() != "") else kwargs.pop("cut_size_x", 0.0)
        csy_in = cut_size_y if (cut_size_y is not None and str(cut_size_y).strip() != "") else kwargs.pop("cut_size_y", 0.0)
        pat_in = cut_pattern_shape if cut_pattern_shape else kwargs.pop("cut_pattern_shape", "")
        pat_in = resolve_shape_value(pat_in, context) if str(pat_in or "").strip() else ""
        ck = None
        if (
            not kwargs
            and isinstance(t_morph, (int, float))
            and isinstance(s_px, (int, float))
            and isinstance(e_val, (int, float))
            and isinstance(csx_in, (int, float))
            and isinstance(csy_in, (int, float))
        ):
            ck = (
                "distort3",
                raw_shp,
                str(tgt),
                anchor_norm,
                pos_key,
                v_factor_key,
                round(float(t_morph), 6),
                round(float(s_px), 6),
                round(float(e_val), 6),
                cm_val,
                ss_val,
                im_val,
                round(float(csx_in), 4),
                round(float(csy_in), 4),
                str(pat_in),
            )
            hit = _cache_get(ck)
            if hit is not None:
                return (tags_prefix + hit) if hit else tags_prefix.strip()
        res = _shape_distort_partition(
            raw_shp,
            target_shape=tgt,
            t=t_morph,
            step_px=s_px,
            anchor=anchor,
            energy=e_val,
            cut_mode=cm_val,
            split_side=ss_val,
            cut_size_x=csx_in,
            cut_size_y=csy_in,
            cut_pattern_shape=pat_in,
            interp_mode=im_val,
            context=context,
            **kwargs,
        )
        return _cache_put(ck, res)
    elif "distort2" in mode_clean or "distort 2" in mode_clean or "distort_2" in mode_clean:
        from domain.distort_interpolators import normalize_interp_mode
        mid = mid_shape if mid_shape else kwargs.get("mid_shape", kwargs.get("shape_mid", kwargs.get("shape2", "")))
        mid = resolve_shape_value(mid, context)

        tgt = target_shape if target_shape else kwargs.get("target_shape", "")
        tgt = resolve_shape_value(tgt, context)

        t_morph = t if (t is not None and str(t).strip() != "") else kwargs.pop("t", 1.0)
        from domain.node_engine import _eval_num_expr
        try:
            if isinstance(t_morph, (int, float)):
                t_num = float(t_morph)
            elif t_morph is not None and str(t_morph).strip() != "":
                t_num = float(_eval_num_expr(t_morph, context, 1.0))
            else:
                t_num = 1.0
        except Exception:
            t_num = 1.0

        t_num = max(0.0, min(1.0, t_num))
        s_px = step_px if (step_px is not None and str(step_px).strip() != "") else kwargs.pop("step_px", kwargs.pop("step", 0.0))
        e_val = kwargs.pop("energy", kwargs.pop("fluidez", kwargs.pop("fluidity", 0.35)))
        im_val = normalize_interp_mode(interp_mode if interp_mode is not None else kwargs.pop("interp_mode", "linear"))
        ck = None
        if not kwargs and isinstance(s_px, (int, float)) and isinstance(e_val, (int, float)):
            ck = ("distort2", raw_shp, str(mid), str(tgt), anchor_norm, pos_key, v_factor_key, round(t_num, 6), round(float(s_px), 6), round(float(e_val), 6), im_val)
            hit = _cache_get(ck)
            if hit is not None:
                return (tags_prefix + hit) if hit else tags_prefix.strip()

        if not mid:
            res = _shape_distort(raw_shp, target_shape=tgt, t=t_num, step_px=s_px, anchor=anchor, energy=e_val, interp_mode=im_val, context=context, **kwargs)
            return _cache_put(ck, res)

        if not tgt:
            res = _shape_distort(raw_shp, target_shape=mid, t=t_num, step_px=s_px, anchor=anchor, energy=e_val, interp_mode=im_val, context=context, **kwargs)
            return _cache_put(ck, res)

        if t_num <= 0.5:
            t_local = t_num * 2.0
            res = _shape_distort(raw_shp, target_shape=mid, t=t_local, step_px=s_px, anchor=anchor, energy=e_val, interp_mode=im_val, context=context, **kwargs)
            return _cache_put(ck, res)
        else:
            t_local = (t_num - 0.5) * 2.0
            res = _shape_distort(mid, target_shape=tgt, t=t_local, step_px=s_px, anchor=anchor, energy=e_val, interp_mode=im_val, context=context, **kwargs)
            return _cache_put(ck, res)

    elif "distort" in mode_clean or "deform" in mode_clean or "morph" in mode_clean:
        from domain.distort_interpolators import normalize_interp_mode
        tgt = target_shape if target_shape else kwargs.get("target_shape", "")
        tgt = resolve_shape_value(tgt, context)
        t_morph = t if (t is not None and str(t).strip() != "") else kwargs.pop("t", 1.0)
        s_px = step_px if (step_px is not None and str(step_px).strip() != "") else kwargs.pop("step_px", kwargs.pop("step", 0.0))
        e_val = kwargs.pop("energy", kwargs.pop("fluidez", kwargs.pop("fluidity", 0.35)))
        im_val = normalize_interp_mode(interp_mode if interp_mode is not None else kwargs.pop("interp_mode", "linear"))
        ck = None
        if not kwargs and isinstance(t_morph, (int, float)) and isinstance(s_px, (int, float)) and isinstance(e_val, (int, float)):
            ck = ("distort", raw_shp, str(tgt), anchor_norm, pos_key, v_factor_key, round(float(t_morph), 6), round(float(s_px), 6), round(float(e_val), 6), im_val)
            hit = _cache_get(ck)
            if hit is not None:
                return (tags_prefix + hit) if hit else tags_prefix.strip()
        res = _shape_distort(raw_shp, target_shape=tgt, t=t_morph, step_px=s_px, anchor=anchor, energy=e_val, interp_mode=im_val, context=context, **kwargs)
        return _cache_put(ck, res)

    return tags_prefix + raw_shp if tags_prefix else raw_shp

def shape_concentric_borders_node(
    context,
    shape="",
    separation=5.0,
    overlap=0.5,
    scale=1.0,
    mode="hollow",
    loop_count=5,
    out_mode="shape",
    anchor="relative"
):
    """
    Generates continuous concentric rings and perimetral outlines layer-by-layer using Clipper2.

    Evaluates sequential offset expansions, boolean difference operations between nested layers,
    and cache-optimised ring geometry. Supports outputs as drawing primitives (relative or absolute),
    inclusive vector clips (\\clip), or inverse vector clips (\\iclip).

    Parameters:
        context (dict or None): Execution evaluation context carrying active unit, line, and iteration state.
        shape (str or drawing): Base ASS drawing or shape identifier to dilate into concentric rings.
        separation (float or str): Radial distance between successive rings, supporting scalar values,
            AST expressions, or comma-separated lists of step distances (e.g. "5.0, 2.5, 7.0").
        overlap (float or str): Radial overlap margin ensuring watertight joints between adjacent layers.
        scale (float or str): Global pre-scaling factor applied to the input shape before ring generation.
        mode (str): Ring topology mode:
            - 'hollow': Outer annular borders where each layer is subtracted from the inner contour.
            - 'solid' / 'filled': Innermost base layer remains fully filled, surrounded by concentric bands.
        loop_count (int or str): Total number of concentric rings to generate (bounds ring loop range).
        out_mode (str): Output formatting mode:
            - 'shape': Raw ASS drawing tokens.
            - 'clip': ASS clip tag wrapping the drawing translated to absolute line/unit coordinates.
            - 'iclip': ASS inverse clip tag wrapping the absolute drawing.
        anchor (str): Spatial anchor reference mode ('relative', 'absolute', 'pieces', 'parent_org', 'pos').

    Context State Mutations:
        Injects iteration variables into `context`:
        - `b_i`, `ring_i`: Current 1-based concentric ring index.
        - `b_n`, `b_max`, `ring_n`, `ring_max`, `maxloop`: Total ring count.

    Returns:
        tuple: (final_output, pos_str, ring_idx, total_rings)
            - final_output (str): ASS drawing string or clip tag.
            - pos_str (str): Formatted ASS \\pos tag matching the centroid coordinates, or empty string.
            - ring_idx (int): Active 1-based ring index.
            - total_rings (int): Total generated ring count.
    """
    from domain.node_engine import _eval_num_expr
    from domain.clipper_engine import ClipperEngine

    parent_x, parent_y = resolve_unit_origin(context)

    shp_val = resolve_shape_value(shape, context)
    if not shp_val:
        return ""

    tags_prefix, raw_drawing = split_shape_and_tags(shp_val)
    if not raw_drawing:
        return tags_prefix.strip()

    sc_val = max(0.01, float(_eval_num_expr(scale, context, 1.0)))
    if sc_val != 1.0:
        raw_drawing = ClipperEngine.transform_shape(raw_drawing, mode="scale", factor=sc_val)

    from domain.node_engine import _split_tokens_respecting_delimiters
    if isinstance(separation, (list, tuple)):
        try:
            sep_list = [max(0.5, float(_eval_num_expr(x, context, 5.0))) for x in separation if str(x).strip()]
        except Exception:
            sep_list = [5.0]
    else:
        sep_str = str(separation).strip()
        try:
            raw_tokens = _split_tokens_respecting_delimiters(sep_str)
            if len(raw_tokens) > 1:
                sep_list = [max(0.5, float(_eval_num_expr(x, context, 5.0))) for x in raw_tokens if x.strip()]
            elif len(raw_tokens) == 1:
                sep_list = [max(0.5, float(_eval_num_expr(raw_tokens[0], context, 5.0)))]
            else:
                sep_list = [max(0.5, float(_eval_num_expr(separation, context, 5.0)))]
        except Exception:
            sep_list = [5.0]
    if not sep_list:
        sep_list = [5.0]

    ov_val = max(0.0, float(_eval_num_expr(overlap, context, 0.5)))
    loops_n = max(1, int(_eval_num_expr(loop_count, context, 5.0)))
    mode_str = str(mode or "hollow").strip().lower()
    is_filled_base = "relleno" in mode_str or "filled" in mode_str or "solid" in mode_str

    loops_n = max(1, int(_eval_num_expr(loop_count, context, 5.0)))
    total_rings = loops_n

    if isinstance(context, dict):
        b_i_val = int(context.get('b_i', context.get('ring_i', context.get('j', context.get('fx_i', 1)))))
        context['b_i'] = b_i_val
        context['b_n'] = total_rings
        context['b_max'] = total_rings
        context['ring_i'] = b_i_val
        context['ring_n'] = total_rings
        context['ring_max'] = total_rings
        context['maxloop'] = total_rings
        j = b_i_val
    else:
        j = 1

    rings_cache_key = (raw_drawing, tuple(sep_list), ov_val, total_rings, is_filled_base)
    if rings_cache_key in _CONCENTRIC_RINGS_CACHE:
        rings = _CONCENTRIC_RINGS_CACHE[rings_cache_key]
        _CONCENTRIC_RINGS_CACHE.move_to_end(rings_cache_key)
    else:
        prev_dist = 0.0
        cumulative_dist = 0.0
        rings = {}

        for i in range(1, total_rings + 1):
            if is_filled_base and i == 1:
                rings[i] = ClipperEngine.offset_shape(raw_drawing, ov_val) if ov_val > 0 else raw_drawing
            else:
                sep_idx = (i - 2) if is_filled_base else (i - 1)
                dist = sep_list[sep_idx % len(sep_list)]
                cumulative_dist = prev_dist + dist

                outer_dist = cumulative_dist + ov_val
                inner_dist = max(0.0, prev_dist - ov_val)

                outer_shp = ClipperEngine.offset_shape(raw_drawing, outer_dist)
                inner_shp = ClipperEngine.offset_shape(raw_drawing, inner_dist) if inner_dist > 0 else raw_drawing
                diff_shp = ClipperEngine.boolean_difference(outer_shp, inner_shp)
                rings[i] = diff_shp if diff_shp and diff_shp.strip() else outer_shp
                prev_dist = cumulative_dist

        if len(_CONCENTRIC_RINGS_CACHE) >= _CONCENTRIC_RINGS_MAX_CACHE:
            _CONCENTRIC_RINGS_CACHE.popitem(last=False)
        _CONCENTRIC_RINGS_CACHE[rings_cache_key] = rings

    ring_idx = max(1, min(j, total_rings))
    current_ring_shape = rings.get(ring_idx, raw_drawing)

    contours = ClipperEngine.parse_assdraw(current_ring_shape)
    _, _, _, _, cx, cy, _, _ = ClipperEngine.get_bbox(contours)

    out_mode_str = str(out_mode or "shape").strip().lower()
    anchor_str = str(anchor or "relative").strip().lower()

    if "iclip" in out_mode_str or "clip" in out_mode_str:
        abs_shp = ClipperEngine.transform_shape(current_ring_shape, mode="Offset", offset_x=parent_x, offset_y=parent_y)
        final_output = ClipperEngine.format_clip_tag(abs_shp, is_iclip=("iclip" in out_mode_str), braces=False)
    else:
        if "abs" in anchor_str or "absoluto" in anchor_str:
            final_output = ClipperEngine.transform_shape(current_ring_shape, mode="Offset", offset_x=parent_x, offset_y=parent_y)
        else:
            final_output = current_ring_shape
        if tags_prefix:
            final_output = tags_prefix + final_output

    pos_str = f"\\pos({cx:.2f},{cy:.2f})".rstrip('0').rstrip('.') if (cx != 0 or cy != 0) else ""
    return final_output, pos_str, ring_idx, total_rings


NODE_REGISTRY["Shape/Concentric Borders"] = shape_concentric_borders_node
NODE_REGISTRY["Concentric Borders"] = shape_concentric_borders_node


def sort_1d_indices(count: int, order: str = "normal", seed: int = 42) -> list:
    """Genera la lista de índices permutados para ordenamientos 1D (franjas y secuencias).

    Modos Canónicos:
    - 'normal': [0, 1, 2, ..., count-1]
    - 'reverse': [count-1, ..., 2, 1, 0]
    - 'center_to_edges': inicia en el centro y se abre simétricamente hacia los extremos.
    - 'edges_to_center': inicia en los extremos y converge simétricamente al centro.
    - 'random': distribución pseudoaleatoria determinista.
    """
    import random
    N = max(1, int(count))
    indices = list(range(N))
    order_str = str(order).strip().lower()

    if "invert" in order_str or "rev" in order_str:
        indices.reverse()
    elif "center_to_edges" in order_str or (order_str.startswith("centr") and ("extremo" in order_str or "edge" in order_str or "end" in order_str or "out" in order_str)):
        mid = (N - 1) / 2.0
        indices.sort(key=lambda idx: abs(idx - mid))
    elif "edges_to_center" in order_str or ((order_str.startswith("extrem") or order_str.startswith("edge") or order_str.startswith("out")) and ("centr" in order_str or "center" in order_str)):
        mid = (N - 1) / 2.0
        indices.sort(key=lambda idx: -abs(idx - mid))
    elif "centr" in order_str or "center" in order_str:
        mid = (N - 1) / 2.0
        indices.sort(key=lambda idx: abs(idx - mid))
    elif "extrem" in order_str or "edge" in order_str or "out" in order_str:
        mid = (N - 1) / 2.0
        indices.sort(key=lambda idx: -abs(idx - mid))
    elif "aleat" in order_str or "rand" in order_str:
        rnd = random.Random(seed + N)
        rnd.shuffle(indices)

    return indices


def sort_2d_grid_indices(cols: int, rows: int, order: str = "79", seed: int = 42) -> list:
    """Genera la permutación de tuplas (col, row) (0-indexed) según el orden espacial 2D canónico.

    Modos Canónicos 2D:
    - Numpad: '79', '97', '13', '31', '71', '17', '93', '39'
    - Radiales: '5' (centro a extremos), '-5' (extremos a centro), 'cw' (horario), 'ccw' (antihorario)
    - Aleatorio: 'rand'
    """
    import math
    import random

    C = max(1, int(cols))
    R = max(1, int(rows))
    all_cells = [(c, r) for r in range(R) for c in range(C)]
    order_clean = str(order or "79").strip().lower()

    if order_clean in ("79", "normal", "forward"):
        return [(c, r) for r in range(R) for c in range(C)]
    elif order_clean in ("97",):
        return [(c, r) for r in range(R) for c in reversed(range(C))]
    elif order_clean in ("13",):
        return [(c, r) for r in reversed(range(R)) for c in range(C)]
    elif order_clean in ("31", "invert", "reverse"):
        return [(c, r) for r in reversed(range(R)) for c in reversed(range(C))]
    elif order_clean in ("71",):
        return [(c, r) for c in range(C) for r in range(R)]
    elif order_clean in ("17",):
        return [(c, r) for c in range(C) for r in reversed(range(R))]
    elif order_clean in ("93",):
        return [(c, r) for c in reversed(range(C)) for r in range(R)]
    elif order_clean in ("39",):
        return [(c, r) for c in reversed(range(C)) for r in reversed(range(R))]
    elif order_clean in ("5", "center", "center_to_edges"):
        mid_c = (C - 1) / 2.0
        mid_r = (R - 1) / 2.0
        return sorted(all_cells, key=lambda cr: (cr[0] - mid_c) ** 2 + (cr[1] - mid_r) ** 2)
    elif order_clean in ("-5", "edges", "edges_to_center"):
        mid_c = (C - 1) / 2.0
        mid_r = (R - 1) / 2.0
        return sorted(all_cells, key=lambda cr: -((cr[0] - mid_c) ** 2 + (cr[1] - mid_r) ** 2))
    elif order_clean in ("cw", "radial"):
        mid_c = (C - 1) / 2.0
        mid_r = (R - 1) / 2.0
        return sorted(all_cells, key=lambda cr: math.atan2(cr[0] - mid_c, mid_r - cr[1]) % (2 * math.pi))
    elif order_clean in ("ccw",):
        mid_c = (C - 1) / 2.0
        mid_r = (R - 1) / 2.0
        return sorted(all_cells, key=lambda cr: (-math.atan2(cr[0] - mid_c, mid_r - cr[1])) % (2 * math.pi))
    elif "rand" in order_clean or "aleat" in order_clean:
        cells_copy = list(all_cells)
        rnd = random.Random(seed + C * 1000 + R)
        rnd.shuffle(cells_copy)
        return cells_copy
    else:
        return [(c, r) for r in range(R) for c in range(C)]


@pyxis_node("Functions", "Clip Gradient", ["Cols", "Rows", "Angle", "Overlap", "Order"])
def clip_gradient_node(context=None, cols="5", rows="1", angle="0", padding="0", pad_top="0", pad_bottom="0", pad_left="0", pad_right="0", overlap="0.5", order="79", out_mode="clip", **kwargs):
    """Clip Gradient node: Staggered clipping mask generator for libass.

    Generates 1D and 2D spatial grid strips and polygons for gradient fills,
    wipe transitions, and staggered visual reveals in ASS subtitles.
    - Cols / Rows: Matrix grid subdivision (C x R). If rows=1, operates as vertical strips; if cols=1, as horizontal strips.
    - Cross padding: Uniform expansion padding added to directional offsets (pad_top, pad_bottom, pad_left, pad_right).
    - Angle == 0°: Emits orthogonal axis-aligned bounding box (AABB) rectangles \\clip(x1, y1, x2, y2).
    - Angle != 0°: Emits rotated polygonal vector paths \\clip(m x1 y1 l x2 y2 l x3 y3 l x4 y4).
    - Emits tuple or connector payload: Output (clip/iclip/shape), Progress (0.0..1.0), Index (1..N), Total (N), Col (1..C), Row (1..R).

    Args:
        context (Optional[Dict[str, Any]]): Active DAG execution context and variable table.
        cols (Any): Column subdivision count or expression. Defaults to "5".
        rows (Any): Row subdivision count or expression. Defaults to "1".
        angle (Any): Rotation angle in degrees for gradient bands. Defaults to "0".
        padding (Any): Base boundary expansion margin. Defaults to "0".
        pad_top (Any): Top directional padding offset. Defaults to "0".
        pad_bottom (Any): Bottom directional padding offset. Defaults to "0".
        pad_left (Any): Left directional padding offset. Defaults to "0".
        pad_right (Any): Right directional padding offset. Defaults to "0".
        overlap (Any): Overlap factor between adjacent slice strips. Defaults to "0.5".
        order (str): 2D traversal order code (e.g. '79', '13', 'rand'). Defaults to "79".
        out_mode (str): Output format ('clip', 'iclip', 'shape'). Defaults to "clip".
        **kwargs: Additional parameters including 'an', 'align', 'output_slot_index'.

    Returns:
        Union[str, float, int, Tuple[Any, ...]]: Evaluated clip tag, progress fraction, or full attribute tuple.
    """
    from domain.node_engine import _eval_num_expr
    import math

    if context is None:
        context = {}

    unit = context.get('active_unit') if isinstance(context, dict) else (context.get('syl') if isinstance(context, dict) else None)
    line = context.get('active_line') if isinstance(context, dict) else (context.get('line') if isinstance(context, dict) else None)

    # Identificar el objeto retornado en la salida (Return del nodo Output)
    ret_raw = context.get('return_raw', '') if isinstance(context, dict) else ''

    clean_ret = str(ret_raw or "").strip()
    explicit_pos = None
    explicit_an = None
    while clean_ret.startswith("{"):
        cb = clean_ret.find("}")
        if cb == -1:
            break
        block = clean_ret[1:cb]
        m_p = re.search(r'\\pos\(\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\)', block)
        if m_p:
            try:
                explicit_pos = (float(m_p.group(1)), float(m_p.group(2)))
            except Exception:
                pass
        m_a = re.search(r'\\an([1-9])', block)
        if m_a:
            try:
                explicit_an = int(m_a.group(1))
            except Exception:
                pass
        clean_ret = clean_ret[cb + 1:].strip()

    while clean_ret.startswith(r"\clip") or clean_ret.startswith(r"\iclip"):
        m_c = re.match(r'^\\i?clip\([^)]*\)\s*', clean_ret)
        if m_c:
            clean_ret = clean_ret[m_c.end():].strip()
        else:
            break

    # Determinar la alineación \an estipulada (default canónico: 5)
    an = kwargs.get('an', kwargs.get('align'))
    an_val = None
    if an is not None and str(an).strip() != "":
        try:
            v_an = int(float(str(an).strip()))
            if 1 <= v_an <= 9:
                an_val = v_an
        except Exception:
            pass

    if an_val is None and isinstance(context, dict):
        for k in ('an', 'align', '_active_an', 'origin_align', 'alignment'):
            if k in context and context[k] not in (None, ""):
                try:
                    v_int = int(float(str(context[k]).strip()))
                    if 1 <= v_int <= 9:
                        an_val = v_int
                        break
                except Exception:
                    pass

        if an_val is None:
            if explicit_an is not None:
                an_val = explicit_an
            else:
                tags_to_check = []
                for tk in ('_active_tags', 'tags_str', 'loop_tags', 'script_tags', 'tags', 'return_raw'):
                    if tk in context and context[tk]:
                        tags_to_check.append(str(context[tk]))
                for tc in tags_to_check:
                    m_all = re.findall(r'\\an([1-9])', tc)
                    if m_all:
                        an_val = int(m_all[-1])

    if an_val is None or an_val < 1 or an_val > 9:
        an_val = 5

    # Determinar si el objeto retornado es un Shape (vector/dibujo ASS) o Texto
    is_shape_return = False
    if isinstance(context, dict) and context.get('_return_node_is_shape'):
        is_shape_return = True
    elif clean_ret:
        low_ret = clean_ret.lower()
        if low_ret.startswith("shape."):
            is_shape_return = True
        elif re.match(r'^[mclbsp]\s+-?\d+', clean_ret, re.IGNORECASE) or clean_ret.startswith(('m ', 'm-', 'm0')):
            is_shape_return = True

    if is_shape_return and clean_ret:
        shp_code = resolve_shape_value(clean_ret, context)
        min_x, min_y, max_x, max_y, sh_cx, sh_cy = get_shape_bbox_metrics(shp_code)
        w_val = max(1.0, float(max_x - min_x))
        h_val = max(1.0, float(max_y - min_y))

        # Posicionamiento en pantalla
        source = unit or line
        default_x = float(context.get('fx_pos_x', getattr(source, 'center', getattr(source, 'x', 0.0)))) if isinstance(context, dict) else 0.0
        default_y = float(context.get('fx_pos_y', getattr(source, 'middle', getattr(source, 'y', 0.0)))) if isinstance(context, dict) else 0.0

        if explicit_pos is not None:
            pos_x, pos_y = explicit_pos
        elif isinstance(context, dict) and context.get('pos_overridden'):
            pos_x = float(context.get('pos_x', context.get('x', default_x)))
            pos_y = float(context.get('pos_y', context.get('y', default_y)))
        else:
            pos_x = default_x
            pos_y = default_y

        sc_cx = sh_cx if (abs(pos_x) < 1e-4 and abs(pos_y) < 1e-4 and (abs(sh_cx) > 1e-4 or abs(sh_cy) > 1e-4)) else pos_x
        sc_cy = sh_cy if (abs(pos_x) < 1e-4 and abs(pos_y) < 1e-4 and (abs(sh_cx) > 1e-4 or abs(sh_cy) > 1e-4)) else pos_y

        if min_x < -1e-4 or min_y < -1e-4:
            # Shapes generated in local/centered coordinates (Slicer, Text to Shape, Particles, etc.)
            # place their (0, 0) origin directly at (sc_cx, sc_cy) on screen
            left = sc_cx + min_x
            right = sc_cx + max_x
            top = sc_cy + min_y
            bottom = sc_cy + max_y
        else:
            if an_val in (7, 4, 1):
                left = sc_cx + min_x
            elif an_val in (9, 6, 3):
                left = sc_cx - w_val
            else:
                left = sc_cx - w_val / 2.0

            if an_val in (7, 8, 9):
                top = sc_cy + min_y
            elif an_val in (1, 2, 3):
                top = sc_cy - h_val
            else:
                top = sc_cy - h_val / 2.0

            right = left + w_val
            bottom = top + h_val
    else:
        # Modo texto: medir tinta visual glyph ink contour (o vectorizar texto personalizado)
        unit_text = getattr(unit, 'text_stripped', getattr(unit, 'text', '')) if unit else ''
        line_text = getattr(line, 'text_stripped', getattr(line, 'text', '')) if line else ''
        is_default_text = (not clean_ret) or (clean_ret == unit_text) or (clean_ret == line_text)

        measured = False
        if not is_default_text and clean_ret:
            try:
                from infrastructure.font_vector_engine import FontVectorEngine
                v_shp = FontVectorEngine.from_context(text=clean_ret, context=context)
                if v_shp and v_shp.strip():
                    min_x, min_y, max_x, max_y, _, _ = get_shape_bbox_metrics(v_shp)
                    w_val = max(1.0, float(max_x - min_x))
                    h_val = max(1.0, float(max_y - min_y))
                    source = unit or line
                    parent_x = float(context.get('fx_pos_x', getattr(source, 'center', getattr(source, 'x', 0.0)))) if isinstance(context, dict) else 0.0
                    parent_y = float(context.get('fx_pos_y', getattr(source, 'middle', getattr(source, 'y', 0.0)))) if isinstance(context, dict) else 0.0
                    if an_val in (7, 4, 1):
                        left = parent_x
                    elif an_val in (9, 6, 3):
                        left = parent_x - w_val
                    else:
                        left = parent_x - w_val / 2.0
                    if an_val in (7, 8, 9):
                        top = parent_y
                    elif an_val in (1, 2, 3):
                        top = parent_y - h_val
                    else:
                        top = parent_y - h_val / 2.0
                    right = left + w_val
                    bottom = top + h_val
                    measured = True
            except Exception:
                measured = False

        if not measured:
            ink_target = getattr(unit, 'ink', None) or getattr(line, 'ink', None)
            if ink_target is not None and getattr(ink_target, 'width', 0) > 0 and getattr(ink_target, 'height', 0) > 0:
                parent_x = float(getattr(ink_target, 'center', getattr(ink_target, 'x', 0.0)))
                parent_y = float(getattr(ink_target, 'middle', getattr(ink_target, 'y', 0.0)))
                w_val = float(getattr(ink_target, 'width', 50.0))
                h_val = float(getattr(ink_target, 'height', 35.0))
                if an_val == 5:
                    left = float(getattr(ink_target, 'left', parent_x - w_val / 2.0))
                    top = float(getattr(ink_target, 'top', parent_y - h_val / 2.0))
                else:
                    source = unit or line
                    px = float(context.get('pos_x', context.get('fx_pos_x', getattr(source, 'left' if an_val in (7, 4, 1) else 'center', parent_x))))
                    py = float(context.get('pos_y', context.get('fx_pos_y', getattr(source, 'top' if an_val in (7, 8, 9) else 'middle', parent_y))))
                    if an_val in (7, 4, 1):
                        left = px
                    elif an_val in (9, 6, 3):
                        left = px - w_val
                    else:
                        left = px - w_val / 2.0
                    if an_val in (7, 8, 9):
                        top = py
                    elif an_val in (1, 2, 3):
                        top = py - h_val
                    else:
                        top = py - h_val / 2.0
            else:
                source = unit or line
                parent_x = float(getattr(source, 'center', getattr(source, 'x', 0.0))) if source else 0.0
                parent_y = float(getattr(source, 'middle', getattr(source, 'y', 0.0))) if source else 0.0
                w_val = float(getattr(source, 'width', 50.0)) if source else 50.0
                h_val = float(getattr(source, 'height', 35.0)) if source else 35.0
                if an_val in (7, 4, 1):
                    left = parent_x
                elif an_val in (9, 6, 3):
                    left = parent_x - w_val
                else:
                    left = parent_x - w_val / 2.0
                if an_val in (7, 8, 9):
                    top = parent_y
                elif an_val in (1, 2, 3):
                    top = parent_y - h_val
                else:
                    top = parent_y - h_val / 2.0

            right = left + w_val
            bottom = top + h_val

    C = max(1, int(_eval_num_expr(cols, context, 5.0)))
    R = max(1, int(_eval_num_expr(rows, context, 1.0)))
    N = C * R
    pad = float(_eval_num_expr(padding, context, 0.0))
    p_top = float(_eval_num_expr(pad_top, context, 0.0))
    p_bottom = float(_eval_num_expr(pad_bottom, context, 0.0))
    p_left = float(_eval_num_expr(pad_left, context, 0.0))
    p_right = float(_eval_num_expr(pad_right, context, 0.0))

    eff_top = pad + p_top
    eff_bottom = pad + p_bottom
    eff_left = pad + p_left
    eff_right = pad + p_right

    ov = float(_eval_num_expr(overlap, context, 0.5))
    ang = float(_eval_num_expr(angle, context, 0.0)) % 360.0

    if isinstance(context, dict):
        c_i_val = int(context.get('c_i', context.get('clip_i', context.get('j', context.get('fx_i', 1)))))
    else:
        c_i_val = 1

    curr_j = max(1, min(c_i_val, N))
    k = curr_j - 1

    sorted_cells = sort_2d_grid_indices(C, R, order=order)
    active_c, active_r = sorted_cells[k]
    active_col = active_c + 1
    active_row = active_r + 1

    if isinstance(context, dict):
        context['c_i'] = curr_j
        context['c_n'] = N
        context['c_max'] = N
        context['clip_i'] = curr_j
        context['clip_n'] = N
        context['clip_max'] = N
        context['maxloop'] = N
        context['c_col'] = active_col
        context['c_row'] = active_row
        context['col'] = active_col
        context['row'] = active_row

    out_mode_str = str(out_mode).strip().lower()
    is_iclip = "iclip" in out_mode_str
    is_shape = "shape" in out_mode_str or "forma" in out_mode_str or "vector" in out_mode_str or "assdraw" in out_mode_str

    if is_shape:
        if an_val in (7, 4, 1):
            b_left = 0.0 - eff_left
            b_right = w_val + eff_right
        elif an_val in (9, 6, 3):
            b_left = -w_val - eff_left
            b_right = 0.0 + eff_right
        else:
            b_left = -w_val / 2.0 - eff_left
            b_right = w_val / 2.0 + eff_right

        if an_val in (7, 8, 9):
            b_top = 0.0 - eff_top
            b_bottom = h_val + eff_bottom
        elif an_val in (1, 2, 3):
            b_top = -h_val - eff_top
            b_bottom = 0.0 + eff_bottom
        else:
            b_top = -h_val / 2.0 - eff_top
            b_bottom = h_val / 2.0 + eff_bottom

        cx = (b_left + b_right) / 2.0
        cy = (b_top + b_bottom) / 2.0
    else:
        b_left = left - eff_left
        b_right = right + eff_right
        b_top = top - eff_top
        b_bottom = bottom + eff_bottom
        cx = (b_left + b_right) / 2.0
        cy = (b_top + b_bottom) / 2.0

    b_w = max(1.0, b_right - b_left)
    b_h = max(1.0, b_bottom - b_top)

    progress = 0.0 if N == 1 else round(k / (N - 1), 4)

    if ang == 0.0:
        cell_w = b_w / C
        cell_h = b_h / R
        x1 = round(b_left + active_c * cell_w - ov, 1)
        x2 = round(b_left + (active_c + 1) * cell_w + ov, 1)
        y1 = round(b_top + active_r * cell_h - ov, 1)
        y2 = round(b_top + (active_r + 1) * cell_h + ov, 1)

        if is_shape:
            clip_res = f"m {x1} {y1} l {x2} {y1} l {x2} {y2} l {x1} {y2}"
        elif is_iclip:
            clip_res = f"\\iclip({x1},{y1},{x2},{y2})"
        else:
            clip_res = f"\\clip({x1},{y1},{x2},{y2})"
    else:
        rad = math.radians(ang)
        cos_a = math.cos(rad)
        sin_a = math.sin(rad)

        span_u = b_w * abs(cos_a) + b_h * abs(sin_a)
        span_v = b_w * abs(sin_a) + b_h * abs(cos_a)

        cell_w = span_u / C
        cell_h = span_v / R

        u_min = -span_u / 2.0
        v_min = -span_v / 2.0

        u1 = u_min + active_c * cell_w - ov
        u2 = u_min + (active_c + 1) * cell_w + ov
        v1 = v_min + active_r * cell_h - ov
        v2 = v_min + (active_r + 1) * cell_h + ov

        def rot_pt(u, v):
            px = cx + u * cos_a - v * sin_a
            py = cy + u * sin_a + v * cos_a
            return round(px, 1), round(py, 1)

        p1_x, p1_y = rot_pt(u1, v1)
        p2_x, p2_y = rot_pt(u2, v1)
        p3_x, p3_y = rot_pt(u2, v2)
        p4_x, p4_y = rot_pt(u1, v2)

        ass_draw = f"m {p1_x} {p1_y} l {p2_x} {p2_y} l {p3_x} {p3_y} l {p4_x} {p4_y}"
        if is_shape:
            clip_res = ass_draw
        else:
            from domain.clipper_engine import ClipperEngine
            clip_res = ClipperEngine.format_clip_tag(ass_draw, is_iclip=is_iclip, braces=False)

    return clip_res, progress, curr_j, N, active_col, active_row


from domain.decorators import NODE_REGISTRY
NODE_REGISTRY["Shape/Manipulator"] = shape_manipulator
NODE_REGISTRY["Manipulator"] = shape_manipulator
NODE_REGISTRY["Shape/Manipulator"] = shape_manipulator
NODE_REGISTRY["Manipulator"] = shape_manipulator
NODE_REGISTRY["Shape/Transform"] = shape_transform
NODE_REGISTRY["Transform"] = shape_transform
NODE_REGISTRY["Shape/Transform"] = shape_transform
NODE_REGISTRY["Transform"] = shape_transform
NODE_REGISTRY["Shape/Concentric Borders"] = shape_concentric_borders_node
NODE_REGISTRY["Concentric Borders"] = shape_concentric_borders_node
NODE_REGISTRY["Functions/Clip Gradient"] = clip_gradient_node
NODE_REGISTRY["Clip Gradient"] = clip_gradient_node


RAW_PRESET_SHAPES = {
    "circle": "m 0 -50 b -28 -50 -50 -28 -50 0 b -50 28 -28 50 0 50 b 28 50 50 28 50 0 b 50 -28 28 -50 0 -50",
    "triangle": "m 0 -43 l -50 43 l 50 43 l 0 -43",
    "rectangle": "m -50 -50 l -50 50 l 50 50 l 50 -50 l -50 -50",
    "circangle": "m -30 -50 b -42 -50 -50 -42 -50 -30 l -50 30 b -50 42 -42 50 -30 50 l 30 50 b 42 50 50 42 50 30 l 50 -30 b 50 -42 42 -50 30 -50 l -30 -50",
    "pixel": "m -0.5 -0.5 l -0.5 0.5 l 0.5 0.5 l 0.5 -0.5",
    "pentagon": "m 0 -47.5 l -50 -11.5 l -31 47.5 l 31 47.5 l 50 -11.5 l 0 -47.5",
    "hexagon": "m 50 0 l 25 -43.301 l -25 -43.301 l -50 0 l -25 43.301 l 25 43.301 l 50 0",
    "octagon": "m -21 -50 l -50 -21 l -50 21 l -21 50 l 21 50 l 50 21 l 50 -21 l 21 -50 l -21 -50",
    "diamond": "m 0 -50 l -50 0 l 0 50 l 50 0 l 0 -50",
    "heart": "m 0 -28 b -18 -53 -50 -37 -50 -13 b -50 15 -26 18 0 53 b 25 18 50 15 50 -13 b 50 -37 18 -53 0 -28",
    "heart2t": "m 0 -25 b -18 -50 -50 -34 -50 -10 b -50 18 -26 21 0 50 b 25 21 50 18 50 -10 b 50 -34 18 -50 0 -25 m 29 -23 b 24 -25 26 -30 31 -28 b 40 -24 43 -14 43 -7 b 43 -2 37 -2 37 -7 b 37 -11 36 -20 29 -23",
    "heartb": "m 0 -25 b -18 -50 -50 -34 -50 -10 b -50 18 -26 21 0 50 b 25 21 50 18 50 -10 b 50 -34 18 -50 0 -25 l 0 -22 b 19 -48 48 -32 48 -10 b 48 16 24 19 0 47 b -25 19 -48 16 -48 -10 b -48 -32 -19 -48 0 -22",
    "shine1t": "m -50 -50 l -3 0 l -50 50 l 0 3 l 50 50 l 3 0 l 50 -50 l 0 -3 l -50 -50 m -8 0 b -8 11 8 11 8 0 b 8 -11 -8 -11 -8 0",
    "shine2t": "m -50 -50 l -5 0 l -50 50 l 0 5 l 50 50 l 5 0 l 50 -50 l 0 -5 l -50 -50 m -10 0 b -10 14 10 14 10 0 b 10 -14 -10 -14 -10 0",
    "shine3t": "m -50 -50 b -15 -11 11 15 50 50 b 15 11 -11 -15 -50 -50 m 50 -50 b 11 -15 -15 11 -50 50 b -11 15 15 -11 50 -50",
    "shine4t": "m 0 50 b 2 19 2 -19 0 -50 b -2 -19 -2 19 0 50 m -50 0 b -19 2 19 2 50 0 b 19 -2 -19 -2 -50 0",
    "clover": "m -49 46 l -46 53 b -29 46 -6 30 3 3 b 1 20 -10 35 6 45 b 22 53 30 37 27 29 b 35 33 50 29 50 16 b 50 5 37 -1 14 1 b 2 2 1 -3 18 -5 b 35 -7 44 -13 45 -24 b 46 -35 30 -43 20 -34 b 20 -53 -10 -53 -10 -32 b -10 -20 -3 -16 0 -10 b 4 -3 2 1 -3 -6 b -11 -15 -19 -27 -31 -26 b -50 -24 -50 -4 -37 0 b -50 5 -47 27 -31 26 b -11 25 -10 9 1 2 b -8 26 -27 39 -49 46",
    "feather": "m -50 -50 b -50 -30 -40 -22 -23 -16 b -40 -17 -3 -1 4 5 b 12 12 22 27 28 25 l 30 28 l 40 29 b 44 36 46 44 47 50 l 50 50 b 49 43 46 34 43 28 b 50 6 38 -9 23 -20 l 23 -11 l 19 -22 b 12 -26 5 -27 -1 -31 l -2 -26 l -5 -31 b -19 -40 -37 -38 -50 -50 m 41 24 l 38 25 b 29 -1 7 -10 -4 -15 b -28 -25 -42 -35 -48 -45 b -39 -33 -28 -27 -2 -16 b 14 -9 32 1 41 24",
    "feather2": "m 49 -17 l 37 -7 b 33 -12 25 -7 25 -2 b 19 -6 18 4 12 2 b 3 2 0 -4 -6 -4 b -12 -10 -19 -14 -29 -17 b -36 -23 -43 -25 -46 -23 b -50 -9 -39 12 -21 18 b -10 24 15 25 28 6 b 33 9 43 4 39 -5 l 50 -16",
    "gear": "m -47 20.5 l -47 20.5 l -33 19.5 l -25 28.5 l -28 42.5 l -20 47.5 l -10 36.5 l 3 36.5 l 10 49.5 l 20 46.5 l 18 32.5 l 29 23.5 l 42 28.5 l 47 19.5 l 36 10.5 l 36 -3.5 l 50 -11.5 l 46 -20.5 l 32 -18.5 l 24 -28.5 l 27 -42.5 l 20 -46.5 l 10 -35.5 l -4 -36.5 l -12 -49.5 l -20 -47.5 l -20 -31.5 l -30 -23.5 l -44 -26.5 l -49 -18.5 l -37 -8.5 l -38 3.5 l -50 11.5 l -47 20.5 m -26 -0.5 b -26 -34.5 24 -34.5 24 -0.5 b 24 33.5 -26 33.5 -26 -0.5",
    "bubble": "m 0 50 b 28 50 50 28 50 0 b 50 -28 28 -50 0 -50 b -28 -50 -50 -28 -50 0 b -50 28 -28 50 0 50 m 0 -49 b 29 -49 49 -29 49 0 b 49 26 30 43 18 46 b 12 48 16 44 0 44 b -16 44 -12 48 -18 46 b -30 43 -49 28 -49 0 b -49 -28 -28 -49 0 -49 m 38 -28 b 29 -39 25 -36 35 -26 b 42 -12 44 -17 38 -28 m -38 -35 b -38 -31 -32 -31 -32 -35 b -32 -39 -38 -39 -38 -35 m -36 -34 l -35 -20 l -34 -34 l -20 -35 l -34 -36 l -35 -50 l -36 -36 l -50 -35 m 0 44 b 13 44 11 50 2 50 b -8 50 -12 44 0 44",
    "note1t": "m 5 20 b -12 7 -28 17 -28 32 b -28 43 -19 50 -9 50 b 0 50 12 43 12 23 l 12 -35 b 18 -32 25 -25 28 -14 b 28 -32 20 -42 5 -50 l 5 20",
    "note2t": "m -17 20 b -34 7 -50 17 -50 32 b -50 43 -41 50 -31 50 b -22 50 -10 43 -10 23 l -10 -23 l 43 -32 l 43 5 b 26 -8 10 2 10 17 b 10 28 19 35 29 35 b 38 35 50 28 50 8 l 50 -50 l -17 -38 l -17 20",
    "note3t": "m -17 20 b -34 7 -50 17 -50 32 b -50 43 -41 50 -31 50 b -22 50 -10 43 -10 23 l -10 -14 l 43 -23 l 43 5 b 26 -8 10 2 10 17 b 10 28 19 35 29 35 b 38 35 50 28 50 8 l 50 -50 l -17 -38 l -17 20 m -10 -21 l -10 -32 l 43 -42 l 43 -30 l -10 -21",
    "note4t": "m -17 20 b -34 7 -50 17 -50 32 b -50 43 -41 50 -31 50 b -22 50 -10 43 -10 23 l -10 -22 l 43 -32 l 43 5 b 26 -8 10 2 10 17 b 10 28 19 35 29 35 b 38 35 50 28 50 8 l 50 -50 l -17 -38 l -17 20 m -15 23 l -15 -37 l 48 -48 l 48 9 b 48 27 37 33 29 33 b 20 33 12 27 12 17 b 12 3 26 -6 45 8 l 45 -34 l -12 -23 l -12 24 b -12 41 -23 48 -31 48 b -40 48 -48 41 -48 32 b -48 18 -34 9 -15 23",
    "star": "m -12 -11.5 l -50 -11.5 l -19 11.5 l -30 47.5 l 0 24.5 l 31 46.5 l 19 11.5 l 50 -11.5 l 12 -11.5 l 0 -47.5 l -12 -11.5",
    "star1t": "m -50 -12.5 l -21 8.5 l -17 7.5 b -13 -3.5 -8 18.5 -16 10.5 l -20 12.5 l -32 47.5 l -2 25.5 l -2 21.5 b -12 15.5 10 15.5 1 21.5 l 1 25.5 l 31 47.5 l 20 12.5 l 15 10.5 b 7 17.5 13 -3.5 16 7.5 l 21 8.5 l 50 -12.5 l 13 -12.5 l 11 -8.5 b 14 0.5 -3 -11.5 9 -11.5 l 11 -14.5 l 0 -47.5 l -12 -14.5 l -10 -11.5 b 2 -11.5 -14 1.5 -12 -8.5 l -14 -12.5 l -50 -12.5",
    "star2t": "m -19 -32 b -50 -29 -50 -29 -36 0 b -50 29 -50 29 -19 31 b 0 58 0 58 19 31 b 50 29 50 29 36 0 b 50 -29 50 -29 19 -32 b 0 -58 0 -58 -19 -32 l -17 -29 b 0 -42 0 -42 17 -29 b 36 -21 36 -21 33 0 b 36 21 36 21 17 29 b 0 42 0 42 -17 29 b -36 21 -36 21 -33 0 b -36 -21 -36 -21 -17 -29",
    "star3t": "m -19 -32 b -50 -29 -50 -29 -36 0 b -50 29 -50 29 -19 31 b 0 58 0 58 19 31 b 50 29 50 29 36 0 b 50 -29 50 -29 19 -32 b 0 -58 0 -58 -19 -32",
    "star4t": "m -25 14 l -32 3 l -50 29 l -17 29 b -8 14 3 -5 -25 14 m 0 29 l -13 29 l 0 58 l 17 29 b 8 14 -3 -5 0 29 m 25 14 l 19 25 l 50 29 l 33 0 b 16 0 -5 0 25 14 m 25 -15 l 32 -4 l 50 -29 l 17 -29 b 8 -13 -3 5 25 -15 m 0 -29 l 13 -29 l 0 -58 l -17 -29 b -8 -13 3 5 0 -29 m -25 -15 l -19 -26 l -50 -29 l -34 0 b -16 0 4 0 -25 -15",
    "star5t": "m -17 -29 l -50 -29 l 0 58 l 50 -29 l -17 -29 l 0 -58 l 50 29 l -50 29 l -17 -29",
    "star6t": "m -14 -14.5 b -50 -11.5 -50 -11.5 -23 12.5 b -30 47.5 -30 47.5 0 29.5 b 31 47.5 31 47.5 23 12.5 b 50 -11.5 50 -11.5 14 -14.5 b 0 -47.5 0 -47.5 -14 -14.5 m 11 -12.5 b 45 -9.5 45 -9.5 19 11.5 b 28 42.5 28 42.5 0 25.5 b -27 42.5 -27 42.5 -19 11.5 b -44 -9.5 -44 -9.5 -11 -12.5 b 0 -41.5 0 -41.5 11 -12.5",
    "star7t": "m -14 -14.5 b -50 -11.5 -50 -11.5 -23 12.5 b -30 47.5 -30 47.5 0 29.5 b 31 47.5 31 47.5 23 12.5 b 50 -11.5 50 -11.5 14 -14.5 b 0 -47.5 0 -47.5 -14 -14.5",
    "star8t": "m -11 -11.5 b -50 -11.5 -50 -11.5 -19 11.5 b -30 47.5 -30 47.5 0 24.5 b 31 47.5 31 47.5 19 11.5 b 50 -11.5 50 -11.5 12 -11.5 b 0 -47.5 0 -47.5 -11 -11.5",
    "star9t": "m -50 -29 l -34 0 l -50 29 l -17 29 l 0 58 l 17 29 l 50 29 l 34 0 l 50 -29 l 17 -29 l 0 -58 l -17 -29 l -50 -29 l -40 -23 l -13 -23 l 0 -46 l 13 -23 l 40 -23 l 27 0 l 40 23 l 13 23 l 0 46 l -13 23 l -40 23 l -27 0 l -40 -23",
    "star10t": "m -50 -29 l -34 0 l -50 29 l -17 29 l 0 58 l 17 29 l 50 29 l 34 0 l 50 -29 l 17 -29 l 0 -58 l -17 -29 l -50 -29",
    "sakura": "m 0 -25 l -15 -65 b -40 -55 -50 -33 -50 -4 b -50 23 -35 52 0 65 b 35 52 50 23 50 -4 b 50 -33 40 -55 15 -65 l 0 -25",
    "sakura1t": "m -9 2 b -27 2 -49 -2 -50 27 b -24 42 -16 21 -6 5 l -39 21 l -9 2 m -3 7 b -12 23 -27 40 0 55 b 26 40 12 23 2 7 l 0 44 l -3 7 m 6 5 b 16 21 23 42 50 27 b 49 -2 27 2 8 2 l 39 21 l 6 5 m -6 -5 b -16 -22 -24 -42 -50 -28 b -49 2 -27 -2 -9 -2 l -39 -22 l -6 -5 m 2 -8 b 12 -23 26 -40 0 -55 b -27 -40 -12 -23 -3 -8 l 0 -43 l 2 -8 m 8 -2 b 27 -2 49 2 50 -28 b 23 -42 16 -22 6 -5 l 39 -22 l 8 -2",
    "sakura2t": "m 0 -5 l 0 -17 l -34 -37 l -50 -29 l -50 -11 l -35 -2 l -23 -11 l -36 -21 l 0 -5 m -4 -3 l -15 -9 l -50 10 l -50 29 l -34 37 l -20 29 l -20 15 l -36 22 l -4 -3 m -4 2 l -16 10 l -16 47 l 0 57 l 16 47 l 16 31 l 2 24 l 0 43 l -4 2 m 0 5 l 0 18 l 34 37 l 50 29 l 50 10 l 35 3 l 23 10 l 37 22 l 0 5 m 4 3 l 16 8 l 50 -11 l 50 -29 l 34 -37 l 19 -29 l 20 -13 l 37 -21 l 4 3 m 4 -2 l 16 -10 l 16 -47 l 0 -57 l -16 -47 l -16 -31 l -2 -23 l 0 -43 l 4 -2",
    "sakura3t": "m -3 -6 b -25 -6 -40 -3 -50 8 l -50 23 l -38 30 b -29 30 -24 25 -19 20 b -17 14 -14 8 -11 3 l -32 12 l -3 -6 m -6 0 b -15 15 -20 29 -18 47 l -3 55 l 10 47 b 11 37 11 30 9 25 b 4 21 0 15 -2 10 l -3 34 l -6 0 m -2 3 b 5 18 16 33 32 37 l 45 29 l 45 14 b 40 9 35 7 28 5 b 23 6 16 7 10 6 l 29 20 l -2 3 m 3 2 b 21 5 41 -1 50 -9 l 50 -24 l 36 -33 b 29 -31 22 -27 18 -22 b 17 -16 15 -10 11 -5 l 30 -15 l 3 2 m 6 -2 b 15 -16 19 -31 18 -47 l 3 -55 l -11 -47 b -12 -40 -12 -34 -9 -28 b -5 -24 -1 -19 2 -14 l 3 -35 l 6 -2 m 2 -6 b -3 -21 -19 -34 -32 -40 l -46 -31 l -46 -16 b -41 -11 -35 -8 -27 -7 b -21 -9 -15 -9 -9 -9 l -28 -22 l 2 -6",
    "sakura4t": "m -8 2 l -32 2 b -50 2 -50 17 -50 29 l -25 29 b -14 29 -10 13 -3 5 l -25 16 l -8 2 m -2 8 l -15 29 b -24 44 -12 50 0 57 l 13 36 b 19 28 7 14 3 5 l 1 30 l -2 8 m 7 5 l 19 28 b 27 43 39 35 50 28 l 39 7 b 33 -2 17 0 6 0 l 28 14 l 7 5 m 8 -2 l 34 -2 b 50 -2 50 -17 50 -28 l 26 -28 b 15 -28 11 -14 3 -4 l 26 -15 l 8 -2 m 2 -8 l 14 -27 b 25 -43 12 -50 0 -57 l -12 -39 b -18 -28 -7 -17 -3 -4 l 0 -30 l 2 -8 m -6 -4 l -17 -27 b -26 -42 -40 -34 -50 -27 l -38 -7 b -31 2 -15 0 -6 0 l -25 -14 l -6 -4",
    "sakura5t": "m -7 2.5 b -17 -3.5 -46 2.5 -46 12.5 b -46 23.5 -36 37.5 -26 37.5 b -17 37.5 -23 21.5 -7 8.5 l -27 15.5 l -7 2.5 m -1 8.5 b -12 12.5 -23 40.5 -15 46.5 b -6 52.5 11 51.5 16 43.5 b 22 36.5 5 32.5 4 11.5 l -1 32.5 l -1 8.5 m 5 6.5 b 5 17.5 25 40.5 35 35.5 b 43 30.5 50 13.5 46 6.5 b 41 -2.5 30 10.5 11 3.5 l 27 16.5 l 5 6.5 m 8 -0.5 b 18 5.5 48 -0.5 48 -11.5 b 48 -21.5 37 -34.5 27 -34.5 b 18 -34.5 24 -19.5 8 -6.5 l 28 -13.5 l 8 -0.5 m 2 -6.5 b 13 -11.5 24 -40.5 16 -46.5 b 7 -52.5 -11 -50.5 -17 -42.5 b -21 -34.5 -5 -30.5 -2 -9.5 l 2 -31.5 l 2 -6.5 m -5 -6.5 b -4 -16.5 -25 -40.5 -35 -34.5 b -44 -28.5 -50 -11.5 -45 -3.5 b -40 5.5 -30 -9.5 -10 -2.5 l -27 -14.5 l -5 -6.5",
    "sakura6t": "m -4 20 b -21 24 -13 44 0 55 b 14 44 22 24 3 20 l 0 35 l -4 20 m -20 6 b -31 -7 -46 10 -50 26 b -35 32 -11 30 -17 13 l -32 16 l -20 6 m 17 13 b 11 30 35 32 50 26 b 46 10 31 -7 20 6 l 32 16 l 17 13 m 3 -21 b 22 -24 14 -45 0 -55 b -13 -45 -21 -23 -4 -21 l 0 -34 l 3 -21 m 19 -7 b 29 5 46 -12 50 -27 b 35 -33 11 -30 17 -14 l 32 -17 l 19 -7 m -16 -14 b -11 -30 -35 -33 -50 -27 b -47 -12 -28 5 -19 -7 l -32 -17 l -16 -14",
    "sakura7t": "m -4 20 b -22 24 -13 44 0 55 b 14 44 22 24 3 20 l 0 35 l -4 20 m -20 6 b -31 -7 -46 10 -50 26 b -35 32 -11 30 -17 13 l -32 16 l -20 6 m 16 13 b 11 30 35 32 50 26 b 46 10 31 -7 19 6 l 32 16 l 16 13 m 3 -21 b 22 -24 14 -45 0 -55 b -13 -45 -22 -24 -4 -21 l 0 -34 l 3 -21 m 19 -7 b 31 5 46 -12 50 -27 b 35 -33 11 -30 16 -14 l 32 -17 l 19 -7 m -17 -14 b -11 -30 -35 -33 -50 -27 b -46 -12 -31 5 -20 -7 l -32 -17 l -17 -14 m 5 -13 b 5 -21 -6 -21 -6 -13 b -6 -5 5 -5 5 -13 m 5 12 b 5 4 -6 4 -6 12 b -6 20 5 20 5 12 m -6 -7 b -6 -15 -17 -15 -17 -7 b -17 1 -6 1 -6 -7 m -6 6 b -6 -2 -17 -2 -17 6 b -17 14 -6 14 -6 6 m 16 -7 b 16 -15 5 -15 5 -7 b 5 1 16 1 16 -7 m 16 6 b 16 -2 5 -2 5 6 b 5 14 16 14 16 6",
    "snowflake1t": "m -20 -9 l -20 -2 l -30 -2 l -30 1 l -20 1 l -20 8 l -34 16 l -48 7 l -50 10 l -37 18 l -49 25 l -47 28 l -35 21 l -35 36 l -32 36 l -32 19 l -18 11 l -11 15 l -17 24 l -14 26 l -8 17 l -2 20 l -2 35 l -18 44 l -16 47 l -2 39 l -2 54 l 2 54 l 2 39 l 16 47 l 17 44 l 2 35 l 2 20 l 8 17 l 14 26 l 17 24 l 11 15 l 17 11 l 32 19 l 32 36 l 35 36 l 35 21 l 47 28 l 49 25 l 37 18 l 50 10 l 48 7 l 34 16 l 20 8 l 20 1 l 30 1 l 30 -2 l 20 -2 l 20 -9 l 34 -17 l 48 -8 l 50 -11 l 37 -19 l 49 -26 l 47 -29 l 35 -22 l 35 -38 l 32 -37 l 32 -20 l 18 -12 l 11 -16 l 17 -24 l 14 -26 l 8 -18 l 2 -21 l 2 -36 l 18 -45 l 16 -48 l 2 -40 l 2 -54 l -2 -54 l -2 -40 l -16 -48 l -18 -45 l -2 -36 l -2 -21 l -8 -18 l -14 -26 l -17 -24 l -11 -16 l -18 -12 l -32 -20 l -32 -37 l -35 -38 l -35 -22 l -47 -29 l -49 -26 l -37 -19 l -50 -11 l -48 -8 l -34 -17 l -20 -9 l -15 -9 l 0 -17 l 15 -9 l 15 8 l 0 16 l -15 8 l -15 -9",
    "snowflake2t": "m -32 -1.5 l -36 -17.5 l -44 -15.5 l -42 -7.5 l -50 -5.5 l -48 2.5 l -32 -1.5 l -29 -2.5 l -18 -4.5 l -8 0.5 l -18 6.5 l -29 4.5 l -31 12.5 l -23 13.5 l -27 15.5 l -42 12.5 l -45 19.5 l -37 21.5 l -39 29.5 l -31 30.5 l -27 15.5 l -23 13.5 l -25 21.5 l -17 23.5 l -15 13.5 l -4 7.5 l -4 18.5 l -12 25.5 l -15 28.5 l -28 40.5 l -22 46.5 l -15 40.5 l -8 46.5 l -2 40.5 l -15 28.5 l -12 25.5 l -5 31.5 l 0 26.5 l 6 31.5 l 12 25.5 l 15 28.5 l 2 40.5 l 9 46.5 l 15 40.5 l 21 46.5 l 28 39.5 l 15 28.5 l 12 25.5 l 4 18.5 l 4 7.5 l 15 13.5 l 17 23.5 l 25 21.5 l 23 13.5 l 27 15.5 l 30 30.5 l 39 29.5 l 37 21.5 l 45 20.5 l 43 12.5 l 27 15.5 l 23 13.5 l 30 12.5 l 28 4.5 l 18 6.5 l 8 0.5 l 18 -4.5 l 28 -2.5 l 31 -1.5 l 47 2.5 l 50 -5.5 l 42 -7.5 l 44 -15.5 l 36 -17.5 l 31 -1.5 l 28 -2.5 l 30 -9.5 l 23 -11.5 l 25 -20.5 l 17 -22.5 l 17 -25.5 l 34 -20.5 l 36 -28.5 l 27 -31.5 l 29 -39.5 l 21 -41.5 l 17 -25.5 l 17 -22.5 l 15 -11.5 l 4 -6.5 l 4 -17.5 l 13 -24.5 l 7 -30.5 l 0 -24.5 l 0 -29.5 l 12 -40.5 l 6 -46.5 l 0 -40.5 l -6 -46.5 l -12 -40.5 l 0 -29.5 l 0 -24.5 l -7 -30.5 l -13 -24.5 l -4 -17.5 l -4 -6.5 l -15 -11.5 l -17 -22.5 l -17 -25.5 l -21 -41.5 l -29 -39.5 l -27 -31.5 l -36 -28.5 l -34 -20.5 l -17 -25.5 l -17 -22.5 l -25 -20.5 l -23 -11.5 l -31 -9.5 l -29 -2.5",
    "snowflake3t": "m -25 -8 l -39 -12 l -50 0 l -39 12 l -25 8 l -31 17 l -33 14 l -44 19 l -36 21 l -39 28 l -28 22 l -30 19 l -18 18 l -28 27 l -26 43 l -11 39 l -6 27 l -1 36 l -6 36 l -6 47 l 0 40 l 6 47 l 6 36 l 1 36 l 6 27 l 11 39 l 26 43 l 28 27 l 18 18 l 30 19 l 28 22 l 38 28 l 36 21 l 44 20 l 33 14 l 31 17 l 25 8 l 38 12 l 50 0 l 38 -12 l 25 -8 l 31 -17 l 33 -14 l 44 -20 l 36 -21 l 38 -29 l 28 -23 l 30 -19 l 18 -18 l 28 -28 l 26 -43 l 11 -39 l 6 -27 l 1 -36 l 6 -36 l 6 -47 l 0 -40 l -6 -47 l -6 -36 l -1 -36 l -7 -27 l -11 -39 l -26 -43 l -28 -28 l -18 -18 l -30 -19 l -28 -23 l -39 -29 l -36 -21 l -44 -20 l -33 -14 l -31 -17 l -25 -8 l -4 0 b -12 0 -21 10 -31 0 l -22 -6 l -4 0 l -2 -4 b -7 -11 -21 -12 -16 -28 l -8 -23 l -2 -4 l 2 -4 l 8 -23 l 16 -28 b 21 -12 6 -11 2 -4 l 4 0 l 22 -6 l 31 -1 b 21 10 12 0 4 0 l 2 4 b 7 11 21 12 16 28 l 8 23 l 2 4 l -2 4 l -8 23 l -16 28 b -21 12 -8 11 -2 4 l -4 0",
    "flower1t": "m -6 -3.5 b -20 -6.5 -25 -29.5 -50 -11.5 b -40 18.5 -28 20.5 -10 8.5 b -17 21.5 -40 18.5 -30 47.5 b 0 47.5 6 36.5 0 14.5 b 11 27.5 0 47.5 31 47.5 b 40 18.5 31 8.5 10 8.5 b 26 2.5 40 18.5 50 -11.5 b 25 -29.5 15 -25.5 6 -3.5 b 7 -21.5 25 -29.5 0 -47.5 b -25 -29.5 -22 -14.5 -6 -3.5",
    "flower2t": "m -6 -3.5 b -20 -6.5 -25 -29.5 -50 -11.5 b -40 18.5 -28 20.5 -10 8.5 b -17 21.5 -40 18.5 -30 47.5 b 0 47.5 6 36.5 0 14.5 b 11 27.5 0 47.5 31 47.5 b 40 18.5 31 8.5 10 8.5 b 26 2.5 40 18.5 50 -11.5 b 25 -29.5 15 -25.5 6 -3.5 b 7 -21.5 25 -29.5 0 -47.5 b -25 -29.5 -22 -14.5 -6 -3.5 m -7 -32.5 b -7 -41.5 5 -41.5 5 -32.5 b 5 -23.5 -7 -23.5 -7 -32.5 m -41 -5.5 b -41 -14.5 -29 -14.5 -29 -5.5 b -29 3.5 -41 3.5 -41 -5.5 m -27 34.5 b -27 25.5 -15 25.5 -15 34.5 b -15 43.5 -27 43.5 -27 34.5 m 16 34.5 b 16 25.5 28 25.5 28 34.5 b 28 43.5 16 43.5 16 34.5 m 28 -7.5 b 28 -16.5 40 -16.5 40 -7.5 b 40 1.5 28 1.5 28 -7.5",
    "flower3t": "m -6 -6 b -20 -9 -25 -32 -50 -14 b -40 16 -28 18 -10 6 b -17 19 -40 16 -30 45 b 0 45 6 34 0 12 b 11 25 0 45 31 45 b 40 16 31 6 10 6 b 26 0 40 16 50 -14 b 25 -32 15 -28 6 -6 b 7 -24 25 -32 0 -50 b -25 -32 -22 -17 -6 -6 m -31 -27 b -31 -36 -19 -36 -19 -27 b -19 -18 -31 -18 -31 -27 m -42 19 b -42 10 -30 10 -30 19 b -30 28 -42 28 -42 19 m -2 41 b -2 32 10 32 10 41 b 10 50 -2 50 -2 41 m 33 12 b 33 3 45 3 45 12 b 45 21 33 21 33 12 m 14 -33 b 14 -42 26 -42 26 -33 b 26 -24 14 -24 14 -33 m -6 2 b -6 -7 6 -7 6 2 b 6 11 -6 11 -6 2",
    "flower4t": "m 0 3 b -19 9 -40 16 -30 45 b 0 45 0 23 0 3 b 0 23 0 45 31 45 b 40 16 19 9 0 3 b 19 9 40 16 50 -14 b 25 -32 12 -14 0 3 b 12 -14 25 -32 0 -50 b -25 -32 -12 -14 0 3 b -12 -14 -25 -32 -50 -14 b -40 16 -19 9 0 3 b -50 5 -38 -30 0 3 b -19 -43 20 -43 0 3 b 37 -30 50 5 0 3 b 43 29 12 50 0 3 b -12 50 -43 29 0 3 m -45 -11 b -45 -18 -35 -18 -35 -11 b -35 -4 -45 -4 -45 -11 m 34 -11 b 34 -18 44 -18 44 -11 b 44 -4 34 -4 34 -11 m -5 -39 b -5 -46 5 -46 5 -39 b 5 -32 -5 -32 -5 -39 m -29 37 b -29 30 -19 30 -19 37 b -19 44 -29 44 -29 37 m 20 37 b 20 30 30 30 30 37 b 30 44 20 44 20 37",
    "flower5t": "m 0 3 b -19 9 -40 16 -30 45 b 0 45 0 23 0 3 b 0 23 0 45 31 45 b 40 16 19 9 0 3 b 19 9 40 16 50 -14 b 25 -32 12 -14 0 3 b 12 -14 25 -32 0 -50 b -25 -32 -12 -14 0 3 b -12 -14 -25 -32 -50 -14 b -40 16 -19 9 0 3 b -50 5 -38 -30 0 3 b -19 -43 20 -43 0 3 b 37 -30 50 5 0 3 b 43 29 12 50 0 3 b -12 50 -43 29 0 3",
    "flower6t": "m 0 5.5 b -19 11.5 -40 18.5 -30 47.5 b 0 47.5 0 25.5 0 5.5 b 0 25.5 0 47.5 31 47.5 b 40 18.5 19 11.5 0 5.5 b 19 11.5 40 18.5 50 -11.5 b 25 -29.5 12 -11.5 0 5.5 b 12 -11.5 25 -29.5 0 -47.5 b -25 -29.5 -12 -11.5 0 5.5 b -12 -11.5 -25 -29.5 -50 -11.5 b -40 18.5 -19 11.5 0 5.5 b -12 21.5 -4 43.5 -27 43.5 b -34 21.5 -12 21.5 0 5.5 b -19 -1.5 -36 13.5 -44 -9.5 b -26 -23.5 -19 -1.5 0 5.5 b 0 -14.5 -19 -27.5 0 -41.5 b 19 -27.5 0 -14.5 0 5.5 b 19 -1.5 25 -22.5 44 -9.5 b 37 13.5 19 -1.5 0 5.5 b 12 21.5 35 20.5 28 43.5 b 4 43.5 12 21.5 0 5.5 m -6 -28.5 b -6 -19.5 6 -19.5 6 -28.5 b 6 -37.5 -6 -37.5 -6 -28.5 m -26 32.5 b -26 41.5 -14 41.5 -14 32.5 b -14 23.5 -26 23.5 -26 32.5 m 14 32.5 b 14 41.5 26 41.5 26 32.5 b 26 23.5 14 23.5 14 32.5 m -38 -5.5 b -38 3.5 -26 3.5 -26 -5.5 b -26 -14.5 -38 -14.5 -38 -5.5 m 26 -5.5 b 26 3.5 38 3.5 38 -5.5 b 38 -14.5 26 -14.5 26 -5.5 m -10 5.5 b -10 19.5 10 19.5 10 5.5 b 10 -7.5 -10 -7.5 -10 5.5",
    "flower7t": "m 0 5.5 b -19 11.5 -40 18.5 -30 47.5 b 0 47.5 0 25.5 0 5.5 b 0 25.5 0 47.5 31 47.5 b 40 18.5 19 11.5 0 5.5 b 19 11.5 40 18.5 50 -11.5 b 25 -29.5 12 -11.5 0 5.5 b 12 -11.5 25 -29.5 0 -47.5 b -25 -29.5 -12 -11.5 0 5.5 b -12 -11.5 -25 -29.5 -50 -11.5 b -40 18.5 -19 11.5 0 5.5 b -12 21.5 -4 43.5 -27 43.5 b -34 21.5 -12 21.5 0 5.5 b -19 -1.5 -36 13.5 -44 -9.5 b -26 -23.5 -19 -1.5 0 5.5 b 0 -14.5 -19 -27.5 0 -41.5 b 19 -27.5 0 -14.5 0 5.5 b 19 -1.5 25 -22.5 44 -9.5 b 37 13.5 19 -1.5 0 5.5 b 12 21.5 35 20.5 28 43.5 b 4 43.5 12 21.5 0 5.5 m -6 -28.5 b -6 -19.5 6 -19.5 6 -28.5 b 6 -37.5 -6 -37.5 -6 -28.5 m -26 32.5 b -26 41.5 -14 41.5 -14 32.5 b -14 23.5 -26 23.5 -26 32.5 m 14 32.5 b 14 41.5 26 41.5 26 32.5 b 26 23.5 14 23.5 14 32.5 m -38 -5.5 b -38 3.5 -26 3.5 -26 -5.5 b -26 -14.5 -38 -14.5 -38 -5.5 m 26 -5.5 b 26 3.5 38 3.5 38 -5.5 b 38 -14.5 26 -14.5 26 -5.5",
    "flower8t": "m 0 5.5 b -19 11.5 -40 18.5 -30 47.5 b 0 47.5 0 25.5 0 5.5 b 0 25.5 0 47.5 31 47.5 b 40 18.5 19 11.5 0 5.5 b 19 11.5 40 18.5 50 -11.5 b 25 -29.5 12 -11.5 0 5.5 b 12 -11.5 25 -29.5 0 -47.5 b -25 -29.5 -12 -11.5 0 5.5 b -12 -11.5 -25 -29.5 -50 -11.5 b -40 18.5 -19 11.5 0 5.5 b -12 21.5 -4 43.5 -27 43.5 b -34 21.5 -12 21.5 0 5.5 b -19 -1.5 -36 13.5 -44 -9.5 b -26 -23.5 -19 -1.5 0 5.5 b 0 -14.5 -19 -27.5 0 -41.5 b 19 -27.5 0 -14.5 0 5.5 b 19 -1.5 25 -22.5 44 -9.5 b 37 13.5 19 -1.5 0 5.5 b 12 21.5 35 20.5 28 43.5 b 4 43.5 12 21.5 0 5.5",
    "flower9t": "m 0 5.5 b -19 11.5 -40 18.5 -30 47.5 b 0 47.5 0 25.5 0 5.5 b 0 25.5 0 47.5 31 47.5 b 40 18.5 19 11.5 0 5.5 b 19 11.5 40 18.5 50 -11.5 b 25 -29.5 12 -11.5 0 5.5 b 12 -11.5 25 -29.5 0 -47.5 b -25 -29.5 -12 -11.5 0 5.5 b -12 -11.5 -25 -29.5 -50 -11.5 b -40 18.5 -19 11.5 0 5.5",
    "flower10t": "m 0 3 b -19 9 -40 16 -30 45 b 0 45 0 23 0 3 b 0 23 0 45 31 45 b 40 16 19 9 0 3 b 19 9 40 16 50 -14 b 25 -32 12 -14 0 3 b 12 -14 25 -32 0 -50 b -25 -32 -12 -14 0 3 b -12 -14 -25 -32 -50 -14 b -40 16 -19 9 0 3 b -50 5 -38 -30 0 3 b -19 -43 20 -43 0 3 b 37 -30 50 5 0 3 b 43 29 12 50 0 3 b -12 50 -43 29 0 3 m -39 14 b -39 21 -29 21 -29 14 b -29 7 -39 7 -39 14 m 30 14 b 30 21 40 21 40 14 b 40 7 30 7 30 14 m -5 39 b -5 46 5 46 5 39 b 5 32 -5 32 -5 39 m -26 -27 b -26 -20 -16 -20 -16 -27 b -16 -34 -26 -34 -26 -27 m 16 -27 b 16 -20 26 -20 26 -27 b 26 -34 16 -34 16 -27",
    "flower11t": "m 50 30 b 29 41 7 31 7 4 b 30 17 50 -21 50 30 m -1 8 b -1 34 42 34 -1 58 b -22 46 -25 22 -1 8 m -9 4 b -31 17 -12 52 -50 30 b -50 7 -32 -10 -9 4 m -9 -4 b -30 -18 -50 19 -50 -30 b -31 -41 -9 -32 -9 -4 m -1 -9 b -1 -35 -42 -35 -1 -58 b 18 -47 21 -22 -1 -9 m 7 -4 b 30 -18 8 -53 50 -30 b 50 -4 31 9 7 -4",
    "flower12t": "m -50 29 b -29 41 -7 31 -7 4 b -30 17 -50 -20 -50 29 m 0 8 b 0 34 -42 34 0 58 b 21 45 24 22 0 8 m 7 4 b 30 17 11 51 50 29 b 50 7 31 -9 7 4 m 7 -4 b 29 -17 50 19 50 -29 b 30 -41 7 -31 7 -4 m 0 -8 b 0 -34 42 -34 0 -58 b -20 -47 -23 -21 0 -8 m -7 -4 b -30 -17 -8 -54 -50 -29 b -50 -4 -31 9 -7 -4 m -6 0 b -6 8 6 8 6 0 b 6 -8 -6 -8 -6 0 m -26 24 b -26 32 -38 32 -38 24 b -38 16 -26 16 -26 24 m 10 39 b 10 47 -2 47 -2 39 b -2 31 10 31 10 39 m 43 18 b 43 26 31 26 31 18 b 31 10 43 10 43 18 m 41 -24 b 41 -16 29 -16 29 -24 b 29 -32 41 -32 41 -24 m 4 -41 b 4 -33 -8 -33 -8 -41 b -8 -49 4 -49 4 -41 m -30 -19 b -30 -11 -42 -11 -42 -19 b -42 -27 -30 -27 -30 -19",
    "flower13t": "m -50 29 b -29 41 -7 31 -7 4 b -30 17 -50 -20 -50 29 m 0 8 b 0 34 -42 34 0 58 b 21 45 24 22 0 8 m 7 4 b 30 17 11 51 50 29 b 50 7 31 -9 7 4 m 7 -4 b 29 -17 50 19 50 -29 b 30 -41 7 -31 7 -4 m 0 -8 b 0 -34 42 -34 0 -58 b -20 -47 -23 -21 0 -8 m -7 -4 b -30 -17 -8 -54 -50 -29 b -50 -4 -31 9 -7 -4 m -6 0 b -6 8 6 8 6 0 b 6 -8 -6 -8 -6 0",
    "flower14t": "m -50 29 b -29 41 -7 31 -7 4 b -30 17 -50 -20 -50 29 m 0 8 b 0 34 -42 34 0 58 b 21 45 24 22 0 8 m 7 4 b 30 17 11 51 50 29 b 50 7 31 -9 7 4 m 7 -4 b 29 -17 50 19 50 -29 b 30 -41 7 -31 7 -4 m 0 -8 b 0 -34 42 -34 0 -58 b -20 -47 -23 -21 0 -8 m -7 -4 b -30 -17 -8 -54 -50 -29 b -50 -4 -31 9 -7 -4 m -6 0 b -6 8 6 8 6 0 b 6 -8 -6 -8 -6 0",
    "flower15t": "m -20 12 l -17 3 b -34 0 -50 0 -50 29 b -26 43 -17 29 -12 15 l -20 12 m 0 25 l -6 18 b -17 29 -26 43 0 58 b 26 43 18 29 6 18 l 0 25 m 20 12 l 12 15 b 18 29 26 43 50 29 b 50 0 34 0 17 3 l 20 12 m 20 -12 l 17 -3 b 34 0 50 0 50 -29 b 26 -43 17 -29 12 -14 l 20 -12 m 0 -24 l 6 -17 b 17 -29 26 -43 0 -58 b -26 -43 -17 -29 -6 -17 l 0 -24 m -20 -12 l -12 -14 b -17 -29 -26 -43 -50 -29 b -50 0 -34 0 -17 -3 l -20 -12 m -50 -24 b -50 -34 -36 -34 -36 -24 b -36 -14 -50 -14 -50 -24 m -50 24 b -50 14 -36 14 -36 24 b -36 34 -50 34 -50 24 m -7 49 b -7 39 7 39 7 49 b 7 59 -7 59 -7 49 m -7 -49 b -7 -59 7 -59 7 -49 b 7 -39 -7 -39 -7 -49 m 36 24 b 36 14 50 14 50 24 b 50 34 36 34 36 24 m 36 -24 b 36 -34 50 -34 50 -24 b 50 -14 36 -14 36 -24",
    "flower16t": "m -20 12 l -17 3 b -34 0 -50 0 -50 29 b -26 44 -17 29 -12 15 l -20 12 m 0 25 l -6 18 b -17 29 -26 44 0 58 b 26 44 18 29 6 18 l 0 25 m 20 12 l 12 15 b 18 29 26 44 50 29 b 50 0 34 0 17 3 l 20 12 m 20 -12 l 17 -3 b 34 0 50 0 50 -29 b 26 -44 17 -29 12 -14 l 20 -12 m 0 -24 l 6 -17 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -6 -17 l 0 -24 m -20 -12 l -12 -14 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 -3 l -20 -12 m -24 -29 b -24 -39 -10 -39 -10 -29 b -10 -19 -24 -19 -24 -29 m 10 -29 b 10 -39 24 -39 24 -29 b 24 -19 10 -19 10 -29 m -41 0 b -41 -10 -27 -10 -27 0 b -27 10 -41 10 -41 0 m 27 0 b 27 -10 41 -10 41 0 b 41 10 27 10 27 0 m -24 29 b -24 19 -10 19 -10 29 b -10 39 -24 39 -24 29 m 10 29 b 10 19 24 19 24 29 b 24 39 10 39 10 29",
    "flower17t": "m -20 12 l -17 3 b -34 0 -50 0 -50 29 b -26 44 -17 29 -12 15 l -20 12 m 0 25 l -6 18 b -17 29 -26 44 0 58 b 26 44 18 29 6 18 l 0 25 m 20 12 l 12 15 b 18 29 26 44 50 29 b 50 0 34 0 17 3 l 20 12 m 20 -12 l 17 -3 b 34 0 50 0 50 -29 b 26 -44 17 -29 12 -14 l 20 -12 m 0 -24 l 6 -17 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -6 -17 l 0 -24 m -20 -12 l -12 -14 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 -3 l -20 -12",
    "flower18t": "m -20 12 l -17 3 b -34 0 -50 0 -50 29 b -26 44 -17 29 -12 15 l -20 12 m 0 24 l -7 17 b -17 29 -26 44 0 58 b 26 44 18 29 7 17 l 0 24 m 20 12 l 12 15 b 18 29 26 44 50 29 b 50 0 34 0 17 3 l 20 12 m 20 -12 l 17 -3 b 34 0 50 0 50 -29 b 26 -44 17 -29 12 -14 l 20 -12 m 0 -24 l 7 -16 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -7 -16 l 0 -24 m -20 -12 l -12 -14 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 -3 l -20 -12 m 8 -24 l -8 -24 l 0 -37 l 8 -24 m 32 -18 l 24 -5 l 16 -18 l 32 -18 m -16 -18 l -24 -5 l -32 -18 l -16 -18 m 8 24 l 0 37 l -8 24 l 8 24 m -16 18 l -32 18 l -24 5 l -16 18 m 32 18 l 16 18 l 24 5 l 32 18 m -45 -23 b -45 -30 -35 -30 -35 -23 b -35 -16 -45 -16 -45 -23 m -45 23 b -45 16 -35 16 -35 23 b -35 30 -45 30 -45 23 m 35 23 b 35 16 45 16 45 23 b 45 30 35 30 35 23 m 35 -23 b 35 -30 45 -30 45 -23 b 45 -16 35 -16 35 -23 m -5 46 b -5 39 5 39 5 46 b 5 53 -5 53 -5 46 m -5 -46 b -5 -53 5 -53 5 -46 b 5 -39 -5 -39 -5 -46",
    "flower19t": "m -20 12 l -17 3 b -34 0 -50 0 -50 29 b -26 44 -17 29 -12 15 l -20 12 m 0 24 l -7 17 b -17 29 -26 44 0 58 b 26 44 18 29 7 17 l 0 24 m 20 12 l 12 15 b 18 29 26 44 50 29 b 50 0 34 0 17 3 l 20 12 m 20 -12 l 17 -3 b 34 0 50 0 50 -29 b 26 -44 17 -29 12 -14 l 20 -12 m 0 -24 l 7 -16 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -7 -16 l 0 -24 m -20 -12 l -12 -14 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 -3 l -20 -12 m 8 -24 l -8 -24 l 0 -37 l 8 -24 m 32 -18 l 24 -5 l 16 -18 l 32 -18 m -16 -18 l -24 -5 l -32 -18 l -16 -18 m 8 24 l 0 37 l -8 24 l 8 24 m -16 18 l -32 18 l -24 5 l -16 18 m 32 18 l 16 18 l 24 5 l 32 18",
    "flower20t": "m -20 12 l -17 0 b -34 0 -50 0 -50 29 b -26 44 -17 29 -9 14 l -20 12 m 0 23 l -9 14 b -17 29 -26 44 0 58 b 26 44 18 29 9 14 l 0 23 m 20 12 l 9 14 b 18 29 26 44 50 29 b 50 0 34 0 17 0 l 20 12 m 20 -12 l 17 0 b 34 0 50 0 50 -29 b 26 -44 17 -29 9 -15 l 20 -12 m 0 -24 l 9 -15 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -9 -15 l 0 -24 m -20 -12 l -9 -15 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 0 l -20 -12 m -31 -15 b -31 -23 -19 -23 -19 -15 b -19 -7 -31 -7 -31 -15 m -31 15 b -31 7 -19 7 -19 15 b -19 23 -31 23 -31 15 m 19 -15 b 19 -23 31 -23 31 -15 b 31 -7 19 -7 19 -15 m 19 15 b 19 7 31 7 31 15 b 31 23 19 23 19 15 m -6 29 b -6 21 6 21 6 29 b 6 37 -6 37 -6 29 m -6 -30 b -6 -38 6 -38 6 -30 b 6 -22 -6 -22 -6 -30 m -6 0 b -6 -8 6 -8 6 0 b 6 8 -6 8 -6 0 m -50 0 b -50 -8 -38 -8 -38 0 b -38 8 -50 8 -50 0 m 38 0 b 38 -8 50 -8 50 0 b 50 8 38 8 38 0 m -28 38 b -28 30 -16 30 -16 38 b -16 46 -28 46 -28 38 m 16 -38 b 16 -46 28 -46 28 -38 b 28 -30 16 -30 16 -38 m -28 -38 b -28 -46 -16 -46 -16 -38 b -16 -30 -28 -30 -28 -38 m 17 38 b 17 30 29 30 29 38 b 29 46 17 46 17 38",
    "flower21t": "m -20 12 l -17 0 b -34 0 -50 0 -50 29 b -26 44 -17 29 -9 14 l -20 12 m 0 23 l -9 14 b -17 29 -26 44 0 58 b 26 44 18 29 9 14 l 0 23 m 20 12 l 9 14 b 18 29 26 44 50 29 b 50 0 34 0 17 0 l 20 12 m 20 -12 l 17 0 b 34 0 50 0 50 -29 b 26 -44 17 -29 9 -15 l 20 -12 m 0 -24 l 9 -15 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -9 -15 l 0 -24 m -20 -12 l -9 -15 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 0 l -20 -12 m -50 0 b -50 -8 -38 -8 -38 0 b -38 8 -50 8 -50 0 m 38 0 b 38 -8 50 -8 50 0 b 50 8 38 8 38 0 m -28 38 b -28 30 -16 30 -16 38 b -16 46 -28 46 -28 38 m 16 -38 b 16 -46 28 -46 28 -38 b 28 -30 16 -30 16 -38 m -28 -38 b -28 -46 -16 -46 -16 -38 b -16 -30 -28 -30 -28 -38 m 17 38 b 17 30 29 30 29 38 b 29 46 17 46 17 38",
    "flower22t": "m -20 12 l -17 0 b -34 0 -50 0 -50 29 b -26 44 -17 29 -9 14 l -20 12 m 0 23 l -9 14 b -17 29 -26 44 0 58 b 26 44 18 29 9 14 l 0 23 m 20 12 l 9 14 b 18 29 26 44 50 29 b 50 0 34 0 17 0 l 20 12 m 20 -12 l 17 0 b 34 0 50 0 50 -29 b 26 -44 17 -29 9 -15 l 20 -12 m 0 -24 l 9 -15 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -9 -15 l 0 -24 m -20 -12 l -9 -15 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 0 l -20 -12 m -31 -15 b -31 -23 -19 -23 -19 -15 b -19 -7 -31 -7 -31 -15 m -31 15 b -31 7 -19 7 -19 15 b -19 23 -31 23 -31 15 m 19 -15 b 19 -23 31 -23 31 -15 b 31 -7 19 -7 19 -15 m 19 15 b 19 7 31 7 31 15 b 31 23 19 23 19 15 m -6 29 b -6 21 6 21 6 29 b 6 37 -6 37 -6 29 m -6 -30 b -6 -38 6 -38 6 -30 b 6 -22 -6 -22 -6 -30 m -6 0 b -6 -8 6 -8 6 0 b 6 8 -6 8 -6 0",
    "flower23t": "m -20 12 l -17 0 b -34 0 -50 0 -50 29 b -26 44 -17 29 -9 14 l -20 12 m 0 23 l -9 14 b -17 29 -26 44 0 58 b 26 44 18 29 9 14 l 0 23 m 20 12 l 9 14 b 18 29 26 44 50 29 b 50 0 34 0 17 0 l 20 12 m 20 -12 l 17 0 b 34 0 50 0 50 -29 b 26 -44 17 -29 9 -15 l 20 -12 m 0 -24 l 9 -15 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -9 -15 l 0 -24 m -20 -12 l -9 -15 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 0 l -20 -12 m 6 -10 l 28 -16 l 11 0 l 28 17 l 6 9 l 0 30 l -6 9 l -27 17 l -11 0 l -27 -16 l -6 -10 l 0 -30 l 6 -10",
    "flower24t": "m -20 12 l -17 0 b -34 0 -50 0 -50 29 b -26 44 -17 29 -9 14 l -20 12 m 0 23 l -9 14 b -17 29 -26 44 0 58 b 26 44 18 29 9 14 l 0 23 m 20 12 l 9 14 b 18 29 26 44 50 29 b 50 0 34 0 17 0 l 20 12 m 20 -12 l 17 0 b 34 0 50 0 50 -29 b 26 -44 17 -29 9 -15 l 20 -12 m 0 -24 l 9 -15 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -9 -15 l 0 -24 m -20 -12 l -9 -15 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 0 l -20 -12 m 6 -10 l 44 -25 l 11 0 l 44 26 l 6 9 l 0 51 l -6 9 l -44 26 l -11 0 l -44 -25 l -6 -10 l 0 -50 l 6 -10",
    "flower25t": "m -20 12 l -17 0 b -34 0 -50 0 -50 29 b -26 44 -17 29 -9 14 l -20 12 m 0 23 l -9 14 b -17 29 -26 44 0 58 b 26 44 18 29 9 14 l 0 23 m 20 12 l 9 14 b 18 29 26 44 50 29 b 50 0 34 0 17 0 l 20 12 m 20 -12 l 17 0 b 34 0 50 0 50 -29 b 26 -44 17 -29 9 -15 l 20 -12 m 0 -24 l 9 -15 b 17 -29 26 -44 0 -58 b -26 -44 -17 -29 -9 -15 l 0 -24 m -20 -12 l -9 -15 b -17 -29 -26 -44 -50 -29 b -50 0 -34 0 -17 0 l -20 -12",
    "flower26t": "m 0 0 b -17 43 -6 55 0 55 b 4 55 14 43 0 0 b 28 33 45 31 47 28 b 50 24 44 8 0 0 b -44 8 -50 24 -48 28 b -46 31 -29 33 0 0 b -29 -32 -46 -30 -48 -27 b -50 -24 -44 -9 0 0 b 44 -9 50 -24 47 -27 b 45 -30 28 -32 0 0 b 14 -41 3 -55 0 -55 b -5 -55 -17 -41 0 0 m 50 0 b 50 -13 33 -13 33 0 b 33 13 50 13 50 0 m -33 0 b -33 -13 -50 -13 -50 0 b -50 13 -33 13 -33 0 m 28 36 b 28 23 11 23 11 36 b 11 48 28 48 28 36 m -13 36 b -13 23 -30 23 -30 36 b -30 48 -13 48 -13 36 m 28 -36 b 28 -48 11 -48 11 -36 b 11 -23 28 -23 28 -36 m -13 -36 b -13 -48 -30 -48 -30 -36 b -30 -23 -13 -23 -13 -36 m 12 0 b 12 -17 -12 -17 -12 0 b -12 17 12 17 12 0",
    "flower27t": "m 0 0 b -15 43 -5 55 0 55 b 5 55 15 43 0 0 b 29 33 46 32 48 28 b 50 25 45 8 0 0 b -43 8 -50 25 -48 28 b -46 32 -29 33 0 0 b -29 -32 -46 -30 -48 -27 b -50 -24 -43 -8 0 0 b 45 -8 50 -24 48 -27 b 46 -30 29 -32 0 0 b 15 -41 5 -55 0 -55 b -5 -55 -15 -41 0 0 m 12 0 b 12 -17 -12 -17 -12 0 b -12 17 12 17 12 0",
    "flower28t": "m 0 0 b -15 43 -5 55 0 55 b 5 55 15 43 0 0 b 29 33 46 32 48 28 b 50 25 45 8 0 0 b -43 8 -50 25 -48 28 b -46 32 -29 33 0 0 b -29 -32 -46 -30 -48 -27 b -50 -24 -43 -8 0 0 b 45 -8 50 -24 48 -27 b 46 -30 29 -32 0 0 b 15 -41 5 -55 0 -55 b -5 -55 -15 -41 0 0",
    "flower29t": "m 0 0 b -17 43 -6 55 0 55 b 4 55 14 43 0 0 b 28 33 45 31 47 28 b 50 24 44 8 0 0 b -44 8 -50 24 -48 28 b -46 31 -29 33 0 0 b -29 -32 -46 -30 -48 -27 b -50 -24 -44 -9 0 0 b 44 -9 50 -24 47 -27 b 45 -30 28 -32 0 0 b 14 -41 3 -55 0 -55 b -5 -55 -17 -41 0 0 m 50 0 b 50 -13 33 -13 33 0 b 33 13 50 13 50 0 m -33 0 b -33 -13 -50 -13 -50 0 b -50 13 -33 13 -33 0 m 28 36 b 28 23 11 23 11 36 b 11 48 28 48 28 36 m -13 36 b -13 23 -30 23 -30 36 b -30 48 -13 48 -13 36 m 28 -36 b 28 -48 11 -48 11 -36 b 11 -23 28 -23 28 -36 m -13 -36 b -13 -48 -30 -48 -30 -36 b -30 -23 -13 -23 -13 -36",
    "crystal17": "m 6 0 l 14 50 l -12 28 l 6 0 m 6 0 l -26 50 l -50 15 l 6 0 m 6 0 l -50 15 l -22 -11 l 6 0 m 6 0 l -19 -50 l -50 -22 l 6 0 m 6 0 l 28 -50 l -8 -28 l 6 0 m 6 0 l 50 -10 l 18 -27 l 6 0 m 6 0 l 50 -10 l 11 30 l 6 0 m 50 -10 l 11 30 l 6 0 m 50 -10 l 27 14 l 50 50 l 50 -10 m 11 30 l 50 50 l 27 14 l 11 30 m 11 30 l 14 50 l 50 50 l 11 30 m -12 28 l -26 50 l 14 50 l -12 28 m -50 15 l -50 50 l -26 50 l -50 15 m -50 -22 l -50 15 l -22 -11 l -50 -22 m -19 -50 l -50 -50 l -50 -22 l -19 -50 m 28 -50 l -19 -50 l -8 -28 l 28 -50 m 50 -50 l 18 -27 l 50 -10 l 50 -50 m 50 -50 l 28 -50 l 18 -27 l 50 -50",
    "geometric10": "m -50 0 l -50 50 l 50 50 l 50 0 l 40 0 l 40 40 l -40 40 l -40 0 l -50 0 m -50 0 l -40 0 l -40 -40 l 40 -40 l 40 0 l 50 0 l 50 -50 l -50 -50 l -50 0 m 0 40 l 0 30 l -30 30 l -30 -30 l 0 -30 l 0 -40 l -40 -40 l -40 40 l 0 40 m 0 40 l 40 40 l 40 -40 l 0 -40 l 0 -30 l 30 -30 l 30 30 l 0 30 l 0 40 m -30 0 l -30 30 l 30 30 l 30 0 l 20 0 l 20 20 l -20 20 l -20 0 l -30 0 m -30 0 l -20 0 l -20 -20 l 20 -20 l 20 0 l 30 0 l 30 -30 l -30 -30 l -30 0 m 0 20 l 0 10 l -10 10 l -10 -10 l 0 -10 l 0 -20 l -20 -20 l -20 20 l 0 20 m 0 20 l 20 20 l 20 -20 l 0 -20 l 0 -10 l 10 -10 l 10 10 l 0 10 l 0 20 m -10 0 l -10 10 l 10 10 l 10 0 l -10 0 m -10 0 l 10 0 l 10 -10 l -10 -10 l -10 0",
    "diagonal13r": "m -35 -50 l -50 -50 l -50 -35 l -35 -50 m -35 -50 l -50 -35 l -50 -20 l -20 -50 l -35 -50 m -20 -50 l -50 -20 l -50 -5 l -5 -50 l -20 -50 m -5 -50 l -50 -5 l -50 10 l 10 -50 l -5 -50 m 10 -50 l -50 10 l -50 25 l 25 -50 l 10 -50 m 25 -50 l -50 25 l -50 40 l 40 -50 l 25 -50 m 40 -50 l -50 40 l -50 50 l -45 50 l 50 -45 l 50 -50 l 40 -50 m 50 -45 l -45 50 l -30 50 l 50 -30 l 50 -45 m 50 -30 l -30 50 l -15 50 l 50 -15 l 50 -30 m 50 -15 l -15 50 l 0 50 l 50 0 l 50 -15 m 50 0 l 0 50 l 15 50 l 50 15 l 50 0 m 50 15 l 15 50 l 30 50 l 50 30 l 50 15 m 50 30 l 30 50 l 50 50 l 50 30",
    "diagonal13l": "m -50 35 l -50 50 l -35 50 l -50 35 m -50 35 l -35 50 l -20 50 l -50 20 l -50 35 m -50 20 l -20 50 l -5 50 l -50 5 l -50 20 m -50 5 l -5 50 l 10 50 l -50 -10 l -50 5 m -50 -10 l 10 50 l 25 50 l -50 -25 l -50 -10 m -50 -25 l 25 50 l 40 50 l -50 -40 l -50 -25 m -50 -40 l 40 50 l 50 50 l 50 45 l -45 -50 l -50 -50 l -50 -40 m -45 -50 l 50 45 l 50 30 l -30 -50 l -45 -50 m -30 -50 l 50 30 l 50 15 l -15 -50 l -30 -50 m -15 -50 l 50 15 l 50 0 l 0 -50 l -15 -50 m 0 -50 l 50 0 l 50 -15 l 15 -50 l 0 -50 m 15 -50 l 50 -15 l 50 -30 l 30 -50 l 15 -50 m 30 -50 l 50 -30 l 50 -50 l 30 -50"
}

SHAPES_LIB_MAP = {k: (lambda ctx=None, p=v: p) for k, v in RAW_PRESET_SHAPES.items()}

def resolve_shape_value(shp_val, context=None):
    """Resolve any vector shape reference, including 'shape.<name>' syntax or direct library presets.

    Inspects the input value and evaluates whether it references a canonical preset
    from `RAW_PRESET_SHAPES`, a JSON-encoded array of shapes, raw ASSDraw commands,
    or a text string to be vectorised via `FontVectorEngine`.

    Args:
        shp_val: A string, list, or JSON representation of one or more vector shapes.
            May contain direct preset names (e.g. 'star', 'sakura'), prefixed identifiers
            (e.g. 'shape.heart'), raw ASSDraw ('m 0 0 l 10 10...'), or text characters.
        context: Active execution context dictionary providing `active_unit`, `syl`,
            or `line` for fallback glyph extraction.

    Returns:
        str or list[str]: The resolved ASSDraw vector command string(s), or an empty string
        if resolution fails.
    """
    if isinstance(shp_val, (list, tuple)):
        return [resolve_shape_value(item, context) for item in shp_val if item is not None and str(item).strip() != ""]

    if isinstance(shp_val, str) and shp_val.strip().startswith("[") and shp_val.strip().endswith("]"):
        try:
            import json as _json
            parsed = _json.loads(shp_val)
            if isinstance(parsed, list):
                return [resolve_shape_value(item, context) for item in parsed if item is not None and str(item).strip() != ""]
        except Exception:
            pass

    if not shp_val or str(shp_val).strip() == "":
        unit = context.get('active_unit') if isinstance(context, dict) else (context.get('syl') if isinstance(context, dict) else None)
        line = context.get('active_line') if isinstance(context, dict) else (context.get('line') if isinstance(context, dict) else None)
        txt = ""
        if unit:
            txt = getattr(unit, 'text_stripped', getattr(unit, 'text', ''))
        elif line:
            txt = getattr(line, 'text_stripped', getattr(line, 'text', ''))
        if not txt:
            return ""
        shp_val = txt

    s_val = str(shp_val).strip()

    # Fast-path: Check for ASS tag prefix enclosing an ASSDraw vector shape
    tags_prefix, raw_body = split_shape_and_tags(s_val)
    if tags_prefix and (raw_body.startswith("m ") or raw_body.startswith("m-") or raw_body.startswith("m0")):
        return s_val

    # Canonical preset shape lookup: strictly requires 'shape.' prefix
    if s_val.lower().startswith("shape."):
        shape_name = s_val[6:].strip().lower()
        if shape_name in RAW_PRESET_SHAPES:
            return RAW_PRESET_SHAPES[shape_name]
        return ""

    # Raw ASSDraw command check
    if s_val.startswith("m ") or s_val.startswith("m-") or s_val.startswith("m0") or bool(re.match(r'^[mclbsp]\s+-?\d+', s_val, re.IGNORECASE)):
        return s_val

    # Resolve context variable or parenthesised expression before falling back to text vectorisation
    if isinstance(context, dict):
        if s_val.startswith("(") and s_val.endswith(")"):
            inner_expr = s_val[1:-1].strip()
            if inner_expr:
                try:
                    from domain.string_evaluator import _evaluate_single_ternary_expr
                    eval_res = _evaluate_single_ternary_expr(inner_expr, context)
                    if eval_res is not None and str(eval_res).strip() and str(eval_res).strip() != s_val:
                        return resolve_shape_value(eval_res, context)
                except Exception:
                    pass
        user_vars = context.get("_user_defined_vars")
        if isinstance(user_vars, (set, frozenset)) and s_val in user_vars and s_val in context:
            var_val = context[s_val]
            if var_val is not None and str(var_val).strip() and str(var_val).strip() != s_val:
                return resolve_shape_value(var_val, context)
        if s_val in context and isinstance(context[s_val], str):
            cand_s = context[s_val].strip()
            if cand_s and cand_s != s_val:
                c_tags, c_body = split_shape_and_tags(cand_s)
                if (
                    cand_s.lower().startswith("shape.")
                    or cand_s.startswith("m ") or cand_s.startswith("m-") or cand_s.startswith("m0")
                    or (c_tags and (c_body.startswith("m ") or c_body.startswith("m-") or c_body.startswith("m0")))
                ):
                    return resolve_shape_value(cand_s, context)

    # Unprefixed strings are treated strictly as typographic text and converted to vector outlines
    try:
        from infrastructure.font_vector_engine import FontVectorEngine
        v_shp = FontVectorEngine.from_context(text=s_val, context=context)
        if v_shp and (v_shp.strip().startswith("m ") or v_shp.strip().startswith("m-") or v_shp.strip().startswith("m0")):
            return v_shp
        if v_shp and v_shp.strip():
            return v_shp
    except Exception:
        pass

    return s_val


def get_drawing_bbox(drawing_or_list):
    """Calculate the aggregate axis-aligned bounding box of one or more ASSDraw vector strings.

    Parses all numeric coordinate tokens and extracts the extreme bounds: (min_x, min_y, max_x, max_y).

    Args:
        drawing_or_list: An individual ASSDraw command string or a sequence/list of drawings.

    Returns:
        tuple[float, float, float, float] or None: A 4-tuple (min_x, min_y, max_x, max_y),
        or None if no valid coordinate tokens exist.
    """
    if not drawing_or_list:
        return None
    drawings = drawing_or_list if isinstance(drawing_or_list, (list, tuple)) else [drawing_or_list]
    all_xs = []
    all_ys = []
    for d in drawings:
        if not d or not isinstance(d, str):
            continue
        clean_d = re.sub(r'\{[^}]*\}', ' ', d) if '{' in d else d
        tokens = clean_d.split()
        coords = []
        for token in tokens:
            try:
                coords.append(float(token))
            except ValueError:
                pass
        if coords and len(coords) >= 2:
            all_xs.extend(coords[0::2])
            all_ys.extend(coords[1::2])
    if all_xs and all_ys:
        return (min(all_xs), min(all_ys), max(all_xs), max(all_ys))
    return None


def apply_geometric_anchor(drawing, anchor="center", context=None, ref_bbox=None):
    """Relocate an ASSDraw vector shape according to a canonical geometric anchor mode.

    Translates all coordinate vertices in the drawing to align with standard coordinate frames:
    - 'center': Centrally aligns the shape around (0, 0) relative to its bounding box centroid
      (or `ref_bbox` if supplied to maintain spatial offsets across segmented puzzle pieces).
    - 'origin': Aligns the top-left corner of the bounding box to (0, 0).
    - 'absolute': Offsets the shape to absolute screen coordinates using `(fx_pos_x, fx_pos_y)`.
    - 'pos': Translates the shape relative to the active line/syllable anchor position.
    - 'relative': Retains existing coordinates without displacement.
    - 'pieces': Centrally aligns each piece independently around (0, 0), ignoring parent `ref_bbox`.

    Args:
        drawing: ASSDraw command string to re-anchor.
        anchor: Geometric anchor identifier ('center', 'origin', 'absolute', 'pos',
            'relative', 'pieces').
        context: Execution context dictionary supplying metric position variables (`fx_pos_x`,
            `fx_pos_y`, syllable/character coordinates).
        ref_bbox: Optional bounding box dictionary or 4-tuple (x1, y1, x2, y2) used as
            macro-reference for multi-part shapes.

    Returns:
        str: The re-anchored ASSDraw command string with translated coordinates.
    """
    if not drawing or not str(drawing).strip():
        return ""
    anchor_str = str(anchor or "center").strip().lower()

    from domain.clipper_engine import ClipperEngine
    tokens = _tokenize_shape_with_tags(str(drawing))
    cnt = ClipperEngine.parse_assdraw(drawing)
    if cnt:
        min_x, min_y, max_x, max_y, cx, cy, w, h = ClipperEngine.get_bbox(cnt)
    else:
        coords = []
        for token in tokens:
            if token.startswith("{"):
                continue
            try:
                coords.append(float(token))
            except ValueError:
                pass

        min_x, max_x = 0.0, 0.0
        min_y, max_y = 0.0, 0.0
        cx, cy = 0.0, 0.0

        if coords and len(coords) >= 2:
            xs = coords[0::2]
            ys = coords[1::2]
            min_x, max_x = min(xs), max(xs)
            min_y, max_y = min(ys), max(ys)
            cx = (min_x + max_x) / 2.0
            cy = (min_y + max_y) / 2.0

    if ref_bbox is not None and anchor_str != "pieces":
        if isinstance(ref_bbox, dict):
            min_x = float(ref_bbox.get("x1", ref_bbox.get("min_x", ref_bbox.get(0, min_x))))
            min_y = float(ref_bbox.get("y1", ref_bbox.get("min_y", ref_bbox.get(1, min_y))))
            max_x = float(ref_bbox.get("x2", ref_bbox.get("max_x", ref_bbox.get(2, max_x))))
            max_y = float(ref_bbox.get("y2", ref_bbox.get("max_y", ref_bbox.get(3, max_y))))
        elif isinstance(ref_bbox, (list, tuple)) and len(ref_bbox) >= 4:
            min_x, min_y, max_x, max_y = float(ref_bbox[0]), float(ref_bbox[1]), float(ref_bbox[2]), float(ref_bbox[3])
        cx = (min_x + max_x) / 2.0
        cy = (min_y + max_y) / 2.0

    pos_x, pos_y = resolve_unit_origin(context)

    if anchor_str == "origin":
        ref_x, ref_y = min_x, min_y
        base_x, base_y = 0.0, 0.0
    elif anchor_str == "absolute":
        ref_x, ref_y = 0.0, 0.0
        base_x, base_y = pos_x, pos_y
    elif anchor_str == "pos":
        ref_x, ref_y = pos_x, pos_y
        base_x, base_y = 0.0, 0.0
    elif anchor_str == "relative":
        ref_x, ref_y = 0.0, 0.0
        base_x, base_y = 0.0, 0.0
    elif anchor_str == "pieces":
        ref_x, ref_y = cx, cy
        base_x, base_y = 0.0, 0.0
    else:  # "center" fallback
        ref_x, ref_y = cx, cy
        base_x, base_y = 0.0, 0.0

    out_tokens = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        try:
            x_val = float(token)
            if i + 1 < len(tokens):
                try:
                    y_val = float(tokens[i + 1])
                    rel_x = (x_val - ref_x) + base_x
                    rel_y = (y_val - ref_y) + base_y
                    out_tokens.append(f"{rel_x:.2f}".rstrip('0').rstrip('.'))
                    out_tokens.append(f"{rel_y:.2f}".rstrip('0').rstrip('.'))
                    i += 2
                    continue
                except ValueError:
                    pass
            out_tokens.append(token)
            i += 1
        except ValueError:
            out_tokens.append(token)
            i += 1
    return _join_shape_tokens(out_tokens, trailing_space=False)


def eval_shapes_lib_node(context=None, **kwargs):
    """Execute evaluation for the Shape/Library node containing the 80 canonical vector presets.

    Extracts the selected preset name from `kwargs['shape']` (supporting both raw names
    like 'circle' and qualified names like 'shape.circle') and returns the canonical
    ASSDraw geometry from `RAW_PRESET_SHAPES`.

    Args:
        context: Execution context dictionary (optional).
        **kwargs: Node parameters containing `shape` (preset name, default: 'circle')
            and `category` (UI filter category).

    Returns:
        str: The canonical ASSDraw command string representing the selected shape preset,
        or an empty string if the identifier is unknown.
    """
    shape_name = str(kwargs.get("shape", "circle")).strip()
    if shape_name.startswith("shape."):
        shape_name = shape_name[6:].strip()
    raw_shape = RAW_PRESET_SHAPES.get(shape_name, "")
    if not raw_shape:
        return ""
    v_factor = 1.0
    if isinstance(context, dict):
        try:
            from domain.source_metadata import get_video_x_correct_factor
            v_factor = get_video_x_correct_factor(context)
        except Exception:
            v_factor = 1.0
    if abs(v_factor - 1.0) > 1e-5 and v_factor > 0:
        return scale_shape_x(raw_shape, v_factor)
    return raw_shape

NODE_REGISTRY["Shape/Library"] = eval_shapes_lib_node


def parse_assdraw_segments(shape_str):
    """Parsea comandos ASSdraw (m, l, b, c) en una lista de contornos con segmentos estructurados con caché LRU."""
    if not shape_str or not str(shape_str).strip():
        return []

    cache_key = str(shape_str).strip()
    if cache_key in _PARSE_SEGMENTS_CACHE:
        cached = _PARSE_SEGMENTS_CACHE[cache_key]
        _PARSE_SEGMENTS_CACHE.move_to_end(cache_key)
        return [
            {
                'start': c['start'],
                'segments': [dict(s) for s in c['segments']]
            }
            for c in cached
        ]

    tokens = cache_key.split()
    contours = []
    current_contour = None
    curr_pt = [0.0, 0.0]
    idx = 0
    num_tokens = len(tokens)

    while idx < num_tokens:
        cmd = tokens[idx].lower()
        if cmd == 'm':
            if idx + 2 < num_tokens:
                try:
                    px = float(tokens[idx + 1])
                    py = float(tokens[idx + 2])
                    curr_pt = [px, py]
                    current_contour = {
                        'start': (px, py),
                        'segments': []
                    }
                    contours.append(current_contour)
                    idx += 3
                except ValueError:
                    idx += 1
            else:
                idx += 1
        elif cmd == 'l':
            idx += 1
            while idx + 1 < num_tokens and not tokens[idx].isalpha():
                try:
                    px = float(tokens[idx])
                    py = float(tokens[idx + 1])
                    if current_contour is None:
                        current_contour = {'start': (curr_pt[0], curr_pt[1]), 'segments': []}
                        contours.append(current_contour)
                    current_contour['segments'].append({
                        'type': 'l',
                        'p0': (curr_pt[0], curr_pt[1]),
                        'p1': (px, py)
                    })
                    curr_pt = [px, py]
                    idx += 2
                except ValueError:
                    break
        elif cmd in ('b', 'c'):
            if cmd == 'c' and (idx + 1 >= num_tokens or tokens[idx + 1].isalpha()):
                # Close figure
                if current_contour and current_contour.get('start'):
                    start_pt = current_contour['start']
                    if math.hypot(curr_pt[0] - start_pt[0], curr_pt[1] - start_pt[1]) > 1e-4:
                        current_contour['segments'].append({
                            'type': 'l',
                            'p0': (curr_pt[0], curr_pt[1]),
                            'p1': (start_pt[0], start_pt[1])
                        })
                        curr_pt = [start_pt[0], start_pt[1]]
                idx += 1
                continue
            idx += 1
            while idx + 5 < num_tokens and not tokens[idx].isalpha():
                try:
                    p1 = (float(tokens[idx]), float(tokens[idx + 1]))
                    p2 = (float(tokens[idx + 2]), float(tokens[idx + 3]))
                    p3 = (float(tokens[idx + 4]), float(tokens[idx + 5]))
                    if current_contour is None:
                        current_contour = {'start': (curr_pt[0], curr_pt[1]), 'segments': []}
                        contours.append(current_contour)
                    current_contour['segments'].append({
                        'type': 'b',
                        'p0': (curr_pt[0], curr_pt[1]),
                        'p1': p1,
                        'p2': p2,
                        'p3': p3
                    })
                    curr_pt = [p3[0], p3[1]]
                    idx += 6
                except ValueError:
                    break
        else:
            idx += 1

    if len(_PARSE_SEGMENTS_CACHE) >= _PARSE_SEGMENTS_MAX_CACHE:
        _PARSE_SEGMENTS_CACHE.popitem(last=False)
    _PARSE_SEGMENTS_CACHE[cache_key] = contours

    return [
        {
            'start': c['start'],
            'segments': [dict(s) for s in c['segments']]
        }
        for c in contours
    ]


def _eval_bezier_pt(p0, p1, p2, p3, u):
    """Evaluates a point on a cubic Bézier curve for parameter u in [0, 1]."""
    om = 1.0 - u
    om2 = om * om
    om3 = om2 * om
    u2 = u * u
    u3 = u2 * u
    x = om3 * p0[0] + 3.0 * om2 * u * p1[0] + 3.0 * om * u2 * p2[0] + u3 * p3[0]
    y = om3 * p0[1] + 3.0 * om2 * u * p1[1] + 3.0 * om * u2 * p2[1] + u3 * p3[1]
    return (x, y)


def _eval_bezier_tangent(p0, p1, p2, p3, u):
    """Evaluates tangent vector (dx, dy) of a cubic Bézier curve at u."""
    om = 1.0 - u
    om2 = om * om
    u2 = u * u
    dx = 3.0 * om2 * (p1[0] - p0[0]) + 6.0 * om * u * (p2[0] - p1[0]) + 3.0 * u2 * (p3[0] - p2[0])
    dy = 3.0 * om2 * (p1[1] - p0[1]) + 6.0 * om * u * (p2[1] - p1[1]) + 3.0 * u2 * (p3[1] - p2[1])
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        dx = p3[0] - p0[0]
        dy = p3[1] - p0[1]
    return (dx, dy)


def _segment_arc_length(seg, subdivs=30):
    """Calculates real arc length of a segment (line or cubic Bézier)."""
    stype = seg['type']
    if stype == 'l':
        p0, p1 = seg['p0'], seg['p1']
        length = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        return length, [0.0, length], [p0, p1]
    elif stype == 'b':
        p0, p1, p2, p3 = seg['p0'], seg['p1'], seg['p2'], seg['p3']
        sub = max(5, int(subdivs))
        chord_lens = [0.0]
        chord_pts = [p0]
        accum = 0.0
        prev_p = p0
        for step in range(1, sub + 1):
            u = step / float(sub)
            cur_p = _eval_bezier_pt(p0, p1, p2, p3, u)
            accum += math.hypot(cur_p[0] - prev_p[0], cur_p[1] - prev_p[1])
            chord_lens.append(accum)
            chord_pts.append(cur_p)
            prev_p = cur_p
        return accum, chord_lens, chord_pts
    return 0.0, [0.0], [seg.get('p0', (0.0, 0.0))]


def _map_dist_to_bezier_u(dist, chord_lens, sub):
    """Maps accumulated distance to analytical parameter u in [0, 1] on a Bézier curve."""
    tot = chord_lens[-1]
    if tot <= 1e-9 or dist <= 0.0:
        return 0.0
    if dist >= tot:
        return 1.0

    for i in range(len(chord_lens) - 1):
        d0 = chord_lens[i]
        d1 = chord_lens[i + 1]
        if d0 <= dist <= d1:
            seg_len = d1 - d0
            fraction = (dist - d0) / seg_len if seg_len > 1e-9 else 0.0
            u0 = i / float(sub)
            u1 = (i + 1) / float(sub)
            return u0 + fraction * (u1 - u0)
    return 1.0


def de_casteljau_split(seg, u):
    """Subdivide un segmento en u in [0, 1] usando de Casteljau.
    Retorna: (seg_izq, seg_der, punto_corte, tangente_dx_dy).
    """
    u = max(0.0, min(1.0, float(u)))
    stype = seg['type']

    if stype == 'l':
        p0, p1 = seg['p0'], seg['p1']
        x = p0[0] + u * (p1[0] - p0[0])
        y = p0[1] + u * (p1[1] - p0[1])
        split_p = (x, y)
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        left_seg = {'type': 'l', 'p0': p0, 'p1': split_p}
        right_seg = {'type': 'l', 'p0': split_p, 'p1': p1}
        return left_seg, right_seg, split_p, (dx, dy)

    elif stype == 'b':
        p0, p1, p2, p3 = seg['p0'], seg['p1'], seg['p2'], seg['p3']
        b01 = (p0[0] * (1.0 - u) + p1[0] * u, p0[1] * (1.0 - u) + p1[1] * u)
        b12 = (p1[0] * (1.0 - u) + p2[0] * u, p1[1] * (1.0 - u) + p2[1] * u)
        b23 = (p2[0] * (1.0 - u) + p3[0] * u, p2[1] * (1.0 - u) + p3[1] * u)
        b012 = (b01[0] * (1.0 - u) + b12[0] * u, b01[1] * (1.0 - u) + b12[1] * u)
        b123 = (b12[0] * (1.0 - u) + b23[0] * u, b12[1] * (1.0 - u) + b23[1] * u)
        b0123 = (b012[0] * (1.0 - u) + b123[0] * u, b012[1] * (1.0 - u) + b123[1] * u)

        dx, dy = _eval_bezier_tangent(p0, p1, p2, p3, u)
        left_seg = {'type': 'b', 'p0': p0, 'p1': b01, 'p2': b012, 'p3': b0123}
        right_seg = {'type': 'b', 'p0': b0123, 'p1': b123, 'p2': b23, 'p3': p3}
        return left_seg, right_seg, b0123, (dx, dy)

    p0 = seg.get('p0', (0.0, 0.0))
    return seg, seg, p0, (1.0, 0.0)


def _cut_segment_interval(seg, u_start, u_end, subdivs=30):
    """Trims a segment keeping only section [u_start, u_end]."""
    u_start = max(0.0, min(1.0, float(u_start)))
    u_end = max(0.0, min(1.0, float(u_end)))

    if u_start >= u_end:
        p0 = seg.get('p0', (0.0, 0.0))
        return None, p0, (1.0, 0.0)

    cur_seg = seg
    tip_p = cur_seg.get('p1' if cur_seg['type'] == 'l' else 'p3', (0.0, 0.0))
    tan = (1.0, 0.0)

    if u_end < 0.999999:
        left_s, _, tip_p, tan = de_casteljau_split(cur_seg, u_end)
        cur_seg = left_s
    else:
        _, _, tip_p, tan = de_casteljau_split(cur_seg, 1.0)

    if u_start > 0.000001:
        u_eff = u_start / u_end if u_end > 1e-9 else 0.0
        _, right_s, _, _ = de_casteljau_split(cur_seg, u_eff)
        cur_seg = right_s

    return cur_seg, tip_p, tan


def _format_num(val):
    """Formats floating-point numbers compactly for ASSdraw."""
    f = float(val)
    if f.is_integer():
        return str(int(f))
    return f"{f:.2f}".rstrip('0').rstrip('.')



def shape_walker_core(shape_str, progress=1.0, start_t=0.0, mode="Global", invert=False, subdivs=30, close_path=False):
    """Computes parametric arc-length vector path trimming and traversal for ASSdraw drawings.

    Performs numerical integration of piecewise linear and cubic Bézier contours to calculate exact
    cumulative arc lengths. Trims the trajectory to the parametric interval [start_t, progress],
    computes the instantaneous leading tip coordinates, and derives the tangent orientation angle.

    Mathematical Model:
        - Segment arc-length is approximated via adaptive chordal subdivision of cubic Bézier splines:
          B(u) = (1-u)^3*P0 + 3(1-u)^2*u*P1 + 3(1-u)*u^2*P2 + u^3*P3, for u in [0, 1].
        - Normalised progress t in [0.0, 1.0] maps monotonically to arc length s = t * L_total.
        - Tangent angle is evaluated at the cut boundary: theta = atan2(dy/du, dx/du) in degrees [0, 360).

    Args:
        shape_str (str): Raw ASSdraw command string ('m ... l ... b ...').
        progress (float): Normalised termination progress [0.0, 1.0] along the trajectory.
        start_t (float): Normalised inception progress [0.0, 1.0] along the trajectory.
        mode (str): Traversal mode ('global' for unified path traversal across all contours;
            'piece' or 'contour' for parallel independent traversal normalised per contour).
        invert (bool): When True, reverses traversal direction by remapping intervals.
        subdivs (int): Chordal subdivision density per cubic Bézier segment (minimum 5, default 30).
        close_path (bool): When True, ensures unclosed contours are explicitly closed by appending
            a straight return segment from the terminal vertex to the initial start vertex.

    Returns:
        tuple[str, float, float, float, float, float]:
            - trimmed_shape (str): Trimmed ASSdraw drawing commands representing the visible path.
            - tip_x (float): Local horizontal coordinate of the leading path tip.
            - tip_y (float): Local vertical coordinate of the leading path tip.
            - angle_deg (float): Tangent direction angle in degrees [0.0, 360.0) at the leading tip.
            - current_cut_len (float): Computed Euclidean arc length of the trimmed output in pixels.
            - total_shape_len (float): Total cumulative arc length of the source shape in pixels.
    """
    if not shape_str or not str(shape_str).strip():
        return "", 0.0, 0.0, 0.0, 0.0, 0.0

    raw_shape_str = str(shape_str).strip()
    sub = max(5, int(subdivs))
    is_close = bool(close_path)
    cache_key = (raw_shape_str, sub, is_close)

    if cache_key in _WALKER_PARAM_CACHE:
        cached = _WALKER_PARAM_CACHE[cache_key]
        _WALKER_PARAM_CACHE.move_to_end(cache_key)
        contour_data = cached['contours']
        total_shape_len = cached['total_length']
        start_p0 = cached['start_p0']
    else:
        contours = parse_assdraw_segments(raw_shape_str)
        if not contours:
            return "", 0.0, 0.0, 0.0, 0.0, 0.0

        if is_close:
            for c in contours:
                if c['segments']:
                    last_seg = c['segments'][-1]
                    last_pt = last_seg['p1'] if last_seg['type'] == 'l' else last_seg['p3']
                    start_pt = c['start']
                    if math.hypot(last_pt[0] - start_pt[0], last_pt[1] - start_pt[1]) > 1e-4:
                        c['segments'].append({
                            'type': 'l',
                            'p0': (last_pt[0], last_pt[1]),
                            'p1': (start_pt[0], start_pt[1])
                        })

        contour_data = []
        total_shape_len = 0.0

        for c in contours:
            c_len = 0.0
            seg_info = []
            for s in c['segments']:
                s_len, chord_lens, chord_pts = _segment_arc_length(s, subdivs=sub)
                seg_info.append({
                    'seg': s,
                    'len': s_len,
                    'chord_lens': chord_lens,
                    'chord_pts': chord_pts,
                    'start_dist': c_len,
                    'end_dist': c_len + s_len
                })
                c_len += s_len
            contour_data.append({
                'start_pt': c['start'],
                'total_len': c_len,
                'segments': seg_info
            })
            total_shape_len += c_len

        start_p0 = contours[0]['start'] if contours else (0.0, 0.0)

        if len(_WALKER_PARAM_CACHE) >= _WALKER_PARAM_MAX_CACHE:
            _WALKER_PARAM_CACHE.popitem(last=False)
        _WALKER_PARAM_CACHE[cache_key] = {
            'contours': contour_data,
            'total_length': total_shape_len,
            'start_p0': start_p0
        }

    if total_shape_len <= 1e-9:
        p0 = start_p0
        return f"m {_format_num(p0[0])} {_format_num(p0[1])} ", p0[0], p0[1], 0.0, 0.0, 0.0

    t0 = max(0.0, min(1.0, float(start_t)))
    t1 = max(0.0, min(1.0, float(progress)))

    if invert:
        t0_eff = 1.0 - t1
        t1_eff = 1.0 - t0
        t0, t1 = t0_eff, t1_eff

    if t0 >= t1:
        return "", 0.0, 0.0, 0.0, 0.0, total_shape_len

    mode_str = str(mode).strip().lower()
    is_per_contour = "contorno" in mode_str or "paralel" in mode_str or "parallel" in mode_str or "outline" in mode_str or "glyph" in mode_str or "letter" in mode_str or "piece" in mode_str or "contour" in mode_str

    out_tokens = []
    tip_pt = (0.0, 0.0)
    tip_tangent = (1.0, 0.0)
    current_cut_len = 0.0

    if not is_per_contour:
        target_d0 = t0 * total_shape_len
        target_d1 = t1 * total_shape_len
        global_accum = 0.0

        for c_idx, c_obj in enumerate(contour_data):
            c_start_d = global_accum
            c_end_d = global_accum + c_obj['total_len']
            global_accum = c_end_d

            if c_end_d <= target_d0 or c_start_d >= target_d1 or c_obj['total_len'] <= 1e-9:
                continue

            local_d0 = max(0.0, target_d0 - c_start_d)
            local_d1 = min(c_obj['total_len'], target_d1 - c_start_d)

            first_pt_written = False
            for s_info in c_obj['segments']:
                s_d0 = s_info['start_dist']
                s_d1 = s_info['end_dist']
                s_len = s_info['len']

                if s_d1 <= local_d0 or s_d0 >= local_d1 or s_len <= 1e-9:
                    continue

                in_s_d0 = max(0.0, local_d0 - s_d0)
                in_s_d1 = min(s_len, local_d1 - s_d0)

                if s_info['seg']['type'] == 'l':
                    u_s = in_s_d0 / s_len if s_len > 1e-9 else 0.0
                    u_e = in_s_d1 / s_len if s_len > 1e-9 else 1.0
                else:
                    u_s = _map_dist_to_bezier_u(in_s_d0, s_info['chord_lens'], sub)
                    u_e = _map_dist_to_bezier_u(in_s_d1, s_info['chord_lens'], sub)

                cut_s, s_tip, s_tan = _cut_segment_interval(s_info['seg'], u_s, u_e, subdivs=sub)
                if cut_s:
                    tip_pt = s_tip
                    tip_tangent = s_tan
                    current_cut_len += (in_s_d1 - in_s_d0)

                    if not first_pt_written:
                        p_start = cut_s['p0']
                        out_tokens.append(f"m {_format_num(p_start[0])} {_format_num(p_start[1])}")
                        first_pt_written = True

                    if cut_s['type'] == 'l':
                        p1 = cut_s['p1']
                        out_tokens.append(f"l {_format_num(p1[0])} {_format_num(p1[1])}")
                    elif cut_s['type'] == 'b':
                        p1, p2, p3 = cut_s['p1'], cut_s['p2'], cut_s['p3']
                        out_tokens.append(f"b {_format_num(p1[0])} {_format_num(p1[1])} {_format_num(p2[0])} {_format_num(p2[1])} {_format_num(p3[0])} {_format_num(p3[1])}")

    else:
        for c_idx, c_obj in enumerate(contour_data):
            c_len = c_obj['total_len']
            if c_len <= 1e-9:
                continue

            local_d0 = t0 * c_len
            local_d1 = t1 * c_len

            first_pt_written = False
            for s_info in c_obj['segments']:
                s_d0 = s_info['start_dist']
                s_d1 = s_info['end_dist']
                s_len = s_info['len']

                if s_d1 <= local_d0 or s_d0 >= local_d1 or s_len <= 1e-9:
                    continue

                in_s_d0 = max(0.0, local_d0 - s_d0)
                in_s_d1 = min(s_len, local_d1 - s_d0)

                if s_info['seg']['type'] == 'l':
                    u_s = in_s_d0 / s_len if s_len > 1e-9 else 0.0
                    u_e = in_s_d1 / s_len if s_len > 1e-9 else 1.0
                else:
                    u_s = _map_dist_to_bezier_u(in_s_d0, s_info['chord_lens'], sub)
                    u_e = _map_dist_to_bezier_u(in_s_d1, s_info['chord_lens'], sub)

                cut_s, s_tip, s_tan = _cut_segment_interval(s_info['seg'], u_s, u_e, subdivs=sub)
                if cut_s:
                    tip_pt = s_tip
                    tip_tangent = s_tan
                    current_cut_len += (in_s_d1 - in_s_d0)

                    if not first_pt_written:
                        p_start = cut_s['p0']
                        out_tokens.append(f"m {_format_num(p_start[0])} {_format_num(p_start[1])}")
                        first_pt_written = True

                    if cut_s['type'] == 'l':
                        p1 = cut_s['p1']
                        out_tokens.append(f"l {_format_num(p1[0])} {_format_num(p1[1])}")
                    elif cut_s['type'] == 'b':
                        p1, p2, p3 = cut_s['p1'], cut_s['p2'], cut_s['p3']
                        out_tokens.append(f"b {_format_num(p1[0])} {_format_num(p1[1])} {_format_num(p2[0])} {_format_num(p2[1])} {_format_num(p3[0])} {_format_num(p3[1])}")

    final_shape = (" ".join(out_tokens) + " ") if out_tokens else ""
    angle_deg = math.degrees(math.atan2(tip_tangent[1], tip_tangent[0])) % 360.0

    return final_shape, tip_pt[0], tip_pt[1], angle_deg, current_cut_len, total_shape_len


def shape_walker_node(
    context=None,
    shape="",
    progress=1.0,
    start_t=0.0,
    mode="global",
    invert=False,
    subdivs=30,
    close_path=False
):
    r"""Evaluates the Shape/Walker node for kinetic write-on animations and particle path following.

    Acts as the high-level evaluation wrapper around `shape_walker_core`. Resolves input geometry
    (accepting either ASSdraw commands or plain text strings via automated vectorisation),
    evaluates dynamic expressions for progress, start_t, subdivs, invert, and close_path,
    and projects the path's leading tip into absolute video screen space.

    Outputs Generated:
        1. Shape Out (str): Trimmed ASSdraw vector commands.
        2. \pos Tag (str): Formatted ASS string `\pos(abs_x, abs_y)` placing objects at the path tip.
        3. Angle (\frz) (float): Tangent angle in degrees aligned with curve direction.
        4. Length (float): Euclidean pixel length of the active trimmed path.
        5. Tip X (float): Absolute screen-space horizontal position of the path tip.
        6. Tip Y (float): Absolute screen-space vertical position of the path tip.

    Args:
        context (dict | None): Active DAG evaluation context containing unit and line metrics.
        shape (str): ASSdraw path string, canonical shape preset identifier, or plain text.
        progress (float | str): End progress parameter (0.0 to 1.0), supporting numeric expressions.
        start_t (float | str): Start progress parameter (0.0 to 1.0), supporting numeric expressions.
        mode (str): Traversal mode ('global' across all contours, 'piece' normalised per contour).
        invert (bool | str): Whether to invert the write-on direction.
        subdivs (int | str): Numerical integration steps per Bézier segment (default 30).
        close_path (bool | str): Whether to force closure of unclosed vector loops.

    Returns:
        tuple[str, str, float, float, float, float]:
            (final_shp, pos_str, angle_deg, cut_len, abs_x, abs_y)
    """
    from domain.node_engine import _eval_num_expr

    unit = context.get('active_unit') if isinstance(context, dict) else None
    if not unit and isinstance(context, dict):
        unit = context.get('char') or context.get('syl') or context.get('word')
    line = context.get('active_line') if isinstance(context, dict) else (context.get('line') if isinstance(context, dict) else None)
    if not line and unit and hasattr(unit, 'line'):
        line = getattr(unit, 'line', None)

    shp_val = resolve_shape_value(shape, context)

    if not shp_val:
        return "", "", 0.0, 0.0, 0.0, 0.0

    tags_prefix, raw_drawing = split_shape_and_tags(shp_val)
    if not raw_drawing:
        return tags_prefix.strip(), "", 0.0, 0.0, 0.0, 0.0

    p_val = _eval_num_expr(progress, context, 1.0)
    s_val = _eval_num_expr(start_t, context, 0.0)
    sub_val = int(_eval_num_expr(subdivs, context, 30.0))

    if isinstance(invert, (int, float, bool)):
        inv_bool = bool(invert)
    else:
        inv_str = str(invert).strip().lower()
        if inv_str in ("1", "true", "yes", "si", "sí", "invertido", "invert", "inverted"):
            inv_bool = True
        elif inv_str in ("0", "false", "no", "normal", "0.0", ""):
            inv_bool = False
        else:
            try:
                inv_eval = _eval_num_expr(invert, context, 0.0)
                inv_bool = bool(float(inv_eval) > 0.5)
            except Exception:
                inv_bool = False

    if isinstance(close_path, (int, float, bool)):
        close_bool = bool(close_path)
    else:
        close_str = str(close_path).strip().lower()
        if close_str in ("1", "true", "yes", "si", "sí", "cerrar", "closed", "close"):
            close_bool = True
        elif close_str in ("0", "false", "no", "abierto", "open", "0.0", ""):
            close_bool = False
        else:
            try:
                close_eval = _eval_num_expr(close_path, context, 0.0)
                close_bool = bool(float(close_eval) > 0.5)
            except Exception:
                close_bool = False

    mode_str = str(mode).strip()

    final_shp, tx, ty, angle, cut_len, _ = shape_walker_core(
        raw_drawing,
        progress=p_val,
        start_t=s_val,
        mode=mode_str,
        invert=inv_bool,
        subdivs=sub_val,
        close_path=close_bool
    )

    parent_x = 0.0
    parent_y = 0.0
    if isinstance(context, dict) and ('fx_pos_x' in context or 'pos_x' in context):
        try:
            parent_x = float(context.get('fx_pos_x', context.get('pos_x', 0.0)))
        except (ValueError, TypeError):
            parent_x = 0.0
    elif unit is not None:
        try:
            parent_x = float(getattr(unit, 'center', getattr(unit, 'x', 0.0)))
        except (ValueError, TypeError):
            parent_x = 0.0
    elif line is not None:
        try:
            parent_x = float(getattr(line, 'center', getattr(line, 'x', 0.0)))
        except (ValueError, TypeError):
            parent_x = 0.0

    if isinstance(context, dict) and ('fx_pos_y' in context or 'pos_y' in context):
        try:
            parent_y = float(context.get('fx_pos_y', context.get('pos_y', 0.0)))
        except (ValueError, TypeError):
            parent_y = 0.0
    elif unit is not None:
        try:
            parent_y = float(getattr(unit, 'middle', getattr(unit, 'y', 0.0)))
        except (ValueError, TypeError):
            parent_y = 0.0
    elif line is not None:
        try:
            parent_y = float(getattr(line, 'middle', getattr(line, 'y', 0.0)))
        except (ValueError, TypeError):
            parent_y = 0.0

    abs_x = round(parent_x + float(tx), 2)
    abs_y = round(parent_y + float(ty), 2)

    pos_str = f"\\pos({_format_num(abs_x)},{_format_num(abs_y)})" if (abs_x != 0 or abs_y != 0) else ""

    out_shp = (tags_prefix + final_shp) if tags_prefix else final_shp
    return out_shp, pos_str, round(angle, 2), round(cut_len, 2), abs_x, abs_y


NODE_REGISTRY["Shape/Walker"] = shape_walker_node
NODE_REGISTRY["Walker"] = shape_walker_node
NODE_REGISTRY["Shape/Walker"] = shape_walker_node
NODE_REGISTRY["Walker"] = shape_walker_node


def shape_stroke_node(
    context=None,
    shape="",
    width=4.0,
    join_mode="round",
    cap_mode="bezier",
    miter_limit=2.0
):
    """Evaluates the Shape/Stroke node, converting open or closed paths into thickened polygonal contours.

    Dispatches geometric polygon dilation to `ClipperEngine.stroke_shape` via Clipper2 native offset
    routines. Replaces thin 1-pixel strokes and outline-less vector paths with closed, renderable
    polygons possessing explicit geometric thickness, custom vertex joins, and terminal end caps.

    Supported Styling Parameters:
        - join_mode: Vertex corner styling ('round', 'miter', 'bevel').
        - cap_mode: Line termination styling ('round', 'square', 'flat', 'bezier').
        - miter_limit: Maximum miter spike ratio before bevel truncation (default 2.0).

    Args:
        context (dict | None): Active DAG evaluation context.
        shape (str): Source ASSdraw command string or plain text to be stroked.
        width (float | str): Stroke thickness in pixels (evaluated via `_eval_num_expr`).
        join_mode (str): Canonical vertex corner joining mode ('round', 'miter', 'bevel').
        cap_mode (str): Canonical line endpoint capping mode ('round', 'square', 'flat', 'bezier').
        miter_limit (float | str): Miter threshold ratio for sharp corners.

    Returns:
        str: Closed ASSdraw command string representing the stroked polygon outline.
    """
    from domain.node_engine import _eval_num_expr
    from domain.clipper_engine import ClipperEngine

    unit = context.get('active_unit') if isinstance(context, dict) else None
    if not unit and isinstance(context, dict):
        unit = context.get('char') or context.get('syl') or context.get('word')
    line = context.get('active_line') if isinstance(context, dict) else (context.get('line') if isinstance(context, dict) else None)
    if not line and unit and hasattr(unit, 'line'):
        line = getattr(unit, 'line', None)

    shp_val = resolve_shape_value(shape, context)
    if not shp_val or not shp_val.strip():
        return ""

    tags_prefix, raw_drawing = split_shape_and_tags(shp_val)
    if not raw_drawing:
        return tags_prefix.strip()

    w_val = max(0.01, _eval_num_expr(width, context, 4.0))
    miter_val = max(1.0, _eval_num_expr(miter_limit, context, 2.0))
    jm_str = str(join_mode).strip()
    cm_str = str(cap_mode).strip()

    stroked_shp = ClipperEngine.stroke_shape(
        raw_drawing,
        width=w_val,
        join_mode=jm_str,
        cap_mode=cm_str,
        miter_limit=miter_val
    )
    return (tags_prefix + stroked_shp) if tags_prefix else stroked_shp


NODE_REGISTRY["Shape/Stroke"] = shape_stroke_node
NODE_REGISTRY["Stroke"] = shape_stroke_node
NODE_REGISTRY["Shape/Stroke"] = shape_stroke_node
NODE_REGISTRY["Stroke"] = shape_stroke_node


_GLOBAL_SHAPE_ARRAY_CACHE = OrderedDict()
_GLOBAL_SHAPE_ARRAY_MAX_CACHE = 512

def clear_shape_array_caches():
    """Clears global formations and arrays cache for Shape Array."""
    _GLOBAL_SHAPE_ARRAY_CACHE.clear()


_GLOBAL_MULTI_GRID_CACHE = OrderedDict()
_GLOBAL_MULTI_GRID_MAX_CACHE = 512

_MULTI_CONCENTRIC_RINGS_CACHE = OrderedDict()
_MULTI_CONCENTRIC_RINGS_MAX_CACHE = 512

_MULTI_SEGMENTED_BORDER_CACHE = OrderedDict()
_MULTI_SEGMENTED_BORDER_MAX_CACHE = 512

_MULTI_PIECES_FULL_CACHE = OrderedDict()
_MULTI_PIECES_FULL_MAX_CACHE = 512

_SHAPE_DIVIDE_ISLANDS_CACHE = OrderedDict()
_SHAPE_DIVIDE_ISLANDS_MAX_CACHE = 512

def _lru_cache_put(cache_dict, max_size, key, value):
    """Stores a key-value pair in an OrderedDict with strict LRU eviction."""
    if key in cache_dict:
        cache_dict.move_to_end(key)
    else:
        if len(cache_dict) >= max_size:
            cache_dict.popitem(last=False)
    cache_dict[key] = value

def clear_multi_caches():
    """Clears global grid, rings, segmented border and pieces cache for Shape Multi."""
    _GLOBAL_MULTI_GRID_CACHE.clear()
    _MULTI_CONCENTRIC_RINGS_CACHE.clear()
    _MULTI_SEGMENTED_BORDER_CACHE.clear()
    _MULTI_PIECES_FULL_CACHE.clear()


def clear_all_shape_caches():
    """Clears all shape-related geometry, bbox, redraw, array, and divide caches."""
    _SHAPE_BBOX_CACHE.clear()
    _PARSE_SEGMENTS_CACHE.clear()
    _WALKER_PARAM_CACHE.clear()
    _CONCENTRIC_RINGS_CACHE.clear()
    _SHAPE_REDRAW_CACHE.clear()
    _GLOBAL_SHAPE_ARRAY_CACHE.clear()
    _GLOBAL_MULTI_GRID_CACHE.clear()
    _MULTI_CONCENTRIC_RINGS_CACHE.clear()
    _MULTI_SEGMENTED_BORDER_CACHE.clear()
    _MULTI_PIECES_FULL_CACHE.clear()
    _SHAPE_DIVIDE_ISLANDS_CACHE.clear()


def point_in_contour_vectorized(points_x, points_y, contour):
    """Fast vectorized point-in-polygon test (Ray-Casting in NumPy)."""
    if len(contour) < 3 or len(points_x) == 0:
        return np.zeros(len(points_x), dtype=bool)
    x = contour[:, 0]
    y = contour[:, 1]
    
    px = points_x[:, np.newaxis]
    py = points_y[:, np.newaxis]
    
    x1 = x[:-1]
    y1 = y[:-1]
    x2 = x[1:]
    y2 = y[1:]
    
    if x[0] != x[-1] or y[0] != y[-1]:
        x1 = np.append(x1, x[-1])
        y1 = np.append(y1, y[-1])
        x2 = np.append(x2, x[0])
        y2 = np.append(y2, y[0])
        
    x1 = x1[np.newaxis, :]
    y1 = y1[np.newaxis, :]
    x2 = x2[np.newaxis, :]
    y2 = y2[np.newaxis, :]
    
    cond1 = (y1 <= py) & (py < y2)
    cond2 = (y2 <= py) & (py < y1)
    cond_y = cond1 | cond2
    
    dy = np.where(y2 == y1, 1e-12, y2 - y1)
    x_inters = (x2 - x1) * (py - y1) / dy + x1
    cond_x = px < x_inters
    
    crossings = np.sum(cond_y & cond_x, axis=1)
    return (crossings % 2) == 1


def shape_array_core(
    particle="m 0 0 l 10 0 l 10 10 l 0 10",
    formation="",
    width=0.0,
    height=0.0,
    scale=1.0,
    mode="grid",
    cols=5,
    rows=3,
    spacing_x=0.0,
    spacing_y=0.0,
    spacing=0.0,
    explosion=0.0,
    rings=3,
    count_per_ring="",
    radius=50.0,
    radius_step=30.0,
    rotate_step=0.0,
    count=20,
    turns=2.0,
    max_radius=100.0,
    angle_step=0.0,
    area_width=150.0,
    area_height=100.0,
    seed=1,
    anchor="pieces",
    order="79",
    out_mode="loops",
    active_index=1,
    parent_x=0.0,
    parent_y=0.0,
    context=None
):
    """Geometric calculation and spatial layout engine for 2D vector arrays and formations.

    Computes spatial item distributions across 6 mathematical layout topologies:
    - Grid: Regular orthogonal 2D matrix (cols x rows) with independent horizontal and vertical spacing.
    - Formation: Vector silhouette interior sampling via point-in-polygon ray-casting.
    - Rings: Concentric radial shells with configurable per-ring count and angular rotation steps.
    - Spiral: Parametric Archimedean spiral distributions with linear radius growth.
    - Scatter: Deterministic pseudo-random 2D point distributions governed by a repeatable seed.
    - Hex: Staggered hexagonal honeycomb packing with equilateral triangle pitch.

    Applies spatial sorting based on 2D Numpad conventions, normalises particle geometries to target
    dimensions, and caches generated layout items in `_GLOBAL_SHAPE_ARRAY_CACHE`.

    Args:
        particle: Input ASSDraw vector shape or list of shapes to replicate.
        formation: Silhouette guide vector geometry for 'formation' mode.
        width (float): Target bounding box width for normalised particle scaling.
        height (float): Target bounding box height for normalised particle scaling.
        scale (float): Global uniform scale multiplier applied to elements.
        mode (str): Formation topology ('grid', 'hex', 'rings', 'spiral', 'scatter', 'formation').
        cols (int): Number of matrix columns in grid and hex modes.
        rows (int): Number of matrix rows in grid and hex modes.
        spacing_x (float): Horizontal gap between particle centres in pixels.
        spacing_y (float): Vertical gap between particle centres in pixels.
        spacing (float): Unified isotropic spacing parameter for modes supporting a single distance.
        rings (int): Number of concentric shells in radial ring mode.
        count_per_ring (str): Comma-separated or scalar particle counts per radial ring.
        radius (float): Inner ring base radius in pixels.
        radius_step (float): Radial increment per successive concentric ring.
        rotate_step (float): Angular rotation offset applied between successive rings (degrees).
        count (int): Total particle count for spiral and scatter modes.
        turns (float): Number of complete 360-degree revolutions in spiral mode.
        max_radius (float): Maximum outer radial extent for spiral distributions.
        angle_step (float): Explicit incremental angular step per spiral element.
        area_width (float): Horizontal bounding width for pseudo-random scatter.
        area_height (float): Vertical bounding height for pseudo-random scatter.
        seed (int): Deterministic random seed for reproducible scatter distributions.
        anchor (str): Coordinate anchoring mode ('pieces', 'relative', 'parent_org', 'pos', 'absolute').
        order (str): 2D sorting order ('79', '97', '13', '31', '71', '17', '93', '39', '5', '-5', 'cw', 'ccw', 'rand').
        out_mode (str): Target output mode ('loops' or 'shape').
        active_index (int): Active 1-based piece index when called individually.
        parent_x (float): Parent coordinate origin X.
        parent_y (float): Parent coordinate origin Y.
        context (dict, optional): Graph execution context.

    Returns:
        Tuple[List[Dict[str, Any]], str]: A tuple comprising:
            - pieces: List of structured item dictionaries with transformed codes and local coordinates.
            - unified_relative_shape: Consolidated monolithic ASSDraw string of all elements.
    """
    if context is None:
        context = {}

    from domain.node_engine import _eval_num_expr

    def _eval_num_param(val, default_val=0.0):
        if val is None or val == "":
            return default_val
        try:
            return float(val)
        except Exception:
            try:
                return float(_eval_num_expr(val, context, default_val))
            except Exception:
                return default_val

    def _eval_int_param(val, default_val=1):
        if val is None or val == "":
            return default_val
        try:
            return int(float(val))
        except Exception:
            try:
                return int(round(float(_eval_num_expr(val, context, default_val))))
            except Exception:
                return default_val

    mode_clean = str(mode or "grid").strip().lower()
    target_w = _eval_num_param(width, 0.0)
    target_h = _eval_num_param(height, 0.0)
    sc_val = max(0.001, _eval_num_param(scale, 1.0))
    cols_val = _eval_int_param(cols, 5)
    rows_val = _eval_int_param(rows, 3)
    sp_x_val = _eval_num_param(spacing_x, 0.0)
    sp_y_val = _eval_num_param(spacing_y, 0.0)
    exp_val = _eval_num_param(explosion if explosion not in (0.0, "0", "0.0", "", None) else spacing, 0.0)
    sp_val = exp_val
    rings_val = _eval_int_param(rings, 3)

    c_per_ring_str = str(count_per_ring or "").strip()
    if c_per_ring_str and "," in c_per_ring_str:
        parsed_c_parts = []
        for p in c_per_ring_str.split(","):
            p_strip = p.strip()
            if p_strip:
                parsed_c_parts.append(str(_eval_int_param(p_strip, 1)))
        c_per_ring_str = ",".join(parsed_c_parts)
    elif c_per_ring_str:
        c_per_ring_str = str(_eval_int_param(c_per_ring_str, 1))

    rad_val = _eval_num_param(radius, 50.0)
    dr_val = _eval_num_param(radius_step, 30.0)
    d_rot_val = _eval_num_param(rotate_step, 0.0)
    count_val = _eval_int_param(count, 20)
    turns_val = _eval_num_param(turns, 2.0)
    max_r_val = _eval_num_param(max_radius, 100.0)
    a_step_val = _eval_num_param(angle_step, 0.0)
    aw_val = _eval_num_param(area_width, 150.0)
    ah_val = _eval_num_param(area_height, 100.0)
    seed_val = _eval_int_param(seed, 1)
    order_str = str(order or "79")

    cache_key = (
        str(particle),
        str(formation),
        target_w,
        target_h,
        sc_val,
        mode_clean,
        cols_val,
        rows_val,
        sp_x_val,
        sp_y_val,
        sp_val,
        rings_val,
        c_per_ring_str,
        rad_val,
        dr_val,
        d_rot_val,
        count_val,
        turns_val,
        max_r_val,
        a_step_val,
        aw_val,
        ah_val,
        seed_val,
        order_str,
        str(anchor or "pieces").strip().lower()
    )

    cached_pieces = _GLOBAL_SHAPE_ARRAY_CACHE.get(cache_key)
    if cached_pieces is not None:
        return cached_pieces

    from domain.clipper_engine import ClipperEngine
    from domain.particle_nodes import sort_particles, _point_in_contour

    raw_p_list = []
    if isinstance(particle, list):
        raw_p_list = [str(p) for p in particle if str(p).strip()]
    elif isinstance(particle, str):
        if "|" in particle:
            raw_p_list = [p.strip() for p in particle.split("|") if p.strip()]
        elif "\n" in particle:
            raw_p_list = [p.strip() for p in particle.splitlines() if p.strip()]
        else:
            raw_p_list = [particle.strip()] if particle.strip() else []

    if not raw_p_list:
        raw_p_list = ["m 0 0 l 10 0 l 10 10 l 0 10"]

    resolved_particles = []
    particle_tags_list = []
    for p_str in raw_p_list:
        r_shp = resolve_shape_value(p_str, context)
        if not r_shp or not r_shp.strip():
            r_shp = "m 0 0 l 10 0 l 10 10 l 0 10"
        p_tag, clean_p = split_shape_and_tags(r_shp)
        if not clean_p or not clean_p.strip():
            clean_p = "m 0 0 l 10 0 l 10 10 l 0 10"
        resolved_particles.append(clean_p)
        particle_tags_list.append(p_tag)

    prepared_particles = []
    eff_widths = []
    eff_heights = []

    for p_shp in resolved_particles:
        cnts = ClipperEngine.parse_assdraw(p_shp)
        _, _, _, _, _, _, pw, ph = ClipperEngine.get_bbox(cnts)
        
        sx = (target_w / max(0.001, pw)) if target_w > 0 else 1.0
        sy = (target_h / max(0.001, ph)) if target_h > 0 else 1.0
        if target_w > 0 and target_h <= 0: sy = sx
        elif target_h > 0 and target_w <= 0: sx = sy

        sx *= sc_val
        sy *= sc_val

        norm_shp = shape_manipulator(context, drawing=p_shp, scale_x=sx, scale_y=sy, mode="center")
        prepared_particles.append(norm_shp)
        eff_widths.append(pw * sx)
        eff_heights.append(ph * sy)

    max_eff_w = max(eff_widths) if eff_widths else 10.0
    max_eff_h = max(eff_heights) if eff_heights else 10.0

    raw_items = []

    if "form" in mode_clean or "guia" in mode_clean:
        f_shp = resolve_shape_value(formation, context)
        if not f_shp or not f_shp.strip():
            f_shp = "m 0 0 l 100 0 l 100 100 l 0 100"

        # Discard formation guide tags, isolating pure silhouette geometry for ray-casting
        _, clean_formation = split_shape_and_tags(f_shp)
        if not clean_formation or not clean_formation.strip():
            clean_formation = "m 0 0 l 100 0 l 100 100 l 0 100"

        f_cnts = ClipperEngine.parse_assdraw(clean_formation)
        f_min_x, f_min_y, f_max_x, f_max_y, fcx, fcy, fw, fh = ClipperEngine.get_bbox(f_cnts)

        f_scale_x = (target_w / fw) if (target_w > 0 and fw > 0) else 1.0
        f_scale_y = (target_h / fh) if (target_h > 0 and fh > 0) else 1.0
        if f_scale_x != 1.0 or f_scale_y != 1.0:
            f_cnts = [np.column_stack(((c[:, 0] - fcx) * f_scale_x + fcx, (c[:, 1] - fcy) * f_scale_y + fcy)) for c in f_cnts]
            f_min_x, f_min_y, f_max_x, f_max_y, fcx, fcy, fw, fh = ClipperEngine.get_bbox(f_cnts)

        step_x = max(1.0, max_eff_w)
        step_y = max(1.0, max_eff_h)

        grid_w = max(1.0, f_max_x - f_min_x)
        grid_h = max(1.0, f_max_y - f_min_y)
        est_points = (grid_w / step_x) * (grid_h / step_y)
        if est_points > 5000:
            scale_step = math.sqrt(est_points / 5000.0)
            step_x *= scale_step
            step_y *= scale_step

        x_ticks = np.arange(f_min_x + step_x * 0.5, f_max_x + step_x * 0.25, step_x)
        y_ticks = np.arange(f_min_y + step_y * 0.5, f_max_y + step_y * 0.25, step_y)

        if len(x_ticks) > 0 and len(y_ticks) > 0:
            gx_grid, gy_grid = np.meshgrid(x_ticks, y_ticks)
            pts_gx = gx_grid.flatten()
            pts_gy = gy_grid.flatten()
            grid_cols_cnt = len(x_ticks)
            grid_rows_cnt = len(y_ticks)

            c_center = (grid_cols_cnt + 1) / 2.0
            r_center = (grid_rows_cnt + 1) / 2.0

            cnt_bboxes = [(cnt, np.min(cnt, axis=0), np.max(cnt, axis=0)) for cnt in f_cnts]
            inside_mask = np.zeros(len(pts_gx), dtype=int)

            for cnt, c_min, c_max in cnt_bboxes:
                bbox_mask = (pts_gx >= c_min[0]) & (pts_gx <= c_max[0]) & (pts_gy >= c_min[1]) & (pts_gy <= c_max[1])
                if np.any(bbox_mask):
                    sub_inside = point_in_contour_vectorized(pts_gx[bbox_mask], pts_gy[bbox_mask], cnt)
                    inside_mask[bbox_mask] += sub_inside.astype(int)

            valid_indices = np.where(inside_mask % 2 == 1)[0]
            eff_sp_x = sp_x_val if sp_x_val != 0 else sp_val
            eff_sp_y = sp_y_val if sp_y_val != 0 else sp_val

            anchor_clean = str(anchor or "pieces").strip().lower()
            is_already_centered = (f_min_x < 0 < f_max_x and f_min_y < 0 < f_max_y)
            if "rel" in anchor_clean or is_already_centered:
                ref_cx, ref_cy = 0.0, 0.0
            else:
                ref_cx, ref_cy = fcx, fcy

            for idx_pt in valid_indices:
                gx = float(pts_gx[idx_pt])
                gy = float(pts_gy[idx_pt])
                c_idx = int((idx_pt % grid_cols_cnt) + 1)
                r_idx = int((idx_pt // grid_cols_cnt) + 1)

                rel_x = gx - ref_cx
                rel_y = gy - ref_cy

                final_x = rel_x + (c_idx - c_center) * eff_sp_x
                final_y = rel_y + (r_idx - r_center) * eff_sp_y

                raw_items.append({
                    "x": final_x,
                    "y": final_y,
                    "col": c_idx,
                    "row": r_idx,
                    "angle": 0.0,
                    "ring": 1,
                    "idx_ring": len(raw_items) + 1
                })

        if not raw_items:
            raw_items.append({"x": 0.0, "y": 0.0, "col": 1, "row": 1, "angle": 0.0, "ring": 1, "idx_ring": 1})

    elif "ring" in mode_clean or "anillo" in mode_clean or "radial" in mode_clean:
        n_rings = max(1, rings_val)
        base_r = rad_val
        dr = dr_val
        d_rot = d_rot_val
        eff_diam = max(1.0, max(max_eff_w, max_eff_h))

        counts_list = []
        if c_per_ring_str:
            if "," in c_per_ring_str:
                counts_list = [max(1, int(float(v.strip()))) for v in c_per_ring_str.split(",") if v.strip()]
            else:
                try:
                    counts_list = [max(1, int(float(c_per_ring_str)))]
                except Exception:
                    counts_list = []

        eff_step = max(1.0, eff_diam + sp_val)
        for k in range(n_rings):
            cur_r = base_r + k * dr
            if counts_list:
                nk = counts_list[k % len(counts_list)]
            else:
                perimeter = 2.0 * math.pi * max(0.1, abs(cur_r))
                nk = max(1, int(round(perimeter / eff_step)))

            d_theta = 360.0 / nk
            theta_0 = k * d_rot

            for j in range(nk):
                theta_deg = theta_0 + j * d_theta
                rad = math.radians(theta_deg)
                gx = cur_r * math.cos(rad)
                gy = cur_r * math.sin(rad)
                raw_items.append({
                    "x": gx,
                    "y": gy,
                    "col": j + 1,
                    "row": k + 1,
                    "angle": round(theta_deg, 2),
                    "ring": k + 1,
                    "idx_ring": j + 1
                })

    elif "spiral" in mode_clean or "espiral" in mode_clean:
        n_pts = max(1, count_val)
        n_turns = turns_val
        max_r = max_r_val
        a_step = a_step_val

        for i in range(n_pts):
            t = (i / max(1, n_pts - 1)) if n_pts > 1 else 0.0
            cur_r = max_r * t
            theta_deg = (i * a_step) if a_step != 0 else (t * n_turns * 360.0)
            rad = math.radians(theta_deg)
            gx = cur_r * math.cos(rad)
            gy = cur_r * math.sin(rad)
            raw_items.append({
                "x": gx,
                "y": gy,
                "col": i + 1,
                "row": 1,
                "angle": round(theta_deg, 2),
                "ring": 1,
                "idx_ring": i + 1
            })

    elif "scatter" in mode_clean or "dispers" in mode_clean or "rand" in mode_clean:
        n_pts = max(1, count_val)
        aw = max(1.0, aw_val)
        ah = max(1.0, ah_val)
        s_seed = seed_val
        rng = np.random.RandomState(abs(s_seed) % 1000000)

        xs = rng.uniform(-aw / 2.0, aw / 2.0, size=n_pts)
        ys = rng.uniform(-ah / 2.0, ah / 2.0, size=n_pts)
        for i in range(n_pts):
            raw_items.append({
                "x": float(xs[i]),
                "y": float(ys[i]),
                "col": i + 1,
                "row": 1,
                "angle": 0.0,
                "ring": 1,
                "idx_ring": i + 1
            })

    elif "hex" in mode_clean or "panal" in mode_clean:
        n_cols = max(1, cols_val)
        n_rows = max(1, rows_val)
        pitch_x = max_eff_w + sp_val
        pitch_y = pitch_x * math.sqrt(3.0) / 2.0

        total_w = (n_cols - 1) * pitch_x + pitch_x * 0.5
        total_h = (n_rows - 1) * pitch_y

        for r in range(n_rows):
            row_shift = (pitch_x * 0.5) if (r % 2 == 1) else 0.0
            for c in range(n_cols):
                gx = c * pitch_x + row_shift - total_w / 2.0
                gy = r * pitch_y - total_h / 2.0
                raw_items.append({
                    "x": gx,
                    "y": gy,
                    "col": c + 1,
                    "row": r + 1,
                    "angle": 0.0,
                    "ring": 0,
                    "idx_ring": 0
                })

    else:
        n_cols = max(1, cols_val)
        n_rows = max(1, rows_val)
        sp_x = sp_x_val
        sp_y = sp_y_val

        pitch_x = max_eff_w + sp_x
        pitch_y = max_eff_h + sp_y

        total_w = (n_cols - 1) * pitch_x
        total_h = (n_rows - 1) * pitch_y
        total_h = (n_rows - 1) * pitch_y

        for r in range(n_rows):
            for c in range(n_cols):
                gx = c * pitch_x - total_w / 2.0
                gy = r * pitch_y - total_h / 2.0
                raw_items.append({
                    "x": gx,
                    "y": gy,
                    "col": c + 1,
                    "row": r + 1,
                    "angle": 0.0,
                    "ring": 0,
                    "idx_ring": 0
                })

    if not raw_items:
        raw_items = [{"x": 0.0, "y": 0.0, "col": 1, "row": 1, "angle": 0.0, "ring": 0, "idx_ring": 0}]

    sorted_items = sort_particles(raw_items, order_code=order, get_xy=lambda it: (it["x"], it["y"]))

    pieces = []
    combined_parts = []
    for i, it in enumerate(sorted_items):
        p_base = prepared_particles[i % len(prepared_particles)]
        p_tag = particle_tags_list[i % len(particle_tags_list)] if particle_tags_list else ""
        cx = float(it["x"])
        cy = float(it["y"])
        rel_code = shape_manipulator(context, drawing=p_base, offset_x=cx, offset_y=cy, mode="center")
        combined_parts.append(rel_code)
        pieces.append({
            "code": rel_code,
            "rel_code": rel_code,
            "cx": cx,
            "cy": cy,
            "col": it["col"],
            "row": it["row"],
            "angle": it["angle"],
            "ring": it.get("ring", 1),
            "idx_ring": it.get("idx_ring", 1),
            "base_particle": p_base,
            "tags": p_tag
        })

    unified_relative_shape = " ".join(combined_parts)
    cache_val = (pieces, unified_relative_shape)
    _lru_cache_put(_GLOBAL_SHAPE_ARRAY_CACHE, _GLOBAL_SHAPE_ARRAY_MAX_CACHE, cache_key, cache_val)
    return cache_val


def shape_array_node(
    context=None,
    particle="m 0 0 l 10 0 l 10 10 l 0 10",
    formation="",
    width=0.0,
    height=0.0,
    scale=1.0,
    t=1.0,
    anchor="pieces",
    order="79",
    mode="grid",
    out_mode="loops",
    cols=5,
    rows=3,
    spacing_x=0.0,
    spacing_y=0.0,
    spacing=0.0,
    explosion=0.0,
    rings=3,
    count_per_ring="",
    radius=50.0,
    radius_step=30.0,
    rotate_step=0.0,
    count=20,
    turns=2.0,
    max_radius=100.0,
    angle_step=0.0,
    area_width=150.0,
    area_height=100.0,
    seed=1,
    tags="",
    **kwargs
):
    r"""Execute evaluation for the Shape/Array node in the DAG execution pipeline.

    Orchestrates high-throughput 2D vector formations and particle arrays. Supports both
    iterative sub-loop decomposition (emitting individual pieces with discrete \pos(x,y) coordinates
    and a_i/a_n iterator indices) and monolithic shape unification (combining all items into a single
    continuous ASSDraw drawing with optional tag fusion).

    Args:
        context (dict, optional): Graph execution context containing active units and metrics.
        particle: Input particle ASSDraw string, shape name, or list of shapes.
        formation: Silhouette guide vector geometry for 'formation' mode.
        width (float): Target bounding box width in pixels.
        height (float): Target bounding box height in pixels.
        scale (float): Global uniform scale factor.
        t (float): Progressive formation reveal factor (clamped to [0.0, 1.0]).
        anchor (str): Spatial anchor mode ('pieces', 'relative', 'parent_org', 'pos', 'absolute').
        order (str): 2D spatial sorting order (Numpad, radial, or random).
        mode (str): Layout topology ('grid', 'hex', 'rings', 'spiral', 'scatter', 'formation').
        out_mode (str): Output emission mode ('loops' or 'shape').
        cols (int): Number of matrix columns.
        rows (int): Number of matrix rows.
        spacing_x (float): Horizontal spacing in pixels.
        spacing_y (float): Vertical spacing in pixels.
        spacing (float): Unified isotropic spacing in pixels.
        rings (int): Concentric radial ring count.
        count_per_ring: Particle count per ring.
        radius (float): Base inner ring radius in pixels.
        radius_step (float): Radius delta per ring.
        rotate_step (float): Angular rotation delta per ring in degrees.
        count (int): Particle count for spiral/scatter.
        turns (float): Complete spiral revolutions.
        max_radius (float): Maximum spiral radius extent.
        angle_step (float): Angle increment per spiral particle.
        area_width (float): Scatter bounding width.
        area_height (float): Scatter bounding height.
        seed (int): Deterministic random seed for scatter.
        tags (str): ASS tags to fuse into monolithic shape outputs.
        **kwargs: Additional dynamic properties passed from the graph evaluator.

    Returns:
        Tuple[str, str, float, float, float, int, int, int, int]:
            - Shape: Active piece ASSDraw code or combined monolithic geometry.
            - \pos Tag: Formatted '\pos(X,Y)' string.
            - X: Cartesian horizontal position in screen space (px).
            - Y: Cartesian vertical position in screen space (px).
            - Angle (\frz): Orientation angle in degrees.
            - Index (a_i): 1-based ordinal index of the active particle.
            - Total (a_n): Total count of generated particles.
            - Col / Ring: Column index or ring index (1-based).
            - Row / IdxRing: Row index or ring-local item index (1-based).
    """
    if context is None:
        context = {}

    unit = context.get('active_unit') if isinstance(context, dict) else None
    if not unit and isinstance(context, dict):
        unit = context.get('char') or context.get('syl') or context.get('word')
    line = context.get('active_line') if isinstance(context, dict) else (context.get('line') if isinstance(context, dict) else None)
    if not line and unit and hasattr(unit, 'line'):
        line = getattr(unit, 'line', None)

    parent_x, parent_y = resolve_unit_origin(context)

    pieces, unified_relative_shape = shape_array_core(
        particle=particle,
        formation=formation,
        width=width,
        height=height,
        scale=scale,
        mode=mode,
        cols=cols,
        rows=rows,
        spacing_x=spacing_x,
        spacing_y=spacing_y,
        spacing=spacing,
        explosion=explosion,
        rings=rings,
        count_per_ring=count_per_ring,
        radius=radius,
        radius_step=radius_step,
        rotate_step=rotate_step,
        count=count,
        turns=turns,
        max_radius=max_radius,
        angle_step=angle_step,
        area_width=area_width,
        area_height=area_height,
        seed=seed,
        anchor=anchor,
        order=order,
        out_mode=out_mode,
        parent_x=parent_x,
        parent_y=parent_y,
        context=context
    )

    total_pieces = len(pieces)
    out_mode_clean = str(out_mode or "Loops").strip().lower()
    anchor_mode = str(anchor or "pieces").strip().lower()

    try:
        t_val = float(t) if t not in ("", None) else 1.0
    except Exception:
        t_val = 1.0
    t_clamped = max(0.0, min(1.0, t_val))
    visible_count = max(0, int(round(total_pieces * t_clamped)))

    if "shape" in out_mode_clean and "loop" not in out_mode_clean:
        if isinstance(context, dict):
            context['a_i'] = 1
            context['a_n'] = 1
            context['a_max'] = 1
            context['maxloop'] = 1

        if visible_count <= 0:
            pos_str = f"\\pos({parent_x:.2f},{parent_y:.2f})".rstrip('0').rstrip('.') if (parent_x != 0 or parent_y != 0) else ""
            return "", pos_str, round(parent_x, 2), round(parent_y, 2), 0.0, 0, total_pieces, 1, 1

        active_pieces = pieces[:visible_count]
        piece_drawings = []
        eff_anchor = "relative" if anchor_mode in ("pieces", "relative") else anchor_mode
        tags_val = tags if tags else (kwargs.get("tag") or "")
        for p in active_pieces:
            anc_res = resolve_piece_anchor(p["rel_code"], piece_cx=p["cx"], piece_cy=p["cy"], parent_x=parent_x, parent_y=parent_y, anchor=eff_anchor, context=context)
            formatted_code = anc_res["formatted_code"]
            p_tags = p.get("tags", "")
            if p_tags and not (tags_val and str(tags_val).strip()):
                anc_tags, pure_code = split_shape_and_tags(formatted_code)
                final_tags = merge_override_tags(p_tags, anc_tags)
                piece_drawings.append(f"{final_tags}{pure_code}")
            else:
                piece_drawings.append(formatted_code)

        if tags_val and str(tags_val).strip():
            from domain.clipper_engine import ClipperEngine
            combined_code = ClipperEngine.fusion_shapes_tags(piece_drawings, tags=tags_val)
        else:
            combined_code = " ".join(piece_drawings)

        pos_str = f"\\pos({parent_x:.2f},{parent_y:.2f})".rstrip('0').rstrip('.') if (parent_x != 0 or parent_y != 0) else ""
        return combined_code, pos_str, round(parent_x, 2), round(parent_y, 2), 0.0, 1, total_pieces, 1, 1

    if isinstance(context, dict):
        context['a_n'] = total_pieces
        context['a_max'] = total_pieces
        context['maxloop'] = total_pieces

    a_i_val = int(float(context.get('a_i', context.get('j', context.get('fx_i', context.get('i', 1)))))) if isinstance(context, dict) else 1
    
    if visible_count <= 0 or a_i_val > visible_count:
        pos_str = f"\\pos({parent_x:.2f},{parent_y:.2f})".rstrip('0').rstrip('.') if (parent_x != 0 or parent_y != 0) else ""
        return "", pos_str, round(parent_x, 2), round(parent_y, 2), 0.0, a_i_val, total_pieces, 1, 1

    idx = max(0, min(a_i_val - 1, total_pieces - 1))
    piece = pieces[idx]

    cx = piece["cx"]
    cy = piece["cy"]
    ang = piece["angle"]
    col_val = piece["col"]
    row_val = piece["row"]

    anc_res = resolve_piece_anchor(piece["rel_code"], piece_cx=cx, piece_cy=cy, parent_x=parent_x, parent_y=parent_y, anchor=anchor_mode, context=context)
    formatted_code = anc_res["formatted_code"]
    p_tags = piece.get("tags", "")
    if p_tags:
        anc_tags, pure_code = split_shape_and_tags(formatted_code)
        final_tags = merge_override_tags(p_tags, anc_tags)
        piece_code = f"{final_tags}{pure_code}"
    else:
        piece_code = formatted_code
    px = round(anc_res["pos_x"], 2)
    py = round(anc_res["pos_y"], 2)

    if isinstance(context, dict):
        context['a_i'] = a_i_val
        context['x'] = px
        context['y'] = py
        context['fx_pos_x'] = px
        context['fx_pos_y'] = py
        context['col'] = col_val
        context['row'] = row_val
        context['angle'] = ang

    pos_str = f"\\pos({px:.2f},{py:.2f})".rstrip('0').rstrip('.')
    return piece_code, pos_str, round(px, 2), round(py, 2), round(ang, 2), a_i_val, total_pieces, col_val, row_val


NODE_REGISTRY["Shape/Array"] = shape_array_node
NODE_REGISTRY["Array"] = shape_array_node
NODE_REGISTRY["Shape/Array"] = shape_array_node
NODE_REGISTRY["Array"] = shape_array_node



def _split_shape_contours(raw_shp):
    """
    Splits an ASS vector drawing into individual sub-contours (pieces commencing with 'm').

    Args:
        raw_shp (str): ASS vector drawing string.

    Returns:
        list[str]: Discrete sub-contour drawing strings.
    """
    if not raw_shp or not str(raw_shp).strip():
        return []
    tokens = _tokenize_shape_with_tags(str(raw_shp).strip())
    contours = []
    current_tokens = []
    for tok in tokens:
        if tok.startswith('{') and tok.endswith('}') and any(not t.startswith('{') for t in current_tokens):
            contours.append(_join_shape_tokens(current_tokens, trailing_space=True))
            current_tokens = [tok]
        elif tok.lower() == 'm' and any(not t.startswith('{') for t in current_tokens):
            contours.append(_join_shape_tokens(current_tokens, trailing_space=True))
            current_tokens = [tok]
        else:
            current_tokens.append(tok)
    if current_tokens:
        contours.append(_join_shape_tokens(current_tokens, trailing_space=True))
    return contours


def _shape_filter_vertices(drawing, expr_x="x", expr_y="y", t=1.0, subdivs=0, context=None):
    """
    Evaluates analytical mathematical expressions independently for each vertex in an ASS drawing.

    Exposes geometric metrics and trigonometric/algebraic functions in an isolated evaluation
    environment, blending original and evaluated coordinates with interpolation factor t.
    Supports prior curve subdivision via De Casteljau's algorithm to densify vertex distribution.

    Evaluation environment per vertex:
        - Coordinates: x, y (current vertex), cx, cy (bounding box centre),
          minx, miny, maxx, maxy (bounding box limits), width, height.
        - Indices: i (0-based vertex index), n / Pn (total vertices), t (progress factor).
        - Trigonometric / Math: sin, cos, tan, asin, acos, atan2, rad, deg, pi, sqrt,
          abs, min, max, exp, log, rand(seed, min, max).

    Mathematical formulation:
        final_x = x + t * (eval(expr_x) - x)
        final_y = y + t * (eval(expr_y) - y)

    Args:
        drawing (str | Any): ASS vector drawing string, variable reference, or node output.
        expr_x (str): Mathematical expression for horizontal coordinate.
        expr_y (str): Mathematical expression for vertical coordinate.
        t (float | str): Interpolation factor in [0.0, 1.0]. Evaluated via math AST.
        subdivs (float | str): Prior subdivision step threshold (0.0 to bypass).
        context (dict, optional): Node evaluation context containing active line/syllable metrics.

    Returns:
        str: Transformed ASS vector drawing string.
    """
    raw_shp = resolve_shape_value(drawing, context)
    if not raw_shp:
        return ""

    from domain.node_engine import _eval_num_expr
    try:
        t_val = float(_eval_num_expr(t, context, 1.0))
    except Exception:
        t_val = 1.0

    try:
        sub_val = float(_eval_num_expr(subdivs, context, 0.0))
    except Exception:
        sub_val = 0.0

    if sub_val > 0:
        raw_shp = _shape_redraw_bezier(raw_shp, factor=sub_val, context=context)

    all_coords = []
    tokens = _tokenize_shape_with_tags(raw_shp.strip())
    cmd = None
    i = 0
    n_tok = len(tokens)
    coord_indices = []

    while i < n_tok:
        tok = tokens[i]
        tok_lower = tok.lower()
        if tok_lower in ('m', 'l', 'b', 'c'):
            cmd = tok_lower
            i += 1
            continue
        if i + 1 < n_tok:
            try:
                x_val = float(tokens[i])
                y_val = float(tokens[i + 1])
                coord_indices.append((i, i + 1, x_val, y_val))
                all_coords.append((x_val, y_val))
                i += 2
                continue
            except ValueError:
                pass
        i += 1

    if not all_coords:
        return raw_shp

    min_x = min(pt[0] for pt in all_coords)
    max_x = max(pt[0] for pt in all_coords)
    min_y = min(pt[1] for pt in all_coords)
    max_y = max(pt[1] for pt in all_coords)
    width = max(1e-6, max_x - min_x)
    height = max(1e-6, max_y - min_y)
    cx = (min_x + max_x) / 2.0
    cy = (min_y + max_y) / 2.0
    total_pts = len(all_coords)

    base_env = {
        "cx": cx, "cy": cy, "Cx": cx, "Cy": cy,
        "width": width, "height": height,
        "minx": min_x, "miny": min_y,
        "maxx": max_x, "maxy": max_y,
        "n": total_pts, "Pn": total_pts,
        "t": t_val,
        "sin": math.sin, "cos": math.cos, "tan": math.tan,
        "asin": math.asin, "acos": math.acos, "atan2": math.atan2,
        "rad": math.radians, "deg": math.degrees,
        "pi": math.pi, "PI": math.pi,
        "sqrt": math.sqrt, "abs": abs,
        "min": min, "max": max,
        "exp": math.exp, "log": math.log,
        "floor": math.floor, "ceil": math.ceil, "round": round
    }
    if isinstance(context, dict):
        for k, v in context.items():
            if k not in base_env and isinstance(v, (int, float, str)):
                try:
                    base_env[k] = float(v)
                except Exception:
                    pass

    str_expr_x = str(expr_x).strip() if expr_x not in (None, "") else "x"
    str_expr_y = str(expr_y).strip() if expr_y not in (None, "") else "y"

    out_tokens = list(tokens)
    for k_idx, (idx_x, idx_y, x, y) in enumerate(coord_indices):
        k = k_idx + 1
        do = math.hypot(x, y)
        dc = math.hypot(x - cx, y - cy)
        ao = (math.degrees(math.atan2(-y, x)) + 360.0) % 360.0
        ac = (math.degrees(math.atan2(-(y - cy), x - cx)) + 360.0) % 360.0
        mx = (x - min_x) / width
        my = (y - min_y) / height
        mp = (k_idx) / float(total_pts - 1) if total_pts > 1 else 0.0

        pt_env = dict(base_env)
        pt_env.update({
            "x": x, "y": y,
            "i": k, "k": k, "Pk": k,
            "mx": mx, "my": my, "Mx": mx, "My": my,
            "mp": mp, "Mp": mp,
            "do": do, "Do": do,
            "dc": dc, "Dc": dc,
            "ao": ao, "Ao": ao,
            "ac": ac, "Ac": ac
        })

        try:
            res_x = float(eval(str_expr_x, {"__builtins__": {}}, pt_env))
        except Exception:
            res_x = x

        try:
            res_y = float(eval(str_expr_y, {"__builtins__": {}}, pt_env))
        except Exception:
            res_y = y

        final_x = x + t_val * (res_x - x)
        final_y = y + t_val * (res_y - y)

        out_tokens[idx_x] = _format_num(final_x)
        out_tokens[idx_y] = _format_num(final_y)

    return _join_shape_tokens(out_tokens, trailing_space=True)


def _shape_filter_group(drawing, rot_step=0.0, scale_step=100.0, offset_x=0.0, offset_y=0.0, t=1.0, anchor="center", context=None):
    """
    Iterates over discrete sub-contours of a multi-contour shape applying cumulative transformations.

    Each contour island (delineated by 'm ...') is indexed sequentially (i = 0, 1, 2, ...).
    Transformations compound linearly per piece and are modulated by interpolation factor t:
        cur_rot = i * rot_step * t
        scale_factor = 1.0 + i * ((scale_step - 100.0) / 100.0) * t
        cur_off_x = i * offset_x * t
        cur_off_y = i * offset_y * t

    Args:
        drawing (str | Any): ASS vector drawing string, variable reference, or node output.
        rot_step (float | str): Cumulative angular rotation increment per sub-contour in degrees.
        scale_step (float | str): Cumulative scale percentage increment per sub-contour (100% = neutral).
        offset_x (float | str): Cumulative horizontal translation increment per sub-contour.
        offset_y (float | str): Cumulative vertical translation increment per sub-contour.
        t (float | str): Interpolation factor in [0.0, 1.0]. Blends cumulative transformations.
        anchor (str): Spatial anchor reference ('center', 'origin', 'relative', 'absolute').
        context (dict, optional): Node evaluation context containing active line/syllable metrics.

    Returns:
        str: Transformed multi-contour ASS vector drawing string.
    """
    raw_shp = resolve_shape_value(drawing, context)
    if not raw_shp:
        return ""

    from domain.node_engine import _eval_num_expr
    try:
        t_val = float(_eval_num_expr(t, context, 1.0))
    except Exception:
        t_val = 1.0

    try:
        r_step = float(_eval_num_expr(rot_step, context, 0.0))
    except Exception:
        r_step = 0.0

    try:
        s_step = float(_eval_num_expr(scale_step, context, 100.0))
    except Exception:
        s_step = 100.0

    try:
        off_x = float(_eval_num_expr(offset_x, context, 0.0))
    except Exception:
        off_x = 0.0

    try:
        off_y = float(_eval_num_expr(offset_y, context, 0.0))
    except Exception:
        off_y = 0.0

    sub_contours = _split_shape_contours(raw_shp)
    if not sub_contours:
        return raw_shp

    transformed_pieces = []
    for i_idx, piece_str in enumerate(sub_contours):
        cur_rot = i_idx * r_step * t_val
        scale_factor = 1.0 + i_idx * ((s_step - 100.0) / 100.0) * t_val
        scale_factor = max(0.001, scale_factor)
        cur_off_x = i_idx * off_x * t_val
        cur_off_y = i_idx * off_y * t_val

        p_res = piece_str
        if abs(scale_factor - 1.0) > 1e-4:
            p_res = shape_manipulator(context, drawing=p_res, scale_x=scale_factor, scale_y=scale_factor, mode=anchor)
        if abs(cur_rot) > 1e-4:
            p_res = shape_manipulator(context, drawing=p_res, rot=cur_rot, mode=anchor)
        if abs(cur_off_x) > 1e-4 or abs(cur_off_y) > 1e-4:
            p_res = shape_manipulator(context, drawing=p_res, offset_x=cur_off_x, offset_y=cur_off_y, mode="origin")

        transformed_pieces.append(p_res.strip())

    return " ".join(transformed_pieces) + " "


def _shape_filter_noise(drawing, radius_x=5.0, radius_y=5.0, subdivs=2.0, seed=0, context=None):
    """
    Applies pseudo-random spatial jitter and displacement to vertices in an ASS vector drawing.

    Displaces each coordinate independently within uniform bounds [-radius_x, +radius_x]
    and [-radius_y, +radius_y] using a repeatable pseudo-random number generator (PRNG)
    initialised with an explicit integer seed. Supports prior Bézier curve subdivision.

    Mathematical formulation:
        dx ~ Uniform(-radius_x, +radius_x)
        dy ~ Uniform(-radius_y, +radius_y)
        final_x = x + dx
        final_y = y + dy

    Args:
        drawing (str | Any): ASS vector drawing string, variable reference, or node output.
        radius_x (float | str): Maximum horizontal displacement radius.
        radius_y (float | str): Maximum vertical displacement radius.
        subdivs (float | str): Prior curve subdivision threshold in pixels (0.0 to bypass).
        seed (int | float | str): Deterministic PRNG seed.
        context (dict, optional): Node evaluation context containing active line/syllable metrics.

    Returns:
        str: Perturbed ASS vector drawing string.
    """
    raw_shp = resolve_shape_value(drawing, context)
    if not raw_shp:
        return ""

    from domain.node_engine import _eval_num_expr
    try:
        rx = float(_eval_num_expr(radius_x, context, 5.0))
    except Exception:
        rx = 5.0

    try:
        ry = float(_eval_num_expr(radius_y, context, 5.0))
    except Exception:
        ry = 5.0

    try:
        sub_val = float(_eval_num_expr(subdivs, context, 2.0))
    except Exception:
        sub_val = 2.0

    try:
        s_seed = int(float(_eval_num_expr(seed, context, 0)))
    except Exception:
        s_seed = 0

    if sub_val > 0:
        raw_shp = _shape_redraw_bezier(raw_shp, factor=sub_val, context=context)

    import random
    rng = random.Random(s_seed if s_seed != 0 else 42)

    tokens = _tokenize_shape_with_tags(raw_shp.strip())
    out_tokens = []
    i = 0
    n_tok = len(tokens)
    cmd = None

    while i < n_tok:
        tok = tokens[i]
        tok_lower = tok.lower()
        if tok_lower in ('m', 'l', 'b', 'c'):
            cmd = tok_lower
            out_tokens.append(tok)
            i += 1
            continue
        if i + 1 < n_tok:
            try:
                x = float(tokens[i])
                y = float(tokens[i + 1])
                dx = rng.uniform(-rx, rx) if rx > 0 else 0.0
                dy = rng.uniform(-ry, ry) if ry > 0 else 0.0
                out_tokens.append(_format_num(x + dx))
                out_tokens.append(_format_num(y + dy))
                i += 2
                continue
            except ValueError:
                pass
        out_tokens.append(tok)
        i += 1

    return _join_shape_tokens(out_tokens, trailing_space=True)


def shape_filter(
    context,
    drawing="",
    mode="vertices",
    expr_x="x",
    expr_y="y",
    t=1.0,
    subdivs=0.0,
    rot_step=0.0,
    scale_step=100.0,
    offset_x=0.0,
    offset_y=0.0,
    anchor="center",
    radius_x=5.0,
    radius_y=5.0,
    seed=0,
    **kwargs
):
    """
    Unified entry point for the Shape Filter node across 3 distinct operational modes:

    - 'Vertices': Evaluates per-vertex analytical mathematical expressions (expr_x, expr_y)
      in an isolated context exposing geometry bounds and trigonometric helpers, with time interpolation (t).
    - 'Group': Iterates over independent sub-contours ('m ...'), compounding linear rotation,
      scaling, and translation per piece, modulated by interpolation factor t.
    - 'Noise': Injects pseudo-random displacement within [-radius_x, +radius_x] and
      [-radius_y, +radius_y] using a seeded deterministic pseudo-random generator.

    Args:
        context (dict): Node evaluation context containing active line/syllable metrics.
        drawing (str | Any): ASS vector drawing string, variable reference, or node output.
        mode (str): Operational mode ('Vertices', 'Group', 'Noise').
        expr_x (str): Mathematical expression for horizontal coordinate (Vertices mode).
        expr_y (str): Mathematical expression for vertical coordinate (Vertices mode).
        t (float | str): Interpolation factor in [0.0, 1.0]. Evaluated via math AST.
        subdivs (float | str): Prior curve subdivision threshold in pixels (Vertices & Noise modes).
        rot_step (float | str): Cumulative angular rotation step in degrees (Group mode).
        scale_step (float | str): Cumulative scale percentage step (Group mode).
        offset_x (float | str): Cumulative horizontal offset step (Group mode).
        offset_y (float | str): Cumulative vertical offset step (Group mode).
        anchor (str): Spatial anchor reference ('center', 'origin', 'relative', 'absolute').
        radius_x (float | str): Maximum horizontal displacement radius (Noise mode).
        radius_y (float | str): Maximum vertical displacement radius (Noise mode).
        seed (int | float | str): Deterministic PRNG seed (Noise mode).
        **kwargs: Fallback parameters and legacy property aliases.

    Returns:
        str: Filtered ASS vector drawing string.
    """
    raw_shp = resolve_shape_value(drawing, context)
    if not raw_shp:
        return ""

    tags_prefix, raw_shp = split_shape_and_tags(raw_shp)
    if not raw_shp:
        return tags_prefix.strip()

    mode_clean = str(mode or "Vertices").strip().lower().replace("é", "e").replace("á", "a").replace("í", "i").replace("ó", "o").replace("ú", "u")

    if "vert" in mode_clean or "expr" in mode_clean:
        res = _shape_filter_vertices(
            drawing=raw_shp,
            expr_x=expr_x if expr_x is not None else kwargs.get("expr_x", "x"),
            expr_y=expr_y if expr_y is not None else kwargs.get("expr_y", "y"),
            t=t if t is not None else kwargs.get("t", 1.0),
            subdivs=subdivs if subdivs is not None else kwargs.get("subdivs", 0.0),
            context=context
        )
        return (tags_prefix + res) if res else tags_prefix.strip()

    elif "grup" in mode_clean or "group" in mode_clean or "piez" in mode_clean:
        res = _shape_filter_group(
            drawing=raw_shp,
            rot_step=rot_step if rot_step is not None else kwargs.get("rot_step", 0.0),
            scale_step=scale_step if scale_step is not None else kwargs.get("scale_step", 100.0),
            offset_x=offset_x if offset_x is not None else kwargs.get("offset_x", 0.0),
            offset_y=offset_y if offset_y is not None else kwargs.get("offset_y", 0.0),
            t=t if t is not None else kwargs.get("t", 1.0),
            anchor=anchor if anchor is not None else kwargs.get("anchor", "center"),
            context=context
        )
        return (tags_prefix + res) if res else tags_prefix.strip()

    elif "ruid" in mode_clean or "noise" in mode_clean or "rand" in mode_clean:
        res = _shape_filter_noise(
            drawing=raw_shp,
            radius_x=radius_x if radius_x is not None else kwargs.get("radius_x", 5.0),
            radius_y=radius_y if radius_y is not None else kwargs.get("radius_y", 5.0),
            subdivs=subdivs if subdivs is not None else kwargs.get("subdivs", 2.0),
            seed=seed if seed is not None else kwargs.get("seed", 0),
            context=context
        )
        return (tags_prefix + res) if res else tags_prefix.strip()

    res = _shape_filter_vertices(drawing=raw_shp, expr_x=expr_x, expr_y=expr_y, t=t, subdivs=subdivs, context=context)
    return tags_prefix + res if tags_prefix else res


NODE_REGISTRY["Shape/Filter"] = shape_filter
NODE_REGISTRY["Filter"] = shape_filter
NODE_REGISTRY["Shape/Filter"] = shape_filter
NODE_REGISTRY["Filter"] = shape_filter



def _parse_multi_pattern(val, default_val=4.0):
    """
    Parses numerical patterns, sequences, or token strings for stripe and border generators.

    Supports direct scalar numbers, lists, tuples, and strings formatted with delimiter syntax:
    - "8, 2, 4, 3" -> [(8.0, False), (2.0, False), (4.0, False), (3.0, False)]
    - "8, {2}, 4, {3}" -> [(8.0, False), (2.0, True), (4.0, False), (3.0, True)]
    - "8, -2, 4, -3" -> [(8.0, False), (2.0, True), (4.0, False), (3.0, True)]

    Parameters:
        val (int, float, list, tuple, or str): Raw input pattern specification.
        default_val (float): Fallback thickness dimension when parsing empty or invalid tokens.

    Returns:
        list of tuple: List of `(dimension: float, is_gap: bool)` pairs, where `is_gap=True`
        denotes an empty spacer gap rather than solid geometry.
    """
    if val is None or val == "":
        return [(float(default_val), False)]
    if isinstance(val, (int, float)):
        v = float(val)
        return [(abs(v), v < 0)]
    if isinstance(val, (list, tuple)):
        res = []
        for item in val:
            if isinstance(item, dict):
                g = float(item.get("gap", item.get("space", item.get("val", default_val))))
                res.append((abs(g), True))
            elif isinstance(item, (list, tuple)) and len(item) > 0:
                res.append((abs(float(item[0])), True))
            else:
                try:
                    num = float(item)
                    res.append((abs(num), num < 0))
                except Exception:
                    pass
        return res if res else [(float(default_val), False)]

    s = str(val).strip()
    tokens = re.findall(r'\{[^}]+\}|[+-]?(?:\d+(?:\.\d*)?|\.\d+)', s)
    if not tokens:
        try:
            num = float(s)
            return [(abs(num), num < 0)]
        except Exception:
            return [(float(default_val), False)]

    res = []
    for tok in tokens:
        tok = tok.strip()
        if tok.startswith("{") and tok.endswith("}"):
            inner = tok[1:-1].strip()
            try:
                g = float(inner)
                res.append((abs(g), True))
            except Exception:
                pass
        else:
            try:
                num = float(tok)
                res.append((abs(num), num < 0))
            except Exception:
                pass
    return res if res else [(float(default_val), False)]


def _get_drawing_bbox(drawing):
    """
    Calculates 2D axis-aligned bounding box (min_x, max_x, min_y, max_y) of an ASS drawing.

    Parameters:
        drawing (str): ASSdraw command string containing coordinate tokens.

    Returns:
        tuple of float: (min_x, max_x, min_y, max_y) bounding coordinates.
    """
    s = str(drawing)
    clean_s = re.sub(r'\{[^}]*\}', ' ', s) if '{' in s else s
    tokens = clean_s.split()
    coords = []
    for tok in tokens:
        try:
            coords.append(float(tok))
        except ValueError:
            pass
    if coords and len(coords) >= 2:
        xs = coords[0::2]
        ys = coords[1::2]
        return min(xs), max(xs), min(ys), max(ys)
    return 0.0, 100.0, 0.0, 100.0


def _invert_shape_contour(raw_shp):
    """
    Reverses contour segment traversal direction for negative/hole subtraction in ASSdraw.

    Parameters:
        raw_shp (str): ASSdraw command string to invert.

    Returns:
        str: ASSdraw string with reversed segment order starting with a new 'm' command.
    """
    contours = parse_assdraw_segments(raw_shp)
    if not contours:
        return ""
    out_tokens = []
    for c in contours:
        segs = c.get('segments', [])
        if not segs:
            continue
        rev_segs = []
        for s in reversed(segs):
            stype = s.get('type', 'l')
            if stype == 'l':
                rev_segs.append(f"l {_format_num(s['p0'][0])} {_format_num(s['p0'][1])}")
            elif stype in ('b', 'c'):
                rev_segs.append(f"b {_format_num(s['p2'][0])} {_format_num(s['p2'][1])} {_format_num(s['p1'][0])} {_format_num(s['p1'][1])} {_format_num(s['p0'][0])} {_format_num(s['p0'][1])}")
        
        last_seg = segs[-1]
        last_pt = last_seg['p3'] if last_seg.get('type') in ('b', 'c') else last_seg['p1']
        out_tokens.append(f"m {_format_num(last_pt[0])} {_format_num(last_pt[1])} " + " ".join(rev_segs))
    return " ".join(out_tokens) + " "


def _reorder_multi_pieces(pieces, order="normal", context=None):
    """
    Reorders a collection of procedural shape pieces according to 1D/2D canonical schemes.

    Supported ordering schemes:
        - 'normal' / '0' / 'natural' / '79' / 'cw' / 'path': Original generator order.
        - 'invert' / 'inv' / 'reverse' / '31' / 'ccw' / '-1' / 'path_inv': Reversed order.
        - 'odd_even' / 'even_odd': Alternating parity (even indices then odd indices).
        - '5' / 'center': Center outwards based on index distance from list midpoint.
        - '-5' / 'edges': Edges inwards towards list midpoint.
        - 'rand' / 'random': Stochastic random shuffle.

    Parameters:
        pieces (list): List of piece drawing strings or descriptors.
        order (str): Traversal order name or code.
        context (dict or None): Execution evaluation context.

    Returns:
        list: Reordered list of pieces.
    """
    if not pieces or len(pieces) <= 1:
        return list(pieces)

    order_str = str(order or "normal").strip().lower()
    if "(" in order_str:
        order_str = order_str.split("(")[0].strip()

    if order_str in ("normal", "raw", "none", "0", "79", "cw", "natural", "path", "contour"):
        return list(pieces)

    if order_str in ("invert", "inv", "reverse", "31", "ccw", "-1", "path_inv", "contour_inv"):
        return list(reversed(pieces))

    if order_str in ("odd_even", "even_odd", "oddeven", "evenodd"):
        return list(pieces[0::2]) + list(pieces[1::2])

    n = len(pieces)
    mid = (n - 1) / 2.0

    if order_str in ("5", "center", "centro", "center to edges"):
        indices = sorted(range(n), key=lambda i: (abs(i - mid), i))
        return [pieces[i] for i in indices]

    if order_str in ("-5", "5_inv", "edges", "extremos", "edges to center"):
        indices = sorted(range(n), key=lambda i: (-abs(i - mid), i))
        return [pieces[i] for i in indices]

    if "rand" in order_str or "random" in order_str or "aleator" in order_str:
        import random
        copy_pieces = list(pieces)
        random.shuffle(copy_pieces)
        return copy_pieces

    return list(pieces)


def _finish_multi_pieces(pieces, anchor="center", tags="", context=None, return_list=False, canonical_center=None, t=1.0):
    """
    Anchors, aligns, and finalises a collection of procedural shape pieces.

    Translates coordinates based on the selected anchor ('center', 'origin', 'relative', 'absolute', 'pieces'),
    optionally merges ASS style override tags across pieces via ClipperEngine, and formats
    output as either a list of individual piece strings or a concatenated drawing string.

    Parameters:
        pieces (list of str): List of ASSdraw piece drawings.
        anchor (str): Spatial anchor alignment mode ('center', 'origin', 'relative', 'absolute', 'pieces').
        tags (str): ASS style tags to embed or interpolate across pieces.
        context (dict or None): Execution evaluation context.
        return_list (bool): If True, returns a Python list of pieces; otherwise concatenates.
        canonical_center (tuple of float or None): Explicit reference center coordinates (cx, cy).
        t (float): Normalized animation progress factor [0.0, 1.0].

    Returns:
        list of str or str: Final anchored shape drawing(s).
    """
    if not pieces:
        return [] if return_list else ""
    valid_pieces = [p for p in pieces if p and str(p).strip()]
    if not valid_pieces:
        return [] if return_list else ""

    anchor_str = str(anchor or "center").strip().lower()

    all_coords = []
    piece_tokens_list = []
    for p in valid_pieces:
        toks = p.split()
        piece_tokens_list.append(toks)
        for tok in toks:
            try:
                all_coords.append(float(tok))
            except ValueError:
                pass

    min_x, max_x, min_y, max_y = 0.0, 0.0, 0.0, 0.0
    cx, cy = 0.0, 0.0
    if all_coords and len(all_coords) >= 2:
        xs = all_coords[0::2]
        ys = all_coords[1::2]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        cx = (min_x + max_x) / 2.0
        cy = (min_y + max_y) / 2.0

    pos_x, pos_y = resolve_unit_origin(context)
    center_ref_x, center_ref_y = canonical_center if canonical_center is not None else (cx, cy)

    if return_list:
        # In Loops mode, return pieces in canonical local coordinates without baking screen
        # offsets yet; shape_multi applies per-piece anchoring or clip translation once.
        if anchor_str in ("origin", "topleft"):
            ref_x, ref_y = min_x, min_y
        else:
            ref_x, ref_y = center_ref_x, center_ref_y
        base_x, base_y = 0.0, 0.0
    elif anchor_str in ("origin", "topleft"):
        ref_x, ref_y = min_x, min_y
        base_x, base_y = 0.0, 0.0
    elif anchor_str in ("absolute", "abs"):
        ref_x, ref_y = center_ref_x, center_ref_y
        base_x, base_y = pos_x, pos_y
    elif "rel" in anchor_str or anchor_str in ("pieces", "piece", "parent_org", "pos"):
        ref_x, ref_y = 0.0, 0.0
        base_x, base_y = 0.0, 0.0
    else:  # "center" fallback
        ref_x, ref_y = center_ref_x, center_ref_y
        base_x, base_y = 0.0, 0.0

    v_factor = 1.0
    if isinstance(context, dict):
        try:
            from domain.source_metadata import get_video_x_correct_factor
            v_factor = get_video_x_correct_factor(context)
        except Exception:
            v_factor = 1.0
    is_anamorphic = abs(v_factor - 1.0) > 1e-5 and v_factor > 0

    if abs(ref_x) < 1e-6 and abs(ref_y) < 1e-6 and abs(base_x) < 1e-6 and abs(base_y) < 1e-6 and not is_anamorphic:
        anchored_pieces = valid_pieces
    else:
        anchored_pieces = []
        for toks in piece_tokens_list:
            out_tokens = []
            i = 0
            while i < len(toks):
                token = toks[i]
                try:
                    x_val = float(token)
                    if i + 1 < len(toks):
                        try:
                            y_val = float(toks[i + 1])
                            rel_x = (x_val - ref_x) * v_factor + base_x if is_anamorphic else (x_val - ref_x) + base_x
                            rel_y = (y_val - ref_y) + base_y
                            out_tokens.append(_format_num(rel_x))
                            out_tokens.append(_format_num(rel_y))
                            i += 2
                            continue
                        except ValueError:
                            pass
                    out_tokens.append(token)
                    i += 1
                except ValueError:
                    out_tokens.append(token)
                    i += 1
            anchored_pieces.append(" ".join(out_tokens))

    if return_list:
        return anchored_pieces

    if tags and str(tags).strip():
        from domain.clipper_engine import ClipperEngine
        return ClipperEngine.fusion_shapes_tags(anchored_pieces, tags=tags)
    return " ".join(anchored_pieces)


def _gen_multi1_concentric_squares(size=100.0, px_pattern="4", separation=0.0, t=1.0, anchor="center", context=None, tags="", return_list=False, order="normal"):
    """multi1: Concentric square frames with alternating thicknesses, gaps, spacing, and appearance ordering."""
    s_val = float(size) if size is not None else 100.0
    sep_val = float(separation) if separation is not None else 0.0
    t_clamped = max(0.0, min(1.0, float(t)))
    if t_clamped < 0.0001:
        return _finish_multi_pieces([], anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(0.0, 0.0), t=t_clamped)

    target_size = max(1.0, s_val)
    squares_key = ("multi1_squares", round(target_size, 2), str(px_pattern), round(sep_val, 2), str(order))
    cached = _MULTI_PIECES_FULL_CACHE.get(squares_key)
    if cached is not None:
        _MULTI_PIECES_FULL_CACHE.move_to_end(squares_key)
        full_pieces, can_cx, can_cy = cached
    else:
        pattern = _parse_multi_pattern(px_pattern, 4.0)
        px1, is_gap1 = pattern[0]
        px1 = max(0.1, px1)
        shpw = px1

        shp_parts = []
        if not is_gap1 and px1 > 0:
            shp_parts.append(f"m 0 0 l 0 {_format_num(px1)} l {_format_num(px1)} {_format_num(px1)} l {_format_num(px1)} 0 l 0 0 ")

        i = 1
        while 2 * shpw < target_size and i < 1000:
            pxi_val, is_gap = pattern[i % len(pattern)]
            shpw += pxi_val + sep_val
            if not is_gap and pxi_val > 0:
                p_a = -shpw + px1
                p_b = shpw
                p_c = -shpw + px1 + pxi_val
                p_d = shpw - pxi_val
                shp_parts.append(
                    f"m {_format_num(p_a)} {_format_num(p_a)} "
                    f"l {_format_num(p_a)} {_format_num(p_b)} "
                    f"l {_format_num(p_b)} {_format_num(p_b)} "
                    f"l {_format_num(p_b)} {_format_num(p_a)} "
                    f"l {_format_num(p_a)} {_format_num(p_a)} "
                    f"l {_format_num(p_c)} {_format_num(p_c)} "
                    f"l {_format_num(p_d)} {_format_num(p_c)} "
                    f"l {_format_num(p_d)} {_format_num(p_d)} "
                    f"l {_format_num(p_c)} {_format_num(p_d)} "
                    f"l {_format_num(p_c)} {_format_num(p_c)} "
                )
            i += 1

        full_pieces = _reorder_multi_pieces(shp_parts, order=order, context=context)
        can_cx, can_cy = px1 / 2.0, px1 / 2.0
        _lru_cache_put(_MULTI_PIECES_FULL_CACHE, _MULTI_PIECES_FULL_MAX_CACHE, squares_key, (full_pieces, can_cx, can_cy))

    tot = len(full_pieces)
    vis_count = max(1, int(round(tot * t_clamped))) if t_clamped > 0.001 else 0
    shp_parts = full_pieces[:vis_count]

    return _finish_multi_pieces(shp_parts, anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(can_cx, can_cy), t=t_clamped)


def _gen_multi2_diagonal_stripes(width=70.0, height=50.0, px_pattern="6", separation=0.0, t=1.0, anchor="center", context=None, tags="", return_list=False, order="79"):
    """multi2: 45° diagonal stripes inside rectangle with spacing or overlap and appearance ordering."""
    w_val = max(1.0, float(width) if width is not None else 70.0)
    h_val = max(1.0, float(height) if height is not None else 50.0)
    sep_val = float(separation) if separation is not None else 0.0
    t_clamped = max(0.0, min(1.0, float(t)))

    if t_clamped < 0.0001:
        return _finish_multi_pieces([], anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(w_val / 2.0, h_val / 2.0), t=t_clamped)

    stripes_key = ("multi2_stripes", round(w_val, 2), round(h_val, 2), str(px_pattern), round(sep_val, 2), str(order))
    cached = _MULTI_PIECES_FULL_CACHE.get(stripes_key)
    if cached is not None:
        _MULTI_PIECES_FULL_CACHE.move_to_end(stripes_key)
        discrete_stripes = cached
    else:
        from domain.clipper_engine import ClipperEngine

        pattern = _parse_multi_pattern(px_pattern, 6.0)
        total_diag = w_val + h_val
        period = sum([p[0] + sep_val for p in pattern])
        if period <= 0.001:
            period = 10.0
        c_mid = total_diag / 2.0
        first_px = pattern[0][0]

        num_periods = int((c_mid - first_px / 2.0) / period) + 3
        c_start_base = (c_mid - first_px / 2.0) - num_periods * period

        c = c_start_base
        i = 0
        bands = []
        extra_h = h_val + 50.0

        while c < total_diag + period and i < 4000:
            pxi, is_gap = pattern[i % len(pattern)]
            if pxi <= 0 or is_gap:
                c += pxi + sep_val
                i += 1
                continue
            c_band_start = c
            c_band_end = c + pxi
            p1 = (c_band_start, 0.0)
            p2 = (c_band_end, 0.0)
            p3 = (c_band_end - extra_h, extra_h)
            p4 = (c_band_start - extra_h, extra_h)
            band_ass = (
                f"m {_format_num(p1[0])} {_format_num(p1[1])} "
                f"l {_format_num(p2[0])} {_format_num(p2[1])} "
                f"l {_format_num(p3[0])} {_format_num(p3[1])} "
                f"l {_format_num(p4[0])} {_format_num(p4[1])} "
            )
            bands.append(band_ass)
            c += pxi + sep_val
            i += 1

        if not bands:
            discrete_stripes = []
        else:
            clip_box = f"m 0 0 l {_format_num(w_val)} 0 l {_format_num(w_val)} {_format_num(h_val)} l 0 {_format_num(h_val)} "
            discrete_stripes = [ClipperEngine.boolean_intersection(b, clip_box) for b in bands]
            discrete_stripes = [s for s in discrete_stripes if s and s.strip()]
            discrete_stripes = _reorder_multi_pieces(discrete_stripes, order=order, context=context)

        _lru_cache_put(_MULTI_PIECES_FULL_CACHE, _MULTI_PIECES_FULL_MAX_CACHE, stripes_key, discrete_stripes)

    if not discrete_stripes:
        return _finish_multi_pieces([], anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(w_val / 2.0, h_val / 2.0), t=t_clamped)

    tot = len(discrete_stripes)
    vis_count = max(1, int(round(tot * t_clamped))) if t_clamped > 0.001 else 0
    shp_parts = discrete_stripes[:vis_count]

    return _finish_multi_pieces(shp_parts, anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(w_val / 2.0, h_val / 2.0), t=t_clamped)


def _gen_multi3_concentric_rings(base_shape=None, size=100.0, bord_pattern="4", separation=0.0, t=1.0, anchor="center", context=None, tags="", return_list=False, order="normal"):
    """multi3: Concentric rings with smooth Bezier preset scaling for geometric presets, and Clipper-offset contour rings for text and complex drawings."""
    is_preset_shape = False
    if not base_shape or not str(base_shape).strip():
        base_shape = RAW_PRESET_SHAPES["circle"]
        is_preset_shape = True
    else:
        resolved = resolve_shape_value(base_shape, context)
        if not resolved or not str(resolved).strip():
            base_shape = RAW_PRESET_SHAPES["circle"]
            is_preset_shape = True
        else:
            _, base_shape = split_shape_and_tags(resolved)
            if base_shape in RAW_PRESET_SHAPES.values():
                is_preset_shape = True

    size_val = float(size) if size is not None else 100.0
    sep_val = max(0.0, float(separation)) if separation is not None else 0.0
    t_clamped = max(0.0, min(1.0, float(t)))
    if t_clamped < 0.0001:
        return _finish_multi_pieces([], anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(0.0, 0.0), t=t_clamped)

    target_size = max(1.0, size_val)

    pattern = _parse_multi_pattern(bord_pattern, 4.0)
    bi_val, is_gap1 = pattern[0]
    bi_val = max(0.1, bi_val)

    bounds = _get_drawing_bbox(base_shape)
    w = max(0.001, bounds[1] - bounds[0]) if bounds else 100.0
    h = max(0.001, bounds[3] - bounds[2]) if bounds else 100.0
    max_dim = max(w, h)
    cx = (bounds[0] + bounds[1]) / 2.0 if bounds else 0.0
    cy = (bounds[2] + bounds[3]) / 2.0 if bounds else 0.0

    manip_mode = anchor if ("rel" in str(anchor).lower() or "pieza" in str(anchor).lower()) else "center"

    if is_preset_shape:
        preset_key = ("preset_rings", base_shape, round(target_size, 2), str(bord_pattern), round(sep_val, 2), str(order), str(manip_mode))
        cached = _MULTI_CONCENTRIC_RINGS_CACHE.get(preset_key)
        if cached is not None:
            _MULTI_CONCENTRIC_RINGS_CACHE.move_to_end(preset_key)
            full_pieces = cached
        else:
            def _scale_to(shp_code, dim):
                sc = dim / max_dim
                return shape_manipulator(context, drawing=shp_code, scale_x=sc, scale_y=sc, mode=manip_mode)

            smax = bi_val
            shp_parts = []
            if not is_gap1 and bi_val > 0:
                shp_parts.append(_scale_to(base_shape, bi_val))

            i = 1
            while smax <= target_size and i < 1000:
                bi, is_gap = pattern[i % len(pattern)]
                smax += 2 * bi + sep_val
                if not is_gap and bi > 0:
                    shp1 = _scale_to(base_shape, smax)
                    inner_dim = max(0.1, smax - 2 * bi)
                    shp2 = _scale_to(base_shape, inner_dim)
                    scon = shp1.strip() + " " + _invert_shape_contour(shp2).strip() + " "
                    shp_parts.append(scon)
                i += 1

            full_pieces = _reorder_multi_pieces(shp_parts, order=order, context=context)
            _lru_cache_put(_MULTI_CONCENTRIC_RINGS_CACHE, _MULTI_CONCENTRIC_RINGS_MAX_CACHE, preset_key, full_pieces)

        tot = len(full_pieces)
        vis_count = max(1, int(round(tot * t_clamped))) if t_clamped > 0.001 else 0
        shp_parts = full_pieces[:vis_count]

        return _finish_multi_pieces(shp_parts, anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(0.0, 0.0), t=t_clamped)

    rings_key = ("clipper_rings", base_shape, round(target_size, 2), str(bord_pattern), round(sep_val, 2), str(order))
    cached = _MULTI_CONCENTRIC_RINGS_CACHE.get(rings_key)
    if cached is not None:
        _MULTI_CONCENTRIC_RINGS_CACHE.move_to_end(rings_key)
        full_pieces = cached
    else:
        from domain.clipper_engine import ClipperEngine

        shp_parts = []
        if not is_gap1 and bi_val > 0:
            shp_parts.append(base_shape)

        max_expansion = target_size / 2.0
        cumulative_dist = 0.0
        i = 1
        offset_cache = {0.0: base_shape}
        while cumulative_dist < max_expansion and i < 50:
            bi, is_gap = pattern[i % len(pattern)]
            if not is_gap and bi > 0:
                inner_dist = cumulative_dist + sep_val
                outer_dist = inner_dist + bi
                if outer_dist > max_expansion and i > 1:
                    outer_dist = max_expansion
                if outer_dist > inner_dist:
                    if inner_dist not in offset_cache:
                        offset_cache[inner_dist] = ClipperEngine.offset_shape(base_shape, inner_dist) if inner_dist > 0.01 else base_shape
                    inner_shp = offset_cache[inner_dist]

                    if outer_dist not in offset_cache:
                        offset_cache[outer_dist] = ClipperEngine.offset_shape(base_shape, outer_dist)
                    outer_shp = offset_cache[outer_dist]

                    diff_shp = ClipperEngine.boolean_difference(outer_shp, inner_shp)
                    if diff_shp and diff_shp.strip():
                        shp_parts.append(diff_shp)
                cumulative_dist = outer_dist
            else:
                cumulative_dist += bi + sep_val
            i += 1

        if not shp_parts:
            shp_parts = [base_shape]

        full_pieces = _reorder_multi_pieces(shp_parts, order=order, context=context)
        _lru_cache_put(_MULTI_CONCENTRIC_RINGS_CACHE, _MULTI_CONCENTRIC_RINGS_MAX_CACHE, rings_key, full_pieces)

    tot = len(full_pieces)
    vis_count = max(1, int(round(tot * t_clamped))) if t_clamped > 0.001 else 0
    shp_parts = full_pieces[:vis_count]

    return _finish_multi_pieces(shp_parts, anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(cx, cy), t=t_clamped)


def _polygon_centroid_2d(pts):
    n = len(pts)
    if n < 3:
        return sum(p[0] for p in pts) / float(n), sum(p[1] for p in pts) / float(n)
    area = 0.0
    cx = 0.0
    cy = 0.0
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        cross = x0 * y1 - x1 * y0
        area += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    area *= 0.5
    if abs(area) < 1e-7:
        return sum(p[0] for p in pts) / float(n), sum(p[1] for p in pts) / float(n)
    cx /= (6.0 * area)
    cy /= (6.0 * area)
    return cx, cy


def _gen_multi4_polygonal_mosaic(size=64.0, sides=6, rings=1, n_layers=25, separation=0.0, t=1.0, anchor="center", context=None, tags="", return_list=False, order="Normal"):
    """multi4: Regular polygon segmented into sectors and rings with centroidal offset/shrink spacing for each piece and appearance ordering."""
    s_val = float(size) if size is not None else 64.0
    loop1 = max(3, int(sides)) if sides is not None else 6
    loop2 = max(1, int(rings)) if rings is not None else 1
    n_val = max(1, int(n_layers)) if n_layers is not None else 25
    sep_val = float(separation) if separation is not None else 0.0
    t_clamped = max(0.0, min(1.0, float(t)))

    if t_clamped < 0.0001:
        return _finish_multi_pieces([], anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(0.0, 0.0), t=t_clamped)

    sizer = 2 * math.ceil(s_val / 2.0)
    px = max(1.0, round(0.5 * sizer / loop2))

    def _shrink_piece(pts, sep):
        if abs(sep) <= 0.001:
            return pts
        cx, cy = _polygon_centroid_2d(pts)
        n = len(pts)
        avg_r = sum(math.hypot(p[0] - cx, p[1] - cy) for p in pts) / float(n)
        if avg_r <= 0.001:
            return pts
        scale = max(0.0, 1.0 - (sep / (2.0 * max(0.1, avg_r))))
        return [(cx + scale * (p[0] - cx), cy + scale * (p[1] - cy)) for p in pts]

    ring_specs = []
    pn = sizer / 2.0
    i = 0
    while pn > 0 and i < min(loop2, n_val):
        p_curr = pn if px >= pn else px
        ring_specs.append((pn * 2.0, p_curr))
        pn -= px
        i += 1

    ring_specs.reverse()

    total_sectors = len(ring_specs) * loop1
    visible_sectors = max(1, int(round(total_sectors * t_clamped))) if t_clamped > 0.001 else 0

    order_str = str(order or "Normal").strip().lower()
    is_custom_order = order_str not in ("normal", "raw", "none", "0", "")

    if is_custom_order:
        grid_key = ("multi4_custom", round(s_val, 2), loop1, loop2, n_val, round(sep_val, 2), order_str)
        full_tiles = _GLOBAL_MULTI_GRID_CACHE.get(grid_key)
        if full_tiles is not None:
            _GLOBAL_MULTI_GRID_CACHE.move_to_end(grid_key)
        else:
            all_entries = []
            for r_idx, (sz40, px40) in enumerate(ring_specs):
                s40 = 2 * math.ceil(sz40 / 2.0)
                p40 = s40 / 2.0 if px40 >= s40 / 2.0 else px40
                angle = 360.0 / loop1
                r_inner = s40 / 2.0 - p40
                r_outer = s40 / 2.0

                for k in range(1, loop1 + 1):
                    a_cur = angle * k
                    a_prev = angle * (k - 1)

                    if r_inner < 0.001:
                        pts = [
                            (0.0, 0.0),
                            (r_outer * math.cos(math.radians(a_cur)), r_outer * math.sin(math.radians(a_cur))),
                            (r_outer * math.cos(math.radians(a_prev)), r_outer * math.sin(math.radians(a_prev))),
                        ]
                    else:
                        pts = [
                            (r_inner * math.cos(math.radians(a_cur)), r_inner * math.sin(math.radians(a_cur))),
                            (r_outer * math.cos(math.radians(a_cur)), r_outer * math.sin(math.radians(a_cur))),
                            (r_outer * math.cos(math.radians(a_prev)), r_outer * math.sin(math.radians(a_prev))),
                            (r_inner * math.cos(math.radians(a_prev)), r_inner * math.sin(math.radians(a_prev))),
                        ]

                    shrunk_pts = _shrink_piece(pts, sep_val)
                    cmd_parts = [f"m {_format_num(shrunk_pts[0][0])} {_format_num(shrunk_pts[0][1])}"]
                    for p in shrunk_pts[1:]:
                        cmd_parts.append(f"l {_format_num(p[0])} {_format_num(p[1])}")
                    piece_str = " ".join(cmd_parts) + " "
                    if loop1 % 2 == 1:
                        rot_ang = ((-1.0) ** ((loop1 - 1) / 2.0)) * 90.0 / loop1
                        piece_str = shape_manipulator(context, drawing=piece_str, rot=rot_ang, mode="origin")
                    
                    c_x, c_y = _polygon_centroid_2d(shrunk_pts)
                    min_px = min(p[0] for p in shrunk_pts)
                    max_px = max(p[0] for p in shrunk_pts)
                    min_py = min(p[1] for p in shrunk_pts)
                    max_py = max(p[1] for p in shrunk_pts)
                    all_entries.append({
                        'figure': piece_str,
                        'min_x': min_px, 'min_y': min_py,
                        'max_x': max_px, 'max_y': max_py,
                        'cx': c_x, 'cy': c_y,
                        'w': max_px - min_px, 'h': max_py - min_py,
                        'row': r_idx, 'col': k
                    })

            from domain.clipper_engine import ClipperEngine
            sorted_entries = ClipperEngine.sort_islands_by_order(all_entries, order=order)
            full_tiles = [e['figure'] for e in sorted_entries]
            _lru_cache_put(_GLOBAL_MULTI_GRID_CACHE, _GLOBAL_MULTI_GRID_MAX_CACHE, grid_key, full_tiles)

        individual_tiles = full_tiles[:visible_sectors]
        parts_to_finish = individual_tiles
    else:
        grid_key = ("multi4_normal", round(s_val, 2), loop1, loop2, n_val, round(sep_val, 2))
        full_ring_data = _GLOBAL_MULTI_GRID_CACHE.get(grid_key)
        if full_ring_data is not None:
            _GLOBAL_MULTI_GRID_CACHE.move_to_end(grid_key)
        else:
            full_rings = []
            for sz40, px40 in ring_specs:
                s40 = 2 * math.ceil(sz40 / 2.0)
                p40 = s40 / 2.0 if px40 >= s40 / 2.0 else px40
                angle = 360.0 / loop1
                r_inner = s40 / 2.0 - p40
                r_outer = s40 / 2.0

                r_pieces = []
                for k in range(1, loop1 + 1):
                    a_cur = angle * k
                    a_prev = angle * (k - 1)

                    if r_inner < 0.001:
                        pts = [
                            (0.0, 0.0),
                            (r_outer * math.cos(math.radians(a_cur)), r_outer * math.sin(math.radians(a_cur))),
                            (r_outer * math.cos(math.radians(a_prev)), r_outer * math.sin(math.radians(a_prev))),
                        ]
                    else:
                        pts = [
                            (r_inner * math.cos(math.radians(a_cur)), r_inner * math.sin(math.radians(a_cur))),
                            (r_outer * math.cos(math.radians(a_cur)), r_outer * math.sin(math.radians(a_cur))),
                            (r_outer * math.cos(math.radians(a_prev)), r_outer * math.sin(math.radians(a_prev))),
                            (r_inner * math.cos(math.radians(a_prev)), r_inner * math.sin(math.radians(a_prev))),
                        ]

                    shrunk_pts = _shrink_piece(pts, sep_val)
                    cmd_parts = [f"m {_format_num(shrunk_pts[0][0])} {_format_num(shrunk_pts[0][1])}"]
                    for p in shrunk_pts[1:]:
                        cmd_parts.append(f"l {_format_num(p[0])} {_format_num(p[1])}")
                    piece_str = " ".join(cmd_parts) + " "
                    if loop1 % 2 == 1:
                        rot_ang = ((-1.0) ** ((loop1 - 1) / 2.0)) * 90.0 / loop1
                        piece_str = shape_manipulator(context, drawing=piece_str, rot=rot_ang, mode="origin")
                    r_pieces.append(piece_str)
                full_rings.append(r_pieces)
            _lru_cache_put(_GLOBAL_MULTI_GRID_CACHE, _GLOBAL_MULTI_GRID_MAX_CACHE, grid_key, full_rings)
            full_ring_data = full_rings

        ring_drawings = []
        individual_tiles = []
        sectors_remaining = visible_sectors

        for r_pieces in full_ring_data:
            if sectors_remaining <= 0:
                break
            n_steps = min(len(r_pieces), sectors_remaining)
            taken_pieces = r_pieces[:n_steps]
            ring_drawings.append("".join(taken_pieces))
            individual_tiles.extend(taken_pieces)
            sectors_remaining -= n_steps

        parts_to_finish = ring_drawings if (tags and str(tags).strip()) else individual_tiles

    if return_list:
        return _finish_multi_pieces(individual_tiles, anchor=anchor, tags=tags, context=context, return_list=True, canonical_center=(0.0, 0.0), t=t_clamped)
    else:
        return _finish_multi_pieces(parts_to_finish, anchor=anchor, tags=tags, context=context, return_list=False, canonical_center=(0.0, 0.0), t=t_clamped)


def _gen_multi5_multi_shape_mosaic(shapes=None, width=60.0, height=50.0, dx=0.0, dy=0.0, t=1.0, anchor="center", context=None, tags="", return_list=False, order="Normal"):
    """multi5: Periodic cyclic permutation mosaic (Latin square) of shapes with X/Y spacing and appearance ordering."""
    t_clamped = max(0.0, min(1.0, float(t))) if t is not None else 1.0
    w_target = max(1.0, float(width)) if width is not None else 60.0
    h_target = max(1.0, float(height)) if height is not None else 50.0

    if t_clamped < 0.0001:
        return _finish_multi_pieces([], anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(w_target / 2.0, h_target / 2.0), t=t_clamped)

    if not shapes:
        shapes = [RAW_PRESET_SHAPES.get("rectangle", "m 0 0 l 0 8 8 8 8 0")]
    elif isinstance(shapes, (list, tuple)):
        shapes = [split_shape_and_tags(resolve_shape_value(s, context))[1] for s in shapes if s]
    else:
        s_str = str(shapes).strip()
        if "," in s_str:
            raw_items = [s.strip() for s in s_str.split(",") if s.strip()]
            shapes = [split_shape_and_tags(resolve_shape_value(item, context))[1] for item in raw_items if item]
        else:
            resolved = resolve_shape_value(s_str, context)
            _, clean_res = split_shape_and_tags(resolved)
            cnts = _split_shape_contours(clean_res)
            shapes = cnts if (cnts and len(cnts) > 1) else [clean_res]

    shapes = [split_shape_and_tags(s)[1] for s in shapes if s and split_shape_and_tags(s)[1].strip()]

    if not shapes:
        shapes = [RAW_PRESET_SHAPES.get("rectangle", "m 0 0 l 0 8 8 8 8 0")]

    n = len(shapes)
    bboxes = [_get_drawing_bbox(s) for s in shapes]
    widths = [max(1.0, b[1] - b[0]) for b in bboxes]
    heights = [max(1.0, b[3] - b[2]) for b in bboxes]
    wmax = max(widths)
    hmax = max(heights)

    dx_val = float(dx) if dx is not None else 0.0
    dy_val = float(dy) if dy is not None else 0.0
    order_str = str(order or "Normal").strip()
    anchor_str = str(anchor or "center").strip()

    grid_key = ("multi5", tuple(shapes), round(w_target, 2), round(h_target, 2), round(dx_val, 2), round(dy_val, 2), order_str, anchor_str)
    sorted_shapes = _GLOBAL_MULTI_GRID_CACHE.get(grid_key)
    if sorted_shapes is not None:
        _GLOBAL_MULTI_GRID_CACHE.move_to_end(grid_key)
    else:
        n = len(shapes)
        bboxes = [_get_drawing_bbox(s) for s in shapes]
        widths = [max(1.0, b[1] - b[0]) for b in bboxes]
        heights = [max(1.0, b[3] - b[2]) for b in bboxes]
        wmax = max(widths)
        hmax = max(heights)

        cell_w = max(0.1, wmax + dx_val)
        cell_h = max(0.1, hmax + dy_val)

        cols = max(1, math.ceil(w_target / cell_w))
        rows = max(1, math.ceil(h_target / cell_h))

        manip_mode = anchor if ("rel" in str(anchor).lower() or "pieza" in str(anchor).lower()) else "center"
        placed_entries = []
        for r in range(rows):
            for c in range(cols):
                shp_idx = (r + c) % n
                base_s = shapes[shp_idx]
                off_x = c * cell_w
                off_y = r * cell_h
                placed = shape_manipulator(context, drawing=base_s, offset_x=off_x, offset_y=off_y, mode=manip_mode)
                cx_piece = off_x + cell_w / 2.0
                cy_piece = off_y + cell_h / 2.0
                placed_entries.append({
                    'figure': placed,
                    'min_x': off_x,
                    'min_y': off_y,
                    'max_x': off_x + cell_w,
                    'max_y': off_y + cell_h,
                    'cx': cx_piece,
                    'cy': cy_piece,
                    'w': cell_w,
                    'h': cell_h,
                    'row': r,
                    'col': c
                })

        from domain.clipper_engine import ClipperEngine
        sorted_entries = ClipperEngine.sort_islands_by_order(placed_entries, order=order_str)
        sorted_shapes = [e['figure'] for e in sorted_entries]
        _lru_cache_put(_GLOBAL_MULTI_GRID_CACHE, _GLOBAL_MULTI_GRID_MAX_CACHE, grid_key, sorted_shapes)

    total_shapes = len(sorted_shapes)
    visible_shapes = max(1, int(round(total_shapes * t_clamped))) if t_clamped > 0.001 else 0
    placed_shapes = sorted_shapes[:visible_shapes]

    return _finish_multi_pieces(placed_shapes, anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(w_target / 2.0, h_target / 2.0), t=t_clamped)


def _gen_multi6_segmented_border(base_shape=None, width=104.0, height=104.0, bord=4.0, space=0.0, length=20.0, separation=None, t=1.0, anchor="center", context=None, tags="", return_list=False, order="normal"):
    """multi6: Closed analytical rectangular segmented border or tracer along perimeter of any base shape with appearance ordering."""
    xsize = max(1.0, float(width) if width is not None else 104.0)
    ysize = max(1.0, float(height) if height is not None else 104.0)
    bord_val = max(0.1, float(bord) if bord is not None else 4.0)
    space_val = float(separation if separation is not None else (space if space is not None else 0.0))
    len_val = max(0.1, float(length)) if length is not None else 20.0
    t_clamped = max(0.0, min(1.0, float(t)))

    if t_clamped < 0.0001:
        return _finish_multi_pieces([], anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(xsize / 2.0, ysize / 2.0), t=t_clamped)

    resolved_base = resolve_shape_value(base_shape, context) if base_shape and str(base_shape).strip() else None
    if resolved_base:
        _, resolved_base = split_shape_and_tags(resolved_base)

    if not resolved_base or not resolved_base.strip():
        rect_key = ("rect_border", round(xsize, 2), round(ysize, 2), round(bord_val, 2), round(space_val, 2), round(len_val, 2), str(order))
        cached = _MULTI_SEGMENTED_BORDER_CACHE.get(rect_key)
        if cached is not None:
            _MULTI_SEGMENTED_BORDER_CACHE.move_to_end(rect_key)
            shp_parts, can_cx, can_cy = cached
        else:
            xloop = max(1, math.ceil((xsize - bord_val) / max(0.1, len_val + space_val)))
            yloop = max(1, math.ceil((ysize - bord_val) / max(0.1, len_val + space_val)))

            eff_xsize = xloop * (len_val + space_val) + bord_val - space_val
            eff_ysize = yloop * (len_val + space_val) + bord_val - space_val

            blocks = []
            for k in range(xloop):
                bx = k * (len_val + space_val)
                by = 0.0
                blocks.append((bx, by, len_val, bord_val))

            for k in range(yloop):
                bx = eff_xsize - bord_val
                by = k * (len_val + space_val)
                blocks.append((bx, by, bord_val, len_val))

            for k in range(xloop):
                bx = eff_xsize - (k + 1) * (len_val + space_val) + space_val
                by = eff_ysize - bord_val
                blocks.append((bx, by, len_val, bord_val))

            for k in range(yloop):
                bx = 0.0
                by = eff_ysize - (k + 1) * (len_val + space_val) + space_val
                blocks.append((bx, by, bord_val, len_val))

            shp_parts = []
            for bx, by, bw, bh in blocks:
                shp_parts.append(
                    f"m {_format_num(bx)} {_format_num(by)} "
                    f"l {_format_num(bx + bw)} {_format_num(by)} "
                    f"l {_format_num(bx + bw)} {_format_num(by + bh)} "
                    f"l {_format_num(bx)} {_format_num(by + bh)} "
                    f"l {_format_num(bx)} {_format_num(by)} "
                )

            shp_parts = _reorder_multi_pieces(shp_parts, order=order, context=context)
            can_cx, can_cy = eff_xsize / 2.0, eff_ysize / 2.0
            _lru_cache_put(_MULTI_SEGMENTED_BORDER_CACHE, _MULTI_SEGMENTED_BORDER_MAX_CACHE, rect_key, (shp_parts, can_cx, can_cy))

        tot = len(shp_parts)
        vis_count = max(1, int(round(tot * t_clamped))) if t_clamped > 0.001 else 0
        shp_parts = shp_parts[:vis_count]

        return _finish_multi_pieces(shp_parts, anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(can_cx, can_cy), t=t_clamped)

    border_key = ("contour_border", resolved_base, round(bord_val, 2), round(space_val, 2), round(len_val, 2), str(order))
    cached = _MULTI_SEGMENTED_BORDER_CACHE.get(border_key)
    if cached is not None:
        _MULTI_SEGMENTED_BORDER_CACHE.move_to_end(border_key)
        all_dash_shapes, cx_base, cy_base = cached
    else:
        from domain.clipper_engine import ClipperEngine
        import pyclipper

        bb = _get_drawing_bbox(resolved_base)
        cx_base = (bb[0] + bb[1]) / 2.0 if bb else (xsize / 2.0)
        cy_base = (bb[2] + bb[3]) / 2.0 if bb else (ysize / 2.0)

        contours = ClipperEngine.parse_assdraw(resolved_base, bezier_steps=20, min_points=2)
        if not contours:
            return [] if return_list else ""

        scale = 1000.0
        all_dash_shapes = []

        for contour in contours:
            pts = [list(map(float, p)) for p in contour]
            if len(pts) < 2:
                continue
            is_closed = math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-4
            if not is_closed:
                pts.append(list(pts[0]))

            cum_dist = [0.0]
            total_len = 0.0
            for i in range(len(pts) - 1):
                d = math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
                total_len += d
                cum_dist.append(total_len)

            if total_len < 0.001:
                continue

            def _get_pt_at_dist(target_d):
                target_d = max(0.0, min(total_len, target_d))
                for i in range(len(cum_dist) - 1):
                    if cum_dist[i] <= target_d <= cum_dist[i + 1]:
                        seg_len = cum_dist[i + 1] - cum_dist[i]
                        if seg_len < 1e-6:
                            return list(pts[i])
                        ratio = (target_d - cum_dist[i]) / seg_len
                        return [
                            pts[i][0] + ratio * (pts[i + 1][0] - pts[i][0]),
                            pts[i][1] + ratio * (pts[i + 1][1] - pts[i][1])
                        ]
                return list(pts[-1])

            period = len_val + space_val
            if period <= 0.001:
                period = 10.0

            num_dashes = max(1, math.ceil(total_len / period))

            for k in range(num_dashes):
                s_start = k * period
                s_end = min(total_len, s_start + len_val)
                if s_start >= total_len:
                    break

                dash_pts = [_get_pt_at_dist(s_start)]
                for i in range(len(cum_dist)):
                    if s_start < cum_dist[i] < s_end:
                        dash_pts.append(list(pts[i]))
                dash_pts.append(_get_pt_at_dist(s_end))

                cleaned = [dash_pts[0]]
                for p in dash_pts[1:]:
                    if math.hypot(p[0] - cleaned[-1][0], p[1] - cleaned[-1][1]) > 0.01:
                        cleaned.append(p)

                if len(cleaned) < 2:
                    continue

                pco = pyclipper.PyclipperOffset(miter_limit=2.0, arc_tolerance=0.25 * scale)
                c_path = [[int(round(p[0] * scale)), int(round(p[1] * scale))] for p in cleaned]
                pco.AddPath(c_path, pyclipper.JT_SQUARE, pyclipper.ET_OPENBUTT)
                sol = pco.Execute((bord_val / 2.0) * scale)
                if sol:
                    dash_ass = ClipperEngine.contours_to_assdraw([[[pt[0] / scale, pt[1] / scale] for pt in poly] for poly in sol])
                    all_dash_shapes.append(dash_ass)

        all_dash_shapes = _reorder_multi_pieces(all_dash_shapes, order=order, context=context)
        _lru_cache_put(_MULTI_SEGMENTED_BORDER_CACHE, _MULTI_SEGMENTED_BORDER_MAX_CACHE, border_key, (all_dash_shapes, cx_base, cy_base))

    tot = len(all_dash_shapes)
    vis_count = max(1, int(round(tot * t_clamped))) if t_clamped > 0.001 else 0
    shp_parts = all_dash_shapes[:vis_count]

    return _finish_multi_pieces(shp_parts, anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(cx_base, cy_base), t=t_clamped)


def _gen_multi7_radial_rosette(parts=12, r_out=50.0, r_in=0.0, separation=0.0, t=1.0, anchor="center", context=None, tags="", return_list=False, order="cw"):
    """multi7: Radial sectors (pie slices) with smooth cubic ASS Bézier curves, radial separation, and appearance ordering."""
    part = max(2, int(round(abs(float(parts))))) if parts is not None else 12
    r_outer = float(r_out) if r_out is not None else 50.0
    r_inner = float(r_in) if r_in is not None else 0.0
    sep_val = float(separation) if separation is not None else 0.0
    t_clamped = max(0.0, min(1.0, float(t)))

    if t_clamped < 0.0001:
        return _finish_multi_pieces([], anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(0.0, 0.0), t=t_clamped)

    rosette_key = ("multi7_rosette", part, round(r_outer, 2), round(r_inner, 2), round(sep_val, 2), str(order))
    cached = _MULTI_PIECES_FULL_CACHE.get(rosette_key)
    if cached is not None:
        _MULTI_PIECES_FULL_CACHE.move_to_end(rosette_key)
        full_pieces = cached
    else:
        angle = 360.0 / part
        ang_b = angle * 0.295927
        cos_ang_b = math.cos(math.radians(ang_b))
        ratio = 1.0 / cos_ang_b if abs(cos_ang_b) > 1e-6 else 1.0

        shp_list = []
        if r_inner <= 0.001:
            for i in range(1, part + 1):
                a_start = angle * (i - 1)
                a_end = angle * i
                a_mid = (a_start + a_end) / 2.0

                off_x = sep_val * math.cos(math.radians(a_mid)) if abs(sep_val) > 0.001 else 0.0
                off_y = sep_val * math.sin(math.radians(a_mid)) if abs(sep_val) > 0.001 else 0.0

                x0 = r_outer * math.cos(math.radians(a_start)) + off_x
                y0 = r_outer * math.sin(math.radians(a_start)) + off_y
                x1 = (r_outer * ratio) * math.cos(math.radians(a_start + ang_b)) + off_x
                y1 = (r_outer * ratio) * math.sin(math.radians(a_start + ang_b)) + off_y
                x2 = (r_outer * ratio) * math.cos(math.radians(a_end - ang_b)) + off_x
                y2 = (r_outer * ratio) * math.sin(math.radians(a_end - ang_b)) + off_y
                x3 = r_outer * math.cos(math.radians(a_end)) + off_x
                y3 = r_outer * math.sin(math.radians(a_end)) + off_y

                shp_list.append(
                    f"m {_format_num(off_x)} {_format_num(off_y)} "
                    f"l {_format_num(x0)} {_format_num(y0)} "
                    f"b {_format_num(x1)} {_format_num(y1)} {_format_num(x2)} {_format_num(y2)} {_format_num(x3)} {_format_num(y3)} "
                    f"l {_format_num(off_x)} {_format_num(off_y)} "
                )
        else:
            for i in range(1, part + 1):
                a_start = angle * (i - 1)
                a_end = angle * i
                a_mid = (a_start + a_end) / 2.0

                off_x = sep_val * math.cos(math.radians(a_mid)) if abs(sep_val) > 0.001 else 0.0
                off_y = sep_val * math.sin(math.radians(a_mid)) if abs(sep_val) > 0.001 else 0.0

                x0 = r_outer * math.cos(math.radians(a_start)) + off_x
                y0 = r_outer * math.sin(math.radians(a_start)) + off_y
                x1 = (r_outer * ratio) * math.cos(math.radians(a_start + ang_b)) + off_x
                y1 = (r_outer * ratio) * math.sin(math.radians(a_start + ang_b)) + off_y
                x2 = (r_outer * ratio) * math.cos(math.radians(a_end - ang_b)) + off_x
                y2 = (r_outer * ratio) * math.sin(math.radians(a_end - ang_b)) + off_y
                x3 = r_outer * math.cos(math.radians(a_end)) + off_x
                y3 = r_outer * math.sin(math.radians(a_end)) + off_y

                x4 = r_inner * math.cos(math.radians(a_end)) + off_x
                y4 = r_inner * math.sin(math.radians(a_end)) + off_y
                x5 = (r_inner * ratio) * math.cos(math.radians(a_end - ang_b)) + off_x
                y5 = (r_inner * ratio) * math.sin(math.radians(a_end - ang_b)) + off_y
                x6 = (r_inner * ratio) * math.cos(math.radians(a_start + ang_b)) + off_x
                y6 = (r_inner * ratio) * math.sin(math.radians(a_start + ang_b)) + off_y
                x7 = r_inner * math.cos(math.radians(a_start)) + off_x
                y7 = r_inner * math.sin(math.radians(a_start)) + off_y
                x8 = x0
                y8 = y0

                shp_list.append(
                    f"m {_format_num(x0)} {_format_num(y0)} "
                    f"b {_format_num(x1)} {_format_num(y1)} {_format_num(x2)} {_format_num(y2)} {_format_num(x3)} {_format_num(y3)} "
                    f"l {_format_num(x4)} {_format_num(y4)} "
                    f"b {_format_num(x5)} {_format_num(y5)} {_format_num(x6)} {_format_num(y6)} {_format_num(x7)} {_format_num(y7)} "
                    f"l {_format_num(x8)} {_format_num(y8)} "
                )

        full_pieces = _reorder_multi_pieces(shp_list, order=order, context=context)
        _lru_cache_put(_MULTI_PIECES_FULL_CACHE, _MULTI_PIECES_FULL_MAX_CACHE, rosette_key, full_pieces)

    tot = len(full_pieces)
    vis_count = max(1, int(round(tot * t_clamped))) if t_clamped > 0.001 else 0
    shp_parts = full_pieces[:vis_count]

    return _finish_multi_pieces(shp_parts, anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(0.0, 0.0), t=t_clamped)


def _resolve_direction_angle(angle_in, context=None, default=0.0):
    """Converts angle or cardinal/diagonal direction name to float degrees (0° = Arriba / Vertical Up, sentido horario)."""
    if angle_in is None or angle_in == "":
        return default
    if isinstance(angle_in, (int, float)):
        return float(angle_in)

    s = str(angle_in).strip().lower().replace(" ", "").replace("_", "-")
    cardinals = {
        "arriba": 0.0, "up": 0.0, "top": 0.0, "u": 0.0, "n": 0.0, "north": 0.0,
        "arriba-derecha": 45.0, "arribaderecha": 45.0, "top-right": 45.0, "topright": 45.0, "ne": 45.0, "northeast": 45.0,
        "derecha": 90.0, "right": 90.0, "d": 90.0, "r": 90.0, "e": 90.0, "east": 90.0,
        "abajo-derecha": 135.0, "abajoderecha": 135.0, "bottom-right": 135.0, "bottomright": 135.0, "se": 135.0, "southeast": 135.0, "diagonal": 135.0,
        "abajo": 180.0, "down": 180.0, "bottom": 180.0, "b": 180.0, "s": 180.0, "south": 180.0,
        "abajo-izquierda": 225.0, "abajoizquierda": 225.0, "bottom-left": 225.0, "bottomleft": 225.0, "sw": 225.0, "southwest": 225.0,
        "izquierda": 270.0, "left": 270.0, "izq": 270.0, "i": 270.0, "l": 270.0, "w": 270.0, "west": 270.0,
        "arriba-izquierda": 315.0, "arribaizquierda": 315.0, "top-left": 315.0, "topleft": 315.0, "nw": 315.0, "northwest": 315.0
    }
    if s in cardinals:
        return cardinals[s]

    from domain.node_engine import _eval_num_expr
    try:
        return float(_eval_num_expr(angle_in, context, default))
    except Exception:
        return default


def _gen_multi8_tunnel_cascade(base_shape=None, size1=100.0, size2=10.0, loop=8, separation=0.0, angle=0.0, t=1.0, anchor="center", context=None, tags="", return_list=False, order="normal"):
    """multi8: Concentric progressive scaling cascade of any shape with spacing, angular direction, and appearance ordering."""
    if not base_shape or not str(base_shape).strip():
        base_shape = RAW_PRESET_SHAPES["rectangle"]
    else:
        base_shape = resolve_shape_value(base_shape, context)
        if not base_shape:
            base_shape = RAW_PRESET_SHAPES["rectangle"]
        else:
            _, base_shape = split_shape_and_tags(base_shape)

    loop_val = max(2, int(round(abs(float(loop))))) if loop is not None else 8
    s1 = abs(float(size1)) if size1 is not None else 100.0
    s2 = abs(float(size2)) if size2 is not None else 10.0
    sep_val = float(separation) if separation is not None else 0.0
    ang_deg = _resolve_direction_angle(angle, context, default=0.0)

    maxsize = max(s1, s2)
    minsize = min(s1, s2)
    t_clamped = max(0.0, min(1.0, float(t)))
    if t_clamped < 0.0001:
        return _finish_multi_pieces([], anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(0.0, 0.0), t=t_clamped)

    manip_mode = anchor if ("rel" in str(anchor).lower() or "pieza" in str(anchor).lower()) else "center"

    tunnel_key = ("multi8_tunnel", base_shape, round(maxsize, 2), round(minsize, 2), loop_val, round(sep_val, 2), round(ang_deg, 2), str(order), str(manip_mode))
    cached = _MULTI_PIECES_FULL_CACHE.get(tunnel_key)
    if cached is not None:
        _MULTI_PIECES_FULL_CACHE.move_to_end(tunnel_key)
        full_pieces = cached
    else:
        rad = math.radians(ang_deg + 270.0)
        cos_ang = math.cos(rad)
        sin_ang = math.sin(rad)

        bounds = _get_drawing_bbox(base_shape)
        w = max(0.001, bounds[1] - bounds[0])
        h = max(0.001, bounds[3] - bounds[2])
        max_dim = max(w, h)

        def _scale_to(shp_code, dim):
            sc = dim / max_dim
            return shape_manipulator(context, drawing=shp_code, scale_x=sc, scale_y=sc, mode=manip_mode)

        shp_max = _scale_to(base_shape, maxsize)

        result = []
        for i in range(1, loop_val + 1):
            cur_size = maxsize - (maxsize - minsize) * (i - 1) / max(1, loop_val - 1)
            cur_scale = cur_size / max(0.001, maxsize)
            off_x = (i - 1) * sep_val * cos_ang
            off_y = (i - 1) * sep_val * sin_ang
            scaled = shape_manipulator(context, drawing=shp_max, scale_x=cur_scale, scale_y=cur_scale, offset_x=off_x, offset_y=off_y, mode=manip_mode)
            result.append(scaled)

        full_pieces = _reorder_multi_pieces(result, order=order, context=context)
        _lru_cache_put(_MULTI_PIECES_FULL_CACHE, _MULTI_PIECES_FULL_MAX_CACHE, tunnel_key, full_pieces)

    tot = len(full_pieces)
    vis_count = max(1, int(round(tot * t_clamped))) if t_clamped > 0.001 else 0
    shp_parts = full_pieces[:vis_count]

    return _finish_multi_pieces(shp_parts, anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(0.0, 0.0), t=t_clamped)


def _gen_multi_banner(width=200.0, height=50.0, tip_style="Arrow", fold_w=0.0, bord=0.0, t=1.0, anchor="center", context=None, tags="", return_list=False):
    """Parametric procedural banner with 23 named terminal styles (Flat, Arrow, Notch, Round, Concave, Chamfer, Slant, Brace, Fishtail, Crown, etc.)."""
    W = max(1.0, float(width) if width is not None else 200.0)
    H = max(1.0, float(height) if height is not None else 50.0)
    t_clamped = max(0.0, min(1.0, float(t)))
    if t_clamped < 0.0001:
        return _finish_multi_pieces([], anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(W / 2.0, H / 2.0), t=t_clamped)

    eff_w = max(1.0, W * t_clamped)
    bord_val = max(0.0, float(bord) if bord is not None else 0.0)
    fold_val = float(fold_w) if fold_w is not None and float(fold_w) > 0.0 else (H * 0.3)
    F = min(fold_val, eff_w * 0.45)
    M = H / 2.0

    st = str(tip_style or "Arrow").strip().lower().replace("_", "").replace("-", "").replace(" ", "")

    # Alias mapping to canonical style key
    if st in ["flat", "plano", "rect", "square", "[]"]:
        key = "flat"
    elif st in ["notch", "vcut", "swallowtail", "muesca", "cut", "><"]:
        key = "notch"
    elif st in ["round", "capsula", "capsule", "pill", "redondo", "()"]:
        key = "round"
    elif st in ["concave", "concavo", ")("]:
        key = "concave"
    elif st in ["chamfer", "bevel", "bisel", "cyber"]:
        key = "chamfer"
    elif st in ["slant", "inclinado", "//"]:
        key = "slant"
    elif st in ["backslant", "slantinv", "\\\\"]:
        key = "backslant"
    elif st in ["trapezoid", "trapecio"]:
        key = "trapezoid"
    elif st in ["brace", "pergamino", "llave", "scrollbrace", "{}"]:
        key = "brace"
    elif st in ["fishtail", "colapez", "doublenotch"]:
        key = "fishtail"
    elif st in ["crown", "corona", "trident"]:
        key = "crown"
    elif st in ["shield", "escudo", "blason"]:
        key = "shield"
    elif st in ["wave", "onda", "sinusoidal", "scurve", "~~"]:
        key = "wave"
    elif st in ["sawtooth", "sierra", "dientes", "serration", "##"]:
        key = "sawtooth"
    elif st in ["step", "escalon", "almenado", "crenelated", "brick", "=="]:
        key = "step"
    elif st in ["hexagon", "hexagonal", "gem"]:
        key = "hexagon"
    elif st in ["ticket", "boleto", "tab"]:
        key = "ticket"
    elif st in ["diamond", "diamante", "rombo"]:
        key = "diamond"
    elif st in ["pennant", "banderin", "[>"]:
        key = "pennant"
    elif st in ["bannercut", "corte", "[<"]:
        key = "bannercut"
    elif st in ["scroll", "rollo"]:
        key = "scroll"
    elif st in ["flame", "fuego", "llama"]:
        key = "flame"
    else:
        key = "arrow"

    # Vector generation by key
    tokens = []
    pts_left = []
    pts_right = []
    left_bez = None
    right_bez = None

    if key == "flat":
        pts_left = [(0.0, 0.0), (0.0, H)]
        pts_right = [(eff_w, H), (eff_w, 0.0)]
    elif key == "arrow":
        pts_left = [(F, 0.0), (0.0, M), (F, H)]
        pts_right = [(eff_w - F, H), (eff_w, M), (eff_w - F, 0.0)]
    elif key == "notch":
        pts_left = [(0.0, 0.0), (F, M), (0.0, H)]
        pts_right = [(eff_w, H), (eff_w - F, M), (eff_w, 0.0)]
    elif key == "chamfer":
        cf = min(F, H * 0.35)
        pts_left = [(cf, 0.0), (0.0, cf), (0.0, H - cf), (cf, H)]
        pts_right = [(eff_w - cf, H), (eff_w, H - cf), (eff_w, cf), (eff_w - cf, 0.0)]
    elif key == "slant":
        pts_left = [(F, 0.0), (0.0, H)]
        pts_right = [(eff_w - F, H), (eff_w, 0.0)]
    elif key == "backslant":
        pts_left = [(0.0, 0.0), (F, H)]
        pts_right = [(eff_w, H), (eff_w - F, 0.0)]
    elif key == "trapezoid":
        pts_left = [(F, 0.0), (0.0, H)]
        pts_right = [(eff_w, H), (eff_w - F, 0.0)]
    elif key == "brace":
        pts_left = [(F, 0.0), (0.55 * F, 0.15 * H), (0.55 * F, 0.35 * H), (0.0, M), (0.55 * F, 0.65 * H), (0.55 * F, 0.85 * H), (F, H)]
        pts_right = [(eff_w - F, H), (eff_w - 0.55 * F, 0.85 * H), (eff_w - 0.55 * F, 0.65 * H), (eff_w, M), (eff_w - 0.55 * F, 0.35 * H), (eff_w - 0.55 * F, 0.15 * H), (eff_w - F, 0.0)]
    elif key == "fishtail":
        pts_left = [(0.0, 0.0), (F, 0.25 * H), (0.0, M), (F, 0.75 * H), (0.0, H)]
        pts_right = [(eff_w, H), (eff_w - F, 0.75 * H), (eff_w, M), (eff_w - F, 0.25 * H), (eff_w, 0.0)]
    elif key == "crown":
        pts_left = [(F, 0.0), (0.0, 0.25 * H), (F, M), (0.0, 0.75 * H), (F, H)]
        pts_right = [(eff_w - F, H), (eff_w, 0.75 * H), (eff_w - F, M), (eff_w, 0.25 * H), (eff_w - F, 0.0)]
    elif key == "shield":
        pts_left = [(0.0, 0.0), (0.0, 0.5 * H), (F, H)]
        pts_right = [(eff_w - F, H), (eff_w, 0.5 * H), (eff_w, 0.0)]
    elif key == "step":
        pts_left = [(0.0, 0.0), (0.0, 0.3 * H), (F, 0.3 * H), (F, 0.7 * H), (0.0, 0.7 * H), (0.0, H)]
        pts_right = [(eff_w, H), (eff_w, 0.7 * H), (eff_w - F, 0.7 * H), (eff_w - F, 0.3 * H), (eff_w, 0.3 * H), (eff_w, 0.0)]
    elif key == "hexagon":
        pts_left = [(F, 0.0), (0.0, 0.25 * H), (0.0, 0.75 * H), (F, H)]
        pts_right = [(eff_w - F, H), (eff_w, 0.75 * H), (eff_w, 0.25 * H), (eff_w - F, 0.0)]
    elif key == "sawtooth":
        pts_left = [(F, 0.0), (0.0, 0.125 * H), (F, 0.25 * H), (0.0, 0.375 * H), (F, M), (0.0, 0.625 * H), (F, 0.75 * H), (0.0, 0.875 * H), (F, H)]
        pts_right = [(eff_w - F, H), (eff_w, 0.875 * H), (eff_w - F, 0.75 * H), (eff_w, 0.625 * H), (eff_w - F, M), (eff_w, 0.375 * H), (eff_w - F, 0.25 * H), (eff_w, 0.125 * H), (eff_w - F, 0.0)]
    elif key == "diamond":
        pts_left = [(F, 0.0), (0.2 * F, 0.3 * H), (0.0, M), (0.2 * F, 0.7 * H), (F, H)]
        pts_right = [(eff_w - F, H), (eff_w - 0.2 * F, 0.7 * H), (eff_w, M), (eff_w - 0.2 * F, 0.3 * H), (eff_w - F, 0.0)]
    elif key == "pennant":
        pts_left = [(0.0, 0.0), (0.0, H)]
        pts_right = [(eff_w - F, H), (eff_w, M), (eff_w - F, 0.0)]
    elif key == "bannercut":
        pts_left = [(0.0, 0.0), (0.0, H)]
        pts_right = [(eff_w, H), (eff_w - F, M), (eff_w, 0.0)]
    elif key == "scroll":
        pts_left = [(0.0, 0.0), (0.8 * F, 0.1 * H), (F, 0.2 * H), (F, 0.8 * H), (0.8 * F, 0.9 * H), (0.0, H)]
        pts_right = [(eff_w, H), (eff_w - 0.8 * F, 0.9 * H), (eff_w - F, 0.8 * H), (eff_w - F, 0.2 * H), (eff_w - 0.8 * F, 0.1 * H), (eff_w, 0.0)]
    elif key == "flame":
        pts_left = [(F, 0.0), (0.2 * F, 0.2 * H), (0.6 * F, 0.35 * H), (0.0, M), (0.6 * F, 0.65 * H), (0.2 * F, 0.8 * H), (F, H)]
        pts_right = [(eff_w - F, H), (eff_w - 0.2 * F, 0.8 * H), (eff_w - 0.6 * F, 0.65 * H), (eff_w, M), (eff_w - 0.6 * F, 0.35 * H), (eff_w - 0.2 * F, 0.2 * H), (eff_w - F, 0.0)]
    elif key == "round":
        left_bez = "round"
        right_bez = "round"
        pts_left = [(F, 0.0), (F, H)]
        pts_right = [(eff_w - F, H), (eff_w - F, 0.0)]
    elif key == "concave":
        left_bez = "concave"
        right_bez = "concave"
        pts_left = [(0.0, 0.0), (0.0, H)]
        pts_right = [(eff_w, H), (eff_w, 0.0)]
    elif key == "ticket":
        left_bez = "ticket"
        right_bez = "ticket"
        pts_left = [(0.0, 0.0), (0.0, H)]
        pts_right = [(eff_w, H), (eff_w, 0.0)]
    elif key == "wave":
        left_bez = "wave"
        right_bez = "wave"
        pts_left = [(F, 0.0), (0.0, H)]
        pts_right = [(eff_w - F, H), (eff_w, 0.0)]
    else:
        pts_left = [(F, 0.0), (0.0, M), (F, H)]
        pts_right = [(eff_w - F, H), (eff_w, M), (eff_w - F, 0.0)]

    # Construir trazado perimetral ASSDraw
    if left_bez == "round":
        kx = F * 0.55
        ky = M * 0.55
        tokens.append(f"m {_format_num(F)} 0")
        tokens.append(f"b {_format_num(F - kx)} 0 0 {_format_num(M - ky)} 0 {_format_num(M)}")
        tokens.append(f"b 0 {_format_num(M + ky)} {_format_num(F - kx)} {_format_num(H)} {_format_num(F)} {_format_num(H)}")
    elif left_bez == "concave":
        kx = F * 0.55
        ky = M * 0.55
        tokens.append("m 0 0")
        tokens.append(f"b {_format_num(kx)} 0 {_format_num(F)} {_format_num(M - ky)} {_format_num(F)} {_format_num(M)}")
        tokens.append(f"b {_format_num(F)} {_format_num(M + ky)} {_format_num(kx)} {_format_num(H)} 0 {_format_num(H)}")
    elif left_bez == "ticket":
        r_t = min(F, M * 0.7)
        kt = r_t * 0.55
        tokens.append("m 0 0")
        tokens.append(f"l 0 {_format_num(M - r_t)}")
        tokens.append(f"b {_format_num(kt)} {_format_num(M - r_t)} {_format_num(r_t)} {_format_num(M - r_t + kt)} {_format_num(r_t)} {_format_num(M)}")
        tokens.append(f"b {_format_num(r_t)} {_format_num(M + r_t - kt)} {_format_num(kt)} {_format_num(M + r_t)} 0 {_format_num(M + r_t)}")
        tokens.append(f"l 0 {_format_num(H)}")
    elif left_bez == "wave":
        tokens.append(f"m {_format_num(F)} 0")
        tokens.append(f"b 0 0 0 {_format_num(M)} {_format_num(F/2)} {_format_num(M)}")
        tokens.append(f"b {_format_num(F)} {_format_num(M)} {_format_num(F)} {_format_num(H)} 0 {_format_num(H)}")
    else:
        tokens.append(f"m {_format_num(pts_left[0][0])} {_format_num(pts_left[0][1])}")
        for p in pts_left[1:]:
            tokens.append(f"l {_format_num(p[0])} {_format_num(p[1])}")

    # Borde inferior hacia inicio del extremo derecho
    tokens.append(f"l {_format_num(pts_right[0][0])} {_format_num(pts_right[0][1])}")

    if right_bez == "round":
        kx = F * 0.55
        ky = M * 0.55
        tokens.append(f"b {_format_num(eff_w - F + kx)} {_format_num(H)} {_format_num(eff_w)} {_format_num(M + ky)} {_format_num(eff_w)} {_format_num(M)}")
        tokens.append(f"b {_format_num(eff_w)} {_format_num(M - ky)} {_format_num(eff_w - F + kx)} 0 {_format_num(eff_w - F)} 0")
    elif right_bez == "concave":
        kx = F * 0.55
        ky = M * 0.55
        tokens.append(f"b {_format_num(eff_w - kx)} {_format_num(H)} {_format_num(eff_w - F)} {_format_num(M + ky)} {_format_num(eff_w - F)} {_format_num(M)}")
        tokens.append(f"b {_format_num(eff_w - F)} {_format_num(M - ky)} {_format_num(eff_w - kx)} 0 {_format_num(eff_w)} 0")
    elif right_bez == "ticket":
        r_t = min(F, M * 0.7)
        kt = r_t * 0.55
        tokens.append(f"l {_format_num(eff_w)} {_format_num(M + r_t)}")
        tokens.append(f"b {_format_num(eff_w - kt)} {_format_num(M + r_t)} {_format_num(eff_w - r_t)} {_format_num(M + r_t - kt)} {_format_num(eff_w - r_t)} {_format_num(M)}")
        tokens.append(f"b {_format_num(eff_w - r_t)} {_format_num(M - r_t + kt)} {_format_num(eff_w - kt)} {_format_num(M - r_t)} {_format_num(eff_w)} {_format_num(M - r_t)}")
        tokens.append(f"l {_format_num(eff_w)} 0")
    elif right_bez == "wave":
        tokens.append(f"b {_format_num(eff_w)} {_format_num(H)} {_format_num(eff_w)} {_format_num(M)} {_format_num(eff_w - F/2)} {_format_num(M)}")
        tokens.append(f"b {_format_num(eff_w - F)} {_format_num(M)} {_format_num(eff_w - F)} 0 {_format_num(eff_w)} 0")
    else:
        for p in pts_right[1:]:
            tokens.append(f"l {_format_num(p[0])} {_format_num(p[1])}")

    # Cierre del borde superior hacia el inicio del extremo izquierdo
    tokens.append(f"l {_format_num(pts_left[0][0])} {_format_num(pts_left[0][1])}")

    banner_shp = " ".join(tokens) + " "

    if bord_val > 0.0:
        from domain.clipper_engine import ClipperEngine
        border_shp = ClipperEngine.stroke_shape(banner_shp, width=bord_val, join_mode="Miter", cap_mode="Square")
        if return_list:
            return _finish_multi_pieces([banner_shp, border_shp], anchor=anchor, tags=tags, context=context, return_list=True, canonical_center=(W / 2.0, H / 2.0), t=t_clamped)
        else:
            combined = f"{border_shp} {banner_shp}"
            return _finish_multi_pieces([combined], anchor=anchor, tags=tags, context=context, return_list=False, canonical_center=(W / 2.0, H / 2.0), t=t_clamped)

    if return_list:
        p1 = f"m {_format_num(pts_left[0][0])} {_format_num(pts_left[0][1])} " + " ".join([f"l {_format_num(p[0])} {_format_num(p[1])}" for p in pts_left[1:]]) + f" l {_format_num(F)} {_format_num(H)} l {_format_num(F)} 0 l {_format_num(pts_left[0][0])} {_format_num(pts_left[0][1])} "
        p2 = f"m {_format_num(F)} 0 l {_format_num(F)} {_format_num(H)} l {_format_num(eff_w - F)} {_format_num(H)} l {_format_num(eff_w - F)} 0 l {_format_num(F)} 0 "
        p3 = f"m {_format_num(eff_w - F)} 0 l {_format_num(eff_w - F)} {_format_num(H)} " + " ".join([f"l {_format_num(p[0])} {_format_num(p[1])}" for p in pts_right]) + f" l {_format_num(eff_w - F)} 0 "
        return _finish_multi_pieces([p1, p2, p3], anchor=anchor, tags=tags, context=context, return_list=True, canonical_center=(W / 2.0, H / 2.0), t=t_clamped)

    return _finish_multi_pieces([banner_shp], anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(W / 2.0, H / 2.0), t=t_clamped)


def _arc_bezier_segments(r, a_start, a_end):
    """Generates cubic Bézier segments ('b', cp1, cp2, cp3) for a circular arc of radius r
    desde a_start hasta a_end centrado en el origen (0, 0).
    """
    total_delta = a_end - a_start
    if abs(total_delta) < 1e-6 or r <= 0:
        return []
    n_seg = max(1, int(math.ceil(abs(total_delta) / (math.pi / 2.0))))
    d_step = total_delta / n_seg
    segments = []
    for s in range(n_seg):
        a1 = a_start + s * d_step
        a2 = a1 + d_step
        half = (a2 - a1) / 2.0
        k = (4.0 / 3.0) * math.tan(half / 2.0)
        cos1, sin1 = math.cos(a1), math.sin(a1)
        cos2, sin2 = math.cos(a2), math.sin(a2)
        p1 = (r * (cos1 - k * sin1), r * (sin1 + k * cos1))
        p2 = (r * (cos2 + k * sin2), r * (sin2 - k * cos2))
        p3 = (r * cos2, r * sin2)
        segments.append((p1, p2, p3))
    return segments


def _gen_multi_gear(teeth=8, r_out=60.0, r_in=45.0, r_hole=15.0, slant=0.35, t=1.0, anchor="center", context=None, tags="", return_list=False):
    """Parametric gear / sprocket: polar trapezoidal teeth, central hole cut and progressive construction with factor t."""
    n_teeth = max(3, int(round(abs(float(teeth))))) if teeth is not None else 8
    ro = max(1.0, float(r_out) if r_out is not None else 60.0)
    ri = max(0.5, float(r_in) if r_in is not None else 45.0)
    if ri >= ro:
        ri = ro * 0.75
    rh = max(0.0, float(r_hole) if r_hole is not None else 15.0)
    if rh >= ri:
        rh = ri * 0.5
    slant_val = max(0.0, min(0.9, float(slant) if slant is not None else 0.35))
    t_clamped = max(0.0, min(1.0, float(t)))
    if t_clamped < 0.0001:
        return _finish_multi_pieces([], anchor=anchor, tags=tags, context=context, return_list=return_list, canonical_center=(0.0, 0.0), t=t_clamped)

    d_theta = 2.0 * math.pi / n_teeth
    visible_teeth = max(1, int(round(n_teeth * t_clamped))) if t_clamped > 0.001 else 0

    if return_list:
        pieces = []
        for i in range(visible_teeth):
            th_base = i * d_theta
            t0 = th_base
            t1 = th_base + d_theta * (0.25 * slant_val)
            t2 = th_base + d_theta * (0.5 - 0.25 * slant_val)
            t3 = th_base + d_theta * 0.5
            t4 = th_base + d_theta

            p0 = (ri * math.cos(t0), ri * math.sin(t0))
            p1 = (ro * math.cos(t1), ro * math.sin(t1))
            p2 = (ro * math.cos(t2), ro * math.sin(t2))
            p3 = (ri * math.cos(t3), ri * math.sin(t3))
            p4 = (ri * math.cos(t4), ri * math.sin(t4))

            c_in_0 = (rh * math.cos(t0), rh * math.sin(t0)) if rh > 0 else (0.0, 0.0)
            c_in_4 = (rh * math.cos(t4), rh * math.sin(t4)) if rh > 0 else (0.0, 0.0)

            toks = [
                f"m {_format_num(c_in_0[0])} {_format_num(c_in_0[1])}",
                f"l {_format_num(p0[0])} {_format_num(p0[1])}",
                f"l {_format_num(p1[0])} {_format_num(p1[1])}",
                f"l {_format_num(p2[0])} {_format_num(p2[1])}",
                f"l {_format_num(p3[0])} {_format_num(p3[1])}",
                f"l {_format_num(p4[0])} {_format_num(p4[1])}",
                f"l {_format_num(c_in_4[0])} {_format_num(c_in_4[1])}"
            ]
            if rh > 0:
                inner_segs = _arc_bezier_segments(rh, t4, t0)
                for cp1, cp2, cp3 in inner_segs:
                    toks.append(f"b {_format_num(cp1[0])} {_format_num(cp1[1])} {_format_num(cp2[0])} {_format_num(cp2[1])} {_format_num(cp3[0])} {_format_num(cp3[1])}")
            else:
                toks.append(f"l {_format_num(c_in_0[0])} {_format_num(c_in_0[1])}")

            pieces.append(" ".join(toks) + " ")
        return _finish_multi_pieces(pieces, anchor=anchor, tags=tags, context=context, return_list=True, canonical_center=(0.0, 0.0), t=t_clamped)

    all_pts = []
    num_to_draw = visible_teeth if t_clamped < 0.999 else n_teeth
    for i in range(num_to_draw):
        th_base = i * d_theta
        t0 = th_base
        t1 = th_base + d_theta * (0.25 * slant_val)
        t2 = th_base + d_theta * (0.5 - 0.25 * slant_val)
        t3 = th_base + d_theta * 0.5
        t4 = th_base + d_theta

        p0 = (ri * math.cos(t0), ri * math.sin(t0))
        p1 = (ro * math.cos(t1), ro * math.sin(t1))
        p2 = (ro * math.cos(t2), ro * math.sin(t2))
        p3 = (ri * math.cos(t3), ri * math.sin(t3))
        p4 = (ri * math.cos(t4), ri * math.sin(t4))
        all_pts.extend([p0, p1, p2, p3, p4])

    tokens = [f"m {_format_num(all_pts[0][0])} {_format_num(all_pts[0][1])}"]
    for p in all_pts[1:]:
        tokens.append(f"l {_format_num(p[0])} {_format_num(p[1])}")

    if num_to_draw < n_teeth:
        # Engranaje parcial (t < 1.0): el arco interior avanza exactamente con los dientes visibles
        th_end = num_to_draw * d_theta
        if rh > 0:
            p_inner_end = (rh * math.cos(th_end), rh * math.sin(th_end))
            tokens.append(f"l {_format_num(p_inner_end[0])} {_format_num(p_inner_end[1])}")
            inner_segs = _arc_bezier_segments(rh, th_end, 0.0)
            for cp1, cp2, cp3 in inner_segs:
                tokens.append(f"b {_format_num(cp1[0])} {_format_num(cp1[1])} {_format_num(cp2[0])} {_format_num(cp2[1])} {_format_num(cp3[0])} {_format_num(cp3[1])}")
            tokens.append(f"l {_format_num(all_pts[0][0])} {_format_num(all_pts[0][1])}")
        else:
            tokens.append(f"l 0 0 l {_format_num(all_pts[0][0])} {_format_num(all_pts[0][1])}")
    else:
        # Engranaje completo 360 grados: contorno exterior cerrado + orificio central como contorno independiente
        tokens.append(f"l {_format_num(all_pts[0][0])} {_format_num(all_pts[0][1])}")
        if rh > 0:
            k = rh * 0.55228475
            hole = (
                f"m 0 {_format_num(-rh)} "
                f"b {_format_num(-k)} {_format_num(-rh)} {_format_num(-rh)} {_format_num(-k)} {_format_num(-rh)} 0 "
                f"b {_format_num(-rh)} {_format_num(k)} {_format_num(-k)} {_format_num(rh)} 0 {_format_num(rh)} "
                f"b {_format_num(k)} {_format_num(rh)} {_format_num(rh)} {_format_num(k)} {_format_num(rh)} 0 "
                f"b {_format_num(rh)} {_format_num(-k)} {_format_num(k)} {_format_num(-rh)} 0 {_format_num(-rh)}"
            )
            tokens.append(hole)

    gear_shp = " ".join(tokens) + " "
    return _finish_multi_pieces([gear_shp], anchor=anchor, tags=tags, context=context, return_list=False, canonical_center=(0.0, 0.0), t=t_clamped)


def shape_multi(
    context,
    drawing="",
    mode="concentric_squares",
    size=100.0,
    width=70.0,
    height=50.0,
    px="4",
    bord="4",
    space=0.0,
    length=20.0,
    sides=6,
    rings=1,
    n_layers=25,
    dx=0.0,
    dy=0.0,
    parts=12,
    r_out=50.0,
    r_in=0.0,
    size1=100.0,
    size2=10.0,
    loop=8,
    separation=0.0,
    angle=0.0,
    t=1.0,
    anchor="center",
    tags="",
    out_mode="shape",
    loop_mode="shape",
    tip_style="Arrow",
    fold_w=0.0,
    slant=0.35,
    r_hole=15.0,
    order="normal",
    **kwargs
):
    r"""
    Master procedural shape generator dispatching specialized multi-pattern algorithms.

    Constructs procedural composite geometries, tessellations, banners, and mechanical profiles
    across 10 specialized generators (multi1 to multi8, banner, and gear), with support for
    parametric expansion (factor t), per-piece spacing, coordinate anchoring, and ASS style tag merging.

    Operational Modes:
        - 'concentric_squares' (multi1): Concentric nested square frames with alternating thicknesses,
          gaps, and spacing patterns.
        - 'diagonal_stripes' (multi2): 45° diagonal stripes clipped to bounding rectangle dimensions.
        - 'concentric_rings' (multi3): Concentric rings with smooth Bézier scaling for presets, or
          Clipper2 contour offset rings for arbitrary text and vector inputs.
        - 'polygonal_mosaic' / 'honeycomb' (multi4): Regular polygon partitioned into angular sectors
          and concentric radial shells with centroidal shrinking.
        - 'multi_shape_mosaic' (multi5): Latin-square periodic permutation grid combining multiple vector shapes.
        - 'segmented_border' (multi6): Dashed/segmented perimeter frame along rectangles or arbitrary contours.
        - 'radial_rosette' (multi7): Radial rosette pie segments with inner and outer radii and angular separation.
        - 'tunnel_cascade' (multi8): Directional progressive scaling tunnel cascade with angular orientation.
        - 'banner': Procedural ribbon banner with 23 terminal tip styles, side fold tabs, and perimetral borders.
        - 'gear': Parametric spur gear / sprocket with trapezoidal teeth, axle bore hole, and tooth slant.

    Parameters:
        context (dict or None): Execution evaluation context.
        drawing (str): Input base shape used by modes requiring an underlying contour (multi3, multi5, multi6, multi8).
        mode (str): Generator mode name identifier.
        size (float or str): Primary dimension parameter (outer diameter, bounding dimension).
        width (float or str): Width dimension for rectangular modes (multi2, multi5, multi6, banner).
        height (float or str): Height dimension for rectangular modes (multi2, multi5, multi6, banner).
        px (str): Alternating thickness and gap pattern string for stripe/square generators.
        bord (str): Border thickness or perimetral offset width.
        space (float): Spacer distance between pieces.
        length (float): Segment dash length in perimeter tracers (multi6).
        sides (int): Number of polygon edges in regular mosaic generators (multi4).
        rings (int): Number of concentric radial shells (multi4).
        n_layers (int): Maximum tessellation subdivision layer count.
        dx (float): Horizontal spacing between adjacent mosaic cells (multi5).
        dy (float): Vertical spacing between adjacent mosaic cells (multi5).
        parts (int): Number of angular sectors (multi7) or gear teeth (gear).
        r_out (float): Outer radius for radial modes.
        r_in (float): Inner root radius for radial modes.
        size1 (float): Initial cascade dimension (multi8).
        size2 (float): Final cascade dimension (multi8).
        loop (int): Total loop iteration / cascade step count.
        separation (float or str): Inter-element spacer margin.
        angle (float or str): Rotation or orientation angle in degrees or cardinal direction names.
        t (float or str): Normalized progressive construction factor [0.0, 1.0].
        anchor (str): Spatial anchor alignment mode ('center', 'origin', 'relative', 'absolute', 'pieces', 'pos').
        tags (str): ASS style tags to embed or interpolate across pieces.
        out_mode (str): Output formatting mode ('shape', 'clip', 'iclip').
        loop_mode (str): Sub-loop emission mode:
            - 'shape': Monolithic unified single-line ASSdraw string.
            - 'loop' / 'loops': Piece-by-piece discrete emission via `m_i` iteration.
        tip_style (str): Banner terminal shape style name (23 variants).
        fold_w (float): Banner 3D folding tab width.
        slant (float): Gear tooth flank slant ratio [0.0, 0.9].
        r_hole (float): Central axle bore radius for gear generator.
        order (str): Spatial traversal ordering for multi-piece collections (1D/2D canonical orders).

    Context State Mutations:
        When `loop_mode='loop'`, injects iteration variables into `context`:
        - `m_i`, `multi_i`: Active 1-based piece index.
        - `m_n`, `m_max`, `multi_n`, `multi_max`, `maxloop`: Total piece count.
        - `pos_x`, `pos_y`, `org_x`, `org_y`, `pos_overridden`: Piece anchor coordinates.

    Returns:
        str or tuple:
            - If `loop_mode='shape'`: Unified ASSdraw string (or clip tag).
            - If `loop_mode='loop'`: (final_piece, pos_str, abs_x, abs_y, 0.0, m_i_val, total_pieces, 1, 1).
    """
    from domain.node_engine import _eval_num_expr
    mode_str = str(mode or "concentric_squares").strip()
    mode_clean = mode_str.lower().replace("é", "e").replace("á", "a").replace("í", "i").replace("ó", "o").replace("ú", "u")

    d_tags, clean_drawing = split_shape_and_tags(drawing)
    if any(k in mode_clean for k in ["segment", "borde", "border", "multi6"]):
        d_tags = ""  # Discard tags for spatial guide contour per canonical guide isolation rule

    t_val = _eval_num_expr(t, context, 1.0) if (t is not None and t != "") else 1.0
    sep_val = _eval_num_expr(separation if separation is not None else kwargs.get("sep", kwargs.get("space", 0.0)), context, 0.0)
    anc_val = str(anchor if (anchor is not None and str(anchor).strip() != "") else kwargs.get("anchor", kwargs.get("anchor_mode", "center"))).strip().lower()
    tags_val = str(tags if (tags is not None and str(tags).strip() != "") else kwargs.get("tags_str", kwargs.get("tag", ""))).strip()
    order_val = str(order if (order is not None and str(order).strip() != "") else kwargs.get("order", "normal")).strip()
    
    loop_mode_clean = str(loop_mode if (loop_mode is not None and str(loop_mode).strip() != "") else kwargs.get("loop_mode", "shape")).strip().lower()
    out_mode_clean = str(out_mode if (out_mode is not None and str(out_mode).strip() != "") else kwargs.get("out_mode", "shape")).strip().lower()
    return_list = ("loop" in loop_mode_clean) or bool(kwargs.get("return_list", False))

    res = None
    cache_dict = None
    multi_sig = None

    if return_list:
        unit = context.get('active_unit') if isinstance(context, dict) else None
        if not unit and isinstance(context, dict):
            unit = context.get('char') or context.get('syl') or context.get('word')
        if unit is not None:
            if not hasattr(unit, '_multi_cache') or not isinstance(unit._multi_cache, dict):
                unit._multi_cache = {}
            cache_dict = unit._multi_cache
        elif isinstance(context, dict):
            if not isinstance(context.get('_multi_pieces'), dict):
                context['_multi_pieces'] = {}
            cache_dict = context['_multi_pieces']

        if cache_dict is not None:
            unit_id = id(unit) if unit else (id(context.get('line')) if isinstance(context, dict) and context.get('line') else 0)
            multi_sig = (
                unit_id, mode_clean, str(clean_drawing), d_tags,
                str(size), str(width), str(height), str(px), str(bord),
                str(length), str(sides), str(rings), str(n_layers),
                str(dx), str(dy), str(parts), str(r_out), str(r_in),
                str(size1), str(size2), str(loop),
                round(float(sep_val), 2), str(angle),
                round(float(t_val), 3),
                anc_val, tags_val, out_mode_clean, loop_mode_clean,
                order_val, str(tip_style), str(fold_w), str(slant), str(r_hole),
                str(kwargs.get("space", ""))
            )
            if multi_sig in cache_dict:
                res = cache_dict[multi_sig]

    if res is not None:
        pass
    elif "cuadro" in mode_clean or "square" in mode_clean or "multi1" in mode_clean or "cuadrad" in mode_clean or "concentric_squares" in mode_clean or "pixel" in mode_clean:
        s_val = _eval_num_expr(size, context, 100.0) if (size is not None and size != "") else 100.0
        px_val = px if px is not None else kwargs.get("px_pattern", "4")
        res = _gen_multi1_concentric_squares(size=s_val, px_pattern=px_val, separation=sep_val, t=t_val, anchor=anc_val, context=context, tags=tags_val, return_list=return_list, order=order_val)

    elif "franja" in mode_clean or "diagonal" in mode_clean or "stripe" in mode_clean or "multi2" in mode_clean or "diagonal_stripes" in mode_clean:
        w_val = _eval_num_expr(width, context, 70.0) if (width is not None and width != "") else 70.0
        h_val = _eval_num_expr(height, context, 50.0) if (height is not None and height != "") else 50.0
        px_val = px if px is not None else kwargs.get("px_pattern", "6")
        res = _gen_multi2_diagonal_stripes(width=w_val, height=h_val, px_pattern=px_val, separation=sep_val, t=t_val, anchor=anc_val, context=context, tags=tags_val, return_list=return_list, order=order_val)

    elif "anillo" in mode_clean or "multi3" in mode_clean or "ring" in mode_clean or "concentric_rings" in mode_clean:
        base_shp = clean_drawing if (clean_drawing and str(clean_drawing).strip() != "") else kwargs.get("shape", "")
        s_val = _eval_num_expr(size, context, 100.0) if (size is not None and size != "") else 100.0
        bord_val = bord if bord is not None else kwargs.get("bord_pattern", "4")
        res = _gen_multi3_concentric_rings(base_shape=base_shp, size=s_val, bord_pattern=bord_val, separation=sep_val, t=t_val, anchor=anc_val, context=context, tags=tags_val, return_list=return_list, order=order_val)

    elif "multi-forma" in mode_clean or "multiforma" in mode_clean or "multi-shape" in mode_clean or "multishape" in mode_clean or "multi5" in mode_clean or "multi_shape_mosaic" in mode_clean:
        base_shp = clean_drawing if (clean_drawing and str(clean_drawing).strip() != "") else kwargs.get("shapes", kwargs.get("shape", ""))
        w_val = _eval_num_expr(width, context, 60.0) if (width is not None and width != "") else 60.0
        h_val = _eval_num_expr(height, context, 50.0) if (height is not None and height != "") else 50.0
        dx_val = _eval_num_expr(dx if dx is not None else kwargs.get("sep_x", 0.0), context, 0.0)
        dy_val = _eval_num_expr(dy if dy is not None else kwargs.get("sep_y", 0.0), context, 0.0)
        res = _gen_multi5_multi_shape_mosaic(shapes=base_shp, width=w_val, height=h_val, dx=dx_val, dy=dy_val, t=t_val, anchor=anc_val, context=context, tags=tags_val, return_list=return_list, order=order_val)

    elif "poligon" in mode_clean or "mosaic" in mode_clean or "polygon" in mode_clean or "multi4" in mode_clean or "honeycomb" in mode_clean or "polygonal_mosaic" in mode_clean:
        s_val = _eval_num_expr(size, context, 64.0) if (size is not None and size != "") else 64.0
        sides_val = int(_eval_num_expr(sides, context, 6)) if (sides is not None and sides != "") else 6
        rings_val = int(_eval_num_expr(rings, context, 1)) if (rings is not None and rings != "") else 1
        layers_val = int(_eval_num_expr(n_layers, context, 25)) if (n_layers is not None and n_layers != "") else 25
        res = _gen_multi4_polygonal_mosaic(size=s_val, sides=sides_val, rings=rings_val, n_layers=layers_val, separation=sep_val, t=t_val, anchor=anc_val, context=context, tags=tags_val, return_list=return_list, order=order_val)

    elif "segment" in mode_clean or "borde" in mode_clean or "border" in mode_clean or "multi6" in mode_clean:
        base_shp = clean_drawing if (clean_drawing and str(clean_drawing).strip() != "") else kwargs.get("shape", "")
        w_val = _eval_num_expr(width, context, 104.0) if (width is not None and width != "") else 104.0
        h_val = _eval_num_expr(height, context, 104.0) if (height is not None and height != "") else 104.0
        bord_val = _eval_num_expr(bord, context, 4.0) if (bord is not None and bord != "") else 4.0
        space_val = _eval_num_expr(separation if separation != 0.0 else space, context, 0.0)
        len_val = _eval_num_expr(length, context, 20.0) if (length is not None and length != "") else 20.0
        res = _gen_multi6_segmented_border(base_shape=base_shp, width=w_val, height=h_val, bord=bord_val, space=space_val, length=len_val, separation=space_val, t=t_val, anchor=anc_val, context=context, tags=tags_val, return_list=return_list, order=order_val)

    elif "roseta" in mode_clean or "rosette" in mode_clean or "pastel" in mode_clean or "radial" in mode_clean or "multi7" in mode_clean:
        parts_val = int(_eval_num_expr(parts, context, 12)) if (parts is not None and parts != "") else 12
        r_out_val = _eval_num_expr(r_out, context, 50.0) if (r_out is not None and r_out != "") else 50.0
        r_in_val = _eval_num_expr(r_in, context, 0.0) if (r_in is not None and r_in != "") else 0.0
        res = _gen_multi7_radial_rosette(parts=parts_val, r_out=r_out_val, r_in=r_in_val, separation=sep_val, t=t_val, anchor=anc_val, context=context, tags=tags_val, return_list=return_list, order=order_val)

    elif "tunel" in mode_clean or "cascada" in mode_clean or "multi8" in mode_clean or "tunnel" in mode_clean:
        base_shp = clean_drawing if (clean_drawing and str(clean_drawing).strip() != "") else kwargs.get("shape", "")
        s1_val = _eval_num_expr(size1, context, 100.0) if (size1 is not None and size1 != "") else 100.0
        s2_val = _eval_num_expr(size2, context, 10.0) if (size2 is not None and size2 != "") else 10.0
        loop_val = int(_eval_num_expr(loop, context, 8)) if (loop is not None and loop != "") else 8
        ang_val = angle if angle is not None else kwargs.get("direction", kwargs.get("ang", 0.0))
        res = _gen_multi8_tunnel_cascade(base_shape=base_shp, size1=s1_val, size2=s2_val, loop=loop_val, separation=sep_val, angle=ang_val, t=t_val, anchor=anc_val, context=context, tags=tags_val, return_list=return_list, order=order_val)

    elif "banner" in mode_clean or "cartela" in mode_clean:
        w_val = _eval_num_expr(width, context, 200.0) if (width is not None and width != "") else 200.0
        h_val = _eval_num_expr(height, context, 50.0) if (height is not None and height != "") else 50.0
        tip_val = str(tip_style if tip_style is not None else kwargs.get("style", "<>")).strip()
        fold_val = _eval_num_expr(fold_w if fold_w is not None else kwargs.get("fold_width", 0.0), context, 0.0)
        bord_param = kwargs.get("bord", None)
        if bord_param is None and "border" in kwargs:
            bord_param = kwargs.get("border")
        if bord_param is None:
            bord_param = bord if (bord is not None and str(bord).strip() not in ["", "4"]) else 0.0
        bord_val = _eval_num_expr(bord_param, context, 0.0)
        res = _gen_multi_banner(width=w_val, height=h_val, tip_style=tip_val, fold_w=fold_val, bord=bord_val, t=t_val, anchor=anc_val, context=context, tags=tags_val, return_list=return_list)

    elif "gear" in mode_clean or "engranaje" in mode_clean or "rueda" in mode_clean:
        teeth_val = int(_eval_num_expr(parts if parts is not None else kwargs.get("teeth", kwargs.get("n", 8)), context, 8))
        ro_val = _eval_num_expr(r_out if r_out is not None else kwargs.get("radius", kwargs.get("outer_radius", 60.0)), context, 60.0)
        ri_val = _eval_num_expr(r_in if r_in is not None else kwargs.get("root_radius", kwargs.get("inner_radius", 45.0)), context, 45.0)
        rh_val = _eval_num_expr(r_hole if r_hole is not None else kwargs.get("hole_radius", 15.0), context, 15.0)
        slant_val = _eval_num_expr(slant if slant is not None else kwargs.get("tooth_slant", 0.35), context, 0.35)
        res = _gen_multi_gear(teeth=teeth_val, r_out=ro_val, r_in=ri_val, r_hole=rh_val, slant=slant_val, t=t_val, anchor=anc_val, context=context, tags=tags_val, return_list=return_list)

    else:
        res = _gen_multi1_concentric_squares(size=100.0, px_pattern="4", separation=sep_val, t=t_val, anchor=anc_val, context=context, tags=tags_val, return_list=return_list)

    if return_list:
        pieces = res if isinstance(res, list) else ([res] if res else [])
        if cache_dict is not None and multi_sig is not None and multi_sig not in cache_dict:
            cache_dict[multi_sig] = pieces
        total_pieces = len(pieces)
        
        unit = context.get('active_unit') if isinstance(context, dict) else None
        if not unit and isinstance(context, dict):
            unit = context.get('char') or context.get('syl') or context.get('word')
        line = context.get('active_line') if isinstance(context, dict) else (context.get('line') if isinstance(context, dict) else None)
        if not line and unit and hasattr(unit, 'line'):
            line = getattr(unit, 'line', None)

        parent_x, parent_y = resolve_unit_origin(context)

        if total_pieces == 0:
            pos_str = f"\\pos({parent_x:.2f},{parent_y:.2f})".rstrip('0').rstrip('.') if (parent_x != 0 or parent_y != 0) else ""
            return "", pos_str, round(parent_x, 2), round(parent_y, 2), 0.0, 0, total_pieces, 1, 1

        if isinstance(context, dict):
            m_i_val = int(float(context.get('m_i', context.get('multi_i', context.get('j', context.get('J', 1))))))
            context['m_i'] = m_i_val
            context['m_n'] = total_pieces
            context['m_max'] = total_pieces
            context['multi_i'] = m_i_val
            context['multi_n'] = total_pieces
            context['multi_max'] = total_pieces
            context['maxloop'] = total_pieces
        else:
            m_i_val = 1

        idx = max(0, min(m_i_val - 1, total_pieces - 1))
        piece_code = pieces[idx]

        bbox_coords = []
        for tok in piece_code.split():
            try:
                bbox_coords.append(float(tok))
            except ValueError:
                pass
        if bbox_coords and len(bbox_coords) >= 2:
            piece_cx = (min(bbox_coords[0::2]) + max(bbox_coords[0::2])) / 2.0
            piece_cy = (min(bbox_coords[1::2]) + max(bbox_coords[1::2])) / 2.0
        else:
            piece_cx, piece_cy = 0.0, 0.0

        abs_x = parent_x + piece_cx
        abs_y = parent_y + piece_cy

        anc_clean = str(anc_val or "center").strip().lower()
        is_clip_out = ("clip" in out_mode_clean)
        from domain.clipper_engine import ClipperEngine

        if is_clip_out:
            # ASS \clip/\iclip always operates in absolute screen coordinates and ignores \pos/\an.
            # Translate the locally-centred piece once by the resolved unit origin (respecting origin_align)
            # without altering the text's own \pos or \org context.
            final_code = ClipperEngine.transform_shape(piece_code, mode="Offset", offset_x=parent_x, offset_y=parent_y)
            final_piece = ClipperEngine.format_clip_tag(final_code, is_iclip=("iclip" in out_mode_clean), braces=False)
        else:
            if "abs" in anc_clean or "absoluto" in anc_clean:
                if isinstance(context, dict):
                    context['pos_overridden'] = False
                    context['has_org'] = False
                    context['pos_x'] = parent_x
                    context['pos_y'] = parent_y
                    context['fx_pos_x'] = parent_x
                    context['fx_pos_y'] = parent_y
                final_code = ClipperEngine.transform_shape(piece_code, mode="Offset", offset_x=parent_x, offset_y=parent_y)
            elif "relative2" in anc_clean or "origin" in anc_clean or "topleft" in anc_clean:
                if isinstance(context, dict):
                    context['pos_overridden'] = False
                    context['has_org'] = False
                    context['pos_x'] = parent_x
                    context['pos_y'] = parent_y
                    context['fx_pos_x'] = parent_x
                    context['fx_pos_y'] = parent_y
                final_code = piece_code
            elif "rel" in anc_clean:
                if isinstance(context, dict):
                    context['pos_overridden'] = False
                    context['has_org'] = True
                    context['org_x'] = parent_x
                    context['org_y'] = parent_y
                    context['pos_x'] = parent_x
                    context['pos_y'] = parent_y
                    context['fx_pos_x'] = parent_x
                    context['fx_pos_y'] = parent_y
                final_code = piece_code
            elif any(k in anc_clean for k in ["pieza", "piece", "true"]):
                if isinstance(context, dict):
                    context['x'] = abs_x
                    context['y'] = abs_y
                    context['fx_pos_x'] = abs_x
                    context['fx_pos_y'] = abs_y
                    context['pos_x'] = abs_x
                    context['pos_y'] = abs_y
                    context['pos_overridden'] = True
                    context['has_org'] = True
                    context['org_x'] = abs_x
                    context['org_y'] = abs_y
                final_code = ClipperEngine.transform_shape(piece_code, mode="Offset", offset_x=-piece_cx, offset_y=-piece_cy)
            elif "parent_org" in anc_clean or anc_clean == "org":
                if isinstance(context, dict):
                    context['x'] = abs_x
                    context['y'] = abs_y
                    context['fx_pos_x'] = abs_x
                    context['fx_pos_y'] = abs_y
                    context['pos_x'] = abs_x
                    context['pos_y'] = abs_y
                    context['pos_overridden'] = True
                    context['has_org'] = True
                    context['org_x'] = parent_x
                    context['org_y'] = parent_y
                final_code = ClipperEngine.transform_shape(piece_code, mode="Offset", offset_x=-piece_cx, offset_y=-piece_cy)
            elif "pos" in anc_clean:
                if isinstance(context, dict):
                    context['x'] = abs_x
                    context['y'] = abs_y
                    context['fx_pos_x'] = abs_x
                    context['fx_pos_y'] = abs_y
                    context['pos_x'] = abs_x
                    context['pos_y'] = abs_y
                    context['pos_overridden'] = True
                    context['has_org'] = False
                final_code = ClipperEngine.transform_shape(piece_code, mode="Offset", offset_x=-piece_cx, offset_y=-piece_cy)
            else:  # "center" or default
                if isinstance(context, dict):
                    context['pos_overridden'] = False
                    context['has_org'] = False
                    context['pos_x'] = parent_x
                    context['pos_y'] = parent_y
                    context['fx_pos_x'] = parent_x
                    context['fx_pos_y'] = parent_y
                final_code = piece_code

            if d_tags and not tags_val:
                anc_tags, pure_code = split_shape_and_tags(final_code)
                final_tags = merge_override_tags(d_tags, anc_tags)
                final_piece = f"{final_tags}{pure_code}"
            else:
                final_piece = final_code

        pos_str = f"\\pos({abs_x:.2f},{abs_y:.2f})".rstrip('0').rstrip('.')
        return final_piece, pos_str, round(abs_x, 2), round(abs_y, 2), 0.0, m_i_val, total_pieces, 1, 1

    combined_code = str(res)
    if "clip" in out_mode_clean:
        from domain.clipper_engine import ClipperEngine
        # Translate to absolute screen coordinates if _finish_multi_pieces did not already apply absolute offset
        if anc_val not in ("absolute", "abs"):
            parent_x, parent_y = resolve_unit_origin(context)
            combined_code = ClipperEngine.transform_shape(combined_code, mode="Offset", offset_x=parent_x, offset_y=parent_y)
        final_res = ClipperEngine.format_clip_tag(combined_code, is_iclip=("iclip" in out_mode_clean), braces=False)
    else:
        if d_tags and not tags_val:
            final_res = f"{d_tags}{combined_code}"
        else:
            final_res = combined_code

    if isinstance(context, dict):
        context['m_i'] = 1
        context['m_n'] = 1
        context['m_max'] = 1
        context['maxloop'] = 1

    return final_res


NODE_REGISTRY["Shape/Multi"] = shape_multi
NODE_REGISTRY["Multi"] = shape_multi


def shape_union_divide_node(context, drawing="", shape_b="", mode=None, anchor=None, fill_type=None, clean_self_intersect=None, index_j=None, index_d=None, order=None, **kwargs):
    """
    Decomposes or merges complex vector shapes via Clipper2 topological PolyTree.

    Dual Anchor Architecture (strictly separated by operational mode):
    - 'divide' / 'subpaths' (Piece generator): Uses the canonical `piece` anchor profile
      ('pieces', 'relative', 'relative2', 'parent_org', 'pos', 'absolute') via
      `resolve_piece_anchor`, matching `Shape/Slicer` and `Shape/Array`.
    - 'union' (Monolithic shape): Uses the canonical `shape` anchor profile
      ('center', 'origin', 'relative', 'absolute') via `apply_geometric_anchor`,
      matching `Shape/Manipulator`.

    Operational modes:
    - 'divide': Decomposes vector shapes into true topological islands using Clipper2 PolyTree,
      correctly associating outer parent boundaries with internal hole contours, resolving
      self-intersections and sorting resulting islands according to spatial 2D ordering.
    - 'union': Merges multiple shapes (primary drawing and secondary shape_b, or lists of shapes)
      into a single unified polygon using boolean union with configurable fill winding rules.
    - 'subpaths': Separates raw contours by ASSdraw move ('m') commands without full
      topological hierarchy reconstruction.

    Args:
        context (dict): Node evaluation context containing active line, syllable, and loop iterators.
        drawing (str | list[str] | Any): Primary ASS vector drawing, shape list, or variable reference.
        shape_b (str | list[str] | Any): Secondary subject shape for union operations.
        mode (str): Operational mode ('divide', 'union', 'subpaths').
        anchor (str): Spatial anchor reference matching the active mode profile.
        fill_type (str): Polygon winding fill rule ('evenodd', 'nonzero', 'positive', 'negative').
        clean_self_intersect (bool | int | str): Whether to pre-clean self-intersecting polygon loops.
        index_j (int | str, optional): Legacy 1-based piece index selector.
        index_d (int | str, optional): Canonical 1-based piece index selector (d_i / divide_i).
        order (str): 2D spatial sorting order (Numpad: '79','97','13','31','71','17','93','39',
            Radials: '5','-5','cw','ccw', stochastic 'rand', or path 'path','path_inv').
        **kwargs: Extended parameters (return_all_pieces, return_list, etc.).

    Returns:
        str | list[str]: Evaluated ASS drawing piece, unified shape, or list of anchored fragments.
    """
    from domain.clipper_engine import ClipperEngine
    from domain.node_engine import _eval_num_expr

    raw_shp = resolve_shape_value(drawing if (drawing is not None and str(drawing).strip() != "") else kwargs.get("shape", ""), context)

    _shp_b_in = shape_b if (shape_b is not None and str(shape_b).strip() != "") else ""
    raw_shp_b = resolve_shape_value(_shp_b_in, context) if (_shp_b_in is not None and str(_shp_b_in).strip() != "") else ""

    tags_prefix = ""
    if isinstance(raw_shp, list):
        clean_raw_shp = []
        for item in raw_shp:
            t_pfx, clean_item = split_shape_and_tags(item)
            if not tags_prefix and t_pfx:
                tags_prefix = t_pfx
            clean_raw_shp.append(clean_item)
        raw_shp = clean_raw_shp
    elif raw_shp:
        tags_prefix, raw_shp = split_shape_and_tags(raw_shp)

    tags_b = ""
    if isinstance(raw_shp_b, list):
        clean_raw_b = []
        for item in raw_shp_b:
            t_b, clean_item = split_shape_and_tags(item)
            if not tags_b and t_b:
                tags_b = t_b
            clean_raw_b.append(clean_item)
        raw_shp_b = clean_raw_b
    elif raw_shp_b:
        tags_b, raw_shp_b = split_shape_and_tags(raw_shp_b)

    raw_mode = mode if (mode is not None and str(mode).strip() != "") else kwargs.get("mode", "divide")
    mode_clean = str(raw_mode).strip().lower()
    is_union = "union" in mode_clean
    is_subpaths = "subpath" in mode_clean or "sub-path" in mode_clean

    default_anchor = "center" if is_union else "pieces"
    raw_anchor = anchor if (anchor is not None and str(anchor).strip() != "") else kwargs.get("anchor", default_anchor)
    anchor_clean = str(raw_anchor).strip().lower()
    fill_clean = str(fill_type if (fill_type is not None and str(fill_type).strip() != "") else kwargs.get("fill_type", "evenodd")).strip().lower()
    order_val = str(order if (order is not None and str(order).strip() != "") else kwargs.get("order", "79")).strip()

    try:
        raw_idx = index_d if index_d is not None else (index_j if index_j is not None else kwargs.get("d_i", None))
        if raw_idx is None and isinstance(context, dict):
            raw_idx = context.get('d_i', 1)
        if raw_idx is None:
            raw_idx = 1
        idx_val = int(float(_eval_num_expr(raw_idx, context, 1)))
    except Exception:
        idx_val = 1

    clean_raw_val = clean_self_intersect if clean_self_intersect is not None else 1
    if isinstance(clean_raw_val, str):
        auto_clean = clean_raw_val.strip().lower() not in ("0", "false", "no", "")
    else:
        auto_clean = bool(clean_raw_val)

    _PIECE_ANCHORS = ("pieces", "relative", "relative2", "parent_org", "pos", "absolute")
    _SHAPE_ANCHORS = ("center", "origin", "relative", "absolute")

    if is_union:
        anchor_effective = anchor_clean if anchor_clean in _SHAPE_ANCHORS else "center"
        shapes_to_merge = []
        if isinstance(raw_shp, list):
            shapes_to_merge.extend(raw_shp)
        elif raw_shp:
            shapes_to_merge.append(raw_shp)

        if isinstance(raw_shp_b, list):
            shapes_to_merge.extend(raw_shp_b)
        elif raw_shp_b:
            shapes_to_merge.append(raw_shp_b)

        global_bbox = get_drawing_bbox(shapes_to_merge)
        merged = ClipperEngine.merge_multiple_shapes(shapes_to_merge, fill_rule=fill_clean)
        anchored_merged = apply_geometric_anchor(merged, anchor=anchor_effective, context=context, ref_bbox=global_bbox) if merged else ""
        final_tags = tags_prefix if tags_prefix else tags_b
        res = (final_tags + anchored_merged) if final_tags else anchored_merged
        if kwargs.get("return_all_pieces", False) or kwargs.get("return_list", False):
            return [res] if res else []
        return res

    if not raw_shp:
        return [] if (kwargs.get("return_all_pieces", False) or kwargs.get("return_list", False)) else ""

    anchor_effective = anchor_clean if anchor_clean in _PIECE_ANCHORS else "pieces"
    parent_x, parent_y = resolve_unit_origin(context)
    pos_tuple = (round(parent_x, 4), round(parent_y, 4))

    raw_shp_key = tuple(raw_shp) if isinstance(raw_shp, list) else str(raw_shp)
    cache_mode_tag = "subpaths" if is_subpaths else "divide"
    cache_key = (
        cache_mode_tag,
        raw_shp_key,
        fill_clean if not is_subpaths else None,
        auto_clean if not is_subpaths else None,
        order_val,
        anchor_effective,
        pos_tuple if anchor_effective == "absolute" else None,
    )
    cached_entry = _SHAPE_DIVIDE_ISLANDS_CACHE.get(cache_key)
    if cached_entry is not None:
        _SHAPE_DIVIDE_ISLANDS_CACHE.move_to_end(cache_key)
        anchored_pieces, piece_meta = cached_entry
    else:
        if is_subpaths:
            pieces = ClipperEngine.decompose_shape_subpaths(raw_shp, bbox_mode="marco", order=order_val)
        else:
            pieces = ClipperEngine.decompose_shape_islands(
                raw_shp,
                fill_rule=fill_clean,
                bbox_mode="marco",
                clean_self_intersect=auto_clean,
                order=order_val,
            )
        if not pieces:
            return [] if (kwargs.get("return_all_pieces", False) or kwargs.get("return_list", False)) else ""

        anchored_pieces = []
        piece_meta = []
        for p in pieces:
            p_bx = get_drawing_bbox(p)
            if p_bx:
                p_cx = (p_bx[0] + p_bx[2]) * 0.5
                p_cy = (p_bx[1] + p_bx[3]) * 0.5
            else:
                p_cx, p_cy = 0.0, 0.0

            anc_res = resolve_piece_anchor(
                p,
                piece_cx=p_cx,
                piece_cy=p_cy,
                parent_x=parent_x,
                parent_y=parent_y,
                anchor=anchor_effective,
                context=None,
            )
            anchored_pieces.append(anc_res["formatted_code"])
            piece_meta.append((p, p_cx, p_cy))

        _lru_cache_put(_SHAPE_DIVIDE_ISLANDS_CACHE, _SHAPE_DIVIDE_ISLANDS_MAX_CACHE, cache_key, (anchored_pieces, piece_meta))

    if kwargs.get("return_all_pieces", False) or kwargs.get("return_list", False):
        if tags_prefix:
            return [(tags_prefix + p) for p in anchored_pieces]
        return list(anchored_pieces)

    target_idx = max(1, min(len(anchored_pieces), idx_val)) - 1
    if isinstance(context, dict) and target_idx < len(piece_meta):
        p_raw_piece, p_cx, p_cy = piece_meta[target_idx]
        resolve_piece_anchor(
            p_raw_piece,
            piece_cx=p_cx,
            piece_cy=p_cy,
            parent_x=parent_x,
            parent_y=parent_y,
            anchor=anchor_effective,
            context=context,
        )
        context["d_x"] = float(round(parent_x + p_cx, 3))
        context["d_y"] = float(round(parent_y + p_cy, 3))

    target_piece = anchored_pieces[target_idx]
    return (tags_prefix + target_piece) if tags_prefix else target_piece


NODE_REGISTRY["Shape/Union & Divide"] = shape_union_divide_node
NODE_REGISTRY["Union & Divide"] = shape_union_divide_node


@pyxis_node("Shape", "Clipper", ["Shape A", "Shape B", "Mode", "Delta (px)", "Subj Fill", "Clip Fill", "Join Mode", "End Mode", "Miter Limit", "Post-Offset", "Clean Dist", "Anchor"])
def shape_clipper_node(
    context,
    shape_a="",
    shape_b="",
    mode="difference",
    delta=0.0,
    subj_fill="evenodd",
    clip_fill="evenodd",
    join_type="round",
    end_type="closed_polygon",
    miter_limit=2.0,
    post_offset="",
    clean_dist=0.0,
    strictly_simple=0,
    reverse_subj=0,
    reverse_clip=0,
    anchor="relative",
    out_mode="shape",
    scale=10000.0,
    arc_tolerance=0.25,
    **kwargs
):
    """
    Dedicated advanced 2D vector boolean, morphological offset, and Minkowski engine.

    Interfaces with Clipper2 via fixed-point coordinate scaling (default 10,000x),
    supporting constructive solid geometry (CSG), polygon inflation/deflation,
    independent winding fill rules, and ASS \\clip/\\iclip tag compilation.

    Operational modes:
    - 'difference': Boolean subtraction of clip shape B from subject shape A (A \\ B).
    - 'intersection': Boolean mutual overlap between shape A and shape B (A ∩ B).
    - 'union': Boolean merge combining areas of shape A and shape B (A ∪ B).
    - 'xor': Boolean symmetric difference omitting mutual overlaps ((A ∪ B) \\ (A ∩ B)).
    - 'offset': Perimeter dilation (delta > 0) or deflation (delta < 0) on shape A.
    - 'minkowski_sum': Sweeps kernel pattern shape B along the trajectory of shape A (A ⊕ B).
    - 'minkowski_diff': Morphological erosion using kernel pattern shape B (A ⊖ B).

    Args:
        context (dict): Node evaluation context containing active line/syllable metrics.
        shape_a (str | Any): Primary subject ASS vector drawing or text string.
        shape_b (str | Any): Secondary clipping mask, operator, or Minkowski kernel pattern.
        mode (str): Boolean/offset operation mode ('difference', 'intersection', 'union',
            'xor', 'offset', 'minkowski_sum', 'minkowski_diff').
        delta (float | str): Offset displacement distance in pixels for offset mode.
        subj_fill (str): Winding fill rule for subject A ('evenodd', 'nonzero', 'positive', 'negative').
        clip_fill (str): Winding fill rule for clip B ('evenodd', 'nonzero', 'positive', 'negative').
        join_type (str): Corner join style ('round', 'miter', 'square').
        end_type (str): Line end cap style ('closed_polygon', 'closed_line', 'open_round', 'open_square', 'open_butt').
        miter_limit (float | str): Miter corner truncation limit ratio (default 2.0).
        post_offset (float | str): Secondary dilation/erosion applied after boolean operation.
        clean_dist (float | str): Minimum vertex distance threshold for polygon simplification.
        strictly_simple (int | bool | str): Enforces strictly simple polygons (no self-tangencies).
        reverse_subj (int | bool | str): Reverses path winding order for subject shape A.
        reverse_clip (int | bool | str): Reverses path winding order for clip shape B.
        anchor (str): Spatial anchor reference ('center', 'origin', 'relative', 'absolute').
        out_mode (str): Output rendering format ('shape', 'clip' for ASS \\clip, 'iclip' for ASS \\iclip).
        scale (float): Internal Clipper2 fixed-point integer scaling multiplier (default 10000.0).
        arc_tolerance (float | str): Arc approximation tolerance for curved corners.
        **kwargs: Extended output flags ('return_all_pieces', 'return_list', 'return_bbox').

    Returns:
        str | list[str] | dict: Resulting ASS vector drawing, list of pieces, or bounding box dictionary.
    """
    from domain.clipper_engine import ClipperEngine
    from domain.node_engine import _eval_num_expr

    raw_a = resolve_shape_value(
        shape_a if (shape_a is not None and str(shape_a).strip() != "")
        else kwargs.get("shape", kwargs.get("shape_in", kwargs.get("subject", kwargs.get("shape_1", "")))),
        context
    )
    if not raw_a or str(raw_a).strip() == "":
        unit = context.get('active_unit') if isinstance(context, dict) else (context.get('syl') if isinstance(context, dict) else None)
        line = context.get('active_line') if isinstance(context, dict) else (context.get('line') if isinstance(context, dict) else None)
        if unit:
            raw_a = getattr(unit, 'text_stripped', getattr(unit, 'text', ''))
        elif line:
            raw_a = getattr(line, 'text_stripped', getattr(line, 'text', ''))

    raw_b = resolve_shape_value(
        shape_b if (shape_b is not None and str(shape_b).strip() != "")
        else kwargs.get("clip_shape", kwargs.get("pattern", kwargs.get("shape_2", ""))),
        context
    )

    tags_a, clean_a = split_shape_and_tags(raw_a)
    tags_b, clean_b = split_shape_and_tags(raw_b)

    raw_mode = mode if (mode is not None and str(mode).strip() != "") else kwargs.get("modo", "difference")
    mode_clean = str(raw_mode).strip().lower()

    raw_delta = delta if delta is not None else kwargs.get("d", kwargs.get("width", 0.0))
    try:
        delta_val = float(_eval_num_expr(raw_delta, context, 0.0))
    except Exception:
        delta_val = 0.0

    raw_post_offset = post_offset if (post_offset is not None and str(post_offset).strip() != "") else kwargs.get("post_offset", kwargs.get("post_delta", kwargs.get("post_desfase", "")))
    try:
        post_offset_val = float(_eval_num_expr(raw_post_offset, context, 0.0)) if str(raw_post_offset).strip() != "" else 0.0
    except Exception:
        post_offset_val = 0.0

    raw_miter = miter_limit if miter_limit is not None else kwargs.get("miter", 2.0)
    try:
        miter_val = float(_eval_num_expr(raw_miter, context, 2.0))
    except Exception:
        miter_val = 2.0

    raw_clean = clean_dist if clean_dist is not None else kwargs.get("clean", 0.0)
    try:
        clean_val = float(_eval_num_expr(raw_clean, context, 0.0))
    except Exception:
        clean_val = 0.0

    raw_arc = arc_tolerance if arc_tolerance is not None else kwargs.get("arc", 0.25)
    try:
        arc_val = float(_eval_num_expr(raw_arc, context, 0.25))
    except Exception:
        arc_val = 0.25

    raw_simple = strictly_simple if strictly_simple is not None else kwargs.get("simple", 0)
    is_simple = bool(int(float(_eval_num_expr(raw_simple, context, 0)))) if str(raw_simple).strip() != "" else False

    raw_rev_s = reverse_subj if reverse_subj is not None else kwargs.get("rev_subj", 0)
    is_rev_s = bool(int(float(_eval_num_expr(raw_rev_s, context, 0)))) if str(raw_rev_s).strip() != "" else False

    raw_rev_c = reverse_clip if reverse_clip is not None else kwargs.get("rev_clip", 0)
    is_rev_c = bool(int(float(_eval_num_expr(raw_rev_c, context, 0)))) if str(raw_rev_c).strip() != "" else False

    raw_anchor = anchor if (anchor is not None and str(anchor).strip() != "") else kwargs.get("anchor", "relative")
    anchor_clean = str(raw_anchor).strip().lower()

    raw_out = out_mode if (out_mode is not None and str(out_mode).strip() != "") else kwargs.get("out_mode", "shape")
    out_mode_clean = str(raw_out).strip().lower()

    raw_scale = scale if scale is not None else 10000.0
    try:
        scale_val = float(raw_scale)
    except Exception:
        scale_val = 10000.0

    subj_fill_str = str(subj_fill if subj_fill is not None else "evenodd").strip().lower()
    clip_fill_str = str(clip_fill if clip_fill is not None else "evenodd").strip().lower()
    join_type_str = str(join_type if join_type is not None else "round").strip().lower()
    end_type_str = str(end_type if end_type is not None else "closed_polygon").strip().lower()

    combined_res, pieces_list = ClipperEngine.execute_clipper_advanced(
        subject_shape=clean_a,
        clip_shape=clean_b,
        mode=mode_clean,
        delta=delta_val,
        post_offset=post_offset_val,
        subj_fill=subj_fill_str,
        clip_fill=clip_fill_str,
        join_type=join_type_str,
        end_type=end_type_str,
        miter_limit=miter_val,
        arc_tolerance=arc_val,
        clean_dist=clean_val,
        strictly_simple=is_simple,
        reverse_subj=is_rev_s,
        reverse_clip=is_rev_c,
        scale=scale_val
    )

    if not combined_res:
        if kwargs.get("return_all_pieces", False) or kwargs.get("return_list", False):
            return []
        if kwargs.get("return_bbox", False):
            return {"x1": 0.0, "y1": 0.0, "x2": 0.0, "y2": 0.0, "cx": 0.0, "cy": 0.0, "w": 0.0, "h": 0.0}
        return ""

    ref_bbox = get_drawing_bbox([clean_a, clean_b]) if (clean_a or clean_b) else None
    anchored_combined = apply_geometric_anchor(combined_res, anchor=anchor_clean, context=context, ref_bbox=ref_bbox)
    anchored_pieces = [apply_geometric_anchor(p, anchor=anchor_clean, context=context, ref_bbox=ref_bbox) for p in pieces_list]

    final_tags = tags_a if tags_a else tags_b

    if kwargs.get("return_all_pieces", False) or kwargs.get("return_list", False):
        if final_tags:
            return [(final_tags + p) for p in anchored_pieces]
        return anchored_pieces

    if kwargs.get("return_bbox", False):
        return ClipperEngine.calc_bbox_raw(anchored_combined)

    if "clip" in out_mode_clean:
        clip_geom = anchored_combined
        if anchor_clean not in ("absolute", "abs"):
            parent_x, parent_y = resolve_unit_origin(context)
            clip_geom = ClipperEngine.transform_shape(anchored_combined, mode="Offset", offset_x=parent_x, offset_y=parent_y)
        return ClipperEngine.format_clip_tag(clip_geom, is_iclip=("iclip" in out_mode_clean), braces=False)

    if final_tags:
        return final_tags + anchored_combined
    return anchored_combined


NODE_REGISTRY["Shape/Clipper"] = shape_clipper_node
NODE_REGISTRY["Clipper"] = shape_clipper_node


_REVEAL_SUBJECT_CACHE = OrderedDict()
_REVEAL_SUBJECT_CACHE_MAX = 128
_ADDITIVE_REVEAL_MODES = frozenset({"ink_drops", "noise_dissolve", "halftone", "blocks", "voronoi", "brush_path"})
_SMOOTH_EDGE_STYLES = frozenset({"wave", "jagged", "brush", "burn"})


def shape_reveal_node(
    context=None,
    shape="",
    progress=1.0,
    mode="wipe",
    angle=0.0,
    edge_style="clean",
    amplitude=12.0,
    frequency=0.08,
    subdivs=0,
    seed=1,
    order="normal",
    anchor="center",
    out_mode="clip",
    action="draw",
    path_mode="onepath",
    subpath_offset=0.0,
    guide_path="",
    iris_shape="",
    slats=6,
    stagger=0.35,
    drops=8,
    cols=12,
    rows=8,
    bias=0.4,
    dot_shape="circle",
    cells=24,
    brush_width=24,
    island_mode="step",
    output_slot=None,
    need_mask=True,
    need_edge=True,
    **kwargs,
):
    """Evaluate the stateless Shape/Reveal node for progressive filled-shape reveals.

    Generates a reveal mask polygon and an active-front edge polyline in subject-shape
    coordinate space via ``domain.reveal_engines.generate_reveal_mask``, then projects
    all three outputs (``Output``, ``Mask Shape``, ``Edge Path``) into the canonical
    geometric anchor frame (``center``, ``origin``, ``relative``, ``absolute``).

    Args:
        context: Active DAG evaluation context dictionary.
        shape: Source ASSDraw geometry, ``shape.<name>`` preset, or text string.
        progress: Normalized progress in ``[0.0, 1.0]`` (Type A expression).
        mode: Canonical reveal engine identifier (default: ``"wipe"``).
        angle: Directional sweep angle in degrees.
        edge_style: Edge profile identifier (``clean``, ``wave``, ``zigzag``, ``jagged``,
            ``brush``, ``burn``, ``pixel_steps``).
        amplitude: Edge pattern size / displacement in pixels.
        frequency: Spatial frequency along the reveal front.
        subdivs: Subdivision count along the active front.
        seed: Deterministic integer seed for organic/stochastic profiles.
        order: Contextual order enum for the active engine.
        anchor: Geometric anchor (``center``, ``origin``, ``relative``, ``absolute``).
        out_mode: Output emission mode (``clip``, ``iclip``, ``shape``).
        action: Reveal direction (``draw`` = 0%->100%, ``erase`` = 100%->0%).
        guide_path: Optional guide path ASSDraw string for ``brush_path`` mode.
        iris_shape: Optional custom iris ASSDraw string for ``shaped_iris`` mode.
        slats: Number of strips for ``blinds`` mode.
        stagger: Strip delay stagger for ``blinds`` mode.
        drops: Drop count for ``ink_drops`` mode.
        cols: Grid columns for ``noise_dissolve``, ``halftone``, ``blocks``.
        rows: Grid rows for ``noise_dissolve``, ``halftone``, ``blocks``.
        bias: Directional gradient bias for ``noise_dissolve`` and ``halftone``.
        dot_shape: Dot primitive (``circle``, ``diamond``, ``square``) for ``halftone``.
        cells: Voronoi cell count for ``voronoi`` mode.
        brush_width: Stroke width in pixels for ``brush_path`` mode.
        island_mode: Island progression mode (``step`` or ``progressive``) for ``islands``.
        output_slot: Optional output index (0=Output, 1=Mask Shape, 2=Edge Path).
        **kwargs: Additional ignored keyword arguments.

    Returns:
        tuple[str, str, str] | str: ``(output_str, mask_shape_str, edge_path_str)``,
        or the single indexed string when ``output_slot`` is specified.
    """
    from domain.clipper_engine import ClipperEngine
    from domain.engine.context import _eval_num_expr
    from domain.reveal_engines import (
        REVEAL_ANCHORS,
        generate_reveal_mask,
        polys_to_assdraw,
    )

    def _empty_result():
        if output_slot is not None:
            return ""
        return ("", "", "")

    raw_shape = resolve_shape_value(shape, context)
    if not raw_shape or not str(raw_shape).strip():
        return _empty_result()

    source_tags, clean_shape = split_shape_and_tags(raw_shape)
    if not clean_shape:
        return _empty_result()

    subj_entry = _REVEAL_SUBJECT_CACHE.get(clean_shape)
    if subj_entry is not None:
        _REVEAL_SUBJECT_CACHE.move_to_end(clean_shape)
        ref_bbox = subj_entry["bbox"]
    else:
        ref_bbox = get_drawing_bbox(clean_shape)
        if ref_bbox is None:
            return _empty_result()
        subj_entry = {"bbox": ref_bbox, "subj_paths": None}
        _REVEAL_SUBJECT_CACHE[clean_shape] = subj_entry
        if len(_REVEAL_SUBJECT_CACHE) > _REVEAL_SUBJECT_CACHE_MAX:
            _REVEAL_SUBJECT_CACHE.popitem(last=False)

    def _safe_float(val, default):
        if val is None or str(val).strip() == "":
            return float(default)
        try:
            return float(val)
        except Exception:
            return float(_eval_num_expr(val, context, default=float(default)))

    def _safe_int(val, default):
        return int(round(_safe_float(val, default)))

    prog_val = max(0.0, min(1.0, _safe_float(progress, 1.0)))
    angle_val = _safe_float(angle, 0.0)
    amp_val = _safe_float(amplitude, 12.0)
    freq_val = _safe_float(frequency, 0.08)
    subdivs_val = max(0, _safe_int(subdivs, 0))
    seed_val = _safe_int(seed, 1)

    mode_clean = str(mode or "wipe").strip().lower()
    edge_clean = str(edge_style or "clean").strip().lower()
    order_clean = str(order or "normal").strip().lower()
    anchor_clean = str(anchor or "center").strip().lower()
    if anchor_clean not in REVEAL_ANCHORS:
        anchor_clean = "center"
    out_mode_clean = str(out_mode or "clip").strip().lower()
    action_clean = str(action or "draw").strip().lower()
    path_mode_clean = str(path_mode or "onepath").strip().lower()
    if path_mode_clean not in ("onepath", "subpaths"):
        path_mode_clean = "onepath"
    subpath_offset_val = _safe_float(subpath_offset, 0.0)
    dot_shape_clean = str(dot_shape or "circle").strip().lower()
    t_eff = (1.0 - prog_val) if action_clean == "erase" else prog_val

    raw_iris_input = str(iris_shape or "").strip()
    resolved_iris = ""
    if raw_iris_input and mode_clean == "shaped_iris":
        _ri = resolve_shape_value(raw_iris_input, context)
        if _ri:
            _, resolved_iris = split_shape_and_tags(_ri)

    raw_guide_input = str(guide_path or "").strip()
    resolved_guide = ""
    if raw_guide_input and mode_clean == "brush_path":
        _rg = resolve_shape_value(raw_guide_input, context)
        if _rg:
            _, resolved_guide = split_shape_and_tags(_rg)

    is_subpaths = (path_mode_clean == "subpaths")
    skip_union = bool(
        is_subpaths
        or (
            out_mode_clean == "shape"
            and edge_clean == "clean"
            and not need_mask
            and not need_edge
            and mode_clean in _ADDITIVE_REVEAL_MODES
        )
    )

    mask_polys, edge_paths = generate_reveal_mask(
        mode=mode_clean,
        bbox=ref_bbox,
        progress=prog_val,
        action=action_clean,
        angle=angle_val,
        edge_style=edge_clean,
        amplitude=amp_val,
        frequency=freq_val,
        subdivs=subdivs_val,
        seed=seed_val,
        order=order_clean,
        slats=max(1, _safe_int(slats, 6)),
        stagger=_safe_float(stagger, 0.35),
        drops=max(1, _safe_int(drops, 8)),
        cols=max(1, _safe_int(cols, 12)),
        rows=max(1, _safe_int(rows, 8)),
        bias=_safe_float(bias, 0.4),
        dot_shape=dot_shape_clean,
        cells=max(1, _safe_int(cells, 24)),
        brush_width=_safe_float(brush_width, 24.0),
        island_mode=str(island_mode or "step").strip().lower(),
        guide_path=resolved_guide,
        iris_shape=resolved_iris,
        clean_shape=clean_shape,
        skip_union=skip_union,
        subpath_offset=subpath_offset_val if is_subpaths else None,
    )

    # Direct anchor translation offset (avoids string parse/tokenize round-trips)
    min_x, min_y, max_x, max_y = (
        float(ref_bbox[0]), float(ref_bbox[1]), float(ref_bbox[2]), float(ref_bbox[3])
    )
    pos_x, pos_y = resolve_unit_origin(context)
    if anchor_clean == "origin":
        anchor_dx, anchor_dy = -min_x, -min_y
    elif anchor_clean == "absolute":
        anchor_dx, anchor_dy = pos_x, pos_y
    elif anchor_clean == "relative":
        anchor_dx, anchor_dy = 0.0, 0.0
    else:  # "center"
        anchor_dx, anchor_dy = -0.5 * (min_x + max_x), -0.5 * (min_y + max_y)

    # Emit cubic Bezier curves by default (subdivs == 0) for curved reveal profiles
    use_bezier = False
    if subdivs_val <= 0:
        if mode_clean in ("radial", "clock"):
            use_bezier = edge_clean not in ("zigzag", "pixel_steps")
        elif mode_clean in ("ink_drops", "brush_path"):
            use_bezier = edge_clean not in ("zigzag", "pixel_steps")
        elif mode_clean == "halftone":
            use_bezier = (dot_shape_clean == "circle" and edge_clean not in ("zigzag", "pixel_steps")) or (
                edge_clean in _SMOOTH_EDGE_STYLES
            )
        elif mode_clean == "islands":
            use_bezier = str(island_mode or "step").strip().lower() == "progressive" and edge_clean in _SMOOTH_EDGE_STYLES
        else:
            use_bezier = edge_clean in _SMOOTH_EDGE_STYLES

    anchored_mask = (
        polys_to_assdraw(mask_polys, close=True, use_bezier=use_bezier, offset_x=anchor_dx, offset_y=anchor_dy)
        if (need_mask and mask_polys)
        else ""
    )
    anchored_edge = (
        polys_to_assdraw(edge_paths, close=False, use_bezier=use_bezier, offset_x=anchor_dx, offset_y=anchor_dy)
        if (need_edge and edge_paths)
        else ""
    )

    if out_mode_clean == "shape":
        if t_eff <= 0.0 or not mask_polys:
            output_str = ""
        elif t_eff >= 1.0 and not is_subpaths:
            anchored_full = apply_geometric_anchor(
                clean_shape, anchor=anchor_clean, context=context, ref_bbox=ref_bbox
            )
            output_str = (source_tags + anchored_full) if source_tags else anchored_full
        else:
            import pyclipper

            scale = 10000.0
            inv_scale = 1.0 / scale
            subj_paths = subj_entry["subj_paths"]
            if subj_paths is None:
                subj_contours = ClipperEngine.parse_assdraw(clean_shape)
                subj_paths = ClipperEngine.clean_subject_paths(subj_contours, scale=scale) if subj_contours else []
                subj_entry["subj_paths"] = subj_paths

            clip_paths = []
            for poly in mask_polys:
                if poly and len(poly) >= 3:
                    ip = [(int(round(px * scale)), int(round(py * scale))) for px, py in poly]
                    if len(ip) >= 3 and abs(pyclipper.Area(ip)) >= 1.0:
                        clip_paths.append(ip)

            if subj_paths and clip_paths:
                cut_polys = []
                if is_subpaths:
                    # Intersect each mask polygon independently so overlapping subpaths emit separate m commands
                    for cp in clip_paths:
                        pc = pyclipper.Pyclipper()
                        pc.AddPaths(subj_paths, pyclipper.PT_SUBJECT, True)
                        pc.AddPath(cp, pyclipper.PT_CLIP, True)
                        sol = pc.Execute(pyclipper.CT_INTERSECTION, pyclipper.PFT_EVENODD, pyclipper.PFT_NONZERO)
                        if sol:
                            for path in sol:
                                if len(path) >= 3:
                                    cut_polys.append([(pt[0] * inv_scale, pt[1] * inv_scale) for pt in path])
                else:
                    pc = pyclipper.Pyclipper()
                    pc.AddPaths(subj_paths, pyclipper.PT_SUBJECT, True)
                    pc.AddPaths(clip_paths, pyclipper.PT_CLIP, True)
                    clip_fill = pyclipper.PFT_NONZERO if skip_union else pyclipper.PFT_EVENODD
                    sol = pc.Execute(pyclipper.CT_INTERSECTION, pyclipper.PFT_EVENODD, clip_fill)
                    if sol:
                        cut_polys = [
                            [(pt[0] * inv_scale, pt[1] * inv_scale) for pt in path]
                            for path in sol
                            if len(path) >= 3
                        ]
                if cut_polys:
                    anchored_cut = polys_to_assdraw(
                        cut_polys, close=True, use_bezier=False, offset_x=anchor_dx, offset_y=anchor_dy
                    )
                    output_str = (source_tags + anchored_cut) if (source_tags and anchored_cut) else anchored_cut
                else:
                    output_str = ""
            else:
                output_str = ""
    else:
        is_iclip = out_mode_clean == "iclip"
        if t_eff <= 0.0 or not mask_polys:
            output_str = "\\iclip(0,0,0,0)" if is_iclip else "\\clip(0,0,0,0)"
        else:
            clip_dx = anchor_dx if anchor_clean == "absolute" else (anchor_dx + pos_x)
            clip_dy = anchor_dy if anchor_clean == "absolute" else (anchor_dy + pos_y)
            clip_geom = polys_to_assdraw(
                mask_polys, close=True, use_bezier=use_bezier, offset_x=clip_dx, offset_y=clip_dy
            )
            if not clip_geom:
                output_str = "\\iclip(0,0,0,0)" if is_iclip else "\\clip(0,0,0,0)"
            else:
                output_str = ClipperEngine.format_clip_tag(clip_geom, is_iclip=is_iclip, braces=False)

    res = (output_str, anchored_mask, anchored_edge)
    if output_slot is not None:
        idx = int(output_slot)
        if 0 <= idx < len(res):
            return res[idx]
        return res[0]
    return res


NODE_REGISTRY["Shape/Reveal"] = shape_reveal_node


