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

"""Portable OpenType text shaping engine powered by HarfBuzz (uharfbuzz).

Layer 4A (Infrastructure) module providing GSUB ligatures and GPOS kerning/mark positioning
matching libass across Linux, macOS, and Windows FreeType collision overrides.
"""

from __future__ import annotations

from collections import OrderedDict
import os
import threading
from typing import Any, Dict, List, Optional, Tuple

try:
    import uharfbuzz as hb
except ImportError:
    hb = None


def is_available() -> bool:
    """Returns True when uharfbuzz is importable in the active Python environment."""
    return hb is not None

_MAX_FONT_CACHE = 64
_FONT_CACHE: "OrderedDict[Tuple[str, int, int, int], Tuple[hb.Font, float, int]]" = OrderedDict()
_SHAPER_LOCK = threading.RLock()


def clear_cache() -> None:
    """Clears the cached HarfBuzz font/face instances."""
    with _SHAPER_LOCK:
        _FONT_CACHE.clear()


def _get_hb_font(font_path: str, face_index: int, font_size: float) -> Tuple[hb.Font, int]:
    """Retrieves or creates a cached HarfBuzz Font scaled to ASS cell-height 26.6 units."""
    from infrastructure.font_engine import read_sfnt_ass_scale

    st = os.stat(font_path)
    idx = max(0, int(face_index))
    cache_key = (os.path.abspath(font_path), idx, int(st.st_size), int(st.st_mtime_ns))

    entry = _FONT_CACHE.get(cache_key)
    if entry is not None:
        hb_font, ass_scale, last_sz = entry
        target_sz = max(1, int(round(float(font_size) * ass_scale * 64.0)))
        _FONT_CACHE.move_to_end(cache_key)
        if last_sz != target_sz:
            hb_font.scale = (target_sz, target_sz)
            _FONT_CACHE[cache_key] = (hb_font, ass_scale, target_sz)
        return hb_font, target_sz

    blob = hb.Blob.from_file_path(font_path)
    face = hb.Face(blob, index=idx)
    hb_font = hb.Font(face)
    ass_scale = read_sfnt_ass_scale(font_path, face_index=idx)
    target_sz = max(1, int(round(float(font_size) * ass_scale * 64.0)))
    hb_font.scale = (target_sz, target_sz)

    while len(_FONT_CACHE) >= _MAX_FONT_CACHE:
        _FONT_CACHE.popitem(last=False)
    _FONT_CACHE[cache_key] = (hb_font, ass_scale, target_sz)
    return hb_font, target_sz


def shape_text_harfbuzz(
    font_path: str,
    face_index: int,
    font_size: float,
    text: str,
    kerning: bool = False,
    features: Optional[Dict[str, bool]] = None,
) -> Optional[List[Dict[str, Any]]]:
    """Shapes text with HarfBuzz (GSUB + optional GPOS kern) and returns glyph placements in 26.6 units.

    Matches libass defaults:
        - kerning=False: GSUB standard features active, 'kern' explicitly disabled.
        - kerning=True:  GSUB standard features active, 'kern' enabled.
        - features:      Optional explicit OpenType feature overrides (reserved for future ASS headers).

    Args:
        font_path: Filesystem path to a .ttf, .otf, or .ttc/.otc font file.
        face_index: Zero-based face index inside font collections (0 for standalone files).
        font_size: ASS typographic font size in script pixels.
        text: Input string to shape.
        kerning: True to enable OpenType GPOS/legacy 'kern' positioning.
        features: Optional mapping of 4-char OpenType feature tags to booleans.

    Returns:
        List of glyph placement dictionaries with keys:
        'gid', 'cluster', 'x_advance_64', 'y_advance_64', 'x_offset_64', 'y_offset_64'.
        Returns None if the font file cannot be loaded or text is empty.
    """
    if hb is None or not text or not font_path or not os.path.isfile(font_path):
        return None

    hb_features: Dict[str, bool] = {"kern": bool(kerning)}
    if features:
        for tag, enabled in features.items():
            if isinstance(tag, str) and len(tag) == 4:
                hb_features[tag] = bool(enabled)

    with _SHAPER_LOCK:
        hb_font, _target_sz = _get_hb_font(font_path, face_index, font_size)
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(hb_font, buf, hb_features)

        infos = buf.glyph_infos
        positions = buf.glyph_positions
        results: List[Dict[str, Any]] = []
        for info, pos in zip(infos, positions):
            results.append(
                {
                    "gid": int(info.codepoint),
                    "cluster": int(info.cluster),
                    "x_advance_64": float(pos.x_advance),
                    "y_advance_64": float(pos.y_advance),
                    "x_offset_64": float(pos.x_offset),
                    "y_offset_64": float(pos.y_offset),
                }
            )
        return results


