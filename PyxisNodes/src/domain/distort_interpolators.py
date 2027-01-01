"""Geometric interpolation engines for Shape/Transform (Distort, Distort2, Distort3).

Provides four non-linear morphing algorithms alongside the legacy linear Bezier
interpolator kept in `shape_nodes.py`:
- ``rigid_blend``: 2D Procrustes (SVD) rigid/similarity alignment with log-scale blend.
- ``intrinsic``: Sederberg-Greenwood edge-length & turning-angle interpolation with
  exact O(N) closure projection.
- ``arap``: As-Rigid-As-Possible 2D morphing (Alexa et al., SIGGRAPH 2000) on a shared
  Ear-Clipping mesh (with Eberly hole bridging) and cached Poisson solver.
- ``sdf``: Signed Distance Field (level-set) interpolation using exact 2-pass
  Felzenszwalb-Huttenlocher EDT and Marching Squares extraction.

All algorithms use only Python stdlib, NumPy, Pillow, and Clipper2 (no SciPy).
"""

from __future__ import annotations

import math
from collections import OrderedDict, deque
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw

CANONICAL_INTERP_MODES = ("linear", "rigid_blend", "intrinsic", "arap", "sdf")

_INTERP_CACHE: "OrderedDict[tuple, object]" = OrderedDict()
_MAX_INTERP_CACHE = 128

_EPS = 1e-8
_ENDPOINT_EPS = 1e-4


def normalize_interp_mode(interp_mode: object) -> str:
    """Return a canonical interpolation mode identifier, defaulting to ``'linear'``."""
    raw = str(interp_mode or "linear").strip().lower()
    if raw in CANONICAL_INTERP_MODES:
        return raw
    return "linear"


def _cache_get(key: tuple):
    val = _INTERP_CACHE.get(key)
    if val is not None:
        _INTERP_CACHE.move_to_end(key)
    return val


def _cache_put(key: tuple, value: object):
    _INTERP_CACHE[key] = value
    _INTERP_CACHE.move_to_end(key)
    while len(_INTERP_CACHE) > _MAX_INTERP_CACHE:
        _INTERP_CACHE.popitem(last=False)


def _wrap_angle(angle: float) -> float:
    """Wrap an angle in radians into (-pi, pi]."""
    a = (angle + math.pi) % (2.0 * math.pi) - math.pi
    return math.pi if a <= -math.pi else a


def _wrap_angles_np(angles: np.ndarray) -> np.ndarray:
    """Vectorised wrap of radians into (-pi, pi]."""
    out = (angles + math.pi) % (2.0 * math.pi) - math.pi
    out = np.where(out <= -math.pi, math.pi, out)
    return out


def _fmt_num(v: float) -> str:
    if not math.isfinite(v):
        return "0"
    rv = round(float(v), 2)
    iv = int(rv)
    return str(iv) if rv == iv else str(rv)


