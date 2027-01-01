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

"""Typography font engine for text extent measurement matching aegisub.text_extents in C++.

Supports Win32 GDI on Windows with FreeType 26.6 sub-pixel normalization and high-performance caching.
"""

from collections import OrderedDict
import ctypes
from ctypes import wintypes
import functools
import os
import platform
import struct
import threading
from typing import Dict, Any, Tuple, List, Optional


@functools.lru_cache(maxsize=256)
def read_sfnt_ass_metrics(font_path: str, face_index: int = 0) -> Tuple[float, float, float]:
    """Computes ASS cell-height scale and OS/2 vertical ratios from SFNT tables.

    Reads the binary ``head``, ``OS/2``, and ``hhea`` tables directly from TrueType/OpenType/TTC
    files so FreeType measurement and vectorisation match Win32 GDI ``TEXTMETRICW`` and ``libass``
    both horizontally (``unitsPerEm / cell``) and vertically (``usWinAscent / cell``,
    ``usWinDescent / cell``).

    Args:
        font_path: Filesystem path to a .ttf, .otf, or .ttc font file.
        face_index: Zero-based face index for TrueType Collection (.ttc) files.

    Returns:
        Tuple ``(ass_scale, ascent_ratio, descent_ratio)`` where ``ascent_ratio + descent_ratio == 1.0``.
    """
    default_metrics = (1.0, 0.8, 0.2)
    if not font_path or not os.path.isfile(font_path):
        return default_metrics
    try:
        with open(font_path, "rb") as fh:
            data = fh.read()
    except OSError:
        return default_metrics

    if len(data) < 12:
        return default_metrics

    table_base = 0
    if data[:4] == b"ttcf":
        if len(data) < 12:
            return default_metrics
        num_fonts = struct.unpack_from(">I", data, 8)[0]
        if num_fonts <= 0 or len(data) < 12 + num_fonts * 4:
            return default_metrics
        idx = face_index if 0 <= face_index < num_fonts else 0
        table_base = struct.unpack_from(">I", data, 12 + idx * 4)[0]

    if table_base + 12 > len(data):
        return default_metrics

    num_tables = struct.unpack_from(">H", data, table_base + 4)[0]
    dir_start = table_base + 12
    if dir_start + num_tables * 16 > len(data):
        return default_metrics

    tables: Dict[bytes, Tuple[int, int]] = {}
    for i in range(num_tables):
        rec_off = dir_start + i * 16
        tag = data[rec_off:rec_off + 4]
        if tag in (b"head", b"OS/2", b"hhea"):
            tbl_off, tbl_len = struct.unpack_from(">II", data, rec_off + 8)
            tables[tag] = (tbl_off, tbl_len)

    head_info = tables.get(b"head")
    if not head_info or head_info[1] < 20 or head_info[0] + 20 > len(data):
        return default_metrics
    upem = float(struct.unpack_from(">H", data, head_info[0] + 18)[0])
    if upem <= 0.0:
        return default_metrics

    asc_units = 0.0
    desc_units = 0.0
    os2_info = tables.get(b"OS/2")
    if os2_info and os2_info[1] >= 78 and os2_info[0] + 78 <= len(data):
        win_asc, win_desc = struct.unpack_from(">HH", data, os2_info[0] + 74)
        if win_asc + win_desc > 0:
            asc_units = float(win_asc)
            desc_units = float(win_desc)

    if asc_units + desc_units <= 0.0:
        hhea_info = tables.get(b"hhea")
        if hhea_info and hhea_info[1] >= 8 and hhea_info[0] + 8 <= len(data):
            h_asc, h_desc = struct.unpack_from(">hh", data, hhea_info[0] + 4)
            if h_asc - h_desc > 0:
                asc_units = float(h_asc)
                desc_units = float(-h_desc)

    cell = asc_units + desc_units
    if cell <= 0.0:
        return default_metrics
    return (upem / cell, asc_units / cell, desc_units / cell)


@functools.lru_cache(maxsize=256)
def read_sfnt_ass_scale(font_path: str, face_index: int = 0) -> float:
    """Computes the ASS cell-height scale ratio (unitsPerEm / (usWinAscent + usWinDescent)) from SFNT tables."""
    return read_sfnt_ass_metrics(font_path, face_index=face_index)[0]

class SIZE(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]

class GOFFSET(ctypes.Structure):
    _fields_ = [("du", wintypes.LONG), ("dv", wintypes.LONG)]

class ABC(ctypes.Structure):
    _fields_ = [("abcA", ctypes.c_int), ("abcB", wintypes.UINT), ("abcC", ctypes.c_int)]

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
        ("tmCharSet", wintypes.BYTE)
    ]


def _to_bool(val: Any) -> bool:
    if val is None:
        return False
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    if isinstance(val, str):
        val_str = val.strip().lower()
        return val_str not in ("0", "false", "no", "")
    return bool(val)


