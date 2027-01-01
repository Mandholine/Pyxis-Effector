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

"""Pure-domain progressive reveal mask and active-edge generators for Shape/Reveal.

Provides deterministic 1D/2D noise utilities, 7 canonical edge profile styles with
clean start/end envelopes, and stateless reveal engines returning ``(mask_polys, edge_paths)``
pairs in subject-shape coordinate space.
"""

from __future__ import annotations

from collections import OrderedDict
import math
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

Point2D = Tuple[float, float]
Poly2D = List[Point2D]

REVEAL_MODES: Tuple[str, ...] = (
    "wipe",
    "split_center",
    "blinds",
    "radial",
    "clock",
    "shaped_iris",
    "ink_drops",
    "noise_dissolve",
    "halftone",
    "blocks",
    "voronoi",
    "brush_path",
    "islands",
)

EDGE_STYLES: Tuple[str, ...] = (
    "clean",
    "wave",
    "zigzag",
    "jagged",
    "brush",
    "burn",
    "pixel_steps",
)

ORGANIC_EDGE_STYLES: Tuple[str, ...] = (
    "jagged",
    "brush",
    "burn",
    "pixel_steps",
)

REVEAL_ANCHORS: Tuple[str, ...] = (
    "center",
    "origin",
    "relative",
    "absolute",
)

REVEAL_OUT_MODES: Tuple[str, ...] = (
    "clip",
    "iclip",
    "shape",
)

REVEAL_ACTIONS: Tuple[str, ...] = (
    "draw",
    "erase",
)

ORDER_BY_MODE: Dict[str, Tuple[str, ...]] = {
    "wipe": ("normal", "invert"),
    "split_center": ("5", "-5"),
    "radial": ("5", "-5"),
    "shaped_iris": ("5", "-5"),
    "clock": ("cw", "ccw", "mirror"),
    "blinds": ("normal", "invert", "5", "-5", "odd_even", "rand"),
    "brush_path": ("normal", "invert", "5", "-5", "odd_even", "rand"),
    "ink_drops": ("normal", "invert", "5", "-5", "odd_even", "rand"),
    "blocks": ("79", "97", "13", "31", "71", "17", "93", "39", "5", "-5", "cw", "ccw", "rand"),
    "voronoi": ("79", "97", "13", "31", "71", "17", "93", "39", "5", "-5", "cw", "ccw", "rand"),
    "islands": ("79", "97", "13", "31", "71", "17", "93", "39", "5", "-5", "cw", "ccw", "rand"),
    "halftone": ("79", "97", "13", "31", "71", "17", "93", "39", "5", "-5", "cw", "ccw", "rand"),
    "noise_dissolve": ("79", "97", "13", "31", "71", "17", "93", "39", "5", "-5", "cw", "ccw", "rand"),
}


# ---------------------------------------------------------------------------
# Deterministic Noise & Envelope Helpers
# ---------------------------------------------------------------------------

def smoothstep(edge0: float, edge1: float, x: float) -> float:
    """Standard Hermite smoothstep clamped to [0.0, 1.0]."""
    if edge1 <= edge0:
        return 1.0 if x >= edge1 else 0.0
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def clean_end_envelope(t: float, ramp: float = 0.12) -> float:
    """Return a smooth amplitude envelope that vanishes at t <= 0.0 and t >= 1.0.

    Ensures organic/patterned reveal edges flatten cleanly at both ends so t=0.0
    leaves zero residual bites and t=1.0 covers 100% of the subject shape.
    """
    if t <= 0.0 or t >= 1.0:
        return 0.0
    return smoothstep(0.0, ramp, t) * smoothstep(0.0, ramp, 1.0 - t)


def _hash_u32(n: int) -> int:
    """Deterministic 32-bit integer mixer (Murmur-style finaliser)."""
    x = (int(n) & 0xFFFFFFFF)
    x ^= (x >> 16)
    x = (x * 0x7FEB352D) & 0xFFFFFFFF
    x ^= (x >> 15)
    x = (x * 0x846CA68B) & 0xFFFFFFFF
    x ^= (x >> 16)
    return x


def hash_1d(i: int, seed: int = 1) -> float:
    """Deterministic pseudo-random scalar in [-1.0, 1.0] for integer lattice point i."""
    h = _hash_u32(i * 374761393 + seed * 668265263)
    return (h / 2147483647.5) - 1.0


def hash_2d(ix: int, iy: int, seed: int = 1) -> float:
    """Deterministic pseudo-random scalar in [-1.0, 1.0] for 2D integer lattice (ix, iy)."""
    h = _hash_u32(ix * 374761393 + iy * 668265263 + seed * 1442695041)
    return (h / 2147483647.5) - 1.0


def value_noise_1d(x: float, seed: int = 1) -> float:
    """Smoothstep-interpolated deterministic 1D value noise in [-1.0, 1.0]."""
    i0 = math.floor(x)
    frac = x - i0
    u = frac * frac * (3.0 - 2.0 * frac)
    v0 = hash_1d(i0, seed)
    v1 = hash_1d(i0 + 1, seed)
    return v0 + (v1 - v0) * u


def fbm_1d(x: float, seed: int = 1, octaves: int = 3) -> float:
    """Deterministic 1D Fractal Brownian Motion normalized to [-1.0, 1.0]."""
    total = 0.0
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for oct_idx in range(max(1, octaves)):
        total += value_noise_1d(x * freq, seed + oct_idx * 101) * amp
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return total / norm if norm > 0.0 else 0.0


def value_noise_2d(x: float, y: float, seed: int = 1) -> float:
    """Smoothstep-interpolated deterministic 2D value noise in [-1.0, 1.0]."""
    ix = math.floor(x)
    iy = math.floor(y)
    fx = x - ix
    fy = y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)

    n00 = hash_2d(ix, iy, seed)
    n10 = hash_2d(ix + 1, iy, seed)
    n01 = hash_2d(ix, iy + 1, seed)
    n11 = hash_2d(ix + 1, iy + 1, seed)

    nx0 = n00 + (n10 - n00) * ux
    nx1 = n01 + (n11 - n01) * ux
    return nx0 + (nx1 - nx0) * uy


def fbm_2d(x: float, y: float, seed: int = 1, octaves: int = 3) -> float:
    """Deterministic 2D Fractal Brownian Motion normalized to [-1.0, 1.0]."""
    total = 0.0
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for oct_idx in range(max(1, octaves)):
        total += value_noise_2d(x * freq, y * freq, seed + oct_idx * 131) * amp
        norm += amp
        amp *= 0.5
        freq *= 2.02
    return total / norm if norm > 0.0 else 0.0


# ---------------------------------------------------------------------------
# 7 Canonical Edge Profile Evaluators
# ---------------------------------------------------------------------------

def eval_edge_offset(
    s: float,
    edge_style: str = "clean",
    amplitude: float = 12.0,
    frequency: float = 0.08,
    seed: int = 1,
    envelope: float = 1.0,
) -> float:
    """Evaluate perpendicular displacement along a reveal front for the 7 edge styles.

    Args:
        s: Distance coordinate along the front edge (px or radians-scaled arc length).
        edge_style: One of ``clean``, ``wave``, ``zigzag``, ``jagged``, ``brush``,
            ``burn``, ``pixel_steps``.
        amplitude: Pattern displacement magnitude in pixels.
        frequency: Spatial frequency (cycles per pixel).
        seed: Deterministic integer seed for organic/stochastic edge styles.
        envelope: Smooth start/end envelope multiplier in [0.0, 1.0].

    Returns:
        float: Signed perpendicular offset in pixels.
    """
    style = str(edge_style or "clean").strip().lower()
    eff_amp = float(amplitude) * float(envelope)
    if style == "clean" or abs(eff_amp) < 1e-9:
        return 0.0

    freq = max(1e-4, abs(float(frequency)))
    seed_i = int(seed)

    if style == "wave":
        return math.sin(s * freq * 2.0 * math.pi) * eff_amp

    if style == "zigzag":
        phase = (s * freq) % 1.0
        tri = 4.0 * abs(phase - 0.5) - 1.0
        return tri * eff_amp

    if style == "jagged":
        return fbm_1d(s * freq * 4.0, seed_i, octaves=3) * eff_amp

    if style == "brush":
        low = value_noise_1d(s * freq * 1.5, seed_i)
        broad = value_noise_1d(s * freq * 0.6, seed_i + 37)
        return (low * 0.7 + broad * 0.3) * eff_amp

    if style == "burn":
        base = fbm_1d(s * freq * 3.2, seed_i, octaves=3)
        ridge = ((1.0 - abs(base)) ** 2) * 2.0 - 1.0
        bite = fbm_1d(s * freq * 7.0, seed_i + 73, octaves=2)
        return (ridge * 0.6 + base * 0.25 + bite * 0.15) * eff_amp

    if style == "pixel_steps":
        step_idx = math.floor(s * freq * 4.0)
        raw = hash_1d(step_idx, seed_i)
        quantized = round(raw * 3.0) / 3.0
        return quantized * eff_amp

    return 0.0


# ---------------------------------------------------------------------------
# Bounding Box & ASSDraw Conversion Helpers
# ---------------------------------------------------------------------------

def compute_padded_bbox(
    bbox: Tuple[float, float, float, float],
    amplitude: float = 0.0,
) -> Tuple[float, float, float, float, float]:
    """Expand a subject bounding box by safety padding ``max(abs(amplitude) * 1.5, 4.0)``.

    Returns:
        tuple: ``(px1, py1, px2, py2, pad)``.
    """
    x1, y1, x2, y2 = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
    pad = max(abs(float(amplitude)) * 1.5, 4.0)
    return (x1 - pad, y1 - pad, x2 + pad, y2 + pad, pad)


def _fmt_coord(v: float) -> str:
    """Format a float coordinate cleanly to at most 2 decimal places without trailing zeros."""
    r = round(float(v), 2)
    if abs(r) < 1e-6:
        return "0"
    if r == int(r):
        return str(int(r))
    return f"{r:.2f}".rstrip("0").rstrip(".")


def polys_to_assdraw(
    polys: Sequence[Poly2D],
    close: bool = True,
    use_bezier: bool = False,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
) -> str:
    """Convert a sequence of 2D float polylines/polygons into an ASSDraw command string.

    Args:
        polys: Sequence of point lists ``[(x, y), ...]``.
        close: If True, requires at least 3 vertices per polygon; if False (open edge path),
            accepts 2 or more vertices per polyline.
        use_bezier: If True, emits smooth Catmull-Rom cubic Bezier curves (``b ...``)
            while preserving sharp corners as straight ``l`` segments.
        offset_x: Direct horizontal translation applied before formatting.
        offset_y: Direct vertical translation applied before formatting.

    Returns:
        str: ASSDraw command string (``m x0 y0 l/b ...``) or ``""`` when empty.
    """
    min_pts = 3 if close else 2
    ox = float(offset_x)
    oy = float(offset_y)
    parts: List[str] = []

    for poly in polys:
        n = len(poly) if poly else 0
        if n < min_pts:
            continue

        if not use_bezier or n < 3:
            p0 = poly[0]
            segs = [f"m {_fmt_coord(p0[0] + ox)} {_fmt_coord(p0[1] + oy)}"]
            for px, py in poly[1:]:
                segs.append(f"l {_fmt_coord(px + ox)} {_fmt_coord(py + oy)}")
            parts.append(" ".join(segs))
            continue

        # Smooth Catmull-Rom -> cubic Bezier with automatic sharp-corner preservation
        tangents: List[Tuple[float, float]] = [(0.0, 0.0)] * n
        is_sharp: List[bool] = [False] * n
        for i in range(n):
            if not close and (i == 0 or i == n - 1):
                is_sharp[i] = True
                continue
            p_prev = poly[(i - 1) % n]
            p_curr = poly[i]
            p_next = poly[(i + 1) % n]
            v1x = p_curr[0] - p_prev[0]
            v1y = p_curr[1] - p_prev[1]
            v2x = p_next[0] - p_curr[0]
            v2y = p_next[1] - p_curr[1]
            l1 = math.hypot(v1x, v1y)
            l2 = math.hypot(v2x, v2y)
            if l1 < 1e-6 or l2 < 1e-6:
                is_sharp[i] = True
                continue
            cos_a = (v1x * v2x + v1y * v2y) / (l1 * l2)
            if cos_a < 0.35:
                is_sharp[i] = True
            else:
                tangents[i] = ((p_next[0] - p_prev[0]) / 6.0, (p_next[1] - p_prev[1]) / 6.0)

        p0 = poly[0]
        segs = [f"m {_fmt_coord(p0[0] + ox)} {_fmt_coord(p0[1] + oy)}"]
        seg_count = n if close else (n - 1)
        for i in range(seg_count):
            j = (i + 1) % n
            pi = poly[i]
            pj = poly[j]
            if is_sharp[i] and is_sharp[j]:
                segs.append(f"l {_fmt_coord(pj[0] + ox)} {_fmt_coord(pj[1] + oy)}")
            else:
                ti = tangents[i]
                tj = tangents[j]
                c1x = pi[0] + ti[0] + ox
                c1y = pi[1] + ti[1] + oy
                c2x = pj[0] - tj[0] + ox
                c2y = pj[1] - tj[1] + oy
                segs.append(
                    f"b {_fmt_coord(c1x)} {_fmt_coord(c1y)} "
                    f"{_fmt_coord(c2x)} {_fmt_coord(c2y)} "
                    f"{_fmt_coord(pj[0] + ox)} {_fmt_coord(pj[1] + oy)}"
                )
        parts.append(" ".join(segs))

    return " ".join(parts)


# ---------------------------------------------------------------------------
# Engine 1: Wipe (Directional Linear Sweep)
# ---------------------------------------------------------------------------

def _build_front_polyline(
    cx: float,
    cy: float,
    ux: float,
    uy: float,
    vx: float,
    vy: float,
    u_cut: float,
    v_min: float,
    v_max: float,
    edge_style: str,
    amplitude: float,
    frequency: float,
    subdivs: int,
    seed: int,
    envelope: float,
) -> Poly2D:
    """Sample a single reveal front curve along the perpendicular axis v in [v_min, v_max]."""
    style = str(edge_style or "clean").strip().lower()
    sub_i = int(round(subdivs))
    if style == "clean" or abs(amplitude * envelope) < 1e-6:
        n_sub = 1
    elif sub_i <= 0:
        n_sub = 24 if style in ("zigzag", "pixel_steps") else 16
    else:
        n_sub = max(4, min(512, sub_i))

    pts: Poly2D = []
    v_span = v_max - v_min
    prev_u: Optional[float] = None

    for k in range(n_sub + 1):
        frac = k / float(n_sub)
        v_k = v_min + v_span * frac
        du = eval_edge_offset(
            s=v_k - v_min,
            edge_style=style,
            amplitude=amplitude,
            frequency=frequency,
            seed=seed,
            envelope=envelope,
        )
        u_k = u_cut + du

        # Insert orthogonal stair corner for crisp digital pixel_steps
        if style == "pixel_steps" and prev_u is not None and abs(u_k - prev_u) > 1e-4:
            pts.append((cx + prev_u * ux + v_k * vx, cy + prev_u * uy + v_k * vy))

        pts.append((cx + u_k * ux + v_k * vx, cy + u_k * uy + v_k * vy))
        prev_u = u_k

    return pts