def _signed_area(pts: np.ndarray) -> float:
    """Shoelace signed area for a closed Nx2 polygon (positive in CW y-down coordinates)."""
    if len(pts) < 3:
        return 0.0
    x = pts[:, 0]
    y = pts[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def _ensure_poly_winding(pts: np.ndarray, should_be_cw: bool) -> np.ndarray:
    """Ensure polygon winding in ASS y-down screen coordinates (CW has positive area)."""
    area = _signed_area(pts)
    if should_be_cw and area < 0.0:
        return pts[::-1].copy()
    if (not should_be_cw) and area > 0.0:
        return pts[::-1].copy()
    return pts


def _resolve_anchor_offset(
    min_x: float,
    max_x: float,
    min_y: float,
    max_y: float,
    anchor: object,
    context: Optional[dict],
) -> Tuple[float, float]:
    """Compute translation offset matching Shape/Transform anchor semantics."""
    anchor_str = str(anchor or "center").strip().lower()
    if anchor_str == "origin":
        return -min_x, -min_y
    if anchor_str == "absolute":
        pos_x, pos_y = 0.0, 0.0
        if isinstance(context, dict):
            unit = (
                context.get("syl")
                or context.get("char")
                or context.get("word")
                or context.get("line")
                or context.get("active_unit")
            )
            try:
                pos_x = float(
                    context.get(
                        "fx_pos_x",
                        getattr(unit, "x", getattr(unit, "center", getattr(context.get("line"), "x", 0.0))),
                    )
                )
            except Exception:
                pos_x = 0.0
            try:
                pos_y = float(
                    context.get(
                        "fx_pos_y",
                        getattr(unit, "y", getattr(unit, "middle", getattr(context.get("line"), "y", 0.0))),
                    )
                )
            except Exception:
                pos_y = 0.0
        return pos_x, pos_y
    return -(min_x + max_x) * 0.5, -(min_y + max_y) * 0.5


def _make_dyn_bbox_mapper(bbox_A, bbox_B, t_val: float):
    """Return a coordinate mapper interpolating between source and target bounding boxes."""
    if bbox_A and bbox_B:
        cxA, cyA, wA, hA = bbox_A
        cxB, cyB, wB, hB = bbox_B
        cur_w = wA * (1.0 - t_val) + wB * t_val
        cur_h = hA * (1.0 - t_val) + hB * t_val
        cur_cx = cxA * (1.0 - t_val) + cxB * t_val
        cur_cy = cyA * (1.0 - t_val) + cyB * t_val
        sx = (cur_w / wA) if wA > 0.001 else 1.0
        sy = (cur_h / hA) if hA > 0.001 else 1.0

        def map_pt(pt: Tuple[float, float]) -> Tuple[float, float]:
            return (cur_cx + (pt[0] - cxA) * sx, cur_cy + (pt[1] - cyA) * sy)

        def map_arr(arr: np.ndarray) -> np.ndarray:
            out = np.empty_like(arr, dtype=np.float64)
            out[:, 0] = cur_cx + (arr[:, 0] - cxA) * sx
            out[:, 1] = cur_cy + (arr[:, 1] - cyA) * sy
            return out

        return map_pt, map_arr

    return (lambda pt: pt), (lambda arr: arr)


def _serialise_beziers(contours: Sequence[List[tuple]], s_px: float, anchor: object, context: Optional[dict]) -> str:
    """Serialise cubic Bezier contours to ASSDraw with optional polyline flattening."""
    min_x, max_x = float("inf"), float("-inf")
    min_y, max_y = float("inf"), float("-inf")
    has_pts = False
    for segs in contours:
        if not segs:
            continue
        p0 = segs[0][1]
        has_pts = True
        if p0[0] < min_x: min_x = p0[0]
        if p0[0] > max_x: max_x = p0[0]
        if p0[1] < min_y: min_y = p0[1]
        if p0[1] > max_y: max_y = p0[1]
        for seg in segs:
            for pmx, pmy in (seg[2], seg[3], seg[4]):
                if pmx < min_x: min_x = pmx
                if pmx > max_x: max_x = pmx
                if pmy < min_y: min_y = pmy
                if pmy > max_y: max_y = pmy

    if not has_pts:
        return ""

    off_x, off_y = _resolve_anchor_offset(min_x, max_x, min_y, max_y, anchor, context)
    out_parts: List[str] = []
    if s_px > 0.05:
        for segs in contours:
            if not segs:
                continue
            p0 = segs[0][1]
            out_parts.append(f"m {_fmt_num(p0[0] + off_x)} {_fmt_num(p0[1] + off_y)}")
            for _, p0, p1, p2, p3 in segs:
                chord = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
                poly = (
                    math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                    + math.hypot(p2[0] - p1[0], p2[1] - p1[1])
                    + math.hypot(p3[0] - p2[0], p3[1] - p2[1])
                )
                approx_l = 0.5 * (chord + poly)
                steps = max(1, int(round(approx_l / s_px)))
                for s_idx in range(1, steps + 1):
                    u = s_idx / float(steps)
                    um = 1.0 - u
                    bx = um ** 3 * p0[0] + 3 * um ** 2 * u * p1[0] + 3 * um * u ** 2 * p2[0] + u ** 3 * p3[0]
                    by = um ** 3 * p0[1] + 3 * um ** 2 * u * p1[1] + 3 * um * u ** 2 * p2[1] + u ** 3 * p3[1]
                    out_parts.append(f"l {_fmt_num(bx + off_x)} {_fmt_num(by + off_y)}")
    else:
        for segs in contours:
            if not segs:
                continue
            p0 = segs[0][1]
            out_parts.append(f"m {_fmt_num(p0[0] + off_x)} {_fmt_num(p0[1] + off_y)}")
            for _, _, p1, p2, p3 in segs:
                out_parts.append(
                    f"b {_fmt_num(p1[0] + off_x)} {_fmt_num(p1[1] + off_y)} "
                    f"{_fmt_num(p2[0] + off_x)} {_fmt_num(p2[1] + off_y)} "
                    f"{_fmt_num(p3[0] + off_x)} {_fmt_num(p3[1] + off_y)}"
                )
    return " ".join(out_parts) + " "


def _serialise_polylines(contours: Sequence[np.ndarray], anchor: object, context: Optional[dict]) -> str:
    """Serialise closed Nx2 polyline arrays into ASSDraw ``m ... l ...`` syntax."""
    valid = [c for c in contours if c is not None and len(c) >= 3]
    if not valid:
        return ""
    all_pts = np.vstack(valid)
    min_x = float(np.min(all_pts[:, 0]))
    max_x = float(np.max(all_pts[:, 0]))
    min_y = float(np.min(all_pts[:, 1]))
    max_y = float(np.max(all_pts[:, 1]))
    off_x, off_y = _resolve_anchor_offset(min_x, max_x, min_y, max_y, anchor, context)

    out_parts: List[str] = []
    for poly in valid:
        p0x = poly[0, 0] + off_x
        p0y = poly[0, 1] + off_y
        out_parts.append(f"m {_fmt_num(p0x)} {_fmt_num(p0y)}")
        for k in range(1, len(poly)):
            out_parts.append(f"l {_fmt_num(poly[k, 0] + off_x)} {_fmt_num(poly[k, 1] + off_y)}")
    return " ".join(out_parts) + " "


def _eval_endpoint_exact(
    cached_data: dict,
    drawing: str,
    t_val: float,
    s_px: float,
    anchor: object,
    context: Optional[dict],
) -> Optional[str]:
    """Return exact original Bezier contours at t <= 1e-4 or t >= 1 - 1e-4."""
    if t_val > _ENDPOINT_EPS and t_val < (1.0 - _ENDPOINT_EPS):
        return None
    at_start = t_val <= _ENDPOINT_EPS
    map_pt, _ = _make_dyn_bbox_mapper(cached_data.get("bbox_A"), cached_data.get("bbox_B"), 0.0 if at_start else 1.0)
    contours: List[List[tuple]] = []
    for pair_type, _is_outer, bA, bB in cached_data.get("pairs", ()):
        if at_start and "emerging" in pair_type:
            continue
        if (not at_start) and "collapsing" in pair_type:
            continue
        src = bA if at_start else bB
        if not src:
            continue
        segs = []
        for seg in src:
            if seg[0] != "b":
                continue
            segs.append(("b", map_pt(seg[1]), map_pt(seg[2]), map_pt(seg[3]), map_pt(seg[4])))
        if segs:
            contours.append(segs)
    if not contours:
        return drawing
    return _serialise_beziers(contours, s_px, anchor, context)


def _bezier_perimeter(bez_cmds: Sequence[tuple], subdivs: int = 12) -> float:
    total = 0.0
    for seg in bez_cmds:
        if seg[0] != "b":
            continue
        _, p0, p1, p2, p3 = seg
        prev_x, prev_y = p0
        for s_idx in range(1, subdivs + 1):
            u = s_idx / float(subdivs)
            um = 1.0 - u
            bx = um ** 3 * p0[0] + 3 * um ** 2 * u * p1[0] + 3 * um * u ** 2 * p2[0] + u ** 3 * p3[0]
            by = um ** 3 * p0[1] + 3 * um ** 2 * u * p1[1] + 3 * um * u ** 2 * p2[1] + u ** 3 * p3[1]
            total += math.hypot(bx - prev_x, by - prev_y)
            prev_x, prev_y = bx, by
    return total


def resample_closed_bezier_uniform(bez_cmds: Sequence[tuple], n_samples: int, subdivs_per_seg: int = 16) -> np.ndarray:
    """Resample a closed sequence of cubic Bezier segments uniformly by arc length.

    Returns an ``(n_samples, 2)`` float64 array excluding the duplicate closing vertex.
    """
    b_segs = [s for s in bez_cmds if s[0] == "b"]
    if not b_segs or n_samples < 3:
        return np.zeros((0, 2), dtype=np.float64)

    pts_list: List[Tuple[float, float]] = [b_segs[0][1]]
    for _, p0, p1, p2, p3 in b_segs:
        for s_idx in range(1, subdivs_per_seg + 1):
            u = s_idx / float(subdivs_per_seg)
            um = 1.0 - u
            bx = um ** 3 * p0[0] + 3 * um ** 2 * u * p1[0] + 3 * um * u ** 2 * p2[0] + u ** 3 * p3[0]
            by = um ** 3 * p0[1] + 3 * um ** 2 * u * p1[1] + 3 * um * u ** 2 * p2[1] + u ** 3 * p3[1]
            pts_list.append((bx, by))

    dense = np.asarray(pts_list, dtype=np.float64)
    diffs = np.diff(dense, axis=0)
    seg_lens = np.hypot(diffs[:, 0], diffs[:, 1])
    cum = np.concatenate(([0.0], np.cumsum(seg_lens)))
    total_len = float(cum[-1])
    if total_len < _EPS:
        return np.repeat(dense[:1], n_samples, axis=0)

    targets = np.linspace(0.0, total_len, num=n_samples, endpoint=False)
    xs = np.interp(targets, cum, dense[:, 0])
    ys = np.interp(targets, cum, dense[:, 1])
    return np.column_stack((xs, ys))


def _bezier_to_correspondence_pts(bez_cmds: Sequence[tuple]) -> np.ndarray:
    """Extract anchor points and Bezier midpoints (u=0.5) for curvature-weighted Procrustes."""
    pts: List[Tuple[float, float]] = []
    for seg in bez_cmds:
        if seg[0] != "b":
            continue
        _, p0, p1, p2, p3 = seg
        pts.append((p0[0], p0[1]))
        mx = 0.125 * p0[0] + 0.375 * p1[0] + 0.375 * p2[0] + 0.125 * p3[0]
        my = 0.125 * p0[1] + 0.375 * p1[1] + 0.375 * p2[1] + 0.125 * p3[1]
        pts.append((mx, my))
    return np.asarray(pts, dtype=np.float64) if pts else np.zeros((0, 2), dtype=np.float64)


def _bezier_controls_to_array(bez_cmds: Sequence[tuple]) -> np.ndarray:
    """Pack Bezier control points ``(p0, p1, p2, p3)`` into an ``(M, 4, 2)`` array."""
    b_segs = [s for s in bez_cmds if s[0] == "b"]
    if not b_segs:
        return np.zeros((0, 4, 2), dtype=np.float64)
    arr = np.empty((len(b_segs), 4, 2), dtype=np.float64)
    for idx, (_, p0, p1, p2, p3) in enumerate(b_segs):
        arr[idx, 0] = p0
        arr[idx, 1] = p1
        arr[idx, 2] = p2
        arr[idx, 3] = p3
    return arr


def _group_pairs_by_island(pairs: Sequence[tuple]) -> List[List[int]]:
    """Group cached pair indices so each outer contour owns its subsequent hole pairs."""
    groups: List[List[int]] = []
    for idx, (pair_type, is_outer, _bA, _bB) in enumerate(pairs):
        if is_outer or not groups:
            groups.append([idx])
        else:
            groups[-1].append(idx)
    return groups


# ---------------------------------------------------------------------------
# Mode 2: rigid_blend (2D Procrustes SVD similarity + local residual blend)
# ---------------------------------------------------------------------------

def _procrustes_2d(pts_A: np.ndarray, pts_B: np.ndarray) -> Tuple[bool, np.ndarray, np.ndarray, np.ndarray, float, float]:
    """Compute optimal SO(2) similarity aligning ``pts_A`` onto ``pts_B``.

    Returns ``(valid, mu_A, mu_B, R, theta, scale)`` where
    ``pts_B ~ mu_B + scale * (pts_A - mu_A) @ R.T``.
    """
    if len(pts_A) < 2 or len(pts_B) < 2 or len(pts_A) != len(pts_B):
        z = np.zeros(2, dtype=np.float64)
        return False, z, z, np.eye(2, dtype=np.float64), 0.0, 1.0

    mu_A = np.mean(pts_A, axis=0)
    mu_B = np.mean(pts_B, axis=0)
    X = pts_A - mu_A
    Y = pts_B - mu_B
    norm_X2 = float(np.sum(X * X))
    norm_Y2 = float(np.sum(Y * Y))
    if norm_X2 < 1e-6 or norm_Y2 < 1e-6:
        return False, mu_A, mu_B, np.eye(2, dtype=np.float64), 0.0, 1.0

    H = X.T @ Y
    try:
        U, S, Vt = np.linalg.svd(H)
    except np.linalg.LinAlgError:
        return False, mu_A, mu_B, np.eye(2, dtype=np.float64), 0.0, 1.0

    R = Vt.T @ U.T
    S_adj = S.copy()
    if np.linalg.det(R) < 0.0:
        Vt_adj = Vt.copy()
        Vt_adj[-1, :] *= -1.0
        R = Vt_adj.T @ U.T
        S_adj[-1] *= -1.0

    theta = math.atan2(float(R[1, 0]), float(R[0, 0]))
    scale = float(np.sum(S_adj)) / norm_X2
    if not math.isfinite(scale) or scale <= 0.0:
        scale = math.sqrt(norm_Y2 / norm_X2)
    scale = max(0.05, min(20.0, scale))
    return True, mu_A, mu_B, R, theta, scale


def _align_bezier_phase_procrustes(bA: List[tuple], bB: List[tuple]) -> List[tuple]:
    """2-pass circular phase shift maximising Procrustes alignment for rotated shapes."""
    m = min(len(bA), len(bB))
    if m <= 2:
        return bB
    pts_A = _bezier_to_correspondence_pts(bA[:m])
    # First test a subsampled stride for large contours, then refine around the winner.
    step = 1 if m <= 24 else max(1, m // 16)
    candidates = list(range(0, m, step))
    best_shift = 0
    best_err = float("inf")

    def eval_shift(shift: int) -> float:
        shifted = bB[shift:] + bB[:shift]
        pts_B = _bezier_to_correspondence_pts(shifted[:m])
        ok, mu_A, mu_B, R, _th, sc = _procrustes_2d(pts_A, pts_B)
        if not ok:
            return float("inf")
        pred = mu_B + sc * ((pts_A - mu_A) @ R.T)
        diff = pred - pts_B
        return float(np.sum(diff * diff))

    for sh in candidates:
        err = eval_shift(sh)
        if err < best_err:
            best_err = err
            best_shift = sh

    if step > 1:
        for delta in range(-step + 1, step):
            sh = (best_shift + delta) % m
            err = eval_shift(sh)
            if err < best_err:
                best_err = err
                best_shift = sh

    return bB[best_shift:] + bB[:best_shift] if best_shift != 0 else bB


def _make_world_B_mapper(bbox_A, bbox_B):
    """Map B coordinates normalised into A's bbox back to B's true world bbox."""
    if bbox_A and bbox_B:
        cxA, cyA, wA, hA = bbox_A
        cxB, cyB, wB, hB = bbox_B
        sx = (wB / wA) if wA > 0.001 else 1.0
        sy = (hB / hA) if hA > 0.001 else 1.0

        def map_b_pt(pt: Tuple[float, float]) -> Tuple[float, float]:
            return (cxB + (pt[0] - cxA) * sx, cyB + (pt[1] - cyA) * sy)

        def map_b_arr(arr: np.ndarray) -> np.ndarray:
            out = np.empty_like(arr, dtype=np.float64)
            out[:, 0] = cxB + (arr[:, 0] - cxA) * sx
            out[:, 1] = cyB + (arr[:, 1] - cyA) * sy
            return out

        return map_b_pt, map_b_arr

    return (lambda pt: pt), (lambda arr: arr)


def _unscale_bezier_cmds(bez_cmds: Sequence[tuple], map_b_pt) -> List[tuple]:
    out = []
    for seg in bez_cmds:
        if seg[0] == "b":
            out.append(("b", map_b_pt(seg[1]), map_b_pt(seg[2]), map_b_pt(seg[3]), map_b_pt(seg[4])))
    return out


def _dedupe_contours(contours: Sequence[Sequence[tuple]]) -> List[Sequence[tuple]]:
    """Deduplicate identical contours (e.g. mitosis source duplicated for 1->2 pairs)."""
    seen = set()
    unique: List[Sequence[tuple]] = []
    for cnt in contours:
        key = tuple(
            (
                round(seg[1][0], 2), round(seg[1][1], 2),
                round(seg[4][0], 2), round(seg[4][1], 2),
            )
            for seg in cnt
            if seg[0] == "b"
        )
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(cnt)
    return unique


def _build_rigid_cache(cached_data: dict) -> dict:
    pairs = cached_data.get("pairs", ())
    map_b_pt, _ = _make_world_B_mapper(cached_data.get("bbox_A"), cached_data.get("bbox_B"))
    groups = _group_pairs_by_island(pairs)
    group_entries = []

    for grp in groups:
        lead_idx = grp[0]
        lead_type, _lead_outer, lead_bA, lead_bB_raw = pairs[lead_idx]
        lead_bB = _unscale_bezier_cmds(lead_bB_raw, map_b_pt)
        m_lead = min(len(lead_bA), len(lead_bB))
        valid_group = False
        mu_A = np.zeros(2, dtype=np.float64)
        mu_B = np.zeros(2, dtype=np.float64)
        R = np.eye(2, dtype=np.float64)
        theta = 0.0
        scale = 1.0
        lead_bB_aligned = lead_bB

        if m_lead >= 2 and "normal" in lead_type:
            lead_bB_aligned = _align_bezier_phase_procrustes(lead_bA[:m_lead], lead_bB[:m_lead])
            pts_A = _bezier_to_correspondence_pts(lead_bA[:m_lead])
            pts_B = _bezier_to_correspondence_pts(lead_bB_aligned[:m_lead])
            valid_group, mu_A, mu_B, R, theta, scale = _procrustes_2d(pts_A, pts_B)

        items = []
        for idx in grp:
            pair_type, is_outer, bA, bB_raw = pairs[idx]
            use_bB = lead_bB_aligned if (idx == lead_idx and valid_group) else _unscale_bezier_cmds(bB_raw, map_b_pt)
            m_len = min(len(bA), len(use_bB))
            if m_len == 0:
                continue
            ctrl_A = _bezier_controls_to_array(bA[:m_len])
            ctrl_B = _bezier_controls_to_array(use_bB[:m_len])
            if valid_group:
                loc_A = ctrl_A - mu_A[None, None, :]
                loc_B = ((ctrl_B - mu_B[None, None, :]) @ R) / scale
            else:
                loc_A = ctrl_A
                loc_B = ctrl_B
            items.append((pair_type, is_outer, loc_A, loc_B))

        group_entries.append({
            "valid": valid_group,
            "mu_A": mu_A,
            "mu_B": mu_B,
            "theta": theta,
            "scale": scale,
            "items": items,
        })

    return {"groups": group_entries}


def eval_rigid_blend(
    cache_key: tuple,
    cached_data: dict,
    drawing: str,
    t_val: float,
    s_px: float,
    energy_val: float,
    anchor: object,
    context: Optional[dict],
) -> str:
    """Evaluate Procrustes 2D rigid/similarity Bezier blend at factor ``t_val``."""
    r_key = ("rigid_blend",) + cache_key
    r_data = _cache_get(r_key)
    if r_data is None:
        r_data = _build_rigid_cache(cached_data)
        _cache_put(r_key, r_data)

    wave_t = math.sin(math.pi * t_val) if (0.0 < t_val < 1.0) else 0.0
    contours: List[List[tuple]] = []

    for grp in r_data["groups"]:
        valid = grp["valid"]
        if valid:
            mu_t = grp["mu_A"] * (1.0 - t_val) + grp["mu_B"] * t_val
            th_t = grp["theta"] * t_val
            c_th, s_th = math.cos(th_t), math.sin(th_t)
            R_t = np.array([[c_th, -s_th], [s_th, c_th]], dtype=np.float64)
            s_t = grp["scale"] ** t_val

        for pair_type, _is_outer, loc_A, loc_B in grp["items"]:
            if "collapsing" in pair_type and t_val >= 0.999:
                continue
            if "emerging" in pair_type and t_val <= 0.001:
                continue

            ctrl = loc_A * (1.0 - t_val) + loc_B * t_val
            if wave_t > 0.0 and energy_val > 0.0:
                ctrl = ctrl.copy()
                p0_arr = ctrl[:, 0, :]
                p3_arr = ctrl[:, 3, :]
                d_arr = p3_arr - p0_arr
                chord = np.hypot(d_arr[:, 0], d_arr[:, 1])
                mask = chord > 0.01
                if np.any(mask):
                    nx = np.zeros_like(chord)
                    ny = np.zeros_like(chord)
                    nx[mask] = -d_arr[mask, 1] / chord[mask]
                    ny[mask] = d_arr[mask, 0] / chord[mask]
                    swell = wave_t * energy_val * np.minimum(chord * 0.25, 25.0)
                    h_scale = 1.0 + wave_t * energy_val * 0.35
                    h1 = ctrl[:, 1, :] - p0_arr
                    h2 = ctrl[:, 2, :] - p3_arr
                    ctrl[:, 1, 0] = p0_arr[:, 0] + h1[:, 0] * h_scale + nx * swell
                    ctrl[:, 1, 1] = p0_arr[:, 1] + h1[:, 1] * h_scale + ny * swell
                    ctrl[:, 2, 0] = p3_arr[:, 0] + h2[:, 0] * h_scale + nx * swell
                    ctrl[:, 2, 1] = p3_arr[:, 1] + h2[:, 1] * h_scale + ny * swell

            if valid:
                flat = ctrl.reshape(-1, 2)
                world = mu_t[None, :] + s_t * (flat @ R_t.T)
                ctrl = world.reshape(ctrl.shape)

            segs = []
            for k in range(len(ctrl)):
                p0 = (float(ctrl[k, 0, 0]), float(ctrl[k, 0, 1]))
                p1 = (float(ctrl[k, 1, 0]), float(ctrl[k, 1, 1]))
                p2 = (float(ctrl[k, 2, 0]), float(ctrl[k, 2, 1]))
                p3 = (float(ctrl[k, 3, 0]), float(ctrl[k, 3, 1]))
                segs.append(("b", p0, p1, p2, p3))
            if segs:
                contours.append(segs)

    if not contours:
        return drawing
    return _serialise_beziers(contours, s_px, anchor, context)


# ---------------------------------------------------------------------------
# Mode 3: intrinsic (Sederberg-Greenwood edge lengths & turning angles)
# ---------------------------------------------------------------------------

def _intrinsic_precompute_poly(pts: np.ndarray) -> Optional[dict]:
    if len(pts) < 3:
        return None
    nxt = np.roll(pts, -1, axis=0)
    edges = nxt - pts
    lengths = np.hypot(edges[:, 0], edges[:, 1])
    if float(np.sum(lengths)) < 1e-3:
        return None
    angles = np.arctan2(edges[:, 1], edges[:, 0])
    prev_angles = np.roll(angles, 1)
    turn = _wrap_angles_np(angles - prev_angles)
    return {
        "lengths": lengths,
        "turn": turn,
        "phi0": float(angles[0]),
        "mu": np.mean(pts, axis=0),
    }


def _build_intrinsic_cache(cached_data: dict, s_px: float) -> dict:
    pairs = cached_data.get("pairs", ())
    groups = _group_pairs_by_island(pairs)
    group_entries = []

    for grp in groups:
        lead_idx = grp[0]
        items = []
        for idx in grp:
            pair_type, is_outer, bA, bB = pairs[idx]
            m_bez = max(len([b for b in bA if b[0] == "b"]), len([b for b in bB if b[0] == "b"]))
            if m_bez == 0:
                continue
            perim_A = _bezier_perimeter(bA)
            perim_B = _bezier_perimeter(bB)
            max_perim = max(perim_A, perim_B)
            if s_px > 0.05:
                n_samples = int(max(24, min(320, round(max_perim / max(0.5, s_px)))))
            else:
                n_samples = int(max(32, min(160, 4 * m_bez)))

            poly_A = resample_closed_bezier_uniform(bA, n_samples)
            poly_B = resample_closed_bezier_uniform(bB, n_samples)
            info_A = _intrinsic_precompute_poly(poly_A) if ("emerging" not in pair_type) else None
            info_B = _intrinsic_precompute_poly(poly_B) if ("collapsing" not in pair_type) else None

            if info_A is not None and info_B is not None and "normal" in pair_type:
                items.append({
                    "kind": "intrinsic",
                    "pair_type": pair_type,
                    "is_outer": is_outer,
                    "is_lead": (idx == lead_idx),
                    "L_A": info_A["lengths"],
                    "L_B": info_B["lengths"],
                    "turn_A": info_A["turn"],
                    "d_turn": _wrap_angles_np(info_B["turn"] - info_A["turn"]),
                    "phi0_A": info_A["phi0"],
                    "d_phi0": _wrap_angle(info_B["phi0"] - info_A["phi0"]),
                    "mu_A": info_A["mu"],
                    "mu_B": info_B["mu"],
                })
            else:
                items.append({
                    "kind": "linear_poly",
                    "pair_type": pair_type,
                    "is_outer": is_outer,
                    "is_lead": (idx == lead_idx),
                    "poly_A": poly_A,
                    "poly_B": poly_B,
                })

        if items:
            group_entries.append(items)

    return {"groups": group_entries}


def eval_intrinsic(
    cache_key: tuple,
    cached_data: dict,
    drawing: str,
    t_val: float,
    s_px: float,
    energy_val: float,
    anchor: object,
    context: Optional[dict],
) -> str:
    """Evaluate Sederberg-Greenwood intrinsic morphing with exact O(N) closure."""
    exact = _eval_endpoint_exact(cached_data, drawing, t_val, s_px, anchor, context)
    if exact is not None:
        return exact

    i_key = ("intrinsic", round(float(s_px), 4)) + cache_key
    i_data = _cache_get(i_key)
    if i_data is None:
        i_data = _build_intrinsic_cache(cached_data, s_px)
        _cache_put(i_key, i_data)

    _map_pt, map_arr = _make_dyn_bbox_mapper(cached_data.get("bbox_A"), cached_data.get("bbox_B"), t_val)
    wave_t = math.sin(math.pi * t_val) if (0.0 < t_val < 1.0) else 0.0
    contours: List[np.ndarray] = []

    for items in i_data["groups"]:
        parent_mu_A = None
        parent_mu_B = None
        parent_mu_t = None

        for item in items:
            pair_type = item["pair_type"]
            if "collapsing" in pair_type and t_val >= 0.999:
                continue
            if "emerging" in pair_type and t_val <= 0.001:
                continue

            if item["kind"] == "intrinsic":
                L_t = np.maximum(item["L_A"] * (1.0 - t_val) + item["L_B"] * t_val, 1e-4)
                turn_t = item["turn_A"] + t_val * item["d_turn"]
                if wave_t > 0.0 and energy_val > 0.0:
                    turn_t = turn_t.copy()
                    turn_t[1:] *= (1.0 + 0.25 * wave_t * energy_val)
                phi0_t = item["phi0_A"] + t_val * item["d_phi0"]
                rel_turns = np.zeros_like(turn_t)
                rel_turns[1:] = turn_t[1:]
                phi_t = phi0_t + np.cumsum(rel_turns)

                edges = np.column_stack((L_t * np.cos(phi_t), L_t * np.sin(phi_t)))
                residual = np.sum(edges, axis=0)
                weights = L_t / float(np.sum(L_t))
                edges_closed = edges - weights[:, None] * residual[None, :]

                pts = np.zeros((len(edges_closed), 2), dtype=np.float64)
                pts[1:] = np.cumsum(edges_closed[:-1], axis=0)
                pts -= np.mean(pts, axis=0)

                if item["is_lead"]:
                    parent_mu_A = item["mu_A"]
                    parent_mu_B = item["mu_B"]
                    parent_mu_t = item["mu_A"] * (1.0 - t_val) + item["mu_B"] * t_val
                    target_mu = parent_mu_t
                elif parent_mu_t is not None and parent_mu_A is not None and parent_mu_B is not None:
                    rel_A = item["mu_A"] - parent_mu_A
                    rel_B = item["mu_B"] - parent_mu_B
                    target_mu = parent_mu_t + (rel_A * (1.0 - t_val) + rel_B * t_val)
                else:
                    target_mu = item["mu_A"] * (1.0 - t_val) + item["mu_B"] * t_val

                pts = pts + target_mu[None, :]
                pts = _ensure_poly_winding(pts, should_be_cw=item["is_outer"])
                contours.append(map_arr(pts))
            else:
                poly_A = item["poly_A"]
                poly_B = item["poly_B"]
                if len(poly_A) >= 3 and len(poly_A) == len(poly_B):
                    pts = poly_A * (1.0 - t_val) + poly_B * t_val
                    pts = _ensure_poly_winding(pts, should_be_cw=item["is_outer"])
                    contours.append(map_arr(pts))

    if not contours:
        return drawing
    return _serialise_polylines(contours, anchor, context)


# ---------------------------------------------------------------------------
# Mode 4: arap (As-Rigid-As-Possible 2D — Alexa et al., SIGGRAPH 2000)
# ---------------------------------------------------------------------------

def _cross2d(ax: float, ay: float, bx: float, by: float) -> float:
    return ax * by - ay * bx


def _point_in_triangle_2d(px: float, py: float, ax: float, ay: float, bx: float, by: float, cx: float, cy: float) -> bool:
    c1 = _cross2d(bx - ax, by - ay, px - ax, py - ay)
    c2 = _cross2d(cx - bx, cy - by, px - bx, py - by)
    c3 = _cross2d(ax - cx, ay - cy, px - cx, py - cy)
    has_neg = (c1 < -1e-9) or (c2 < -1e-9) or (c3 < -1e-9)
    has_pos = (c1 > 1e-9) or (c2 > 1e-9) or (c3 > 1e-9)
    return not (has_neg and has_pos)


def _bridge_holes_eberly(
    outer_pts: np.ndarray,
    hole_polys: Sequence[np.ndarray],
) -> Tuple[np.ndarray, List[int], List[int], List[List[int]]]:
    """Connect CCW holes into a CW outer polygon using Eberly's horizontal ray bridge.

    Returns ``(all_verts, combined_ring_indices, outer_indices, hole_indices_list)``.
    Duplicate bridge vertices share the original unique vertex indices so Poisson solves
    keep holes and outer boundaries tightly coupled.
    """
    all_verts_list = [outer_pts]
    offset = len(outer_pts)
    outer_indices = list(range(offset))
    hole_indices_list: List[List[int]] = []

    hole_entries = []
    for h_pts in hole_polys:
        if len(h_pts) < 3:
            continue
        h_ccw = _ensure_poly_winding(h_pts, should_be_cw=False)
        h_idx = list(range(offset, offset + len(h_ccw)))
        all_verts_list.append(h_ccw)
        hole_indices_list.append(h_idx)
        max_x_pos = int(np.argmax(h_ccw[:, 0]))
        hole_entries.append((float(h_ccw[max_x_pos, 0]), h_idx, max_x_pos))
        offset += len(h_ccw)

    all_verts = np.vstack(all_verts_list)
    if not hole_entries:
        return all_verts, outer_indices, outer_indices, hole_indices_list

    # Process holes from rightmost maximum-X vertex to leftmost.
    hole_entries.sort(key=lambda item: item[0], reverse=True)
    ring = list(outer_indices)

    for _max_x, h_idx, m_pos in hole_entries:
        m_v = h_idx[m_pos]
        mx, my = float(all_verts[m_v, 0]), float(all_verts[m_v, 1])

        # Shoot horizontal ray +X from M to find closest visible edge intersection.
        best_x = float("inf")
        best_ring_pos = -1
        best_is_vertex = False
        n_r = len(ring)

        for ri in range(n_r):
            va = ring[ri]
            vb = ring[(ri + 1) % n_r]
            ax, ay = float(all_verts[va, 0]), float(all_verts[va, 1])
            bx, by = float(all_verts[vb, 0]), float(all_verts[vb, 1])
            if abs(ay - my) < 1e-9 and ax >= mx - 1e-9 and ax < best_x:
                best_x = ax
                best_ring_pos = ri
                best_is_vertex = True
                continue
            if (ay > my) == (by > my):
                continue
            dy = by - ay
            if abs(dy) < 1e-12:
                continue
            ix = ax + (my - ay) * (bx - ax) / dy
            if ix >= mx - 1e-9 and ix < best_x:
                best_x = ix
                best_ring_pos = ri if ax >= bx else ((ri + 1) % n_r)
                best_is_vertex = False

        if best_ring_pos < 0:
            # Fallback: nearest ring vertex with x >= mx (or globally nearest).
            best_d2 = float("inf")
            for ri, rv in enumerate(ring):
                d2 = (float(all_verts[rv, 0]) - mx) ** 2 + (float(all_verts[rv, 1]) - my) ** 2
                if d2 < best_d2:
                    best_d2 = d2
                    best_ring_pos = ri

        p_pos = best_ring_pos
        if not best_is_vertex and best_x < float("inf"):
            p_v = ring[p_pos]
            px, py = float(all_verts[p_v, 0]), float(all_verts[p_v, 1])
            ix, iy = best_x, my
            # Check for reflex vertices strictly inside triangle (M, I, P).
            best_angle = float("inf")
            for ri, rv in enumerate(ring):
                if rv == p_v or rv == m_v:
                    continue
                rx, ry = float(all_verts[rv, 0]), float(all_verts[rv, 1])
                if _point_in_triangle_2d(rx, ry, mx, my, ix, iy, px, py):
                    ang = abs(math.atan2(ry - my, rx - mx))
                    if ang < best_angle:
                        best_angle = ang
                        p_pos = ri

        p_v = ring[p_pos]
        rotated_hole = h_idx[m_pos:] + h_idx[:m_pos]
        ring = ring[: p_pos + 1] + rotated_hole + [m_v, p_v] + ring[p_pos + 1 :]

    return all_verts, ring, outer_indices, hole_indices_list


def _ear_clip_triangulate(verts: np.ndarray, ring_indices: List[int]) -> List[Tuple[int, int, int]]:
    """Pure-Python Ear Clipping triangulation for a CW polygon in y-down coordinates."""
    poly = list(ring_indices)
    # Remove consecutive duplicate indices if any.
    cleaned: List[int] = []
    for v in poly:
        if not cleaned or cleaned[-1] != v:
            cleaned.append(v)
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1]:
        cleaned.pop()
    poly = cleaned

    if len(poly) < 3:
        return []

    tris: List[Tuple[int, int, int]] = []
    max_iters = len(poly) * len(poly) + 32
    iters = 0

    while len(poly) > 3 and iters < max_iters:
        iters += 1
        n = len(poly)
        clipped = False

        for i in range(n):
            i_prev = poly[(i - 1) % n]
            i_curr = poly[i]
            i_next = poly[(i + 1) % n]
            if i_prev == i_curr or i_curr == i_next or i_prev == i_next:
                poly.pop(i)
                clipped = True
                break

            ax, ay = float(verts[i_prev, 0]), float(verts[i_prev, 1])
            bx, by = float(verts[i_curr, 0]), float(verts[i_curr, 1])
            cx, cy = float(verts[i_next, 0]), float(verts[i_next, 1])

            # Convex corner test in CW y-down orientation: cross > 0.
            cross = _cross2d(bx - ax, by - ay, cx - bx, cy - by)
            if cross <= 1e-8:
                continue

            contains_other = False
            for j in range(n):
                vj = poly[j]
                if vj == i_prev or vj == i_curr or vj == i_next:
                    continue
                px, py = float(verts[vj, 0]), float(verts[vj, 1])
                if _point_in_triangle_2d(px, py, ax, ay, bx, by, cx, cy):
                    contains_other = True
                    break
            if contains_other:
                continue

            tris.append((i_prev, i_curr, i_next))
            poly.pop(i)
            clipped = True
            break

        if not clipped:
            # Degenerate/pinched polygon: drop the smallest-area corner to keep moving.
            best_i = 0
            best_a = float("inf")
            for i in range(n):
                ip = poly[(i - 1) % n]
                ic = poly[i]
                inx = poly[(i + 1) % n]
                a = abs(_cross2d(
                    float(verts[ic, 0] - verts[ip, 0]),
                    float(verts[ic, 1] - verts[ip, 1]),
                    float(verts[inx, 0] - verts[ic, 0]),
                    float(verts[inx, 1] - verts[ic, 1]),
                ))
                if a < best_a:
                    best_a = a
                    best_i = i
            ip = poly[(best_i - 1) % n]
            ic = poly[best_i]
            inx = poly[(best_i + 1) % n]
            if ip != ic and ic != inx and ip != inx and best_a > 1e-8:
                tris.append((ip, ic, inx))
            poly.pop(best_i)

    if len(poly) == 3 and len(set(poly)) == 3:
        tris.append((poly[0], poly[1], poly[2]))
    return tris


def _build_arap_island(
    outer_A: np.ndarray,
    outer_B: np.ndarray,
    holes_A: Sequence[np.ndarray],
    holes_B: Sequence[np.ndarray],
) -> Optional[dict]:
    """Precompute shared mesh, polar decompositions, BFS-unwrapped angles, and Poisson solver."""
    outer_A = _ensure_poly_winding(outer_A, should_be_cw=True)
    outer_B = _ensure_poly_winding(outer_B, should_be_cw=True)
    if abs(_signed_area(outer_A)) < 1e-3 or abs(_signed_area(outer_B)) < 1e-3:
        return None

    # Keep only matched holes that share vertex count.
    matched_hA: List[np.ndarray] = []
    matched_hB: List[np.ndarray] = []
    for hA, hB in zip(holes_A, holes_B):
        if len(hA) >= 3 and len(hA) == len(hB):
            matched_hA.append(_ensure_poly_winding(hA, should_be_cw=False))
            matched_hB.append(_ensure_poly_winding(hB, should_be_cw=False))

    V_A, ring, outer_idx, hole_idx_list = _bridge_holes_eberly(outer_A, matched_hA)
    V_B_parts = [outer_B] + matched_hB
    V_B = np.vstack(V_B_parts)
    if len(V_A) != len(V_B) or len(V_A) < 3:
        return None

    tris = _ear_clip_triangulate(V_A, ring)
    if not tris:
        return None

    n_v = len(V_A)
    n_f = len(tris)
    valid_tris = 0
    thetas = np.zeros(n_f, dtype=np.float64)
    S_mats = np.zeros((n_f, 2, 2), dtype=np.float64)
    grad_rows = np.zeros((2 * n_f, n_v - 1), dtype=np.float64)
    inv_P_list = np.zeros((n_f, 2, 2), dtype=np.float64)
    active_mask = np.zeros(n_f, dtype=bool)
    edge_to_tris: Dict[Tuple[int, int], List[int]] = {}

    for f_idx, (vi, vj, vk) in enumerate(tris):
        P = np.column_stack((V_A[vj] - V_A[vi], V_A[vk] - V_A[vi]))
        Q = np.column_stack((V_B[vj] - V_B[vi], V_B[vk] - V_B[vi]))
        det_P = float(np.linalg.det(P))
        det_Q = float(np.linalg.det(Q))
        if abs(det_P) < 1e-6:
            continue
        inv_P = np.linalg.inv(P)
        inv_P_list[f_idx] = inv_P
        active_mask[f_idx] = True

        # Check triangle quality / inversion.
        if det_P * det_Q > 0.0 and abs(det_Q) > 1e-6:
            valid_tris += 1

        J = Q @ inv_P
        try:
            U, s, Vt = np.linalg.svd(J)
        except np.linalg.LinAlgError:
            U = np.eye(2, dtype=np.float64)
            s = np.ones(2, dtype=np.float64)
            Vt = np.eye(2, dtype=np.float64)

        R = U @ Vt
        if np.linalg.det(R) < 0.0:
            U_adj = U.copy()
            U_adj[:, -1] *= -1.0
            R = U_adj @ Vt
        s_clamped = np.maximum(s, 0.05)
        S_f = Vt.T @ np.diag(s_clamped) @ Vt
        thetas[f_idx] = math.atan2(float(R[1, 0]), float(R[0, 0]))
        S_mats[f_idx] = S_f

        # Populate gradient matrix row for triangle f:
        # G_f = [v_j - v_i, v_k - v_i] @ inv_P  (2x2 rows match x and y components).
        # Column indices correspond to free vertices (v >= 1); vertex 0 is pinned at (0, 0).
        for col_dim in range(2):
            row_idx = 2 * f_idx + col_dim
            ip0 = float(inv_P[0, col_dim])
            ip1 = float(inv_P[1, col_dim])
            if vj > 0:
                grad_rows[row_idx, vj - 1] += ip0
            if vk > 0:
                grad_rows[row_idx, vk - 1] += ip1
            if vi > 0:
                grad_rows[row_idx, vi - 1] -= (ip0 + ip1)

        for ea, eb in ((vi, vj), (vj, vk), (vk, vi)):
            key = (ea, eb) if ea < eb else (eb, ea)
            edge_to_tris.setdefault(key, []).append(f_idx)

    valid_count = int(np.sum(active_mask))
    if valid_count == 0 or valid_tris < int(math.ceil(0.8 * valid_count)):
        return None

    # BFS unwrapping of rotation angles over adjacent triangles.
    visited = np.zeros(n_f, dtype=bool)
    adj: List[List[int]] = [[] for _ in range(n_f)]
    for t_list in edge_to_tris.values():
        if len(t_list) == 2:
            a, b = t_list
            adj[a].append(b)
            adj[b].append(a)

    for start in range(n_f):
        if visited[start] or not active_mask[start]:
            continue
        visited[start] = True
        q = deque([start])
        while q:
            cur = q.popleft()
            cur_th = thetas[cur]
            for nb in adj[cur]:
                if visited[nb] or not active_mask[nb]:
                    continue
                diff = _wrap_angle(float(thetas[nb] - cur_th))
                thetas[nb] = cur_th + diff
                visited[nb] = True
                q.append(nb)

    ATA = grad_rows.T @ grad_rows
    reg = 1e-8 * np.eye(n_v - 1, dtype=np.float64)
    try:
        M_solve = np.linalg.solve(ATA + reg, grad_rows.T)
    except np.linalg.LinAlgError:
        M_solve = np.linalg.pinv(grad_rows)

    return {
        "M_solve": M_solve,
        "thetas": thetas,
        "S_mats": S_mats,
        "n_v": n_v,
        "n_f": n_f,
        "active_mask": active_mask,
        "outer_idx": outer_idx,
        "hole_idx_list": hole_idx_list,
        "mu_A": np.mean(V_A, axis=0),
        "mu_B": np.mean(V_B, axis=0),
    }


def _build_arap_cache(cached_data: dict, s_px: float) -> dict:
    pairs = cached_data.get("pairs", ())
    groups = _group_pairs_by_island(pairs)
    islands = []

    for grp in groups:
        lead_idx = grp[0]
        lead_type, lead_outer, lead_bA, lead_bB = pairs[lead_idx]
        m_bez = max(len([b for b in lead_bA if b[0] == "b"]), len([b for b in lead_bB if b[0] == "b"]))
        if m_bez == 0 or "normal" not in lead_type:
            islands.append({"kind": "fallback_group", "indices": grp})
            continue

        max_perim = max(_bezier_perimeter(lead_bA), _bezier_perimeter(lead_bB))
        if s_px > 0.05:
            n_b = int(max(16, min(128, round(max_perim / max(0.5, s_px)))))
        else:
            n_b = int(max(24, min(96, 2 * m_bez)))

        outer_A = resample_closed_bezier_uniform(lead_bA, n_b)
        outer_B = resample_closed_bezier_uniform(lead_bB, n_b)

        holes_A: List[np.ndarray] = []
        holes_B: List[np.ndarray] = []
        extra_indices: List[int] = []

        for h_idx in grp[1:]:
            h_type, _h_outer, hbA, hbB = pairs[h_idx]
            hm = max(len([b for b in hbA if b[0] == "b"]), len([b for b in hbB if b[0] == "b"]))
            if "normal" in h_type and hm > 0:
                h_perim = max(_bezier_perimeter(hbA), _bezier_perimeter(hbB))
                n_h = max(12, min(48, int(round(h_perim / max(0.5, s_px))))) if s_px > 0.05 else max(16, min(32, 2 * hm))
                holes_A.append(resample_closed_bezier_uniform(hbA, n_h))
                holes_B.append(resample_closed_bezier_uniform(hbB, n_h))
            else:
                extra_indices.append(h_idx)

        arap_isl = _build_arap_island(outer_A, outer_B, holes_A, holes_B)
        if arap_isl is None:
            islands.append({"kind": "fallback_group", "indices": grp})
        else:
            arap_isl["kind"] = "arap"
            arap_isl["extra_indices"] = extra_indices
            islands.append(arap_isl)

    return {"islands": islands}


def eval_arap(
    cache_key: tuple,
    cached_data: dict,
    drawing: str,
    t_val: float,
    s_px: float,
    energy_val: float,
    anchor: object,
    context: Optional[dict],
) -> str:
    """Evaluate ARAP 2D morphing (Alexa et al. 2000) with fallback to ``rigid_blend``."""
    exact = _eval_endpoint_exact(cached_data, drawing, t_val, s_px, anchor, context)
    if exact is not None:
        return exact

    a_key = ("arap", round(float(s_px), 4)) + cache_key
    a_data = _cache_get(a_key)
    if a_data is None:
        a_data = _build_arap_cache(cached_data, s_px)
        _cache_put(a_key, a_data)

    # If every island fell back, delegate directly to rigid_blend.
    if all(isl["kind"] != "arap" for isl in a_data["islands"]):
        return eval_rigid_blend(cache_key, cached_data, drawing, t_val, s_px, energy_val, anchor, context)

    _map_pt, map_arr = _make_dyn_bbox_mapper(cached_data.get("bbox_A"), cached_data.get("bbox_B"), t_val)
    wave_t = math.sin(math.pi * t_val) if (0.0 < t_val < 1.0) else 0.0
    iso_boost = 1.0 + 0.12 * wave_t * energy_val if (wave_t > 0.0 and energy_val > 0.0) else 1.0
    eye2 = np.eye(2, dtype=np.float64)
    contours: List[np.ndarray] = []
    pairs = cached_data.get("pairs", ())

    for isl in a_data["islands"]:
        if isl["kind"] == "arap":
            thetas_t = isl["thetas"] * t_val
            c_th = np.cos(thetas_t)
            s_th = np.sin(thetas_t)
            n_f = isl["n_f"]
            R_t = np.empty((n_f, 2, 2), dtype=np.float64)
            R_t[:, 0, 0] = c_th
            R_t[:, 0, 1] = -s_th
            R_t[:, 1, 0] = s_th
            R_t[:, 1, 1] = c_th

            S_t = ((1.0 - t_val) * eye2[None, :, :] + t_val * isl["S_mats"]) * iso_boost
            G_t = R_t @ S_t
            G_t[~isl["active_mask"]] = 0.0

            # b has shape (2*n_f, 2): row 2f+col holds [dX/dcol, dY/dcol] = G_t[f, :, col].
            b = np.transpose(G_t, (0, 2, 1)).reshape(2 * n_f, 2)
            V_free = isl["M_solve"] @ b
            V = np.zeros((isl["n_v"], 2), dtype=np.float64)
            V[1:] = V_free

            mu_t = isl["mu_A"] * (1.0 - t_val) + isl["mu_B"] * t_val
            V += (mu_t - np.mean(V, axis=0))[None, :]

            outer_poly = _ensure_poly_winding(V[isl["outer_idx"]], should_be_cw=True)
            contours.append(map_arr(outer_poly))
            for h_idx in isl["hole_idx_list"]:
                hole_poly = _ensure_poly_winding(V[h_idx], should_be_cw=False)
                contours.append(map_arr(hole_poly))

            for e_idx in isl.get("extra_indices", ()):
                pt_type, is_outer, bA, bB = pairs[e_idx]
                if "collapsing" in pt_type and t_val >= 0.999:
                    continue
                if "emerging" in pt_type and t_val <= 0.001:
                    continue
                m_len = min(len(bA), len(bB))
                if m_len == 0:
                    continue
                pts = []
                for k in range(m_len):
                    px = bA[k][1][0] * (1.0 - t_val) + bB[k][1][0] * t_val
                    py = bA[k][1][1] * (1.0 - t_val) + bB[k][1][1] * t_val
                    pts.append((px, py))
                if len(pts) >= 3:
                    arr = _ensure_poly_winding(np.asarray(pts, dtype=np.float64), should_be_cw=is_outer)
                    contours.append(map_arr(arr))
        else:
            # Per-island fallback using rigid_blend-style linear midpoint sampling.
            for idx in isl["indices"]:
                pt_type, is_outer, bA, bB = pairs[idx]
                if "collapsing" in pt_type and t_val >= 0.999:
                    continue
                if "emerging" in pt_type and t_val <= 0.001:
                    continue
                m_len = min(len(bA), len(bB))
                if m_len == 0:
                    continue
                n_s = max(24, min(96, 2 * m_len))
                pA = resample_closed_bezier_uniform(bA[:m_len], n_s)
                pB = resample_closed_bezier_uniform(bB[:m_len], n_s)
                if len(pA) >= 3 and len(pA) == len(pB):
                    pts = _ensure_poly_winding(pA * (1.0 - t_val) + pB * t_val, should_be_cw=is_outer)
                    contours.append(map_arr(pts))

    if not contours:
        return drawing
    return _serialise_polylines(contours, anchor, context)


# ---------------------------------------------------------------------------
# Mode 5: sdf (exact 2-pass Felzenszwalb-Huttenlocher EDT + Marching Squares)
# ---------------------------------------------------------------------------

def _edt_1d(f: np.ndarray) -> np.ndarray:
    """Exact 1D squared Euclidean distance transform (Felzenszwalb & Huttenlocher 2012)."""
    n = len(f)
    v = np.zeros(n, dtype=np.int32)
    z = np.zeros(n + 1, dtype=np.float64)
    d = np.empty(n, dtype=np.float64)
    k = 0
    v[0] = 0
    z[0] = -1e20
    z[1] = 1e20

    for q in range(1, n):
        fq = float(f[q])
        while True:
            r = int(v[k])
            s = ((fq + q * q) - (float(f[r]) + r * r)) / (2.0 * (q - r))
            if s <= z[k]:
                k -= 1
                if k < 0:
                    k = 0
                    break
            else:
                break
        k += 1
        v[k] = q
        z[k] = s
        z[k + 1] = 1e20

    k = 0
    for q in range(n):
        while z[k + 1] < q:
            k += 1
        r = int(v[k])
        diff = q - r
        d[q] = diff * diff + float(f[r])
    return d


def _edt_2d(mask: np.ndarray) -> np.ndarray:
    """Exact 2D Euclidean distance transform where ``True`` pixels have distance 0."""
    h, w = mask.shape
    inf = float((h * h + w * w) * 4 + 1)
    grid = np.where(mask, 0.0, inf).astype(np.float64)

    # Pass 1: columns.
    for x in range(w):
        grid[:, x] = _edt_1d(grid[:, x])
    # Pass 2: rows.
    for y in range(h):
        grid[y, :] = _edt_1d(grid[y, :])

    return np.sqrt(np.maximum(grid, 0.0))


def _rasterise_even_odd_beziers(
    contours: Sequence[Sequence[tuple]],
    origin_x: float,
    origin_y: float,
    cell_px: float,
    w_g: int,
    h_g: int,
) -> np.ndarray:
    """Rasterise Bezier contours with exact even-odd fill using Pillow XOR."""
    accum = np.zeros((h_g, w_g), dtype=bool)
    inv_cell = 1.0 / cell_px
    for bez_cmds in contours:
        b_segs = [s for s in bez_cmds if s[0] == "b"]
        if not b_segs:
            continue
        poly: List[Tuple[float, float]] = []
        for _, p0, p1, p2, p3 in b_segs:
            for s_idx in range(6):
                u = s_idx / 6.0
                um = 1.0 - u
                bx = um ** 3 * p0[0] + 3 * um ** 2 * u * p1[0] + 3 * um * u ** 2 * p2[0] + u ** 3 * p3[0]
                by = um ** 3 * p0[1] + 3 * um ** 2 * u * p1[1] + 3 * um * u ** 2 * p2[1] + u ** 3 * p3[1]
                poly.append(((bx - origin_x) * inv_cell, (by - origin_y) * inv_cell))
        if len(poly) < 3:
            continue
        img = Image.new("L", (w_g, h_g), 0)
        draw = ImageDraw.Draw(img)
        draw.polygon(poly, fill=255)
        accum ^= (np.asarray(img, dtype=np.uint8) > 0)
    return accum


def _marching_squares_zero(field: np.ndarray, origin_x: float, origin_y: float, cell_px: float) -> List[np.ndarray]:
    """Extract closed level-0 contours via Marching Squares with saddle disambiguation."""
    h, w = field.shape
    if h < 2 or w < 2:
        return []

    def lerp_edge(x0: float, y0: float, v0: float, x1: float, y1: float, v1: float) -> Tuple[float, float]:
        denom = v1 - v0
        t = 0.5 if abs(denom) < 1e-12 else max(0.0, min(1.0, -v0 / denom))
        return (x0 + t * (x1 - x0), y0 + t * (y1 - y0))

    # Quantise edge endpoints to integer keys on half-grid so shared edges chain cleanly in O(E).
    segments: List[Tuple[Tuple[int, int], Tuple[float, float], Tuple[int, int], Tuple[float, float]]] = []
    # Corner values: inside is negative (< 0).
    tl = field[:-1, :-1]
    tr = field[:-1, 1:]
    br = field[1:, 1:]
    bl = field[1:, :-1]
    case_grid = (
        ((tl < 0.0).astype(np.uint8) << 3)
        | ((tr < 0.0).astype(np.uint8) << 2)
        | ((br < 0.0).astype(np.uint8) << 1)
        | (bl < 0.0).astype(np.uint8)
    )
    ys, xs = np.nonzero((case_grid != 0) & (case_grid != 15))

    for y_i, x_i in zip(ys.tolist(), xs.tolist()):
        c = int(case_grid[y_i, x_i])
        v_tl = float(tl[y_i, x_i])
        v_tr = float(tr[y_i, x_i])
        v_br = float(br[y_i, x_i])
        v_bl = float(bl[y_i, x_i])

        # Edge IDs: unique integer key per grid edge.
        k_top = (2 * x_i + 1, 2 * y_i)
        k_right = (2 * x_i + 2, 2 * y_i + 1)
        k_bot = (2 * x_i + 1, 2 * y_i + 2)
        k_left = (2 * x_i, 2 * y_i + 1)

        p_top = lerp_edge(x_i, y_i, v_tl, x_i + 1, y_i, v_tr)
        p_right = lerp_edge(x_i + 1, y_i, v_tr, x_i + 1, y_i + 1, v_br)
        p_bot = lerp_edge(x_i, y_i + 1, v_bl, x_i + 1, y_i + 1, v_br)
        p_left = lerp_edge(x_i, y_i, v_tl, x_i, y_i + 1, v_bl)

        pts = {"T": (k_top, p_top), "R": (k_right, p_right), "B": (k_bot, p_bot), "L": (k_left, p_left)}
        # Segment orientation keeps interior (<0) consistently on the same side.
        if c == 1:
            pairs = [("L", "B")]
        elif c == 2:
            pairs = [("B", "R")]
        elif c == 3:
            pairs = [("L", "R")]
        elif c == 4:
            pairs = [("R", "T")]
        elif c == 5:
            center_val = 0.25 * (v_tl + v_tr + v_br + v_bl)
            pairs = [("L", "T"), ("R", "B")] if center_val < 0.0 else [("L", "B"), ("R", "T")]
        elif c == 6:
            pairs = [("B", "T")]
        elif c == 7:
            pairs = [("L", "T")]
        elif c == 8:
            pairs = [("T", "L")]
        elif c == 9:
            pairs = [("T", "B")]
        elif c == 10:
            center_val = 0.25 * (v_tl + v_tr + v_br + v_bl)
            pairs = [("T", "L"), ("B", "R")] if center_val < 0.0 else [("T", "R"), ("B", "L")]
        elif c == 11:
            pairs = [("T", "R")]
        elif c == 12:
            pairs = [("R", "L")]
        elif c == 13:
            pairs = [("R", "B")]
        elif c == 14:
            pairs = [("B", "L")]
        else:
            pairs = []

        for e0, e1 in pairs:
            k0, pt0 = pts[e0]
            k1, pt1 = pts[e1]
            segments.append((k0, pt0, k1, pt1))

    if not segments:
        return []

    adj: Dict[Tuple[int, int], List[int]] = {}
    for s_idx, (k0, _p0, k1, _p1) in enumerate(segments):
        adj.setdefault(k0, []).append(s_idx)
        adj.setdefault(k1, []).append(s_idx)

    used = [False] * len(segments)
    loops: List[np.ndarray] = []

    for start_idx in range(len(segments)):
        if used[start_idx]:
            continue
        used[start_idx] = True
        k0, p0, k1, p1 = segments[start_idx]
        ring_pts = [p0, p1]
        cur_k = k1
        start_k = k0

        while cur_k != start_k:
            nxt_idx = -1
            for cand in adj.get(cur_k, ()):
                if not used[cand]:
                    nxt_idx = cand
                    break
            if nxt_idx < 0:
                break
            used[nxt_idx] = True
            sk0, sp0, sk1, sp1 = segments[nxt_idx]
            if sk0 == cur_k:
                ring_pts.append(sp1)
                cur_k = sk1
            else:
                ring_pts.append(sp0)
                cur_k = sk0

        if len(ring_pts) >= 4 and cur_k == start_k:
            ring_pts.pop()
            arr = np.asarray(ring_pts, dtype=np.float64)
            arr[:, 0] = origin_x + arr[:, 0] * cell_px
            arr[:, 1] = origin_y + arr[:, 1] * cell_px
            loops.append(arr)

    return loops


def _build_sdf_field(
    contours_A: Sequence[Sequence[tuple]],
    contours_B: Sequence[Sequence[tuple]],
    s_px: float,
) -> Optional[dict]:
    all_pts = [
        p
        for cnt in list(contours_A) + list(contours_B)
        for seg in cnt
        if seg[0] == "b"
        for p in (seg[1], seg[4])
    ]
    if not all_pts:
        return None
    min_x = min(p[0] for p in all_pts)
    max_x = max(p[0] for p in all_pts)
    min_y = min(p[1] for p in all_pts)
    max_y = max(p[1] for p in all_pts)
    w = max(1.0, max_x - min_x)
    h = max(1.0, max_y - min_y)
    pad = max(8.0, 0.12 * max(w, h))
    origin_x = min_x - pad
    origin_y = min_y - pad
    span_x = w + 2.0 * pad
    span_y = h + 2.0 * pad
    max_span = max(span_x, span_y)

    if s_px > 0.05:
        cell_px = max(0.5, s_px)
        g_max = max(48, min(192, int(round(max_span / cell_px))))
    else:
        g_max = 112
    cell_px = max_span / float(g_max)
    w_g = max(16, int(math.ceil(span_x / cell_px)) + 1)
    h_g = max(16, int(math.ceil(span_y / cell_px)) + 1)

    mask_A = _rasterise_even_odd_beziers(contours_A, origin_x, origin_y, cell_px, w_g, h_g)
    mask_B = _rasterise_even_odd_beziers(contours_B, origin_x, origin_y, cell_px, w_g, h_g)

    def to_sdf(mask: np.ndarray) -> np.ndarray:
        if not np.any(mask):
            return np.full(mask.shape, float(g_max), dtype=np.float32)
        if np.all(mask):
            return np.full(mask.shape, -float(g_max), dtype=np.float32)
        d_out = _edt_2d(~mask)
        d_in = _edt_2d(mask)
        return ((d_out - 0.5) - (d_in - 0.5)).astype(np.float32)

    return {
        "D_A": to_sdf(mask_A),
        "D_B": to_sdf(mask_B),
        "origin_x": origin_x,
        "origin_y": origin_y,
        "cell_px": cell_px,
        "min_dim": min(w, h),
    }


def _chaikin_smooth_closed(poly: np.ndarray, iterations: int = 1) -> np.ndarray:
    """Smooth a closed polyline with Chaikin corner-cutting (matches ClipperEngine helper)."""
    pts = [(float(p[0]), float(p[1])) for p in poly]
    try:
        from domain.clipper_engine import ClipperEngine
        smoothed = ClipperEngine._smooth_closed_poly(pts, iterations=iterations)
        if smoothed and len(smoothed) >= 3:
            return np.asarray(smoothed, dtype=np.float64)
    except Exception:
        pass
    cur = pts
    for _ in range(iterations):
        nxt: List[Tuple[float, float]] = []
        n = len(cur)
        for i in range(n):
            p0 = cur[i]
            p1 = cur[(i + 1) % n]
            nxt.append((0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]))
            nxt.append((0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]))
        cur = nxt
    return np.asarray(cur, dtype=np.float64)


