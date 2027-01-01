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

"""
Module: particle_nodes.py
Architectural Role: Vector Contour and Raster Image Particle Emission Engine.

This module provides the core particle generation and spatial distribution algorithms
for subtitle VFX in Pyxis Effector:
    - Text/Vector Particle Emission (`particle_text_node`): Discretises font outlines
      or ASSdraw paths into particles along boundary perimeters or internal grid tessellations.
    - Image Raster Particle Sampling (`particle_image_node`): Samples RGBA pixels from
      static or animated image frames (PNG, JPG, WEBP, GIF), converting colour values
      into ASS colour tags (`&HBBGGRR&`) and opacity channels (`&HAA&`).
    - Numpad Spatial Sorting (`sort_particles`): High-performance vectorised C-level
      ordering using NumPy lexicographical and radial angle transforms.
    - In-Memory LRU Caching: Maintains global bounded caches for sampled points and
      raster frames to optimise multi-pass rendering performance.

Upstream Dependencies:
    - font_vector_engine.py: FontVectorEngine for rasterising font glyphs to ASSdraw paths.
    - clipper_engine.py: ClipperEngine for parsing ASSdraw commands into polygon contours.
    - gpu_engine.py: GPUManager for hardware-accelerated 2D affine point transformations.
    - img_tracer_engine.py: Helper functions for animated GIF frame extraction.

Downstream Callers:
    - node_engine.GraphEngine: Invokes `particle_text_node` for 'Functions/Particles'
      and `particle_image_node` for 'Functions/IMG to pixels'.
"""

import os
import re
import math
import numpy as np
from infrastructure.font_vector_engine import FontVectorEngine
from domain.clipper_engine import ClipperEngine
try:
    from domain.nodes.shape_nodes import resolve_shape_value
except (ImportError, ModuleNotFoundError):
    try:
        import importlib
        _mod = importlib.import_module("nodes.shape_nodes")
        resolve_shape_value = getattr(_mod, "resolve_shape_value", None)
    except Exception:
        resolve_shape_value = None

from collections import OrderedDict

_GLOBAL_PARTICLE_PTS_CACHE = OrderedDict()
_GLOBAL_PARTICLE_IMG_CACHE = OrderedDict()
_MAX_PARTICLE_CACHE = 512

def clear_particle_caches():
    """
    Clears all in-memory LRU point and image particle caches.

    Invoked between timeline render passes or upon project reloading to release
    cached coordinate buffers and prevent memory bloat.
    """
    _GLOBAL_PARTICLE_PTS_CACHE.clear()
    _GLOBAL_PARTICLE_IMG_CACHE.clear()


_ASS_COLOR_CACHE = {}

def rgb_to_ass_color(r, g, b):
    """
    Converts 8-bit RGB colour components to an ASS hexadecimal literal (&HBBGGRR&).

    Utilises a bounded global lookup cache to avoid repetitive string formatting
    for identical RGB triplets during dense pixel iterations.

    Args:
        r (int or float): Red channel intensity (0–255).
        g (int or float): Green channel intensity (0–255).
        b (int or float): Blue channel intensity (0–255).

    Returns:
        str: ASS-compatible colour string in BGR hexadecimal notation (e.g. '&HFFFFFF&').
    """
    rgb_key = (int(r), int(g), int(b))
    val = _ASS_COLOR_CACHE.get(rgb_key)
    if val is None:
        val = f"&H{rgb_key[2]:02X}{rgb_key[1]:02X}{rgb_key[0]:02X}&"
        if len(_ASS_COLOR_CACHE) < 65536:
            _ASS_COLOR_CACHE[rgb_key] = val
    return val


def _point_in_contour(x, y, poly):
    """
    Tests whether a 2D coordinate point (x, y) lies inside a closed polygon contour.

    Implements the Ray-Casting parity algorithm. Casts a horizontal semi-infinite ray
    towards positive infinity and counts boundary segment intersections.

    Args:
        x (float): Horizontal coordinate of the test point.
        y (float): Vertical coordinate of the test point.
        poly (list or np.ndarray): Sequence of (px, py) polygon vertices.

    Returns:
        bool: True if the point is strictly enclosed within the polygon; False otherwise.
    """
    n = len(poly)
    if n < 3:
        return False
    inside = False
    p1x, p1y = poly[0]
    for i in range(n + 1):
        p2x, p2y = poly[i % n]
        if y > min(p1y, p2y):
            if y <= max(p1y, p2y):
                if x <= max(p1x, p2x):
                    if p1y != p2y:
                        xinters = (y - p1y) * (p2x - p1x) / (p2y - p1y) + p1x
                    if p1x == p2x or x <= xinters:
                        inside = not inside
        p1x, p1y = p2x, p2y
    return inside


