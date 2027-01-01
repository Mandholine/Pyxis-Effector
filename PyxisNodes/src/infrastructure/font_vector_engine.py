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

"""Canonical font vector extraction engine to ASSdraw format (m ... l ... b ...).
Supports Win32 GDI via ctypes on Windows with smooth fallback, normalized cache, and comprehensive context resolution.
"""

from collections import OrderedDict
from dataclasses import dataclass
import ctypes
from ctypes import wintypes
import platform
import re
import threading
from typing import Optional, Dict, Any, Tuple, List

PT_MOVETO = 0x06
PT_LINETO = 0x02
PT_BEZIERTO = 0x04
PT_CLOSEFIGURE = 0x01

class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

class SIZE(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]

class SCRIPT_ANALYSIS(ctypes.Structure):
    _fields_ = [
        ("eScript", wintypes.WORD, 10),
        ("fRTL", wintypes.WORD, 1),
        ("fLayoutRTL", wintypes.WORD, 1),
        ("fLinkBefore", wintypes.WORD, 1),
        ("fLinkAfter", wintypes.WORD, 1),
        ("fLogicalOrder", wintypes.WORD, 1),
        ("fNoGlyphIndex", wintypes.WORD, 1),
        ("s", wintypes.WORD)
    ]

class SCRIPT_ITEM(ctypes.Structure):
    _fields_ = [
        ("iCharPos", wintypes.INT),
        ("a", SCRIPT_ANALYSIS)
    ]

class TEXTMETRICW(ctypes.Structure):
    _fields_ = [
        ("tmHeight", wintypes.LONG),
        ("tmAscent", wintypes.LONG),
        ("tmDescent", wintypes.LONG),
        ("tmInternalLeading", wintypes.LONG),
        ("tmExternalLeading", wintypes.LONG),
        ("tmAveCharWidth", wintypes.LONG),
        ("tmMaxCharWidth", wintypes.LONG),
        ("tmWeight", wintypes.LONG),
        ("tmOverhang", wintypes.LONG),
        ("tmDigitizedAspectX", wintypes.LONG),
        ("tmDigitizedAspectY", wintypes.LONG),
        ("tmFirstChar", wintypes.WCHAR),
        ("tmLastChar", wintypes.WCHAR),
        ("tmDefaultChar", wintypes.WCHAR),
        ("tmBreakChar", wintypes.WCHAR),
        ("tmItalic", wintypes.BYTE),
        ("tmUnderlined", wintypes.BYTE),
        ("tmStruckOut", wintypes.BYTE),
        ("tmPitchAndFamily", wintypes.BYTE),
        ("tmCharSet", wintypes.BYTE),
    ]

@dataclass(frozen=True)
class FontVectorMetrics:
    """
    Retains complete non-destructive font and vector shape bounding metrics.

    Attributes:
        shape: ASSdraw vector commands string (e.g. 'm ... l ... b ...').
        advance_width: Typographic advance width including spacing in script pixels.
        cell_height: Total font design cell height in script pixels.
        ascent: Font ascent from baseline to cell top in script pixels.
        descent: Font descent from baseline to cell bottom in script pixels.
        spacing: Additional inter-character spacing applied in script pixels.
        lsb: Left Side Bearing (distance from origin to leftmost ink point).
        rsb: Right Side Bearing (distance from rightmost ink point to advance width).
        ink_min_x: Minimum X coordinate of the rendered glyph ink relative to layout centre.
        ink_min_y: Minimum Y coordinate of the rendered glyph ink relative to layout centre.
        ink_max_x: Maximum X coordinate of the rendered glyph ink relative to layout centre.
        ink_max_y: Maximum Y coordinate of the rendered glyph ink relative to layout centre.
        ink_width: Measured ink bounding box width (excluding typographic side bearings).
        ink_height: Measured ink bounding box height.
        delta_x: Horizontal offset between ink centre and typographic centre.
        delta_y: Vertical offset between ink centre and typographic centre.
    """
    shape: str = ""
    advance_width: float = 0.0
    cell_height: float = 0.0
    ascent: float = 0.0
    descent: float = 0.0
    spacing: float = 0.0
    lsb: float = 0.0
    rsb: float = 0.0
    ink_min_x: float = 0.0
    ink_min_y: float = 0.0
    ink_max_x: float = 0.0
    ink_max_y: float = 0.0
    ink_width: float = 0.0
    ink_height: float = 0.0
    delta_x: float = 0.0
    delta_y: float = 0.0