def _orient_nested_loops(loops: List[np.ndarray]) -> List[np.ndarray]:
    """Orient outer contours CW and nested hole contours CCW using point-in-polygon parity."""
    if not loops:
        return []
    if len(loops) == 1:
        return [_ensure_poly_winding(loops[0], should_be_cw=True)]

    def point_in_poly(px: float, py: float, poly: np.ndarray) -> bool:
        inside = False
        n = len(poly)
        j = n - 1
        for i in range(n):
            xi, yi = float(poly[i, 0]), float(poly[i, 1])
            xj, yj = float(poly[j, 0]), float(poly[j, 1])
            if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) + 1e-12) + xi):
                inside = not inside
            j = i
        return inside

    # Sort descending by absolute area so parents precede potential children.
    indexed = sorted(enumerate(loops), key=lambda item: abs(_signed_area(item[1])), reverse=True)
    oriented: List[np.ndarray] = []
    for pos, (_orig_i, poly) in enumerate(indexed):
        test_pt = poly[0]
        depth = 0
        for prev_i in range(pos):
            parent = indexed[prev_i][1]
            if point_in_poly(float(test_pt[0]), float(test_pt[1]), parent):
                depth += 1
        is_outer = (depth % 2 == 0)
        oriented.append(_ensure_poly_winding(poly, should_be_cw=is_outer))
    return oriented