def _engine_wipe(
    bbox: Tuple[float, float, float, float],
    t: float,
    angle: float = 0.0,
    order: str = "normal",
    edge_style: str = "clean",
    amplitude: float = 12.0,
    frequency: float = 0.08,
    subdivs: int = 0,
    seed: int = 1,
    clean_shape: str = "",
    skip_union: bool = False,
    subpath_offset: Optional[float] = None,
    **kwargs: Any,
) -> Tuple[List[Poly2D], List[Poly2D]]:
    """Generate directional linear wipe mask polygon and active front polyline."""
    if t <= 0.0:
        return [], []

    style_clean = str(edge_style or "clean").strip().lower()
    eff_amp = 0.0 if style_clean == "clean" else float(amplitude)
    px1, py1, px2, py2, pad = compute_padded_bbox(bbox, amplitude=eff_amp)

    if t >= 1.0:
        full_rect: Poly2D = [(px1, py1), (px2, py1), (px2, py2), (px1, py2)]
        return [full_rect], []

    cx = 0.5 * (bbox[0] + bbox[2])
    cy = 0.5 * (bbox[1] + bbox[3])

    ord_clean = str(order or "normal").strip().lower()
    eff_angle = float(angle) + (180.0 if ord_clean == "invert" else 0.0)
    rad = math.radians(eff_angle)
    ux = math.cos(rad)
    uy = math.sin(rad)
    vx = -uy
    vy = ux

    _, ink_pts = _get_ink_geom_cached(clean_shape)
    proj_pts = ink_pts if ink_pts else ((px1, py1), (px2, py1), (px2, py2), (px1, py2))
    u_vals = [(x - cx) * ux + (y - cy) * uy for x, y in proj_pts]
    u_min, u_max = min(u_vals), max(u_vals)
    v_vals = [(x - cx) * vx + (y - cy) * vy for x, y in ((px1, py1), (px2, py1), (px2, py2), (px1, py2))]
    v_min, v_max = min(v_vals), max(v_vals)

    u_cut = u_min + (u_max - u_min) * t
    env = clean_end_envelope(t)

    front_pts = _build_front_polyline(
        cx=cx,
        cy=cy,
        ux=ux,
        uy=uy,
        vx=vx,
        vy=vy,
        u_cut=u_cut,
        v_min=v_min,
        v_max=v_max,
        edge_style=edge_style,
        amplitude=amplitude,
        frequency=frequency,
        subdivs=subdivs,
        seed=seed,
        envelope=env,
    )

    u_back = u_min - pad
    back_end = (cx + u_back * ux + v_max * vx, cy + u_back * uy + v_max * vy)
    back_start = (cx + u_back * ux + v_min * vx, cy + u_back * uy + v_min * vy)
    mask_poly = list(front_pts) + [back_end, back_start]

    return [mask_poly], [front_pts]


# ---------------------------------------------------------------------------
# Engine 2: Split Center (Symmetric Curtain Reveal)
# ---------------------------------------------------------------------------

def _build_clamped_front_polyline(
    cx: float,
    cy: float,
    ux: float,
    uy: float,
    vx: float,
    vy: float,
    u_cut: float,
    v_min: float,
    v_max: float,
    edge_style: str,
    amplitude: float,
    frequency: float,
    subdivs: int,
    seed: int,
    envelope: float,
    offset_sign: float = 1.0,
    u_clamp_min: Optional[float] = None,
    u_clamp_max: Optional[float] = None,
) -> Poly2D:
    """Sample a front polyline with optional sign inversion and u-axis clamping."""
    style = str(edge_style or "clean").strip().lower()
    sub_i = int(round(subdivs))
    if style == "clean" or abs(amplitude * envelope) < 1e-6:
        n_sub = 1
    elif sub_i <= 0:
        n_sub = 24 if style in ("zigzag", "pixel_steps") else 16
    else:
        n_sub = max(4, min(512, sub_i))

    pts: Poly2D = []
    v_span = v_max - v_min
    prev_u: Optional[float] = None

    for k in range(n_sub + 1):
        frac = k / float(n_sub)
        v_k = v_min + v_span * frac
        du = eval_edge_offset(
            s=v_k - v_min,
            edge_style=style,
            amplitude=amplitude,
            frequency=frequency,
            seed=seed,
            envelope=envelope,
        ) * offset_sign
        u_k = u_cut + du
        if u_clamp_min is not None and u_k < u_clamp_min:
            u_k = u_clamp_min
        if u_clamp_max is not None and u_k > u_clamp_max:
            u_k = u_clamp_max

        if style == "pixel_steps" and prev_u is not None and abs(u_k - prev_u) > 1e-4:
            pts.append((cx + prev_u * ux + v_k * vx, cy + prev_u * uy + v_k * vy))

        pts.append((cx + u_k * ux + v_k * vx, cy + u_k * uy + v_k * vy))
        prev_u = u_k

    return pts


def _engine_split_center(
    bbox: Tuple[float, float, float, float],
    t: float,
    angle: float = 0.0,
    order: str = "5",
    edge_style: str = "clean",
    amplitude: float = 12.0,
    frequency: float = 0.08,
    subdivs: int = 0,
    seed: int = 1,
    clean_shape: str = "",
    skip_union: bool = False,
    subpath_offset: Optional[float] = None,
    **kwargs: Any,
) -> Tuple[List[Poly2D], List[Poly2D]]:
    """Generate symmetric split-center curtain mask(s) and dual active front polylines.

    Supports:
        - ``order == "5"`` (default): opens outward from center axis toward both edges.
        - ``order == "-5"``: closes inward from both outer edges toward center axis.
    """
    if t <= 0.0:
        return [], []

    style_clean = str(edge_style or "clean").strip().lower()
    eff_amp = 0.0 if style_clean == "clean" else float(amplitude)
    px1, py1, px2, py2, pad = compute_padded_bbox(bbox, amplitude=eff_amp)

    if t >= 1.0:
        full_rect: Poly2D = [(px1, py1), (px2, py1), (px2, py2), (px1, py2)]
        return [full_rect], []

    cx = 0.5 * (bbox[0] + bbox[2])
    cy = 0.5 * (bbox[1] + bbox[3])

    rad = math.radians(float(angle))
    ux = math.cos(rad)
    uy = math.sin(rad)
    vx = -uy
    vy = ux

    _, ink_pts = _get_ink_geom_cached(clean_shape)
    proj_pts = ink_pts if ink_pts else ((px1, py1), (px2, py1), (px2, py2), (px1, py2))
    u_vals = [(x - cx) * ux + (y - cy) * uy for x, y in proj_pts]
    u_min, u_max = min(u_vals), max(u_vals)
    v_vals = [(x - cx) * vx + (y - cy) * vy for x, y in ((px1, py1), (px2, py1), (px2, py2), (px1, py2))]
    v_min, v_max = min(v_vals), max(v_vals)
    u_half = max(abs(u_min), abs(u_max))

    env = clean_end_envelope(t)
    ord_clean = str(order or "5").strip().lower()

    if ord_clean == "-5":
        # Edges -> Center: two outer panels closing inward toward u = 0
        u_pos_cut = u_half * (1.0 - t)
        u_neg_cut = -u_pos_cut

        front_pos = _build_clamped_front_polyline(
            cx=cx, cy=cy, ux=ux, uy=uy, vx=vx, vy=vy,
            u_cut=u_pos_cut, v_min=v_min, v_max=v_max,
            edge_style=edge_style, amplitude=amplitude, frequency=frequency,
            subdivs=subdivs, seed=seed, envelope=env,
            offset_sign=-1.0, u_clamp_min=0.0,
        )
        front_neg = _build_clamped_front_polyline(
            cx=cx, cy=cy, ux=ux, uy=uy, vx=vx, vy=vy,
            u_cut=u_neg_cut, v_min=v_min, v_max=v_max,
            edge_style=edge_style, amplitude=amplitude, frequency=frequency,
            subdivs=subdivs, seed=seed, envelope=env,
            offset_sign=1.0, u_clamp_max=0.0,
        )

        u_out_pos = u_max + pad
        pos_end = (cx + u_out_pos * ux + v_max * vx, cy + u_out_pos * uy + v_max * vy)
        pos_start = (cx + u_out_pos * ux + v_min * vx, cy + u_out_pos * uy + v_min * vy)
        poly_pos = list(front_pos) + [pos_end, pos_start]

        u_out_neg = u_min - pad
        neg_end = (cx + u_out_neg * ux + v_max * vx, cy + u_out_neg * uy + v_max * vy)
        neg_start = (cx + u_out_neg * ux + v_min * vx, cy + u_out_neg * uy + v_min * vy)
        poly_neg = list(front_neg) + [neg_end, neg_start]

        return [poly_neg, poly_pos], [front_neg, front_pos]

    # Center -> Edges ("5", default): single band opening symmetrically from u = 0
    u_pos = u_half * t
    u_neg = -u_pos

    front_pos = _build_clamped_front_polyline(
        cx=cx, cy=cy, ux=ux, uy=uy, vx=vx, vy=vy,
        u_cut=u_pos, v_min=v_min, v_max=v_max,
        edge_style=edge_style, amplitude=amplitude, frequency=frequency,
        subdivs=subdivs, seed=seed, envelope=env,
        offset_sign=1.0, u_clamp_min=0.0,
    )
    front_neg = _build_clamped_front_polyline(
        cx=cx, cy=cy, ux=ux, uy=uy, vx=vx, vy=vy,
        u_cut=u_neg, v_min=v_min, v_max=v_max,
        edge_style=edge_style, amplitude=amplitude, frequency=frequency,
        subdivs=subdivs, seed=seed, envelope=env,
        offset_sign=-1.0, u_clamp_max=0.0,
    )

    mask_poly = list(front_pos) + list(reversed(front_neg))
    return [mask_poly], [front_neg, front_pos]


# ---------------------------------------------------------------------------
# 1D Canonical Ordering Helper & Engine 3: Blinds
# ---------------------------------------------------------------------------

def order_1d_ranks(n: int, order: str = "normal", seed: int = 1) -> List[int]:
    """Return 0-based activation rank for each item index ``0..n-1`` under canonical 1D order.

    Supported canonical 1D orders:
        ``normal``, ``invert``, ``5`` (center -> edges), ``-5`` (edges -> center),
        ``odd_even``, ``rand``.
    """
    if n <= 1:
        return [0] * max(0, n)

    ord_clean = str(order or "normal").strip().lower()
    indices = list(range(n))

    if ord_clean == "invert":
        ordered = list(reversed(indices))
    elif ord_clean == "5":
        mid = 0.5 * (n - 1)
        ordered = sorted(indices, key=lambda idx: (abs(idx - mid), idx))
    elif ord_clean == "-5":
        mid = 0.5 * (n - 1)
        ordered = sorted(indices, key=lambda idx: (-abs(idx - mid), idx))
    elif ord_clean == "odd_even":
        ordered = [i for i in indices if i % 2 == 0] + [i for i in indices if i % 2 == 1]
    elif ord_clean == "rand":
        ordered = sorted(indices, key=lambda idx: (hash_1d(idx, int(seed)), idx))
    else:
        ordered = indices

    ranks = [0] * n
    for rank, item_idx in enumerate(ordered):
        ranks[item_idx] = rank
    return ranks


def _engine_blinds(
    bbox: Tuple[float, float, float, float],
    t: float,
    angle: float = 0.0,
    slats: int = 6,
    stagger: float = 0.35,
    order: str = "normal",
    edge_style: str = "clean",
    amplitude: float = 12.0,
    frequency: float = 0.08,
    subdivs: int = 0,
    seed: int = 1,
    clean_shape: str = "",
    skip_union: bool = False,
    subpath_offset: Optional[float] = None,
    **kwargs: Any,
) -> Tuple[List[Poly2D], List[Poly2D]]:
    """Generate Venetian blinds reveal masks and active fronts for slats with 0 < t_i < 1."""
    if t <= 0.0:
        return [], []

    style_clean = str(edge_style or "clean").strip().lower()
    eff_amp = 0.0 if style_clean == "clean" else float(amplitude)
    px1, py1, px2, py2, pad = compute_padded_bbox(bbox, amplitude=eff_amp)

    if t >= 1.0 and not skip_union:
        full_rect: Poly2D = [(px1, py1), (px2, py1), (px2, py2), (px1, py2)]
        return [full_rect], []

    cx = 0.5 * (bbox[0] + bbox[2])
    cy = 0.5 * (bbox[1] + bbox[3])

    rad = math.radians(float(angle))
    ux = math.cos(rad)
    uy = math.sin(rad)
    vx = -uy
    vy = ux

    _, ink_pts = _get_ink_geom_cached(clean_shape)
    proj_pts = ink_pts if ink_pts else ((px1, py1), (px2, py1), (px2, py2), (px1, py2))
    u_vals = [(x - cx) * ux + (y - cy) * uy for x, y in proj_pts]
    u_min, u_max = min(u_vals), max(u_vals)
    v_vals = [(x - cx) * vx + (y - cy) * vy for x, y in ((px1, py1), (px2, py1), (px2, py2), (px1, py2))]
    v_min, v_max = min(v_vals), max(v_vals)

    n_slats = max(1, min(128, int(round(float(slats)))))
    stagger_c = max(0.0, min(0.95, float(stagger)))
    ranks = order_1d_ranks(n_slats, order=order, seed=seed)

    slat_span = (u_max - u_min) / float(n_slats)
    dur = max(1e-6, 1.0 - stagger_c)
    seam_bleed = float(subpath_offset) if (skip_union and subpath_offset is not None) else 0.25

    mask_polys: List[Poly2D] = []
    edge_paths: List[Poly2D] = []

    for i in range(n_slats):
        delay = (ranks[i] / float(n_slats - 1)) * stagger_c if n_slats > 1 else 0.0
        t_i = max(0.0, min(1.0, (t - delay) / dur))
        if t_i <= 0.0:
            continue

        u0 = u_min + i * slat_span
        u1 = u0 + slat_span

        if t_i >= 1.0:
            # Keep the outer edge on the last slat exact; apply signed offset only on internal cut seams
            u_end = max(u0 + 0.01, u1 + (seam_bleed if i < n_slats - 1 else 0.0))
            p0 = (cx + u0 * ux + v_min * vx, cy + u0 * uy + v_min * vy)
            p1 = (cx + u_end * ux + v_min * vx, cy + u_end * uy + v_min * vy)
            p2 = (cx + u_end * ux + v_max * vx, cy + u_end * uy + v_max * vy)
            p3 = (cx + u0 * ux + v_max * vx, cy + u0 * uy + v_max * vy)
            mask_polys.append([p0, p1, p2, p3])
            continue

        u_cut = u0 + slat_span * t_i
        env_i = clean_end_envelope(t_i)
        # Scale amplitude subtly so slats do not cross far past adjacent bands
        slat_amp = min(abs(float(amplitude)), slat_span * 0.65) * (1.0 if amplitude >= 0 else -1.0)

        front_i = _build_clamped_front_polyline(
            cx=cx, cy=cy, ux=ux, uy=uy, vx=vx, vy=vy,
            u_cut=u_cut, v_min=v_min, v_max=v_max,
            edge_style=edge_style, amplitude=slat_amp, frequency=frequency,
            subdivs=subdivs, seed=seed + i * 31, envelope=env_i,
            u_clamp_min=u0, u_clamp_max=max(u0 + 0.01, u1 + (seam_bleed if i < n_slats - 1 else 0.0)),
        )

        back_end = (cx + u0 * ux + v_max * vx, cy + u0 * uy + v_max * vy)
        back_start = (cx + u0 * ux + v_min * vx, cy + u0 * uy + v_min * vy)
        mask_polys.append(list(front_i) + [back_end, back_start])
        edge_paths.append(front_i)

    # Merge overlapping slats in onepath mode so PFT_EVENODD clipping never carves seam gaps
    if not skip_union and len(mask_polys) > 1:
        mask_polys = _union_polygons_2d(mask_polys)

    return mask_polys, edge_paths


# ---------------------------------------------------------------------------
# Engine 4: Radial (Circular Expansion / Contraction with Seamless Periodic Edge)
# ---------------------------------------------------------------------------