class FontVectorEngine:
    """Canonical font-to-vector ASSdraw engine with normalized cache and context resolution."""

    MAX_CACHE_SIZE: int = 4096
    MAX_FT_FACE_CACHE: int = 64
    _cache: Dict[tuple, FontVectorMetrics] = {}
    _ft_face_cache: OrderedDict = OrderedDict()
    _ft_lock: threading.RLock = threading.RLock()

    @classmethod
    def clear_cache(cls):
        """Clears internal vector shapes cache and FreeType face cache."""
        cls._cache.clear()
        with cls._ft_lock:
            cls._ft_face_cache.clear()

    @classmethod
    def _get_freetype_face(cls, font_path: str, font_size: float, face_index: int = 0):
        """Returns a cached FreeType Face configured for ASS cell-height 26.6 size."""
        import freetype
        from infrastructure.font_engine import read_sfnt_ass_scale

        idx = max(0, int(face_index))
        cache_key = (font_path, idx)
        entry = cls._ft_face_cache.get(cache_key)
        if entry is not None:
            face, ass_scale, last_sz = entry
            target_sz = int(round(float(font_size) * ass_scale * 64.0))
            cls._ft_face_cache.move_to_end(cache_key)
            if last_sz != target_sz:
                face.set_char_size(target_sz)
                cls._ft_face_cache[cache_key] = (face, ass_scale, target_sz)
            return face

        face = freetype.Face(font_path, index=idx)
        ass_scale = read_sfnt_ass_scale(font_path, face_index=idx)
        target_sz = int(round(float(font_size) * ass_scale * 64.0))
        face.set_char_size(target_sz)
        while len(cls._ft_face_cache) >= cls.MAX_FT_FACE_CACHE:
            cls._ft_face_cache.popitem(last=False)
        cls._ft_face_cache[cache_key] = (face, ass_scale, target_sz)
        return face

    @classmethod
    def get_cache_size(cls) -> int:
        """Returns current number of cached items."""
        return len(cls._cache)

    @classmethod
    def extract_font_params(
        cls,
        text: str = "",
        context: Optional[dict] = None,
        font_name: Optional[str] = None,
        font_size: Optional[float] = None,
        bold: Optional[bool] = None,
        italic: Optional[bool] = None,
        scale: float = 1.0,
        scale_x: Optional[float] = None,
        scale_y: Optional[float] = None,
        spacing: Optional[float] = None,
        video_x_correct_factor: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Canonically extracts typographic properties from text and context.

Hierarchically inspects:
1. Explicit user parameters (e.g., explicit font_name/font_size/scale_x/scale_y).
2. Inline override state when `preserve_tags` is enabled in `context` (default True):
   - First, `style_override` (cumulative per-unit state resolved by KaraskelEngine).
   - Fallback only when `style_override` is absent: inline override tags (\\fn, \\fs,
     \\fsp, \\fscx, \\fscy, \\b, \\i) parsed from `raw_text_src` using the last occurrence.
3. Base `styleref` object or dictionary in `active_line`, `active_unit`, `line`, or `context`.
4. Size metrics (`unit.height`, `line.height`).
5. Standard guaranteed fallbacks (`scale_x=100.0`, `scale_y=100.0`).

Note on scaling: `scale_x` and `scale_y` are baked directly into the vector outline
and ink metrics because `System/Output` injects `\\fscx100\\fscy100` for shape outputs
and `ass_kinetics.resolve_preserved_tags(..., is_shape_output=True)` strips inherited
`\\fn`, `\\fs`, `\\fscx`, and `\\fscy` tags. This guarantees 1:1 visual parity with the
styled text and prevents double scaling. Geometric tags such as `\\frz`, `\\fax`, and
`\\fay` are intentionally NOT baked here because they remain active on shape outputs.
"""
        unit = context.get('active_unit') if isinstance(context, dict) else (context.get('unit') if isinstance(context, dict) else (context.get('syl') if isinstance(context, dict) else None))
        line = context.get('active_line') if isinstance(context, dict) else (context.get('line') if isinstance(context, dict) else None)
        preserve_tags = bool(context.get('preserve_tags', True)) if isinstance(context, dict) else True

        txt_val = str(text) if (text is not None and str(text).strip() != "") else ""
        if not txt_val:
            if unit:
                txt_val = str(getattr(unit, 'text_stripped', getattr(unit, 'text', '')) or "")
            elif line:
                txt_val = str(getattr(line, 'text_stripped', getattr(line, 'text', '')) or "")

        if "{" in txt_val and "}" in txt_val:
            txt_val = re.sub(r'\{[^}]*\}', '', txt_val).strip()
        if r'\N' in txt_val or r'\n' in txt_val or r'\h' in txt_val:
            txt_val = txt_val.replace(r'\N', ' ').replace(r'\n', ' ').replace(r'\h', ' ')

        styleref = getattr(line, 'styleref', None) if line else None
        if not styleref and unit:
            styleref = getattr(unit, 'styleref', None)
            if not styleref and hasattr(unit, 'line') and getattr(unit, 'line', None):
                styleref = getattr(unit.line, 'styleref', None)
        if not styleref and isinstance(context, dict):
            styleref = context.get('styleref') or context.get('style')

        base_sc_x = 100.0
        base_sc_y = 100.0

        style_override = (getattr(unit, 'style_override', None) or getattr(line, 'style_override', None)) if preserve_tags else None
        if style_override is not None:
            base_fn = style_override.fontname
            base_fs = style_override.fontsize
            base_b = style_override.bold
            base_i = style_override.italic
            base_spacing = style_override.spacing
            try:
                base_sc_x = float(getattr(style_override, 'scale_x', 100.0) if getattr(style_override, 'scale_x', None) is not None else 100.0)
            except Exception:
                base_sc_x = 100.0
            try:
                base_sc_y = float(getattr(style_override, 'scale_y', 100.0) if getattr(style_override, 'scale_y', None) is not None else 100.0)
            except Exception:
                base_sc_y = 100.0
        elif isinstance(styleref, dict):
            base_fn = str(styleref.get('Fontname', styleref.get('fontname', 'Arial')))
            try:
                base_fs = float(styleref.get('Fontsize', styleref.get('fontsize', 40.0)))
            except Exception:
                base_fs = float(getattr(unit, 'height', getattr(line, 'height', 40.0)) or 40.0)
            raw_b = styleref.get('Bold', styleref.get('bold', False))
            base_b = str(raw_b).strip() in ['1', '-1', 'true', 'True'] if not isinstance(raw_b, bool) else raw_b
            raw_i = styleref.get('Italic', styleref.get('italic', False))
            base_i = str(raw_i).strip() in ['1', '-1', 'true', 'True'] if not isinstance(raw_i, bool) else raw_i
            try:
                base_spacing = float(styleref.get('Spacing', styleref.get('spacing', 0.0)))
            except Exception:
                base_spacing = 0.0
            try:
                base_sc_x = float(styleref.get('ScaleX', styleref.get('scale_x', 100.0)))
            except Exception:
                base_sc_x = 100.0
            try:
                base_sc_y = float(styleref.get('ScaleY', styleref.get('scale_y', 100.0)))
            except Exception:
                base_sc_y = 100.0
        elif styleref:
            base_fn = str(getattr(styleref, 'fontname', 'Arial'))
            try:
                base_fs = float(getattr(styleref, 'fontsize', 40.0))
            except Exception:
                base_fs = float(getattr(unit, 'height', getattr(line, 'height', 40.0)) or 40.0)
            base_b = bool(getattr(styleref, 'bold', False))
            base_i = bool(getattr(styleref, 'italic', False))
            try:
                base_spacing = float(getattr(styleref, 'spacing', 0.0))
            except Exception:
                base_spacing = 0.0
            try:
                base_sc_x = float(getattr(styleref, 'scale_x', 100.0) if getattr(styleref, 'scale_x', None) is not None else 100.0)
            except Exception:
                base_sc_x = 100.0
            try:
                base_sc_y = float(getattr(styleref, 'scale_y', 100.0) if getattr(styleref, 'scale_y', None) is not None else 100.0)
            except Exception:
                base_sc_y = 100.0
        else:
            base_fn = "Arial"
            base_fs = float(getattr(unit, 'height', getattr(line, 'height', 40.0)) or 40.0)
            base_b = False
            base_i = False
            base_spacing = 0.0

        # Fallback regex parsing only when Karaskel style_override is unavailable and preserve_tags is enabled.
        # Uses the last occurrence to match ASS left-to-right override evaluation.
        if preserve_tags and style_override is None:
            raw_text_src = (getattr(unit, 'text', '') or getattr(line, 'raw_text', '') or getattr(line, 'text', '') or '') if (unit or line) else ''
            if raw_text_src and '\\' in raw_text_src:
                fn_matches = re.findall(r'\\fn([^\\}]+)', raw_text_src)
                if fn_matches:
                    base_fn = fn_matches[-1].strip()
                fs_matches = re.findall(r'\\fs(\d+(?:\.\d+)?)', raw_text_src)
                if fs_matches:
                    try: base_fs = float(fs_matches[-1])
                    except Exception: pass
                fsp_matches = re.findall(r'\\fsp(-?\d+(?:\.\d+)?)', raw_text_src)
                if fsp_matches:
                    try: base_spacing = float(fsp_matches[-1])
                    except Exception: pass
                fscx_matches = re.findall(r'\\fscx(\d+(?:\.\d+)?)', raw_text_src)
                if fscx_matches:
                    try: base_sc_x = float(fscx_matches[-1])
                    except Exception: pass
                fscy_matches = re.findall(r'\\fscy(\d+(?:\.\d+)?)', raw_text_src)
                if fscy_matches:
                    try: base_sc_y = float(fscy_matches[-1])
                    except Exception: pass
                b_matches = re.findall(r'\\b(\d+)', raw_text_src)
                if b_matches:
                    try:
                        b_val = int(b_matches[-1])
                        base_b = (b_val == 1) or (b_val >= 500)
                    except Exception:
                        pass
                i_matches = re.findall(r'\\i([01])', raw_text_src)
                if i_matches:
                    base_i = (i_matches[-1] == '1')

        fn_final = str(font_name).strip() if (font_name is not None and str(font_name).strip() != "") else base_fn
        try:
            fs_final = float(font_size) if (font_size is not None and str(font_size).strip() != "") else base_fs
        except Exception:
            fs_final = base_fs
        b_final = bool(bold) if bold is not None else base_b
        i_final = bool(italic) if italic is not None else base_i
        try:
            sc_x_final = float(scale_x) if (scale_x is not None and str(scale_x).strip() != "") else base_sc_x
        except Exception:
            sc_x_final = base_sc_x
        try:
            sc_y_final = float(scale_y) if (scale_y is not None and str(scale_y).strip() != "") else base_sc_y
        except Exception:
            sc_y_final = base_sc_y
        try:
            spacing_final = float(spacing) if (spacing is not None and str(spacing).strip() != "") else base_spacing
        except Exception:
            spacing_final = base_spacing
        try:
            scale_final = float(scale) if scale is not None else 1.0
        except Exception:
            scale_final = 1.0

        try:
            if video_x_correct_factor is not None:
                v_factor = float(video_x_correct_factor)
            else:
                # In standard ASS authoring, text-derived vector paths operate strictly within
                # the PlayRes coordinate space without anamorphic pre-distortion so they retain
                # exact 1:1 metric parity with typographic font glyphs.
                v_factor = 1.0
        except Exception:
            v_factor = 1.0

        kerning_final = False
        if line is not None and getattr(line, "meta", None) is not None:
            kerning_final = bool(getattr(line.meta, "kerning", False))
        elif isinstance(styleref, dict):
            kerning_final = bool(styleref.get("Kerning", styleref.get("kerning", False)))
        elif isinstance(context, dict) and "kerning" in context:
            kerning_final = bool(context.get("kerning", False))

        return {
            "text": txt_val,
            "font_name": fn_final,
            "font_size": fs_final,
            "bold": b_final,
            "italic": i_final,
            "scale": scale_final,
            "scale_x": sc_x_final,
            "scale_y": sc_y_final,
            "spacing": spacing_final,
            "video_x_correct_factor": v_factor,
            "kerning": kerning_final,
        }

    @classmethod
    def from_context(
        cls,
        text: str = "",
        context: Optional[dict] = None,
        font_name: Optional[str] = None,
        font_size: Optional[float] = None,
        bold: Optional[bool] = None,
        italic: Optional[bool] = None,
        scale: float = 1.0,
        scale_x: Optional[float] = None,
        scale_y: Optional[float] = None,
        spacing: Optional[float] = None,
        anchor: str = "typographic",
        video_x_correct_factor: Optional[float] = None
    ) -> str:
        """
        Converts text string into ASSdraw vector commands using comprehensive node execution context.

        Hierarchically resolves typographic attributes from context (`active_unit`, `active_line`,
        `styleref`, inline overrides) and returns the ASSdraw shape string.
        """
        metrics = cls.get_metrics_from_context(
            text=text,
            context=context,
            font_name=font_name,
            font_size=font_size,
            bold=bold,
            italic=italic,
            scale=scale,
            scale_x=scale_x,
            scale_y=scale_y,
            spacing=spacing,
            anchor=anchor,
            video_x_correct_factor=video_x_correct_factor
        )
        return metrics.shape if metrics else ""

    text_to_shape_from_context = from_context

    @classmethod
    def get_metrics_from_context(
        cls,
        text: str = "",
        context: Optional[dict] = None,
        font_name: Optional[str] = None,
        font_size: Optional[float] = None,
        bold: Optional[bool] = None,
        italic: Optional[bool] = None,
        scale: float = 1.0,
        scale_x: Optional[float] = None,
        scale_y: Optional[float] = None,
        spacing: Optional[float] = None,
        anchor: str = "typographic",
        video_x_correct_factor: Optional[float] = None
    ) -> FontVectorMetrics:
        """
        Extracts complete non-destructive font and vector metrics using hierarchical context resolution.

        Inspects explicit parameters, unit/line override tags, and style references before generating
        the vector shape and geometric bounding metrics.
        """
        params = cls.extract_font_params(
            text=text,
            context=context,
            font_name=font_name,
            font_size=font_size,
            bold=bold,
            italic=italic,
            scale=scale,
            scale_x=scale_x,
            scale_y=scale_y,
            spacing=spacing,
            video_x_correct_factor=video_x_correct_factor
        )
        if not params["text"]:
            return FontVectorMetrics()

        return cls.get_metrics(
            text=params["text"],
            font_name=params["font_name"],
            font_size=params["font_size"],
            bold=params["bold"],
            italic=params["italic"],
            scale=params["scale"],
            scale_x=params["scale_x"],
            scale_y=params["scale_y"],
            spacing=params["spacing"],
            anchor=anchor,
            video_x_correct_factor=params.get("video_x_correct_factor", 1.0),
            kerning=params.get("kerning", False),
        )

    @classmethod
    def text_to_shape(
        cls,
        text: str,
        font_name: str = "Arial",
        font_size: float = 100.0,
        bold: bool = False,
        italic: bool = False,
        scale: float = 1.0,
        scale_x: float = 100.0,
        scale_y: float = 100.0,
        spacing: float = 0.0,
        anchor: str = "typographic",
        video_x_correct_factor: float = 1.0,
        kerning: bool = False,
    ) -> str:
        """
        Converts a text string into ASSdraw vector commands with normalisation caching.

        Args:
            text: Text string to vectorise.
            font_name: Font family name.
            font_size: Typographic font size.
            bold: Bold weight flag.
            italic: Italic styling flag.
            scale: Uniform scalar multiplier.
            scale_x: Horizontal scale percentage.
            scale_y: Vertical scale percentage.
            spacing: Inter-character tracking offset.
            anchor: Coordinate anchoring mode ('typographic', 'ink', 'origin', 'baseline').
            video_x_correct_factor: Anamorphic aspect ratio correction factor (default 1.0).
            kerning: Whether ASS [Script Info] Kerning: yes is active.

        Returns:
            ASSdraw format path string.
        """
        metrics = cls.get_metrics(
            text=text,
            font_name=font_name,
            font_size=font_size,
            bold=bold,
            italic=italic,
            scale=scale,
            scale_x=scale_x,
            scale_y=scale_y,
            spacing=spacing,
            anchor=anchor,
            video_x_correct_factor=video_x_correct_factor,
            kerning=kerning,
        )
        return metrics.shape if metrics else ""

    @classmethod
    def get_metrics(
        cls,
        text: str,
        font_name: str = "Arial",
        font_size: float = 100.0,
        bold: bool = False,
        italic: bool = False,
        scale: float = 1.0,
        scale_x: float = 100.0,
        scale_y: float = 100.0,
        spacing: float = 0.0,
        anchor: str = "typographic",
        video_x_correct_factor: float = 1.0,
        kerning: bool = False,
    ) -> FontVectorMetrics:
        """
        Returns full vector and typography metrics with normalisation caching.

        Args:
            text: Text string to vectorise.
            font_name: Font family name.
            font_size: Typographic font size.
            bold: Bold weight flag.
            italic: Italic styling flag.
            scale: Uniform scalar multiplier.
            scale_x: Horizontal scale percentage.
            scale_y: Vertical scale percentage.
            spacing: Inter-character tracking offset.
            anchor: Coordinate anchoring mode ('typographic', 'ink', 'origin', 'baseline').
            video_x_correct_factor: Anamorphic aspect ratio correction factor (default 1.0).

        Returns:
            FontVectorMetrics instance containing shapes and geometric bounding boxes.
        """
        if not text or not str(text).strip():
            return FontVectorMetrics()

        text_str = str(text)
        fn_str = str(font_name or "Arial").strip().lower()
        try:
            fs_val = round(float(font_size), 2)
        except Exception:
            fs_val = 100.0
        b_val = bool(bold)
        i_val = bool(italic)
        try:
            sc_val = round(float(scale), 4)
        except Exception:
            sc_val = 1.0
        try:
            sc_x_val = round(float(scale_x), 2)
        except Exception:
            sc_x_val = 100.0
        try:
            sc_y_val = round(float(scale_y), 2)
        except Exception:
            sc_y_val = 100.0
        try:
            sp_val = round(float(spacing), 3)
        except Exception:
            sp_val = 0.0
        anchor_val = str(anchor or "typographic").strip().lower()
        try:
            v_factor = round(float(video_x_correct_factor), 5) if video_x_correct_factor is not None else 1.0
        except Exception:
            v_factor = 1.0

        from infrastructure.font_engine import FontEngine

        kern_val = bool(kerning)
        active_fid = FontEngine._get_active_font_id(font_name, b_val, i_val)
        cache_key = (text_str, fn_str, active_fid, fs_val, b_val, i_val, sc_val, sc_x_val, sc_y_val, sp_val, anchor_val, v_factor, kern_val)
        if cache_key in cls._cache:
            return cls._cache[cache_key]

        res_metrics: Optional[FontVectorMetrics] = None
        override_target = FontEngine._get_gdi_collision_override_face(font_name, b_val, i_val) if platform.system() == "Windows" else None
        if override_target is not None:
            try:
                res_metrics = cls._text_to_shape_freetype(
                    text_str, font_name, fs_val, b_val, i_val, sc_val, sc_x_val, sc_y_val, sp_val, anchor_val, v_factor,
                    kerning=kern_val, font_path_override=override_target[0], face_index_override=override_target[1],
                )
            except Exception as e:
                print(f"[FontVectorEngine Collision FreeType Warning] {e}")

        if (not res_metrics or not res_metrics.shape or res_metrics.shape == "m 0 0") and platform.system() == "Windows" and override_target is None:
            try:
                res_metrics = cls._text_to_shape_gdi(
                    text_str, font_name, fs_val, b_val, i_val, sc_val, sc_x_val, sc_y_val, sp_val, anchor_val, v_factor, kerning=kern_val
                )
            except Exception as e:
                print(f"[FontVectorEngine GDI Warning] {e}")

        if not res_metrics or not res_metrics.shape or res_metrics.shape == "m 0 0":
            try:
                res_metrics = cls._text_to_shape_freetype(
                    text_str, font_name, fs_val, b_val, i_val, sc_val, sc_x_val, sc_y_val, sp_val, anchor_val, v_factor,
                    kerning=kern_val,
                )
            except Exception as e:
                print(f"[FontVectorEngine FreeType Warning] {e}")

        if not res_metrics or not res_metrics.shape or res_metrics.shape == "m 0 0":
            res_metrics = cls._text_to_shape_fallback(
                text_str, fs_val, sc_val, sc_x_val, sc_y_val, sp_val, anchor_val, v_factor
            )

        if len(cls._cache) >= cls.MAX_CACHE_SIZE:
            keys_to_remove = list(cls._cache.keys())[:cls.MAX_CACHE_SIZE // 4]
            for k in keys_to_remove:
                cls._cache.pop(k, None)

        cls._cache[cache_key] = res_metrics
        return res_metrics

    @staticmethod
    def _text_to_shape_gdi(
        text: str,
        font_name: str,
        font_size: float,
        bold: bool,
        italic: bool,
        scale: float,
        scale_x: float = 100.0,
        scale_y: float = 100.0,
        spacing: float = 0.0,
        anchor: str = "typographic",
        video_x_correct_factor: float = 1.0,
        kerning: bool = False,
    ) -> FontVectorMetrics:
        """
        Extracts vector outlines via Win32 GDI paths and constructs ASSdraw commands ('m ... l ... b ...').

        Executes BeginPath / ExtTextOutW / EndPath on an in-memory Device Context at 64x sub-pixel
        precision. Retrieves point coordinates and segment types (PT_MOVETO, PT_LINETO, PT_BEZIERTO),
        computes typographic versus ink bounding boxes, calculates left/right side bearings and offsets,
        and translates coordinates to the requested anchor point ('typographic', 'ink', 'origin', 'baseline').

        Args:
            text: Text string to outline.
            font_name: Font typeface family name.
            font_size: Typographic point size.
            bold: Bold weight flag.
            italic: Italic styling flag.
            scale: Uniform scalar multiplier.
            scale_x: Horizontal scale percentage.
            scale_y: Vertical scale percentage.
            spacing: Tracking/inter-character advance spacing in script pixels.
            anchor: Origin anchor mode ('typographic', 'ink', 'origin', 'baseline').

        Returns:
            Populated FontVectorMetrics dataclass containing ASSdraw commands and geometric bounding boxes.
        """
        gdi32 = ctypes.windll.gdi32

        hdc = gdi32.CreateCompatibleDC(None)
        if not hdc:
            return FontVectorMetrics()

        gdi32.SetBkMode(hdc, 1)

        FW_BOLD = 700
        FW_NORMAL = 400
        weight = FW_BOLD if bold else FW_NORMAL
        height = abs(int(round(float(font_size) * 64.0)))

        hfont = gdi32.CreateFontW(
            height, 0, 0, 0, weight, 1 if italic else 0, 0, 0,
            1, 0, 0, 4, 0, str(font_name)
        )
        if not hfont:
            gdi32.DeleteDC(hdc)
            return FontVectorMetrics()

        old_font = gdi32.SelectObject(hdc, hfont)

        text_w = str(text).rstrip()
        if not text_w:
            gdi32.SelectObject(hdc, old_font)
            gdi32.DeleteObject(hfont)
            gdi32.DeleteDC(hdc)
            return FontVectorMetrics()

        tm = TEXTMETRICW()
        gdi32.GetTextMetricsW(hdc, ctypes.byref(tm))

        sz_c = SIZE()
        dx_array = None
        total_cx = 0.0
        sp_subpixel = float(spacing) * 64.0
        used_shaped_glyphs = False

        # When spacing is zero, match libass/Aegisub: apply GSUB ligatures always, and GPOS kerning only when kerning=True
        if abs(spacing) < 1e-4 and len(text_w) > 1 and platform.system() == "Windows":
            try:
                from infrastructure.font_engine import FontEngine

                shaped = FontEngine.shape_and_place_gdi(hdc, text_w, kerning=kerning)
                if shaped is not None:
                    shaped_runs, has_ligatures = shaped
                    if shaped_runs and (has_ligatures or kerning):
                        gdi32.BeginPath(hdc)
                        cur_x = 0
                        for run in shaped_runs:
                            g_arr = run["glyphs"]
                            g_count = run["glyph_count"]
                            adv_arr = run["advances_64"]
                            goff_arr = run["goffsets_64"]

                            has_goffset = any(
                                goff_arr[k].du != 0 or goff_arr[k].dv != 0 for k in range(g_count)
                            )
                            if not has_goffset:
                                gdi32.ExtTextOutW(
                                    hdc,
                                    cur_x,
                                    0,
                                    0x0010,
                                    None,
                                    ctypes.cast(g_arr, wintypes.LPCWSTR),
                                    g_count,
                                    adv_arr,
                                )
                                cur_x += sum(adv_arr[k] for k in range(g_count))
                            else:
                                for k in range(g_count):
                                    du = int(goff_arr[k].du)
                                    dv = int(goff_arr[k].dv)
                                    single_g = (wintypes.WORD * 1)(g_arr[k])
                                    gdi32.ExtTextOutW(
                                        hdc,
                                        cur_x + du,
                                        -dv,
                                        0x0010,
                                        None,
                                        ctypes.cast(single_g, wintypes.LPCWSTR),
                                        1,
                                        None,
                                    )
                                    cur_x += int(adv_arr[k])
                        gdi32.EndPath(hdc)
                        total_cx = float(cur_x)
                        used_shaped_glyphs = True
            except Exception:
                pass

        if not used_shaped_glyphs:
            if len(text_w) > 1 and abs(spacing) >= 1e-4:
                dx_list = []
                cum_adv = 0.0
                prev_int = 0
                for idx, c in enumerate(text_w):
                    gdi32.GetTextExtentPoint32W(hdc, c, 1, ctypes.byref(sz_c))
                    adv_64 = float(sz_c.cx)
                    adv_with_sp = (adv_64 + sp_subpixel) if idx < len(text_w) - 1 else adv_64
                    cum_adv += adv_with_sp
                    next_int = int(round(cum_adv))
                    dx_list.append(next_int - prev_int)
                    prev_int = next_int
                dx_array = (ctypes.c_int * len(text_w))(*dx_list)
                total_cx = cum_adv
            else:
                sz_full = SIZE()
                gdi32.GetTextExtentPoint32W(hdc, text_w, len(text_w), ctypes.byref(sz_full))
                total_cx = float(sz_full.cx)

            gdi32.BeginPath(hdc)
            gdi32.ExtTextOutW(hdc, 0, 0, 0, None, text_w, len(text_w), dx_array)
            gdi32.EndPath(hdc)

        sz = SIZE()
        gdi32.GetTextExtentPoint32W(hdc, text_w, len(text_w), ctypes.byref(sz))

        num_points = gdi32.GetPath(hdc, None, None, 0)
        scale_factor_x = (1.0 / 64.0) * float(scale) * (float(scale_x) / 100.0) * float(video_x_correct_factor)
        scale_factor_y = (1.0 / 64.0) * float(scale) * (float(scale_y) / 100.0)

        adv_w = round(total_cx * scale_factor_x, 3)
        cell_h = round(tm.tmHeight * scale_factor_y, 3)
        ascent_val = round(tm.tmAscent * scale_factor_y, 3)
        descent_val = round(tm.tmDescent * scale_factor_y, 3)

        if num_points <= 0:
            gdi32.SelectObject(hdc, old_font)
            gdi32.DeleteObject(hfont)
            gdi32.DeleteDC(hdc)
            return FontVectorMetrics(
                shape="",
                advance_width=adv_w,
                cell_height=cell_h,
                ascent=ascent_val,
                descent=descent_val,
                spacing=float(spacing)
            )

        points = (POINT * num_points)()
        types = (ctypes.c_byte * num_points)()

        gdi32.GetPath(hdc, points, types, num_points)

        gdi32.SelectObject(hdc, old_font)
        gdi32.DeleteObject(hfont)
        gdi32.DeleteDC(hdc)

        min_px = min(points[i].x for i in range(num_points))
        max_px = max(points[i].x for i in range(num_points))
        min_py = min(points[i].y for i in range(num_points))
        max_py = max(points[i].y for i in range(num_points))

        lsb_val = round(min_px * scale_factor_x, 3)
        rsb_val = round(adv_w - (max_px * scale_factor_x), 3)
        ink_w = round(max(0.0, (max_px - min_px) * scale_factor_x), 3)
        ink_h = round(max(0.0, (max_py - min_py) * scale_factor_y), 3)

        typographic_cx = (total_cx * scale_factor_x) / 2.0
        typographic_cy = (sz.cy * scale_factor_y) / 2.0

        ink_cx = ((min_px + max_px) * scale_factor_x) / 2.0
        ink_cy = ((min_py + max_py) * scale_factor_y) / 2.0

        delta_x = round(ink_cx - typographic_cx, 3)
        delta_y = round(ink_cy - typographic_cy, 3)

        ink_min_x = round(min_px * scale_factor_x - typographic_cx, 3)
        ink_max_x = round(max_px * scale_factor_x - typographic_cx, 3)
        ink_min_y = round(min_py * scale_factor_y - typographic_cy, 3)
        ink_max_y = round(max_py * scale_factor_y - typographic_cy, 3)

        anchor_clean = str(anchor).strip().lower()
        if anchor_clean == "ink":
            layout_cx = ink_cx
            layout_cy = ink_cy
        elif anchor_clean in ("origin", "baseline"):
            layout_cx = 0.0
            layout_cy = tm.tmAscent * scale_factor_y
        else:
            # Default: typographic
            layout_cx = typographic_cx
            layout_cy = typographic_cy

        ass_parts = []
        i = 0
        while i < num_points:
            pt_type = types[i]
            base_type = pt_type & ~PT_CLOSEFIGURE
            x = round(points[i].x * scale_factor_x - layout_cx, 2)
            y = round(points[i].y * scale_factor_y - layout_cy, 2)

            if base_type == PT_MOVETO:
                ass_parts.append(f"m {x} {y}")
                i += 1
            elif base_type == PT_LINETO:
                ass_parts.append(f"l {x} {y}")
                i += 1
            elif base_type == PT_BEZIERTO:
                if i + 2 < num_points:
                    x1, y1 = round(points[i].x * scale_factor_x - layout_cx, 2), round(points[i].y * scale_factor_y - layout_cy, 2)
                    x2, y2 = round(points[i+1].x * scale_factor_x - layout_cx, 2), round(points[i+1].y * scale_factor_y - layout_cy, 2)
                    x3, y3 = round(points[i+2].x * scale_factor_x - layout_cx, 2), round(points[i+2].y * scale_factor_y - layout_cy, 2)
                    ass_parts.append(f"b {x1} {y1} {x2} {y2} {x3} {y3}")
                    i += 3
                else:
                    ass_parts.append(f"l {x} {y}")
                    i += 1
            else:
                i += 1

        raw_shape = " ".join(ass_parts)

        return FontVectorMetrics(
            shape=raw_shape,
            advance_width=adv_w,
            cell_height=cell_h,
            ascent=ascent_val,
            descent=descent_val,
            spacing=float(spacing),
            lsb=lsb_val,
            rsb=rsb_val,
            ink_min_x=ink_min_x,
            ink_min_y=ink_min_y,
            ink_max_x=ink_max_x,
            ink_max_y=ink_max_y,
            ink_width=ink_w,
            ink_height=ink_h,
            delta_x=delta_x,
            delta_y=delta_y
        )

    @staticmethod
    def _text_to_shape_fallback(
        text: str,
        font_size: float,
        scale: float,
        scale_x: float = 100.0,
        scale_y: float = 100.0,
        spacing: float = 0.0,
        anchor: str = "typographic",
        video_x_correct_factor: float = 1.0,
        kerning: bool = False,
    ) -> FontVectorMetrics:
        """Generates an approximate vector bounding box fallback centred at (0, 0) with metrics."""
        extra_sp = float(spacing) * max(0, len(text) - 1)
        width = (float(len(text) * float(font_size) * 0.6) + extra_sp) * (float(scale_x) / 100.0) * float(scale) * float(video_x_correct_factor)
        height = float(float(font_size) * (float(scale_y) / 100.0) * float(scale))
        hw, hh = round(width * 0.5, 2), round(height * 0.5, 2)
        shape_str = f"m {-hw} {-hh} l {hw} {-hh} l {hw} {hh} l {-hw} {hh}"
        return FontVectorMetrics(
            shape=shape_str,
            advance_width=round(width, 3),
            cell_height=round(height, 3),
            ascent=round(height * 0.8, 3),
            descent=round(height * 0.2, 3),
            spacing=float(spacing),
            lsb=0.0,
            rsb=0.0,
            ink_min_x=-hw,
            ink_min_y=-hh,
            ink_max_x=hw,
            ink_max_y=hh,
            ink_width=round(width, 3),
            ink_height=round(height, 3),
            delta_x=0.0,
            delta_y=0.0
        )

    @staticmethod
    def _conic_to_cubic(
        p0: Tuple[float, float],
        p1: Tuple[float, float],
        p2: Tuple[float, float]
    ) -> Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]:
        """Elevates a quadratic Bézier curve (p0, p1, p2) to an exact cubic Bézier curve."""
        c1 = (p0[0] + (2.0 / 3.0) * (p1[0] - p0[0]), p0[1] + (2.0 / 3.0) * (p1[1] - p0[1]))
        c2 = (p2[0] + (2.0 / 3.0) * (p1[0] - p2[0]), p2[1] + (2.0 / 3.0) * (p1[1] - p2[1]))
        return c1, c2, p2

    @classmethod
    def _text_to_shape_freetype(
        cls,
        text: str,
        font_name: str,
        font_size: float,
        bold: bool,
        italic: bool,
        scale: float,
        scale_x: float = 100.0,
        scale_y: float = 100.0,
        spacing: float = 0.0,
        anchor: str = "typographic",
        video_x_correct_factor: float = 1.0,
        kerning: bool = False,
        font_path_override: Optional[str] = None,
        face_index_override: Optional[int] = None,
    ) -> FontVectorMetrics:
        """
        Extracts vector outlines via HarfBuzz shaping (when spacing==0) and FreeType outline decomposition,
        constructing ASSdraw commands ('m ... l ... b ...').

        Converts quadratic TrueType curves to cubic Bézier via degree elevation (_conic_to_cubic),
        inverts the Y-axis to match ASS/GDI downward orientation, computes typographic vs ink
        bounding boxes, and translates coordinates according to requested anchor.
        """
        try:
            import freetype
        except ImportError:
            return FontVectorMetrics()

        font_path = font_path_override
        face_index = max(0, int(face_index_override or 0))
        if not font_path:
            try:
                from infrastructure.font_resolver import resolve_font_identity

                ident = resolve_font_identity(font_name, bold=bold, italic=italic)
                if ident is not None and ident.file_path:
                    font_path = ident.file_path
                    face_index = max(0, int(ident.face_index))
            except Exception:
                font_path = None

        if not font_path:
            return FontVectorMetrics()

        text_w = str(text).rstrip()
        if not text_w:
            return FontVectorMetrics()

        commands: List[Tuple[str, Any]] = []
        cur_pos = [0.0, 0.0]
        all_points_x: List[float] = []
        all_points_y: List[float] = []

        cur_cursor_x = 0.0
        sp_64 = float(spacing) * 64.0

        shaped_glyphs = None
        if abs(spacing) < 1e-4 and len(text_w) > 1:
            try:
                from infrastructure.font_shaper import shape_text_harfbuzz

                shaped_glyphs = shape_text_harfbuzz(
                    font_path, face_index, font_size, text_w, kerning=kerning
                )
            except Exception:
                shaped_glyphs = None

        with cls._ft_lock:
            try:
                face = cls._get_freetype_face(font_path, font_size, face_index=face_index)
            except Exception:
                return FontVectorMetrics()

            # Use SFNT OS/2 usWinAscent/usWinDescent cell metrics to match libass and Win32 GDI vertically
            from infrastructure.font_engine import read_sfnt_ass_metrics

            _, asc_ratio, desc_ratio = read_sfnt_ass_metrics(font_path, face_index=face_index)
            ft_height = float(font_size) * 64.0
            asc = float(font_size) * asc_ratio * 64.0
            ft_descender = float(font_size) * desc_ratio * 64.0
            load_flags = freetype.FT_LOAD_NO_BITMAP | freetype.FT_LOAD_NO_HINTING

            def _emit_outline(outline, ox: float, oy: float) -> None:
                def move_to(a, ctx):
                    x = a.x + ox
                    y = asc - (a.y + oy)
                    all_points_x.append(x)
                    all_points_y.append(y)
                    cur_pos[0], cur_pos[1] = x, y
                    commands.append(('m', (x, y)))

                def line_to(a, ctx):
                    x = a.x + ox
                    y = asc - (a.y + oy)
                    all_points_x.append(x)
                    all_points_y.append(y)
                    cur_pos[0], cur_pos[1] = x, y
                    commands.append(('l', (x, y)))

                def conic_to(a, b, ctx):
                    p0 = (cur_pos[0], cur_pos[1])
                    p1 = (a.x + ox, asc - (a.y + oy))
                    p2 = (b.x + ox, asc - (b.y + oy))
                    all_points_x.extend([p1[0], p2[0]])
                    all_points_y.extend([p1[1], p2[1]])
                    c1, c2, c3 = cls._conic_to_cubic(p0, p1, p2)
                    cur_pos[0], cur_pos[1] = p2[0], p2[1]
                    commands.append(('b', (c1, c2, c3)))

                def cubic_to(a, b, c, ctx):
                    p1 = (a.x + ox, asc - (a.y + oy))
                    p2 = (b.x + ox, asc - (b.y + oy))
                    p3 = (c.x + ox, asc - (c.y + oy))
                    all_points_x.extend([p1[0], p2[0], p3[0]])
                    all_points_y.extend([p1[1], p2[1], p3[1]])
                    cur_pos[0], cur_pos[1] = p3[0], p3[1]
                    commands.append(('b', (p1, p2, p3)))

                try:
                    outline.decompose(context=None, move_to=move_to, line_to=line_to, conic_to=conic_to, cubic_to=cubic_to)
                except Exception:
                    pass

            if shaped_glyphs:
                for g in shaped_glyphs:
                    gid = int(g["gid"])
                    x_off = float(g["x_offset_64"])
                    y_off = float(g["y_offset_64"])
                    x_adv = float(g["x_advance_64"])
                    try:
                        face.load_glyph(gid, load_flags)
                        _emit_outline(face.glyph.outline, cur_cursor_x + x_off, y_off)
                    except Exception:
                        pass
                    cur_cursor_x += x_adv
            else:
                use_kern = bool(kerning) and abs(spacing) < 1e-4 and bool(getattr(face, "has_kerning", False))
                kern_mode = getattr(freetype, "FT_KERNING_UNFITTED", 1)
                prev_gidx = 0
                for idx, ch in enumerate(text_w):
                    gidx = face.get_char_index(ch)
                    if use_kern and prev_gidx and gidx:
                        try:
                            kern = face.get_kerning(prev_gidx, gidx, kern_mode)
                            cur_cursor_x += float(kern.x)
                        except Exception:
                            pass
                    try:
                        face.load_glyph(gidx, load_flags)
                    except Exception:
                        prev_gidx = gidx
                        continue
                    _emit_outline(face.glyph.outline, cur_cursor_x, 0.0)
                    adv_64 = float(face.glyph.metrics.horiAdvance)
                    if idx < len(text_w) - 1:
                        cur_cursor_x += adv_64 + sp_64
                    else:
                        cur_cursor_x += adv_64
                    prev_gidx = gidx

        scale_factor_x = (1.0 / 64.0) * float(scale) * (float(scale_x) / 100.0) * float(video_x_correct_factor)
        scale_factor_y = (1.0 / 64.0) * float(scale) * (float(scale_y) / 100.0)

        adv_w = round(cur_cursor_x * scale_factor_x, 3)
        cell_h = round(ft_height * scale_factor_y, 3)
        ascent_val = round(asc * scale_factor_y, 3)
        descent_val = round(ft_descender * scale_factor_y, 3)

        if not all_points_x:
            return FontVectorMetrics(
                shape="",
                advance_width=adv_w,
                cell_height=cell_h,
                ascent=ascent_val,
                descent=descent_val,
                spacing=float(spacing)
            )

        min_px = min(all_points_x)
        max_px = max(all_points_x)
        min_py = min(all_points_y)
        max_py = max(all_points_y)

        lsb_val = round(min_px * scale_factor_x, 3)
        rsb_val = round(adv_w - (max_px * scale_factor_x), 3)
        ink_w = round(max(0.0, (max_px - min_px) * scale_factor_x), 3)
        ink_h = round(max(0.0, (max_py - min_py) * scale_factor_y), 3)

        typographic_cx = (cur_cursor_x * scale_factor_x) / 2.0
        typographic_cy = (ft_height * scale_factor_y) / 2.0

        ink_cx = ((min_px + max_px) * scale_factor_x) / 2.0
        ink_cy = ((min_py + max_py) * scale_factor_y) / 2.0

        delta_x = round(ink_cx - typographic_cx, 3)
        delta_y = round(ink_cy - typographic_cy, 3)

        ink_min_x = round(min_px * scale_factor_x - typographic_cx, 3)
        ink_max_x = round(max_px * scale_factor_x - typographic_cx, 3)
        ink_min_y = round(min_py * scale_factor_y - typographic_cy, 3)
        ink_max_y = round(max_py * scale_factor_y - typographic_cy, 3)

        anchor_clean = str(anchor).strip().lower()
        if anchor_clean == "ink":
            layout_cx = ink_cx
            layout_cy = ink_cy
        elif anchor_clean in ("origin", "baseline"):
            layout_cx = 0.0
            layout_cy = ascent_val
        else:
            layout_cx = typographic_cx
            layout_cy = typographic_cy

        ass_parts = []
        for cmd, pts in commands:
            if cmd == 'm':
                x = round(pts[0] * scale_factor_x - layout_cx, 2)
                y = round(pts[1] * scale_factor_y - layout_cy, 2)
                ass_parts.append(f"m {x} {y}")
            elif cmd == 'l':
                x = round(pts[0] * scale_factor_x - layout_cx, 2)
                y = round(pts[1] * scale_factor_y - layout_cy, 2)
                ass_parts.append(f"l {x} {y}")
            elif cmd == 'b':
                c1, c2, c3 = pts
                x1 = round(c1[0] * scale_factor_x - layout_cx, 2)
                y1 = round(c1[1] * scale_factor_y - layout_cy, 2)
                x2 = round(c2[0] * scale_factor_x - layout_cx, 2)
                y2 = round(c2[1] * scale_factor_y - layout_cy, 2)
                x3 = round(c3[0] * scale_factor_x - layout_cx, 2)
                y3 = round(c3[1] * scale_factor_y - layout_cy, 2)
                ass_parts.append(f"b {x1} {y1} {x2} {y2} {x3} {y3}")

        raw_shape = " ".join(ass_parts)

        return FontVectorMetrics(
            shape=raw_shape,
            advance_width=adv_w,
            cell_height=cell_h,
            ascent=ascent_val,
            descent=descent_val,
            spacing=float(spacing),
            lsb=lsb_val,
            rsb=rsb_val,
            ink_min_x=ink_min_x,
            ink_min_y=ink_min_y,
            ink_max_x=ink_max_x,
            ink_max_y=ink_max_y,
            ink_width=ink_w,
            ink_height=ink_h,
            delta_x=delta_x,
            delta_y=delta_y
        )

    text_to_shape_metrics = get_metrics