def sort_particles(items, order_code="79", get_xy=lambda item: (item[0], item[1])):
    """
    Sorts a collection of 2D particle coordinates according to canonical Numpad orders.

    Utilises vectorised NumPy lexicographical sorting (`np.lexsort`) and polar angle
    computations to achieve high performance across tens of thousands of coordinate points.

    Supported Canonical Order Codes:
        - Contour Trajectory: 'path' (preserves natural arc-length perimeter traversal without
          lexicographical disruption), 'path_inv' (reverses contour trajectory direction).
        - Numpad Directions: '79' (TL->BR), '97' (TR->BL), '13' (BL->TR), '31' (BR->TL),
          '71' (TL->BL by column), '17' (BL->TL by column), '93' (TR->BR by column),
          '39' (BR->TR by column).
        - Radial / Angular: '5' (centre outwards), '-5' (edges inwards), 'cw' (clockwise),
          'ccw' (counter-clockwise).
        - Stochastic: 'rand' / 'random' (in-place pseudo-random shuffling).

    Args:
        items (list or np.ndarray): Collection of particle items or coordinate rows.
        order_code (str): Canonical ordering enumeration code. Defaults to '79'.
        get_xy (Callable): Extraction function returning (x, y) tuple for each item.

    Returns:
        list or np.ndarray: Reordered particle collection matching input container type.
    """
    if items is None or len(items) == 0:
        return items

    order_str = str(order_code or "79").strip().lower()

    if order_str in ("path", "contour", "perimeter"):
        return list(items) if not isinstance(items, np.ndarray) else items.copy()

    if order_str in ("path_inv", "path_reverse", "contour_inv"):
        return list(reversed(items)) if not isinstance(items, np.ndarray) else items[::-1]

    if "rand" in order_str or "random" in order_str:
        items_copy = list(items)
        np.random.shuffle(items_copy)
        return items_copy

    try:
        if isinstance(items, np.ndarray):
            pts_arr = items[:, :2] if items.ndim == 2 else items
        else:
            pts_arr = np.array([get_xy(it) for it in items], dtype=np.float64)

        xs = pts_arr[:, 0]
        ys = pts_arr[:, 1]
    except Exception:
        return items

    if order_str == "5":
        cx, cy = np.mean(xs), np.mean(ys)
        dist_sq = (xs - cx)**2 + (ys - cy)**2
        indices = np.argsort(dist_sq)
    elif order_str in ["-5", "5_inv"]:
        cx, cy = np.mean(xs), np.mean(ys)
        dist_sq = (xs - cx)**2 + (ys - cy)**2
        indices = np.argsort(-dist_sq)
    elif order_str in ("cw", "clock", "clockwise"):
        cx, cy = np.mean(xs), np.mean(ys)
        angles = (np.degrees(np.arctan2(ys - cy, xs - cx)) + 90.0) % 360.0
        indices = np.argsort(angles)
    elif order_str in ("ccw", "counter", "counterclockwise"):
        cx, cy = np.mean(xs), np.mean(ys)
        angles = (360.0 - ((np.degrees(np.arctan2(ys - cy, xs - cx)) + 90.0) % 360.0)) % 360.0
        indices = np.argsort(angles)
    elif order_str == "13":
        indices = np.lexsort((xs, -ys))
    elif order_str == "97":
        indices = np.lexsort((-xs, ys))
    elif order_str == "31":
        indices = np.lexsort((-xs, -ys))
    elif order_str == "71":
        indices = np.lexsort((ys, xs))
    elif order_str == "17":
        indices = np.lexsort((-ys, xs))
    elif order_str == "93":
        indices = np.lexsort((ys, -xs))
    elif order_str == "39":
        indices = np.lexsort((-ys, -xs))
    else:
        indices = np.lexsort((xs, ys))

    if isinstance(items, list):
        return [items[i] for i in indices]
    elif isinstance(items, np.ndarray):
        return items[indices]
    return items