def _eval_periodic_edge_offset(
    theta: float,
    ref_radius: float,
    edge_style: str = "clean",
    amplitude: float = 12.0,
    frequency: float = 0.08,
    seed: int = 1,
    envelope: float = 1.0,
) -> float:
    """Evaluate seamless 2*pi-periodic radial offset for polar reveal fronts.

    Uses integer cycle counts for ``wave``/``zigzag``/``pixel_steps`` and 2D noise
    sampled on the unit circle ``(cos(theta), sin(theta))`` for organic profiles so
    ``theta == 0`` and ``theta == 2*pi`` join without any seam.
    """
    style = str(edge_style or "clean").strip().lower()
    eff_amp = float(amplitude) * float(envelope)
    if style == "clean" or abs(eff_amp) < 1e-9:
        return 0.0

    freq = max(1e-4, abs(float(frequency)))
    seed_i = int(seed)
    circ = max(16.0, 2.0 * math.pi * max(4.0, float(ref_radius)))
    n_cycles = max(4, min(64, int(round(circ * freq))))

    if style == "wave":
        return math.sin(theta * n_cycles) * eff_amp

    if style == "zigzag":
        phase = ((theta / (2.0 * math.pi)) * n_cycles) % 1.0
        tri = 4.0 * abs(phase - 0.5) - 1.0
        return tri * eff_amp

    cx_n = math.cos(theta)
    cy_n = math.sin(theta)
    noise_scale = max(1.2, min(12.0, n_cycles * 0.25))

    if style == "jagged":
        return fbm_2d(cx_n * noise_scale, cy_n * noise_scale, seed_i, octaves=3) * eff_amp

    if style == "brush":
        low = value_noise_2d(cx_n * noise_scale * 0.65, cy_n * noise_scale * 0.65, seed_i)
        broad = value_noise_2d(cx_n * noise_scale * 0.35, cy_n * noise_scale * 0.35, seed_i + 37)
        return (low * 0.7 + broad * 0.3) * eff_amp

    if style == "burn":
        base = fbm_2d(cx_n * noise_scale, cy_n * noise_scale, seed_i, octaves=3)
        ridge = ((1.0 - abs(base)) ** 2) * 2.0 - 1.0
        bite = fbm_2d(cx_n * noise_scale * 2.1, cy_n * noise_scale * 2.1, seed_i + 73, octaves=2)
        return (ridge * 0.6 + base * 0.25 + bite * 0.15) * eff_amp

    if style == "pixel_steps":
        n_steps = max(8, min(96, n_cycles * 2))
        step_idx = int(math.floor(((theta % (2.0 * math.pi)) / (2.0 * math.pi)) * n_steps)) % n_steps
        raw = hash_1d(step_idx, seed_i)
        quantized = round(raw * 3.0) / 3.0
        return quantized * eff_amp

    return 0.0


def _build_radial_contour(
    cx: float,
    cy: float,
    radius: float,
    edge_style: str,
    amplitude: float,
    frequency: float,
    subdivs: int,
    seed: int,
    envelope: float,
    ref_radius: float,
    offset_sign: float = 1.0,
) -> Poly2D:
    """Build a closed-order polygon ring around ``(cx, cy)`` with seamless edge offset."""
    style = str(edge_style or "clean").strip().lower()
    sub_i = int(round(subdivs))
    if sub_i <= 0:
        n_seg = 16 if style == "clean" else 24
    else:
        n_seg = max(16, min(512, sub_i))
        if style != "clean" and n_seg < 32:
            n_seg = 32

    pts: Poly2D = []
    prev_r: Optional[float] = None
    two_pi = 2.0 * math.pi

    for k in range(n_seg):
        theta = (k / float(n_seg)) * two_pi
        dr = _eval_periodic_edge_offset(
            theta=theta,
            ref_radius=ref_radius,
            edge_style=style,
            amplitude=amplitude,
            frequency=frequency,
            seed=seed,
            envelope=envelope,
        ) * offset_sign
        r_k = max(0.5, radius + dr)

        if style == "pixel_steps" and prev_r is not None and abs(r_k - prev_r) > 1e-4:
            pts.append((cx + prev_r * math.cos(theta), cy + prev_r * math.sin(theta)))

        pts.append((cx + r_k * math.cos(theta), cy + r_k * math.sin(theta)))
        prev_r = r_k

    # Close stair step cleanly back to the starting angle
    if style == "pixel_steps" and prev_r is not None and pts:
        r0 = math.hypot(pts[0][0] - cx, pts[0][1] - cy)
        if abs(r0 - prev_r) > 1e-4:
            pts.append((cx + prev_r, cy))

    return pts


def _engine_radial(
    bbox: Tuple[float, float, float, float],
    t: float,
    order: str = "5",
    edge_style: str = "clean",
    amplitude: float = 12.0,
    frequency: float = 0.08,
    subdivs: int = 0,
    seed: int = 1,
    clean_shape: str = "",
    skip_union: bool = False,
    subpath_offset: Optional[float] = None,
    **kwargs: Any,
) -> Tuple[List[Poly2D], List[Poly2D]]:
    """Generate circular radial reveal mask(s) and closed active perimeter edge path.

    Fits ``[r_min, r_max]`` directly to the real ink geometry so hollow centers and
    non-square shapes animate smoothly from t=0.0 to t=1.0 without wasted frames.
    """
    if t <= 0.0:
        return [], []

    style_clean = str(edge_style or "clean").strip().lower()
    eff_amp = 0.0 if style_clean == "clean" else float(amplitude)
    px1, py1, px2, py2, pad = compute_padded_bbox(bbox, amplitude=eff_amp)
    full_rect: Poly2D = [(px1, py1), (px2, py1), (px2, py2), (px1, py2)]

    if t >= 1.0:
        return [full_rect], []

    cx = 0.5 * (bbox[0] + bbox[2])
    cy = 0.5 * (bbox[1] + bbox[3])

    ink_polys, ink_pts = _get_ink_geom_cached(clean_shape)
    if ink_pts:
        r_max = max(math.hypot(x - cx, y - cy) for x, y in ink_pts) + (0.5 if style_clean == "clean" else abs(eff_amp))
        r_min = 0.0 if _point_in_ink(cx, cy, ink_polys) else _min_dist_to_ink_edges(cx, cy, ink_polys)
        if r_max <= r_min:
            r_max = r_min + 1.0
    else:
        r_min = 0.0
        r_max = 0.5 * math.hypot(px2 - px1, py2 - py1) + pad

    ord_clean = str(order or "5").strip().lower()
    env = clean_end_envelope(t)

    if ord_clean == "-5":
        # Edges -> Center: shrinking circular hole carved out of the padded bounding box
        r_cur = r_max - (r_max - r_min) * t
        ring_poly = _build_radial_contour(
            cx=cx, cy=cy, radius=r_cur,
            edge_style=edge_style, amplitude=amplitude, frequency=frequency,
            subdivs=subdivs, seed=seed, envelope=env,
            ref_radius=max(12.0, r_max * 0.5), offset_sign=-1.0,
        )
        hole_poly = list(reversed(ring_poly))
        closed_edge = list(ring_poly) + [ring_poly[0]]
        return [full_rect, hole_poly], [closed_edge]

    # Center -> Edges ("5", default): expanding circular disk from real ink inner radius
    r_cur = r_min + (r_max - r_min) * t
    ring_poly = _build_radial_contour(
        cx=cx, cy=cy, radius=r_cur,
        edge_style=edge_style, amplitude=amplitude, frequency=frequency,
        subdivs=subdivs, seed=seed, envelope=env,
        ref_radius=max(12.0, r_max * 0.5), offset_sign=1.0,
    )
    closed_edge = list(ring_poly) + [ring_poly[0]]
    return [ring_poly], [closed_edge]


# ---------------------------------------------------------------------------
# Engine 5: Clock (Sonar Angular Sweep with Matched Endpoints)
# ---------------------------------------------------------------------------

def _build_clock_spoke(
    cx: float,
    cy: float,
    theta: float,
    r_outer: float,
    edge_style: str,
    amplitude: float,
    frequency: float,
    subdivs: int,
    seed: int,
    envelope: float,
    offset_sign: float = 1.0,
    max_half_angle: float = math.pi * 0.5,
) -> Poly2D:
    """Build a radial spoke from ``(cx, cy)`` to ``r_outer`` with tangential edge offset.

    Pins offset to zero at the pivot (``r = 0``) and clamps tangential deflection so
    opposing spokes cannot cross or self-intersect near ``t = 0.0`` or ``t = 1.0``.
    """
    style = str(edge_style or "clean").strip().lower()
    if style == "clean" or abs(amplitude * envelope) < 1e-6:
        return [(cx, cy), (cx + r_outer * math.cos(theta), cy + r_outer * math.sin(theta))]

    sub_i = int(round(subdivs))
    n_sub = (20 if style in ("zigzag", "pixel_steps") else 16) if sub_i <= 0 else max(6, min(256, sub_i))
    cos_t = math.cos(theta)
    sin_t = math.sin(theta)
    # Unit tangent vector perpendicular to radial spoke
    tx = -sin_t
    ty = cos_t

    r_pin = max(4.0, r_outer * 0.1)
    safe_tan = math.tan(max(0.0, min(math.pi * 0.45, max_half_angle * 0.42)))

    pts: Poly2D = []
    prev_dn: Optional[float] = None

    for k in range(n_sub + 1):
        frac = k / float(n_sub)
        r_k = r_outer * frac
        if k == 0:
            pts.append((cx, cy))
            prev_dn = 0.0
            continue

        pivot_fade = smoothstep(0.0, r_pin, r_k)
        raw_dn = eval_edge_offset(
            s=r_k,
            edge_style=style,
            amplitude=amplitude,
            frequency=frequency,
            seed=seed,
            envelope=envelope * pivot_fade,
        ) * offset_sign

        max_dn = r_k * safe_tan
        dn = max(-max_dn, min(max_dn, raw_dn))

        if style == "pixel_steps" and prev_dn is not None and abs(dn - prev_dn) > 1e-4:
            pts.append((cx + r_k * cos_t + prev_dn * tx, cy + r_k * sin_t + prev_dn * ty))

        pts.append((cx + r_k * cos_t + dn * tx, cy + r_k * sin_t + dn * ty))
        prev_dn = dn

    return pts


def _engine_clock(
    bbox: Tuple[float, float, float, float],
    t: float,
    angle: float = 0.0,
    order: str = "cw",
    edge_style: str = "clean",
    amplitude: float = 12.0,
    frequency: float = 0.08,
    subdivs: int = 0,
    seed: int = 1,
    **kwargs: Any,
) -> Tuple[List[Poly2D], List[Poly2D]]:
    """Generate sonar clock-sweep sector mask and moving spoke(s) in ``Edge Path``.

    Supports:
        - ``order == "cw"`` (default): sweeps clockwise from ``angle`` (Y-down screen space).
        - ``order == "ccw"``: sweeps counter-clockwise from ``angle``.
        - ``order == "mirror"``: symmetric double fan expanding from ``angle`` on both sides.
    """
    if t <= 0.0:
        return [], []

    style_clean = str(edge_style or "clean").strip().lower()
    eff_amp = 0.0 if style_clean == "clean" else float(amplitude)
    px1, py1, px2, py2, pad = compute_padded_bbox(bbox, amplitude=eff_amp)

    if t >= 1.0:
        full_rect: Poly2D = [(px1, py1), (px2, py1), (px2, py2), (px1, py2)]
        return [full_rect], []

    cx = 0.5 * (bbox[0] + bbox[2])
    cy = 0.5 * (bbox[1] + bbox[3])
    r_outer = 0.5 * math.hypot(px2 - px1, py2 - py1) + pad

    ord_clean = str(order or "cw").strip().lower()
    # Subtract 90 deg only? No: keep canonical trig convention (0 deg = +X, 90 deg = +Y)
    # matching wipe/split_center/blinds so angle=0 is consistent across all Reveal engines.
    start_rad = math.radians(float(angle))
    env = clean_end_envelope(t)

    if ord_clean == "mirror":
        half_sweep = math.pi * t
        a_start = start_rad - half_sweep
        a_end = start_rad + half_sweep
        sweep = 2.0 * half_sweep
        gap_angle = 2.0 * math.pi - sweep
        safe_half = min(sweep, gap_angle)
    elif ord_clean == "ccw":
        sweep = -2.0 * math.pi * t
        a_start = start_rad
        a_end = start_rad + sweep
        abs_sweep = abs(sweep)
        safe_half = min(abs_sweep, 2.0 * math.pi - abs_sweep)
    else:
        sweep = 2.0 * math.pi * t
        a_start = start_rad
        a_end = start_rad + sweep
        abs_sweep = abs(sweep)
        safe_half = min(abs_sweep, 2.0 * math.pi - abs_sweep)

    if ord_clean == "mirror":
        spoke_start = _build_clock_spoke(
            cx=cx, cy=cy, theta=a_start, r_outer=r_outer,
            edge_style=edge_style, amplitude=amplitude, frequency=frequency,
            subdivs=subdivs, seed=seed, envelope=env,
            offset_sign=-1.0, max_half_angle=safe_half,
        )
        spoke_end = _build_clock_spoke(
            cx=cx, cy=cy, theta=a_end, r_outer=r_outer,
            edge_style=edge_style, amplitude=amplitude, frequency=frequency,
            subdivs=subdivs, seed=seed + 17, envelope=env,
            offset_sign=1.0, max_half_angle=safe_half,
        )
        edge_paths = [spoke_start, spoke_end]
    else:
        # Both start and moving spokes share coupled envelope so 0 deg == 360 deg cleanly
        sign_s = 1.0 if ord_clean == "ccw" else -1.0
        spoke_start = _build_clock_spoke(
            cx=cx, cy=cy, theta=a_start, r_outer=r_outer,
            edge_style=edge_style, amplitude=amplitude, frequency=frequency,
            subdivs=subdivs, seed=seed, envelope=env,
            offset_sign=sign_s, max_half_angle=safe_half,
        )
        spoke_end = _build_clock_spoke(
            cx=cx, cy=cy, theta=a_end, r_outer=r_outer,
            edge_style=edge_style, amplitude=amplitude, frequency=frequency,
            subdivs=subdivs, seed=seed, envelope=env,
            offset_sign=-sign_s, max_half_angle=safe_half,
        )
        # Edge Path strictly emits the moving sweep spoke (not the static start spoke or outer arc)
        edge_paths = [spoke_end]

    # Sample the outer circular arc connecting spoke_start[-1] to spoke_end[-1]
    base_arc_n = 16 if int(round(subdivs)) <= 0 else max(16, int(round(subdivs)))
    arc_steps = max(4 if int(round(subdivs)) <= 0 else 8, int(round(base_arc_n * (abs(a_end - a_start) / (2.0 * math.pi)))))
    arc_pts: Poly2D = []
    for k in range(1, arc_steps):
        frac = k / float(arc_steps)
        ang = a_start + (a_end - a_start) * frac
        arc_pts.append((cx + r_outer * math.cos(ang), cy + r_outer * math.sin(ang)))

    mask_poly = list(spoke_start) + arc_pts + list(reversed(spoke_end[1:]))
    return [mask_poly], edge_paths


# ---------------------------------------------------------------------------
# Engine 6: Shaped Iris (Custom Shape Scaled from Anchor)
# ---------------------------------------------------------------------------

def _default_star_iris_poly(points: int = 5, inner_ratio: float = 0.45) -> Poly2D:
    """Return a canonical 5-point star centered at ``(0, 0)`` with unit outer radius."""
    n = max(3, int(points))
    poly: Poly2D = []
    for k in range(n * 2):
        ang = -math.pi * 0.5 + (k * math.pi / float(n))
        r = 1.0 if (k % 2 == 0) else inner_ratio
        poly.append((r * math.cos(ang), r * math.sin(ang)))
    return poly


def _resample_closed_poly(poly: Poly2D, n_samples: int) -> Tuple[Poly2D, float]:
    """Uniformly resample a closed polygon by arc length."""
    if len(poly) < 3:
        return list(poly), 0.0
    m = len(poly)
    cum = [0.0]
    total = 0.0
    for i in range(m):
        p0 = poly[i]
        p1 = poly[(i + 1) % m]
        seg = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        total += seg
        cum.append(total)
    if total < 1e-6:
        return list(poly), 0.0

    count = max(12, min(512, int(n_samples)))
    out: Poly2D = []
    seg_idx = 0
    for k in range(count):
        target = (k / float(count)) * total
        while seg_idx < m - 1 and cum[seg_idx + 1] < target:
            seg_idx += 1
        seg_len = cum[seg_idx + 1] - cum[seg_idx]
        p0 = poly[seg_idx]
        p1 = poly[(seg_idx + 1) % m]
        frac = (target - cum[seg_idx]) / seg_len if seg_len > 1e-9 else 0.0
        out.append((p0[0] + (p1[0] - p0[0]) * frac, p0[1] + (p1[1] - p0[1]) * frac))
    return out, total


