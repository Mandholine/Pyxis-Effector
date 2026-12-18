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

"""1D/2D slicing engine, 28 mesh generators, and ASSdraw polygon transformations.
Utilises NumPy and PyClipper for native C-speed mathematical acceleration.
"""

import math
import numpy as np
import re
from collections import OrderedDict

try:
    import pyclipper
except ImportError:
    import subprocess, sys
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyclipper"])
        import pyclipper
    except Exception:
        pyclipper = None

_MAX_CACHE_SIZE = 1024
_SLICE_GRID_CACHE = OrderedDict()
_PARSE_ASSDRAW_CACHE = OrderedDict()
_MAX_VORONOI_CELL_CACHE = 4096
_VORONOI_CELL_CACHE = OrderedDict()


def _clip_convex_poly_halfplane(poly, mx, my, nx, ny):
    """Clip a 2D convex polygon against the half-plane (x - mx)*nx + (y - my)*ny >= 0.

    Implements exact Sutherland-Hodgman half-plane clipping in pure Python floats,
    avoiding ASSDraw string round-trips and Clipper2 invocations for Voronoi cells.
    """
    n_pts = len(poly)
    if n_pts < 3:
        return []
    out = []
    prev_x, prev_y = poly[-1]
    prev_d = (prev_x - mx) * nx + (prev_y - my) * ny
    prev_in = prev_d >= 0.0
    for cur_x, cur_y in poly:
        cur_d = (cur_x - mx) * nx + (cur_y - my) * ny
        cur_in = cur_d >= 0.0
        if cur_in:
            if not prev_in:
                denom = prev_d - cur_d
                if abs(denom) > 1e-12:
                    t = prev_d / denom
                    out.append((prev_x + t * (cur_x - prev_x), prev_y + t * (cur_y - prev_y)))
            out.append((cur_x, cur_y))
        elif prev_in:
            denom = prev_d - cur_d
            if abs(denom) > 1e-12:
                t = prev_d / denom
                out.append((prev_x + t * (cur_x - prev_x), prev_y + t * (cur_y - prev_y)))
        prev_x, prev_y, prev_d, prev_in = cur_x, cur_y, cur_d, cur_in
    return out

class PyxisShapeStr(str):
    """String subclass retaining pre-parsed Clipper polygons, vector contours, and bounding box metrics.

    Behaves as a regular Python string across all standard ASS pipeline operations while
    allowing downstream geometric nodes to retrieve pre-computed polygons and contours
    in O(1) time without repeated tokenisation or regex parsing.
    """
    __slots__ = ("_contours", "_clipper_paths", "_bbox", "_tags_prefix", "_raw_drawing")

    def __new__(cls, content_str, contours=None, clipper_paths=None, bbox=None, tags_prefix=None, raw_drawing=None):
        obj = super().__new__(cls, content_str)
        obj._contours = contours
        obj._clipper_paths = clipper_paths
        obj._bbox = bbox
        obj._tags_prefix = tags_prefix
        obj._raw_drawing = raw_drawing
        return obj