def redraw_and_close_assdraw(shape_str, redraw_dist=0.0, close_path=False):
    """
    Pre-closes vector contours (if close_path is True) and subdivides segments into
    small linear segments of maximum length `redraw_dist` (if redraw_dist > 0),
    transforming real cubic Bézier curves ('b') into polylines ('l').
    When redraw_dist <= 0, the original curve/line geometry is preserved without alteration.

    Args:
        shape_str (str): ASSdraw vector string.
        redraw_dist (float): Maximum segment length threshold for subdivision/polygonisation.
        close_path (bool): Whether unclosed contours should be explicitly closed.

    Returns:
        str: Transformed ASSdraw vector string.
    """
    if not shape_str or not str(shape_str).strip():
        return ""
    from domain.nodes.shape_nodes import parse_assdraw_segments, _eval_bezier_pt, _format_num
    contours = parse_assdraw_segments(str(shape_str).strip())
    if not contours:
        return shape_str

    is_close = bool(close_path)
    r_dist = float(redraw_dist)

    # 1. Pre-close contours if requested
    if is_close:
        for c in contours:
            segs = c.get('segments', [])
            if segs:
                last_seg = segs[-1]
                last_pt = last_seg['p1'] if last_seg['type'] == 'l' else last_seg['p3']
                start_pt = c['start']
                if math.hypot(last_pt[0] - start_pt[0], last_pt[1] - start_pt[1]) > 1e-4:
                    segs.append({
                        'type': 'l',
                        'p0': (last_pt[0], last_pt[1]),
                        'p1': (start_pt[0], start_pt[1])
                    })

    # 2. If redraw_dist <= 0, rebuild ASSdraw preserving closure if modified
    if r_dist <= 1e-5:
        if not is_close:
            return shape_str
        out_tokens = []
        for c in contours:
            out_tokens.append(f"m {_format_num(c['start'][0])} {_format_num(c['start'][1])}")
            for seg in c.get('segments', []):
                stype = seg.get('type', 'l')
                if stype == 'l':
                    p1 = seg['p1']
                    out_tokens.append(f"l {_format_num(p1[0])} {_format_num(p1[1])}")
                elif stype == 'b':
                    p1, p2, p3 = seg['p1'], seg['p2'], seg['p3']
                    out_tokens.append(f"b {_format_num(p1[0])} {_format_num(p1[1])} {_format_num(p2[0])} {_format_num(p2[1])} {_format_num(p3[0])} {_format_num(p3[1])}")
        return " ".join(out_tokens) + " "

    # 3. Subdivide lines and transform Bézier curves into linear mini-segments of max length r_dist
    out_tokens = []
    step_thresh = max(0.5, r_dist)

    for c in contours:
        start_pt = c.get('start', (0.0, 0.0))
        out_tokens.append(f"m {_format_num(start_pt[0])} {_format_num(start_pt[1])}")

        for seg in c.get('segments', []):
            stype = seg.get('type', 'l')
            if stype == 'l':
                p0 = seg['p0']
                p1 = seg['p1']
                length = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                if length > step_thresh:
                    n_parts = max(1, int(round(length / step_thresh)))
                    for k in range(1, n_parts + 1):
                        u = k / float(n_parts)
                        xk = p0[0] + u * (p1[0] - p0[0])
                        yk = p0[1] + u * (p1[1] - p0[1])
                        out_tokens.append(f"l {_format_num(xk)} {_format_num(yk)}")
                else:
                    out_tokens.append(f"l {_format_num(p1[0])} {_format_num(p1[1])}")

            elif stype in ('b', 'c'):
                p0, p1, p2, p3 = seg['p0'], seg['p1'], seg['p2'], seg['p3']
                sub_pts = [_eval_bezier_pt(p0, p1, p2, p3, s_idx / 16.0) for s_idx in range(17)]
                b_len = sum(math.hypot(sub_pts[i+1][0] - sub_pts[i][0], sub_pts[i+1][1] - sub_pts[i][1]) for i in range(16))
                n_poly = max(1, int(round(b_len / step_thresh)))
                for k in range(1, n_poly + 1):
                    u = k / float(n_poly)
                    bx, by = _eval_bezier_pt(p0, p1, p2, p3, u)
                    out_tokens.append(f"l {_format_num(bx)} {_format_num(by)}")

    return " ".join(out_tokens) + " "


def _polygon_area_abs(poly):
    """
    Computes the unsigned planar area of a polygon contour using the shoelace formula.

    Args:
        poly (np.ndarray or list): Sequence of (x, y) contour vertices.

    Returns:
        float: Absolute enclosed area in squared pixels (0.0 for degenerate contours).
    """
    if poly is None or len(poly) < 3:
        return 0.0
    arr = np.asarray(poly, dtype=np.float64)
    xs = arr[:, 0]
    ys = arr[:, 1]
    return float(0.5 * abs(np.dot(xs, np.roll(ys, -1)) - np.dot(ys, np.roll(xs, -1))))