def _perturb_closed_poly(
    poly: Poly2D,
    cx: float,
    cy: float,
    edge_style: str,
    amplitude: float,
    frequency: float,
    subdivs: int,
    seed: int,
    envelope: float,
    offset_sign: float = 1.0,
) -> Poly2D:
    """Apply seamless periodic edge offset along radial/normal directions of a closed polygon."""
    style = str(edge_style or "clean").strip().lower()
    if style == "clean" or abs(amplitude * envelope) < 1e-6:
        return list(poly)

    sub_i = int(round(subdivs))
    n_seg = max(len(poly), 24 if sub_i <= 0 else max(32, min(512, sub_i)))
    sampled, total_len = _resample_closed_poly(poly, n_seg)
    if len(sampled) < 3 or total_len < 1e-6:
        return list(poly)

    ref_radius = max(12.0, total_len / (2.0 * math.pi))
    two_pi = 2.0 * math.pi
    pts: Poly2D = []
    n_pts = len(sampled)
    prev_dn: Optional[float] = None

    for k in range(n_pts):
        theta = (k / float(n_pts)) * two_pi
        dn = _eval_periodic_edge_offset(
            theta=theta,
            ref_radius=ref_radius,
            edge_style=style,
            amplitude=amplitude,
            frequency=frequency,
            seed=seed,
            envelope=envelope,
        ) * offset_sign

        p = sampled[k]
        p_prev = sampled[(k - 1) % n_pts]
        p_next = sampled[(k + 1) % n_pts]
        tx = p_next[0] - p_prev[0]
        ty = p_next[1] - p_prev[1]
        t_len = math.hypot(tx, ty)
        if t_len > 1e-6:
            # Outward-oriented normal pointing away from polygon center
            nx, ny = -ty / t_len, tx / t_len
            if nx * (p[0] - cx) + ny * (p[1] - cy) < 0.0:
                nx, ny = -nx, -ny
        else:
            dx = p[0] - cx
            dy = p[1] - cy
            d_len = max(1e-6, math.hypot(dx, dy))
            nx, ny = dx / d_len, dy / d_len

        if style == "pixel_steps" and prev_dn is not None and abs(dn - prev_dn) > 1e-4:
            pts.append((p[0] + nx * prev_dn, p[1] + ny * prev_dn))

        pts.append((p[0] + nx * dn, p[1] + ny * dn))
        prev_dn = dn

    return pts


def _parse_iris_contours(iris_shape: str) -> List[Poly2D]:
    """Parse ``iris_shape`` into normalized unit-scale polygons centered at ``(0, 0)``."""
    raw_contours: List[Poly2D] = []
    if iris_shape and str(iris_shape).strip():
        try:
            from domain.clipper_engine import ClipperEngine

            parsed = ClipperEngine.parse_assdraw(str(iris_shape).strip())
            for cnt in parsed:
                if len(cnt) >= 3:
                    pts = [(float(p[0]), float(p[1])) for p in cnt]
                    # Drop duplicate closing vertex if present
                    if len(pts) > 3 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-3:
                        pts = pts[:-1]
                    if len(pts) >= 3:
                        raw_contours.append(pts)
        except Exception:
            raw_contours = []

    if not raw_contours:
        return [_default_star_iris_poly(points=5, inner_ratio=0.45)]

    all_xs = [p[0] for c in raw_contours for p in c]
    all_ys = [p[1] for c in raw_contours for p in c]
    icx = 0.5 * (min(all_xs) + max(all_xs))
    icy = 0.5 * (min(all_ys) + max(all_ys))
    max_r = max(1e-4, max(math.hypot(p[0] - icx, p[1] - icy) for c in raw_contours for p in c))

    norm_contours: List[Poly2D] = []
    for c in raw_contours:
        norm_contours.append([((p[0] - icx) / max_r, (p[1] - icy) / max_r) for p in c])
    return norm_contours


def _poly_min_origin_dist(poly: Poly2D) -> float:
    """Estimate minimum distance from origin (0, 0) to edges of a normalized iris polygon."""
    if len(poly) < 3:
        return 1.0
    min_d = float("inf")
    m = len(poly)
    for i in range(m):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % m]
        dx = bx - ax
        dy = by - ay
        denom = dx * dx + dy * dy
        if denom < 1e-12:
            d = math.hypot(ax, ay)
        else:
            u = max(0.0, min(1.0, -(ax * dx + ay * dy) / denom))
            d = math.hypot(ax + u * dx, ay + u * dy)
        if d < min_d:
            min_d = d
    return min_d if math.isfinite(min_d) else 1.0


def _point_in_poly(px: float, py: float, poly: Poly2D) -> bool:
    """Ray-casting point-in-polygon test (even-odd rule)."""
    inside = False
    m = len(poly)
    if m < 3:
        return False
    j = m - 1
    for i in range(m):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _find_iris_cover_scale(
    norm_poly: Poly2D,
    bbox_half_w: float,
    bbox_half_h: float,
    cos_a: float,
    sin_a: float,
    fallback_max: float,
) -> float:
    """Binary-search the tightest scale where ``norm_poly`` encloses all 4 bbox corners."""
    corners = (
        (-bbox_half_w, -bbox_half_h),
        (bbox_half_w, -bbox_half_h),
        (bbox_half_w, bbox_half_h),
        (-bbox_half_w, bbox_half_h),
    )
    # Transform corners into unrotated normalized iris space
    local_corners = [
        (cx_ * cos_a + cy_ * sin_a, -cx_ * sin_a + cy_ * cos_a)
        for cx_, cy_ in corners
    ]
    lo = 0.0
    hi = fallback_max
    # Also ensure corners are inside at hi; expand slightly if needed
    for _ in range(4):
        if all(_point_in_poly(lx / hi, ly / hi, norm_poly) for lx, ly in local_corners):
            break
        hi *= 1.35
    for _ in range(18):
        mid = 0.5 * (lo + hi)
        if mid > 1e-6 and all(_point_in_poly(lx / mid, ly / mid, norm_poly) for lx, ly in local_corners):
            hi = mid
        else:
            lo = mid
    return hi * 1.04


def _engine_shaped_iris(
    bbox: Tuple[float, float, float, float],
    t: float,
    iris_shape: str = "",
    angle: float = 0.0,
    order: str = "5",
    edge_style: str = "clean",
    amplitude: float = 12.0,
    frequency: float = 0.08,
    subdivs: int = 0,
    seed: int = 1,
    clean_shape: str = "",
    skip_union: bool = False,
    subpath_offset: Optional[float] = None,
    **kwargs: Any,
) -> Tuple[List[Poly2D], List[Poly2D]]:
    """Generate centered custom-shape iris reveal mask(s) and closed perimeter Edge Path."""
    if t <= 0.0:
        return [], []

    style_clean = str(edge_style or "clean").strip().lower()
    eff_amp = 0.0 if style_clean == "clean" else float(amplitude)
    px1, py1, px2, py2, pad = compute_padded_bbox(bbox, amplitude=eff_amp)
    full_rect: Poly2D = [(px1, py1), (px2, py1), (px2, py2), (px1, py2)]

    if t >= 1.0:
        return [full_rect], []

    cx = 0.5 * (bbox[0] + bbox[2])
    cy = 0.5 * (bbox[1] + bbox[3])
    half_w = 0.5 * (px2 - px1)
    half_h = 0.5 * (py2 - py1)
    r_diag = math.hypot(half_w, half_h) + pad

    rad = math.radians(float(angle))
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)

    norm_contours = _parse_iris_contours(iris_shape)
    outer_inradius = max(0.32, _poly_min_origin_dist(norm_contours[0]))
    ink_polys, ink_pts = _get_ink_geom_cached(clean_shape)
    if ink_pts:
        # Fit iris scale strictly to the real ink vertices instead of padded bbox corners
        local_pts = [
            ((px - cx) * cos_a + (py - cy) * sin_a, -(px - cx) * sin_a + (py - cy) * cos_a)
            for px, py in ink_pts
        ]
        # Subsample only if extremely dense for speed
        if len(local_pts) > 256:
            step = max(1, len(local_pts) // 256)
            test_pts = local_pts[::step]
        else:
            test_pts = local_pts
        lo_s = 0.0
        hi_s = r_diag / outer_inradius
        for _ in range(4):
            if all(_point_in_poly(lx / hi_s, ly / hi_s, norm_contours[0]) for lx, ly in test_pts):
                break
            hi_s *= 1.35
        for _ in range(16):
            mid_s = 0.5 * (lo_s + hi_s)
            if mid_s > 1e-6 and all(_point_in_poly(lx / mid_s, ly / mid_s, norm_contours[0]) for lx, ly in test_pts):
                hi_s = mid_s
            else:
                lo_s = mid_s
        scale_max = hi_s * (1.01 if style_clean == "clean" else 1.03)
        if _point_in_ink(cx, cy, ink_polys):
            scale_min = 0.0
        else:
            # Find tightest scale where the iris first touches any real ink vertex
            lo_m = 0.0
            hi_m = scale_max
            for _ in range(12):
                mid_m = 0.5 * (lo_m + hi_m)
                if mid_m > 1e-6 and any(_point_in_poly(lx / mid_m, ly / mid_m, norm_contours[0]) for lx, ly in test_pts):
                    hi_m = mid_m
                else:
                    lo_m = mid_m
            scale_min = lo_m
    else:
        scale_min = 0.0
        scale_max = _find_iris_cover_scale(
            norm_poly=norm_contours[0],
            bbox_half_w=half_w,
            bbox_half_h=half_h,
            cos_a=cos_a,
            sin_a=sin_a,
            fallback_max=r_diag / outer_inradius,
        )

    ord_clean = str(order or "5").strip().lower()
    scale_cur = (scale_max - (scale_max - scale_min) * t) if ord_clean == "-5" else (scale_min + (scale_max - scale_min) * t)
    if scale_cur < 0.25:
        return [], []

    env = clean_end_envelope(t)
    offset_sign = -1.0 if ord_clean == "-5" else 1.0

    scaled_polys: List[Poly2D] = []
    edge_paths: List[Poly2D] = []
    for idx, c in enumerate(norm_contours):
        pts: Poly2D = [
            (
                cx + (x * cos_a - y * sin_a) * scale_cur,
                cy + (x * sin_a + y * cos_a) * scale_cur,
            )
            for x, y in c
        ]
        # Perturb contours with seamless periodic edge displacement
        pts = _perturb_closed_poly(
            poly=pts,
            cx=cx,
            cy=cy,
            edge_style=edge_style,
            amplitude=amplitude,
            frequency=frequency,
            subdivs=subdivs,
            seed=seed + idx * 41,
            envelope=env,
            offset_sign=offset_sign,
        )
        scaled_polys.append(pts)
        edge_paths.append(list(pts) + [pts[0]])

    if ord_clean == "-5":
        # Edges -> Center: use an outer frame guaranteed to enclose the shrinking iris tips
        outer_r = max(half_w, half_h) + max(pad, scale_cur + abs(float(amplitude)) + 4.0)
        outer_box: Poly2D = [
            (cx - outer_r, cy - outer_r),
            (cx + outer_r, cy - outer_r),
            (cx + outer_r, cy + outer_r),
            (cx - outer_r, cy + outer_r),
        ]
        return [outer_box] + [list(reversed(p)) for p in scaled_polys], edge_paths

    return scaled_polys, edge_paths


# ---------------------------------------------------------------------------
# Boolean Union Helper & Engine 7: Ink Drops (Organic Merging Blots)
# ---------------------------------------------------------------------------

def _resolve_subpath_bleed(default_bleed: float, skip_union: bool, subpath_offset: Optional[float]) -> float:
    """Return user-controlled signed overlap/gap bleed in subpaths mode, or default_bleed in onepath mode."""
    if skip_union and subpath_offset is not None:
        return float(subpath_offset)
    return float(default_bleed)


def _expand_rect_bleed(rect: Poly2D, delta: float) -> Poly2D:
    """Expand or shrink an axis-aligned rectangle polygon by delta pixels per side."""
    if abs(delta) < 1e-9 or len(rect) < 4:
        return list(rect)
    xs = [p[0] for p in rect]
    ys = [p[1] for p in rect]
    x0, x1 = min(xs) - delta, max(xs) + delta
    y0, y1 = min(ys) - delta, max(ys) + delta
    if x1 <= x0 or y1 <= y0:
        return list(rect)
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _union_polygons_2d(polys: Sequence[Poly2D], scale: float = 1000.0) -> List[Poly2D]:
    """Compute a 2D boolean union of float polygons via pyclipper (non-zero fill)."""
    valid = [p for p in polys if p and len(p) >= 3]
    if not valid:
        return []
    if len(valid) == 1:
        return [list(valid[0])]
    try:
        import pyclipper

        pc = pyclipper.Pyclipper()
        for p in valid:
            ip = [(int(round(x * scale)), int(round(y * scale))) for x, y in p]
            if len(ip) >= 3:
                pc.AddPath(ip, pyclipper.PT_SUBJECT, True)
        solution = pc.Execute(pyclipper.CT_UNION, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO)
        if not solution:
            return []
        return [[(pt[0] / scale, pt[1] / scale) for pt in path] for path in solution if len(path) >= 3]
    except Exception:
        return [list(p) for p in valid]


def _generate_ink_drop_centers(
    bbox: Tuple[float, float, float, float],
    n_drops: int,
    seed: int,
) -> List[Point2D]:
    """Generate deterministic stratified drop centers across ``bbox``."""
    x1, y1, x2, y2 = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
    w = max(1.0, x2 - x1)
    h = max(1.0, y2 - y1)
    cx = 0.5 * (x1 + x2)
    cy = 0.5 * (y1 + y2)

    if n_drops <= 1:
        return [(cx, cy)]

    aspect = w / h
    cols = max(1, int(round(math.sqrt(n_drops * aspect))))
    rows = max(1, int(math.ceil(n_drops / float(cols))))
    cell_w = w / float(cols)
    cell_h = h / float(rows)

    candidates: List[Point2D] = []
    idx = 0
    for r in range(rows):
        for c in range(cols):
            jx = 0.36 * hash_2d(c, r, seed + 19)
            jy = 0.36 * hash_2d(c, r, seed + 53)
            px = x1 + (c + 0.5 + jx) * cell_w
            py = y1 + (r + 0.5 + jy) * cell_h
            candidates.append((px, py))
            idx += 1

    # Select n_drops deterministically while preserving spatial coverage
    if len(candidates) > n_drops:
        picked = sorted(
            range(len(candidates)),
            key=lambda k: hash_1d(k, seed + 107),
        )[:n_drops]
        candidates = [candidates[k] for k in sorted(picked)]

    return candidates


def _order_ink_drop_centers(
    centers: List[Point2D],
    cx: float,
    cy: float,
    order: str,
    seed: int,
) -> List[Point2D]:
    """Order drop centers under canonical 1D orders with spatial tie-breaking."""
    n = len(centers)
    if n <= 1:
        return list(centers)

    ord_clean = str(order or "normal").strip().lower()
    if ord_clean == "5":
        return sorted(centers, key=lambda p: (math.hypot(p[0] - cx, p[1] - cy), p[0]))
    if ord_clean == "-5":
        return sorted(centers, key=lambda p: (-math.hypot(p[0] - cx, p[1] - cy), p[0]))

    base_sorted = sorted(centers, key=lambda p: (p[0], p[1]))
    ranks = order_1d_ranks(n, order=ord_clean, seed=seed)
    ordered: List[Optional[Point2D]] = [None] * n
    for i, r in enumerate(ranks):
        ordered[r] = base_sorted[i]
    return [p for p in ordered if p is not None]


_INK_DROPS_CENTERS_CACHE: "OrderedDict[Tuple[Any, ...], List[Point2D]]" = OrderedDict()
_NOISE_DISSOLVE_CACHE: "OrderedDict[Tuple[Any, ...], Tuple[List[Tuple[float, float, float, float]], List[float]]]" = OrderedDict()
_HALFTONE_GRID_CACHE: "OrderedDict[Tuple[Any, ...], Tuple[List[Point2D], List[float]]]" = OrderedDict()
_BLOCKS_GRID_CACHE: "OrderedDict[Tuple[Any, ...], Tuple[List[Tuple[float, float, float, float]], List[int]]]" = OrderedDict()
_BRUSH_STROKE_PATH_CACHE: "OrderedDict[Tuple[Any, ...], List[Poly2D]]" = OrderedDict()
_BRUSH_COVER_RADIUS_CACHE: "OrderedDict[Tuple[Any, ...], float]" = OrderedDict()
_INK_GEOM_CACHE: "OrderedDict[Tuple[int, int], Tuple[List[Poly2D], List[Point2D]]]" = OrderedDict()
_MAX_REVEAL_ENGINE_CACHE = 256
_MAX_BRUSH_STROKE_CACHE = 4096


def _get_ink_geom_cached(clean_shape: str) -> Tuple[List[Poly2D], List[Point2D]]:
    """Parse and LRU-cache real ink polygons and flattened vertices for ``clean_shape``."""
    s = str(clean_shape or "").strip()
    if not s:
        return [], []
    key = (hash(s), len(s))
    cached = _INK_GEOM_CACHE.get(key)
    if cached is not None:
        _INK_GEOM_CACHE.move_to_end(key)
        return cached

    from domain.clipper_engine import ClipperEngine

    cnts = ClipperEngine.parse_assdraw(s, bezier_steps=8, min_points=3)
    polys: List[Poly2D] = []
    pts: List[Point2D] = []
    for c in cnts:
        if len(c) < 3:
            continue
        poly: Poly2D = [(float(p[0]), float(p[1])) for p in c]
        if len(poly) > 3 and math.hypot(poly[0][0] - poly[-1][0], poly[0][1] - poly[-1][1]) < 1e-3:
            poly = poly[:-1]
        if len(poly) >= 3:
            polys.append(poly)
            pts.extend(poly)

    res = (polys, pts)
    _INK_GEOM_CACHE[key] = res
    if len(_INK_GEOM_CACHE) > _MAX_REVEAL_ENGINE_CACHE:
        _INK_GEOM_CACHE.popitem(last=False)
    return res


def _point_in_ink(px: float, py: float, ink_polys: Sequence[Poly2D]) -> bool:
    """Even-odd point-in-ink test across all subject contours (preserves holes)."""
    inside = False
    for poly in ink_polys:
        m = len(poly)
        if m < 3:
            continue
        j = m - 1
        for i in range(m):
            xi, yi = poly[i]
            xj, yj = poly[j]
            if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-12) + xi):
                inside = not inside
            j = i
    return inside