def _build_sdf_cache(cached_data: dict, s_px: float) -> dict:
    """Build SDF cache: global field for Distort/Distort2, per-island fields for Distort3."""
    is_partition = bool(cached_data.get("is_partition", False))
    pairs = cached_data.get("pairs", ())
    fields: List[dict] = []

    if is_partition:
        groups = _group_pairs_by_island(pairs)
        for grp in groups:
            cA = _dedupe_contours([pairs[i][2] for i in grp if "emerging" not in pairs[i][0] and pairs[i][2]])
            cB = _dedupe_contours([pairs[i][3] for i in grp if "collapsing" not in pairs[i][0] and pairs[i][3]])
            fld = _build_sdf_field(cA, cB, s_px)
            if fld is not None:
                fields.append(fld)
    else:
        cA = _dedupe_contours([bA for pt, _o, bA, _bB in pairs if "emerging" not in pt and bA])
        cB = _dedupe_contours([bB for pt, _o, _bA, bB in pairs if "collapsing" not in pt and bB])
        fld = _build_sdf_field(cA, cB, s_px)
        if fld is not None:
            fields.append(fld)

    return {"fields": fields}


def eval_sdf(
    cache_key: tuple,
    cached_data: dict,
    drawing: str,
    t_val: float,
    s_px: float,
    energy_val: float,
    anchor: object,
    context: Optional[dict],
) -> str:
    """Evaluate Signed Distance Field (level-set) morphing via Marching Squares."""
    exact = _eval_endpoint_exact(cached_data, drawing, t_val, s_px, anchor, context)
    if exact is not None:
        return exact

    s_key = ("sdf", round(float(s_px), 4)) + cache_key
    s_data = _cache_get(s_key)
    if s_data is None:
        s_data = _build_sdf_cache(cached_data, s_px)
        _cache_put(s_key, s_data)

    if not s_data["fields"]:
        return drawing

    _map_pt, map_arr = _make_dyn_bbox_mapper(cached_data.get("bbox_A"), cached_data.get("bbox_B"), t_val)
    wave_t = math.sin(math.pi * t_val) if (0.0 < t_val < 1.0) else 0.0
    all_loops: List[np.ndarray] = []

    for fld in s_data["fields"]:
        D_t = fld["D_A"] * (1.0 - t_val) + fld["D_B"] * t_val
        if wave_t > 0.0 and energy_val > 0.0:
            dilate = wave_t * energy_val * (0.04 * fld["min_dim"] / fld["cell_px"])
            D_t = D_t - float(dilate)
        raw_loops = _marching_squares_zero(D_t, fld["origin_x"], fld["origin_y"], fld["cell_px"])
        smoothed = []
        for lp in raw_loops:
            if len(lp) >= 3:
                sm = _chaikin_smooth_closed(lp, iterations=1)
                if len(sm) >= 3 and abs(_signed_area(sm)) > 1e-3:
                    smoothed.append(sm)
        for lp in _orient_nested_loops(smoothed):
            all_loops.append(map_arr(lp))

    if not all_loops:
        return drawing
    return _serialise_polylines(all_loops, anchor, context)


# ---------------------------------------------------------------------------
# Unified dispatcher
# ---------------------------------------------------------------------------

def eval_distort_mode(
    interp_mode: object,
    cache_key: tuple,
    cached_data: dict,
    drawing: str,
    t_val: float,
    s_px: float,
    energy_val: float,
    anchor: object,
    context: Optional[dict],
) -> str:
    """Dispatch non-linear distort interpolation modes."""
    mode = normalize_interp_mode(interp_mode)
    if mode == "rigid_blend":
        return eval_rigid_blend(cache_key, cached_data, drawing, t_val, s_px, energy_val, anchor, context)
    if mode == "intrinsic":
        return eval_intrinsic(cache_key, cached_data, drawing, t_val, s_px, energy_val, anchor, context)
    if mode == "arap":
        return eval_arap(cache_key, cached_data, drawing, t_val, s_px, energy_val, anchor, context)
    if mode == "sdf":
        return eval_sdf(cache_key, cached_data, drawing, t_val, s_px, energy_val, anchor, context)
    raise ValueError(f"Unsupported non-linear interp_mode: {mode!r}")