def project_shaped_char_metrics(
    shaped_glyphs: List[Dict[str, Any]],
    text: str,
    isolated_widths_64: Optional[List[float]] = None,
) -> Tuple[List[float], List[float], List[bool], bool]:
    """Projects HarfBuzz glyph placements back onto per-character arrays.

    Handles both LTR/RTL clusters and multi-character ligature clusters so that the sum of
    returned per-character advances equals the exact shaped run advance.

    Args:
        shaped_glyphs: Output list from shape_text_harfbuzz().
        text: Original unshaped text string.
        isolated_widths_64: Optional per-character nominal isolated widths in 26.6 units.

    Returns:
        Tuple of (char_advances_64, char_isolated_64, is_ligature_flags, has_ligatures).
    """
    n_chars = len(text)
    if n_chars == 0:
        return [], [], [], False

    char_advances = [0.0] * n_chars
    char_isolated = (
        [float(w) for w in isolated_widths_64]
        if isolated_widths_64 is not None and len(isolated_widths_64) == n_chars
        else [0.0] * n_chars
    )
    is_liga_list = [False] * n_chars
    has_ligatures = False

    if not shaped_glyphs:
        return char_advances, char_isolated, is_liga_list, False

    # Group glyphs by their source cluster index (supports multi-glyph clusters such as marks)
    cluster_adv: Dict[int, float] = {}
    unique_clusters = sorted({int(g["cluster"]) for g in shaped_glyphs if 0 <= int(g["cluster"]) < n_chars})
    for g in shaped_glyphs:
        cl = int(g["cluster"])
        if 0 <= cl < n_chars:
            cluster_adv[cl] = cluster_adv.get(cl, 0.0) + float(g["x_advance_64"])

    if not unique_clusters:
        return char_advances, char_isolated, is_liga_list, False

    for pos_idx, cl_start in enumerate(unique_clusters):
        cl_end = unique_clusters[pos_idx + 1] if (pos_idx + 1 < len(unique_clusters)) else n_chars
        span = list(range(cl_start, cl_end))
        total_w = cluster_adv.get(cl_start, 0.0)

        if len(span) > 1:
            has_ligatures = True
            w_isos = [char_isolated[ci] for ci in span]
            w_last = w_isos[-1]
            if w_last > 0.0 and total_w >= w_last:
                lead_w = total_w - w_last
                sum_lead = sum(w_isos[:-1]) or 1.0
                for ci in span[:-1]:
                    char_advances[ci] = lead_w * (char_isolated[ci] / sum_lead) if sum(w_isos[:-1]) > 0.0 else (lead_w / max(1, len(span) - 1))
                    is_liga_list[ci] = True
                char_advances[span[-1]] = w_last
                is_liga_list[span[-1]] = True
            else:
                sum_all = sum(w_isos)
                if sum_all > 0.0:
                    for ci in span:
                        char_advances[ci] = total_w * (char_isolated[ci] / sum_all)
                        is_liga_list[ci] = True
                else:
                    even = total_w / float(len(span))
                    for ci in span:
                        char_advances[ci] = even
                        is_liga_list[ci] = True
        elif span:
            ci = span[0]
            char_advances[ci] = total_w

    return char_advances, char_isolated, is_liga_list, has_ligatures