def _min_dist_to_ink_edges(px: float, py: float, ink_polys: Sequence[Poly2D]) -> float:
    """Return exact minimum Euclidean distance from ``(px, py)`` to any ink contour edge."""
    min_d2 = float("inf")
    for poly in ink_polys:
        m = len(poly)
        if m < 2:
            continue
        for i in range(m):
            ax, ay = poly[i]
            bx, by = poly[(i + 1) % m]
            dx = bx - ax
            dy = by - ay
            denom = dx * dx + dy * dy
            if denom < 1e-12:
                d2 = (px - ax) * (px - ax) + (py - ay) * (py - ay)
            else:
                u = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denom))
                qx = ax + u * dx
                qy = ay + u * dy
                d2 = (px - qx) * (px - qx) + (py - qy) * (py - qy)
            if d2 < min_d2:
                min_d2 = d2
    return math.sqrt(min_d2) if math.isfinite(min_d2) else 0.0


def _cell_hits_ink(
    rx0: float,
    ry0: float,
    rx1: float,
    ry1: float,
    ink_polys: Sequence[Poly2D],
    ink_pts: Sequence[Point2D],
) -> bool:
    """Return True if an axis-aligned cell overlaps or touches the real ink shape."""
    if not ink_polys:
        return True
    # Fast check: cell center or corners inside ink
    ccx = 0.5 * (rx0 + rx1)
    ccy = 0.5 * (ry0 + ry1)
    if _point_in_ink(ccx, ccy, ink_polys):
        return True
    for px, py in ((rx0, ry0), (rx1, ry0), (rx1, ry1), (rx0, ry1)):
        if _point_in_ink(px, py, ink_polys):
            return True
    # Fast check: any ink vertex inside cell
    for px, py in ink_pts:
        if rx0 <= px <= rx1 and ry0 <= py <= ry1:
            return True
    # Edge crossing test via sampling/segment-AABB check
    for poly in ink_polys:
        m = len(poly)
        for i in range(m):
            ax, ay = poly[i]
            bx, by = poly[(i + 1) % m]
            if max(ax, bx) < rx0 or min(ax, bx) > rx1 or max(ay, by) < ry0 or min(ay, by) > ry1:
                continue
            # Liang-Barsky segment-AABB overlap
            dx = bx - ax
            dy = by - ay
            t0, t1 = 0.0, 1.0
            hit = True
            for p_val, q_val in (
                (-dx, ax - rx0),
                (dx, rx1 - ax),
                (-dy, ay - ry0),
                (dy, ry1 - ay),
            ):
                if abs(p_val) < 1e-12:
                    if q_val < 0.0:
                        hit = False
                        break
                else:
                    r_val = q_val / p_val
                    if p_val < 0.0:
                        if r_val > t1:
                            hit = False
                            break
                        if r_val > t0:
                            t0 = r_val
                    else:
                        if r_val < t0:
                            hit = False
                            break
                        if r_val < t1:
                            t1 = r_val
            if hit:
                return True
    return False


def _build_ink_blot_poly(
    dx: float,
    dy: float,
    radius: float,
    amplitude: float,
    frequency: float,
    subdivs: int,
    seed: int,
    envelope: float,
    edge_style: str = "clean",
) -> Poly2D:
    """Build a single closed ink drop polygon centered at ``(dx, dy)``.

    Uses the signature smooth lobe+FBM blot profile when ``edge_style == "clean"``
    and dispatches to ``_eval_periodic_edge_offset`` for the 6 stylized edge profiles.
    """
    style = str(edge_style or "clean").strip().lower()
    sub_i = int(round(subdivs))
    if sub_i <= 0:
        n_seg = 24 if style in ("zigzag", "pixel_steps") else 16
    else:
        n_seg = max(16, min(128, sub_i))
    two_pi = 2.0 * math.pi
    eff_amp = abs(float(amplitude)) * float(envelope)
    freq = max(0.01, abs(float(frequency)))

    if style != "clean":
        pts: Poly2D = []
        prev_r: Optional[float] = None
        ref_r = max(12.0, float(radius))
        for k in range(n_seg):
            theta = (k / float(n_seg)) * two_pi
            dr = _eval_periodic_edge_offset(
                theta=theta,
                ref_radius=ref_r,
                edge_style=style,
                amplitude=amplitude,
                frequency=freq,
                seed=seed,
                envelope=envelope,
            )
            r_k = max(0.6, radius + dr)
            if style == "pixel_steps" and prev_r is not None and abs(r_k - prev_r) > 1e-4:
                pts.append((dx + prev_r * math.cos(theta), dy + prev_r * math.sin(theta)))
            pts.append((dx + r_k * math.cos(theta), dy + r_k * math.sin(theta)))
            prev_r = r_k
        if style == "pixel_steps" and prev_r is not None and pts:
            r0 = math.hypot(pts[0][0] - dx, pts[0][1] - dy)
            if abs(r0 - prev_r) > 1e-4:
                pts.append((dx + prev_r, dy))
        return pts

    noise_scale = max(1.1, min(6.0, 2.0 + freq * 18.0))
    lobe_count = 3 + (abs(int(seed)) % 4)
    lobe_phase = hash_1d(seed, 29) * math.pi

    pts = []
    for k in range(n_seg):
        theta = (k / float(n_seg)) * two_pi
        ct = math.cos(theta)
        st = math.sin(theta)
        # Organic blend of smooth radial lobes + seamless circular FBM roughness
        lobe = math.sin(theta * lobe_count + lobe_phase) * 0.35
        rough = fbm_2d(ct * noise_scale, st * noise_scale, seed, octaves=3) * 0.65
        dr = (lobe + rough) * eff_amp
        r_k = max(0.6, radius + dr)
        pts.append((dx + r_k * ct, dy + r_k * st))
    return pts


def _engine_ink_drops(
    bbox: Tuple[float, float, float, float],
    t: float,
    drops: int = 8,
    order: str = "normal",
    edge_style: str = "clean",
    amplitude: float = 12.0,
    frequency: float = 0.08,
    subdivs: int = 0,
    seed: int = 1,
    skip_union: bool = False,
    clean_shape: str = "",
    **kwargs: Any,
) -> Tuple[List[Poly2D], List[Poly2D]]:
    """Generate expanding organic ink drops anchored on real ink and merged via Clipper."""
    if t <= 0.0:
        return [], []

    px1, py1, px2, py2, pad = compute_padded_bbox(bbox, amplitude=amplitude)
    full_rect: Poly2D = [(px1, py1), (px2, py1), (px2, py2), (px1, py2)]

    if t >= 1.0 and not skip_union:
        return [full_rect], []

    cx = 0.5 * (bbox[0] + bbox[2])
    cy = 0.5 * (bbox[1] + bbox[3])
    w = max(1.0, bbox[2] - bbox[0])
    h = max(1.0, bbox[3] - bbox[1])
    n_drops = max(1, min(64, int(round(float(drops)))))

    ord_clean = str(order or "normal").strip().lower()
    s_clean = str(clean_shape or "").strip()
    ink_key = (
        round(bbox[0], 2), round(bbox[1], 2), round(bbox[2], 2), round(bbox[3], 2),
        n_drops, ord_clean, int(seed), hash(s_clean) if s_clean else 0, len(s_clean),
    )
    cached_ink = _INK_DROPS_CENTERS_CACHE.get(ink_key)
    if cached_ink is not None:
        _INK_DROPS_CENTERS_CACHE.move_to_end(ink_key)
        centers, target_radii = cached_ink
    else:
        ink_polys, ink_pts = _get_ink_geom_cached(s_clean)
        raw_centers = _generate_ink_drop_centers(bbox, n_drops=n_drops, seed=seed)
        if ink_polys and ink_pts:
            # Snap any drop center falling outside the ink onto the nearest real ink vertex
            snapped: List[Point2D] = []
            for dx, dy in raw_centers:
                if _point_in_ink(dx, dy, ink_polys):
                    snapped.append((dx, dy))
                else:
                    nearest = min(ink_pts, key=lambda p: (p[0] - dx) * (p[0] - dx) + (p[1] - dy) * (p[1] - dy))
                    snapped.append(nearest)
            raw_centers = snapped
        centers = _order_ink_drop_centers(raw_centers, cx=cx, cy=cy, order=ord_clean, seed=seed)

        # Compute exact minimum radius per drop to cover its assigned Voronoi ink vertices
        if ink_pts and len(centers) > 0:
            max_d_per_drop = [0.0] * len(centers)
            for px, py in ink_pts:
                best_i = 0
                best_d2 = float("inf")
                for ci, (dx, dy) in enumerate(centers):
                    d2 = (px - dx) * (px - dx) + (py - dy) * (py - dy)
                    if d2 < best_d2:
                        best_d2 = d2
                        best_i = ci
                d = math.sqrt(best_d2)
                if d > max_d_per_drop[best_i]:
                    max_d_per_drop[best_i] = d
            fallback_r = 0.5 * math.hypot(w, h) / max(1.0, math.sqrt(len(centers)))
            target_radii = [max(4.0, (d if d > 0.5 else fallback_r) + 1.5) for d in max_d_per_drop]
        else:
            diag = math.hypot(w, h)
            base_r = 0.5 * diag + pad if n_drops <= 1 else max(diag * 0.25, 0.5 * diag / math.sqrt(n_drops))
            target_radii = [
                base_r * (0.9 + 0.2 * (0.5 * (hash_1d(i, seed + 173) + 1.0)))
                for i in range(len(centers))
            ]

        _INK_DROPS_CENTERS_CACHE[ink_key] = (centers, target_radii)
        if len(_INK_DROPS_CENTERS_CACHE) > _MAX_REVEAL_ENGINE_CACHE:
            _INK_DROPS_CENTERS_CACHE.popitem(last=False)

    stagger = 0.0 if n_drops <= 1 else 0.52
    dur = max(1e-6, 1.0 - stagger)

    blot_polys: List[Poly2D] = []
    for i, (dx, dy) in enumerate(centers):
        delay = (i / float(n_drops - 1)) * stagger if n_drops > 1 else 0.0
        t_i = max(0.0, min(1.0, (t - delay) / dur))
        if t_i <= 0.0:
            continue

        r_cur = target_radii[i] * t_i
        if r_cur < 0.8:
            continue

        env_i = clean_end_envelope(t_i, ramp=0.14)
        amp_i = min(abs(float(amplitude)), r_cur * 0.36)
        blot = _build_ink_blot_poly(
            dx=dx,
            dy=dy,
            radius=r_cur,
            amplitude=amp_i,
            frequency=frequency,
            subdivs=subdivs,
            seed=seed + i * 79,
            envelope=env_i,
            edge_style=edge_style,
        )
        blot_polys.append(blot)

    if not blot_polys:
        return [], []

    if skip_union:
        sub_off = kwargs.get("subpath_offset", None)
        if sub_off is not None and abs(float(sub_off)) > 1e-9:
            off_v = float(sub_off)
            out_blots: List[Poly2D] = []
            for p in blot_polys:
                if len(p) >= 3:
                    pcx = sum(pt[0] for pt in p) / float(len(p))
                    pcy = sum(pt[1] for pt in p) / float(len(p))
                    out_blots.append(_expand_poly_slightly(p, pcx, pcy, bleed=off_v))
            return out_blots, []
        return blot_polys, []

    merged = _union_polygons_2d(blot_polys)
    if not merged:
        return [], []

    edge_paths = [list(p) + [p[0]] for p in merged if len(p) >= 3]
    return merged, edge_paths


# ---------------------------------------------------------------------------
# 2D Canonical Ordering Helper & Engine 8: Noise Dissolve
# ---------------------------------------------------------------------------

def order_2d_ranks(
    points: Sequence[Point2D],
    bbox: Tuple[float, float, float, float],
    order: str = "79",
    seed: int = 1,
) -> List[int]:
    """Return 0-based activation rank for each item under canonical 2D spatial order.

    Supported canonical 2D orders:
        Numpad grid orders: ``79``, ``97``, ``13``, ``31``, ``71``, ``17``, ``93``, ``39``.
        Radial / angular: ``5`` (center -> out), ``-5`` (out -> center), ``cw``, ``ccw``.
        Stochastic: ``rand`` (deterministic by ``seed``).
    """
    n = len(points)
    if n <= 1:
        return [0] * max(0, n)

    x1, y1, x2, y2 = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
    cx = 0.5 * (x1 + x2)
    cy = 0.5 * (y1 + y2)
    ord_clean = str(order or "79").strip().lower()
    indices = list(range(n))

    # Quantize rows/cols lightly so slight floating-point jitter preserves grid ordering
    def _q(val: float) -> float:
        return round(val, 2)

    if ord_clean == "97":
        ordered = sorted(indices, key=lambda i: (_q(points[i][1]), -_q(points[i][0]), i))
    elif ord_clean == "13":
        ordered = sorted(indices, key=lambda i: (-_q(points[i][1]), _q(points[i][0]), i))
    elif ord_clean == "31":
        ordered = sorted(indices, key=lambda i: (-_q(points[i][1]), -_q(points[i][0]), i))
    elif ord_clean == "71":
        ordered = sorted(indices, key=lambda i: (_q(points[i][0]), _q(points[i][1]), i))
    elif ord_clean == "17":
        ordered = sorted(indices, key=lambda i: (_q(points[i][0]), -_q(points[i][1]), i))
    elif ord_clean == "93":
        ordered = sorted(indices, key=lambda i: (-_q(points[i][0]), _q(points[i][1]), i))
    elif ord_clean == "39":
        ordered = sorted(indices, key=lambda i: (-_q(points[i][0]), -_q(points[i][1]), i))
    elif ord_clean == "5":
        ordered = sorted(indices, key=lambda i: (math.hypot(points[i][0] - cx, points[i][1] - cy), i))
    elif ord_clean == "-5":
        ordered = sorted(indices, key=lambda i: (-math.hypot(points[i][0] - cx, points[i][1] - cy), i))
    elif ord_clean == "cw":
        two_pi = 2.0 * math.pi
        ordered = sorted(
            indices,
            key=lambda i: (
                (math.atan2(points[i][1] - cy, points[i][0] - cx) + math.pi * 0.5) % two_pi,
                i,
            ),
        )
    elif ord_clean == "ccw":
        two_pi = 2.0 * math.pi
        ordered = sorted(
            indices,
            key=lambda i: (
                (-(math.atan2(points[i][1] - cy, points[i][0] - cx) + math.pi * 0.5)) % two_pi,
                i,
            ),
        )
    elif ord_clean == "rand":
        ordered = sorted(indices, key=lambda i: (hash_1d(i, int(seed)), i))
    else:  # "79" canonical default (top-left -> bottom-right by rows)
        ordered = sorted(indices, key=lambda i: (_q(points[i][1]), _q(points[i][0]), i))

    ranks = [0] * n
    for rank, item_idx in enumerate(ordered):
        ranks[item_idx] = rank
    return ranks