def _filter_outer_contours(contours):
    """
    Filters out internal hole contours using exact point-in-contour containment
    with odd-even nesting parity.

    A contour enclosed inside an odd number of strictly larger contours is classified
    as a hole and removed, while islands nested inside holes (even nesting depth, such
    as a letter inside a frame) are preserved.

    Args:
        contours (list[np.ndarray]): List of polygon contours.

    Returns:
        list[np.ndarray]: Contours representing outer boundaries only.
    """
    if not contours or len(contours) <= 1:
        return list(contours) if contours else []

    meta = []
    for cnt in contours:
        arr = np.asarray(cnt, dtype=np.float64)
        c_min = np.min(arr, axis=0)
        c_max = np.max(arr, axis=0)
        area = _polygon_area_abs(arr)
        meta.append((cnt, arr, c_min, c_max, area))

    outer_contours = []
    for i, (cnt_i, arr_i, min_i, max_i, area_i) in enumerate(meta):
        if len(arr_i) == 0:
            continue
        # Sample up to 3 distributed vertices to avoid single-point boundary tangency
        n_i = len(arr_i)
        sample_indices = sorted(set((0, n_i // 3, (2 * n_i) // 3)))
        sample_pts = [arr_i[k] for k in sample_indices]

        containment_depth = 0
        for j, (_, arr_j, min_j, max_j, area_j) in enumerate(meta):
            if i == j or len(arr_j) < 3 or area_j <= area_i + 1e-6:
                continue
            # Fast bounding-box rejection before ray-casting test
            if min_i[0] < min_j[0] - 1e-6 or max_i[0] > max_j[0] + 1e-6:
                continue
            if min_i[1] < min_j[1] - 1e-6 or max_i[1] > max_j[1] + 1e-6:
                continue
            if any(_point_in_contour(pt[0], pt[1], arr_j) for pt in sample_pts):
                containment_depth += 1

        if containment_depth % 2 == 0:
            outer_contours.append(cnt_i)

    return outer_contours if outer_contours else list(contours)


def particle_text_node(context, shape="", particle_shape="", density=10.0, redraw_dist=0.0, seed=0, scale=1.0, mode="outline", order="79", anchor="pieces", close_path=False, outer_only=False):
    """
    Generates discrete particle coordinates from an ASSdraw vector shape or text outline.

    Samples points along continuous perimeter segments or inside polygon bounds,
    applying optional arc-length redraw subdivision (`redraw_dist`), optional hole
    filtering (`outer_only`) in outline mode, optional position randomisation when
    `seed > 0`, spatial ordering, canonical piece/particle anchor projection, and
    injecting loop counters (`p_i`, `p_n`, `p_max`) into the execution context.

    Args:
        context (dict or FxContext): Active iteration context containing line/unit metrics.
        shape (str): Inbound ASSdraw path or shape name. If empty, extracts from active text.
        particle_shape (str): Custom ASSdraw shape representing individual particle geometry.
        density (float or str): Step distance between sampled points in pixels.
        redraw_dist (float or str): Maximum segment length to subdivide curves into linear mini-segments (0 = original shape).
        seed (int or str): Deterministic RNG seed. When > 0, activates position randomisation (±0.5*density px); when <= 0, no randomisation.
        scale (float or str): Uniform scaling factor applied to coordinates.
        mode (str): Generation mode: 'outline' (perimeter) or 'inner_fill' (grid test).
        order (str): 2D spatial ordering or contour trajectory code (e.g. 'path', 'path_inv', '79', '5', 'cw', 'rand').
        anchor (str): Canonical anchor mode ('pieces', 'relative', 'parent_org', 'pos', 'absolute').
        close_path (bool or str): Whether unclosed vector contours should be pre-closed.
        outer_only (bool or str): When True in outline mode, excludes internal hole contours via odd-even containment parity.

    Returns:
        tuple[float, float, str, int]:
            - abs_x (float): Absolute horizontal screen coordinate for active particle index.
            - abs_y (float): Absolute vertical screen coordinate for active particle index.
            - p_shape_str (str): ASSdraw path of the resolved particle geometry.
            - total_pts (int): Total number of discrete particles generated.
    """
    from domain.node_engine import _eval_num_expr
    from domain.clipper_engine import ClipperEngine
    from domain.nodes.shape_nodes import resolve_shape_value, resolve_piece_anchor
    unit = context.get('active_unit') if isinstance(context, dict) else (context.get('syl') if isinstance(context, dict) else None)
    line = context.get('active_line') if isinstance(context, dict) else (context.get('line') if isinstance(context, dict) else None)
    
    shp_input = str(shape or "").strip()
    shp_val = ""

    if shp_input:
        if shp_input.lower().startswith("m ") or shp_input.lower().startswith("m-") or shp_input.lower().startswith("m0"):
            shp_val = shp_input
        else:
            shp_val = resolve_shape_value(shp_input, context)

    # Discard any inbound base trajectory/shape tags to prevent false text fallback
    try:
        from domain.nodes.shape_nodes import split_shape_and_tags
        _, pure_shp = split_shape_and_tags(shp_val)
        if pure_shp and (pure_shp.lower().startswith("m ") or pure_shp.lower().startswith("m-") or pure_shp.lower().startswith("m0")):
            shp_val = pure_shp
    except Exception:
        pass

    is_assdraw = bool(shp_val and (str(shp_val).strip().startswith("m ") or str(shp_val).strip().startswith("m-") or str(shp_val).strip().startswith("m0")))
    if not is_assdraw:
        from infrastructure.font_vector_engine import FontVectorEngine
        target_text = shp_input if shp_input else None
        shp_val = FontVectorEngine.from_context(text=target_text, context=context)
        if not shp_val or not (str(shp_val).strip().startswith("m ") or str(shp_val).strip().startswith("m-") or str(shp_val).strip().startswith("m0")):
            shp_val = "m 0 0 l 100 0 l 100 50 l 0 50"

    d_val = max(0.5, float(_eval_num_expr(density, context, 10.0)))
    r_val = max(0.0, float(_eval_num_expr(redraw_dist, context, 0.0)))
    s_val = int(_eval_num_expr(seed, context, 0.0))
    sc_val = float(_eval_num_expr(scale, context, 1.0))
    mode_clean = str(mode or "outline").strip().lower()

    if isinstance(close_path, (int, float, bool)):
        is_close = bool(close_path)
    else:
        try:
            is_close = str(close_path).strip().lower() in ("true", "1", "yes")
        except Exception:
            is_close = False

    if isinstance(outer_only, (int, float, bool)):
        is_outer_only = bool(outer_only)
    else:
        try:
            is_outer_only = str(outer_only).strip().lower() in ("true", "1", "yes")
        except Exception:
            is_outer_only = False

    # Discard unit/line ID if the input shape is explicit ASSDraw or a static preset/text
    # to allow high-performance particle cache sharing across syllables and lines.
    ctx_id = 0
    if not is_assdraw and not (shp_input and str(shp_input).strip()):
        ctx_id = id(unit) if unit else (id(line) if line else 0)

    cache_key = (ctx_id, shp_val, str(particle_shape or ""), d_val, r_val, s_val, sc_val, mode_clean, str(order), is_close, is_outer_only)
    if cache_key in _GLOBAL_PARTICLE_PTS_CACHE:
        sampled_pts = _GLOBAL_PARTICLE_PTS_CACHE[cache_key]
        _GLOBAL_PARTICLE_PTS_CACHE.move_to_end(cache_key)
    else:
        effective_shp = redraw_and_close_assdraw(shp_val, redraw_dist=r_val, close_path=is_close)
        contours = ClipperEngine.parse_assdraw(effective_shp)
        if not contours:
            contours = [np.array([[0,0], [100,0], [100,50], [0,50]], dtype=np.float64)]

        if s_val > 0:
            np.random.seed(abs(s_val) % 100000)
            jitter_mag = 0.5 * d_val
        else:
            jitter_mag = 0.0

        sampled_pts = []

        if "relleno" in mode_clean or "interior" in mode_clean or "fill" in mode_clean or "inner" in mode_clean:
            all_pts = np.vstack(contours)
            min_x, min_y = np.min(all_pts, axis=0)
            max_x, max_y = np.max(all_pts, axis=0)
            
            step_grid = max(1.0, d_val)
            x_ticks = np.arange(min_x, max_x + step_grid, step_grid)
            y_ticks = np.arange(min_y, max_y + step_grid, step_grid)
            
            cnt_bboxes = [(cnt, np.min(cnt, axis=0), np.max(cnt, axis=0)) for cnt in contours]
            
            for gy in y_ticks:
                for gx in x_ticks:
                    inside_count = 0
                    for cnt, c_min, c_max in cnt_bboxes:
                        if c_min[0] <= gx <= c_max[0] and c_min[1] <= gy <= c_max[1]:
                            if _point_in_contour(gx, gy, cnt):
                                inside_count += 1
                    if inside_count % 2 == 1:
                        pt = np.array([gx, gy], dtype=np.float64)
                        if jitter_mag > 0.0:
                            pt = pt + np.random.uniform(-jitter_mag, jitter_mag, size=2)
                        sampled_pts.append(pt * sc_val)
        else:
            outline_contours = _filter_outer_contours(contours) if is_outer_only else contours
            for cnt in outline_contours:
                if len(cnt) < 2:
                    continue
                
                is_closed_cnt = (np.linalg.norm(cnt[0] - cnt[-1]) <= 1e-5)
                if is_close and not is_closed_cnt:
                    pts = np.vstack([cnt, cnt[0:1]])
                else:
                    pts = cnt

                diffs = pts[1:] - pts[:-1]
                seg_dists = np.linalg.norm(diffs, axis=1)
                cum_dists = np.zeros(len(pts))
                cum_dists[1:] = np.cumsum(seg_dists)
                total_len = cum_dists[-1]

                if total_len < 1e-5:
                    continue

                step_d = max(0.5, d_val)
                targets = np.arange(0, total_len, step_d)
                
                num_segs = len(seg_dists)
                idx = 0
                for target in targets:
                    while idx < num_segs - 1 and cum_dists[idx + 1] < target:
                        idx += 1
                    seg_len = seg_dists[idx]
                    if seg_len < 1e-5:
                        pt = pts[idx]
                    else:
                        t = (target - cum_dists[idx]) / seg_len
                        pt = (1.0 - t) * pts[idx] + t * pts[idx + 1]
                    
                    if jitter_mag > 0.0:
                        pt = pt + np.random.uniform(-jitter_mag, jitter_mag, size=2)
                    sampled_pts.append(pt * sc_val)

        if not sampled_pts:
            sampled_pts = [np.array([0.0, 0.0])]

        sampled_pts = sort_particles(sampled_pts, order_code=order, get_xy=lambda pt: (pt[0], pt[1]))
        if len(_GLOBAL_PARTICLE_PTS_CACHE) >= _MAX_PARTICLE_CACHE:
            _GLOBAL_PARTICLE_PTS_CACHE.popitem(last=False)
        _GLOBAL_PARTICLE_PTS_CACHE[cache_key] = sampled_pts

    total_pts = len(sampled_pts)
    if isinstance(context, dict):
        context['p_n'] = total_pts
        context['p_max'] = total_pts
        context['particle_n'] = total_pts
        context['particle_max'] = total_pts
        context['tp_n'] = total_pts
        context['tp_max'] = total_pts
        context['text_p_n'] = total_pts
        context['text_p_max'] = total_pts
        context['tp_loop_count'] = total_pts
        context['maxloop'] = total_pts

    from domain.nodes.shape_nodes import resolve_unit_origin
    parent_x, parent_y = resolve_unit_origin(context)

    tp_val = int(context.get('tp_i', context.get('p_i', context.get('text_p_i', context.get('fx_i', context.get('i', context.get('j', 1))))))) if isinstance(context, dict) else 1
    idx = max(0, min(tp_val - 1, total_pts - 1))
    pt = sampled_pts[idx]

    p_shape_clean = str(particle_shape or "").strip()
    if p_shape_clean:
        p_shape_str = resolve_shape_value(p_shape_clean, context)
    else:
        p_shape_str = "m 0 0 l 2 0 l 2 2 l 0 2"

    try:
        from domain.nodes.shape_nodes import split_shape_and_tags
        _, pure_p_shape = split_shape_and_tags(p_shape_str)
        if pure_p_shape and (pure_p_shape.lower().startswith("m ") or pure_p_shape.lower().startswith("m-") or pure_p_shape.lower().startswith("m0")):
            p_shape_str = pure_p_shape
    except Exception:
        pass

    if not p_shape_str or not (str(p_shape_str).strip().startswith("m ") or str(p_shape_str).strip().startswith("m-") or str(p_shape_str).strip().startswith("m0")):
        p_shape_str = "m 0 0 l 2 0 l 2 2 l 0 2"

    cx = float(pt[0])
    cy = float(pt[1])

    anc_res = resolve_piece_anchor(
        piece_code="",
        piece_cx=cx,
        piece_cy=cy,
        parent_x=parent_x,
        parent_y=parent_y,
        anchor=anchor,
        context=context
    )

    anchor_str = str(anchor or "pieces").strip().lower()
    if anchor_str == "absolute":
        final_p_shape = ClipperEngine.transform_shape(p_shape_str, mode="Offset", offset_x=parent_x + cx, offset_y=parent_y + cy)
    else:
        final_p_shape = p_shape_str

    abs_x = round(anc_res['pos_x'], 2)
    abs_y = round(anc_res['pos_y'], 2)

    if isinstance(context, dict):
        context['p_i'] = tp_val
        context['particle_i'] = tp_val
        context['tp_i'] = tp_val
        context['text_p_i'] = tp_val
        context['x'] = abs_x
        context['y'] = abs_y
        context['fx_pos_x'] = abs_x
        context['fx_pos_y'] = abs_y
        context['pos_x'] = abs_x
        context['pos_y'] = abs_y

    return abs_x, abs_y, final_p_shape, total_pts


from domain.decorators import pyxis_node, NODE_REGISTRY

@pyxis_node("Functions", "IMG to pixels", ["Image Path", "Particle", "Frame", "Step", "Alpha", "Scale", "Anchor", "Order"])
def particle_image_node(context, image_path="", particle_shape="", frame="1", step=2, alpha_threshold=128, scale=1.0, anchor="center", order="79", frame_idx=None, **kwargs):
    """
    Samples image raster files into colourised ASS particles with hardware acceleration.

    Parses static images (PNG, JPG, WEBP) or animated GIF frames, extracts pixel coordinates
    meeting alpha thresholds, sorts them using 2D spatial matrices, and formats ASS colour tags.

    Args:
        context (dict or FxContext): Active iteration context holding line and layout metrics.
        image_path (str): File system path to the target image or animated GIF.
        particle_shape (str): Custom ASSdraw geometry used as the pixel particle glyph.
        frame (str or int): 1-based frame index for animated image sources.
        step (int or str): Pixel sampling stride (e.g. 2 samples every second pixel).
        alpha_threshold (int or str): Opacity threshold (0–255) beneath which pixels are discarded.
        scale (float or str): Spatial scaling factor applied to image dimensions.
        anchor (str): Origin alignment mode ('center', 'topleft', 'topright', 'bottomleft', 'bottomright').
        order (str): 2D spatial ordering code (e.g. '79', '13', '5', 'cw', 'rand').
        frame_idx (int, optional): Explicit frame index override.
        **kwargs: Additional keyword arguments forwarded from GraphEngine dispatch.

    Returns:
        tuple[float, float, str, str, str, int]:
            - abs_x (float): Screen horizontal coordinate for active pixel particle.
            - abs_y (float): Screen vertical coordinate for active pixel particle.
            - col_ass (str): Hexadecimal primary colour tag formatted as &HBBGGRR&.
            - alpha_ass (str): Hexadecimal alpha transparency tag formatted as &HAA&.
            - p_shape_str (str): ASSdraw path of the individual pixel particle geometry.
            - total_pixels (int): Total count of valid sampled pixel particles.
    """
    from domain.node_engine import _eval_num_expr
    unit = context.get('active_unit') if isinstance(context, dict) else (context.get('syl') if isinstance(context, dict) else None)
    line = context.get('active_line') if isinstance(context, dict) else (context.get('line') if isinstance(context, dict) else None)

    from domain.nodes.shape_nodes import resolve_unit_origin
    parent_x, parent_y = resolve_unit_origin(context)

    path_str = str(image_path or "").strip()
    st = max(1, int(_eval_num_expr(step, context, 2.0)))
    th = int(_eval_num_expr(alpha_threshold, context, 128.0))
    sc = float(_eval_num_expr(scale, context, 1.0))
    anchor_clean = str(anchor or "Center").strip().lower()

    p_shape_clean = str(particle_shape or "").strip()
    box_size = round(st * sc, 2) if (st * sc) > 1.0 else 1.0
    fallback_p_shape = f"m 0 0 l {box_size} 0 l {box_size} {box_size} l 0 {box_size}"

    if not path_str or not os.path.exists(path_str):
        fallback_shape = (resolve_shape_value(p_shape_clean, context) if p_shape_clean else "") or fallback_p_shape
        if not fallback_shape or not (str(fallback_shape).strip().startswith("m ") or str(fallback_shape).strip().startswith("m-") or str(fallback_shape).strip().startswith("m0")):
            fallback_shape = fallback_p_shape
        if isinstance(context, dict):
            context['ip_n'] = 1
            context['ip_i'] = 1
        return parent_x, parent_y, "&HFFFFFF&", "&H00&", fallback_shape, 1

    target_frame = frame_idx if frame_idx is not None else kwargs.get("frame_idx", frame)
    fr_val = int(_eval_num_expr(target_frame, context, 1.0))
    raw_idx = max(0, fr_val - 1) if fr_val >= 1 else max(0, fr_val)

    from infrastructure.img_tracer_engine import _is_animated_gif, _get_or_extract_gif_frames
    target_image_path = path_str
    effective_frame = 0
    if _is_animated_gif(path_str):
        all_frames, n_frames = _get_or_extract_gif_frames(path_str)
        if n_frames > 0:
            effective_frame = raw_idx % n_frames
            target_image_path = all_frames[effective_frame]
    else:
        n_frames = 1

    cache_key = (path_str, effective_frame, st, th, sc, anchor_clean, str(order))
    if cache_key in _GLOBAL_PARTICLE_IMG_CACHE:
        items_data = _GLOBAL_PARTICLE_IMG_CACHE[cache_key]
        _GLOBAL_PARTICLE_IMG_CACHE.move_to_end(cache_key)
    else:
        try:
            from PIL import Image
            img = Image.open(target_image_path).convert("RGBA")
            arr = np.array(img)
            h, w, c = arr.shape

            if anchor_clean == "center":
                off_x, off_y = -w * sc / 2.0, -h * sc / 2.0
            elif anchor_clean == "topright":
                off_x, off_y = -w * sc, 0.0
            elif anchor_clean == "bottomleft":
                off_x, off_y = 0.0, -h * sc
            elif anchor_clean == "bottomright":
                off_x, off_y = -w * sc, -h * sc
            else:  # "topleft" fallback
                off_x, off_y = 0.0, 0.0

            y_indices, x_indices = np.where(arr[:, :, 3] >= th)
            if len(x_indices) == 0:
                items_data = ([(0.0, 0.0, 255, 255, 255, 255)], 0.0, 0.0)
            else:
                mask = (x_indices % st == 0) & (y_indices % st == 0)
                sx = x_indices[mask]
                sy = y_indices[mask]
                if len(sx) == 0:
                    items_data = ([(0.0, 0.0, 255, 255, 255, 255)], 0.0, 0.0)
                else:
                    sampled_rgba = arr[sy, sx]
                    coords_colors = np.column_stack((sx.astype(np.float64), sy.astype(np.float64), sampled_rgba))

                    sorted_arr = sort_particles(coords_colors, order_code=order, get_xy=lambda item: (item[0], item[1]))
                    items = [(float(row[0]), float(row[1]), int(row[2]), int(row[3]), int(row[4]), int(row[5])) for row in sorted_arr]
                    items_data = (items, off_x, off_y)
        except Exception as err:
            import traceback
            print(f"[particle_image_node Error] {traceback.format_exc()}", flush=True)
            items_data = ([(0.0, 0.0, 255, 255, 255, 255)], 0.0, 0.0)

        if len(_GLOBAL_PARTICLE_IMG_CACHE) >= _MAX_PARTICLE_CACHE:
            _GLOBAL_PARTICLE_IMG_CACHE.popitem(last=False)
        _GLOBAL_PARTICLE_IMG_CACHE[cache_key] = items_data

    items, off_x, off_y = items_data
    total_pixels = len(items)

    if isinstance(context, dict):
        context['ip_n'] = total_pixels
        context['ip_max'] = total_pixels
        context['img_p_n'] = total_pixels
        context['img_p_max'] = total_pixels
        context['p_n'] = total_pixels
        context['p_max'] = total_pixels
        context['particle_n'] = total_pixels
        context['particle_max'] = total_pixels
        context['total_pixels'] = total_pixels
        context['maxloop'] = total_pixels

    ip_val = int(context.get('ip_i', context.get('img_p_i', context.get('p_i', context.get('particle_i', context.get('fx_i', context.get('i', context.get('j', 1)))))))) if isinstance(context, dict) else 1
    idx = max(0, min(ip_val - 1, total_pixels - 1))

    item = items[idx]
    px = item[0] * sc + off_x
    py = item[1] * sc + off_y

    abs_x = round(parent_x + px, 2)
    abs_y = round(parent_y + py, 2)
    col_ass = rgb_to_ass_color(item[2], item[3], item[4])
    alpha_ass = f"&H{255 - int(item[5]):02X}&"

    if p_shape_clean:
        p_shape_str = resolve_shape_value(p_shape_clean, context)
    else:
        p_shape_str = fallback_p_shape
    if not p_shape_str or not (str(p_shape_str).strip().startswith("m ") or str(p_shape_str).strip().startswith("m-") or str(p_shape_str).strip().startswith("m0")):
        p_shape_str = fallback_p_shape

    if isinstance(context, dict):
        context['ip_i'] = ip_val
        context['img_p_i'] = ip_val
        context['p_i'] = ip_val
        context['particle_i'] = ip_val
        context['x'] = abs_x
        context['y'] = abs_y
        context['fx_pos_x'] = abs_x
        context['fx_pos_y'] = abs_y
        context['pos_x'] = abs_x
        context['pos_y'] = abs_y
        context['pos_overridden'] = True
    return abs_x, abs_y, col_ass, alpha_ass, p_shape_str, total_pixels
 
NODE_REGISTRY["Functions/IMG to pixels"] = particle_image_node
NODE_REGISTRY["IMG to pixels"] = particle_image_node
NODE_REGISTRY["Functions/IMG to Pixels"] = particle_image_node
NODE_REGISTRY["IMG to Pixels"] = particle_image_node