class FontEngine:
    """Text and typographic font measurement engine (aegisub.text_extents equivalent)."""

    _dc_cache: Optional[int] = None
    _font_cache: Dict[Tuple[str, str, float, bool, bool, bool, bool], Tuple[int, TEXTMETRICW]] = {}
    _extent_cache: Dict[Tuple[str, str, float, bool, bool, bool, bool, float, float, str], Tuple[float, float, float, float]] = {}
    _font_ratio_cache: Dict[Tuple[str, float], float] = {}
    _shaped_advances_cache: Dict[Tuple[str, str, float, bool, bool, bool, bool, str], Tuple[List[float], bool]] = {}
    _char_layout_cache: Dict[Tuple[str, str, float, bool, bool, bool, bool, float, float, str], List[Dict[str, Any]]] = {}
    _font_id_cache: Dict[Tuple[str, bool, bool], str] = {}
    _collision_override_cache: Dict[Tuple[str, bool, bool], Optional[str]] = {}
    _usp10_configured: bool = False
    _ft_face_cache: OrderedDict = OrderedDict()
    _ft_lock: threading.RLock = threading.RLock()
    MAX_FT_FACE_CACHE: int = 64

    @staticmethod
    def snap_26_6(val: float) -> float:
        """Quantizes a pixel value to FreeType 26.6 subpixel grid (1/64 pixel)."""
        return round(val * 64.0) / 64.0

    @classmethod
    def clear_cache(cls) -> None:
        """Clears text extents, GDI font handle, shaped advances, calibration ratio, font identity, and FreeType caches."""
        cls._extent_cache.clear()
        cls._font_cache.clear()
        cls._font_ratio_cache.clear()
        cls._shaped_advances_cache.clear()
        cls._char_layout_cache.clear()
        cls._font_id_cache.clear()
        cls._collision_override_cache.clear()
        with cls._ft_lock:
            cls._ft_face_cache.clear()
        try:
            from infrastructure.font_shaper import clear_cache as clear_shaper_cache

            clear_shaper_cache()
        except Exception:
            pass

    @classmethod
    def invalidate_font_cache(cls) -> None:
        """Invalidates all font metric, shaping, and font identity caches."""
        cls.clear_cache()

    @classmethod
    def set_active_font_id(cls, font_name: str, font_id: str, bold: bool = False, italic: bool = False) -> None:
        """Explicitly binds the active FontIdentity font_id for a family/style, preventing stale cache hits."""
        if not font_name:
            return
        key = (str(font_name).strip().lower(), bool(bold), bool(italic))
        cls._font_id_cache[key] = str(font_id or "")

    @classmethod
    def _get_active_font_id(cls, font_name: str, bold: bool = False, italic: bool = False) -> str:
        """Returns the cached FontIdentity.font_id for (font_name, bold, italic), or empty string if unresolved."""
        key = (str(font_name or "").strip().lower(), bool(bold), bool(italic))
        cached = cls._font_id_cache.get(key)
        if cached is not None:
            return cached
        fid = ""
        try:
            from infrastructure.font_resolver import resolve_font_identity

            ident = resolve_font_identity(font_name, bold=bold, italic=italic)
            if ident is not None:
                fid = ident.font_id
        except Exception:
            fid = ""
        if len(cls._font_id_cache) >= 512:
            cls._font_id_cache.clear()
        cls._font_id_cache[key] = fid
        return fid

    @classmethod
    def _get_gdi_collision_override_face(cls, font_name: str, bold: bool = False, italic: bool = False) -> Optional[Tuple[str, int]]:
        """On Windows, detects when GDI maps a colliding family name to a different binary file than libass/DirectWrite.

        Returns (file_path, face_index) of the libass-aligned winner only when multiple distinct physical fonts
        collide under (font_name, bold, italic) and GDI's loaded SHA-256 differs. Returns None otherwise.
        """
        if platform.system() != "Windows" or not font_name:
            return None
        key = (str(font_name).strip().lower(), bool(bold), bool(italic))
        if key in cls._collision_override_cache:
            return cls._collision_override_cache[key]

        override_target: Optional[Tuple[str, int]] = None
        try:
            from infrastructure.font_resolver import resolve_family_collision

            has_collision, winner = resolve_family_collision(font_name, bold=bold, italic=italic)
            if has_collision and winner is not None and winner.file_path and os.path.isfile(winner.file_path):
                import hashlib

                gdi32 = ctypes.windll.gdi32
                hdc = cls._get_dc()
                hfont, _ = cls._get_scaled_font(font_name, 50.0, bold, italic, False, False)
                old_font = gdi32.SelectObject(hdc, hfont)
                try:
                    size = gdi32.GetFontData(hdc, 0, 0, None, 0)
                    if size != 0xFFFFFFFF and size > 0:
                        buf = (ctypes.c_char * size)()
                        read_b = gdi32.GetFontData(hdc, 0, 0, buf, size)
                        if read_b > 0:
                            gdi_sha = hashlib.sha256(bytes(buf[:read_b])).hexdigest()
                            if gdi_sha != winner.sha256:
                                override_target = (winner.file_path, int(winner.face_index))
                                print(
                                    f"[Pyxis Font Collision Resolved] GDI mapped '{font_name}' "
                                    f"(bold={bool(bold)}, italic={bool(italic)}) to sha256={gdi_sha[:16]}, "
                                    f"overriding with HarfBuzz/FreeType winner font_id={winner.font_id} "
                                    f"face_index={winner.face_index} path='{winner.file_path}'",
                                    flush=True,
                                )
                            else:
                                print(
                                    f"[Pyxis Font Collision Resolved] GDI match confirmed for '{font_name}' "
                                    f"(bold={bool(bold)}, italic={bool(italic)}): font_id={winner.font_id} path='{winner.file_path}'",
                                    flush=True,
                                )
                finally:
                    gdi32.SelectObject(hdc, old_font)
        except Exception:
            override_target = None

        if len(cls._collision_override_cache) >= 512:
            cls._collision_override_cache.clear()
        cls._collision_override_cache[key] = override_target
        return override_target

    @classmethod
    def _get_gdi_collision_override_path(cls, font_name: str, bold: bool = False, italic: bool = False) -> Optional[str]:
        """Returns the overriding font file path on Windows GDI collisions, or None."""
        target = cls._get_gdi_collision_override_face(font_name, bold, italic)
        return target[0] if target is not None else None

    @classmethod
    def _get_usp10(cls):
        """Returns ctypes.windll.usp10 with ScriptPlace argtypes/restype configured once."""
        usp10 = ctypes.windll.usp10
        if not cls._usp10_configured:
            usp10.ScriptPlace.argtypes = [
                wintypes.HDC,
                ctypes.POINTER(ctypes.c_void_p),
                ctypes.POINTER(wintypes.WORD),
                ctypes.c_int,
                ctypes.POINTER(wintypes.WORD),
                ctypes.POINTER(SCRIPT_ANALYSIS),
                ctypes.POINTER(ctypes.c_int),
                ctypes.POINTER(GOFFSET),
                ctypes.POINTER(ABC),
            ]
            usp10.ScriptPlace.restype = ctypes.c_long
            cls._usp10_configured = True
        return usp10

    @classmethod
    def shape_and_place_gdi(cls, hdc: int, text: str, kerning: bool = False) -> Optional[Tuple[List[Dict[str, Any]], bool]]:
        """Executes Uniscribe ScriptItemize -> ScriptShape (and ScriptPlace when kerning=True) on the active HDC.

        Matches libass/Aegisub semantics:
            - kerning=False (ASS default): applies GSUB ligatures via ScriptShape + GetCharWidthI without GPOS kern.
            - kerning=True ([Script Info] Kerning: yes): applies both GSUB ligatures and GPOS kern/mark/mkmk via ScriptPlace.
        """
        c_in_chars = len(text)
        if c_in_chars == 0 or platform.system() != "Windows":
            return None

        try:
            usp10 = cls._get_usp10()
            gdi32 = ctypes.windll.gdi32
            items = (SCRIPT_ITEM * (c_in_chars + 2))()
            c_items = wintypes.INT()
            hr = usp10.ScriptItemize(text, c_in_chars, c_in_chars + 2, None, None, items, ctypes.byref(c_items))
            if hr != 0 or c_items.value <= 0:
                return None

            runs: List[Dict[str, Any]] = []
            has_ligatures = False
            sc = ctypes.c_void_p()
            try:
                for idx in range(c_items.value):
                    sc_pos = items[idx].iCharPos
                    ec_pos = items[idx + 1].iCharPos
                    run_len = ec_pos - sc_pos
                    if run_len <= 0:
                        continue
                    run_text = text[sc_pos:ec_pos]
                    max_glyphs = run_len * 2 + 16
                    glyphs = (wintypes.WORD * max_glyphs)()
                    clusters = (wintypes.WORD * run_len)()
                    vis_attrs = (wintypes.WORD * max_glyphs)()
                    glyph_count = wintypes.INT()

                    hr_shape = usp10.ScriptShape(
                        hdc,
                        ctypes.byref(sc),
                        run_text,
                        run_len,
                        max_glyphs,
                        ctypes.byref(items[idx].a),
                        glyphs,
                        clusters,
                        vis_attrs,
                        ctypes.byref(glyph_count),
                    )
                    if hr_shape != 0 or glyph_count.value <= 0:
                        return None

                    g_cnt = int(glyph_count.value)
                    run_has_liga = g_cnt < run_len or any(
                        clusters[k] == clusters[k + 1] for k in range(run_len - 1)
                    )
                    if run_has_liga:
                        has_ligatures = True

                    advances = (ctypes.c_int * g_cnt)()
                    goffsets = (GOFFSET * g_cnt)()

                    if kerning:
                        abc = ABC()
                        hr_place = usp10.ScriptPlace(
                            hdc,
                            ctypes.byref(sc),
                            glyphs,
                            g_cnt,
                            vis_attrs,
                            ctypes.byref(items[idx].a),
                            advances,
                            goffsets,
                            ctypes.byref(abc),
                        )
                        if hr_place != 0:
                            return None
                    else:
                        gdi32.GetCharWidthI(hdc, glyphs[0], g_cnt, glyphs, advances)

                    runs.append(
                        {
                            "start_pos": sc_pos,
                            "length": run_len,
                            "text": run_text,
                            "glyphs": glyphs,
                            "glyph_count": g_cnt,
                            "clusters": clusters,
                            "advances_64": advances,
                            "goffsets_64": goffsets,
                            "has_ligatures": run_has_liga,
                        }
                    )
            finally:
                usp10.ScriptFreeCache(ctypes.byref(sc))

            if not runs:
                return None
            return runs, has_ligatures
        except Exception:
            return None

    @classmethod
    def _get_dc(cls) -> int:
        """Retrieves or initialises a cached Win32 GDI Device Context handle."""
        if cls._dc_cache is None and platform.system() == "Windows":
            cls._dc_cache = ctypes.windll.gdi32.CreateCompatibleDC(None)
        return cls._dc_cache or 0

    @classmethod
    def _get_scaled_font(cls, font_name: str, font_size: float, bold: bool, italic: bool, underline: bool, strikeout: bool) -> Tuple[int, TEXTMETRICW]:
        """
        Retrieves or creates a 64x sub-pixel scaled Win32 HFONT handle and its TEXTMETRICW structure.

        Args:
            font_name: Font typeface family name.
            font_size: Point size in typographic units.
            bold: True if bold weight (FW_BOLD 700) is enabled.
            italic: True if italic styling is enabled.
            underline: True if underline styling is enabled.
            strikeout: True if strikeout styling is enabled.

        Returns:
            A tuple of (HFONT handle integer, populated TEXTMETRICW structure).
        """
        fs_key = round(float(font_size), 2)
        active_fid = cls._get_active_font_id(font_name, bold, italic)
        key = (str(font_name).lower(), active_fid, fs_key, bool(bold), bool(italic), bool(underline), bool(strikeout))
        if key in cls._font_cache:
            return cls._font_cache[key]

        gdi32 = ctypes.windll.gdi32
        hdc = cls._get_dc()
        FW_BOLD = 700
        FW_NORMAL = 400
        weight = FW_BOLD if bold else FW_NORMAL

        # Exact sub-pixel resolution of 64 sub-units per pixel (26.6 grid identical to FreeType and GDI in font_vector_engine)
        height = abs(int(round(float(font_size) * 64.0)))

        hfont = gdi32.CreateFontW(
            height, 0, 0, 0, weight,
            1 if italic else 0, 1 if underline else 0, 1 if strikeout else 0,
            1, 0, 0, 4, 0, str(font_name)
        )

        old_font = gdi32.SelectObject(hdc, hfont)
        tm = TEXTMETRICW()
        gdi32.GetTextMetricsW(hdc, ctypes.byref(tm))
        gdi32.SelectObject(hdc, old_font)

        if len(cls._font_cache) >= 512:
            for cached_hfont, _ in cls._font_cache.values():
                if cached_hfont:
                    gdi32.DeleteObject(cached_hfont)
            cls._font_cache.clear()

        cls._font_cache[key] = (hfont, tm)
        return hfont, tm

    @classmethod
    def get_text_extents(cls, style: Dict[str, Any], text: str) -> Tuple[float, float, float, float]:
        """Calculates (width, height, descent, extlead) for text according to ASS style.

        Uses a result caching system to avoid re-measuring identical strings/characters.
        Matches FreeType 26.6 sub-pixel format of aegisub.text_extents in C++.

        Args:
            style: ASS style dictionary containing font properties.
            text: Text string to measure.

        Returns:
            Tuple of (width, height, descent, extlead) quantised to 26.6 sub-pixels.
        """
        font_name = str(style.get("fontname") or style.get("Fontname") or "Arial")
        font_size = float(style.get("fontsize") or style.get("Fontsize") or 35.0)
        bold = _to_bool(style.get("bold") if "bold" in style else style.get("Bold"))
        italic = _to_bool(style.get("italic") if "italic" in style else style.get("Italic"))
        underline = _to_bool(style.get("underline") if "underline" in style else style.get("Underline"))
        strikeout = _to_bool(style.get("strikeout") if "strikeout" in style else style.get("StrikeOut"))
        scale_x = float(style.get("scale_x") or style.get("ScaleX") or 100.0)
        spacing = float(style.get("spacing") or style.get("Spacing") or 0.0)
        kerning = _to_bool(style.get("kerning") if "kerning" in style else style.get("Kerning"))

        active_fid = cls._get_active_font_id(font_name, bold, italic)
        cache_key = (font_name.lower(), active_fid, font_size, bold, italic, underline, strikeout, scale_x, spacing, kerning, text)
        if cache_key in cls._extent_cache:
            return cls._extent_cache[cache_key]

        if not text:
            height, descent, extlead = cls.get_font_metrics(style)
            res_empty = (0.0, height, descent, extlead)
            cls._extent_cache[cache_key] = res_empty
            return res_empty

        if platform.system() == "Windows":
            override_target = cls._get_gdi_collision_override_face(font_name, bold, italic)
            if override_target is not None:
                ft_ov = cls._get_text_extents_freetype(
                    text, font_name, font_size, bold, italic, scale_x, spacing,
                    kerning=kerning, font_path_override=override_target[0], face_index_override=override_target[1]
                )
                if ft_ov is not None:
                    cls._extent_cache[cache_key] = ft_ov
                    return ft_ov
            try:
                res = cls._get_text_extents_gdi(text, font_name, font_size, bold, italic, underline, strikeout, scale_x, spacing, kerning=kerning)
                snapped = (cls.snap_26_6(res[0]), cls.snap_26_6(res[1]), cls.snap_26_6(res[2]), cls.snap_26_6(res[3]))
                cls._extent_cache[cache_key] = snapped
                return snapped
            except Exception:
                pass

        res_fb = cls._get_text_extents_fallback(text, font_name, font_size, bold, italic, scale_x, spacing, kerning=kerning)
        snapped_fb = (cls.snap_26_6(res_fb[0]), cls.snap_26_6(res_fb[1]), cls.snap_26_6(res_fb[2]), cls.snap_26_6(res_fb[3]))
        cls._extent_cache[cache_key] = snapped_fb
        return snapped_fb

    @classmethod
    def get_font_metrics(cls, style: Dict[str, Any]) -> Tuple[float, float, float]:
        """
        Calculates (height, descent, extlead) of style with FreeType 26.6 quantization.

        Args:
            style: ASS style dictionary containing typeface attributes.

        Returns:
            Tuple of (height, descent, extlead).
        """
        font_name = str(style.get("fontname") or style.get("Fontname") or "Arial")
        font_size = float(style.get("fontsize") or style.get("Fontsize") or 35.0)
        bold = _to_bool(style.get("bold") if "bold" in style else style.get("Bold"))
        italic = _to_bool(style.get("italic") if "italic" in style else style.get("Italic"))
        underline = _to_bool(style.get("underline") if "underline" in style else style.get("Underline"))
        strikeout = _to_bool(style.get("strikeout") if "strikeout" in style else style.get("StrikeOut"))

        if platform.system() == "Windows":
            override_target = cls._get_gdi_collision_override_face(font_name, bold, italic)
            if override_target is not None:
                ft_ov_m = cls._get_font_metrics_freetype(
                    font_name, font_size, bold, italic,
                    font_path_override=override_target[0], face_index_override=override_target[1]
                )
                if ft_ov_m is not None:
                    return ft_ov_m
            try:
                hfont, tm = cls._get_scaled_font(font_name, font_size, bold, italic, underline, strikeout)
                h = cls.snap_26_6(font_size)
                d = cls.snap_26_6(float(tm.tmDescent) / 64.0)
                e = cls.snap_26_6(float(tm.tmExternalLeading) / 64.0)
                return h, d, e
            except Exception:
                pass

        ft_metrics = cls._get_font_metrics_freetype(font_name, font_size, bold, italic)
        if ft_metrics is not None:
            return ft_metrics

        return cls.snap_26_6(font_size), cls.snap_26_6(font_size * 0.2), 0.0

    @classmethod
    def get_char_widths(cls, style: Dict[str, Any], text: str) -> List[float]:
        """
        Calculates individual character widths quantised to the FreeType 26.6 sub-pixel grid.

        If spacing is zero and text contains OpenType ligatures, projects shaped character
        advances to ensure individual characters align seamlessly with continuous shaped text runs.

        Args:
            style: ASS style dictionary.
            text: Character sequence to measure.

        Returns:
            List of advance widths per glyph.
        """
        if not text:
            return []

        spacing = float(style.get("spacing") or style.get("Spacing") or 0.0)
        if platform.system() == "Windows":
            font_name = str(style.get("fontname") or style.get("Fontname") or "Arial")
            bold = _to_bool(style.get("bold") if "bold" in style else style.get("Bold"))
            italic = _to_bool(style.get("italic") if "italic" in style else style.get("Italic"))
            override_target = cls._get_gdi_collision_override_face(font_name, bold, italic)
            if override_target is not None:
                ft_ov_w = cls._get_char_widths_freetype(
                    style, text, font_path_override=override_target[0], face_index_override=override_target[1]
                )
                if ft_ov_w is not None:
                    return ft_ov_w

        if abs(spacing) < 1e-4 and platform.system() == "Windows" and len(text) > 1:
            try:
                font_name = str(style.get("fontname") or style.get("Fontname") or "Arial")
                font_size = float(style.get("fontsize") or style.get("Fontsize") or 35.0)
                bold = _to_bool(style.get("bold") if "bold" in style else style.get("Bold"))
                italic = _to_bool(style.get("italic") if "italic" in style else style.get("Italic"))
                underline = _to_bool(style.get("underline") if "underline" in style else style.get("Underline"))
                strikeout = _to_bool(style.get("strikeout") if "strikeout" in style else style.get("StrikeOut"))
                kerning = _to_bool(style.get("kerning") if "kerning" in style else style.get("Kerning"))
                advs, has_liga = cls.get_shaped_char_advances(font_name, font_size, bold, italic, underline, strikeout, text, kerning=kerning)
                if (has_liga or kerning) and len(advs) == len(text) and any(a > 0.0 for a in advs):
                    scale_x = float(style.get("scale_x") or style.get("ScaleX") or 100.0)
                    return [cls.snap_26_6(a * (scale_x / 100.0)) for a in advs]
            except Exception:
                pass

        if platform.system() != "Windows":
            ft_widths = cls._get_char_widths_freetype(style, text)
            if ft_widths is not None:
                return ft_widths

        widths = []
        for char in text:
            w, _, _, _ = cls.get_text_extents(style, char)
            widths.append(w)
        return widths

    @classmethod
    def get_char_layout_metrics(cls, style: Dict[str, Any], text: str) -> List[Dict[str, Any]]:
        """
        Calculates individual character layout metrics including isolated width, shaped advance,
        and ligature flags.

        If spacing is zero and text contains OpenType ligatures, accurately partitions cluster
        advances and preserves isolated widths so that characters rendered individually align
        seamlessly with continuous shaped text runs down to sub-pixel precision.

        Args:
            style: ASS style dictionary.
            text: Character sequence to measure.

        Returns:
            List of dictionaries with keys:
                - "advance": float advance width to next character cursor.
                - "isolated_width": float nominal glyph width for isolated centering/bounding.
                - "is_ligature": bool flag indicating ligature participation.
        """
        if not text:
            return []

        font_name = str(style.get("fontname") or style.get("Fontname") or "Arial")
        font_size = float(style.get("fontsize") or style.get("Fontsize") or 35.0)
        bold = _to_bool(style.get("bold") if "bold" in style else style.get("Bold"))
        italic = _to_bool(style.get("italic") if "italic" in style else style.get("Italic"))
        underline = _to_bool(style.get("underline") if "underline" in style else style.get("Underline"))
        strikeout = _to_bool(style.get("strikeout") if "strikeout" in style else style.get("StrikeOut"))
        scale_x = float(style.get("scale_x") or style.get("ScaleX") or 100.0)
        spacing = float(style.get("spacing") or style.get("Spacing") or 0.0)
        kerning = _to_bool(style.get("kerning") if "kerning" in style else style.get("Kerning"))

        active_fid = cls._get_active_font_id(font_name, bold, italic)
        cache_key = (font_name.lower(), active_fid, font_size, bold, italic, underline, strikeout, scale_x, spacing, kerning, text)
        if cache_key in cls._char_layout_cache:
            return cls._char_layout_cache[cache_key]

        cInChars = len(text)
        override_target = cls._get_gdi_collision_override_face(font_name, bold, italic) if platform.system() == "Windows" else None
        if override_target is not None or platform.system() != "Windows":
            ft_layout = cls._get_char_layout_metrics_freetype(
                style,
                text,
                font_path_override=override_target[0] if override_target is not None else None,
                face_index_override=override_target[1] if override_target is not None else None,
            )
            if ft_layout is not None:
                if len(cls._char_layout_cache) >= 1024:
                    cls._char_layout_cache.clear()
                cls._char_layout_cache[cache_key] = ft_layout
                return ft_layout

        if override_target is None and abs(spacing) < 1e-4 and platform.system() == "Windows" and cInChars > 1:
            try:
                gdi32 = ctypes.windll.gdi32
                hdc = cls._get_dc()
                hfont, _ = cls._get_scaled_font(font_name, font_size, bold, italic, underline, strikeout)
                old_font = gdi32.SelectObject(hdc, hfont)
                try:
                    shaped = cls.shape_and_place_gdi(hdc, text, kerning=kerning)
                    if shaped is not None:
                        runs, has_ligatures = shaped
                        if not (has_ligatures or kerning):
                            shaped = None
                    if shaped is not None:
                        runs, _has_ligatures = shaped
                        char_advances = [0.0] * cInChars
                        char_isolated = [0.0] * cInChars
                        is_liga_list = [False] * cInChars

                        for run in runs:
                            sc_pos = run["start_pos"]
                            run_len = run["length"]
                            run_text = run["text"]
                            cl = run["clusters"]
                            advs_64 = run["advances_64"]
                            g_cnt = run["glyph_count"]

                            cluster_chars: Dict[int, List[int]] = {}
                            for c_idx in range(run_len):
                                c_cluster = int(cl[c_idx])
                                cluster_chars.setdefault(c_cluster, []).append(c_idx)

                            for g_idx, c_indices in cluster_chars.items():
                                if g_idx < g_cnt:
                                    w = float(advs_64[g_idx]) / 64.0
                                    if len(c_indices) > 1:
                                        w_isos = []
                                        for ci in c_indices:
                                            sz_i = SIZE()
                                            gdi32.GetTextExtentPoint32W(hdc, run_text[ci], 1, ctypes.byref(sz_i))
                                            w_isos.append(float(sz_i.cx) / 64.0)
                                        w_last = w_isos[-1]
                                        if w >= w_last:
                                            lead_w = w - w_last
                                            sum_lead = sum(w_isos[:-1]) or 1.0
                                            for k in range(len(c_indices) - 1):
                                                ci_k = c_indices[k]
                                                char_advances[sc_pos + ci_k] = lead_w * (w_isos[k] / sum_lead)
                                                char_isolated[sc_pos + ci_k] = w_isos[k]
                                                is_liga_list[sc_pos + ci_k] = True
                                            ci_last = c_indices[-1]
                                            char_advances[sc_pos + ci_last] = w_last
                                            char_isolated[sc_pos + ci_last] = w_last
                                            is_liga_list[sc_pos + ci_last] = True
                                        else:
                                            sum_all = sum(w_isos) or 1.0
                                            for k in range(len(c_indices)):
                                                ci_k = c_indices[k]
                                                char_advances[sc_pos + ci_k] = w * (w_isos[k] / sum_all)
                                                char_isolated[sc_pos + ci_k] = w_isos[k]
                                                is_liga_list[sc_pos + ci_k] = True
                                    else:
                                        ci = c_indices[0]
                                        sz_i = SIZE()
                                        gdi32.GetTextExtentPoint32W(hdc, run_text[ci], 1, ctypes.byref(sz_i))
                                        char_advances[sc_pos + ci] = w
                                        char_isolated[sc_pos + ci] = float(sz_i.cx) / 64.0

                        sc_factor = scale_x / 100.0
                        res = [
                            {
                                "advance": cls.snap_26_6(char_advances[i] * sc_factor),
                                "isolated_width": cls.snap_26_6(char_isolated[i] * sc_factor),
                                "is_ligature": is_liga_list[i],
                            }
                            for i in range(cInChars)
                        ]
                        if len(cls._char_layout_cache) >= 1024:
                            cls._char_layout_cache.clear()
                        cls._char_layout_cache[cache_key] = res
                        return res
                finally:
                    gdi32.SelectObject(hdc, old_font)
            except Exception:
                pass

        widths = cls.get_char_widths(style, text)
        res = [
            {
                "advance": w,
                "isolated_width": w,
                "is_ligature": False
            }
            for w in widths
        ]
        if len(cls._char_layout_cache) >= 1024:
            cls._char_layout_cache.clear()
        cls._char_layout_cache[cache_key] = res
        return res

    @classmethod
    def get_shaped_char_advances(cls, font_name: str, font_size: float, bold: bool, italic: bool,
                                 underline: bool, strikeout: bool, text: str, kerning: bool = False) -> Tuple[List[float], bool]:
        """Calculates character advances accounting for OpenType ligatures (and GPOS kerning when kerning=True)."""
        fs_key = round(float(font_size), 2)
        active_fid = cls._get_active_font_id(font_name, bold, italic)
        cache_key = (str(font_name).lower(), active_fid, fs_key, bool(bold), bool(italic), bool(underline), bool(strikeout), bool(kerning), str(text))
        if cache_key in cls._shaped_advances_cache:
            return cls._shaped_advances_cache[cache_key]

        cInChars = len(text)
        if cInChars == 0 or platform.system() != "Windows":
            return [0.0] * cInChars, False

        try:
            gdi32 = ctypes.windll.gdi32
            hdc = cls._get_dc()
            hfont, _ = cls._get_scaled_font(font_name, font_size, bold, italic, underline, strikeout)
            old_font = gdi32.SelectObject(hdc, hfont)
            try:
                shaped = cls.shape_and_place_gdi(hdc, text, kerning=kerning)
                if shaped is None:
                    return [0.0] * cInChars, False

                runs, has_ligatures = shaped
                char_advances = [0.0] * cInChars

                for run in runs:
                    sc_pos = run["start_pos"]
                    run_len = run["length"]
                    run_text = run["text"]
                    cl = run["clusters"]
                    advs_64 = run["advances_64"]
                    g_cnt = run["glyph_count"]

                    cluster_chars: Dict[int, List[int]] = {}
                    for c_idx in range(run_len):
                        c_cluster = int(cl[c_idx])
                        cluster_chars.setdefault(c_cluster, []).append(c_idx)

                    for g_idx, c_indices in cluster_chars.items():
                        if g_idx < g_cnt:
                            w = float(advs_64[g_idx]) / 64.0
                            if len(c_indices) > 1:
                                w_isos = []
                                for ci in c_indices:
                                    sz_i = SIZE()
                                    gdi32.GetTextExtentPoint32W(hdc, run_text[ci], 1, ctypes.byref(sz_i))
                                    w_isos.append(float(sz_i.cx) / 64.0)
                                w_last = w_isos[-1]
                                if w >= w_last:
                                    lead_w = w - w_last
                                    sum_lead = sum(w_isos[:-1]) or 1.0
                                    for k in range(len(c_indices) - 1):
                                        char_advances[sc_pos + c_indices[k]] = lead_w * (w_isos[k] / sum_lead)
                                    char_advances[sc_pos + c_indices[-1]] = w_last
                                else:
                                    sum_all = sum(w_isos) or 1.0
                                    for k in range(len(c_indices)):
                                        char_advances[sc_pos + c_indices[k]] = w * (w_isos[k] / sum_all)
                            else:
                                char_advances[sc_pos + c_indices[0]] = w
            finally:
                gdi32.SelectObject(hdc, old_font)

            if len(cls._shaped_advances_cache) >= 1024:
                cls._shaped_advances_cache.clear()
            res = (char_advances, has_ligatures)
            cls._shaped_advances_cache[cache_key] = res
            return res
        except Exception:
            pass

        return [0.0] * cInChars, False

    @classmethod
    def _get_text_extents_gdi(cls, text: str, font_name: str, font_size: float, bold: bool, italic: bool,
                              underline: bool, strikeout: bool, scale_x: float, spacing: float,
                              kerning: bool = False) -> Tuple[float, float, float, float]:
        """Measures text extents matching libass/Aegisub: applies GPOS kerning only when kerning=True
        and GSUB ligatures whenever spacing is zero, falling back safely to GetTextExtentPoint32W."""
        gdi32 = ctypes.windll.gdi32
        hdc = cls._get_dc()

        hfont, tm = cls._get_scaled_font(font_name, font_size, bold, italic, underline, strikeout)

        if abs(spacing) < 1e-4 and len(text) > 1:
            try:
                advs, has_liga = cls.get_shaped_char_advances(
                    font_name, font_size, bold, italic, underline, strikeout, text, kerning=kerning
                )
                if (has_liga or kerning) and len(advs) == len(text) and any(a > 0.0 for a in advs):
                    base_w = sum(advs) * (scale_x / 100.0)
                    height = float(font_size)
                    descent = float(tm.tmDescent) / 64.0
                    extlead = float(tm.tmExternalLeading) / 64.0
                    return base_w, height, descent, extlead
            except Exception:
                pass

        old_font = gdi32.SelectObject(hdc, hfont)

        sz = SIZE()
        gdi32.GetTextExtentPoint32W(hdc, text, len(text), ctypes.byref(sz))
        gdi32.SelectObject(hdc, old_font)

        # Direct conversion on 26.6 sub-pixel scale (64x)
        base_w = (float(sz.cx) / 64.0) * (scale_x / 100.0)
        extra_spacing = float(spacing) * max(0, len(text) - 1) * (scale_x / 100.0)
        final_w = base_w + extra_spacing

        height = float(font_size)
        descent = float(tm.tmDescent) / 64.0
        extlead = float(tm.tmExternalLeading) / 64.0

        return final_w, height, descent, extlead

    @classmethod
    def _resolve_font_target(cls, font_name: str, bold: bool = False, italic: bool = False) -> Tuple[Optional[str], int]:
        """Resolves (file_path, face_index) across platforms via font_resolver."""
        try:
            from infrastructure.font_resolver import resolve_font_identity

            ident = resolve_font_identity(font_name, bold=bold, italic=italic)
            if ident is not None and ident.file_path:
                return ident.file_path, int(ident.face_index)
        except Exception:
            pass
        return None, 0

    @classmethod
    def _resolve_font_path(cls, font_name: str, bold: bool = False, italic: bool = False) -> Optional[str]:
        """Resolves local font file path across platforms via font_resolver."""
        path, _face_index = cls._resolve_font_target(font_name, bold=bold, italic=italic)
        return path

    @classmethod
    def _get_freetype_face(cls, font_path: str, font_size: float, face_index: int = 0):
        """Retrieves or opens a cached FreeType Face configured for ASS cell-height 26.6 size."""
        import freetype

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
    def _get_char_layout_metrics_freetype(
        cls,
        style: Dict[str, Any],
        text: str,
        font_path_override: Optional[str] = None,
        face_index_override: Optional[int] = None,
    ) -> Optional[List[Dict[str, Any]]]:
        """Calculates per-character layout metrics using HarfBuzz shaping and FreeType isolated widths."""
        try:
            import freetype
        except ImportError:
            return None

        font_name = str(style.get("fontname") or style.get("Fontname") or "Arial")
        font_size = float(style.get("fontsize") or style.get("Fontsize") or 35.0)
        bold = _to_bool(style.get("bold") if "bold" in style else style.get("Bold"))
        italic = _to_bool(style.get("italic") if "italic" in style else style.get("Italic"))
        scale_x = float(style.get("scale_x") or style.get("ScaleX") or 100.0)
        spacing = float(style.get("spacing") or style.get("Spacing") or 0.0)
        kerning = _to_bool(style.get("kerning") if "kerning" in style else style.get("Kerning"))
        sc_factor = scale_x / 100.0

        if font_path_override:
            path = font_path_override
            face_index = max(0, int(face_index_override or 0))
        else:
            path, face_index = cls._resolve_font_target(font_name, bold, italic)
        if not path:
            return None

        try:
            with cls._ft_lock:
                face = cls._get_freetype_face(path, font_size, face_index=face_index)
                load_flags = freetype.FT_LOAD_NO_HINTING | freetype.FT_LOAD_NO_BITMAP
                iso_widths_64: List[float] = []
                for char in text:
                    face.load_char(char, load_flags)
                    iso_widths_64.append(float(face.glyph.metrics.horiAdvance))

            if abs(spacing) < 1e-4 and len(text) > 1:
                shaped = None
                try:
                    from infrastructure.font_shaper import project_shaped_char_metrics, shape_text_harfbuzz

                    shaped = shape_text_harfbuzz(path, face_index, font_size, text, kerning=kerning)
                except Exception:
                    shaped = None
                if shaped:
                    advs_64, iso_64, is_liga_list, _has_liga = project_shaped_char_metrics(
                        shaped, text, isolated_widths_64=iso_widths_64
                    )
                    return [
                        {
                            "advance": cls.snap_26_6((advs_64[i] / 64.0) * sc_factor),
                            "isolated_width": cls.snap_26_6((iso_64[i] / 64.0) * sc_factor),
                            "is_ligature": is_liga_list[i],
                        }
                        for i in range(len(text))
                    ]

            adv_widths_64 = list(iso_widths_64)
            if kerning and abs(spacing) < 1e-4 and len(text) > 1:
                try:
                    with cls._ft_lock:
                        face = cls._get_freetype_face(path, font_size, face_index=face_index)
                        if bool(getattr(face, "has_kerning", False)):
                            kern_mode = getattr(freetype, "FT_KERNING_UNFITTED", 1)
                            prev_gidx = 0
                            for i, char in enumerate(text):
                                gidx = face.get_char_index(char)
                                if prev_gidx and gidx:
                                    try:
                                        kern = face.get_kerning(prev_gidx, gidx, kern_mode)
                                        adv_widths_64[i - 1] += float(kern.x)
                                    except Exception:
                                        pass
                                prev_gidx = gidx
                except Exception:
                    pass

            return [
                {
                    "advance": cls.snap_26_6((adv_widths_64[i] / 64.0) * sc_factor),
                    "isolated_width": cls.snap_26_6((iso_widths_64[i] / 64.0) * sc_factor),
                    "is_ligature": False,
                }
                for i in range(len(text))
            ]
        except Exception:
            return None

    @classmethod
    def _get_char_widths_freetype(
        cls,
        style: Dict[str, Any],
        text: str,
        font_path_override: Optional[str] = None,
        face_index_override: Optional[int] = None,
    ) -> Optional[List[float]]:
        """Measures individual character widths using HarfBuzz shaping (when spacing==0) and FreeType."""
        layout = cls._get_char_layout_metrics_freetype(
            style, text, font_path_override=font_path_override, face_index_override=face_index_override
        )
        if layout is None:
            return None
        return [item["advance"] for item in layout]

    @classmethod
    def _get_font_metrics_freetype(
        cls,
        font_name: str,
        font_size: float,
        bold: bool = False,
        italic: bool = False,
        font_path_override: Optional[str] = None,
        face_index_override: Optional[int] = None,
    ) -> Optional[Tuple[float, float, float]]:
        """Calculates (height, descent, extlead) using FreeType at 26.6 sub-pixel precision."""
        try:
            import freetype  # noqa: F401
        except ImportError:
            return None

        if font_path_override:
            path = font_path_override
            face_index = max(0, int(face_index_override or 0))
        else:
            path, face_index = cls._resolve_font_target(font_name, bold, italic)
        if not path:
            return None

        try:
            with cls._ft_lock:
                _ = cls._get_freetype_face(path, font_size, face_index=face_index)
                _, _asc_ratio, desc_ratio = read_sfnt_ass_metrics(path, face_index=face_index)
                h = cls.snap_26_6(font_size)
                d = cls.snap_26_6(float(font_size) * desc_ratio)
                return h, d, 0.0
        except Exception:
            return None

    @classmethod
    def _get_text_extents_freetype(
        cls,
        text: str,
        font_name: str,
        font_size: float,
        bold: bool = False,
        italic: bool = False,
        scale_x: float = 100.0,
        spacing: float = 0.0,
        kerning: bool = False,
        font_path_override: Optional[str] = None,
        face_index_override: Optional[int] = None,
    ) -> Optional[Tuple[float, float, float, float]]:
        """Measures text extents using HarfBuzz OpenType shaping (when spacing==0) and FreeType metrics."""
        try:
            import freetype
        except ImportError:
            return None

        if font_path_override:
            path = font_path_override
            face_index = max(0, int(face_index_override or 0))
        else:
            path, face_index = cls._resolve_font_target(font_name, bold, italic)
        if not path:
            return None

        try:
            total_advance: Optional[float] = None
            if abs(spacing) < 1e-4 and len(text) > 1:
                try:
                    from infrastructure.font_shaper import shape_text_harfbuzz

                    shaped = shape_text_harfbuzz(path, face_index, font_size, text, kerning=kerning)
                    if shaped:
                        total_advance = sum(float(g["x_advance_64"]) for g in shaped) / 64.0
                except Exception:
                    total_advance = None

            if total_advance is None:
                with cls._ft_lock:
                    face = cls._get_freetype_face(path, font_size, face_index=face_index)
                    load_flags = freetype.FT_LOAD_NO_HINTING | freetype.FT_LOAD_NO_BITMAP
                    use_kern = bool(kerning) and abs(spacing) < 1e-4 and bool(getattr(face, "has_kerning", False))
                    kern_mode = getattr(freetype, "FT_KERNING_UNFITTED", 1)
                    acc = 0.0
                    prev_gidx = 0
                    for char in text:
                        gidx = face.get_char_index(char)
                        if use_kern and prev_gidx and gidx:
                            try:
                                kern = face.get_kerning(prev_gidx, gidx, kern_mode)
                                acc += float(kern.x) / 64.0
                            except Exception:
                                pass
                        face.load_glyph(gidx, load_flags)
                        acc += float(face.glyph.metrics.horiAdvance) / 64.0
                        prev_gidx = gidx
                    total_advance = acc

            base_w = total_advance * (scale_x / 100.0)
            extra_spacing = float(spacing) * max(0, len(text) - 1) * (scale_x / 100.0)
            final_w = base_w + extra_spacing

            _, _asc_ratio, desc_ratio = read_sfnt_ass_metrics(path, face_index=face_index)
            h = cls.snap_26_6(font_size)
            d = cls.snap_26_6(float(font_size) * desc_ratio)
            return cls.snap_26_6(final_w), h, d, 0.0
        except Exception:
            return None

    @classmethod
    def _get_text_extents_fallback(cls, text: str, font_name: str, font_size: float, bold: bool, italic: bool,
                                   scale_x: float, spacing: float, kerning: bool = False) -> Tuple[float, float, float, float]:
        """Fallback measuring text extents via FreeType, PIL ImageFont, or analytical bounding approximations."""
        ft_res = cls._get_text_extents_freetype(text, font_name, font_size, bold, italic, scale_x, spacing, kerning=kerning)
        if ft_res is not None:
            return ft_res

        try:
            from PIL import ImageFont
            font_path = cls._resolve_font_path(font_name, bold, italic) or font_name
            ass_scale = read_sfnt_ass_scale(font_path) if os.path.isfile(str(font_path)) else 1.0
            pil_size = max(1.0, float(font_size) * ass_scale)
            try:
                font = ImageFont.truetype(font_path, pil_size)
            except TypeError:
                font = ImageFont.truetype(font_path, max(1, int(round(pil_size))))
            if hasattr(font, "getlength"):
                base_w = float(font.getlength(text))
            else:
                bbox = font.getbbox(text)
                base_w = float(bbox[2] - bbox[0])
            w = base_w * (scale_x / 100.0) + float(spacing) * max(0, len(text) - 1) * (scale_x / 100.0)
            h = float(font_size)
            return float(w), h, float(h * 0.2), 0.0
        except Exception:
            w = len(text) * font_size * 0.5 * (scale_x / 100.0) + spacing * max(0, len(text) - 1)
            h = float(font_size)
            return float(w), h, float(font_size * 0.2), 0.0