def _engine_noise_dissolve(
    bbox: Tuple[float, float, float, float],
    t: float,
    cols: int = 12,
    rows: int = 8,
    frequency: float = 0.08,
    bias: float = 0.4,
    angle: float = 0.0,
    order: str = "79",
    seed: int = 1,
    skip_union: bool = False,
    clean_shape: str = "",
    **kwargs: Any,
) -> Tuple[List[Poly2D], List[Poly2D]]:
    """Generate FBM scalar-field dissolve reveal cells over real ink area."""
    if t <= 0.0:
        return [], []

    px1, py1, px2, py2, _pad = compute_padded_bbox(bbox, amplitude=0.0)
    full_rect: Poly2D = [(px1, py1), (px2, py1), (px2, py2), (px1, py2)]

    if t >= 1.0 and not skip_union:
        return [full_rect], []

    n_cols = max(1, min(64, int(round(float(cols)))))
    n_rows = max(1, min(64, int(round(float(rows)))))
    freq = max(0.002, abs(float(frequency))) * 0.45
    b = max(0.0, min(1.0, float(bias)))
    ord_clean = str(order or "79").strip().lower()
    s_clean = str(clean_shape or "").strip()

    nd_key = (
        round(bbox[0], 2), round(bbox[1], 2), round(bbox[2], 2), round(bbox[3], 2),
        n_cols, n_rows, round(freq, 5), round(b, 4), round(float(angle), 3), ord_clean, int(seed),
        hash(s_clean) if s_clean else 0, len(s_clean),
    )
    cached_nd = _NOISE_DISSOLVE_CACHE.get(nd_key)
    if cached_nd is not None:
        _NOISE_DISSOLVE_CACHE.move_to_end(nd_key)
        rects, norm_scores = cached_nd
    else:
        x1, y1, x2, y2 = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
        cw = max(1e-4, (x2 - x1) / float(n_cols))
        ch = max(1e-4, (y2 - y1) / float(n_rows))
        cx = 0.5 * (x1 + x2)
        cy = 0.5 * (y1 + y2)
        ink_polys, ink_pts = _get_ink_geom_cached(s_clean)

        centers: List[Point2D] = []
        rects = []
        bleed = 0.25
        for r in range(n_rows):
            ry0 = y1 + r * ch - bleed
            ry1 = y1 + (r + 1) * ch + bleed
            ccy = y1 + (r + 0.5) * ch
            for c in range(n_cols):
                rx0 = x1 + c * cw - bleed
                rx1 = x1 + (c + 1) * cw + bleed
                if not _cell_hits_ink(rx0, ry0, rx1, ry1, ink_polys, ink_pts):
                    continue
                ccx = x1 + (c + 0.5) * cw
                centers.append((ccx, ccy))
                rects.append((rx0, ry0, rx1, ry1))

        if not centers:
            return [], []

        n_cells = len(centers)
        use_angle_grad = abs(float(angle)) > 1e-4
        if use_angle_grad:
            rad = math.radians(float(angle))
            ux, uy = math.cos(rad), math.sin(rad)
            projs = [(px - cx) * ux + (py - cy) * uy for px, py in centers]
            p_min, p_max = min(projs), max(projs)
            p_span = max(1e-9, p_max - p_min)
            grad_vals = [(p - p_min) / p_span for p in projs]
        else:
            ranks = order_2d_ranks(centers, bbox=(x1, y1, x2, y2), order=ord_clean, seed=seed)
            denom = float(max(1, n_cells - 1))
            grad_vals = [rk / denom for rk in ranks]

        raw_scores: List[float] = []
        for i, (ccx, ccy) in enumerate(centers):
            n_val = 0.5 * (fbm_2d((ccx - x1) * freq, (ccy - y1) * freq, int(seed), octaves=3) + 1.0)
            raw_scores.append((1.0 - b) * n_val + b * grad_vals[i])

        s_min = min(raw_scores)
        s_max = max(raw_scores)
        s_span = max(1e-9, s_max - s_min)
        norm_scores = [(s_val - s_min) / s_span for s_val in raw_scores]

        _NOISE_DISSOLVE_CACHE[nd_key] = (rects, norm_scores)
        if len(_NOISE_DISSOLVE_CACHE) > _MAX_REVEAL_ENGINE_CACHE:
            _NOISE_DISSOLVE_CACHE.popitem(last=False)

    active_polys: List[Poly2D] = []
    for i, norm_s in enumerate(norm_scores):
        if norm_s < t:
            rx0, ry0, rx1, ry1 = rects[i]
            active_polys.append([(rx0, ry0), (rx1, ry0), (rx1, ry1), (rx0, ry1)])

    if not active_polys:
        return [], []

    style_clean = str(kwargs.get("edge_style", "clean") or "clean").strip().lower()
    subpath_offset = kwargs.get("subpath_offset", None)
    if skip_union and subpath_offset is not None:
        delta = _resolve_subpath_bleed(0.25, True, subpath_offset) - 0.25
        return [_expand_rect_bleed(p, delta) for p in active_polys], []
    if skip_union and style_clean == "clean":
        return active_polys, []

    merged = _union_polygons_2d(active_polys)
    if not merged:
        return [], []

    if style_clean != "clean":
        amp_v = float(kwargs.get("amplitude", 12.0))
        sub_v = int(round(float(kwargs.get("subdivs", 0))))
        env = clean_end_envelope(t)
        perturbed: List[Poly2D] = []
        for idx, poly in enumerate(merged):
            if len(poly) < 3:
                continue
            pcx = sum(p[0] for p in poly) / float(len(poly))
            pcy = sum(p[1] for p in poly) / float(len(poly))
            perturbed.append(
                _perturb_closed_poly(
                    poly=poly, cx=pcx, cy=pcy, edge_style=style_clean,
                    amplitude=amp_v, frequency=float(frequency) / 0.45,
                    subdivs=sub_v, seed=int(seed) + idx * 41, envelope=env,
                )
            )
        if perturbed:
            merged = perturbed

    edge_paths = [list(p) + [p[0]] for p in merged if len(p) >= 3]
    return merged, edge_paths


# ---------------------------------------------------------------------------
# Engine 9: Halftone (Growing Circles / Diamonds / Squares + Wave Bias)
# ---------------------------------------------------------------------------

def _build_halftone_dot(
    cx: float,
    cy: float,
    cell_w: float,
    cell_h: float,
    t_local: float,
    dot_shape: str = "circle",
    bleed: float = 0.35,
) -> Optional[Poly2D]:
    """Build a single halftone dot scaled by ``t_local`` so neighbors merge cleanly at 1.0."""
    if t_local <= 0.0:
        return None
    shape_clean = str(dot_shape or "circle").strip().lower()

    if shape_clean == "square":
        hx = (0.5 * cell_w + bleed) * t_local
        hy = (0.5 * cell_h + bleed) * t_local
        if hx < 0.25 or hy < 0.25:
            return None
        return [(cx - hx, cy - hy), (cx + hx, cy - hy), (cx + hx, cy + hy), (cx - hx, cy + hy)]

    if shape_clean == "diamond":
        # Diamond with rx=cell_w, ry=cell_h encloses all 4 corners of cell_w x cell_h exactly
        rx = (cell_w + bleed) * t_local
        ry = (cell_h + bleed) * t_local
        if rx < 0.3 or ry < 0.3:
            return None
        return [(cx, cy - ry), (cx + rx, cy), (cx, cy + ry), (cx - rx, cy)]

    # Default: circle enclosing all 4 corners of the rectangular cell at t_local=1.0
    r_max = math.hypot(0.5 * cell_w, 0.5 * cell_h) + bleed
    r_cur = r_max * t_local
    if r_cur < 0.3:
        return None
    n_seg = 10
    two_pi = 2.0 * math.pi
    return [(cx + r_cur * math.cos(k * two_pi / n_seg), cy + r_cur * math.sin(k * two_pi / n_seg)) for k in range(n_seg)]


def _engine_halftone(
    bbox: Tuple[float, float, float, float],
    t: float,
    cols: int = 12,
    rows: int = 8,
    dot_shape: str = "circle",
    angle: float = 0.0,
    bias: float = 0.4,
    order: str = "79",
    seed: int = 1,
    skip_union: bool = False,
    clean_shape: str = "",
    **kwargs: Any,
) -> Tuple[List[Poly2D], List[Poly2D]]:
    """Generate halftone dot-grid reveal masks over real ink cells merged via Clipper."""
    if t <= 0.0:
        return [], []

    px1, py1, px2, py2, _pad = compute_padded_bbox(bbox, amplitude=0.0)
    full_rect: Poly2D = [(px1, py1), (px2, py1), (px2, py2), (px1, py2)]

    if t >= 1.0 and not skip_union:
        return [full_rect], []

    n_cols = max(1, min(48, int(round(float(cols)))))
    n_rows = max(1, min(48, int(round(float(rows)))))
    x1, y1, x2, y2 = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
    cw = max(1e-4, (x2 - x1) / float(n_cols))
    ch = max(1e-4, (y2 - y1) / float(n_rows))
    cx = 0.5 * (x1 + x2)
    cy = 0.5 * (y1 + y2)
    ord_clean = str(order or "79").strip().lower()
    s_clean = str(clean_shape or "").strip()

    ht_key = (
        round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2),
        n_cols, n_rows, round(float(angle), 3), ord_clean, int(seed),
        hash(s_clean) if s_clean else 0, len(s_clean),
    )
    cached_ht = _HALFTONE_GRID_CACHE.get(ht_key)
    if cached_ht is not None:
        _HALFTONE_GRID_CACHE.move_to_end(ht_key)
        centers, grad_vals = cached_ht
    else:
        ink_polys, ink_pts = _get_ink_geom_cached(s_clean)
        centers = []
        bleed = 0.35
        for r in range(n_rows):
            ry0 = y1 + r * ch - bleed
            ry1 = y1 + (r + 1) * ch + bleed
            ccy = y1 + (r + 0.5) * ch
            for c in range(n_cols):
                rx0 = x1 + c * cw - bleed
                rx1 = x1 + (c + 1) * cw + bleed
                if not _cell_hits_ink(rx0, ry0, rx1, ry1, ink_polys, ink_pts):
                    continue
                ccx = x1 + (c + 0.5) * cw
                centers.append((ccx, ccy))

        if not centers:
            return [], []

        n_dots = len(centers)
        if abs(float(angle)) > 1e-4:
            rad = math.radians(float(angle))
            ux, uy = math.cos(rad), math.sin(rad)
            projs = [(px - cx) * ux + (py - cy) * uy for px, py in centers]
            p_min, p_max = min(projs), max(projs)
            p_span = max(1e-9, p_max - p_min)
            grad_vals = [(p - p_min) / p_span for p in projs]
        else:
            ranks = order_2d_ranks(centers, bbox=(x1, y1, x2, y2), order=ord_clean, seed=seed)
            denom = float(max(1, n_dots - 1))
            grad_vals = [rk / denom for rk in ranks]

        _HALFTONE_GRID_CACHE[ht_key] = (centers, grad_vals)
        if len(_HALFTONE_GRID_CACHE) > _MAX_REVEAL_ENGINE_CACHE:
            _HALFTONE_GRID_CACHE.popitem(last=False)

    b = max(0.0, min(1.0, float(bias)))
    stagger = b * 0.72
    dur = max(1e-6, 1.0 - stagger)
    style_clean = str(kwargs.get("edge_style", "clean") or "clean").strip().lower()
    amp_v = float(kwargs.get("amplitude", 12.0))
    freq_v = float(kwargs.get("frequency", 0.08))
    sub_v = int(round(float(kwargs.get("subdivs", 0))))

    dot_polys: List[Poly2D] = []
    for i, (dcx, dcy) in enumerate(centers):
        delay = grad_vals[i] * stagger
        t_i = max(0.0, min(1.0, (t - delay) / dur))
        if t_i <= 0.0:
            continue
        eff_ht_bleed = _resolve_subpath_bleed(0.35, skip_union, kwargs.get("subpath_offset", None))
        poly = _build_halftone_dot(
            cx=dcx,
            cy=dcy,
            cell_w=cw,
            cell_h=ch,
            t_local=t_i,
            dot_shape=dot_shape,
            bleed=eff_ht_bleed,
        )
        if poly is not None:
            if style_clean != "clean" and t_i < 1.0:
                max_dot_r = max(1.0, 0.5 * min(cw, ch) * t_i)
                dot_amp = min(abs(amp_v), max_dot_r * 0.45) * (1.0 if amp_v >= 0.0 else -1.0)
                poly = _perturb_closed_poly(
                    poly=poly, cx=dcx, cy=dcy, edge_style=style_clean,
                    amplitude=dot_amp, frequency=freq_v,
                    subdivs=sub_v, seed=int(seed) + i * 23,
                    envelope=clean_end_envelope(t_i),
                )
            dot_polys.append(poly)

    if not dot_polys:
        return [], []

    if skip_union and (kwargs.get("subpath_offset", None) is not None or style_clean == "clean"):
        return dot_polys, []

    merged = _union_polygons_2d(dot_polys)
    if not merged:
        return [], []

    edge_paths = [list(p) + [p[0]] for p in merged if len(p) >= 3]
    return merged, edge_paths


# ---------------------------------------------------------------------------
# Engine 10: Blocks (Canonical 2D Ordered Grid Cells)
# ---------------------------------------------------------------------------

def _engine_blocks(
    bbox: Tuple[float, float, float, float],
    t: float,
    cols: int = 12,
    rows: int = 8,
    order: str = "79",
    seed: int = 1,
    skip_union: bool = False,
    clean_shape: str = "",
    **kwargs: Any,
) -> Tuple[List[Poly2D], List[Poly2D]]:
    """Generate discrete rectangular grid blocks over real ink cells ordered by 2D order."""
    if t <= 0.0:
        return [], []

    px1, py1, px2, py2, _pad = compute_padded_bbox(bbox, amplitude=0.0)
    full_rect: Poly2D = [(px1, py1), (px2, py1), (px2, py2), (px1, py2)]

    if t >= 1.0 and not skip_union:
        return [full_rect], []

    n_cols = max(1, min(64, int(round(float(cols)))))
    n_rows = max(1, min(64, int(round(float(rows)))))
    ord_clean = str(order or "79").strip().lower()
    s_clean = str(clean_shape or "").strip()

    x1, y1, x2, y2 = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
    blk_key = (
        round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2),
        n_cols, n_rows, ord_clean, int(seed),
        hash(s_clean) if s_clean else 0, len(s_clean),
    )
    cached_blk = _BLOCKS_GRID_CACHE.get(blk_key)
    if cached_blk is not None:
        _BLOCKS_GRID_CACHE.move_to_end(blk_key)
        rects, ranks = cached_blk
    else:
        cw = max(1e-4, (x2 - x1) / float(n_cols))
        ch = max(1e-4, (y2 - y1) / float(n_rows))
        bleed = 0.25
        ink_polys, ink_pts = _get_ink_geom_cached(s_clean)

        centers: List[Point2D] = []
        rects = []
        for r in range(n_rows):
            ry0 = y1 + r * ch - bleed
            ry1 = y1 + (r + 1) * ch + bleed
            ccy = y1 + (r + 0.5) * ch
            for c in range(n_cols):
                rx0 = x1 + c * cw - bleed
                rx1 = x1 + (c + 1) * cw + bleed
                if not _cell_hits_ink(rx0, ry0, rx1, ry1, ink_polys, ink_pts):
                    continue
                ccx = x1 + (c + 0.5) * cw
                centers.append((ccx, ccy))
                rects.append((rx0, ry0, rx1, ry1))

        if not centers:
            return [], []

        ranks = order_2d_ranks(centers, bbox=(x1, y1, x2, y2), order=ord_clean, seed=seed)
        _BLOCKS_GRID_CACHE[blk_key] = (rects, ranks)
        if len(_BLOCKS_GRID_CACHE) > _MAX_REVEAL_ENGINE_CACHE:
            _BLOCKS_GRID_CACHE.popitem(last=False)

    n_total = len(rects)
    k_active = max(0, min(n_total, int(round(t * n_total))))
    if k_active <= 0:
        return [], []

    active_polys: List[Poly2D] = []
    for i, rk in enumerate(ranks):
        if rk < k_active:
            rx0, ry0, rx1, ry1 = rects[i]
            active_polys.append([(rx0, ry0), (rx1, ry0), (rx1, ry1), (rx0, ry1)])

    if not active_polys:
        return [], []

    style_clean = str(kwargs.get("edge_style", "clean") or "clean").strip().lower()
    subpath_offset = kwargs.get("subpath_offset", None)
    if skip_union and subpath_offset is not None:
        delta = _resolve_subpath_bleed(0.25, True, subpath_offset) - 0.25
        return [_expand_rect_bleed(p, delta) for p in active_polys], []
    if skip_union and style_clean == "clean":
        return active_polys, []

    merged = _union_polygons_2d(active_polys)
    if not merged:
        return [], []

    if style_clean != "clean":
        amp_v = float(kwargs.get("amplitude", 12.0))
        freq_v = float(kwargs.get("frequency", 0.08))
        sub_v = int(round(float(kwargs.get("subdivs", 0))))
        env = clean_end_envelope(t)
        perturbed_blk: List[Poly2D] = []
        for idx, poly in enumerate(merged):
            if len(poly) < 3:
                continue
            pcx = sum(p[0] for p in poly) / float(len(poly))
            pcy = sum(p[1] for p in poly) / float(len(poly))
            perturbed_blk.append(
                _perturb_closed_poly(
                    poly=poly, cx=pcx, cy=pcy, edge_style=style_clean,
                    amplitude=amp_v, frequency=freq_v,
                    subdivs=sub_v, seed=int(seed) + idx * 41, envelope=env,
                )
            )
        if perturbed_blk:
            merged = perturbed_blk

    edge_paths = [list(p) + [p[0]] for p in merged if len(p) >= 3]
    return merged, edge_paths