class ClipperEngine:
    """Vector cutting and slicing operations engine for ASSdraw."""

    MESH_ENGINES = [
        "hex", "tri", "dia", "diamond", "ring", "rings", "voronoi", "delaunay", "brick", "jigsaw",
        "circuit", "kagome", "rhombille", "cubes", "herringbone", "mondrian", "truchet",
        "scallop", "ashlar", "bez", "bezier", "octagon", "ray", "rays", "web", "quad", "pattern", "modular"
    ]

    @staticmethod
    def solution_to_shape(solution, scale: float = 10000.0, close_contour: bool = False):
        """Converts Clipper solution paths into an optimised PyxisShapeStr.

        Builds the ASSDraw drawing string and binds pre-computed contours and
        Clipper integer paths for zero-copy downstream pipeline operations.

        Args:
            solution: List of integer coordinate paths from ClipperLib.
            scale (float): Coordinate scaling factor (default: 10000.0).
            close_contour (bool): Whether to append an explicit closing line segment.

        Returns:
            PyxisShapeStr or str: String representation with attached contour and path caches.
        """
        if not solution:
            return ""

        code_parts = []
        solution_contours = []
        solution_paths = []

        for path in solution:
            if len(path) >= 3:
                pts = [[round(x / scale, 2), round(y / scale, 2)] for x, y in path]
                if close_contour:
                    path_str = f"m {pts[0][0]} {pts[0][1]} " + " ".join([f"l {p[0]} {p[1]}" for p in pts[1:]]) + f" l {pts[0][0]} {pts[0][1]} "
                else:
                    path_str = f"m {pts[0][0]} {pts[0][1]} " + " ".join([f"l {p[0]} {p[1]}" for p in pts[1:]])
                code_parts.append(path_str)
                solution_contours.append(np.array(pts, dtype=np.float64))
                solution_paths.append(path)

        res_str = ("".join(code_parts) if close_contour else " ".join(code_parts)).strip()
        if not res_str:
            return ""

        return PyxisShapeStr(
            res_str,
            contours=solution_contours,
            clipper_paths=solution_paths,
            raw_drawing=res_str,
            tags_prefix=""
        )

    @staticmethod
    def clear_cache():
        """Clears all in-memory cache stores in ClipperEngine."""
        _SLICE_GRID_CACHE.clear()
        _VORONOI_CELL_CACHE.clear()
        _PARSE_ASSDRAW_CACHE.clear()

    @staticmethod
    def sample_cubic_bezier(p0, p1, p2, p3, steps=10):
        """Samples a cubic Bézier curve between p0 and p3 with control points p1 and p2."""
        pts = []
        x0, y0 = float(p0[0]), float(p0[1])
        x1, y1 = float(p1[0]), float(p1[1])
        x2, y2 = float(p2[0]), float(p2[1])
        x3, y3 = float(p3[0]), float(p3[1])
        for i in range(1, steps + 1):
            t = i / float(steps)
            u = 1.0 - t
            tt = t * t
            uu = u * u
            uuu = uu * u
            ttt = tt * t
            
            x = uuu * x0 + 3.0 * uu * t * x1 + 3.0 * u * tt * x2 + ttt * x3
            y = uuu * y0 + 3.0 * uu * t * y1 + 3.0 * u * tt * y2 + ttt * y3
            pts.append([x, y])
        return pts

    @staticmethod
    def hash_rand(c, r, offset=12345):
        """Deterministic pseudo-random generator by spatial coordinates."""
        s = abs(int(math.floor(c)) * 73856093 + int(math.floor(r)) * 19349663 + int(offset or 12345))
        s = (s * 1103515245 + 12345) % 2147483648
        return s / 2147483648.0

    @staticmethod
    def make_circle(cx, cy, r):
        """Generates a closed ASSDraw circle with smooth polygon approximation."""
        if r <= 0:
            return ""
        segments = max(16, min(64, int(math.ceil(r))))
        pts = []
        for i in range(segments):
            a = math.radians((i / float(segments)) * 360.0)
            pts.append(f"{cx + r * math.cos(a):.3f} {cy + r * math.sin(a):.3f}")
        return f"m {pts[0]} " + " ".join([f"l {p}" for p in pts[1:]]) + f" l {pts[0]}"

    @staticmethod
    def parse_assdraw(shape_str: str, bezier_steps: int = 10, min_points: int = 2):
        """Parses ASSdraw commands (m, l, b, c) into a list of point contours (N, 2),
        flattening Bézier curves into discrete linear segments.
        """
        if not shape_str or not str(shape_str).strip():
            return []

        if isinstance(shape_str, PyxisShapeStr) and shape_str._contours is not None:
            return [c.copy() for c in shape_str._contours]

        shape_key = str(shape_str).strip()
        cache_key = (shape_key, int(bezier_steps), int(min_points))
        if cache_key in _PARSE_ASSDRAW_CACHE:
            cached = _PARSE_ASSDRAW_CACHE[cache_key]
            _PARSE_ASSDRAW_CACHE.move_to_end(cache_key)
            return [c.copy() for c in cached]

        clean_key = re.sub(r'\{[^}]*\}', ' ', shape_key) if '{' in shape_key else shape_key
        tokens = clean_key.split()
        contours = []
        current_contour = []
        i = 0
        n = len(tokens)
        current_cmd = None

        while i < n:
            tok = tokens[i]
            tok_lower = tok.lower()

            if tok_lower in ('m', 'l', 'b', 'c'):
                current_cmd = tok_lower
                i += 1
                if current_cmd == 'c':
                    continue

            if current_cmd == 'm':
                if i + 1 < n:
                    try:
                        x, y = float(tokens[i]), float(tokens[i+1])
                        if len(current_contour) >= min_points:
                            contours.append(np.array(current_contour, dtype=np.float64))
                        current_contour = [[x, y]]
                        current_cmd = 'l'
                        i += 2
                    except ValueError:
                        i += 1
                else:
                    i += 1

            elif current_cmd == 'l':
                if i + 1 < n:
                    try:
                        x, y = float(tokens[i]), float(tokens[i+1])
                        current_contour.append([x, y])
                        i += 2
                    except ValueError:
                        i += 1
                else:
                    i += 1

            elif current_cmd == 'b':
                if i + 5 < n:
                    try:
                        x1, y1 = float(tokens[i]), float(tokens[i+1])
                        x2, y2 = float(tokens[i+2]), float(tokens[i+3])
                        x3, y3 = float(tokens[i+4]), float(tokens[i+5])
                        p0 = current_contour[-1] if current_contour else [0.0, 0.0]
                        sampled = ClipperEngine.sample_cubic_bezier(p0, [x1, y1], [x2, y2], [x3, y3], steps=bezier_steps)
                        current_contour.extend(sampled)
                        i += 6
                    except ValueError:
                        i += 1
                else:
                    i += 1
            else:
                i += 1

        if len(current_contour) >= min_points:
            contours.append(np.array(current_contour, dtype=np.float64))

        if len(_PARSE_ASSDRAW_CACHE) >= _MAX_CACHE_SIZE:
            _PARSE_ASSDRAW_CACHE.popitem(last=False)
        _PARSE_ASSDRAW_CACHE[cache_key] = [c.copy() for c in contours]

        return contours

    @staticmethod
    def get_bbox(contours):
        """Computes the 2D axis-aligned bounding box (min_x, min_y, max_x, max_y, cx, cy, w, h).

        Accepts either a list of NumPy coordinate contours or an ASSdraw command string.
        """
        if isinstance(contours, PyxisShapeStr) and contours._bbox is not None:
            return contours._bbox

        raw_shape = None
        if isinstance(contours, str):
            if isinstance(contours, PyxisShapeStr) and contours._bbox is not None:
                return contours._bbox
            raw_shape = contours
            contours = ClipperEngine.parse_assdraw(contours)

        if not contours:
            return 0.0, 0.0, 100.0, 100.0, 50.0, 50.0, 100.0, 100.0

        valid_contours = [np.asarray(c, dtype=np.float64) for c in contours if len(c) > 0]
        if not valid_contours:
            return 0.0, 0.0, 100.0, 100.0, 50.0, 50.0, 100.0, 100.0

        all_pts = np.vstack(valid_contours)
        min_x, min_y = np.min(all_pts, axis=0)
        max_x, max_y = np.max(all_pts, axis=0)
        w = max(0.001, max_x - min_x)
        h = max(0.001, max_y - min_y)
        cx = min_x + w * 0.5
        cy = min_y + h * 0.5
        bbox_res = (float(min_x), float(min_y), float(max_x), float(max_y), float(cx), float(cy), float(w), float(h))
        if isinstance(raw_shape, PyxisShapeStr):
            raw_shape._bbox = bbox_res
        return bbox_res

    @staticmethod
    def calc_bbox_raw(shape_or_contours):
        """Calculates bounding box metrics and returns them formatted as a dictionary."""
        min_x, min_y, max_x, max_y, cx, cy, w, h = ClipperEngine.get_bbox(shape_or_contours)
        return {
            "x1": min_x, "y1": min_y,
            "x2": max_x, "y2": max_y,
            "cx": cx, "cy": cy,
            "w": w, "h": h
        }

    @staticmethod
    def is_valid_closed_path(path: list, min_scaled_area: float = 1.0) -> bool:
        """Determines if a scaled integer polygon path is topologically valid for closed Clipper operations.

        Rejects paths with fewer than 3 vertices or zero enclosed 2D area (e.g. colinear
        line segments, reentrant zero-width contours, or degenerate self-overlapping spikes).

        Args:
            path: List of [x, y] integer coordinates scaled for ClipperLib.
            min_scaled_area: Minimum absolute 2D area threshold in scaled integer units
                (default: 1.0).

        Returns:
            bool: True if the path encloses a valid non-zero polygon area; False otherwise.
        """
        if not path or len(path) < 3 or pyclipper is None:
            return False
        try:
            return abs(pyclipper.Area(path)) > min_scaled_area
        except Exception:
            return False

    @staticmethod
    def clean_subject_paths(contours: list, scale: float = 10000.0, min_scaled_area: float = 1.0) -> list:
        """Converts parsed ASSDraw contours into scaled integer paths, discarding degenerate polygons.

        Automatically filters out subpaths that lack sufficient vertices (< 3) or have
        zero enclosed 2D area, preventing pyclipper from throwing 'The path is invalid for clipping'
        fatal exceptions during boolean clipping, slicing, or polytree construction.

        Args:
            contours: List of float coordinate point lists from `parse_assdraw`.
            scale: Integer coordinate scaling multiplier (default: 10000.0).
            min_scaled_area: Minimum absolute area threshold in scaled coordinate space.

        Returns:
            list[list[list[int]]]: List of sanitized scaled integer paths ready for `pc.AddPath`.
        """
        if not contours or pyclipper is None:
            return []
        valid_paths = []
        for c in contours:
            if len(c) >= 3:
                p = [[int(round(float(pt[0]) * scale)), int(round(float(pt[1]) * scale))] for pt in c]
                if abs(pyclipper.Area(p)) > min_scaled_area:
                    valid_paths.append(p)
        return valid_paths

    @staticmethod
    def boolean_intersection(subject_shape: str, clip_shape: str, scale: float = 10000.0) -> str:
        """Execute a 2D geometric boolean intersection between two ASSDraw vector shapes.

        Computes the shared overlapping spatial regions (A ∩ B) of the subject
        and clipping polygons using ClipperLib via fixed-point integer arithmetic.

        Args:
            subject_shape: ASSDraw string defining the primary subject polygon(s).
            clip_shape: ASSDraw string defining the clipping aperture polygon(s).
            scale: Integer coordinate scaling multiplier (default: 10000.0) to
                prevent floating-point roundoff degeneracy.

        Returns:
            A consolidated ASSDraw string consisting of 'm ... l ...' contour
            commands representing the intersection geometry, or an empty string
            if no overlap exists or an input is malformed.

        Notes:
            - Both subject and clip contours are parsed via `parse_assdraw` with
              cubic Bézier splines flattened to polyline segments.
            - Both polygon sets are filled using the EvenOdd winding rule
              (`pyclipper.PFT_EVENODD`).
            - Upstream callers include procedural slicing patterns (e.g. discrete
              stripes in `shape_nodes.py`), Voronoi/Delaunay mesh clippers, and
              vector masking pipelines.
        """
        subj_contours = ClipperEngine.parse_assdraw(subject_shape)
        clip_contours = ClipperEngine.parse_assdraw(clip_shape)

        if not subj_contours or not clip_contours or pyclipper is None:
            return ""

        subj_paths = ClipperEngine.clean_subject_paths(subj_contours, scale=scale)
        clip_paths = ClipperEngine.clean_subject_paths(clip_contours, scale=scale)
        if not subj_paths or not clip_paths:
            return ""

        try:
            pc = pyclipper.Pyclipper()
            for sp in subj_paths:
                pc.AddPath(sp, pyclipper.PT_SUBJECT, True)
            for cp in clip_paths:
                pc.AddPath(cp, pyclipper.PT_CLIP, True)

            solution = pc.Execute(pyclipper.CT_INTERSECTION, pyclipper.PFT_EVENODD, pyclipper.PFT_EVENODD)
            return ClipperEngine.solution_to_shape(solution, scale=scale)
        except Exception:
            return ""

    @staticmethod
    def boolean_difference(subject_shape: str, clip_shape: str, scale: float = 10000.0) -> str:
        """Execute a 2D geometric boolean difference (subtraction) between two ASSDraw shapes.

        Subtracts the volume of the clipping polygon from the subject polygon (A \\ B),
        carving holes, notches, or split partitions into the underlying shape.

        Args:
            subject_shape: ASSDraw string defining the primary geometry to be cut.
            clip_shape: ASSDraw string defining the cutting tool geometry to subtract.
            scale: Integer coordinate scaling multiplier (default: 10000.0) for
                sub-pixel precision.

        Returns:
            A consolidated ASSDraw string containing the remaining geometry after
            subtraction, or the original `subject_shape` if `clip_shape` is empty
            or `pyclipper` is unavailable.

        Notes:
            - Employs `pyclipper.CT_DIFFERENCE` with `pyclipper.PFT_EVENODD` fill rule.
            - Widely utilised across `Shape/Slicer`, concentric border generation,
              hollow letterform carving, and matrix grid masks.
            - Degenerate sub-contours (< 3 vertices) are safely discarded during
              polygon reconstruction.
        """
        subj_contours = ClipperEngine.parse_assdraw(subject_shape)
        clip_contours = ClipperEngine.parse_assdraw(clip_shape)

        if not subj_contours or not clip_contours or pyclipper is None:
            return subject_shape

        subj_paths = ClipperEngine.clean_subject_paths(subj_contours, scale=scale)
        clip_paths = ClipperEngine.clean_subject_paths(clip_contours, scale=scale)
        if not subj_paths:
            return ""
        if not clip_paths:
            return subject_shape

        try:
            pc = pyclipper.Pyclipper()
            for sp in subj_paths:
                pc.AddPath(sp, pyclipper.PT_SUBJECT, True)
            for cp in clip_paths:
                pc.AddPath(cp, pyclipper.PT_CLIP, True)

            solution = pc.Execute(pyclipper.CT_DIFFERENCE, pyclipper.PFT_EVENODD, pyclipper.PFT_EVENODD)
            return ClipperEngine.solution_to_shape(solution, scale=scale)
        except Exception:
            return ""

    @staticmethod
    def boolean_union(shape_a: str, shape_b: str, scale: float = 10000.0) -> str:
        """Execute a 2D geometric boolean union (fusion) of two ASSDraw vector shapes.

        Fuses two polygon sets into a single continuous or multi-island polygon (A ∪ B),
        dissolving shared interior boundaries and merging collinear overlapping edges.

        Args:
            shape_a: ASSDraw string defining the first geometry component.
            shape_b: ASSDraw string defining the second geometry component.
            scale: Integer coordinate scaling multiplier (default: 10000.0).

        Returns:
            A consolidated ASSDraw string representing the unified vector contour(s).
            If either shape is empty, the non-empty shape is returned directly. If
            `pyclipper` is unavailable, performs a fallback string concatenation.

        Notes:
            - Operates under the `pyclipper.PFT_NONZERO` winding rule for both operand
              sets, ensuring that nested and contiguous contours fuse smoothly
              without internal void generation.
            - Used extensively by `Shape/Union & Divide` in FUSION mode, font glyph
              amalgamation, and procedural shape synthesizers.
        """
        a_contours = ClipperEngine.parse_assdraw(shape_a)
        b_contours = ClipperEngine.parse_assdraw(shape_b)

        if not a_contours and not b_contours:
            return ""
        if not a_contours:
            return shape_b
        if not b_contours:
            return shape_a
        if pyclipper is None:
            return shape_a + " " + shape_b

        a_paths = ClipperEngine.clean_subject_paths(a_contours, scale=scale)
        b_paths = ClipperEngine.clean_subject_paths(b_contours, scale=scale)
        if not a_paths and not b_paths:
            return ""
        if not a_paths:
            return shape_b
        if not b_paths:
            return shape_a

        try:
            pc = pyclipper.Pyclipper()
            for sp in a_paths:
                pc.AddPath(sp, pyclipper.PT_SUBJECT, True)
            for sp in b_paths:
                pc.AddPath(sp, pyclipper.PT_SUBJECT, True)

            solution = pc.Execute(pyclipper.CT_UNION, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO)
            return ClipperEngine.solution_to_shape(solution, scale=scale)
        except Exception:
            return shape_a + " " + shape_b

    @staticmethod
    def boolean_xor(shape_a: str, shape_b: str, subj_fill="evenodd", clip_fill="evenodd", strictly_simple: bool = False, reverse_subj: bool = False, reverse_clip: bool = False, clean_dist: float = 0.0, scale: float = 10000.0) -> str:
        """Execute a 2D geometric symmetric difference (exclusive OR) between two shapes.

        Computes regions belonging to either shape_a or shape_b, but strictly excluding
        regions where both overlap (A ⊕ B = (A ∪ B) \\ (A ∩ B)).

        Args:
            shape_a: ASSDraw string defining the subject geometry.
            shape_b: ASSDraw string defining the clipping geometry.
            subj_fill: Polygon fill winding rule for shape_a ('evenodd', 'nonzero',
                'positive', 'negative').
            clip_fill: Polygon fill winding rule for shape_b.
            strictly_simple: If True, forces Clipper to return strictly simple
                polygons without self-intersecting or touching vertices.
            reverse_subj: If True, reverses the vertex winding order of shape_a.
            reverse_clip: If True, reverses the vertex winding order of shape_b.
            clean_dist: Minimum distance threshold (in pixels) for `CleanPolygons`
                simplification post-processing (0.0 disables cleaning).
            scale: Coordinate scaling factor (default: 10000.0).

        Returns:
            A consolidated ASSDraw string representing the XOR geometric result.
        """
        res, _ = ClipperEngine.execute_clipper_advanced(
            subject_shape=shape_a, clip_shape=shape_b, mode="xor",
            subj_fill=subj_fill, clip_fill=clip_fill, strictly_simple=strictly_simple,
            reverse_subj=reverse_subj, reverse_clip=reverse_clip, clean_dist=clean_dist, scale=scale
        )
        return res

    @staticmethod
    def minkowski_sum(shape_a: str, pattern_shape: str, is_closed: bool = True, clean_dist: float = 0.0, scale: float = 10000.0) -> str:
        """Execute a 2D Minkowski addition between a subject shape and a pattern polygon.

        Sweeps the polygonal brush defined by `pattern_shape` across every vertex and
        edge of `shape_a` (A ⊕ B = {a + b | a ∈ A, b ∈ B}), effectively applying a
        custom geometric pen/stroke or spatial morphological dilation.

        Args:
            shape_a: ASSDraw string representing the primary trajectory or path.
            pattern_shape: ASSDraw string defining the brush footprint or kernel polygon.
                If empty or fewer than 3 vertices, defaults to a 5x5 px square kernel.
            is_closed: Whether the path geometry in `shape_a` should be treated as closed.
            clean_dist: Vertex simplification distance in pixels (0.0 disables).
            scale: Integer coordinate scaling multiplier (default: 10000.0).

        Returns:
            A consolidated ASSDraw string with the dilated Minkowski sum envelope.
        """
        res, _ = ClipperEngine.execute_clipper_advanced(
            subject_shape=shape_a, clip_shape=pattern_shape, mode="minkowski_sum",
            clean_dist=clean_dist, scale=scale
        )
        return res

    @staticmethod
    def minkowski_diff(shape_a: str, pattern_shape: str, clean_dist: float = 0.0, scale: float = 10000.0) -> str:
        """Execute a 2D Minkowski difference between a subject shape and a pattern polygon.

        Erodes or carves the subject shape by sweeping the inverted footprint of
        `pattern_shape` (A ⊖ B = {x | B + x ⊆ A}).

        Args:
            shape_a: ASSDraw string representing the target geometry to erode.
            pattern_shape: ASSDraw string defining the brush footprint or kernel.
                If empty or fewer than 3 vertices, defaults to a 5x5 px square kernel.
            clean_dist: Vertex simplification distance in pixels (0.0 disables).
            scale: Integer coordinate scaling multiplier (default: 10000.0).

        Returns:
            A consolidated ASSDraw string containing the eroded Minkowski difference result.
        """
        res, _ = ClipperEngine.execute_clipper_advanced(
            subject_shape=shape_a, clip_shape=pattern_shape, mode="minkowski_diff",
            clean_dist=clean_dist, scale=scale
        )
        return res

    @staticmethod
    def execute_clipper_advanced(
        subject_shape: str,
        clip_shape: str = "",
        mode: str = "difference",
        delta: float = 0.0,
        post_offset: float = 0.0,
        subj_fill: str = "evenodd",
        clip_fill: str = "evenodd",
        join_type: str = "round",
        end_type: str = "closed_polygon",
        miter_limit: float = 2.0,
        arc_tolerance: float = 0.25,
        clean_dist: float = 0.0,
        strictly_simple: bool = False,
        reverse_subj: bool = False,
        reverse_clip: bool = False,
        scale: float = 10000.0
    ):
        """Execute an advanced multi-mode PyClipper pipeline for vector boolean and offset geometry.

        Serves as the centralised dispatch gateway for all high-complexity geometric
        manipulations within Pyxis Effector, unifying Boolean clipping, morphological
        dilation/contraction, Minkowski operations, vertex cleaning, and optional
        post-offset processing in a single pipeline.

        Args:
            subject_shape: ASSDraw string defining the primary subject polygon(s).
            clip_shape: ASSDraw string defining the clipping tool, secondary operand,
                or Minkowski pattern polygon. Optional for unary offset operations.
            mode: Operation mode identifier. Supported options include:
                - Boolean: 'difference' ('diff'), 'intersection' ('inter'),
                  'union' ('merge'), 'xor'.
                - Offset: 'offset', 'inflate', 'expand'.
                - Minkowski: 'minkowski_sum' ('minkowski+'), 'minkowski_diff' ('minkowski-').
            delta: Primary offset distance in pixels for offset modes (positive expands,
                negative contracts).
            post_offset: Secondary offset distance in pixels applied to the boolean or
                Minkowski solution prior to polygon emission.
            subj_fill: Winding fill rule for subject polygons ('evenodd', 'nonzero',
                'positive', 'negative').
            clip_fill: Winding fill rule for clip polygons.
            join_type: Vertex join style for offset corners ('round', 'miter', 'square').
            end_type: Topology of path terminations ('closed_polygon', 'closed_line',
                'open_round', 'open_square', 'open_butt').
            miter_limit: Maximum miter ratio (miter length to stroke width) before
                squaring off sharp vertices (default: 2.0).
            arc_tolerance: Maximum allowable chord error when approximating rounded arcs.
            clean_dist: Distance threshold in pixels for `CleanPolygons` vertex decimation.
            strictly_simple: If True, enforces strictly simple polygons without duplicate
                or collinear vertices touching at a single point.
            reverse_subj: If True, inverts the orientation of subject contour paths.
            reverse_clip: If True, inverts the orientation of clipping contour paths.
            scale: Integer coordinate scaling multiplier (default: 10000.0).

        Returns:
            tuple[str, list[str]]: A 2-tuple containing:
                - `combined_assdraw_string`: All resulting closed polygon paths joined
                  with whitespace into a single ASSDraw string.
                - `pieces_list`: A list of individual ASSDraw strings, where each
                  element represents an isolated closed polygon island or contour.

        Raises:
            Catches all internal runtime exceptions and returns safe fallbacks:
            `(subject_shape, [subject_shape])` on catastrophic failure, or `("", [])`
            when geometry dissolves entirely.
        """
        if pyclipper is None:
            return str(subject_shape or ""), [str(subject_shape or "")] if subject_shape else []

        mode_clean = str(mode or "difference").strip().lower()
        subj_contours = ClipperEngine.parse_assdraw(subject_shape)
        clip_contours = ClipperEngine.parse_assdraw(clip_shape) if clip_shape else []

        fill_map = {
            "evenodd": pyclipper.PFT_EVENODD,
            "nonzero": pyclipper.PFT_NONZERO,
            "positive": pyclipper.PFT_POSITIVE,
            "negative": pyclipper.PFT_NEGATIVE
        }
        join_map = {
            "round": pyclipper.JT_ROUND,
            "miter": pyclipper.JT_MITER,
            "square": pyclipper.JT_SQUARE
        }
        end_map = {
            "closed_polygon": pyclipper.ET_CLOSEDPOLYGON,
            "closed_line": pyclipper.ET_CLOSEDLINE,
            "open_round": pyclipper.ET_OPENROUND,
            "open_square": pyclipper.ET_OPENSQUARE,
            "open_butt": pyclipper.ET_OPENBUTT
        }

        pft_subj = fill_map.get(str(subj_fill or "evenodd").strip().lower(), pyclipper.PFT_EVENODD)
        pft_clip = fill_map.get(str(clip_fill or "evenodd").strip().lower(), pyclipper.PFT_EVENODD)
        jt = join_map.get(str(join_type or "round").strip().lower(), pyclipper.JT_ROUND)
        et = end_map.get(str(end_type or "closed_polygon").strip().lower(), pyclipper.ET_CLOSEDPOLYGON)

        solution = []

        try:
            if "offset" in mode_clean or "inflate" in mode_clean or "expand" in mode_clean:
                if not subj_contours:
                    return "", []
                d_val = float(delta or 0.0)
                if abs(d_val) < 0.0001:
                    solution = [[[int(round(pt[0] * scale)), int(round(pt[1] * scale))] for pt in c] for c in subj_contours if len(c) >= 3]
                else:
                    pco = pyclipper.PyclipperOffset(miter_limit=float(miter_limit or 2.0), arc_tolerance=float(arc_tolerance or 0.25) * scale)
                    for c in subj_contours:
                        if len(c) >= 2:
                            path = [[int(round(pt[0] * scale)), int(round(pt[1] * scale))] for pt in c]
                            pco.AddPath(path, jt, et)
                    solution = pco.Execute(d_val * scale)

            elif "minkowski_sum" in mode_clean or "minkowski+" in mode_clean:
                if not subj_contours:
                    return "", []
                pattern_path = []
                if clip_contours and len(clip_contours[0]) >= 3:
                    pattern_path = [[int(round(pt[0] * scale)), int(round(pt[1] * scale))] for pt in clip_contours[0]]
                else:
                    r = 5.0 * scale
                    pattern_path = [[-int(r), -int(r)], [int(r), -int(r)], [int(r), int(r)], [-int(r), int(r)]]
                for c in subj_contours:
                    if len(c) >= 2:
                        subj_path = [[int(round(pt[0] * scale)), int(round(pt[1] * scale))] for pt in c]
                        m_res = pyclipper.MinkowskiSum(pattern_path, subj_path, True)
                        if m_res:
                            solution.extend(m_res)

            elif "minkowski_diff" in mode_clean or "minkowski-" in mode_clean:
                if not subj_contours:
                    return "", []
                pattern_path = []
                if clip_contours and len(clip_contours[0]) >= 3:
                    pattern_path = [[int(round(pt[0] * scale)), int(round(pt[1] * scale))] for pt in clip_contours[0]]
                else:
                    r = 5.0 * scale
                    pattern_path = [[-int(r), -int(r)], [int(r), -int(r)], [int(r), int(r)], [-int(r), int(r)]]
                for c in subj_contours:
                    if len(c) >= 2:
                        subj_path = [[int(round(pt[0] * scale)), int(round(pt[1] * scale))] for pt in c]
                        m_res = pyclipper.MinkowskiDiff(subj_path, pattern_path)
                        if m_res:
                            solution.extend(m_res)

            else:
                # Standard boolean operations (difference, intersection, union, xor)
                clip_type_map = {
                    "difference": pyclipper.CT_DIFFERENCE,
                    "diff": pyclipper.CT_DIFFERENCE,
                    "intersection": pyclipper.CT_INTERSECTION,
                    "inter": pyclipper.CT_INTERSECTION,
                    "union": pyclipper.CT_UNION,
                    "merge": pyclipper.CT_UNION,
                    "xor": pyclipper.CT_XOR
                }
                ct = clip_type_map.get(mode_clean, pyclipper.CT_DIFFERENCE)

                if ct == pyclipper.CT_DIFFERENCE and not clip_contours:
                    solution = [[[int(round(pt[0] * scale)), int(round(pt[1] * scale))] for pt in c] for c in subj_contours if len(c) >= 3]
                elif ct == pyclipper.CT_INTERSECTION and (not subj_contours or not clip_contours):
                    return "", []
                elif ct == pyclipper.CT_UNION and not clip_contours:
                    solution = [[[int(round(pt[0] * scale)), int(round(pt[1] * scale))] for pt in c] for c in subj_contours if len(c) >= 3]
                elif ct == pyclipper.CT_UNION and not subj_contours:
                    solution = [[[int(round(pt[0] * scale)), int(round(pt[1] * scale))] for pt in c] for c in clip_contours if len(c) >= 3]
                else:
                    pc = pyclipper.Pyclipper()
                    pc.StrictlySimple = bool(strictly_simple)

                    for path in ClipperEngine.clean_subject_paths(subj_contours, scale=scale):
                        if reverse_subj:
                            path = pyclipper.ReversePath(path)
                        pc.AddPath(path, pyclipper.PT_SUBJECT, True)

                    for path in ClipperEngine.clean_subject_paths(clip_contours, scale=scale):
                        if reverse_clip:
                            path = pyclipper.ReversePath(path)
                        target_pt = pyclipper.PT_SUBJECT if ct == pyclipper.CT_UNION else pyclipper.PT_CLIP
                        pc.AddPath(path, target_pt, True)

                    solution = pc.Execute(ct, pft_subj, pft_clip)

            if clean_dist and float(clean_dist) > 0.0:
                try:
                    c_dist = float(clean_dist) * scale
                    cleaned = pyclipper.CleanPolygons(solution, distance=c_dist)
                    if cleaned:
                        solution = cleaned
                except Exception:
                    pass

            if "offset" not in mode_clean and "inflate" not in mode_clean and "expand" not in mode_clean:
                if abs(float(post_offset or 0.0)) >= 0.0001 and solution:
                    try:
                        pco = pyclipper.PyclipperOffset(miter_limit=float(miter_limit or 2.0), arc_tolerance=float(arc_tolerance or 0.25) * scale)
                        for path in solution:
                            if len(path) >= 3:
                                pco.AddPath(path, jt, et)
                        post_sol = pco.Execute(float(post_offset) * scale)
                        if post_sol:
                            solution = post_sol
                            if clean_dist and float(clean_dist) > 0.0:
                                try:
                                    cleaned = pyclipper.CleanPolygons(solution, distance=float(clean_dist) * scale)
                                    if cleaned:
                                        solution = cleaned
                                except Exception:
                                    pass
                        else:
                            solution = []
                    except Exception:
                        pass

            if not solution:
                return "", []

            pieces = []
            for path in solution:
                if len(path) >= 3:
                    pts = [[round(x / scale, 2), round(y / scale, 2)] for x, y in path]
                    path_str = f"m {pts[0][0]} {pts[0][1]} " + " ".join([f"l {p[0]} {p[1]}" for p in pts[1:]])
                    piece_shape = PyxisShapeStr(
                        path_str,
                        contours=[np.array(pts, dtype=np.float64)],
                        clipper_paths=[path],
                        raw_drawing=path_str,
                        tags_prefix=""
                    )
                    pieces.append(piece_shape)

            combined_str = ClipperEngine.solution_to_shape(solution, scale=scale)
            return combined_str, pieces
        except Exception:
            return str(subject_shape or ""), [str(subject_shape or "")] if subject_shape else []

    @staticmethod
    def _fmt_clip_coord(val: float) -> str:
        """Format a numeric coordinate for 2-point rectangular ASS clip tags without trailing zeros."""
        rounded = round(float(val), 2)
        if abs(rounded) < 1e-9:
            return "0"
        if rounded == int(rounded):
            return str(int(rounded))
        return f"{rounded:.2f}".rstrip("0").rstrip(".")

    @staticmethod
    def extract_aabb_rect(shape_str: str, tol: float = 1e-2) -> tuple[float, float, float, float] | None:
        """Detect whether an ASSDraw string represents a single solid axis-aligned rectangle (AABB).

        Validates that the drawing consists of exactly one closed linear contour ('m' and 'l'
        commands only, no curves or interior holes) whose simplified non-collinear vertices form
        4 orthogonal corners at 0, 90, 180, or 270 degrees.

        Args:
            shape_str: ASSDraw vector string to inspect.
            tol: Numeric tolerance in pixels for vertex deduplication and orthogonality checks.

        Returns:
            A 4-tuple `(min_x, min_y, max_x, max_y)` representing top-left and bottom-right
            coordinates if the shape is an axis-aligned rectangle, or `None` otherwise.
        """
        s = str(shape_str or "").strip()
        if not s or s[0] not in ("m", "M"):
            return None

        tokens = s.split()
        m_count = 0
        pts: list[tuple[float, float]] = []
        i = 0
        n_tok = len(tokens)
        while i < n_tok:
            tok = tokens[i]
            if tok[0].isalpha():
                cmd = tok.lower()
                if cmd == "m":
                    m_count += 1
                    if m_count > 1:
                        return None
                elif cmd != "l":
                    return None
                i += 1
                continue
            if i + 1 >= n_tok:
                return None
            try:
                px = float(tokens[i])
                py = float(tokens[i + 1])
            except ValueError:
                return None
            pts.append((px, py))
            i += 2

        if m_count != 1 or len(pts) < 4:
            return None

        # 1. Remove consecutive duplicate vertices and redundant closing vertex
        dedup: list[tuple[float, float]] = []
        for px, py in pts:
            if not dedup or abs(px - dedup[-1][0]) > tol or abs(py - dedup[-1][1]) > tol:
                dedup.append((px, py))
        while len(dedup) > 1 and abs(dedup[-1][0] - dedup[0][0]) <= tol and abs(dedup[-1][1] - dedup[0][1]) <= tol:
            dedup.pop()
        if len(dedup) < 4:
            return None

        # 2. Collapse collinear intermediate vertices along horizontal or vertical edges
        changed = True
        while changed and len(dedup) >= 4:
            changed = False
            n_pts = len(dedup)
            for idx in range(n_pts):
                prev_pt = dedup[(idx - 1) % n_pts]
                curr_pt = dedup[idx]
                next_pt = dedup[(idx + 1) % n_pts]
                same_x = abs(prev_pt[0] - curr_pt[0]) <= tol and abs(curr_pt[0] - next_pt[0]) <= tol
                same_y = abs(prev_pt[1] - curr_pt[1]) <= tol and abs(curr_pt[1] - next_pt[1]) <= tol
                if same_x or same_y:
                    dedup = dedup[:idx] + dedup[idx + 1:]
                    changed = True
                    break

        if len(dedup) != 4:
            return None

        xs = [p[0] for p in dedup]
        ys = [p[1] for p in dedup]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        if (max_x - min_x) <= tol or (max_y - min_y) <= tol:
            return None

        # 3. Verify all 4 edges are axis-aligned and vertices match the 4 AABB corners
        for idx in range(4):
            p1 = dedup[idx]
            p2 = dedup[(idx + 1) % 4]
            if abs(p1[0] - p2[0]) > tol and abs(p1[1] - p2[1]) > tol:
                return None

        corners = ((min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y))
        for cx_c, cy_c in corners:
            if not any(abs(p[0] - cx_c) <= tol and abs(p[1] - cy_c) <= tol for p in dedup):
                return None

        return (round(min_x, 2), round(min_y, 2), round(max_x, 2), round(max_y, 2))

    @staticmethod
    def format_clip_payload(shape_str: str, tol: float = 1e-2) -> str:
        """Convert an ASSDraw path into 'x1,y1,x2,y2' if it is an AABB rectangle, else keep vector payload."""
        rect = ClipperEngine.extract_aabb_rect(shape_str, tol=tol)
        if rect is not None:
            fmt = ClipperEngine._fmt_clip_coord
            return f"{fmt(rect[0])},{fmt(rect[1])},{fmt(rect[2])},{fmt(rect[3])}"
        return str(shape_str or "").strip()

    @staticmethod
    def format_clip_tag(shape_str: str, is_iclip: bool = False, braces: bool = False, tol: float = 1e-2) -> str:
        """Format an ASS \\clip or \\iclip tag, automatically using 2-point rectangular syntax when possible."""
        tag_name = "iclip" if is_iclip else "clip"
        payload = ClipperEngine.format_clip_payload(shape_str, tol=tol)
        tag = f"\\{tag_name}({payload})"
        return f"{{{tag}}}" if braces else tag

    @staticmethod
    def offset_shape(shape_str: str, delta: float, join_type=None, scale: float = 10000.0) -> str:
        """Execute geometric morphological offset (dilation or erosion) on an ASSDraw shape.

        Expands (delta > 0) or contracts (delta < 0) polygon contours by a normal distance
        using `pyclipper.PyclipperOffset`, followed by vertex simplification via `CleanPolygons`.

        Args:
            shape_str: ASSDraw string defining the input polygon(s).
            delta: Offset distance in pixels. Positive values inflate/dilate the contour
                outward; negative values erode/deflate inward.
            join_type: Corner join style (`pyclipper.JT_ROUND`, `JT_MITER`, or `JT_SQUARE`).
                Defaults to `JT_MITER`.
            scale: Integer coordinate scaling multiplier (default: 10000.0) for fixed-point
                precision.

        Returns:
            A consolidated ASSDraw string containing the offset polygon(s), or the
            unmodified `shape_str` if delta is near zero (< 0.0001 px), contours are empty,
            or `pyclipper` is unavailable. Returns an empty string if complete erosion occurs.

        Notes:
            - Operates on closed polygons (`pyclipper.ET_CLOSEDPOLYGON`).
            - Performs post-execution decimation with `CleanPolygons` at 0.1 px distance to
                eliminate collinear vertices and micro-spikes generated during corner beveling.
            - Consumed by `Shape/Stroke`, `Shape/Concentric Borders`, procedural slicer padding,
              and inline text inflation.
        """
        if not shape_str or not str(shape_str).strip() or pyclipper is None:
            return shape_str
        if abs(float(delta)) < 0.0001:
            return shape_str

        contours = ClipperEngine.parse_assdraw(shape_str)
        if not contours:
            return shape_str

        try:
            paths = ClipperEngine.clean_subject_paths(contours, scale=scale)
            if not paths:
                return shape_str
            try:
                # Normalize polygon hierarchy and winding orientations (outer = positive, holes = negative)
                simplified = pyclipper.SimplifyPolygons(paths, pyclipper.PFT_EVENODD)
                if simplified:
                    paths = simplified
            except Exception:
                pass

            pco = pyclipper.PyclipperOffset(miter_limit=2.0, arc_tolerance=0.25 * scale)
            jt = join_type if join_type is not None else pyclipper.JT_MITER
            pco.AddPaths(paths, jt, pyclipper.ET_CLOSEDPOLYGON)

            solution = pco.Execute(float(delta) * scale)
            if not solution:
                return ""

            try:
                clean_sol = pyclipper.CleanPolygons(solution, distance=0.1 * scale)
                if clean_sol:
                    solution = clean_sol
            except Exception:
                pass

            return ClipperEngine.solution_to_shape(solution, scale=scale)
        except Exception:
            return shape_str

    @staticmethod
    def contours_to_assdraw(contours) -> str:
        """Serialise a collection of NumPy contour coordinate arrays into an ASSDraw string.

        Translates discrete point sequences into standard Aegisub vector drawing tokens
        (`m x y l x y...`), with coordinates rounded to 2 decimal places. Returns an
        optimised PyxisShapeStr caching the underlying contours for zero-copy pipelines.

        Args:
            contours: An iterable of point arrays or sequences, where each contour is
                represented as an (N, 2) array or a list of [x, y] coordinates.

        Returns:
            PyxisShapeStr: A consolidated ASSDraw command string formatted with move (`m`)
            and line (`l`) tokens separated by spaces, or an empty string if `contours` is empty.

        Notes:
            - Discards degenerate empty contours.
            - Formats floating-point coordinates with standard round-half-to-even to 2 decimal
              places for compact and legible subtitle scripts.
        """
        if not contours:
            return ""
        parts = []
        valid_contours = []
        for cnt in contours:
            if len(cnt) == 0:
                continue
            pts = cnt if isinstance(cnt, (list, tuple)) else cnt.tolist()
            p0 = pts[0]
            seg = [f"m {round(float(p0[0]), 2)} {round(float(p0[1]), 2)}"]
            for p in pts[1:]:
                seg.append(f"l {round(float(p[0]), 2)} {round(float(p[1]), 2)}")
            parts.append(" ".join(seg))
            valid_contours.append(np.asarray(cnt, dtype=np.float64))
        res_str = " ".join(parts)
        if not res_str:
            return ""
        return PyxisShapeStr(
            res_str,
            contours=valid_contours,
            raw_drawing=res_str,
            tags_prefix=""
        )

    @staticmethod
    def stroke_shape(shape_str: str, width: float = 4.0, join_mode: str = "Round", cap_mode: str = "Round", miter_limit: float = 2.0, scale: float = 10000.0) -> str:
        """Convert open paths or closed polygons into closed ASSDraw stroke outlines of uniform thickness.

        Generates constant-width vector strokes:
        - For open lines and splines: sweeps a thick ribbon along the path with configurable
          line terminations (Round, Square, Flat/Butt).
        - For closed polygons: synthesises a hollow border outline via the boolean difference
          between an outer dilation and an inner erosion (P_{w/2} \\ P_{-w/2}).

        Args:
            shape_str: ASSDraw string defining the input geometry.
            width: Stroke thickness in pixels (minimum: 0.01 px, default: 4.0 px).
            join_mode: Corner join style ('Round', 'Miter', 'Bevel' / 'Square').
            cap_mode: Termination cap style for open paths ('Round' / 'Bezier',
                'Square', 'Flat' / 'Butt').
            miter_limit: Maximum miter length ratio before clamping acute corners (default: 2.0).
            scale: Integer coordinate scaling multiplier (default: 10000.0).

        Returns:
            A consolidated ASSDraw string representing the closed stroke geometry, or
            the original `shape_str` if input is invalid or `pyclipper` is unavailable.

        Notes:
            - Distinguishes open vs. closed contours by testing coincidence of the first
              and last vertices within a 0.0001 px tolerance.
            - Utilises `ET_OPENROUND`, `ET_OPENSQUARE`, or `ET_OPENBUTT` for open paths,
              and `PyclipperOffset` + `boolean_difference` for closed contours.
            - Consumed by the `Shape/Stroke` node and kinetic line animations.
        """
        if not shape_str or not str(shape_str).strip() or pyclipper is None:
            return shape_str
        w = max(0.01, float(width))
        if w < 0.0001:
            return shape_str

        contours = ClipperEngine.parse_assdraw(shape_str, min_points=2)
        if not contours:
            return shape_str

        jm_clean = str(join_mode).strip().lower()
        if "miter" in jm_clean:
            jt = pyclipper.JT_MITER
        elif "bevel" in jm_clean or "square" in jm_clean:
            jt = pyclipper.JT_SQUARE
        else:
            jt = pyclipper.JT_ROUND

        cm_clean = str(cap_mode).strip().lower()
        if "square" in cm_clean:
            et_open = pyclipper.ET_OPENSQUARE
        elif "flat" in cm_clean or "butt" in cm_clean:
            et_open = pyclipper.ET_OPENBUTT
        elif "bezier" in cm_clean or "round" in cm_clean:
            et_open = pyclipper.ET_OPENROUND
        else:
            et_open = pyclipper.ET_OPENROUND

        results = []
        for c in contours:
            if len(c) < 2:
                continue
            is_closed = len(c) >= 3 and (abs(float(c[0][0]) - float(c[-1][0])) < 1e-4 and abs(float(c[0][1]) - float(c[-1][1])) < 1e-4)

            if is_closed:
                c_str = ClipperEngine.contours_to_assdraw([c])
                outer = ClipperEngine.offset_shape(c_str, delta=w / 2.0, join_type=jt, scale=scale)
                inner = ClipperEngine.offset_shape(c_str, delta=-w / 2.0, join_type=jt, scale=scale)
                diff = ClipperEngine.boolean_difference(outer, inner, scale=scale)
                if diff and diff.strip():
                    results.append(diff)
                elif outer and outer.strip():
                    results.append(outer)
            else:
                try:
                    pco = pyclipper.PyclipperOffset(miter_limit=float(miter_limit), arc_tolerance=0.25 * scale)
                    path = [[int(round(float(pt[0]) * scale)), int(round(float(pt[1]) * scale))] for pt in c]
                    pco.AddPath(path, jt, et_open)
                    solution = pco.Execute((w / 2.0) * scale)
                    if not solution:
                        continue
                    try:
                        clean_sol = pyclipper.CleanPolygons(solution, distance=0.1 * scale)
                        if clean_sol:
                            solution = clean_sol
                    except Exception:
                        pass
                    code_parts = []
                    for path in solution:
                        if len(path) >= 3:
                            pts = [[round(x / scale, 2), round(y / scale, 2)] for x, y in path]
                            path_str = f"m {pts[0][0]} {pts[0][1]} " + " ".join([f"l {p[0]} {p[1]}" for p in pts[1:]])
                            code_parts.append(path_str)
                    if code_parts:
                        results.append(" ".join(code_parts))
                except Exception:
                    continue

        return " ".join(results)

    @staticmethod
    def slice_grid(shape_str: str, cols: int = 2, rows: int = 2, size_x: float = 0.0, size_y: float = 0.0,
                   scale_x: float = 1.0, scale_y: float = 1.0, offset_x: float = 0.0, offset_y: float = 0.0,
                   angle: float = 0.0, overlap: float = 0.0, accel: float = 1.0, order: str = "79",
                   text_scale: float = 1.0, pre_offset: float = 0.0, engine_mode: str = "grid",
                   accel_x: float = 1.0, accel_y: float = 1.0, pattern_shape: str = ""):
        """Execute universal 1D/2D spatial segmentation and procedural mesh tessellation.

        Slices an input ASSDraw vector shape into discrete polygonal puzzle pieces or
        cellular fragments using a comprehensive suite of 23+ procedural mesh generators,
        adaptive tessellation algorithms, and fixed-point Clipper boolean intersections.

        Args:
            shape_str: ASSDraw string defining the subject polygon to segment.
            cols: Number of column divisions or horizontal cell frequency (default: 2).
            rows: Number of row divisions or vertical cell frequency (default: 2).
            size_x: Explicit cell width in pixels. If 0.0, dynamically calculated from
                bounding box dimensions and column count.
            size_y: Explicit cell height in pixels. If 0.0, dynamically calculated from
                bounding box dimensions and row count.
            scale_x: Horizontal scale factor applied to the tessellation lattice.
            scale_y: Vertical scale factor applied to the tessellation lattice.
            offset_x: Horizontal spatial shift in pixels applied to the cutting grid.
            offset_y: Vertical spatial shift in pixels applied to the cutting grid.
            angle: Rotational orientation in degrees applied to the lattice around the
                shape's centroid.
            overlap: Normal offset distance in pixels applied to each individual cutting mask
                (positive expands pieces to overlap; negative creates inter-piece gaps/gutters).
            accel: Global non-linear power distribution exponent for grid intervals.
            order: Canonical 2D spatial traversal ordering code (Numpad e.g. '79', '97',
                '13', '31', or radial '5', '-5', 'cw', 'ccw', 'rand').
            text_scale: Pre-scaling factor applied to the subject geometry prior to slicing.
            pre_offset: Pre-dilation or erosion distance in pixels applied to the subject
                geometry prior to slicing.
            engine_mode: Tessellation algorithm identifier. Supported modes include:
                - Standard 1D/2D: 'grid' (cartesian grid), 'horizontal' (1D bands),
                  'vertical' (1D columns).
                - Regular & Semiregular Tilings: 'hex' / 'hexagonal' (honeycomb),
                  'tri' / 'triangular' (equilateral triangles), 'dia' / 'diamond' (rhombic),
                  'octagon' (octagonal-square mosaic), 'kagome' (trihexagonal weave),
                  'rhombille' / 'cubes' (3D isometric cubes).
                - Curvilinear & Natural: 'ring' / 'rings' (concentric circular bands),
                  'ray' / 'rays' (radial wedges), 'bez' / 'bezier' (sinusoidal/bezier waves),
                  'scallop' (fish scale arches), 'web' / 'spiderweb' (radial cobweb).
                - Stochastic & Cellular: 'vor' / 'voronoi' (crystallographic cells),
                  'delaunay' / 'lowpoly' (low-poly triangulations).
                - Architectural & Structural: 'brick' (staggered 50% running bond),
                  'herringbone' (orthogonal zigzag weave), 'ashlar' (multicellular masonry),
                  'mondrian' (neoplasticist hierarchical rectangles).
                - Algorithmic & Generative: 'quad' / 'quadtree' (deterministic spatial quadtree),
                  'jigsaw' / 'puzzle' (interlocking tabs with cubic bezier keys),
                  'truchet' (curved tile mazes), 'circuit' (printed circuit board traces),
                  'pattern' / 'modular' (custom repetitive template from `pattern_shape`).
            accel_x: Non-linear spacing power exponent along the horizontal axis.
            accel_y: Non-linear spacing power exponent along the vertical axis.
            pattern_shape: ASSDraw template shape used as custom modular cutting mask when
                `engine_mode='pattern'`.

        Returns:
            list[dict]: A list of segmented piece dictionaries sorted according to `order`,
            where each dictionary contains:
                - 'code' (str): The resulting ASSDraw geometry of the intersecting piece.
                - 'cx' (float): The horizontal centroid coordinate of the piece.
                - 'cy' (float): The vertical centroid coordinate of the piece.
                - 'col' (int): Logical column index in the tessellation lattice.
                - 'row' (int): Logical row index in the tessellation lattice.

        Notes:
            - Results are memoised in the high-performance LRU cache `_SLICE_GRID_CACHE`
              (1024 slots) to prevent redundant C-extension clipping across frames.
            - Consumed centrally by the `Shape/Slicer` node, sub-loop generators, and
              particle/mesh dispersion graphs.
        """
        if accel != 1.0:
            if accel_x == 1.0: accel_x = accel
            if accel_y == 1.0: accel_y = accel

        norm_mode = str(engine_mode).lower().strip()
        cache_key = (
            str(shape_str).strip(),
            norm_mode,
            int(cols), int(rows),
            round(float(size_x), 3), round(float(size_y), 3),
            round(float(scale_x), 3), round(float(scale_y), 3),
            round(float(offset_x), 3), round(float(offset_y), 3),
            round(float(angle), 2), round(float(overlap), 2),
            round(float(accel_x), 3), round(float(accel_y), 3),
            str(order or "79").strip().lower(),
            round(float(text_scale), 3), round(float(pre_offset), 3),
            str(pattern_shape).strip()
        )

        if cache_key in _SLICE_GRID_CACHE:
            cached = _SLICE_GRID_CACHE[cache_key]
            _SLICE_GRID_CACHE.move_to_end(cache_key)
            return [p.copy() for p in cached]

        if text_scale != 1.0:
            shape_str = ClipperEngine.transform_shape(shape_str, mode="scale", factor=text_scale)

        if pre_offset != 0.0:
            shape_str = ClipperEngine.offset_shape(shape_str, delta=pre_offset)

        contours = ClipperEngine.parse_assdraw(shape_str)
        if not contours:
            return []

        min_x, min_y, max_x, max_y, cx, cy, w, h = ClipperEngine.get_bbox(contours)

        cols = max(1, int(cols))
        rows = max(1, int(rows))
        ang_rad = math.radians(-angle)
        cos_a, sin_a = math.cos(ang_rad), math.sin(ang_rad)

        mode_key = str(engine_mode).lower().strip()

        D_w = (w * abs(cos_a) + h * abs(sin_a) + 0.1) * float(scale_x)
        D_h = (h * abs(cos_a) + w * abs(sin_a) + 0.1) * float(scale_y)

        def rot_point(lx, ly):
            return cx + lx * cos_a - ly * sin_a, cy + lx * sin_a + ly * cos_a

        masks = []

        if mode_key == "hex":
            R = max(2.0, float(size_x)) if (size_x and float(size_x) > 0) else max(5.0, h / 3.5)
            H = 1.73205081 * R
            c_start = int(math.floor(min_x / (1.5 * R))) - 1
            c_end = int(math.ceil(max_x / (1.5 * R))) + 1
            r_start = int(math.floor(min_y / H)) - 1
            r_end = int(math.ceil(max_y / H)) + 1
            for c in range(c_start, c_end + 1):
                for r in range(r_start, r_end + 1):
                    screen_cx = c * 1.5 * R
                    screen_cy = r * H
                    if abs(c % 2) == 1:
                        screen_cy += H / 2.0
                    hex_code = f"m {screen_cx + R:.3f} {screen_cy:.3f} l {screen_cx + R*0.5:.3f} {screen_cy + R*0.866025:.3f} l {screen_cx - R*0.5:.3f} {screen_cy + R*0.866025:.3f} l {screen_cx - R:.3f} {screen_cy:.3f} l {screen_cx - R*0.5:.3f} {screen_cy - R*0.866025:.3f} l {screen_cx + R*0.5:.3f} {screen_cy - R*0.866025:.3f} l {screen_cx + R:.3f} {screen_cy:.3f}"
                    masks.append({"code": hex_code, "cx": screen_cx, "cy": screen_cy, "col": c, "row": r})

        elif mode_key == "tri":
            R = max(2.0, float(size_x)) if (size_x and float(size_x) > 0) else max(5.0, h / 3.5)
            L = R * 2.0
            H = L * 0.86602540378
            c_start = int(math.floor(min_x / L)) - 1
            c_end = int(math.ceil(max_x / L)) + 1
            r_start = int(math.floor(min_y / H)) - 1
            r_end = int(math.ceil(max_y / H)) + 1
            for r in range(r_start, r_end + 1):
                y1, y2 = r * H, (r + 1) * H
                for c in range(c_start, c_end + 1):
                    base_x = c * L
                    if abs(r % 2) == 0:
                        up_cx, down_cx = base_x, base_x + L/2.0
                    else:
                        down_cx, up_cx = base_x, base_x + L/2.0
                    u_cx, u_cy = up_cx, y1
                    tri_up = f"m {u_cx:.3f} {u_cy:.3f} l {u_cx - L/2.0:.3f} {u_cy + H:.3f} l {u_cx + L/2.0:.3f} {u_cy + H:.3f} l {u_cx:.3f} {u_cy:.3f}"
                    masks.append({"code": tri_up, "cx": u_cx, "cy": u_cy + (2*H/3.0), "col": c, "row": r})
                    d_cx, d_cy = down_cx, y2
                    tri_down = f"m {d_cx - L/2.0:.3f} {d_cy - H:.3f} l {d_cx + L/2.0:.3f} {d_cy - H:.3f} l {d_cx:.3f} {d_cy:.3f} l {d_cx - L/2.0:.3f} {d_cy - H:.3f}"
                    masks.append({"code": tri_down, "cx": d_cx, "cy": d_cy - (2*H/3.0), "col": c, "row": r})

        elif mode_key in ["diamond", "dia"]:
            R = max(2.0, float(size_x)) if (size_x and float(size_x) > 0) else max(5.0, h / 3.5)
            H_step, W_step = R, R * 2.0
            c_start = int(math.floor(min_x / W_step)) - 1
            c_end = int(math.ceil(max_x / W_step)) + 1
            r_start = int(math.floor(min_y / H_step)) - 1
            r_end = int(math.ceil(max_y / H_step)) + 1
            for r in range(r_start, r_end + 1):
                for c in range(c_start, c_end + 1):
                    screen_cx = c * W_step
                    screen_cy = r * H_step
                    if abs(r % 2) == 1:
                        screen_cx += R
                    dia_code = f"m {screen_cx:.3f} {screen_cy - R:.3f} l {screen_cx + R:.3f} {screen_cy:.3f} l {screen_cx:.3f} {screen_cy + R:.3f} l {screen_cx - R:.3f} {screen_cy:.3f} l {screen_cx:.3f} {screen_cy - R:.3f}"
                    masks.append({"code": dia_code, "cx": screen_cx, "cy": screen_cy, "col": c, "row": r})

        elif mode_key in ["rings", "ring"]:
            ring_w = max(2.0, float(size_x)) if (size_x and float(size_x) > 0) else max(4.0, h / 5.0)
            max_r = math.sqrt((w/2.0)**2 + (h/2.0)**2) + 20.0
            num_rings = int(math.ceil(max_r / ring_w))
            for i in range(num_rings):
                r_in = i * ring_w
                r_out = (i + 1) * ring_w
                c_out = ClipperEngine.make_circle(cx, cy, r_out)
                if r_in == 0:
                    masks.append({"code": c_out, "cx": cx, "cy": cy, "col": i+1, "row": 1})
                else:
                    c_in = ClipperEngine.make_circle(cx, cy, r_in)
                    ring_code = ClipperEngine.boolean_difference(c_out, c_in)
                    masks.append({"code": ring_code, "cx": cx, "cy": cy, "col": i+1, "row": 1})

        elif mode_key in ["rays", "ray"]:
            ang_step = max(1.0, min(360.0, float(size_x) if (size_x and float(size_x) > 0) else 30.0))
            num_rays = int(math.ceil(360.0 / ang_step))
            max_polar_R = math.sqrt((w/2.0)**2 + (h/2.0)**2) + 20.0
            for i in range(num_rays):
                a1_deg = i * ang_step
                a2_deg = min(360.0, (i + 1) * ang_step)
                pts = [f"{cx:.3f} {cy:.3f}"]
                arc_steps = max(1, int(math.ceil((a2_deg - a1_deg) / 10.0)))
                for j in range(arc_steps + 1):
                    a = math.radians(a1_deg + (a2_deg - a1_deg) * (j / float(arc_steps)))
                    pts.append(f"{cx + max_polar_R * math.cos(a):.3f} {cy + max_polar_R * math.sin(a):.3f}")
                mask_code = "m " + " l ".join(pts) + f" l {cx:.3f} {cy:.3f}"
                mid_a = math.radians((a1_deg + a2_deg) / 2.0)
                v_dist = (2.0 / 3.0) * max_polar_R
                masks.append({"code": mask_code, "cx": cx + math.cos(mid_a)*v_dist, "cy": cy + math.sin(mid_a)*v_dist, "col": i+1, "row": 1})

        elif mode_key == "quad":
            min_size = max(4.0, float(size_x) if (size_x and float(size_x) > 0) else 10.0)
            prob = float(accel_x) if (accel_x and float(accel_x) > 0) else 0.45
            base_size = min_size * 8.0
            c_start = int(math.floor(min_x / base_size)) - 1
            c_end = int(math.ceil(max_x / base_size)) + 1
            r_start = int(math.floor(min_y / base_size)) - 1
            r_end = int(math.ceil(max_y / base_size)) + 1
            
            def subdivide_quad(gx, gy, size, c_idx, r_idx):
                if gx + size < min_x or gx > max_x or gy + size < min_y or gy > max_y:
                    return
                if size <= min_size * 1.1 or ClipperEngine.hash_rand(gx, gy) <= prob:
                    quad_code = f"m {gx:.3f} {gy:.3f} l {gx + size:.3f} {gy:.3f} l {gx + size:.3f} {gy + size:.3f} l {gx:.3f} {gy + size:.3f} l {gx:.3f} {gy:.3f}"
                    masks.append({"code": quad_code, "cx": gx + size/2.0, "cy": gy + size/2.0, "col": c_idx, "row": r_idx})
                else:
                    half = size / 2.0
                    subdivide_quad(gx, gy, half, c_idx * 2, r_idx * 2)
                    subdivide_quad(gx + half, gy, half, c_idx * 2 + 1, r_idx * 2)
                    subdivide_quad(gx, gy + half, half, c_idx * 2, r_idx * 2 + 1)
                    subdivide_quad(gx + half, gy + half, half, c_idx * 2 + 1, r_idx * 2 + 1)
                    
            for c in range(c_start, c_end + 1):
                for r in range(r_start, r_end + 1):
                    subdivide_quad(c * base_size, r * base_size, base_size, c, r)

        elif mode_key in ["bezier", "bez"]:
            W = max(10.0, float(size_x) * 2.0 if (size_x and float(size_x) > 0) else 20.0)
            c_start = int(math.floor(min_x / W)) - 1
            c_end = int(math.ceil(max_x / W)) + 1
            r_start = int(math.floor(min_y / W)) - 1
            r_end = int(math.ceil(max_y / W)) + 1
            
            def get_bezier_edge(etype, c, r, x1, y1, x2, y2):
                rand1 = ClipperEngine.hash_rand(c, r, 1 if etype == "H" else 2)
                rand2 = ClipperEngine.hash_rand(c, r, 3 if etype == "H" else 4)
                amp1 = (rand1 - 0.5) * 1.5 * W
                amp2 = (rand2 - 0.5) * 1.5 * W
                dx, dy = x2 - x1, y2 - y1
                length = math.sqrt(dx*dx + dy*dy)
                if length == 0: length = 1.0
                nx, ny = -dy / length, dx / length
                cp1x, cp1y = x1 + dx * 0.33 + nx * amp1, y1 + dy * 0.33 + ny * amp1
                cp2x, cp2y = x1 + dx * 0.66 + nx * amp2, y1 + dy * 0.66 + ny * amp2
                return {
                    "fwd": f"b {cp1x:.3f} {cp1y:.3f} {cp2x:.3f} {cp2y:.3f} {x2:.3f} {y2:.3f}",
                    "bwd": f"b {cp2x:.3f} {cp2y:.3f} {cp1x:.3f} {cp1y:.3f} {x1:.3f} {y1:.3f}"
                }
                
            for c in range(c_start, c_end + 1):
                for r in range(r_start, r_end + 1):
                    tl_x, tl_y = c * W, r * W
                    tr_x, tr_y = (c + 1) * W, r * W
                    br_x, br_y = (c + 1) * W, (r + 1) * W
                    bl_x, bl_y = c * W, (r + 1) * W
                    top_edge = get_bezier_edge("H", c, r, tl_x, tl_y, tr_x, tr_y)["fwd"]
                    right_edge = get_bezier_edge("V", c + 1, r, tr_x, tr_y, br_x, br_y)["fwd"]
                    bottom_edge = get_bezier_edge("H", c, r + 1, bl_x, bl_y, br_x, br_y)["bwd"]
                    left_edge = get_bezier_edge("V", c, r, tl_x, tl_y, bl_x, bl_y)["bwd"]
                    cell_code = f"m {tl_x:.3f} {tl_y:.3f} {top_edge} {right_edge} {bottom_edge} {left_edge}"
                    masks.append({"code": cell_code, "cx": (tl_x + br_x)/2.0, "cy": (tl_y + br_y)/2.0, "col": c, "row": r})

        elif mode_key in ["voronoi", "vor"]:
            cell_size = max(8.0, float(size_x) if (size_x and float(size_x) > 0) else 20.0)
            cell_size_key = round(cell_size, 4)
            c_start = int(math.floor(min_x / cell_size)) - 1
            c_end = int(math.ceil(max_x / cell_size)) + 1
            r_start = int(math.floor(min_y / cell_size)) - 1
            r_end = int(math.ceil(max_y / cell_size)) + 1

            pt_map = None
            P = cell_size * 2.5

            for c in range(c_start, c_end + 1):
                for r in range(r_start, r_end + 1):
                    v_key = (cell_size_key, c, r)
                    cached_cell = _VORONOI_CELL_CACHE.get(v_key)
                    if cached_cell is not None:
                        _VORONOI_CELL_CACHE.move_to_end(v_key)
                        cell_code, p1x, p1y = cached_cell
                        masks.append({"code": cell_code, "cx": p1x, "cy": p1y, "col": c, "row": r})
                        continue

                    if pt_map is None:
                        pt_map = {}
                        for pc in range(c_start - 2, c_end + 3):
                            for pr in range(r_start - 2, r_end + 3):
                                rx = ClipperEngine.hash_rand(pc, pr, 777)
                                ry = ClipperEngine.hash_rand(r=pr, c=pc, seed=888) if False else ClipperEngine.hash_rand(pr, pc, 888)
                                pt_map[(pc, pr)] = (pc * cell_size + rx * cell_size, pr * cell_size + ry * cell_size)

                    p1x, p1y = pt_map[(c, r)]
                    poly = [
                        (p1x - P, p1y - P),
                        (p1x + P, p1y - P),
                        (p1x + P, p1y + P),
                        (p1x - P, p1y + P),
                    ]
                    for dc in (-2, -1, 0, 1, 2):
                        for dr in (-2, -1, 0, 1, 2):
                            if dc == 0 and dr == 0:
                                continue
                            p2x, p2y = pt_map[(c + dc, r + dr)]
                            nx = p1x - p2x
                            ny = p1y - p2y
                            length = math.hypot(nx, ny)
                            if length > 0.001:
                                inv_len = 1.0 / length
                                clipped = _clip_convex_poly_halfplane(
                                    poly,
                                    (p1x + p2x) * 0.5,
                                    (p1y + p2y) * 0.5,
                                    nx * inv_len,
                                    ny * inv_len,
                                )
                                if len(clipped) >= 3:
                                    poly = clipped

                    cell_code = (
                        f"m {poly[0][0]:.3f} {poly[0][1]:.3f} "
                        + " ".join(f"l {vx:.3f} {vy:.3f}" for vx, vy in poly[1:])
                        + f" l {poly[0][0]:.3f} {poly[0][1]:.3f}"
                    )
                    if len(_VORONOI_CELL_CACHE) >= _MAX_VORONOI_CELL_CACHE:
                        _VORONOI_CELL_CACHE.popitem(last=False)
                    _VORONOI_CELL_CACHE[v_key] = (cell_code, p1x, p1y)
                    masks.append({"code": cell_code, "cx": p1x, "cy": p1y, "col": c, "row": r})

        elif mode_key == "ashlar":
            min_w = max(2.0, float(size_x) if (size_x and float(size_x) > 0) else 10.0)
            max_w = max(min_w + 1.0, float(size_y) if (size_y and float(size_y) > min_w) else min_w * 4.0)
            row_h = max(2.0, float(size_x) if (size_x and float(size_x) > 0) else 15.0)
            S = (max_w + min_w) / 2.0
            J = (max_w - min_w) / 2.0
            c_start = int(math.floor(min_x / S)) - 1
            c_end = int(math.ceil(max_x / S)) + 1
            r_start = int(math.floor(min_y / row_h)) - 1
            r_end = int(math.ceil(max_y / row_h)) + 1
            for r in range(r_start, r_end + 1):
                screen_y = r * row_h
                for c in range(c_start, c_end + 1):
                    hash_l = ClipperEngine.hash_rand(c, r, 111)
                    screen_x_left = c * S + hash_l * J
                    hash_r = ClipperEngine.hash_rand(c + 1, r, 111)
                    screen_x_right = (c + 1) * S + hash_r * J
                    if screen_x_right >= min_x and screen_x_left <= max_x:
                        cx1, cx2 = screen_x_left, screen_x_right
                        cy1, cy2 = screen_y, screen_y + row_h
                        rect_code = f"m {cx1:.3f} {cy1:.3f} l {cx2:.3f} {cy1:.3f} l {cx2:.3f} {cy2:.3f} l {cx1:.3f} {cy2:.3f} l {cx1:.3f} {cy1:.3f}"
                        masks.append({"code": rect_code, "cx": (cx1 + cx2)/2.0, "cy": (cy1 + cy2)/2.0, "col": c, "row": r})

        elif mode_key == "brick":
            W = max(2.0, float(size_x) if (size_x and float(size_x) > 0) else 30.0)
            H = max(2.0, float(size_y) if (size_y and float(size_y) > 0) else 15.0)
            offset_ratio = 0.5
            r_start = int(math.floor(min_y / H)) - 1
            r_end = int(math.ceil(max_y / H)) + 1
            for r in range(r_start, r_end + 1):
                row_offset = (abs(r) % 2) * W * offset_ratio
                c_start = int(math.floor((min_x - row_offset) / W)) - 1
                c_end = int(math.ceil((max_x - row_offset) / W)) + 1
                for c in range(c_start, c_end + 1):
                    screen_x = c * W + row_offset
                    screen_y = r * H
                    brick_code = f"m {screen_x:.3f} {screen_y:.3f} l {screen_x + W:.3f} {screen_y:.3f} l {screen_x + W:.3f} {screen_y + H:.3f} l {screen_x:.3f} {screen_y + H:.3f} l {screen_x:.3f} {screen_y:.3f}"
                    masks.append({"code": brick_code, "cx": screen_x + W/2.0, "cy": screen_y + H/2.0, "col": c, "row": r})

        elif mode_key in ["mondrian"]:
            min_size = max(4.0, float(size_x) if (size_x and float(size_x) > 0) else 12.0)
            prob = float(accel_x) if (accel_x and float(accel_x) > 0) else 0.45
            base_size = min_size * 8.0
            c_start = int(math.floor(min_x / base_size)) - 1
            c_end = int(math.ceil(max_x / base_size)) + 1
            r_start = int(math.floor(min_y / base_size)) - 1
            r_end = int(math.ceil(max_y / base_size)) + 1
            
            def subdivide_mondrian(gx, gy, gw, gh, c_idx, r_idx):
                if gx + gw < min_x or gx > max_x or gy + gh < min_y or gy > max_y:
                    return
                stop = False
                if max(gw, gh) <= min_size * 1.5:
                    stop = True
                elif max(gw, gh) <= min_size * 4.0 and ClipperEngine.hash_rand(gx, gy, 99) <= prob:
                    stop = True
                if stop:
                    rect_code = f"m {gx:.3f} {gy:.3f} l {gx + gw:.3f} {gy:.3f} l {gx + gw:.3f} {gy + gh:.3f} l {gx:.3f} {gy + gh:.3f} l {gx:.3f} {gy:.3f}"
                    masks.append({"code": rect_code, "cx": gx + gw/2.0, "cy": gy + gh/2.0, "col": c_idx, "row": r_idx})
                else:
                    if gw > gh * 1.5:
                        split_x = True
                    elif gh > gw * 1.5:
                        split_x = False
                    else:
                        split_x = ClipperEngine.hash_rand(gx, gy, 123) > 0.5
                    ratio = 0.3 + 0.4 * ClipperEngine.hash_rand(gx, gy, 456)
                    if split_x:
                        w1 = gw * ratio
                        w2 = gw - w1
                        subdivide_mondrian(gx, gy, w1, gh, c_idx * 2, r_idx)
                        subdivide_mondrian(gx + w1, gy, w2, gh, c_idx * 2 + 1, r_idx)
                    else:
                        h1 = gh * ratio
                        h2 = gh - h1
                        subdivide_mondrian(gx, gy, gw, h1, c_idx, r_idx * 2)
                        subdivide_mondrian(gx, gy + h1, gw, h2, c_idx, r_idx * 2 + 1)
                        
            for c in range(c_start, c_end + 1):
                for r in range(r_start, r_end + 1):
                    subdivide_mondrian(c * base_size, r * base_size, base_size, base_size, c, r)

        elif mode_key == "herringbone":
            L = max(2.0, float(size_x) if (size_x and float(size_x) > 0) else 30.0)
            W = max(1.0, float(size_y) if (size_y and float(size_y) > 0) else 10.0)
            pad = max(L, W) * 2.0
            sx1, sx2 = min_x - pad, max_x + pad
            sy1, sy2 = min_y - pad, max_y + pad
            
            def get_cr(x, y):
                return (x - y) / (2.0 * L), (x + y) / (2.0 * W)
                
            c1, r1 = get_cr(sx1, sy1)
            c2, r2 = get_cr(sx2, sy1)
            c3, r3 = get_cr(sx1, sy2)
            c4, r4 = get_cr(sx2, sy2)
            c_start = int(math.floor(min(c1, c2, c3, c4)))
            c_end = int(math.ceil(max(c1, c2, c3, c4)))
            r_start = int(math.floor(min(r1, r2, r3, r4)))
            r_end = int(math.ceil(max(r1, r2, r3, r4)))
            
            for c in range(c_start, c_end + 1):
                for r in range(r_start, r_end + 1):
                    base_cx = c * L + r * W
                    base_cy = -c * L + r * W
                    hx, hy = base_cx, base_cy
                    h_code = f"m {hx:.3f} {hy:.3f} l {hx + L:.3f} {hy:.3f} l {hx + L:.3f} {hy + W:.3f} l {hx:.3f} {hy + W:.3f} l {hx:.3f} {hy:.3f}"
                    masks.append({"code": h_code, "cx": hx + L/2.0, "cy": hy + W/2.0, "col": c, "row": r})
                    vx, vy = base_cx + L, base_cy + W - L
                    v_code = f"m {vx:.3f} {vy:.3f} l {vx + W:.3f} {vy:.3f} l {vx + W:.3f} {vy + L:.3f} l {vx:.3f} {vy + L:.3f} l {vx:.3f} {vy:.3f}"
                    masks.append({"code": v_code, "cx": vx + W/2.0, "cy": vy + L/2.0, "col": c, "row": r})

        elif mode_key == "delaunay":
            cell_size = max(8.0, float(size_x) if (size_x and float(size_x) > 0) else 15.0)
            c_start = int(math.floor(min_x / cell_size)) - 1
            c_end = int(math.ceil(max_x / cell_size)) + 1
            r_start = int(math.floor(min_y / cell_size)) - 1
            r_end = int(math.ceil(max_y / cell_size)) + 1
            
            def get_delaunay_pt(c, r):
                rx = ClipperEngine.hash_rand(c, r, 2024)
                ry = ClipperEngine.hash_rand(r, c, 4202)
                return c * cell_size + rx * cell_size, r * cell_size + ry * cell_size
                
            def dist_sq(x1, y1, x2, y2):
                return (x2 - x1)**2 + (y2 - y1)**2
                
            for c in range(c_start, c_end + 1):
                for r in range(r_start, r_end + 1):
                    tl_x, tl_y = get_delaunay_pt(c, r)
                    tr_x, tr_y = get_delaunay_pt(c + 1, r)
                    bl_x, bl_y = get_delaunay_pt(c, r + 1)
                    br_x, br_y = get_delaunay_pt(c + 1, r + 1)
                    d1 = dist_sq(tl_x, tl_y, br_x, br_y)
                    d2 = dist_sq(tr_x, tr_y, bl_x, bl_y)
                    if d1 < d2:
                        tri1 = f"m {tl_x:.3f} {tl_y:.3f} l {tr_x:.3f} {tr_y:.3f} l {br_x:.3f} {br_y:.3f} l {tl_x:.3f} {tl_y:.3f}"
                        tri2 = f"m {tl_x:.3f} {tl_y:.3f} l {br_x:.3f} {br_y:.3f} l {bl_x:.3f} {bl_y:.3f} l {tl_x:.3f} {tl_y:.3f}"
                        masks.append({"code": tri1, "cx": (tl_x + tr_x + br_x)/3.0, "cy": (tl_y + tr_y + br_y)/3.0, "col": c, "row": r})
                        masks.append({"code": tri2, "cx": (tl_x + br_x + bl_x)/3.0, "cy": (tl_y + br_y + bl_y)/3.0, "col": c, "row": r})
                    else:
                        tri1 = f"m {tl_x:.3f} {tl_y:.3f} l {tr_x:.3f} {tr_y:.3f} l {bl_x:.3f} {bl_y:.3f} l {tl_x:.3f} {tl_y:.3f}"
                        tri2 = f"m {tr_x:.3f} {tr_y:.3f} l {br_x:.3f} {br_y:.3f} l {bl_x:.3f} {bl_y:.3f} l {tr_x:.3f} {tr_y:.3f}"
                        masks.append({"code": tri1, "cx": (tl_x + tr_x + bl_x)/3.0, "cy": (tl_y + tr_y + bl_y)/3.0, "col": c, "row": r})
                        masks.append({"code": tri2, "cx": (tr_x + br_x + bl_x)/3.0, "cy": (tr_y + br_y + bl_y)/3.0, "col": c, "row": r})

        elif mode_key == "scallop":
            R = max(2.0, float(size_x) if (size_x and float(size_x) > 0) else 12.0)
            k = R * 0.55228475
            H_step = R
            W_step = R * 2.0
            c_start = int(math.floor(min_x / W_step)) - 2
            c_end = int(math.ceil(max_x / W_step)) + 2
            r_start = int(math.floor(min_y / H_step)) - 2
            r_end = int(math.ceil(max_y / H_step)) + 2
            for r in range(r_start, r_end + 1):
                for c in range(c_start, c_end + 1):
                    screen_cx = c * W_step
                    screen_cy = r * H_step
                    if abs(r % 2) == 1:
                        screen_cx += R
                    scallop_code = (
                        f"m {screen_cx - R:.3f} {screen_cy:.3f} "
                        f"b {screen_cx - R:.3f} {screen_cy - k:.3f} {screen_cx - k:.3f} {screen_cy - R:.3f} {screen_cx:.3f} {screen_cy - R:.3f} "
                        f"b {screen_cx + k:.3f} {screen_cy - R:.3f} {screen_cx + R:.3f} {screen_cy - k:.3f} {screen_cx + R:.3f} {screen_cy:.3f} "
                        f"b {screen_cx + R - k:.3f} {screen_cy:.3f} {screen_cx:.3f} {screen_cy + R - k:.3f} {screen_cx:.3f} {screen_cy + R:.3f} "
                        f"b {screen_cx:.3f} {screen_cy + R - k:.3f} {screen_cx - R + k:.3f} {screen_cy:.3f} {screen_cx - R:.3f} {screen_cy:.3f}"
                    )
                    masks.append({"code": scallop_code, "cx": screen_cx, "cy": screen_cy, "col": c, "row": r})

        elif mode_key == "web":
            num_rings = max(1, int(float(cols) if cols > 1 else (float(size_x) if size_x and float(size_x) >= 1 else 5)))
            num_rays = max(3, int(float(rows) if rows > 1 else (float(size_y) if size_y and float(size_y) >= 3 else 12)))
            chaos = max(0.0, min(1.0, float(accel_x) if accel_x is not None else 0.2))
            epicenter_x = cx + float(offset_x)
            epicenter_y = cy + float(offset_y)
            corners = [[min_x, min_y], [max_x, min_y], [min_x, max_y], [max_x, max_y]]
            max_dist = max(math.sqrt((pt[0]-epicenter_x)**2 + (pt[1]-epicenter_y)**2) for pt in corners) + 10.0
            step_R = max_dist / float(num_rings)
            step_A = 360.0 / float(num_rays)
            
            def get_web_vertex(ring, ray):
                if ring == 0:
                    return epicenter_x, epicenter_y
                safe_ray = ray % num_rays
                a = safe_ray * step_A
                r_val = ring * step_R
                a_jit = (ClipperEngine.hash_rand(ring, safe_ray, 11) - 0.5) * step_A * chaos
                r_jit = (ClipperEngine.hash_rand(ring, safe_ray, 22) - 0.5) * step_R * chaos
                final_a = math.radians(a + a_jit)
                final_r = r_val + r_jit
                return epicenter_x + final_r * math.cos(final_a), epicenter_y + final_r * math.sin(final_a)
                
            for ring in range(1, num_rings + 1):
                for ray in range(num_rays):
                    x1, y1 = get_web_vertex(ring - 1, ray)
                    x2, y2 = get_web_vertex(ring, ray)
                    x3, y3 = get_web_vertex(ring, ray + 1)
                    x4, y4 = get_web_vertex(ring - 1, ray + 1)
                    if ring == 1:
                        cell_code = f"m {x1:.3f} {y1:.3f} l {x2:.3f} {y2:.3f} l {x3:.3f} {y3:.3f} l {x1:.3f} {y1:.3f}"
                        cent_x, cent_y = (x1+x2+x3)/3.0, (y1+y2+y3)/3.0
                    else:
                        cell_code = f"m {x1:.3f} {y1:.3f} l {x2:.3f} {y2:.3f} l {x3:.3f} {y3:.3f} l {x4:.3f} {y4:.3f} l {x1:.3f} {y1:.3f}"
                        cent_x, cent_y = (x1+x2+x3+x4)/4.0, (y1+y2+y3+y4)/4.0
                    masks.append({"code": cell_code, "cx": cent_x, "cy": cent_y, "col": ray + 1, "row": ring})

        elif mode_key in ["cubes", "rhombille"]:
            R = max(2.0, float(size_x) if (size_x and float(size_x) > 0) else 20.0)
            W = 1.73205081 * R
            H_step = 1.5 * R
            c_start = int(math.floor(min_x / W)) - 1
            c_end = int(math.ceil(max_x / W)) + 1
            r_start = int(math.floor(min_y / H_step)) - 1
            r_end = int(math.ceil(max_y / H_step)) + 1
            for r in range(r_start, r_end + 1):
                screen_cy = r * H_step
                for c in range(c_start, c_end + 1):
                    screen_cx = c * W
                    if abs(r % 2) == 1:
                        screen_cx += W / 2.0
                    p_c = [screen_cx, screen_cy]
                    p_t = [screen_cx, screen_cy - R]
                    p_tr = [screen_cx + W/2.0, screen_cy - R/2.0]
                    p_br = [screen_cx + W/2.0, screen_cy + R/2.0]
                    p_b = [screen_cx, screen_cy + R]
                    p_bl = [screen_cx - W/2.0, screen_cy + R/2.0]
                    p_tl = [screen_cx - W/2.0, screen_cy - R/2.0]
                    r1 = f"m {p_c[0]:.3f} {p_c[1]:.3f} l {p_tl[0]:.3f} {p_tl[1]:.3f} l {p_t[0]:.3f} {p_t[1]:.3f} l {p_tr[0]:.3f} {p_tr[1]:.3f} l {p_c[0]:.3f} {p_c[1]:.3f}"
                    r2 = f"m {p_c[0]:.3f} {p_c[1]:.3f} l {p_tr[0]:.3f} {p_tr[1]:.3f} l {p_br[0]:.3f} {p_br[1]:.3f} l {p_b[0]:.3f} {p_b[1]:.3f} l {p_c[0]:.3f} {p_c[1]:.3f}"
                    r3 = f"m {p_c[0]:.3f} {p_c[1]:.3f} l {p_b[0]:.3f} {p_b[1]:.3f} l {p_bl[0]:.3f} {p_bl[1]:.3f} l {p_tl[0]:.3f} {p_tl[1]:.3f} l {p_c[0]:.3f} {p_c[1]:.3f}"
                    masks.append({"code": r1, "cx": screen_cx, "cy": screen_cy - R/2.0, "col": c, "row": r})
                    masks.append({"code": r2, "cx": screen_cx + W/4.0, "cy": screen_cy + R/4.0, "col": c, "row": r})
                    masks.append({"code": r3, "cx": screen_cx - W/4.0, "cy": screen_cy + R/4.0, "col": c, "row": r})

        elif mode_key == "octagon":
            R = max(2.0, float(size_x) if (size_x and float(size_x) > 0) else 20.0)
            x_cut = R * (2.0 - math.sqrt(2.0))
            d = R - x_cut
            step = R * 2.0
            c_start = int(math.floor(min_x / step)) - 1
            c_end = int(math.ceil(max_x / step)) + 1
            r_start = int(math.floor(min_y / step)) - 1
            r_end = int(math.ceil(max_y / step)) + 1
            for r in range(r_start, r_end + 1):
                for c in range(c_start, c_end + 1):
                    screen_cx = c * step
                    screen_cy = r * step
                    oct_code = (
                        f"m {screen_cx - d:.3f} {screen_cy - R:.3f} "
                        f"l {screen_cx + d:.3f} {screen_cy - R:.3f} "
                        f"l {screen_cx + R:.3f} {screen_cy - d:.3f} "
                        f"l {screen_cx + R:.3f} {screen_cy + d:.3f} "
                        f"l {screen_cx + d:.3f} {screen_cy + R:.3f} "
                        f"l {screen_cx - d:.3f} {screen_cy + R:.3f} "
                        f"l {screen_cx - R:.3f} {screen_cy + d:.3f} "
                        f"l {screen_cx - R:.3f} {screen_cy - d:.3f} "
                        f"l {screen_cx - d:.3f} {screen_cy - R:.3f}"
                    )
                    masks.append({"code": oct_code, "cx": screen_cx, "cy": screen_cy, "col": c, "row": r})
                    sq_cx = screen_cx + R
                    sq_cy = screen_cy + R
                    sq_code = f"m {sq_cx:.3f} {sq_cy - x_cut:.3f} l {sq_cx + x_cut:.3f} {sq_cy:.3f} l {sq_cx:.3f} {sq_cy + x_cut:.3f} l {sq_cx - x_cut:.3f} {sq_cy:.3f} l {sq_cx:.3f} {sq_cy - x_cut:.3f}"
                    masks.append({"code": sq_code, "cx": sq_cx, "cy": sq_cy, "col": c, "row": r})

        elif mode_key in ["kagome"]:
            R = max(2.0, float(size_x) if (size_x and float(size_x) > 0) else 15.0)
            H_step = R * 1.73205081
            H_half = H_step / 2.0
            r_start = int(math.floor(min_y / H_step)) - 1
            r_end = int(math.ceil(max_y / H_step)) + 1
            for r in range(r_start, r_end + 1):
                c_start = int(math.floor((min_x - r * R) / (2.0 * R))) - 1
                c_end = int(math.ceil((max_x - r * R) / (2.0 * R))) + 1
                for c in range(c_start, c_end + 1):
                    screen_cx = c * 2.0 * R + r * R
                    screen_cy = r * H_step
                    hex_code = (
                        f"m {screen_cx + R:.3f} {screen_cy:.3f} "
                        f"l {screen_cx + R/2.0:.3f} {screen_cy + H_half:.3f} "
                        f"l {screen_cx - R/2.0:.3f} {screen_cy + H_half:.3f} "
                        f"l {screen_cx - R:.3f} {screen_cy:.3f} "
                        f"l {screen_cx - R/2.0:.3f} {screen_cy - H_half:.3f} "
                        f"l {screen_cx + R/2.0:.3f} {screen_cy - H_half:.3f} "
                        f"l {screen_cx + R:.3f} {screen_cy:.3f}"
                    )
                    masks.append({"code": hex_code, "cx": screen_cx, "cy": screen_cy, "col": c, "row": r})
                    td_code = f"m {screen_cx + R:.3f} {screen_cy:.3f} l {screen_cx + 1.5*R:.3f} {screen_cy + H_half:.3f} l {screen_cx + 0.5*R:.3f} {screen_cy + H_half:.3f} l {screen_cx + R:.3f} {screen_cy:.3f}"
                    masks.append({"code": td_code, "cx": screen_cx + R, "cy": screen_cy + H_step/3.0, "col": c, "row": r})
                    tu_code = f"m {screen_cx + R:.3f} {screen_cy:.3f} l {screen_cx + 0.5*R:.3f} {screen_cy - H_half:.3f} l {screen_cx + 1.5*R:.3f} {screen_cy - H_half:.3f} l {screen_cx + R:.3f} {screen_cy:.3f}"
                    masks.append({"code": tu_code, "cx": screen_cx + R, "cy": screen_cy - H_step/3.0, "col": c, "row": r})

        elif mode_key == "jigsaw":
            W = max(10.0, float(size_x) * 2.0 if (size_x and float(size_x) >= 5.0) else 20.0)
            c_start = int(math.floor(min_x / W)) - 1
            c_end = int(math.ceil(max_x / W)) + 1
            r_start = int(math.floor(min_y / W)) - 1
            r_end = int(math.ceil(max_y / W)) + 1
            
            def get_jigsaw_edge(etype, c, r, x1, y1, x2, y2):
                rand1 = ClipperEngine.hash_rand(c, r, 1 if etype == "H" else 2)
                rand2 = ClipperEngine.hash_rand(c, r, 3 if etype == "H" else 4)
                direction = 1.0 if rand1 > 0.5 else -1.0
                offset = (rand2 - 0.5) * 0.2
                dx, dy = x2 - x1, y2 - y1
                length = math.sqrt(dx*dx + dy*dy)
                if length == 0: length = 1.0
                nx, ny = -dy / length * direction, dx / length * direction
                ux, uy = dx / length, dy / length
                p_neck_L = 0.38 + offset
                p_neck_R = 0.62 + offset
                def pt(u, n):
                    return [x1 + ux * (u * length) + nx * (n * length), y1 + uy * (u * length) + ny * (n * length)]
                pt_neck_L = pt(p_neck_L, 0.0)
                b1_c1, b1_c2, b1_end = pt(p_neck_L + 0.05, 0.0), pt(p_neck_L + 0.05, 0.1), pt(p_neck_L, 0.15)
                b2_c1, b2_c2, b2_end = pt(p_neck_L - 0.10, 0.3), pt(p_neck_R + 0.10, 0.3), pt(p_neck_R, 0.15)
                b3_c1, b3_c2, b3_end = pt(p_neck_R - 0.05, 0.1), pt(p_neck_R - 0.05, 0.0), pt(p_neck_R, 0.0)
                fwd = (
                    f"l {pt_neck_L[0]:.3f} {pt_neck_L[1]:.3f} "
                    f"b {b1_c1[0]:.3f} {b1_c1[1]:.3f} {b1_c2[0]:.3f} {b1_c2[1]:.3f} {b1_end[0]:.3f} {b1_end[1]:.3f} "
                    f"b {b2_c1[0]:.3f} {b2_c1[1]:.3f} {b2_c2[0]:.3f} {b2_c2[1]:.3f} {b2_end[0]:.3f} {b2_end[1]:.3f} "
                    f"b {b3_c1[0]:.3f} {b3_c1[1]:.3f} {b3_c2[0]:.3f} {b3_c2[1]:.3f} {b3_end[0]:.3f} {b3_end[1]:.3f} "
                    f"l {x2:.3f} {y2:.3f}"
                )
                bwd = (
                    f"l {b3_end[0]:.3f} {b3_end[1]:.3f} "
                    f"b {b3_c2[0]:.3f} {b3_c2[1]:.3f} {b3_c1[0]:.3f} {b3_c1[1]:.3f} {b2_end[0]:.3f} {b2_end[1]:.3f} "
                    f"b {b2_c2[0]:.3f} {b2_c2[1]:.3f} {b2_c1[0]:.3f} {b2_c1[1]:.3f} {b1_end[0]:.3f} {b1_end[1]:.3f} "
                    f"b {b1_c2[0]:.3f} {b1_c2[1]:.3f} {b1_c1[0]:.3f} {b1_c1[1]:.3f} {pt_neck_L[0]:.3f} {pt_neck_L[1]:.3f} "
                    f"l {x1:.3f} {y1:.3f}"
                )
                return {"fwd": fwd, "bwd": bwd}
                
            for c in range(c_start, c_end + 1):
                for r in range(r_start, r_end + 1):
                    tl_x, tl_y = c * W, r * W
                    tr_x, tr_y = (c + 1) * W, r * W
                    br_x, br_y = (c + 1) * W, (r + 1) * W
                    bl_x, bl_y = c * W, (r + 1) * W
                    top_edge = get_jigsaw_edge("H", c, r, tl_x, tl_y, tr_x, tr_y)["fwd"]
                    right_edge = get_jigsaw_edge("V", c + 1, r, tr_x, tr_y, br_x, br_y)["fwd"]
                    bottom_edge = get_jigsaw_edge("H", c, r + 1, bl_x, bl_y, br_x, br_y)["bwd"]
                    left_edge = get_jigsaw_edge("V", c, r, tl_x, tl_y, bl_x, bl_y)["bwd"]
                    cell_code = f"m {tl_x:.3f} {tl_y:.3f} {top_edge} {right_edge} {bottom_edge} {left_edge}"
                    masks.append({"code": cell_code, "cx": (tl_x + br_x)/2.0, "cy": (tl_y + br_y)/2.0, "col": c, "row": r})

        elif mode_key == "truchet":
            W = max(10.0, float(size_x) if (size_x and float(size_x) > 0) else 20.0)
            k = (W / 2.0) * 0.55228475
            c_start = int(math.floor(min_x / W)) - 1
            c_end = int(math.ceil(max_x / W)) + 1
            r_start = int(math.floor(min_y / W)) - 1
            r_end = int(math.ceil(max_y / W)) + 1
            for c in range(c_start, c_end + 1):
                for r in range(r_start, r_end + 1):
                    cx_val = c * W
                    cy_val = r * W
                    config = 1 if ClipperEngine.hash_rand(c, r, 789) > 0.5 else 0
                    if config == 0:
                        m1 = f"m {cx_val:.3f} {cy_val + W/2:.3f} b {cx_val:.3f} {cy_val + W/2 - k:.3f} {cx_val + W/2 - k:.3f} {cy_val:.3f} {cx_val + W/2:.3f} {cy_val:.3f} l {cx_val:.3f} {cy_val:.3f} l {cx_val:.3f} {cy_val + W/2:.3f}"
                        m2 = f"m {cx_val + W/2:.3f} {cy_val + W:.3f} b {cx_val + W/2 + k:.3f} {cy_val + W:.3f} {cx_val + W:.3f} {cy_val + W/2 + k:.3f} {cx_val + W:.3f} {cy_val + W/2:.3f} l {cx_val + W:.3f} {cy_val + W:.3f} l {cx_val + W/2:.3f} {cy_val + W:.3f}"
                        m3 = f"m {cx_val + W/2:.3f} {cy_val:.3f} l {cx_val + W:.3f} {cy_val:.3f} l {cx_val + W:.3f} {cy_val + W/2:.3f} b {cx_val + W:.3f} {cy_val + W/2 + k:.3f} {cx_val + W/2 + k:.3f} {cy_val + W:.3f} {cx_val + W/2:.3f} {cy_val + W:.3f} l {cx_val:.3f} {cy_val + W:.3f} l {cx_val:.3f} {cy_val + W/2:.3f} b {cx_val:.3f} {cy_val + W/2 - k:.3f} {cx_val + W/2 - k:.3f} {cy_val + W:.3f} {cx_val + W/2:.3f} {cy_val:.3f}"
                        masks.append({"code": m1, "cx": cx_val + W/4.0, "cy": cy_val + W/4.0, "col": c, "row": r})
                        masks.append({"code": m2, "cx": cx_val + 3*W/4.0, "cy": cy_val + 3*W/4.0, "col": c, "row": r})
                        masks.append({"code": m3, "cx": cx_val + W/2.0, "cy": cy_val + W/2.0, "col": c, "row": r})
                    else:
                        m1 = f"m {cx_val + W/2:.3f} {cy_val:.3f} l {cx_val + W:.3f} {cy_val:.3f} l {cx_val + W:.3f} {cy_val + W/2:.3f} b {cx_val + W:.3f} {cy_val + W/2 - k:.3f} {cx_val + W/2 + k:.3f} {cy_val:.3f} {cx_val + W/2:.3f} {cy_val:.3f}"
                        m2 = f"m {cx_val:.3f} {cy_val + W/2:.3f} l {cx_val:.3f} {cy_val + W:.3f} l {cx_val + W/2:.3f} {cy_val + W:.3f} b {cx_val + W/2 - k:.3f} {cy_val + W:.3f} {cx_val:.3f} {cy_val + W/2 + k:.3f} {cx_val:.3f} {cy_val + W/2:.3f}"
                        m3 = f"m {cx_val:.3f} {cy_val:.3f} l {cx_val + W/2:.3f} {cy_val:.3f} b {cx_val + W/2 + k:.3f} {cy_val:.3f} {cx_val + W:.3f} {cy_val + W/2 - k:.3f} {cx_val + W:.3f} {cy_val + W/2:.3f} l {cx_val + W:.3f} {cy_val + W:.3f} l {cx_val + W/2:.3f} {cy_val + W:.3f} b {cx_val + W/2 - k:.3f} {cy_val + W:.3f} {cx_val:.3f} {cy_val + W/2 + k:.3f} {cx_val:.3f} {cy_val + W/2:.3f} l {cx_val:.3f} {cy_val:.3f}"
                        masks.append({"code": m1, "cx": cx_val + 3*W/4.0, "cy": cy_val + W/4.0, "col": c, "row": r})
                        masks.append({"code": m2, "cx": cx_val + W/4.0, "cy": cy_val + 3*W/4.0, "col": c, "row": r})
                        masks.append({"code": m3, "cx": cx_val + W/2.0, "cy": cy_val + W/2.0, "col": c, "row": r})

        elif mode_key == "circuit":
            W = max(10.0, float(size_x) if (size_x and float(size_x) > 0) else 20.0)
            T = max(2.0, float(size_y) if (size_y and float(size_y) > 0) else W * 0.25)
            prob_pad = max(0.0, min(1.0, float(accel_x) if (accel_x and float(accel_x) > 0) else 0.2))
            k = T / 2.0
            c_start = int(math.floor(min_x / W)) - 1
            c_end = int(math.ceil(max_x / W)) + 1
            r_start = int(math.floor(min_y / W)) - 1
            r_end = int(math.ceil(max_y / W)) + 1
            for c in range(c_start, c_end + 1):
                for r in range(r_start, r_end + 1):
                    cx_val = c * W
                    cy_val = r * W
                    cell_sq = f"m {cx_val:.3f} {cy_val:.3f} l {cx_val+W:.3f} {cy_val:.3f} l {cx_val+W:.3f} {cy_val+W:.3f} l {cx_val:.3f} {cy_val+W:.3f} l {cx_val:.3f} {cy_val:.3f}"
                    hash_v = ClipperEngine.hash_rand(c, r, 101)
                    is_pad = ClipperEngine.hash_rand(c, r, 202) < prob_pad
                    if hash_v < 0.15:
                        trace_code = ""
                    elif hash_v < 0.30:
                        trace_code = f"m {cx_val:.3f} {cy_val+W/2-k:.3f} l {cx_val+W:.3f} {cy_val+W/2-k:.3f} l {cx_val+W:.3f} {cy_val+W/2+k:.3f} l {cx_val:.3f} {cy_val+W/2+k:.3f} l {cx_val:.3f} {cy_val+W/2-k:.3f}"
                    elif hash_v < 0.45:
                        trace_code = f"m {cx_val+W/2-k:.3f} {cy_val:.3f} l {cx_val+W/2+k:.3f} {cy_val:.3f} l {cx_val+W/2+k:.3f} {cy_val+W:.3f} l {cx_val+W/2-k:.3f} {cy_val+W:.3f} l {cx_val+W/2-k:.3f} {cy_val:.3f}"
                    elif hash_v < 0.60:
                        trace_code = f"m {cx_val+W/2-k:.3f} {cy_val:.3f} l {cx_val+W/2+k:.3f} {cy_val:.3f} l {cx_val+W/2+k:.3f} {cy_val+W/2+k:.3f} l {cx_val:.3f} {cy_val+W/2+k:.3f} l {cx_val:.3f} {cy_val+W/2-k:.3f} l {cx_val+W/2-k:.3f} {cy_val+W/2-k:.3f} l {cx_val+W/2-k:.3f} {cy_val:.3f}"
                    elif hash_v < 0.75:
                        trace_code = f"m {cx_val+W/2-k:.3f} {cy_val:.3f} l {cx_val+W/2+k:.3f} {cy_val:.3f} l {cx_val+W/2+k:.3f} {cy_val+W/2-k:.3f} l {cx_val+W:.3f} {cy_val+W/2-k:.3f} l {cx_val:.3f} {cy_val+W/2+k:.3f} l {cx_val+W/2-k:.3f} {cy_val+W/2+k:.3f} l {cx_val+W/2-k:.3f} {cy_val:.3f}"
                    elif hash_v < 0.90:
                        trace_code = f"m {cx_val:.3f} {cy_val+W/2-k:.3f} l {cx_val+W/2+k:.3f} {cy_val+W/2-k:.3f} l {cx_val+W/2+k:.3f} {cy_val+W:.3f} l {cx_val+W/2-k:.3f} {cy_val+W:.3f} l {cx_val+W/2-k:.3f} {cy_val+W/2+k:.3f} l {cx_val:.3f} {cy_val+W/2+k:.3f} l {cx_val:.3f} {cy_val+W/2-k:.3f}"
                    else:
                        trace_code = f"m {cx_val+W/2-k:.3f} {cy_val+W/2-k:.3f} l {cx_val+W:.3f} {cy_val+W/2-k:.3f} l {cx_val+W:.3f} {cy_val+W/2+k:.3f} l {cx_val+W/2+k:.3f} {cy_val+W/2+k:.3f} l {cx_val+W/2+k:.3f} {cy_val+W:.3f} l {cx_val+W/2-k:.3f} {cy_val+W:.3f} l {cx_val+W/2-k:.3f} {cy_val+W/2-k:.3f}"
                    if is_pad and trace_code:
                        pad_code = ClipperEngine.make_circle(cx_val + W/2.0, cy_val + W/2.0, T * 1.1)
                        uni_res = ClipperEngine.boolean_union(trace_code, pad_code)
                        trace_code = uni_res if uni_res and uni_res.strip() else trace_code
                    final_cell = cell_sq
                    if trace_code:
                        diff_res = ClipperEngine.boolean_difference(cell_sq, trace_code)
                        if diff_res and diff_res.strip():
                            final_cell = diff_res
                    masks.append({"code": final_cell, "cx": cx_val + W/2.0, "cy": cy_val + W/2.0, "col": c, "row": r})

        elif mode_key in ["modular", "pattern"]:
            custom_shape = str(pattern_shape) if (pattern_shape and str(pattern_shape).strip()) else (str(shape_str) if (shape_str and str(shape_str).strip()) else ClipperEngine.make_circle(0, 0, 10))
            S = max(4.0, float(size_x) if (size_x and float(size_x) > 0) else 20.0)
            shp_size = float(size_y) if (size_y and float(size_y) > 0) else S * 0.8
            stagger = True if float(accel_x) > 1.0 else False
            scaled_pat = ClipperEngine.transform_shape(custom_shape, mode="scale", factor=shp_size / 20.0 if shp_size > 0 else 1.0)
            c_start = int(math.floor(min_x / S)) - 1
            c_end = int(math.ceil(max_x / S)) + 1
            r_start = int(math.floor(min_y / S)) - 1
            r_end = int(math.ceil(max_y / S)) + 1
            for r in range(r_start, r_end + 1):
                offset_x_val = (S / 2.0) if (stagger and abs(r % 2) == 1) else 0.0
                for c in range(c_start, c_end + 1):
                    cx_val = c * S + offset_x_val
                    cy_val = r * S
                    placed_shape = ClipperEngine.transform_shape(scaled_pat, mode="offset", offset_x=cx_val + S/2.0, offset_y=cy_val + S/2.0)
                    cell_sq = f"m {cx_val:.3f} {cy_val:.3f} l {cx_val+S:.3f} {cy_val:.3f} l {cx_val+S:.3f} {cy_val+S:.3f} l {cx_val:.3f} {cy_val+S:.3f} l {cx_val:.3f} {cy_val:.3f}"
                    diff_res = ClipperEngine.boolean_difference(cell_sq, placed_shape)
                    final_code = diff_res if (diff_res and diff_res.strip()) else cell_sq
                    masks.append({"code": final_code, "cx": cx_val + S/2.0, "cy": cy_val + S/2.0, "col": c, "row": r})

        else:
            for r in range(1, rows + 1):
                pct_start_y = ((r - 1) / rows) ** float(accel_y)
                pct_end_y = (r / rows) ** float(accel_y)
                l_top = -D_h / 2.0 + (D_h * pct_start_y) - float(overlap) + float(offset_y)
                l_bottom = -D_h / 2.0 + (D_h * pct_end_y) + float(overlap) + float(offset_y)

                for c in range(1, cols + 1):
                    pct_start_x = ((c - 1) / cols) ** float(accel_x)
                    pct_end_x = (c / cols) ** float(accel_x)
                    l_left = -D_w / 2.0 + (D_w * pct_start_x) - float(overlap) + float(offset_x)
                    l_right = -D_w / 2.0 + (D_w * pct_end_x) + float(overlap) + float(offset_x)

                    x1, y1 = rot_point(l_left, l_top)
                    x2, y2 = rot_point(l_right, l_top)
                    x3, y3 = rot_point(l_right, l_bottom)
                    x4, y4 = rot_point(l_left, l_bottom)

                    mask_code = f"m {x1:.3f} {y1:.3f} l {x2:.3f} {y2:.3f} l {x3:.3f} {y3:.3f} l {x4:.3f} {y4:.3f} l {x1:.3f} {y1:.3f}"
                    masks.append({"code": mask_code, "cx": (x1+x3)/2, "cy": (y1+y3)/2, "col": c, "row": r})

        scale = 10000.0
        subj_paths = ClipperEngine.clean_subject_paths(contours, scale=scale)
        if not subj_paths:
            return []

        pieces = []
        is_mesh_engine = mode_key in ClipperEngine.MESH_ENGINES
        for m_item in masks:
            m_code = m_item["code"]
            if float(overlap) != 0.0 and is_mesh_engine:
                off_code = ClipperEngine.offset_shape(m_code, delta=float(overlap))
                if off_code and off_code.strip():
                    m_code = off_code

            m_cnts = ClipperEngine.parse_assdraw(m_code)
            if not m_cnts:
                continue

            clip_paths = ClipperEngine.clean_subject_paths(m_cnts, scale=scale)
            if not clip_paths:
                continue

            try:
                pc = pyclipper.Pyclipper()
                for sp in subj_paths:
                    pc.AddPath(sp, pyclipper.PT_SUBJECT, True)
                for cp in clip_paths:
                    pc.AddPath(cp, pyclipper.PT_CLIP, True)

                solution = pc.Execute(pyclipper.CT_INTERSECTION, pyclipper.PFT_EVENODD, pyclipper.PFT_EVENODD)
                if not solution:
                    continue

                code_parts = []
                all_pts = []
                solution_contours = []
                for path in solution:
                    if len(path) >= 3:
                        pts = [[round(x / scale, 2), round(y / scale, 2)] for x, y in path]
                        path_str = f"m {pts[0][0]} {pts[0][1]} " + " ".join([f"l {p[0]} {p[1]}" for p in pts[1:]])
                        code_parts.append(path_str)
                        all_pts.extend(pts)
                        solution_contours.append(np.array(pts, dtype=np.float64))

                if code_parts and all_pts:
                    min_px = min(p[0] for p in all_pts)
                    max_px = max(p[0] for p in all_pts)
                    min_py = min(p[1] for p in all_pts)
                    max_py = max(p[1] for p in all_pts)
                    pcx = round((min_px + max_px) / 2.0, 2)
                    pcy = round((min_py + max_py) / 2.0, 2)

                    piece_code = PyxisShapeStr(
                        " ".join(code_parts),
                        contours=solution_contours,
                        clipper_paths=solution,
                        bbox=(float(min_px), float(min_py), float(max_px), float(max_py), float(pcx), float(pcy), float(max_px - min_px), float(max_py - min_py)),
                        tags_prefix="",
                        raw_drawing=" ".join(code_parts)
                    )

                    pieces.append({
                        "code": piece_code,
                        "cx": pcx,
                        "cy": pcy,
                        "col": m_item["col"],
                        "row": m_item["row"]
                    })
            except Exception:
                continue

        pieces = ClipperEngine.sort_islands_by_order(pieces, order=str(order))

        if len(_SLICE_GRID_CACHE) >= _MAX_CACHE_SIZE:
            _SLICE_GRID_CACHE.popitem(last=False)
        _SLICE_GRID_CACHE[cache_key] = [p.copy() for p in pieces]

        return pieces

    @staticmethod
    def transform_shape(shape_str: str, mode: str = "scale", factor: float = 1.0, offset_x: float = 0.0, offset_y: float = 0.0) -> str:
        """Apply 2D affine spatial transformations (scaling, rotation, translation) to an ASSDraw shape.

        Evaluates geometric transformations relative to the shape's axis-aligned bounding
        box centroid (c_x, c_y) using vectorised NumPy operations.

        Args:
            shape_str: ASSDraw string defining the input geometry.
            mode: Transformation mode identifier ('scale', 'rotate', 'offset' / 'translate').
            factor: Scaling factor (multiplier, where 1.0 is identity) or rotation angle
                in degrees (clockwise).
            offset_x: Horizontal cartesian displacement in pixels (for offset modes).
            offset_y: Vertical cartesian displacement in pixels (for offset modes).

        Returns:
            A consolidated ASSDraw string with transformed coordinates rounded to 2 decimal places,
            or the original `shape_str` if contours cannot be parsed.

        Notes:
            - Scaling computes: P' = (P - C) * factor + C.
            - Rotation computes: P' = R(theta) * (P - C) + C.
            - Translation computes: P' = P + (offset_x, offset_y).
            - Consumed by `Shape/Transform`, `Shape/Manipulator`, and procedural slicers.
        """
        contours = ClipperEngine.parse_assdraw(shape_str)
        if not contours:
            return shape_str

        min_x, min_y, max_x, max_y, cx, cy, w, h = ClipperEngine.get_bbox(contours)
        mode_clean = str(mode).strip().lower()

        transformed = []
        for cnt in contours:
            pts = cnt.copy()
            if "scale" in mode_clean or "escalar" in mode_clean:
                pts = (pts - [cx, cy]) * float(factor) + [cx, cy]
            elif "rotate" in mode_clean or "rotar" in mode_clean:
                rad = math.radians(float(factor))
                cos_a, sin_a = math.cos(rad), math.sin(rad)
                rel = pts - [cx, cy]
                rx = rel[:, 0] * cos_a - rel[:, 1] * sin_a
                ry = rel[:, 0] * sin_a + rel[:, 1] * cos_a
                pts = np.column_stack((rx, ry)) + [cx, cy]
            elif "offset" in mode_clean or "translate" in mode_clean or "bordes" in mode_clean:
                pts = pts + [float(offset_x), float(offset_y)]

            parts = [f"m {round(pts[0][0], 2)} {round(pts[0][1], 2)}"]
            for p in pts[1:]:
                parts.append(f"l {round(p[0], 2)} {round(p[1], 2)}")
            transformed.append(" ".join(parts))

        return " ".join(transformed)

    @staticmethod
    def translate_shape(shape_str: str, dx: float, dy: float) -> str:
        """Displace all numerical coordinates in an ASSDraw string by a cartesian offset (dx, dy).

        Performs an ultra-fast in-place translation by applying regex coordinate extraction
        and substitution directly on numerical coordinate pairs without requiring full
        polygon parsing or Bézier spline flattening.

        Args:
            shape_str: ASSDraw string to translate.
            dx: Horizontal displacement in pixels.
            dy: Vertical displacement in pixels.

        Returns:
            The translated ASSDraw string with updated coordinates, or the original
            string if `dx == 0` and `dy == 0`.
        """
        if not shape_str or (dx == 0 and dy == 0):
            return shape_str or ""
        
        def _shift_coord(match):
            x = float(match.group(1)) + float(dx)
            y = float(match.group(2)) + float(dy)
            return f"{round(x, 2)} {round(y, 2)}"

        return re.sub(r'(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)', _shift_coord, str(shape_str))

    @staticmethod
    def clean_self_intersections(shape_str: str, fill_rule=None, scale: float = 10000.0) -> str:
        """Planarise and eliminate self-intersections from a vector shape using Clipper union.

        Resolves complex, twisted, or self-overlapping vector contours into a topologically
        sound set of non-self-intersecting simple polygons via `CT_UNION`.

        Args:
            shape_str: ASSDraw string containing potentially self-intersecting contours.
            fill_rule: Winding rule for interior resolution (`pyclipper.PFT_EVENODD` or
                `pyclipper.PFT_NONZERO`). If None, defaults to EvenOdd.
            scale: Integer coordinate scaling multiplier (default: 10000.0).

        Returns:
            A consolidated ASSDraw string consisting of clean, non-intersecting closed
            polygons, or the original `shape_str` upon failure or empty contours.

        Notes:
            - Used by vector import pipelines, font outline normalisers, and `Shape/Filter`
              to rectify malformed or self-crossing bezier discretisations.
        """
        if not shape_str or pyclipper is None:
            return shape_str or ""
        contours = ClipperEngine.parse_assdraw(shape_str)
        if not contours:
            return shape_str
        
        fr = fill_rule
        if fr is None:
            fr = pyclipper.PFT_EVENODD
        elif isinstance(fr, str):
            fr_clean = fr.strip().lower()
            fr = pyclipper.PFT_NONZERO if "nonzero" in fr_clean or "no_zero" in fr_clean or "distinto" in fr_clean else pyclipper.PFT_EVENODD

        subj_paths = ClipperEngine.clean_subject_paths(contours, scale=scale)
        if not subj_paths:
            return shape_str

        pc = pyclipper.Pyclipper()
        for sp in subj_paths:
            pc.AddPath(sp, pyclipper.PT_SUBJECT, True)
        
        try:
            solution = pc.Execute(pyclipper.CT_UNION, fr, fr)
            if not solution:
                return shape_str
            code_parts = []
            for path in solution:
                if len(path) >= 3:
                    pts = [[round(x / scale, 2), round(y / scale, 2)] for x, y in path]
                    path_str = f"m {pts[0][0]} {pts[0][1]} " + " ".join([f"l {p[0]} {p[1]}" for p in pts[1:]]) + f" l {pts[0][0]} {pts[0][1]} "
                    code_parts.append(path_str)
            return "".join(code_parts)
        except Exception:
            return shape_str


    @staticmethod
    def sort_islands_by_order(island_entries, order="79"):
        """Sort segmented polygonal islands or cellular pieces according to a 2D spatial traversal order.

        Reorders pieces based on their grid coordinates (row, col) or bounding box centroids
        (cx, cy) to establish kinetic sequencing, delay stagger, or visual emission choreography.

        Args:
            island_entries: List of dictionaries representing geometric pieces. Each dictionary
                must contain either spatial coordinates ('cx', 'cy') or grid indices ('row', 'col').
            order: Canonical 2D traversal order code. Supported schemes include:
                - Natural/Inverted: 'normal' / '0', 'reverse' / 'invert'.
                - Random: 'rand' / 'random' (shuffles elements pseudo-randomly).
                - Cartesian Numpad (8 directional vectors):
                  '79' (top-left to bottom-right, standard row-major),
                  '97' (top-right to bottom-left, inverted row-major),
                  '13' (bottom-left to top-right, upward row-major),
                  '31' (bottom-right to top-left),
                  '71' (top-left to bottom-left, column-major),
                  '17' (bottom-left to top-left, upward column-major),
                  '93' (top-right to bottom-right, column-major),
                  '39' (bottom-right to top-right).
                - Radial & Circular:
                  '5' (centre outwards, Euclidean distance from centroid),
                  '-5' (exterior/perimeter inwards towards centre),
                  'cw' / 'radial' (clockwise angular progression from 12 o'clock),
                  'ccw' (counter-clockwise angular progression).
                - Vector Trajectory:
                  'path' / 'contour' (preserves original drawing sequence of subpaths/islands),
                  'path_inv' (reversed vector drawing sequence).

        Returns:
            list: The reordered list of island dictionaries.
        """
        if not island_entries or len(island_entries) <= 1:
            return island_entries

        order_str = str(order or "79").strip().lower()
        if "(" in order_str:
            order_str = order_str.split("(")[0].strip()

        if order_str in ("raw", "none", "0", "normal", "path", "contour", "natural"):
            return island_entries

        if order_str in ("invertido", "inv", "reverse", "invert", "-1", "path_inv", "contour_inv"):
            return list(reversed(island_entries))

        if "rand" in order_str or "random" in order_str or "aleator" in order_str:
            copy_entries = list(island_entries)
            import random
            random.shuffle(copy_entries)
            return copy_entries

        has_grid = len(island_entries) > 0 and all('row' in it and 'col' in it for it in island_entries)
        if has_grid:
            if order_str == "79":
                return sorted(island_entries, key=lambda it: (it['row'], it['col']))
            elif order_str == "97":
                return sorted(island_entries, key=lambda it: (it['row'], -it['col']))
            elif order_str == "13":
                return sorted(island_entries, key=lambda it: (-it['row'], it['col']))
            elif order_str == "31":
                return sorted(island_entries, key=lambda it: (-it['row'], -it['col']))
            elif order_str == "71":
                return sorted(island_entries, key=lambda it: (it['col'], it['row']))
            elif order_str == "17":
                return sorted(island_entries, key=lambda it: (it['col'], -it['row']))
            elif order_str == "93":
                return sorted(island_entries, key=lambda it: (-it['col'], it['row']))
            elif order_str == "39":
                return sorted(island_entries, key=lambda it: (-it['col'], -it['row']))

        def _get_cx(it):
            if 'cx' in it:
                return float(it['cx'])
            if 'min_x' in it and 'max_x' in it:
                return float(it['min_x'] + it['max_x']) / 2.0
            return 0.0

        def _get_cy(it):
            if 'cy' in it:
                return float(it['cy'])
            if 'min_y' in it and 'max_y' in it:
                return float(it['min_y'] + it['max_y']) / 2.0
            return 0.0

        def _get_min_x(it):
            if 'min_x' in it:
                return float(it['min_x'])
            if 'cx' in it:
                return float(it['cx'])
            return 0.0

        def _get_min_y(it):
            if 'min_y' in it:
                return float(it['min_y'])
            if 'cy' in it:
                return float(it['cy'])
            return 0.0

        cxs = [_get_cx(it) for it in island_entries]
        cys = [_get_cy(it) for it in island_entries]
        min_xs = [_get_min_x(it) for it in island_entries]
        min_ys = [_get_min_y(it) for it in island_entries]
        global_cx = sum(cxs) / len(cxs) if cxs else 0.0
        global_cy = sum(cys) / len(cys) if cys else 0.0

        if order_str in ("5", "centro", "centro a extremos", "center", "center to edges"):
            dist_sq = [(x - global_cx)**2 + (y - global_cy)**2 for x, y in zip(cxs, cys)]
            indices = sorted(range(len(dist_sq)), key=lambda i: dist_sq[i])
            return [island_entries[i] for i in indices]
        elif order_str in ("-5", "5_inv", "extremos", "extremos al centro", "edges", "edges to center"):
            dist_sq = [(x - global_cx)**2 + (y - global_cy)**2 for x, y in zip(cxs, cys)]
            indices = sorted(range(len(dist_sq)), key=lambda i: -dist_sq[i])
            return [island_entries[i] for i in indices]

        if order_str in ("cw", "horario", "clock", "circle", "12", "radial"):
            import math
            angles = []
            for x, y in zip(cxs, cys):
                dx = x - global_cx
                dy = y - global_cy
                deg = (math.degrees(math.atan2(dy, dx)) + 90.0) % 360.0
                angles.append(deg)
            indices = sorted(range(len(angles)), key=lambda i: angles[i])
            return [island_entries[i] for i in indices]
        elif order_str in ("ccw", "antihorario", "counter"):
            import math
            angles = []
            for x, y in zip(cxs, cys):
                dx = x - global_cx
                dy = y - global_cy
                deg = (360.0 - ((math.degrees(math.atan2(dy, dx)) + 90.0) % 360.0)) % 360.0
                angles.append(deg)
            indices = sorted(range(len(angles)), key=lambda i: angles[i])
            return [island_entries[i] for i in indices]

        avg_w = sum(it.get('w', 10.0) for it in island_entries) / len(island_entries)
        col_threshold = max(5.0, avg_w * 0.5)

        if order_str == "71":
            sorted_by_x = sorted(island_entries, key=lambda it: _get_min_x(it))
            cols = []
            cur_col = []
            cur_x = None
            for it in sorted_by_x:
                x = _get_min_x(it)
                if cur_x is None or abs(x - cur_x) <= col_threshold:
                    cur_col.append(it)
                    cur_x = x
                else:
                    cols.append(cur_col)
                    cur_col = [it]
                    cur_x = x
            if cur_col: cols.append(cur_col)
            res = []
            for col in cols:
                res.extend(sorted(col, key=lambda it: _get_min_y(it)))
            return res

        elif order_str == "17":
            sorted_by_x = sorted(island_entries, key=lambda it: _get_min_x(it))
            cols = []
            cur_col = []
            cur_x = None
            for it in sorted_by_x:
                x = _get_min_x(it)
                if cur_x is None or abs(x - cur_x) <= col_threshold:
                    cur_col.append(it)
                    cur_x = x
                else:
                    cols.append(cur_col)
                    cur_col = [it]
                    cur_x = x
            if cur_col: cols.append(cur_col)
            res = []
            for col in cols:
                res.extend(sorted(col, key=lambda it: -_get_min_y(it)))
            return res

        elif order_str == "93":
            sorted_by_x = sorted(island_entries, key=lambda it: -_get_min_x(it))
            cols = []
            cur_col = []
            cur_x = None
            for it in sorted_by_x:
                x = _get_min_x(it)
                if cur_x is None or abs(x - cur_x) <= col_threshold:
                    cur_col.append(it)
                    cur_x = x
                else:
                    cols.append(cur_col)
                    cur_col = [it]
                    cur_x = x
            if cur_col: cols.append(cur_col)
            res = []
            for col in cols:
                res.extend(sorted(col, key=lambda it: _get_min_y(it)))
            return res

        elif order_str == "39":
            sorted_by_x = sorted(island_entries, key=lambda it: -_get_min_x(it))
            cols = []
            cur_col = []
            cur_x = None
            for it in sorted_by_x:
                x = _get_min_x(it)
                if cur_x is None or abs(x - cur_x) <= col_threshold:
                    cur_col.append(it)
                    cur_x = x
                else:
                    cols.append(cur_col)
                    cur_col = [it]
                    cur_x = x
            if cur_col: cols.append(cur_col)
            res = []
            for col in cols:
                res.extend(sorted(col, key=lambda it: -_get_min_y(it)))
            return res

        avg_h = sum(it.get('h', 10.0) for it in island_entries) / len(island_entries)
        line_threshold = max(5.0, avg_h * 0.5)

        if order_str == "13":
            sorted_by_y = sorted(island_entries, key=lambda it: -_get_min_y(it))
            lines = []
            cur_line = []
            cur_y = None
            for it in sorted_by_y:
                y = _get_min_y(it)
                if cur_y is None or abs(y - cur_y) <= line_threshold:
                    cur_line.append(it)
                    cur_y = y
                else:
                    lines.append(cur_line)
                    cur_line = [it]
                    cur_y = y
            if cur_line: lines.append(cur_line)
            res = []
            for line in lines:
                res.extend(sorted(line, key=lambda it: _get_min_x(it)))
            return res

        elif order_str == "31":
            sorted_by_y = sorted(island_entries, key=lambda it: -_get_min_y(it))
            lines = []
            cur_line = []
            cur_y = None
            for it in sorted_by_y:
                y = _get_min_y(it)
                if cur_y is None or abs(y - cur_y) <= line_threshold:
                    cur_line.append(it)
                    cur_y = y
                else:
                    lines.append(cur_line)
                    cur_line = [it]
                    cur_y = y
            if cur_line: lines.append(cur_line)
            res = []
            for line in lines:
                res.extend(sorted(line, key=lambda it: -_get_min_x(it)))
            return res

        elif order_str == "97":
            sorted_by_y = sorted(island_entries, key=lambda it: _get_min_y(it))
            lines = []
            cur_line = []
            cur_y = None
            for it in sorted_by_y:
                y = _get_min_y(it)
                if cur_y is None or abs(y - cur_y) <= line_threshold:
                    cur_line.append(it)
                    cur_y = y
                else:
                    lines.append(cur_line)
                    cur_line = [it]
                    cur_y = y
            if cur_line: lines.append(cur_line)
            res = []
            for line in lines:
                res.extend(sorted(line, key=lambda it: -_get_min_x(it)))
            return res

        else:
            sorted_by_y = sorted(island_entries, key=lambda it: _get_min_y(it))
            lines = []
            cur_line = []
            cur_y = None
            for it in sorted_by_y:
                y = _get_min_y(it)
                if cur_y is None or abs(y - cur_y) <= line_threshold:
                    cur_line.append(it)
                    cur_y = y
                else:
                    lines.append(cur_line)
                    cur_line = [it]
                    cur_y = y
            if cur_line: lines.append(cur_line)
            res = []
            for line in lines:
                res.extend(sorted(line, key=lambda it: _get_min_x(it)))
            return res

    @staticmethod
    def decompose_shape_islands(shape_str, fill_rule=None, bbox_mode: str = "marco", scale: float = 100.0, clean_self_intersect: bool = True, order: str = "79") -> list:
        """Descompone una forma vectorial ASS compleja en sus 'islas' o figuras independientes reales (PolyTree)."""
        if not shape_str:
            return []

        if isinstance(shape_str, (list, tuple)):
            res = []
            for item in shape_str:
                res.extend(ClipperEngine.decompose_shape_islands(item, fill_rule=fill_rule, bbox_mode=bbox_mode, scale=scale, clean_self_intersect=clean_self_intersect, order=order))
            return res

        if isinstance(shape_str, str) and shape_str.strip().startswith("[") and shape_str.strip().endswith("]"):
            try:
                import json
                parsed = json.loads(shape_str)
                if isinstance(parsed, list):
                    return ClipperEngine.decompose_shape_islands(parsed, fill_rule=fill_rule, bbox_mode=bbox_mode, scale=scale, clean_self_intersect=clean_self_intersect, order=order)
            except Exception:
                pass

        raw_str = str(shape_str).strip()
        contours = ClipperEngine.parse_assdraw(raw_str)
        if not contours:
            return [raw_str] if raw_str else []

        if pyclipper is None:
            return ClipperEngine.decompose_shape_subpaths(raw_str, bbox_mode=bbox_mode, order=order)

        fr = fill_rule
        if fr is None:
            fr = pyclipper.PFT_EVENODD
        elif isinstance(fr, str):
            fr_clean = fr.strip().lower()
            fr = pyclipper.PFT_NONZERO if "nonzero" in fr_clean or "no_zero" in fr_clean or "distinto" in fr_clean else pyclipper.PFT_EVENODD

        subj_paths = ClipperEngine.clean_subject_paths(contours, scale=scale)
        if not subj_paths:
            return ClipperEngine.decompose_shape_subpaths(raw_str, bbox_mode=bbox_mode, order=order)

        try:
            pc = pyclipper.Pyclipper()
            for sp in subj_paths:
                pc.AddPath(sp, pyclipper.PT_SUBJECT, True)

            poly_tree = pc.Execute2(pyclipper.CT_UNION, fr, fr)
            island_entries = []

            def traverse_node(node):
                for child in node.Childs:
                    if not child.IsHole:
                        outer_path = [[round(x / scale, 2), round(y / scale, 2)] for x, y in child.Contour]
                        if len(outer_path) < 3:
                            continue
                        outer_str = f"m {outer_path[0][0]} {outer_path[0][1]} " + " ".join([f"l {p[0]} {p[1]}" for p in outer_path[1:]]) + f" l {outer_path[0][0]} {outer_path[0][1]} "

                        holes_strs = []
                        for hole in child.Childs:
                            if hole.IsHole and len(hole.Contour) >= 3:
                                hole_path = [[round(x / scale, 2), round(y / scale, 2)] for x, y in hole.Contour]
                                h_str = f"m {hole_path[0][0]} {hole_path[0][1]} " + " ".join([f"l {p[0]} {p[1]}" for p in hole_path[1:]]) + f" l {hole_path[0][0]} {hole_path[0][1]} "
                                holes_strs.append(h_str)
                                traverse_node(hole)

                        raw_island_figure = outer_str + "".join(holes_strs)
                        f_cnt = ClipperEngine.parse_assdraw(raw_island_figure)
                        if f_cnt:
                            f_min_x, f_min_y, f_max_x, f_max_y, f_cx, f_cy, f_w, f_h = ClipperEngine.get_bbox(f_cnt)
                        else:
                            f_min_x = f_min_y = f_max_x = f_max_y = f_cx = f_cy = f_w = f_h = 0.0
                        island_entries.append({
                            'figure': raw_island_figure,
                            'min_x': f_min_x, 'min_y': f_min_y,
                            'max_x': f_max_x, 'max_y': f_max_y,
                            'cx': f_cx, 'cy': f_cy,
                            'w': f_w, 'h': f_h
                        })

            traverse_node(poly_tree)

            island_entries = ClipperEngine.sort_islands_by_order(island_entries, order=order)

            real_figures = []
            bbox_clean = str(bbox_mode).lower()
            for it in island_entries:
                full_fig = it['figure']
                if "origin" in bbox_clean or "origen" in bbox_clean:
                    full_fig = ClipperEngine.translate_shape(full_fig, -it['min_x'], -it['min_y'])
                elif "center" in bbox_clean or "centro" in bbox_clean:
                    full_fig = ClipperEngine.translate_shape(full_fig, -it['cx'], -it['cy'])
                real_figures.append(full_fig)

            return real_figures if real_figures else [raw_str]
        except Exception:
            return ClipperEngine.decompose_shape_subpaths(raw_str, bbox_mode=bbox_mode, order=order)

    @staticmethod
    def decompose_shape_subpaths(shape_str, bbox_mode: str = "marco", order: str = "79") -> list:
        """Descompone un shape ASS en sub-rutas individuales por cada comando 'm' (modo naive compatible)."""
        if not shape_str:
            return []

        if isinstance(shape_str, (list, tuple)):
            res = []
            for item in shape_str:
                res.extend(ClipperEngine.decompose_shape_subpaths(item, bbox_mode=bbox_mode, order=order))
            return res

        if isinstance(shape_str, str) and shape_str.strip().startswith("[") and shape_str.strip().endswith("]"):
            try:
                import json
                parsed = json.loads(shape_str)
                if isinstance(parsed, list):
                    return ClipperEngine.decompose_shape_subpaths(parsed, bbox_mode=bbox_mode, order=order)
            except Exception:
                pass
        
        raw_str = str(shape_str).strip()
        contours = ClipperEngine.parse_assdraw(raw_str)
        if not contours:
            return [raw_str]

        min_x, min_y, max_x, max_y, cx, cy, w, h = ClipperEngine.get_bbox(contours)

        parts = re.split(r'(?=(?:^|\s)m\s+-?\d)', raw_str)
        tokens = [p.strip() for p in parts if p.strip()]
        if not tokens:
            tokens = [raw_str]

        sub_entries = []
        for t in tokens:
            sub = t.strip()
            if not sub:
                continue
            f_cnt = ClipperEngine.parse_assdraw(sub)
            if f_cnt:
                f_min_x, f_min_y, f_max_x, f_max_y, f_cx, f_cy, f_w, f_h = ClipperEngine.get_bbox(f_cnt)
            else:
                f_min_x = f_min_y = f_max_x = f_max_y = f_cx = f_cy = f_w = f_h = 0.0
            sub_entries.append({
                'figure': sub,
                'min_x': f_min_x, 'min_y': f_min_y,
                'max_x': f_max_x, 'max_y': f_max_y,
                'cx': f_cx, 'cy': f_cy,
                'w': f_w, 'h': f_h
            })

        sub_entries = ClipperEngine.sort_islands_by_order(sub_entries, order=order)

        subpaths = []
        bbox_clean = str(bbox_mode).lower()
        for it in sub_entries:
            sub = it['figure']
            if "origin" in bbox_clean or "origen" in bbox_clean:
                sub = ClipperEngine.translate_shape(sub, -it['min_x'], -it['min_y'])
            elif "center" in bbox_clean or "centro" in bbox_clean:
                sub = ClipperEngine.translate_shape(sub, -it['cx'], -it['cy'])
            subpaths.append(sub)

        return subpaths if subpaths else [raw_str]

    @staticmethod
    def group_subpaths_by_holes(shape_str, bbox_mode: str = "marco", order: str = "79") -> list:
        """Groups ASSdraw subpaths by associating internal hole contours with enclosing parent contours.

        Identifies compound shapes with holes (e.g. counter-clockwise inner cutouts inside
        clockwise outer perimeters) and preserves them as a single multi-contour drawing
        ('m ... m ...'), while keeping disjoint subpaths as separate individual pieces.

        Args:
            shape_str (str | list): Input ASS vector drawing or list of drawings.
            bbox_mode (str): Bounding box alignment mode ('marco', 'origin', 'center').
            order (str): 2D spatial sorting order (Numpad, Radials, or stochastic).

        Returns:
            list[str]: Evaluated list of true shape pieces and compound figures with holes.
        """
        if not shape_str:
            return []

        if isinstance(shape_str, (list, tuple)):
            res = []
            for item in shape_str:
                res.extend(ClipperEngine.group_subpaths_by_holes(item, bbox_mode=bbox_mode, order=order))
            return res

        if isinstance(shape_str, str) and shape_str.strip().startswith("[") and shape_str.strip().endswith("]"):
            try:
                import json
                parsed = json.loads(shape_str)
                if isinstance(parsed, list):
                    return ClipperEngine.group_subpaths_by_holes(parsed, bbox_mode=bbox_mode, order=order)
            except Exception:
                pass

        raw_str = str(shape_str).strip()
        if not raw_str:
            return []

        parts = re.split(r'(?=(?:^|\s)m\s+-?\d)', raw_str)
        tokens = [p.strip() for p in parts if p.strip()]
        if len(tokens) <= 1:
            return [raw_str]

        parsed = []
        for t in tokens:
            cnt = ClipperEngine.parse_assdraw(t)
            if not cnt or len(cnt[0]) < 3:
                continue
            c = cnt[0]
            area = 0.0
            n = len(c)
            for i in range(n):
                j = (i + 1) % n
                area += c[i][0] * c[j][1] - c[j][0] * c[i][1]
            area /= 2.0
            bbox = ClipperEngine.get_bbox([c])
            parsed.append({
                'raw': t,
                'cnt': c,
                'area': area,
                'abs_area': abs(area),
                'bbox': bbox
            })

        if len(parsed) <= 1:
            return [raw_str]

        parent_map = {}
        for i, child in enumerate(parsed):
            c_min_x, c_min_y, c_max_x, c_max_y = child['bbox'][:4]
            best_parent = None
            best_parent_area = float('inf')
            for j, parent in enumerate(parsed):
                if i == j:
                    continue
                p_min_x, p_min_y, p_max_x, p_max_y = parent['bbox'][:4]
                if c_min_x >= p_min_x - 1e-2 and c_max_x <= p_max_x + 1e-2 and c_min_y >= p_min_y - 1e-2 and c_max_y <= p_max_y + 1e-2:
                    if (child['area'] > 0 and parent['area'] < 0) or (child['area'] < 0 and parent['area'] > 0):
                        if parent['abs_area'] < best_parent_area:
                            test_pt = child['cnt'][0]
                            if pyclipper is not None:
                                scaled_parent = [[int(x * 100), int(y * 100)] for x, y in parent['cnt']]
                                scaled_pt = [int(test_pt[0] * 100), int(test_pt[1] * 100)]
                                pip = pyclipper.PointInPolygon(scaled_pt, scaled_parent)
                                if pip != 0:
                                    best_parent = j
                                    best_parent_area = parent['abs_area']
                            else:
                                best_parent = j
                                best_parent_area = parent['abs_area']
            if best_parent is not None:
                parent_map[i] = best_parent

        sub_entries = []
        children_set = set(parent_map.keys())
        for idx, item in enumerate(parsed):
            if idx in children_set:
                continue
            holes = [parsed[c_idx]['raw'] for c_idx, p_idx in parent_map.items() if p_idx == idx]
            combined = item['raw'] + (' ' + ' '.join(holes) if holes else '')
            f_cnt = ClipperEngine.parse_assdraw(combined)
            if f_cnt:
                f_min_x, f_min_y, f_max_x, f_max_y, f_cx, f_cy, f_w, f_h = ClipperEngine.get_bbox(f_cnt)
            else:
                f_min_x = f_min_y = f_max_x = f_max_y = f_cx = f_cy = f_w = f_h = 0.0
            sub_entries.append({
                'figure': combined,
                'min_x': f_min_x, 'min_y': f_min_y,
                'max_x': f_max_x, 'max_y': f_max_y,
                'cx': f_cx, 'cy': f_cy,
                'w': f_w, 'h': f_h
            })

        sub_entries = ClipperEngine.sort_islands_by_order(sub_entries, order=order)

        subpaths = []
        bbox_clean = str(bbox_mode).lower()
        for it in sub_entries:
            sub = it['figure']
            if "origin" in bbox_clean or "origen" in bbox_clean:
                sub = ClipperEngine.translate_shape(sub, -it['min_x'], -it['min_y'])
            elif "center" in bbox_clean or "centro" in bbox_clean:
                sub = ClipperEngine.translate_shape(sub, -it['cx'], -it['cy'])
            subpaths.append(sub)

        return subpaths if subpaths else [raw_str]

    @staticmethod
    def merge_multiple_shapes(shapes_list: list, fill_rule=None, scale: float = 10000.0) -> str:
        """
        Merges multiple vector shapes into a single clean closed geometry using Clipper CT_UNION.
        Removes redundant internal edges and preserves cutout orientation.
        """
        if not shapes_list:
            return ""
        
        valid_shapes = []
        for s in shapes_list:
            if isinstance(s, (list, tuple)):
                valid_shapes.extend([str(item).strip() for item in s if item and str(item).strip()])
            elif isinstance(s, str) and s.strip().startswith("[") and s.strip().endswith("]"):
                try:
                    import json
                    parsed = json.loads(s)
                    if isinstance(parsed, list):
                        valid_shapes.extend([str(item).strip() for item in parsed if item and str(item).strip()])
                    else:
                        valid_shapes.append(s.strip())
                except Exception:
                    valid_shapes.append(s.strip())
            elif s and str(s).strip():
                valid_shapes.append(str(s).strip())

        if not valid_shapes:
            return ""
        if len(valid_shapes) == 1:
            return ClipperEngine.clean_self_intersections(valid_shapes[0], fill_rule=fill_rule, scale=scale)

        if pyclipper is None:
            return " ".join(valid_shapes)

        fr = fill_rule
        if fr is None:
            fr = pyclipper.PFT_NONZERO
        elif isinstance(fr, str):
            fr_clean = fr.strip().lower()
            fr = pyclipper.PFT_EVENODD if "evenodd" in fr_clean or "par" in fr_clean else pyclipper.PFT_NONZERO

        try:
            pc = pyclipper.Pyclipper()
            has_paths = False
            for shp in valid_shapes:
                contours = ClipperEngine.parse_assdraw(shp)
                for sp in ClipperEngine.clean_subject_paths(contours, scale=scale):
                    pc.AddPath(sp, pyclipper.PT_SUBJECT, True)
                    has_paths = True

            if not has_paths:
                return ""

            solution = pc.Execute(pyclipper.CT_UNION, fr, fr)
            if not solution:
                return ""

            code_parts = []
            for path in solution:
                if len(path) >= 3:
                    pts = [[round(x / scale, 2), round(y / scale, 2)] for x, y in path]
                    path_str = f"m {pts[0][0]} {pts[0][1]} " + " ".join([f"l {p[0]} {p[1]}" for p in pts[1:]]) + f" l {pts[0][0]} {pts[0][1]} "
                    code_parts.append(path_str)

            return "".join(code_parts)
        except Exception:
            return " ".join(valid_shapes)

    @staticmethod
    def _split_tag_keyframes(tags_input):
        if tags_input is None:
            return []
        if isinstance(tags_input, (list, tuple)):
            res = []
            for item in tags_input:
                if isinstance(item, (list, tuple)):
                    res.extend(ClipperEngine._split_tag_keyframes(item))
                elif isinstance(item, str):
                    res.extend(ClipperEngine._split_tag_keyframes(item))
                elif item is not None:
                    res.append(str(item).strip())
            return [r for r in res if r]
        
        s = str(tags_input).strip()
        if not s:
            return []
        if s.startswith("[") and s.endswith("]"):
            try:
                import json
                parsed = json.loads(s)
                if isinstance(parsed, list):
                    return ClipperEngine._split_tag_keyframes(parsed)
            except Exception:
                pass
            try:
                import ast
                parsed = ast.literal_eval(s)
                if isinstance(parsed, list):
                    return ClipperEngine._split_tag_keyframes(parsed)
            except Exception:
                pass
            inner = s[1:-1].strip()
            return ClipperEngine._split_tag_keyframes(inner)
            
        tokens = []
        curr = []
        paren_depth = 0
        brace_depth = 0
        for ch in s:
            if ch == '(':
                paren_depth += 1
                curr.append(ch)
            elif ch == ')':
                paren_depth = max(0, paren_depth - 1)
                curr.append(ch)
            elif ch == '{':
                brace_depth += 1
                curr.append(ch)
            elif ch == '}':
                brace_depth = max(0, brace_depth - 1)
                curr.append(ch)
            elif ch in (',', ';', '\n') and paren_depth == 0 and brace_depth == 0:
                token = "".join(curr).strip()
                if token:
                    tokens.append(token)
                curr = []
            else:
                curr.append(ch)
        if curr:
            token = "".join(curr).strip()
            if token:
                tokens.append(token)
        return tokens

    @staticmethod
    def _parse_tag_keyframe(kf_str):
        from domain.utils import parse_color_to_rgb, rgb_to_ass_color
        s = str(kf_str).strip().strip('{}').strip().strip('\'"').strip()
        s = re.sub(r'\\{2,}', r'\\', s)
        if not s:
            return {}
        
        if not s.startswith('\\'):
            clean_hex = s.lstrip('#').replace('&H', '').replace('&h', '').replace('&', '').strip()
            is_valid_color = (
                s.startswith('#') or 
                s.startswith('&H') or 
                s.startswith('&h') or 
                (len(clean_hex) in (6, 8) and all(c in '0123456789abcdefABCDEF' for c in clean_hex)) or
                s.lower() in ('white', 'black', 'red', 'green', 'blue', 'yellow', 'cyan', 'magenta', 'gray', 'grey')
            )
            if is_valid_color:
                try:
                    r, g, b = parse_color_to_rgb(s)
                    return {'1c': {'type': 'color', 'prefix': '\\1c', 'val': (r, g, b), 'raw': f'\\1c{rgb_to_ass_color(r, g, b)}'}}
                except Exception:
                    pass

        tag_pattern = r'(\\(?:pos|org|move|clip|iclip|fad|fade|t)\([^)]*\)|\\(?:[1-4]?c|[1-4]?a|alpha|an|a|fscx|fscy|frz|frx|fry|fr|fax|fay|xbord|ybord|bord|xshad|yshad|shad|blur|be|fsp|fs|fn|p|q|r|b|i|u|s|[kK]f?|ko?)(?:&H[0-9a-fA-F]+&|[^\\]*))'
        numeric_tag_re = re.compile(r'^(\\(?:fscx|fscy|frz|frx|fry|fr|fax|fay|xbord|ybord|bord|xshad|yshad|shad|blur|be|fsp|fs))(-?[\d.]+)$')
        global_tag_prefixes = ('\\pos', '\\move', '\\org', '\\an', '\\a', '\\fad', '\\fade', '\\clip', '\\iclip')

        matches = re.findall(tag_pattern, s)
        parsed_tags = {}
        disc_idx = 0
        for m in matches:
            m = m.strip()
            if not m:
                continue
            
            if m.startswith('\\1c') or m.startswith('\\c') or m.startswith('\\2c') or m.startswith('\\3c') or m.startswith('\\4c'):
                if m.startswith('\\2c'):
                    k = '2c'; pref = '\\2c'; col_str = m[3:]
                elif m.startswith('\\3c'):
                    k = '3c'; pref = '\\3c'; col_str = m[3:]
                elif m.startswith('\\4c'):
                    k = '4c'; pref = '\\4c'; col_str = m[3:]
                elif m.startswith('\\1c'):
                    k = '1c'; pref = '\\1c'; col_str = m[3:]
                else:
                    k = '1c'; pref = '\\1c'; col_str = m[2:]
                try:
                    rgb = parse_color_to_rgb(col_str)
                    parsed_tags[k] = {'type': 'color', 'prefix': pref, 'val': rgb, 'raw': m}
                    continue
                except Exception:
                    pass
                
            if m.startswith('\\1a') or m.startswith('\\2a') or m.startswith('\\3a') or m.startswith('\\4a') or m.startswith('\\alpha'):
                if m.startswith('\\alpha'):
                    k = 'alpha'; pref = '\\alpha'; a_str = m[6:]
                else:
                    k = m[1:3]; pref = '\\' + k; a_str = m[3:]
                a_clean = a_str.strip().strip('&').lstrip('Hh')
                try:
                    a_val = int(a_clean, 16) if a_clean else 0
                    parsed_tags[k] = {'type': 'alpha', 'prefix': pref, 'val': max(0, min(255, a_val)), 'raw': m}
                    continue
                except Exception:
                    pass
                
            is_global = False
            for g_pref in global_tag_prefixes:
                if m.startswith(g_pref):
                    k = g_pref.lstrip('\\')
                    parsed_tags[k] = {'type': 'global', 'prefix': g_pref, 'val': m, 'raw': m}
                    is_global = True
                    break
            if is_global:
                continue
                
            m_num = numeric_tag_re.match(m)
            if m_num:
                pref = m_num.group(1)
                k = pref.lstrip('\\')
                if k == 'fr':
                    k = 'frz'; pref = '\\frz'
                try:
                    num_val = float(m_num.group(2))
                    parsed_tags[k] = {'type': 'numeric', 'prefix': pref, 'val': num_val, 'raw': m}
                    continue
                except Exception:
                    pass
                
            k = f'disc_{disc_idx}'
            disc_idx += 1
            parsed_tags[k] = {'type': 'discrete', 'prefix': m, 'val': m, 'raw': m}
            
        return parsed_tags

    @staticmethod
    def _interpolate_tag_keyframes(keyframes, t_norm, is_first_piece=False):
        from domain.utils import rgb_to_ass_color
        t_clamped = max(0.0, min(1.0, float(t_norm)))
        if not keyframes:
            return ""
            
        def _format_num(v):
            if float(v).is_integer():
                return str(int(v))
            return f"{v:.2f}".rstrip('0').rstrip('.')

        def _format_single_tag(t):
            tag_type = t['type']
            pref = t['prefix']
            if tag_type == 'color':
                r, g, b = t['val']
                return f"{pref}{rgb_to_ass_color(r, g, b)}"
            elif tag_type == 'alpha':
                a_v = t['val']
                return f"{pref}&H{a_v:02X}&"
            elif tag_type == 'numeric':
                return f"{pref}{_format_num(t['val'])}"
            return str(t.get('raw', t.get('val', '')))

        def _sort_and_join_tags(tag_dict):
            sorted_keys = sorted(tag_dict.keys(), key=lambda k: (
                0 if k == 'an' else
                1 if k in ('pos', 'move') else
                2 if k == 'org' else
                3 if k in ('1c', '2c', '3c', '4c', 'alpha', '1a', '2a', '3a', '4a') else
                9 if k == 'p' else 5
            ))
            return ''.join(tag_dict[k] for k in sorted_keys)

        tag_defaults = {
            'frz': 0.0, 'frx': 0.0, 'fry': 0.0,
            'fscx': 100.0, 'fscy': 100.0,
            'fax': 0.0, 'fay': 0.0,
            'blur': 0.0, 'be': 0.0,
            'bord': 0.0, 'xbord': 0.0, 'ybord': 0.0,
            'shad': 0.0, 'xshad': 0.0, 'yshad': 0.0,
            'fsp': 0.0,
            '1a': 0, '2a': 0, '3a': 0, '4a': 0, 'alpha': 0
        }

        if len(keyframes) == 1:
            kf = keyframes[0]
            res = {}
            for k, v in kf.items():
                if v['type'] == 'global' and not is_first_piece:
                    continue
                res[k] = _format_single_tag(v)
            return _sort_and_join_tags(res)
            
        n_segments = len(keyframes) - 1
        pos = t_clamped * n_segments
        idx = int(pos)
        if idx >= n_segments:
            idx = n_segments - 1
            local_t = 1.0
        else:
            local_t = pos - idx
            
        kf1 = keyframes[idx]
        kf2 = keyframes[idx + 1]
        
        all_keys = list(dict.fromkeys(list(kf1.keys()) + list(kf2.keys())))
        merged_tags = {}

        for k in all_keys:
            t1 = kf1.get(k)
            t2 = kf2.get(k)
            
            tag_type = (t1 or t2)['type']
            if tag_type == 'global':
                if is_first_piece:
                    chosen = t1 if t1 else t2
                    merged_tags[k] = _format_single_tag(chosen)
                continue
            
            if t1 and t2:
                pref = t1['prefix']
                if tag_type == 'color':
                    r1, g1, b1 = t1['val']
                    r2, g2, b2 = t2['val']
                    r = int(round(r1 + (r2 - r1) * local_t))
                    g = int(round(g1 + (g2 - g1) * local_t))
                    b = int(round(b1 + (b2 - b1) * local_t))
                    merged_tags[k] = f"{pref}{rgb_to_ass_color(r, g, b)}"
                elif tag_type == 'alpha':
                    a1, a2 = t1['val'], t2['val']
                    a = max(0, min(255, int(round(a1 + (a2 - a1) * local_t))))
                    merged_tags[k] = f"{pref}&H{a:02X}&"
                elif tag_type == 'numeric':
                    v1, v2 = t1['val'], t2['val']
                    v = v1 + (v2 - v1) * local_t
                    merged_tags[k] = f"{pref}{_format_num(v)}"
                else:
                    chosen = t1 if local_t < 0.5 else t2
                    merged_tags[k] = _format_single_tag(chosen)
            elif t1:
                pref = t1['prefix']
                if tag_type == 'numeric' and k in tag_defaults:
                    v1 = t1['val']
                    v2 = tag_defaults[k]
                    v = v1 + (v2 - v1) * local_t
                    merged_tags[k] = f"{pref}{_format_num(v)}"
                elif tag_type == 'alpha':
                    a1 = t1['val']
                    a2 = tag_defaults.get(k, 0)
                    a = max(0, min(255, int(round(a1 + (a2 - a1) * local_t))))
                    merged_tags[k] = f"{pref}&H{a:02X}&"
                else:
                    merged_tags[k] = _format_single_tag(t1)
            elif t2:
                pref = t2['prefix']
                if tag_type == 'numeric' and k in tag_defaults:
                    v1 = tag_defaults[k]
                    v2 = t2['val']
                    v = v1 + (v2 - v1) * local_t
                    merged_tags[k] = f"{pref}{_format_num(v)}"
                elif tag_type == 'alpha':
                    a1 = tag_defaults.get(k, 0)
                    a2 = t2['val']
                    a = max(0, min(255, int(round(a1 + (a2 - a1) * local_t))))
                    merged_tags[k] = f"{pref}&H{a:02X}&"
                else:
                    merged_tags[k] = _format_single_tag(t2)
                    
        return _sort_and_join_tags(merged_tags)
    @staticmethod
    def fusion_shapes_tags(shapes_list, tags="", bbox_mode="marco", tag_mode="ipol", accel: float = 1.0):
        """Merges multiple shapes into a single ASS drawing block by assigning or interpolating tags.
        - In 'ipol' mode: Interpolates keyframes proportionally between generated pieces (0.0 -> 1.0),
          modulated by the non-linear acceleration exponent `accel` (base_progress ** accel).
        - In 'line' mode: Strictly assigns keyframes 1:1 in the order received (skips surplus and omits tagging if missing keyframes).
        - If tags is empty: Returns union of shapes without extra tag blocks.
        """
        if not shapes_list:
            return ""
        
        flat_shapes = []
        for s in shapes_list:
            if isinstance(s, (list, tuple)):
                flat_shapes.extend([str(item).strip() for item in s if item and str(item).strip()])
            elif isinstance(s, str) and s.strip().startswith("[") and s.strip().endswith("]"):
                try:
                    import json
                    parsed = json.loads(s)
                    if isinstance(parsed, list):
                        flat_shapes.extend([str(item).strip() for item in parsed if item and str(item).strip()])
                    else:
                        flat_shapes.append(s.strip())
                except Exception:
                    flat_shapes.append(s.strip())
            elif s and str(s).strip():
                flat_shapes.append(str(s).strip())

        if not flat_shapes:
            return ""

        tags_str = str(tags or "").strip()
        if not tags_str:
            return "".join(flat_shapes)

        raw_tag_tokens = ClipperEngine._split_tag_keyframes(tags_str)
        if not raw_tag_tokens:
            return "".join(flat_shapes)

        n_shapes = len(flat_shapes)

        bboxes = []
        for s in flat_shapes:
            cnt = ClipperEngine.parse_assdraw(s)
            if cnt:
                bx = ClipperEngine.get_bbox(cnt)
                bboxes.append(bx)
            else:
                bboxes.append((0, 0, 0, 0, 0, 0, 0, 0))

        max_h = max((b[7] for b in bboxes), default=0.0)

        blended_shapes = []
        sum_w = 0.0
        for i, s in enumerate(flat_shapes):
            w_i = bboxes[i][6]
            h_i = bboxes[i][7]
            dx = -sum_w
            dy = -(max_h - h_i)
            shifted = ClipperEngine.transform_shape(s, mode="Offset", offset_x=dx, offset_y=dy)
            blended_shapes.append(shifted)
            sum_w += w_i

        result_parts = []
        if str(tag_mode).strip().lower() == "line":
            for i, shp in enumerate(blended_shapes):
                if i < len(raw_tag_tokens):
                    t = raw_tag_tokens[i].strip()
                    if t.startswith("{") and t.endswith("}"):
                        t = t[1:-1].strip()
                    if i > 0:
                        if t:
                            t = re.sub(r'\\(?:pos|move)\([^)]*\)', '', t).strip()
                            if not re.search(r'\\p(?![a-zA-Z])', t):
                                t = r"\p1" + (t if t.startswith('\\') else ("\\" + t))
                        else:
                            t = r"\p1"
                    if t:
                        result_parts.append(f"{{{t}}}{shp}")
                    else:
                        result_parts.append(f"{{\\p1}}{shp}")
                else:
                    result_parts.append(f"{{\\p1}}{shp}")
        else:
            keyframes = [ClipperEngine._parse_tag_keyframe(t) for t in raw_tag_tokens]
            keyframes = [kf for kf in keyframes if kf]
            if not keyframes:
                return "".join(flat_shapes)

            try:
                accel_val = float(accel) if (accel is not None and float(accel) > 0.0) else 1.0
            except (ValueError, TypeError):
                accel_val = 1.0

            for i, shp in enumerate(blended_shapes):
                base_progress = i / (n_shapes - 1.0) if n_shapes > 1 else 0.0
                progress = (base_progress ** accel_val) if accel_val != 1.0 else base_progress
                tag_str = ClipperEngine._interpolate_tag_keyframes(keyframes, progress, is_first_piece=(i == 0))
                if i > 0:
                    if tag_str:
                        tag_str = re.sub(r'\\(?:pos|move)\([^)]*\)', '', tag_str).strip()
                        if not re.search(r'\\p(?![a-zA-Z])', tag_str):
                            tag_str = r"\p1" + (tag_str if tag_str.startswith('\\') else ("\\" + tag_str))
                    else:
                        tag_str = r"\p1"
                if tag_str:
                    result_parts.append(f"{{{tag_str}}}{shp}")
                else:
                    result_parts.append(f"{{\\p1}}{shp}")

        return "".join(result_parts)