# ---------------------------------------------------------------------------
# Engine 11: Voronoi (Organic Cellular Partitions with LRU Cache)
# ---------------------------------------------------------------------------

_VORONOI_REVEAL_CACHE: "OrderedDict[Tuple[Any, ...], Tuple[List[Point2D], List[Poly2D]]]" = OrderedDict()
_MAX_VORONOI_REVEAL_CACHE = 256


def _expand_poly_slightly(poly: Poly2D, cx: float, cy: float, bleed: float = 0.25) -> Poly2D:
    """Nudge polygon vertices outward (bleed > 0) or inward (bleed < 0) relative to centroid without inverting."""
    if abs(bleed) < 1e-9 or len(poly) < 3:
        return list(poly)
    out: Poly2D = []
    for px, py in poly:
        dx = px - cx
        dy = py - cy
        d = math.hypot(dx, dy)
        if d > 1e-6:
            new_d = max(0.05, d + bleed)
            scale = new_d / d
            out.append((cx + dx * scale, cy + dy * scale))
        else:
            out.append((px, py))
    return out


def _get_voronoi_cells_cached(
    px1: float,
    py1: float,
    px2: float,
    py2: float,
    n_cells: int,
    seed: int,
) -> Tuple[List[Point2D], List[Poly2D]]:
    """Compute and LRU-cache exact Voronoi polygons clipped to the padded bounding box."""
    cache_key = (round(px1, 2), round(py1, 2), round(px2, 2), round(py2, 2), int(n_cells), int(seed))
    cached = _VORONOI_REVEAL_CACHE.get(cache_key)
    if cached is not None:
        _VORONOI_REVEAL_CACHE.move_to_end(cache_key)
        return cached

    from domain.clipper_engine import _clip_convex_poly_halfplane

    sites = _generate_ink_drop_centers((px1, py1, px2, py2), n_drops=n_cells, seed=seed)
    base_rect: Poly2D = [(px1, py1), (px2, py1), (px2, py2), (px1, py2)]

    centroids: List[Point2D] = []
    cells: List[Poly2D] = []

    for i, (xi, yi) in enumerate(sites):
        poly: Poly2D = list(base_rect)
        for j, (xj, yj) in enumerate(sites):
            if i == j:
                continue
            mx = 0.5 * (xi + xj)
            my = 0.5 * (yi + yj)
            nx = xi - xj
            ny = yi - yj
            if abs(nx) < 1e-9 and abs(ny) < 1e-9:
                continue
            poly = _clip_convex_poly_halfplane(poly, mx, my, nx, ny)
            if len(poly) < 3:
                break
        if len(poly) >= 3:
            ccx = sum(p[0] for p in poly) / float(len(poly))
            ccy = sum(p[1] for p in poly) / float(len(poly))
            centroids.append((ccx, ccy))
            cells.append(_expand_poly_slightly(poly, ccx, ccy, bleed=0.25))

    result = (centroids, cells)
    _VORONOI_REVEAL_CACHE[cache_key] = result
    if len(_VORONOI_REVEAL_CACHE) > _MAX_VORONOI_REVEAL_CACHE:
        _VORONOI_REVEAL_CACHE.popitem(last=False)
    return result


def _engine_voronoi(
    bbox: Tuple[float, float, float, float],
    t: float,
    cells: int = 24,
    order: str = "79",
    seed: int = 1,
    skip_union: bool = False,
    clean_shape: str = "",
    **kwargs: Any,
) -> Tuple[List[Poly2D], List[Poly2D]]:
    """Generate organic Voronoi cells over real ink area ordered by canonical 2D order."""
    if t <= 0.0:
        return [], []

    px1, py1, px2, py2, _pad = compute_padded_bbox(bbox, amplitude=0.0)
    full_rect: Poly2D = [(px1, py1), (px2, py1), (px2, py2), (px1, py2)]

    if t >= 1.0 and not skip_union:
        return [full_rect], []

    n_cells = max(1, min(128, int(round(float(cells)))))
    centroids, cell_polys = _get_voronoi_cells_cached(px1, py1, px2, py2, n_cells=n_cells, seed=int(seed))
    if not cell_polys:
        return [], []

    # Filter Voronoi cells strictly to those overlapping the real ink shape
    ink_polys, ink_pts = _get_ink_geom_cached(clean_shape)
    if ink_polys:
        filtered_c: List[Point2D] = []
        filtered_p: List[Poly2D] = []
        for c_pt, poly in zip(centroids, cell_polys):
            xs = [p[0] for p in poly]
            ys = [p[1] for p in poly]
            if _cell_hits_ink(min(xs), min(ys), max(xs), max(ys), ink_polys, ink_pts):
                filtered_c.append(c_pt)
                filtered_p.append(poly)
        if filtered_p:
            centroids, cell_polys = filtered_c, filtered_p

    n_total = len(cell_polys)
    if n_total == 0:
        return [], []

    k_active = max(0, min(n_total, int(round(t * n_total))))
    if k_active <= 0:
        return [], []

    ranks = order_2d_ranks(centroids, bbox=bbox, order=order, seed=seed)
    active_polys = [cell_polys[i] for i, rk in enumerate(ranks) if rk < k_active]
    if not active_polys:
        return [], []

    style_clean = str(kwargs.get("edge_style", "clean") or "clean").strip().lower()
    if skip_union and (kwargs.get("subpath_offset", None) is not None or style_clean == "clean"):
        if kwargs.get("subpath_offset", None) is not None:
            delta = _resolve_subpath_bleed(0.25, True, kwargs.get("subpath_offset", None)) - 0.25
            out_v: List[Poly2D] = []
            for i, rk in enumerate(ranks):
                if rk < k_active:
                    cx_v, cy_v = centroids[i]
                    out_v.append(_expand_poly_slightly(cell_polys[i], cx_v, cy_v, bleed=delta))
            return out_v, []
        return active_polys, []

    merged = _union_polygons_2d(active_polys)
    if not merged:
        return [], []

    if style_clean != "clean":
        amp_v = float(kwargs.get("amplitude", 12.0))
        freq_v = float(kwargs.get("frequency", 0.08))
        sub_v = int(round(float(kwargs.get("subdivs", 0))))
        env = clean_end_envelope(t)
        perturbed_vor: List[Poly2D] = []
        for idx, poly in enumerate(merged):
            if len(poly) < 3:
                continue
            pcx = sum(p[0] for p in poly) / float(len(poly))
            pcy = sum(p[1] for p in poly) / float(len(poly))
            perturbed_vor.append(
                _perturb_closed_poly(
                    poly=poly, cx=pcx, cy=pcy, edge_style=style_clean,
                    amplitude=amp_v, frequency=freq_v,
                    subdivs=sub_v, seed=int(seed) + idx * 41, envelope=env,
                )
            )
        if perturbed_vor:
            merged = perturbed_vor

    edge_paths = [list(p) + [p[0]] for p in merged if len(p) >= 3]
    return merged, edge_paths


# ---------------------------------------------------------------------------
# Engine 12: Brush Path (Write-On Fill via shape_walker_core + stroke_shape)
# ---------------------------------------------------------------------------

def _split_assdraw_subpaths(shape_str: str) -> List[str]:
    """Split an ASSDraw string into individual ``m ...`` subpath strings."""
    s = str(shape_str or "").strip()
    if not s:
        return []
    tokens = s.split()
    subpaths: List[List[str]] = []
    cur: List[str] = []
    for tok in tokens:
        if tok.lower() == "m" and cur:
            subpaths.append(cur)
            cur = [tok]
        else:
            cur.append(tok)
    if cur:
        subpaths.append(cur)
    return [" ".join(sp) for sp in subpaths if len(sp) >= 3]


def _engine_brush_path(
    bbox: Tuple[float, float, float, float],
    t: float,
    guide_path: str = "",
    clean_shape: str = "",
    brush_width: float = 24.0,
    order: str = "normal",
    subdivs: int = 0,
    seed: int = 1,
    skip_union: bool = False,
    **kwargs: Any,
) -> Tuple[List[Poly2D], List[Poly2D]]:
    """Generate Write-On Fill brush mask via ``shape_walker_core`` and direct Clipper offset."""
    if t <= 0.0:
        return [], []

    px1, py1, px2, py2, _pad = compute_padded_bbox(bbox, amplitude=0.0)
    full_rect: Poly2D = [(px1, py1), (px2, py1), (px2, py2), (px1, py2)]

    if t >= 1.0 and not skip_union:
        return [full_rect], []

    has_custom_guide = bool(guide_path and str(guide_path).strip())
    src_path = str(guide_path).strip() if has_custom_guide else str(clean_shape or "").strip()
    if not src_path:
        return [], []

    import pyclipper
    from domain.clipper_engine import ClipperEngine
    from domain.nodes.shape_nodes import shape_walker_core

    ord_clean = str(order or "normal").strip().lower()
    sub_i = int(round(float(subdivs)))
    sub_n = 12 if sub_i <= 0 else max(5, min(128, sub_i))
    base_w_px = max(1.0, float(brush_width))
    close_flag = not has_custom_guide

    # Compute exact minimum half-width (max inradius) required to seal 100% of the subject
    # shape with zero overshoot, cached once per shape/guide pair.
    bbox_w = max(1.0, px2 - px1)
    bbox_h = max(1.0, py2 - py1)
    cover_key = (
        hash(clean_shape), len(clean_shape),
        hash(guide_path) if has_custom_guide else 0,
        len(guide_path) if has_custom_guide else 0,
    )
    exact_r = _BRUSH_COVER_RADIUS_CACHE.get(cover_key)
    if exact_r is not None:
        _BRUSH_COVER_RADIUS_CACHE.move_to_end(cover_key)
    else:
        c_scale = 1000.0
        subj_cnts = ClipperEngine.parse_assdraw(str(clean_shape or ""), bezier_steps=8, min_points=3)
        subj_raw = ClipperEngine.clean_subject_paths(subj_cnts, scale=c_scale) if subj_cnts else []
        if subj_raw:
            pc_norm = pyclipper.Pyclipper()
            pc_norm.AddPaths(subj_raw, pyclipper.PT_SUBJECT, True)
            norm_subj = pc_norm.Execute(pyclipper.CT_UNION, pyclipper.PFT_EVENODD, pyclipper.PFT_EVENODD)
        else:
            norm_subj = []

        if not norm_subj:
            exact_r = 0.5 * min(bbox_w, bbox_h)
        elif not has_custom_guide:
            lo_r = 0.0
            hi_r = 0.5 * min(bbox_w, bbox_h) + 2.0
            for _ in range(10):
                mid_r = 0.5 * (lo_r + hi_r)
                pco_e = pyclipper.PyclipperOffset()
                pco_e.AddPaths(norm_subj, pyclipper.JT_MITER, pyclipper.ET_CLOSEDPOLYGON)
                eroded = pco_e.Execute(-mid_r * c_scale)
                if eroded:
                    lo_r = mid_r
                else:
                    hi_r = mid_r
            exact_r = hi_r
        else:
            guide_cnts = ClipperEngine.parse_assdraw(src_path, bezier_steps=8, min_points=2)
            guide_paths = [
                (
                    [(int(round(float(pt[0]) * c_scale)), int(round(float(pt[1]) * c_scale))) for pt in c],
                    len(c) >= 3 and abs(float(c[0][0]) - float(c[-1][0])) < 1e-4 and abs(float(c[0][1]) - float(c[-1][1])) < 1e-4,
                )
                for c in guide_cnts if len(c) >= 2
            ]
            lo_r = 0.0
            hi_r = math.hypot(bbox_w, bbox_h) + 4.0
            if guide_paths:
                for _ in range(10):
                    mid_r = 0.5 * (lo_r + hi_r)
                    pco_g = pyclipper.PyclipperOffset(arc_tolerance=0.5 * c_scale)
                    for gp, gp_closed in guide_paths:
                        pts_g = gp[:-1] if gp_closed else gp
                        if len(pts_g) >= (3 if gp_closed else 2):
                            pco_g.AddPath(pts_g, pyclipper.JT_ROUND, pyclipper.ET_CLOSEDLINE if gp_closed else pyclipper.ET_OPENROUND)
                    grown = pco_g.Execute(mid_r * c_scale)
                    if not grown:
                        lo_r = mid_r
                        continue
                    pc_d = pyclipper.Pyclipper()
                    pc_d.AddPaths(norm_subj, pyclipper.PT_SUBJECT, True)
                    pc_d.AddPaths(grown, pyclipper.PT_CLIP, True)
                    rem = pc_d.Execute(pyclipper.CT_DIFFERENCE, pyclipper.PFT_EVENODD, pyclipper.PFT_NONZERO)
                    if rem:
                        lo_r = mid_r
                    else:
                        hi_r = mid_r
            exact_r = hi_r

        _BRUSH_COVER_RADIUS_CACHE[cover_key] = exact_r
        if len(_BRUSH_COVER_RADIUS_CACHE) > _MAX_REVEAL_ENGINE_CACHE:
            _BRUSH_COVER_RADIUS_CACHE.popitem(last=False)

    # Adaptive two-phase split based on actual remaining inward radius to fill:
    # - If brush_width already covers the shape (rem_r <= 0.5 px): 100% tracing, 0% fill.
    # - Otherwise allocate Phase 2 proportionally to remaining thickness (clamped 6%..35%)
    #   and interpolate linearly at constant px/frame speed right up to t = 1.0.
    exact_cover_w = max(base_w_px, 2.0 * exact_r + 1.0)
    rem_r = max(0.0, exact_r - 0.5 * base_w_px)
    if rem_r <= 0.5:
        trace_split = 1.0
    else:
        ref_scale = max(1.0, 0.5 * min(bbox_w, bbox_h))
        fill_share = rem_r / (rem_r + max(base_w_px * 2.5, ref_scale * 0.65))
        fill_share = max(0.06, min(0.35, fill_share))
        trace_split = 1.0 - fill_share

    if t <= trace_split or trace_split >= 1.0:
        walk_t = min(1.0, t / trace_split) if trace_split > 0.0 else 1.0
        w_px = base_w_px
    else:
        walk_t = 1.0
        fill_u = (t - trace_split) / (1.0 - trace_split)
        w_px = base_w_px + (exact_cover_w - base_w_px) * fill_u

    # Reorder multi-subpath inputs for odd_even / rand canonical 1D orders
    if ord_clean in ("odd_even", "rand"):
        parts = _split_assdraw_subpaths(src_path)
        if len(parts) > 1:
            ranks = order_1d_ranks(len(parts), order=ord_clean, seed=int(seed))
            reordered: List[Optional[str]] = [None] * len(parts)
            for idx, rk in enumerate(ranks):
                reordered[rk] = parts[idx]
            src_path = " ".join(p for p in reordered if p)

    walked_segments: List[str] = []
    if walk_t >= 1.0:
        walked_segments.append(src_path)
    elif ord_clean == "invert":
        w_shp, _, _, _, _, _ = shape_walker_core(
            src_path, progress=walk_t, start_t=0.0, mode="Global",
            invert=True, subdivs=sub_n, close_path=close_flag,
        )
        if w_shp:
            walked_segments.append(w_shp)
    elif ord_clean == "5":
        s0 = max(0.0, 0.5 - 0.5 * walk_t)
        s1 = min(1.0, 0.5 + 0.5 * walk_t)
        w_shp, _, _, _, _, _ = shape_walker_core(
            src_path, progress=s1, start_t=s0, mode="Global",
            invert=False, subdivs=sub_n, close_path=close_flag,
        )
        if w_shp:
            walked_segments.append(w_shp)
    elif ord_clean == "-5":
        half_t = 0.5 * walk_t
        w1, _, _, _, _, _ = shape_walker_core(
            src_path, progress=half_t, start_t=0.0, mode="Global",
            invert=False, subdivs=sub_n, close_path=close_flag,
        )
        w2, _, _, _, _, _ = shape_walker_core(
            src_path, progress=1.0, start_t=max(0.0, 1.0 - half_t), mode="Global",
            invert=False, subdivs=sub_n, close_path=close_flag,
        )
        if w1:
            walked_segments.append(w1)
        if w2:
            walked_segments.append(w2)
    else:
        w_shp, _, _, _, _, _ = shape_walker_core(
            src_path, progress=walk_t, start_t=0.0, mode="Global",
            invert=False, subdivs=sub_n, close_path=close_flag,
        )
        if w_shp:
            walked_segments.append(w_shp)

    if not walked_segments:
        return [], []

    # Direct per-contour PyclipperOffset with polygon-level LRU cache (zero string round-trips)
    scale = 1000.0
    inv_scale = 1.0 / scale
    half_w_scaled = (w_px * 0.5) * scale
    arc_tol_scaled = 0.35 * scale
    clean_dist_scaled = 0.15 * scale
    w_key = round(w_px, 3)
    b_steps = 8 if sub_i <= 0 else 10

    stroked_polys: List[Poly2D] = []
    for seg_str in walked_segments:
        contours = ClipperEngine.parse_assdraw(seg_str, bezier_steps=b_steps, min_points=2)
        for c in contours:
            if len(c) < 2:
                continue
            has_dup_end = (
                len(c) >= 3
                and abs(float(c[0][0]) - float(c[-1][0])) < 1e-4
                and abs(float(c[0][1]) - float(c[-1][1])) < 1e-4
            )
            is_closed = has_dup_end or (walk_t >= 1.0 and close_flag and len(c) >= 3)
            pts_src = c[:-1] if has_dup_end else c
            if is_closed and len(pts_src) < 3:
                continue

            path_tuple = tuple(
                (int(round(float(pt[0]) * scale)), int(round(float(pt[1]) * scale)))
                for pt in pts_src
            )
            cache_key = (path_tuple, is_closed, w_key)
            cached_polys = _BRUSH_STROKE_PATH_CACHE.get(cache_key)
            if cached_polys is not None:
                _BRUSH_STROKE_PATH_CACHE.move_to_end(cache_key)
                stroked_polys.extend(cached_polys)
                continue

            try:
                pco = pyclipper.PyclipperOffset(miter_limit=2.0, arc_tolerance=arc_tol_scaled)
                et = pyclipper.ET_CLOSEDLINE if is_closed else pyclipper.ET_OPENROUND
                pco.AddPath(path_tuple, pyclipper.JT_ROUND, et)
                sol = pco.Execute(half_w_scaled)
                if sol:
                    try:
                        cleaned = pyclipper.CleanPolygons(sol, distance=clean_dist_scaled)
                        if cleaned:
                            sol = cleaned
                    except Exception:
                        pass
                res_polys: List[Poly2D] = [
                    [(pt[0] * inv_scale, pt[1] * inv_scale) for pt in poly]
                    for poly in (sol or [])
                    if len(poly) >= 3
                ]
            except Exception:
                res_polys = []

            if len(_BRUSH_STROKE_PATH_CACHE) >= _MAX_BRUSH_STROKE_CACHE:
                _BRUSH_STROKE_PATH_CACHE.popitem(last=False)
            _BRUSH_STROKE_PATH_CACHE[cache_key] = res_polys
            stroked_polys.extend(res_polys)

    if not stroked_polys:
        return [], []

    style_clean = str(kwargs.get("edge_style", "clean") or "clean").strip().lower()
    sub_off_br = kwargs.get("subpath_offset", None)
    if skip_union and (sub_off_br is not None or style_clean == "clean"):
        if sub_off_br is not None and abs(float(sub_off_br)) > 1e-9:
            off_v = float(sub_off_br)
            out_br: List[Poly2D] = []
            for p in stroked_polys:
                if len(p) >= 3:
                    pcx = sum(pt[0] for pt in p) / float(len(p))
                    pcy = sum(pt[1] for pt in p) / float(len(p))
                    out_br.append(_expand_poly_slightly(p, pcx, pcy, bleed=off_v))
            return out_br, []
        return stroked_polys, []

    merged = _union_polygons_2d(stroked_polys)
    if not merged:
        return [], []

    if style_clean != "clean":
        amp_v = float(kwargs.get("amplitude", 12.0))
        freq_v = float(kwargs.get("frequency", 0.08))
        env = clean_end_envelope(t)
        perturbed_br: List[Poly2D] = []
        for idx, poly in enumerate(merged):
            if len(poly) < 3:
                continue
            pcx = sum(p[0] for p in poly) / float(len(poly))
            pcy = sum(p[1] for p in poly) / float(len(poly))
            perturbed_br.append(
                _perturb_closed_poly(
                    poly=poly, cx=pcx, cy=pcy, edge_style=style_clean,
                    amplitude=amp_v, frequency=freq_v,
                    subdivs=sub_i, seed=int(seed) + idx * 41, envelope=env,
                )
            )
        if perturbed_br:
            merged = perturbed_br

    edge_paths = [list(p) + [p[0]] for p in merged if len(p) >= 3]
    return merged, edge_paths


# ---------------------------------------------------------------------------
# Engine 13: Islands (Topological Island Reveal with Hole Preservation & Cache)
# ---------------------------------------------------------------------------

_ISLANDS_REVEAL_CACHE: "OrderedDict[Tuple[Any, ...], List[Tuple[float, float, List[Poly2D]]]]" = OrderedDict()
_MAX_ISLANDS_REVEAL_CACHE = 256


def _poly_abs_area(poly: Poly2D) -> float:
    """Compute absolute shoelace area of a 2D polygon."""
    m = len(poly)
    if m < 3:
        return 0.0
    acc = 0.0
    for i in range(m):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % m]
        acc += x0 * y1 - x1 * y0
    return abs(0.5 * acc)


def _get_islands_ordered_cached(
    clean_shape: str,
    bbox: Tuple[float, float, float, float],
    order: str,
    seed: int,
) -> List[Tuple[float, float, List[Poly2D]]]:
    """Decompose ``clean_shape`` into topological islands (outer + holes) and LRU-cache 2D order."""
    ord_clean = str(order or "79").strip().lower()
    cache_key = (hash(clean_shape), len(clean_shape), ord_clean, int(seed))
    cached = _ISLANDS_REVEAL_CACHE.get(cache_key)
    if cached is not None:
        _ISLANDS_REVEAL_CACHE.move_to_end(cache_key)
        return cached

    from domain.clipper_engine import ClipperEngine

    raw_islands = ClipperEngine.group_subpaths_by_holes(clean_shape, bbox_mode="marco", order="79")
    if not raw_islands:
        raw_islands = [clean_shape]

    parsed_islands: List[Tuple[float, float, List[Poly2D]]] = []
    centroids: List[Point2D] = []

    for isl_str in raw_islands:
        cnts = ClipperEngine.parse_assdraw(isl_str)
        polys: List[Poly2D] = [
            [(float(p[0]), float(p[1])) for p in c]
            for c in cnts
            if len(c) >= 3
        ]
        if not polys:
            continue
        # Sort so the largest-area outer contour is index 0
        polys.sort(key=_poly_abs_area, reverse=True)
        outer = polys[0]
        xs = [p[0] for p in outer]
        ys = [p[1] for p in outer]
        icx = 0.5 * (min(xs) + max(xs))
        icy = 0.5 * (min(ys) + max(ys))
        centroids.append((icx, icy))
        parsed_islands.append((icx, icy, polys))

    if not parsed_islands:
        return []

    ranks = order_2d_ranks(centroids, bbox=bbox, order=ord_clean, seed=int(seed))
    ordered: List[Optional[Tuple[float, float, List[Poly2D]]]] = [None] * len(parsed_islands)
    for idx, rk in enumerate(ranks):
        ordered[rk] = parsed_islands[idx]
    result = [item for item in ordered if item is not None]

    _ISLANDS_REVEAL_CACHE[cache_key] = result
    if len(_ISLANDS_REVEAL_CACHE) > _MAX_ISLANDS_REVEAL_CACHE:
        _ISLANDS_REVEAL_CACHE.popitem(last=False)
    return result


def _engine_islands(
    bbox: Tuple[float, float, float, float],
    t: float,
    clean_shape: str = "",
    order: str = "79",
    island_mode: str = "step",
    seed: int = 1,
    **kwargs: Any,
) -> Tuple[List[Poly2D], List[Poly2D]]:
    """Generate topological island reveal masks preserving internal holes.

    Supports:
        - ``island_mode == "step"``: discrete island-by-island activation in 2D order.
        - ``island_mode == "progressive"``: staggered per-island smooth scaling around
          each island's centroid.
    """
    if t <= 0.0:
        return [], []

    px1, py1, px2, py2, _pad = compute_padded_bbox(bbox, amplitude=0.0)
    full_rect: Poly2D = [(px1, py1), (px2, py1), (px2, py2), (px1, py2)]

    if t >= 1.0 and not kwargs.get("skip_union", False):
        return [full_rect], []

    if not clean_shape or not str(clean_shape).strip():
        return [], []

    islands = _get_islands_ordered_cached(str(clean_shape), bbox=bbox, order=order, seed=int(seed))
    n_islands = len(islands)
    if n_islands == 0:
        return [], []

    mode_clean = str(island_mode or "step").strip().lower()
    mask_polys: List[Poly2D] = []
    edge_paths: List[Poly2D] = []

    if mode_clean == "progressive":
        stagger = 0.55 if n_islands > 1 else 0.0
        dur = max(1e-6, 1.0 - stagger)
        style_clean = str(kwargs.get("edge_style", "clean") or "clean").strip().lower()
        amp_v = float(kwargs.get("amplitude", 12.0))
        freq_v = float(kwargs.get("frequency", 0.08))
        sub_v = int(round(float(kwargs.get("subdivs", 0))))
        for idx, (icx, icy, polys) in enumerate(islands):
            delay = (idx / float(n_islands - 1)) * stagger if n_islands > 1 else 0.0
            t_i = max(0.0, min(1.0, (t - delay) / dur))
            if t_i <= 0.0:
                continue
            outer = polys[0]
            if t_i >= 1.0:
                padded = _expand_poly_slightly(outer, icx, icy, bleed=_resolve_subpath_bleed(0.6, bool(kwargs.get("skip_union", False)), kwargs.get("subpath_offset", None)))
                mask_polys.append(padded)
                edge_paths.append(list(outer) + [outer[0]])
            else:
                # Start scaling from the real inner ink boundary when the island centroid is hollow
                s_min = 0.0
                if len(polys) > 1 and not _point_in_ink(icx, icy, polys):
                    inner_d = _min_dist_to_ink_edges(icx, icy, polys[1:])
                    outer_max_d = max(
                        1e-6,
                        max(math.hypot(px - icx, py - icy) for px, py in outer),
                    )
                    s_min = max(0.0, min(0.95, inner_d / outer_max_d))
                s_eff = s_min + (1.0 - s_min) * t_i
                scaled_outer: Poly2D = [
                    (icx + (px - icx) * s_eff, icy + (py - icy) * s_eff)
                    for px, py in outer
                ]
                if style_clean != "clean":
                    scaled_outer = _perturb_closed_poly(
                        poly=scaled_outer, cx=icx, cy=icy, edge_style=style_clean,
                        amplitude=amp_v, frequency=freq_v,
                        subdivs=sub_v, seed=int(seed) + idx * 41,
                        envelope=clean_end_envelope(t_i),
                    )
                mask_polys.append(_expand_poly_slightly(scaled_outer, icx, icy, bleed=_resolve_subpath_bleed(0.35, bool(kwargs.get("skip_union", False)), kwargs.get("subpath_offset", None))))
                edge_paths.append(list(scaled_outer) + [scaled_outer[0]])
    else:
        # Discrete island-by-island activation ("step")
        k_active = max(0, min(n_islands, int(math.floor(t * n_islands + 0.5))))
        if k_active <= 0:
            return [], []
        for idx in range(k_active):
            icx, icy, polys = islands[idx]
            outer = polys[0]
            mask_polys.append(_expand_poly_slightly(outer, icx, icy, bleed=_resolve_subpath_bleed(0.6, bool(kwargs.get("skip_union", False)), kwargs.get("subpath_offset", None))))
            edge_paths.append(list(outer) + [outer[0]])

    if not mask_polys:
        return [], []

    if not kwargs.get("skip_union", False) and len(mask_polys) > 1:
        mask_polys = _union_polygons_2d(mask_polys)

    return mask_polys, edge_paths


# ---------------------------------------------------------------------------
# Engine Dispatcher
# ---------------------------------------------------------------------------

_ENGINE_DISPATCH: Dict[str, Callable[..., Tuple[List[Poly2D], List[Poly2D]]]] = {
    "wipe": _engine_wipe,
    "split_center": _engine_split_center,
    "blinds": _engine_blinds,
    "radial": _engine_radial,
    "clock": _engine_clock,
    "shaped_iris": _engine_shaped_iris,
    "ink_drops": _engine_ink_drops,
    "noise_dissolve": _engine_noise_dissolve,
    "halftone": _engine_halftone,
    "blocks": _engine_blocks,
    "voronoi": _engine_voronoi,
    "brush_path": _engine_brush_path,
    "islands": _engine_islands,
}


def generate_reveal_mask(
    mode: str,
    bbox: Tuple[float, float, float, float],
    progress: float = 1.0,
    action: str = "draw",
    angle: float = 0.0,
    edge_style: str = "clean",
    amplitude: float = 12.0,
    frequency: float = 0.08,
    subdivs: int = 0,
    seed: int = 1,
    order: str = "normal",
    **kwargs: Any,
) -> Tuple[List[Poly2D], List[Poly2D]]:
    """Compute reveal mask polygons and active edge paths for a given reveal engine.

    Args:
        mode: Canonical reveal engine identifier (e.g. ``"wipe"``).
        bbox: Subject shape bounding box ``(min_x, min_y, max_x, max_y)``.
        progress: Normalized progress in ``[0.0, 1.0]``.
        action: ``"draw"`` (0% -> 100%) or ``"erase"`` (100% -> 0%).
        angle: Directional angle in degrees.
        edge_style: Canonical edge style identifier.
        amplitude: Edge pattern size / displacement in pixels.
        frequency: Spatial frequency along the edge.
        subdivs: Subdivision count along the active front.
        seed: Deterministic integer seed.
        order: Contextual order enum for the active engine.
        **kwargs: Additional engine-specific parameters.

    Returns:
        tuple[list[Poly2D], list[Poly2D]]: ``(mask_polys, edge_paths)`` in subject
        shape coordinate space.
    """
    t_clamped = max(0.0, min(1.0, float(progress)))
    act_clean = str(action or "draw").strip().lower()
    t_eff = (1.0 - t_clamped) if act_clean == "erase" else t_clamped

    mode_clean = str(mode or "wipe").strip().lower()
    engine_fn = _ENGINE_DISPATCH.get(mode_clean, _engine_wipe)

    return engine_fn(
        bbox=bbox,
        t=t_eff,
        angle=float(angle),
        order=str(order or "normal").strip().lower(),
        edge_style=str(edge_style or "clean").strip().lower(),
        amplitude=float(amplitude),
        frequency=float(frequency),
        subdivs=int(round(float(subdivs))),
        seed=int(round(float(seed))),
        **kwargs,
    )
