r"""
Pyxis Nodes Engine - String Template & Expression Evaluator
Modular evaluator for strings, expressions, and composite tags.

Supports:
1. Direct evaluation inside ASS tag parentheses: \pos(syl.center + 10, syl.middle), \frz(j * 15), \t(0, 10f, \fscxy(150))
2. Isolated parenthesized expressions and ternaries: (\blur3 if i == 1 else \blur0), (Colores())
3. Unit shortcuts: 10f (frames to ms), 1.5r (resolution ratio scaling)
4. Composite tag expansion (Dark Tags): \fscxy, \faxy, \frxyz, \xybord, \xyshad, \bs, \134c, \13c, \14c, \34c, \134a, \13a, \14a, \34a
5. Style restoration tags: \fscxy~, \1c~, \134c~, \bs~, etc.
6. Stochastic tags: \1cR(), \frzR(-30, 30), \fscxyR(120, 150), etc.
"""

from __future__ import annotations

import functools
import re
import math
import random
from collections import OrderedDict
from typing import Any, Dict, Optional

_RE_ALPHA_COLOR = re.compile(r'^&?[hH]?([0-9a-fA-F]{2})[0-9a-fA-F]{6}&?$')
_RE_ALPHA_HEX = re.compile(r'^&?[hH]([0-9a-fA-F]{1,2})&?$')
_RE_ALPHA_RAW_HEX = re.compile(r'^[0-9a-fA-F]{1,2}$')
_RE_HEX_3 = re.compile(r'^[0-9a-fA-F]{3}$')
_RE_HEX_6_PREFIX = re.compile(r'^[0-9a-fA-F]{6}')
_RE_HEX_BYTE_PAIRS = re.compile(r'[0-9a-fA-F]{2}')
_RE_HEX_6_ANY = re.compile(r'([0-9a-fA-F]{6})')
_RE_ASS_HEX_LIT = re.compile(r'^&[hH][0-9a-fA-F]+&?$')
_RE_SIMPLE_NUM_LIT = re.compile(r'^[+-]?\d+(?:\.\d+)?$')
_RE_MULTI_C_TAG = re.compile(r'^([1-4]+)c$')
_RE_MULTI_A_TAG = re.compile(r'^([1-4]+)a$')
_RE_CENTER_WORD_CI = re.compile(r'\bcenter\b', re.IGNORECASE)
_RE_CLIP_DRAW_MOVE = re.compile(r'\bm\s+-?\d+')
_RE_HORIZ_WS = re.compile(r'[ \t]+')
_RE_BRACES = re.compile(r'[{}]+')
_RE_STR_PREFIX_QUOTE = re.compile(r'^([rRuUfFbB]{0,2})(["\'])')
_RE_NEWLINE_NAMED_ESC = re.compile(r'^\{[A-Z0-9 -]+\}')
_ASCII_IDENT_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")

_AST_EXPR_CACHE: OrderedDict[str, Any] = OrderedDict()
_MAX_AST_EXPR_CACHE = 2048

def clear_string_eval_cache():
    """Clears cached compiled string evaluation expressions and engine statement/part caches."""
    _AST_EXPR_CACHE.clear()
    _find_matching_paren_end.cache_clear()
    _split_top_level_commas_cached.cache_clear()
    _split_top_level_ternary.cache_clear()
    import sys as _sys
    ne_mod = _sys.modules.get("domain.node_engine") or _sys.modules.get("node_engine")
    if ne_mod is not None:
        for cache_name in ("_DEFVARS_PARSED_CACHE", "_NUMBER_NODE_PARTS_CACHE"):
            cache_obj = getattr(ne_mod, cache_name, None)
            if isinstance(cache_obj, dict):
                cache_obj.clear()
SAFE_EVAL_BUILTINS: Dict[str, Any] = {
    "min": min, "max": max, "abs": abs, "round": round,
    "int": int, "float": float, "pow": pow, "sum": sum,
    "len": len, "str": str, "bool": bool, "range": range,
    "list": list, "dict": dict, "tuple": tuple, "set": set,
    "map": map, "filter": filter, "zip": zip, "enumerate": enumerate,
    "sorted": sorted, "reversed": reversed, "any": any, "all": all,
    "chr": chr, "ord": ord, "hex": hex, "bin": bin, "oct": oct, "repr": repr,
    "true": True, "false": False, "null": None, "nil": None,
}
_STATIC_STRING_GLOBALS: Optional[Dict[str, Any]] = None


def _get_eval_globals() -> Dict[str, Any]:
    """
    Constructs and caches the secure global execution environment for string template evaluation.

    Provides a sandboxed namespace containing:
    1. Pure Python builtins (SAFE_EVAL_BUILTINS) and math utilities.
    2. ASS color and alpha generators and sanitizers (ass_color, ass_alpha, random_color, random_alpha).
    3. Kinematics, trajectory, and deformation helpers (move_tag, move_text).
    4. Stochastic and deterministic PRNG generators (R, Rs, Rc, Rd, Rm, Rstep, R2d, Rbool, Rcolor, etc.).
    5. Canonical ASS tag wrappers and easing curves (_pyxis_pos, _pyxis_move, ease_in, sine_wave, etc.).
    6. Acoustic telemetry and FFT functions (audio_rms, audio_peak, audio_band, audio_fft).
    7. Geometric shape presets catalog (shape.*, resolve_shape).

    Returns:
        Dict[str, Any]: Static immutable shared dictionary reused across successive evaluations.
    """
    global _STATIC_STRING_GLOBALS
    if _STATIC_STRING_GLOBALS is not None:
        return _STATIC_STRING_GLOBALS

    import math
    g: Dict[str, Any] = {"math": math, "__builtins__": SAFE_EVAL_BUILTINS}
    for k, v in SAFE_EVAL_BUILTINS.items():
        g[k] = v
    for fn in ("sin", "cos", "tan", "sqrt", "ceil", "floor", "atan2", "degrees", "radians", "hypot", "log", "exp", "pi"):
        if hasattr(math, fn):
            g[fn] = getattr(math, fn)

    def ass_color(r: int, g: int, b: int) -> str:
        r_c = max(0, min(255, int(r)))
        g_c = max(0, min(255, int(g)))
        b_c = max(0, min(255, int(b)))
        return f"&H{b_c:02X}{g_c:02X}{r_c:02X}&"

    def ass_alpha(a: Any) -> str:
        return _format_ass_alpha(a)

    def random_color() -> str:
        return f"&H{random.randint(0, 255):02X}{random.randint(0, 255):02X}{random.randint(0, 255):02X}&"

    def random_alpha() -> str:
        return f"&H{random.randint(0, 255):02X}&"

    def clamp(val: float, min_val: float, max_val: float) -> float:
        return max(min_val, min(max_val, val))

    g["ass_color"] = ass_color
    g["ass_alpha"] = ass_alpha
    g["color_random"] = random_color
    g["random_color"] = random_color
    g["alpha_random"] = random_alpha
    g["random_alpha"] = random_alpha
    g["clamp"] = clamp

    try:
        from domain.nodes.tag_nodes import move_tag_node
        from domain.nodes.text_nodes import move_text_node
        g["move_tag"] = move_tag_node
        g["move_text"] = move_text_node
    except ImportError:
        pass

    try:
        from domain.nodes.math_nodes import math_random_master, PyxisByDispatcher
        g["math_random_master"] = math_random_master
        g["PyxisByDispatcher"] = PyxisByDispatcher
        g["R"] = math_random_master
        g["Rs"] = math_random_master
        g["Rc"] = math_random_master
        g["Rd"] = math_random_master
        g["Rm"] = math_random_master
        g["Rds"] = math_random_master
        g["Rcs"] = math_random_master
        g["Rms"] = math_random_master
        g["Rr"] = math_random_master
        g["Rstep"] = math_random_master
        g["R2d"] = math_random_master
        g["Rbool"] = math_random_master
        g["Rcolor"] = math_random_master
        g["Re"] = math_random_master
        g["Rfake"] = math_random_master
        g["rand"] = math_random_master
    except ImportError:
        def simple_r(min_v=0, max_v=100, step=1):
            return random.randint(int(min_v), int(max_v))
        g["R"] = simple_r
        g["Rs"] = simple_r
        g["Rc"] = simple_r
        g["rand"] = simple_r

    try:
        from domain.nodes.code_nodes import (
            _pyxis_pos, _pyxis_move, _pyxis_org, _pyxis_fad, _pyxis_fade,
            _pyxis_clip, _pyxis_iclip, _pyxis_c1, _pyxis_c2, _pyxis_c3, _pyxis_c4,
            _pyxis_a1, _pyxis_a2, _pyxis_a3, _pyxis_a4, _pyxis_alpha, _pyxis_trans,
            _pyxis_fscx, _pyxis_fscy, _pyxis_fscxy, _pyxis_frz, _pyxis_frx, _pyxis_fry,
            _pyxis_fax, _pyxis_fay, _pyxis_bord, _pyxis_shad, _pyxis_blur, _pyxis_an,
            _pyxis_ass_color, _pyxis_ass_alpha, _pyxis_random_color, _pyxis_random_alpha,
            _pyxis_clamp, _pyxis_lerp, _pyxis_map_range, _pyxis_ease_in, _pyxis_ease_out,
            _pyxis_ease_in_out, _pyxis_cubic_in, _pyxis_cubic_out, _pyxis_elastic,
            _pyxis_bounce, _pyxis_back, _pyxis_sine_wave, _pyxis_square_wave,
            _pyxis_triangle_wave, _pyxis_sawtooth_wave, _pyxis_polar, _pyxis_bezier,
            _pyxis_ipol, _pyxis_time_to_frame, _pyxis_duration, _pyxis_parse_ass_time,
            _pyxis_format_ass_time, _pyxis_strip_tags, _pyxis_kana
        )
        g.update({
            "pos": _pyxis_pos, "move": _pyxis_move, "org": _pyxis_org, "fad": _pyxis_fad, "fade": _pyxis_fade,
            "clip": _pyxis_clip, "iclip": _pyxis_iclip, "c1": _pyxis_c1, "c2": _pyxis_c2, "c3": _pyxis_c3, "c4": _pyxis_c4,
            "color_1": _pyxis_c1, "color_2": _pyxis_c2, "color_3": _pyxis_c3, "color_4": _pyxis_c4,
            "a1": _pyxis_a1, "a2": _pyxis_a2, "a3": _pyxis_a3, "a4": _pyxis_a4, "alpha": _pyxis_alpha,
            "trans": _pyxis_trans, "fscx": _pyxis_fscx, "fscy": _pyxis_fscy, "fscxy": _pyxis_fscxy,
            "frz": _pyxis_frz, "frx": _pyxis_frx, "fry": _pyxis_fry, "fax": _pyxis_fax, "fay": _pyxis_fay,
            "bord": _pyxis_bord, "shad": _pyxis_shad, "blur": _pyxis_blur, "an": _pyxis_an,
            "ass_color": _pyxis_ass_color, "ass_alpha": _pyxis_ass_alpha,
            "random_color": _pyxis_random_color, "random_alpha": _pyxis_random_alpha,
            "clamp": _pyxis_clamp, "lerp": _pyxis_lerp, "map_range": _pyxis_map_range, "map_value": _pyxis_map_range,
            "ease_in": _pyxis_ease_in, "ease_out": _pyxis_ease_out, "ease_in_out": _pyxis_ease_in_out,
            "cubic_in": _pyxis_cubic_in, "cubic_out": _pyxis_cubic_out, "elastic": _pyxis_elastic,
            "bounce": _pyxis_bounce, "back": _pyxis_back,
            "sine_wave": _pyxis_sine_wave, "square_wave": _pyxis_square_wave,
            "triangle_wave": _pyxis_triangle_wave, "sawtooth_wave": _pyxis_sawtooth_wave,
            "polar": _pyxis_polar, "bezier": _pyxis_bezier, "ipol": _pyxis_ipol,
            "time_to_frame": _pyxis_time_to_frame, "duration": _pyxis_duration,
            "parse_ass_time": _pyxis_parse_ass_time, "format_ass_time": _pyxis_format_ass_time,
            "strip_tags": _pyxis_strip_tags, "kana": _pyxis_kana
        })
    except ImportError:
        pass

    try:
        from domain.nodes.audio_nodes import audio_rms, audio_peak, audio_band, audio_fft
        g["audio_rms"] = audio_rms
        g["audio_peak"] = audio_peak
        g["audio_band"] = audio_band
        g["audio_fft"] = audio_fft
    except ImportError:
        pass

    try:
        from domain.node_engine import ShapePresetsNamespace
        g["shape"] = ShapePresetsNamespace()
    except ImportError:
        pass

    try:
        from domain.nodes.shape_nodes import resolve_shape_value
        g.update({
            "resolve_shape": lambda name, ctx=None: resolve_shape_value(name, ctx),
        })
    except ImportError:
        pass

    try:
        from registry import NODE_REGISTRY
        for fn_name, fn in NODE_REGISTRY.items():
            g.setdefault(fn_name, fn)
    except ImportError:
        pass

    _STATIC_STRING_GLOBALS = g
    return _STATIC_STRING_GLOBALS


def _format_ass_alpha(val: Any) -> str:
    """
    Formats an alpha value into canonical ASS alpha hex &HXX& (00 to FF).

    Supports multiple input representations:
    - Integers and floats (0 to 255), rounded and clamped.
    - Full color hex strings (&HAABBGGRR& or AABBGGRR), extracting the alpha byte AA.
    - Short hex strings (&HAA& or HAA).
    - Decimal string representations.

    Args:
        val: Source alpha value (numeric or string).

    Returns:
        str: Canonical '&HXX&' formatted string (uppercase with 2-digit padding). Returns '&H00&' if None or empty.
    """
    if val is None:
        return "&H00&"
    if isinstance(val, (int, float)):
        a_c = max(0, min(255, int(round(float(val)))))
        return f"&H{a_c:02X}&"
    s = str(val).strip()
    if not s:
        return "&H00&"

    m_color = _RE_ALPHA_COLOR.match(s)
    if m_color:
        return f"&H{m_color.group(1).upper()}&"

    m_hex = _RE_ALPHA_HEX.match(s)
    if m_hex:
        return f"&H{m_hex.group(1).upper().zfill(2)}&"

    try:
        f_val = float(s)
        a_c = max(0, min(255, int(round(f_val))))
        return f"&H{a_c:02X}&"
    except ValueError:
        pass

    m_raw_hex = _RE_ALPHA_RAW_HEX.match(s)
    if m_raw_hex:
        return f"&H{m_raw_hex.group(0).upper().zfill(2)}&"

    return s


def _clean_ass_color(col: Any) -> str:
    """
    Normalises and formats any color representation into canonical ASS color hex &HBBGGRR&.

    Accepts:
    - Web hex strings (#RRGGBB or #RGB), transformed to ASS BGR order.
    - Direct integer values (masked with 0xFFFFFF).
    - RGB tuples or lists (r, g, b).
    - Pre-existing ASS hex strings with or without ampersands (&HBBGGRR&).

    Args:
        col: Color representation in numeric, RGB tuple, or text format.

    Returns:
        str: Formatted string strictly matching '&HBBGGRR&' in uppercase BGR order.
    """
    if col is None:
        return "&H00FFFFFF&"
    if isinstance(col, (int, float)):
        return f"&H{int(col) & 0xFFFFFF:06X}&"
    if isinstance(col, (tuple, list)) and len(col) >= 3:
        try:
            from domain.utils import rgb_to_ass_color
            return rgb_to_ass_color(col[0], col[1], col[2])
        except Exception:
            pass
    s = str(col).strip()
    if not s:
        return "&H00FFFFFF&"
    if s.startswith("#"):
        try:
            from domain.utils import parse_color_to_rgb, rgb_to_ass_color
            return rgb_to_ass_color(*parse_color_to_rgb(s))
        except ImportError:
            h = s[1:]
            if len(h) == 3 and _RE_HEX_3.match(h):
                h = "".join(c * 2 for c in h)
            if len(h) >= 6 and _RE_HEX_6_PREFIX.match(h):
                r, g, b = h[0:2], h[2:4], h[4:6]
                return f"&H{b.upper()}{g.upper()}{r.upper()}&"
    if s.isdigit():
        return f"&H{int(s) & 0xFFFFFF:06X}&"
    m = _RE_HEX_BYTE_PAIRS.findall(s)
    if len(m) >= 4:
        return f"&H{''.join(m[-3:]).upper()}&"
    elif len(m) == 3:
        return f"&H{''.join(m).upper()}&"
    m_hex = _RE_HEX_6_ANY.search(s)
    if m_hex:
        return f"&H{m_hex.group(1).upper()}&"
    return s


def _fmt_num(val: Any) -> str:
    """
    Formats integers and floating-point numbers cleanly for ASS tag insertion.

    Serialisation rules:
    - Booleans are converted to '1' or '0'.
    - Integers are represented without decimals ('10').
    - Infinitesimal floats (abs(val) < 1e-9) resulting from IEEE-754 cancellations are snapped to '0'.
    - Floats with integer values are stripped of decimal points ('10.0' -> '10').
    - Floats with fractional parts are formatted up to 4 decimal places in fixed-point decimal notation
      without scientific exponent notation ('10.500' -> '10.5').
    - Negative zeros ('-0') and empty fractional residues are normalised to '0'.

    Args:
        val: Numeric value to format.

    Returns:
        str: Clean string representation optimised for libass rendering.
    """
    if val is None:
        return ""
    if isinstance(val, bool):
        return "1" if val else "0"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        if abs(val) < 1e-9:
            return "0"
        if val.is_integer():
            return str(int(val))
        res = f"{val:.4f}".rstrip('0').rstrip('.')
        return "0" if res in ("", "-0", "-") else res

    s_val = str(val).strip()
    try:
        f = float(s_val)
        if abs(f) < 1e-9:
            return "0"
        if f.is_integer() and '.' not in s_val and 'e' not in s_val.lower():
            return str(int(f))
        res = f"{f:.4f}".rstrip('0').rstrip('.')
        return "0" if res in ("", "-0", "-") else res
    except (ValueError, TypeError):
        pass

    return s_val


_SUBLOOP_KEY_TUPLES = (
    ("s_i", "s_n", "s_max", "slice_i", "slice_n", "slice_max", True),
    ("d_i", "d_n", "d_max", "divide_i", "divide_n", "divide_max", True),
    ("b_i", "b_n", "b_max", "ring_i", "ring_n", "ring_max", False),
    ("a_i", "a_n", "a_max", "array_i", "array_n", "array_max", False),
    ("m_i", "m_n", "m_max", "multi_i", "multi_n", "multi_max", False),
    ("p_i", "p_n", "p_max", "particle_i", "particle_n", "particle_max", False),
    ("tp_i", "tp_n", "tp_max", "text_p_i", "text_p_n", "text_p_max", False),
    ("ip_i", "ip_n", "ip_max", "img_p_i", "img_p_n", "img_p_max", False),
    ("c_i", "c_n", "c_max", "clip_i", "clip_n", "clip_max", False),
    ("an_i", "an_n", "an_max", "anim_i", "anim_n", "anim_max", False),
)


_DEFAULT_SUBLOOP_LOCALS: Dict[str, Any] = {"total_pixels": 1, "c_col": 1, "c_row": 1, "an_j": 1}
for _si_k, _sn_k, _sm_k, _li_k, _ln_k, _lm_k, _ in _SUBLOOP_KEY_TUPLES:
    _DEFAULT_SUBLOOP_LOCALS[_si_k] = 1
    _DEFAULT_SUBLOOP_LOCALS[_li_k] = 1
    _DEFAULT_SUBLOOP_LOCALS[_sn_k] = 1
    _DEFAULT_SUBLOOP_LOCALS[_ln_k] = 1
    _DEFAULT_SUBLOOP_LOCALS[_sm_k] = 1
    _DEFAULT_SUBLOOP_LOCALS[_lm_k] = 1
for _k_alias in ("order", "style", "actor", "effect", "layer"):
    _DEFAULT_SUBLOOP_LOCALS[_k_alias] = _k_alias

_CACHED_PROXY_TYPES: Optional[tuple] = None


def _get_eval_proxy_types():
    """Lazily resolves and caches proxy wrapper classes to avoid repeated imports in hot paths."""
    global _CACHED_PROXY_TYPES
    if _CACHED_PROXY_TYPES is not None:
        return _CACHED_PROXY_TYPES

    try:
        from domain.node_engine import AttrDict, FxContext
    except ImportError:
        class AttrDict(dict):
            def __getattr__(self, name):
                if name in self:
                    val = self[name]
                    return AttrDict(val) if isinstance(val, dict) else val
                raise AttributeError(f"'dict' object has no attribute '{name}'")
            def __setattr__(self, name, value):
                self[name] = value
        class FxContext:
            def __init__(self, ctx): self._ctx = ctx
            def __getattr__(self, name): return self._ctx.get(name, 0.0)

    try:
        from domain.models import AdjacentUnitProxy
    except Exception:
        AdjacentUnitProxy = None

    try:
        from domain.models import InkNamespace
    except Exception:
        InkNamespace = None

    _CACHED_PROXY_TYPES = (AttrDict, FxContext, AdjacentUnitProxy, InkNamespace)
    return _CACHED_PROXY_TYPES


def _build_context_eval_helpers(context: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    eval_globals = _get_eval_globals()
    helpers: Dict[str, Any] = {}
    helpers["audio_rms"] = lambda *args, **kwargs: eval_globals.get("audio_rms", lambda *a, **kw: 0.0)(*args, context=context, **kwargs)
    helpers["audio_peak"] = lambda *args, **kwargs: eval_globals.get("audio_peak", lambda *a, **kw: 0.0)(*args, context=context, **kwargs)
    helpers["audio_band"] = lambda *args, **kwargs: eval_globals.get("audio_band", lambda *a, **kw: 0.0)(*args, context=context, **kwargs)
    helpers["audio_fft"] = lambda *args, **kwargs: eval_globals.get("audio_fft", lambda *a, **kw: 0.0)(*args, context=context, **kwargs)

    by_cls = eval_globals.get("PyxisByDispatcher")
    if by_cls:
        helpers["by"] = by_cls(context)

    def _make_eval_rnd_caller(mode_name, default_step=None):
        def _caller(*args, **kwargs):
            by_val = kwargs.get("by", kwargs.get("iter", kwargs.get("iterator", None)))
            if len(args) == 0:
                mn = kwargs.get("min_val", kwargs.get("min", None))
                mx = kwargs.get("max_val", kwargs.get("max", None))
                st = kwargs.get("step", default_step)
            elif len(args) == 1:
                mn = args[0]
                mx = None
                st = kwargs.get("step", default_step)
            elif len(args) == 2:
                mn = args[0]
                mx = args[1]
                st = kwargs.get("step", default_step)
            else:
                mn = args[0]
                mx = args[1]
                st = args[2]
            fn = eval_globals.get("math_random_master", eval_globals.get(mode_name, eval_globals.get("R")))
            if callable(fn):
                clean_kwargs = {k: v for k, v in kwargs.items() if k not in ("min_val", "min", "max_val", "max", "step", "by", "iter", "iterator")}
                return fn(context, mode=mode_name, min_val=mn, max_val=mx, step=st, by=by_val, **clean_kwargs)
            return 0
        return _caller

    helpers["R"] = _make_eval_rnd_caller("R", 1.0)
    helpers["Rs"] = _make_eval_rnd_caller("Rs", 1.0)
    helpers["Rc"] = _make_eval_rnd_caller("Rc", 0.01)
    helpers["Rd"] = _make_eval_rnd_caller("Rd", 0.1)
    helpers["Rm"] = _make_eval_rnd_caller("Rm", 0.001)
    helpers["Rds"] = _make_eval_rnd_caller("Rds", 0.1)
    helpers["Rcs"] = _make_eval_rnd_caller("Rcs", 0.01)
    helpers["Rms"] = _make_eval_rnd_caller("Rms", 0.001)
    helpers["Rr"] = _make_eval_rnd_caller("Rr", 1.0)
    helpers["Rstep"] = _make_eval_rnd_caller("Rstep", 45.0)
    helpers["R2d"] = _make_eval_rnd_caller("R2d", 1.0)
    helpers["Rbool"] = lambda prob=50.0, **kwargs: eval_globals.get("math_random_master", lambda *a, **kw: True)(context, mode="Rbool", min_val=prob, **kwargs)
    helpers["Rcolor"] = lambda c1="#FFFFFF", c2="#000000", **kwargs: eval_globals.get("math_random_master", lambda *a, **kw: "#FFFFFF")(context, mode="Rcolor", min_val=c1, max_val=c2, **kwargs)
    helpers["Re"] = lambda *args, options="", **kwargs: eval_globals.get("math_random_master", lambda *a, **kw: "")(context, mode="Re", options=(list(args) if len(args) > 1 else (args[0] if len(args) == 1 else options)), **kwargs)
    helpers["Rfake"] = lambda *args, **kwargs: eval_globals.get("math_random_master", lambda *a, **kw: 0)(context, mode="Rfake", *args, **kwargs)
    helpers["rand"] = helpers["R"]

    if isinstance(context, dict) and callable(context.get("remember")) and callable(context.get("recall")):
        helpers["remember"] = context["remember"]
        helpers["recall"] = context["recall"]
    else:
        target_ctx = context if isinstance(context, dict) else {}
        mem_store = target_ctx.get("_memory")
        if not isinstance(mem_store, dict):
            mem_store = target_ctx.get("memory")
        if not isinstance(mem_store, dict):
            mem_store = {}
        target_ctx["_memory"] = mem_store
        target_ctx["memory"] = mem_store

        def _remember(key, val, cond=True):
            if cond:
                mem_store[str(key)] = val
            return val

        def _recall(key, default=""):
            return mem_store.get(str(key), default)

        helpers["remember"] = _remember
        helpers["recall"] = _recall

    try:
        from domain.nodes.code_nodes import PyxisTimeModifier
        from domain.nodes.time_nodes import (
            time_lead_in, time_lead_out, time_middle_1, time_middle_2,
            time_loop_1, time_loop_2, PyxisSyncHelper, calculate_sync_gap
        )
        helpers["time_lead_in"] = lambda delay=40, base=None: time_lead_in(context, delay=delay, base=base)
        helpers["time_lead_out"] = lambda delay=40, base=None: time_lead_out(context, delay=delay, base=base)
        helpers["time_middle_1"] = lambda delay=30, base=None: time_middle_1(context, delay=delay, base=base)
        helpers["time_middle_2"] = lambda delay=30, base=None: time_middle_2(context, delay=delay, base=base)
        helpers["time_loop_1"] = lambda delay=30, mode="leadin", base=None: time_loop_1(context, delay=delay, mode=mode, base=base)
        helpers["time_loop_2"] = lambda delay=30, mode="leadin", base=None: time_loop_2(context, delay=delay, mode=mode, base=base)

        helpers["li"] = PyxisTimeModifier(time_lead_in, context, default_delay=40.0)
        helpers["lo"] = PyxisTimeModifier(time_lead_out, context, default_delay=40.0)
        helpers["m1"] = PyxisTimeModifier(time_middle_1, context, default_delay=30.0)
        helpers["m2"] = PyxisTimeModifier(time_middle_2, context, default_delay=30.0)
        helpers["l1"] = PyxisTimeModifier(time_loop_1, context, default_delay=30.0, mode="leadin")
        helpers["l2"] = PyxisTimeModifier(time_loop_2, context, default_delay=30.0, mode="leadin")

        helpers["sync"] = PyxisSyncHelper(context)
        helpers["calculate_sync_gap"] = lambda *args, **kwargs: calculate_sync_gap(context, *args, **kwargs)
    except Exception:
        pass

    return helpers


def _prepare_eval_locals(context: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Constructs and populates the local evaluation dictionary with DAG runtime context.

    Binds all canonical context entities, proxies, and iterator namespaces:
    1. Hierarchical text entities: 'syl', 'char', 'word', 'line'/'l' (wrapped in AttrDict for dot-access).
    2. Loop counters and bounds: 'j' (default 1), 'maxj'/'maxloop' (default fx_n or 1).
    3. Multidimensional subloop iterators: 's_i'/'slice_i', 'd_i'/'divide_i', 'b_i'/'ring_i',
       'a_i'/'array_i', 'm_i'/'multi_i', 'p_i'/'particle_i', 'tp_i'/'text_p_i', 'ip_i'/'img_p_i',
       'c_i'/'clip_i', 'an_i'/'anim_i', and their respective '*_n' and '*_max' counts.
    4. Relative relational proxies: 'prev' and 'next' (wrapped in AdjacentUnitProxy), with boolean flags
       'is_first', 'is_last', 'has_prev', 'has_next'.
    5. Vector ink metrics: 'ink' (bound to InkNamespace).
    6. Particle and transformation state: 'fx' (bound to FxContext).
    7. Persistent cross-iteration memory: 'remember(key, val, cond)' and 'recall(key, default)'.
    8. Dynamic time modifiers: 'li', 'lo', 'm1', 'm2', 'l1', 'l2' (PyxisTimeModifier).
    9. Inter-line synchronisation helper: 'sync' (PyxisSyncHelper) and 'calculate_sync_gap'.
    10. Stochastic dispatchers: 'by' (PyxisByDispatcher) and iterator-coupled PRNG callers ('R', 'Rs', 'Rc', etc.).

    Args:
        context: Raw runtime dictionary supplied by the active DAG graph iteration.

    Returns:
        Dict[str, Any]: Fully initialised locals dictionary ready for AST evaluation.
    """
    AttrDict, FxContext, AdjacentUnitProxy, InkNamespace = _get_eval_proxy_types()

    if isinstance(context, dict):
        ctx_id = id(context)
        ctx_get = context.get
        helpers = ctx_get("_eval_helpers_cache")
        if helpers is None or ctx_get("_eval_helpers_cache_ctx_id") != ctx_id:
            helpers = _build_context_eval_helpers(context)
            context["_eval_helpers_cache"] = helpers
            context["_eval_helpers_cache_ctx_id"] = ctx_id
        has_fx_keys = ("fx_i" in context or "fx_n" in context or "fx_i" in helpers or "fx_n" in helpers)
        if has_fx_keys:
            eval_locals: Dict[str, Any] = dict(context)
        else:
            eval_locals = dict(_DEFAULT_SUBLOOP_LOCALS)
            eval_locals.update(context)
        for k, v in context.items():
            if type(v) is dict and (not isinstance(k, str) or not k.startswith('_')):
                eval_locals[k] = AttrDict(v)
        eval_locals.update(helpers)
    else:
        helpers = _build_context_eval_helpers(None)
        has_fx_keys = ("fx_i" in helpers or "fx_n" in helpers)
        if has_fx_keys:
            eval_locals = dict(helpers)
        else:
            eval_locals = dict(_DEFAULT_SUBLOOP_LOCALS)
            eval_locals.update(helpers)

    eval_locals["context"] = eval_locals
    el_get = eval_locals.get

    unit_obj = el_get("active_unit")
    if unit_obj:
        if "syl" not in eval_locals or eval_locals["syl"] is None or isinstance(eval_locals["syl"], int):
            syl_candidate = getattr(unit_obj, "_syl_obj", None)
            if syl_candidate is not None and not isinstance(syl_candidate, int):
                eval_locals["syl"] = syl_candidate
            else:
                eval_locals["syl"] = unit_obj
        if "char" not in eval_locals and getattr(unit_obj, "char", None) is not None:
            eval_locals["char"] = getattr(unit_obj, "char")
        if "word" not in eval_locals and getattr(unit_obj, "word", None) is not None:
            eval_locals["word"] = getattr(unit_obj, "word")
        if "line" not in eval_locals and hasattr(unit_obj, "line") and unit_obj.line:
            eval_locals["line"] = unit_obj.line

    if "line" in eval_locals and eval_locals["line"] is not None:
        if "l" not in eval_locals:
            eval_locals["l"] = eval_locals["line"]
    elif "l" in eval_locals and eval_locals["l"] is not None:
        if "line" not in eval_locals:
            eval_locals["line"] = eval_locals["l"]

    val_max_j = el_get("maxj", el_get("fx_n", 1))
    eval_locals["maxj"] = val_max_j
    if "maxloop" not in eval_locals:
        eval_locals["maxloop"] = val_max_j
    if "j" not in eval_locals:
        eval_locals["j"] = eval_locals["fx_i"] if "fx_i" in eval_locals else 1

    if has_fx_keys:
        _fx_i_def = el_get("fx_i", 1)
        _fx_n_def = el_get("fx_n", el_get("maxloop", 1))
        el_setdefault = eval_locals.setdefault
        for si_k, sn_k, sm_k, li_k, ln_k, lm_k, has_fx in _SUBLOOP_KEY_TUPLES:
            i_val_p = el_get(si_k, el_get(li_k, _fx_i_def if has_fx and "fx_i" in eval_locals else 1))
            n_val_p = el_get(sn_k, el_get(ln_k, _fx_n_def if has_fx and "fx_n" in eval_locals else 1))
            m_val_p = el_get(sm_k, el_get(lm_k, n_val_p))
            el_setdefault(si_k, i_val_p)
            el_setdefault(li_k, i_val_p)
            el_setdefault(sn_k, n_val_p)
            el_setdefault(ln_k, n_val_p)
            el_setdefault(sm_k, m_val_p)
            el_setdefault(lm_k, m_val_p)
        el_setdefault("total_pixels", el_get("ip_n", 1))
        el_setdefault("c_col", 1)
        el_setdefault("c_row", 1)
        el_setdefault("an_j", el_get("an_i", 1))
        for k_alias in ("order", "style", "actor", "effect", "layer"):
            el_setdefault(k_alias, k_alias)
    else:
        if "an_i" in eval_locals:
            eval_locals["an_j"] = eval_locals["an_i"]
        if "ip_n" in eval_locals:
            eval_locals["total_pixels"] = eval_locals["ip_n"]

    active_unit = unit_obj or eval_locals.get("syl") or eval_locals.get("char") or eval_locals.get("word")
    raw_prev = getattr(active_unit, "prev", None) if active_unit is not None and hasattr(active_unit, "prev") else eval_locals.get("prev")
    raw_next = getattr(active_unit, "next", None) if active_unit is not None and hasattr(active_unit, "next") else eval_locals.get("next")
    i_val = int(eval_locals.get("i", getattr(active_unit, "i", 1) if active_unit is not None else 1))
    n_val = int(eval_locals.get("n", getattr(active_unit, "n", 1) if active_unit is not None else 1))

    if AdjacentUnitProxy is not None:
        adj_key = (raw_prev, raw_next, i_val, n_val)
        cached_adj = helpers.get("_adj_cache") if isinstance(helpers, dict) else None
        if cached_adj is not None and cached_adj[0][0] is raw_prev and cached_adj[0][1] is raw_next and cached_adj[0][2] == i_val and cached_adj[0][3] == n_val:
            prev_proxy, next_proxy, prev_exists, next_exists, is_first_v, is_last_v = cached_adj[1]
        else:
            prev_proxy = AdjacentUnitProxy("prev", raw_prev)
            next_proxy = AdjacentUnitProxy("next", raw_next)
            prev_exists = bool(prev_proxy)
            next_exists = bool(next_proxy)
            is_first_v = (i_val == 1) or (not prev_exists)
            is_last_v = (i_val == n_val) or (not next_exists)
            if isinstance(helpers, dict):
                helpers["_adj_cache"] = (adj_key, (prev_proxy, next_proxy, prev_exists, next_exists, is_first_v, is_last_v))
        eval_locals["prev"] = prev_proxy
        eval_locals["next"] = next_proxy
        eval_locals["is_first"] = is_first_v
        eval_locals["is_last"] = is_last_v
        eval_locals["has_prev"] = prev_exists
        eval_locals["has_next"] = next_exists
    else:
        prev_exists = (raw_prev is not None)
        next_exists = (raw_next is not None)
        eval_locals["prev"] = raw_prev
        eval_locals["next"] = raw_next
        eval_locals["is_first"] = (i_val == 1) or (not prev_exists)
        eval_locals["is_last"] = (i_val == n_val) or (not next_exists)
        eval_locals["has_prev"] = prev_exists
        eval_locals["has_next"] = next_exists

    if InkNamespace is not None:
        eval_locals["ink"] = InkNamespace(eval_locals)
    from domain.source_metadata import get_source_metadata
    _meta_src = get_source_metadata(context)
    eval_locals["meta"] = _meta_src
    if "frame_dur" not in eval_locals:
        eval_locals["frame_dur"] = _meta_src.frame_dur_ms
    if "fd" not in eval_locals:
        eval_locals["fd"] = eval_locals["frame_dur"]

    fx_existing = eval_locals.get("fx")
    if fx_existing is None or not isinstance(fx_existing, FxContext):
        eval_locals["fx"] = FxContext(eval_locals)

    line_item = eval_locals.get("line") or eval_locals.get("l")
    if line_item is not None:
        cached_line_vars = helpers.get("_line_vars_cache") if isinstance(helpers, dict) else None
        if cached_line_vars is not None and cached_line_vars[0] is line_item:
            for f_clean in cached_line_vars[1]:
                if f_clean not in eval_locals:
                    eval_locals[f_clean] = f_clean
        else:
            line_idents = []
            for f_name in ("actor", "effect", "style_name", "style"):
                f_val = getattr(line_item, f_name, None)
                if isinstance(f_val, str) and f_val:
                    f_clean = f_val.strip()
                    if f_clean.isidentifier():
                        line_idents.append(f_clean)
                        if f_clean not in eval_locals:
                            eval_locals[f_clean] = f_clean
            if isinstance(helpers, dict):
                helpers["_line_vars_cache"] = (line_item, tuple(line_idents))

    sub_vars = context.get("_subtitle_line_vars") if isinstance(context, dict) else None
    if isinstance(sub_vars, (set, list, dict)):
        for s_var in sub_vars:
            if isinstance(s_var, str) and s_var.isidentifier():
                if s_var not in eval_locals:
                    eval_locals[s_var] = s_var

    return eval_locals


def _transform_outside_quotes(expr_str: str, transform_fn) -> str:
    """Applies transform_fn only to segments of expr_str outside single or double quotes."""
    if not expr_str or ('"' not in expr_str and "'" not in expr_str):
        return transform_fn(expr_str)
    out = []
    n = len(expr_str)
    i = 0
    seg_start = 0
    in_quote = None
    while i < n:
        ch = expr_str[i]
        if in_quote:
            if ch == '\\' and i + 1 < n:
                i += 2
                continue
            elif ch == in_quote:
                out.append(expr_str[seg_start : i + 1])
                in_quote = None
                seg_start = i + 1
        elif ch in ('"', "'"):
            if i > seg_start:
                out.append(transform_fn(expr_str[seg_start:i]))
            in_quote = ch
            seg_start = i
        i += 1
    if seg_start < n:
        if in_quote:
            out.append(expr_str[seg_start:])
        else:
            out.append(transform_fn(expr_str[seg_start:]))
    return "".join(out)


_HEX_CHARS = frozenset("0123456789abcdefABCDEF")
_VALID_STR_PREFIXES = frozenset(("r", "u", "f", "b", "rf", "fr", "rb", "br"))
_RE_ASS_LITERAL_CONTEXT = re.compile(
    r'\\(?:t\(|te\(|ts\(|tc\(|tw\(|[1-4]?[ca]|f[a-zA-Z]|b(?:ord|lur|e|[0-9])|'
    r'a[ln]|p(?:os|[0-9])|m(?:ove|[0-9])|org\(|clip|iclip|fad|shad|xshad|yshad|'
    r'xbord|ybord|k[fo]?|q[0-3]|r(?![a-zA-Z0-9_])|s[01]|i[01]|u[01]|N)'
)
_RE_ASS_UNQUOTED_TAG = re.compile(r'(?:^|[\s\)\}])\\(?:[0-9]+[ca]|[a-zA-Z]+)')


def protect_ass_backslashes_in_quotes(expr_str: str) -> str:
    """
    Preserves ASS override backslashes inside non-raw Python string literals.

    Converts single backslashes that would trigger Python control escapes
    (such as '\\t', '\\f', '\\4', '\\b', '\\a', '\\r', '\\N', '\\x', '\\u')
    into literal doubled backslashes while preserving already-escaped pairs ('\\\\'),
    escaped closing quotes ('\\"' / "\\'"), valid hex/unicode escapes, and raw literals.
    Idempotent across repeated passes.

    Args:
        expr_str: Expression string potentially containing quoted ASS tag literals.

    Returns:
        str: Normalized expression string safe for Python AST compilation and eval.
    """
    if not expr_str or '\\' not in expr_str or ('"' not in expr_str and "'" not in expr_str):
        return expr_str

    out: list[str] = []
    n = len(expr_str)
    i = 0
    while i < n:
        prefix = ""
        q_idx = -1
        is_boundary = i == 0 or not (expr_str[i - 1].isalnum() or expr_str[i - 1] == '_')

        if is_boundary:
            if (
                i + 2 < n
                and expr_str[i : i + 2].lower() in _VALID_STR_PREFIXES
                and expr_str[i + 2] in ('"', "'")
            ):
                prefix = expr_str[i : i + 2]
                q_idx = i + 2
            elif (
                i + 1 < n
                and expr_str[i].lower() in ('r', 'u', 'f', 'b')
                and expr_str[i + 1] in ('"', "'")
            ):
                prefix = expr_str[i]
                q_idx = i + 1
            elif expr_str[i] in ('"', "'"):
                q_idx = i
        elif expr_str[i] in ('"', "'"):
            q_idx = i

        if q_idx == -1:
            out.append(expr_str[i])
            i += 1
            continue

        q_char = expr_str[q_idx]
        if expr_str[q_idx : q_idx + 3] == q_char * 3:
            delim = q_char * 3
            delim_len = 3
        else:
            delim = q_char
            delim_len = 1

        j = q_idx + delim_len
        body_end = -1
        end_idx = -1
        while j < n:
            ch = expr_str[j]
            if ch == '\\' and j + 1 < n:
                j += 2
                continue
            if delim_len == 1:
                if ch == q_char:
                    body_end = j
                    end_idx = j
                    break
                j += 1
            else:
                if expr_str[j : j + 3] == delim:
                    body_end = j
                    end_idx = j + 2
                    break
                j += 1

        if body_end == -1:
            out.append(expr_str[i:])
            break

        body = expr_str[q_idx + delim_len : body_end]
        p_low = prefix.lower()
        if 'r' in p_low or '\\' not in body:
            out.append(expr_str[i : end_idx + 1])
            i = end_idx + 1
            continue

        is_fstring = 'f' in p_low
        has_ass_ctx = bool(_RE_ASS_LITERAL_CONTEXT.search(body))
        out_body: list[str] = []
        b_len = len(body)
        bi = 0
        f_brace_depth = 0
        while bi < b_len:
            bch = body[bi]
            if is_fstring:
                if f_brace_depth == 0:
                    if body[bi : bi + 2] in ('{{', '}}'):
                        out_body.append(body[bi : bi + 2])
                        bi += 2
                        continue
                    if bch == '{':
                        f_brace_depth = 1
                        out_body.append(bch)
                        bi += 1
                        continue
                else:
                    if bch == '{':
                        f_brace_depth += 1
                    elif bch == '}':
                        f_brace_depth = max(0, f_brace_depth - 1)
                    out_body.append(bch)
                    bi += 1
                    continue

            if bch == '\\':
                if bi + 1 >= b_len:
                    out_body.append('\\')
                    bi += 1
                    continue
                nxt = body[bi + 1]
                if nxt == '\\':
                    out_body.append('\\\\')
                    bi += 2
                elif nxt == q_char:
                    out_body.append('\\' + nxt)
                    bi += 2
                elif nxt == 'n' and not has_ass_ctx:
                    out_body.append('\\n')
                    bi += 2
                elif nxt == 'x' and bi + 3 < b_len and all(c in _HEX_CHARS for c in body[bi + 2 : bi + 4]):
                    out_body.append(body[bi : bi + 4])
                    bi += 4
                elif nxt == 'u' and bi + 5 < b_len and all(c in _HEX_CHARS for c in body[bi + 2 : bi + 6]):
                    out_body.append(body[bi : bi + 6])
                    bi += 6
                elif nxt == 'U' and bi + 9 < b_len and all(c in _HEX_CHARS for c in body[bi + 2 : bi + 10]):
                    out_body.append(body[bi : bi + 10])
                    bi += 10
                elif nxt == 'N' and not is_fstring and _RE_NEWLINE_NAMED_ESC.match(body[bi + 2 :]):
                    out_body.append('\\N')
                    bi += 2
                else:
                    out_body.append('\\\\' + nxt)
                    bi += 2
                continue

            out_body.append(bch)
            bi += 1

        out.append(prefix + delim + "".join(out_body) + delim)
        i = end_idx + 1

    return "".join(out)


@functools.lru_cache(maxsize=4096)
def _find_matching_paren_end(s: str, open_idx: int) -> int:
    """Returns index of matching ')' for '(' at open_idx, respecting nested delimiters and quotes, or -1."""
    n = len(s)
    d_paren = 0
    d_bracket = 0
    d_brace = 0
    in_q = None
    i = open_idx
    while i < n:
        ch = s[i]
        if in_q:
            if ch == '\\' and i + 1 < n:
                i += 2
                continue
            if ch == in_q:
                in_q = None
        elif ch in ('"', "'"):
            in_q = ch
        elif ch == '(':
            d_paren += 1
        elif ch == ')':
            d_paren -= 1
            if d_paren == 0 and d_bracket == 0 and d_brace == 0:
                return i
        elif ch == '[':
            d_bracket += 1
        elif ch == ']':
            d_bracket = max(0, d_bracket - 1)
        elif ch == '{':
            d_brace += 1
        elif ch == '}':
            d_brace = max(0, d_brace - 1)
        i += 1
    return -1


def _strip_outer_parens(s: str) -> str:
    """Repeatedly unwraps enclosing balanced '(' ... ')' pairs around an entire expression."""
    curr = s.strip()
    while len(curr) >= 2 and curr.startswith('(') and curr.endswith(')'):
        if _find_matching_paren_end(curr, 0) == len(curr) - 1:
            curr = curr[1:-1].strip()
        else:
            break
    return curr


def _is_single_quoted_literal(s: str) -> bool:
    """Returns True if stripped string s is strictly a single enclosed Python string literal."""
    c = s.strip()
    if len(c) < 2:
        return False
    m = _RE_STR_PREFIX_QUOTE.match(c)
    if not m:
        return False
    prefix = m.group(1).lower()
    if len(prefix) == 2 and prefix not in _VALID_STR_PREFIXES:
        return False
    q_idx = len(prefix)
    q_char = m.group(2)
    if c[q_idx : q_idx + 3] == q_char * 3 and len(c) >= q_idx + 6:
        delim = q_char * 3
        delim_len = 3
    else:
        delim = q_char
        delim_len = 1

    i = q_idx + delim_len
    n = len(c)
    while i < n:
        ch = c[i]
        if ch == '\\' and i + 1 < n:
            i += 2
            continue
        if delim_len == 1:
            if ch == q_char:
                return i == n - 1
            i += 1
        else:
            if c[i : i + 3] == delim:
                return i + 2 == n - 1
            i += 1
    return False


def _looks_like_ass_tag_expr(s: str) -> bool:
    """Returns True if an unquoted string represents ASS override tags (e.g. '\\t(...)', '\\blur2')."""
    if not s or '\\' not in s:
        return False
    return bool(_RE_ASS_UNQUOTED_TAG.search(s.strip()))


def split_statements_outside_quotes(s: str) -> list[str]:
    """
    Splits multi-line or semicolon-delimited variable assignments strictly outside quotes.

    Allows multi-line parenthesized/bracketed/braced expressions across newlines when delimiters
    balance cleanly, and isolates unclosed delimiter errors to their originating line.

    Args:
        s: Raw variable definition block.

    Returns:
        list[str]: Individual non-empty assignment statements.
    """
    if not s:
        return []
    parts: list[str] = []
    n = len(s)
    chunk_start = 0
    i = 0
    depth = 0
    in_quote: Optional[str] = None
    first_sep_while_open = -1

    while i < n:
        ch = s[i]
        if in_quote is not None:
            if ch == '\\' and i + 1 < n:
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue

        if ch in ('"', "'"):
            in_quote = ch
        elif ch in ('(', '[', '{'):
            depth += 1
        elif ch in (')', ']', '}'):
            depth = max(0, depth - 1)
            if depth == 0:
                first_sep_while_open = -1
        elif ch in (';', '\n'):
            if depth == 0:
                stmt = s[chunk_start:i].strip()
                if stmt:
                    parts.append(stmt)
                chunk_start = i + 1
                first_sep_while_open = -1
            elif first_sep_while_open == -1:
                first_sep_while_open = i
        i += 1

    # Recover gracefully if delimiters remain unclosed at EOF by splitting at the first line break
    while chunk_start < n and depth > 0 and first_sep_while_open != -1:
        stmt = s[chunk_start:first_sep_while_open].strip()
        if stmt:
            parts.append(stmt)
        chunk_start = first_sep_while_open + 1
        i = chunk_start
        depth = 0
        in_quote = None
        first_sep_while_open = -1
        while i < n:
            ch = s[i]
            if in_quote is not None:
                if ch == '\\' and i + 1 < n:
                    i += 2
                    continue
                if ch == in_quote:
                    in_quote = None
                i += 1
                continue
            if ch in ('"', "'"):
                in_quote = ch
            elif ch in ('(', '[', '{'):
                depth += 1
            elif ch in (')', ']', '}'):
                depth = max(0, depth - 1)
                if depth == 0:
                    first_sep_while_open = -1
            elif ch in (';', '\n'):
                if depth == 0:
                    stmt = s[chunk_start:i].strip()
                    if stmt:
                        parts.append(stmt)
                    chunk_start = i + 1
                    first_sep_while_open = -1
                elif first_sep_while_open == -1:
                    first_sep_while_open = i
            i += 1

    if chunk_start < n:
        tail = s[chunk_start:].strip()
        if tail:
            parts.append(tail)

    return parts


def strip_inline_comments_outside_quotes(expr_str: str) -> str:
    """Strips inline Python '#' and Lua '--' comments occurring outside quotation marks."""
    if not expr_str or ('#' not in expr_str and '--' not in expr_str):
        return expr_str.strip() if expr_str else ""
    n = len(expr_str)
    i = 0
    in_q: Optional[str] = None
    while i < n:
        ch = expr_str[i]
        if in_q is not None:
            if ch == '\\' and i + 1 < n:
                i += 2
                continue
            if ch == in_q:
                in_q = None
            i += 1
            continue
        if ch in ('"', "'"):
            in_q = ch
        elif ch == '#':
            return expr_str[:i].strip()
        elif ch == '-' and i + 1 < n and expr_str[i + 1] == '-':
            return expr_str[:i].strip()
        i += 1
    return expr_str.strip()


_AST_EXPR_SENTINEL = object()
_FAST_ATTR_MISSING = object()
_RE_FAST_ONE_HOP = re.compile(r'^([a-zA-Z_][a-zA-Z0-9_]*)\.([a-zA-Z_][a-zA-Z0-9_]*)$')
_FAST_ONE_HOP_SKIP_BASES = frozenset(("sync", "ink", "by", "shape", "time", "meta", "math"))


def _fast_resolve_one_hop_attr(expr_clean: str, context: Dict[str, Any]) -> Any:
    """Resolves simple 1-hop dotted attribute/dict lookups matching _prepare_eval_locals priority."""
    m = _RE_FAST_ONE_HOP.match(expr_clean)
    if not m:
        return _FAST_ATTR_MISSING
    base, attr = m.group(1), m.group(2)
    if base in _FAST_ONE_HOP_SKIP_BASES:
        return _FAST_ATTR_MISSING

    base_obj: Any = _FAST_ATTR_MISSING
    if base == "syl":
        syl_cand = context.get("syl")
        if syl_cand is not None and not isinstance(syl_cand, int):
            base_obj = syl_cand
        else:
            u = context.get("active_unit")
            if u:
                sub_syl = getattr(u, "_syl_obj", None)
                base_obj = sub_syl if (sub_syl is not None and not isinstance(sub_syl, int)) else u
    elif base in context:
        base_obj = context[base]
    elif base == "l" and "line" in context:
        base_obj = context["line"]
    elif base == "line" and "l" in context:
        base_obj = context["l"]
    elif base in ("char", "word") and context.get("active_unit"):
        base_obj = getattr(context["active_unit"], base, _FAST_ATTR_MISSING)

    if base_obj is _FAST_ATTR_MISSING or base_obj is None:
        return _FAST_ATTR_MISSING

    if isinstance(base_obj, dict):
        val = base_obj.get(attr, _FAST_ATTR_MISSING)
    else:
        val = getattr(base_obj, attr, _FAST_ATTR_MISSING)

    if val is not _FAST_ATTR_MISSING and isinstance(val, (int, float, str, bool)):
        return val
    return _FAST_ATTR_MISSING


_RE_HEX_LITERAL = re.compile(r'&[hH]([0-9a-fA-F]+)&?')
_RE_FRAME_DUR = re.compile(r'(?<![a-zA-Z0-9_#&.%])([+-]?\d+(?:\.\d+)?)\s*f\b')
_RE_RATIO = re.compile(r'(?<![a-zA-Z0-9_#&.%])([+-]?\d+(?:\.\d+)?)\s*r\b')
_RE_TIME_MOD = re.compile(r'(?<![a-zA-Z0-9_])([+-]?\d+(?:\.\d+)?)\s*(li|lo|m1|m2|l1|l2)\b')
_RE_UNIT_SHORTCUT = re.compile(r'(?<![a-zA-Z0-9_#&.%])([+-]?\d+(?:\.\d+)?)([fr])(?![a-zA-Z0-9_])')


def eval_python_expr(expr_str: str, context: Optional[Dict[str, Any]] = None, default: Any = "") -> Any:
    """
    Safely compiles and evaluates an arbitrary Python expression with AST caching and contextual variables.

    Execution Pipeline:
    1. Direct scalar literal or context variable fast-path lookup.
    2. Top-level Lua ternary detection ('COND and A or B'): Evaluates the condition first to avoid
       falsy fall-through (e.g. 0 or empty string) in ternary branches.
    3. Quoted ASS literal backslash protection via 'protect_ass_backslashes_in_quotes'.
    4. Lexical pre-processing outside quoted literals:
       - Substitutes Lua inequality operator '~=' with Python '!='.
       - Converts ASS hex literals '&H<hex>&' or '&h<hex>&' into Python hex integers '0x<hex>'.
       - Expands frame time shortcuts '<num>f' into '(<num> * frame_dur)'.
       - Expands resolution ratio shortcuts '<num>r' into '(<num> * ratio)'.
       - Expands time modifier product syntax '<num>li', '<num>lo', '<num>m1', etc. into '<num> * li'.
    5. Compilation and LRU AST Cache: Checks '_AST_EXPR_CACHE'; compiles with mode='eval' on miss.
    6. Sandboxed execution: Invocates 'eval(code_obj, eval_globals, eval_locals)'.

    Args:
        expr_str: Raw expression string to evaluate.
        context: Runtime DAG context dictionary.
        default: Fallback return value if the expression fails or evaluates to None.

    Returns:
        Any: Evaluated result object (numeric, string, boolean, or fallback default).
    """
    if not expr_str:
        return default
    expr_clean = expr_str.strip()
    if not expr_clean:
        return default

    # Fast-path 1: Numeric literals
    try:
        return float(expr_clean) if '.' in expr_clean else int(expr_clean)
    except ValueError:
        pass

    # Fast-path 2: Direct context/unit variable or 1-hop dotted attribute lookup
    if isinstance(context, dict):
        if expr_clean in context:
            val = context[expr_clean]
            if isinstance(val, (int, float, str, bool)):
                return val
        elif "." in expr_clean:
            fast_val = _fast_resolve_one_hop_attr(expr_clean, context)
            if fast_val is not _FAST_ATTR_MISSING:
                return fast_val
        u = context.get("active_unit")
        if u is not None and hasattr(u, expr_clean):
            val = getattr(u, expr_clean)
            if isinstance(val, (int, float, str, bool)):
                return val

    # Handle top-level Lua ternary ('COND and A or B') safely so falsy A (e.g. 0) does not fall through to B
    if "and" in expr_clean and "or" in expr_clean:
        parsed_lua = _split_top_level_ternary(expr_clean)
        if parsed_lua and parsed_lua[0] == "lua":
            _, val_true, cond, val_false = parsed_lua
            cond_val = eval_python_expr(cond, context, default=False)
            chosen = val_true if bool(cond_val) else val_false
            if _RE_ASS_HEX_LIT.match(chosen):
                return chosen
            return eval_python_expr(chosen, context, default=chosen)

    from domain.source_metadata import get_active_step_dur_ms

    frame_dur = get_active_step_dur_ms(context)
    ratio = 1.0
    if isinstance(context, dict):
        ratio = float(context.get("ratio", context.get("module", 1.0)))

    def _preprocess_code_segment(seg: str) -> str:
        if "~=" in seg:
            seg = seg.replace("~=", "!=")
        if "&" in seg:
            seg = _RE_HEX_LITERAL.sub(r'0x\1', seg)
        if "f" in seg:
            seg = _RE_FRAME_DUR.sub(rf'(\1 * {frame_dur})', seg)
        if "r" in seg:
            seg = _RE_RATIO.sub(rf'(\1 * {ratio})', seg)
        if "li" in seg or "lo" in seg or "m1" in seg or "m2" in seg or "l1" in seg or "l2" in seg:
            seg = _RE_TIME_MOD.sub(r'\1 * \2', seg)
        return seg

    expr_clean = protect_ass_backslashes_in_quotes(expr_clean)
    expr_clean = _transform_outside_quotes(expr_clean, _preprocess_code_segment)

    try:
        if expr_clean in _AST_EXPR_CACHE:
            code_obj = _AST_EXPR_CACHE[expr_clean]
            _AST_EXPR_CACHE.move_to_end(expr_clean)
        else:
            code_obj = compile(expr_clean, "<pyxis_string_eval>", "eval")
            if len(_AST_EXPR_CACHE) >= _MAX_AST_EXPR_CACHE:
                _AST_EXPR_CACHE.popitem(last=False)
            _AST_EXPR_CACHE[expr_clean] = code_obj

        eval_globals = _get_eval_globals()
        eval_locals = _prepare_eval_locals(context)
        res = eval(code_obj, eval_globals, eval_locals)
        if res is None:
            return default if default is not _AST_EXPR_SENTINEL else ""
        return res
    except Exception:
        return default


def expand_unit_shortcuts(text: str, context: Optional[Dict[str, Any]] = None) -> str:
    """
    Expande atajos de unidades numéricas en texto libre o tags:
    - 10f -> 10 * frame_dur (ms)
    - 2r -> 2 * ratio (px)
    """
    if not text or ('f' not in text and 'r' not in text):
        return text if text else ""
    from domain.source_metadata import get_active_step_dur_ms

    frame_dur = get_active_step_dur_ms(context)
    ratio = 1.0
    if isinstance(context, dict):
        ratio = float(context.get("ratio", context.get("module", 1.0)))

    def _replace_unit(match: re.Match) -> str:
        num_str = match.group(1)
        unit = match.group(2)
        try:
            val = float(num_str)
            if unit == "f":
                res = val * frame_dur
            elif unit == "r":
                res = val * ratio
            else:
                return match.group(0)
            return _fmt_num(res)
        except ValueError:
            return match.group(0)

    return _RE_UNIT_SHORTCUT.sub(_replace_unit, text)


@functools.lru_cache(maxsize=4096)
def _split_top_level_commas_cached(s: str) -> tuple[str, ...]:
    """Cached immutable helper splitting a string by top-level commas."""
    if not s:
        return ()
    if "," not in s:
        stripped = s.strip()
        return (stripped,) if stripped != "" else ()
    parts: list[str] = []
    depth_paren = 0
    depth_bracket = 0
    depth_brace = 0
    in_quote = None
    start = 0
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if in_quote:
            if ch == '\\' and i + 1 < n:
                i += 2
                continue
            elif ch == in_quote:
                in_quote = None
        elif ch in ('"', "'"):
            in_quote = ch
        elif ch == '(':
            depth_paren += 1
        elif ch == ')':
            depth_paren = max(0, depth_paren - 1)
        elif ch == '[':
            depth_bracket += 1
        elif ch == ']':
            depth_bracket = max(0, depth_bracket - 1)
        elif ch == '{':
            depth_brace += 1
        elif ch == '}':
            depth_brace = max(0, depth_brace - 1)
        elif ch == ',' and depth_paren == 0 and depth_bracket == 0 and depth_brace == 0:
            part = s[start:i].strip()
            if part != "":
                parts.append(part)
            start = i + 1
        i += 1
    last_part = s[start:].strip()
    if last_part != "":
        parts.append(last_part)
    return tuple(parts)


def _split_top_level_commas(s: str) -> list[str]:
    """Splits a string by top-level commas, ignoring commas inside parentheses, brackets, braces, or quotes."""
    if not s:
        return []
    return list(_split_top_level_commas_cached(s))


@functools.lru_cache(maxsize=4096)
def _split_top_level_ternary(s: str) -> Optional[tuple[str, str, str, str]]:
    """
    Detects whether string 's' contains a top-level ternary expression in Python or Lua syntax.

    Supports:
    - Python format: 'val_true if COND else val_false'
    - Lua format: 'COND and val_true or val_false'

    Uses depth tracking across parentheses, brackets, braces, and quotes to ignore
    nested conditionals inside sub-expressions or function arguments.

    Args:
        s: Candidate conditional string.

    Returns:
        Optional[tuple[str, str, str, str]]: Tupled breakdown '(format_type, val_true, cond, val_false)'
        where format_type is 'python' or 'lua', or None if no top-level ternary matches.
    """
    s_clean = s.strip()
    if not s_clean or ("if" not in s_clean and "and" not in s_clean):
        return None

    # Check for Python 'if' ... 'else' at delimiter depth 0
    depth_paren = 0
    depth_bracket = 0
    depth_brace = 0
    in_quote = None
    i = 0
    n = len(s_clean)
    if_idx = -1
    else_idx = -1

    def _is_kw_boundary_before(idx: int) -> bool:
        return idx > 0 and (s_clean[idx - 1].isspace() or s_clean[idx - 1] in ')]}\'"')

    while i < n:
        ch = s_clean[i]
        if in_quote:
            if ch == '\\' and i + 1 < n:
                i += 2
                continue
            elif ch == in_quote:
                in_quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            in_quote = ch
            i += 1
            continue
        if ch == '(':
            depth_paren += 1
        elif ch == ')':
            depth_paren = max(0, depth_paren - 1)
        elif ch == '[':
            depth_bracket += 1
        elif ch == ']':
            depth_bracket = max(0, depth_bracket - 1)
        elif ch == '{':
            depth_brace += 1
        elif ch == '}':
            depth_brace = max(0, depth_brace - 1)
        elif depth_paren == 0 and depth_bracket == 0 and depth_brace == 0:
            if (
                s_clean[i : i + 2] == "if"
                and _is_kw_boundary_before(i)
                and i + 2 < n
                and (s_clean[i + 2].isspace() or s_clean[i + 2] in '(\'"')
            ):
                if if_idx == -1:
                    if_idx = i
                    i += 2
                    continue
            elif (
                s_clean[i : i + 4] == "else"
                and _is_kw_boundary_before(i)
                and i + 4 < n
                and (s_clean[i + 4].isspace() or s_clean[i + 4] in '(\'"\\')
            ):
                if if_idx != -1 and else_idx == -1:
                    else_idx = i
                    i += 4
                    continue
        i += 1

    if if_idx != -1 and else_idx != -1 and if_idx < else_idx:
        val_true = s_clean[:if_idx].strip()
        cond = s_clean[if_idx + 2 : else_idx].strip()
        val_false = s_clean[else_idx + 4 :].strip()
        if val_true and cond and val_false:
            return ("python", val_true, cond, val_false)

    # Check for Lua 'COND and A or B' at delimiter depth 0
    depth_paren = 0
    depth_bracket = 0
    depth_brace = 0
    in_quote = None
    i = 0
    and_matches: list[tuple[int, int]] = []
    or_idx = -1

    while i < n:
        ch = s_clean[i]
        if in_quote:
            if ch == '\\' and i + 1 < n:
                i += 2
                continue
            elif ch == in_quote:
                in_quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            in_quote = ch
            i += 1
            continue
        if ch == '(':
            depth_paren += 1
        elif ch == ')':
            depth_paren = max(0, depth_paren - 1)
        elif ch == '[':
            depth_bracket += 1
        elif ch == ']':
            depth_bracket = max(0, depth_bracket - 1)
        elif ch == '{':
            depth_brace += 1
        elif ch == '}':
            depth_brace = max(0, depth_brace - 1)
        elif depth_paren == 0 and depth_bracket == 0 and depth_brace == 0:
            if (
                s_clean[i : i + 3] == "and"
                and _is_kw_boundary_before(i)
                and i + 3 < n
                and (s_clean[i + 3].isspace() or s_clean[i + 3] in '(\'"')
            ):
                and_matches.append((i, 3))
                i += 3
                continue
            elif (
                s_clean[i : i + 2] == "or"
                and _is_kw_boundary_before(i)
                and i + 2 < n
                and (s_clean[i + 2].isspace() or s_clean[i + 2] in '(\'"\\')
            ):
                if and_matches and or_idx == -1:
                    or_idx = i
                    i += 2
                    continue
        i += 1

    if and_matches and or_idx != -1:
        # Choose the last 'and' before 'or' so compound conditions (e.g. c1 and c2 and A or B) separate properly
        last_and = None
        for a_pos, a_len in and_matches:
            if a_pos < or_idx:
                last_and = (a_pos, a_len)
        if last_and is not None:
            and_idx, and_len = last_and
            cond = s_clean[:and_idx].strip()
            val_true = s_clean[and_idx + and_len : or_idx].strip()
            val_false = s_clean[or_idx + 2 :].strip()
            if cond and val_true and val_false:
                return ("lua", val_true, cond, val_false)

    return None


def _eval_ternary_condition(cond_str: str, context: Optional[Dict[str, Any]] = None) -> bool:
    """Safely evaluates a ternary condition expression to boolean without breaking on syntax errors."""
    cond_clean = cond_str.strip()
    if not cond_clean:
        return False
    res = eval_python_expr(cond_clean, context, default=_AST_EXPR_SENTINEL)
    if res is _AST_EXPR_SENTINEL:
        return False
    return bool(res)


def _format_scalar_for_template(res: Any) -> Optional[str]:
    """Formats an evaluated Python scalar for template insertion, ignoring uninvoked callables/modules."""
    if callable(res) or isinstance(res, type) or hasattr(res, "__file__"):
        return None
    if hasattr(res, "text_stripped") and not isinstance(res, (int, float, str, bool)):
        return str(getattr(res, "text_stripped", getattr(res, "text", "")))
    if res is None:
        return ""
    if isinstance(res, bool):
        return "1" if res else "0"
    if isinstance(res, (int, float)):
        return _fmt_num(res)
    if isinstance(res, str):
        return res
    return str(res)


def _resolve_ternary_branch(
    branch_str: str,
    context: Optional[Dict[str, Any]] = None,
    as_string: bool = True
) -> Any:
    """
    Recursively resolves the selected branch of an evaluated ternary expression.

    Handles both string-template insertion ('as_string=True') and typed variable assignment
    ('as_string=False' for Variables/Define Vars):
    - Evaluates quoted string literals, string concatenations, and f-strings with protected ASS backslashes.
    - Preserves ASS hexadecimal colour literals (&HBBGGRR&).
    - Unrolls chained or nested ternaries with or without outer parentheses.
    - Preserves unquoted ASS tag branches (e.g. '\\t(...)') and resolves inner isolated ternaries.
    - Evaluates mathematical formulas, function calls, and context variables.

    Args:
        branch_str: The raw branch string chosen by condition evaluation.
        context: Active DAG context dictionary.
        as_string: When True, serialises numbers/booleans into template strings; when False, keeps native types.

    Returns:
        Any: Evaluated string or native Python value representing the resolved branch.
    """
    b = branch_str.strip()
    if not b:
        return ""
    if _RE_ASS_HEX_LIT.match(b):
        return b

    # Unroll chained or parenthesized nested ternary branches uniformly
    b_unwrapped = _strip_outer_parens(b)
    parsed = _split_top_level_ternary(b_unwrapped)
    if parsed:
        _, val_true, cond, val_false = parsed
        chosen = val_true if _eval_ternary_condition(cond, context) else val_false
        return _resolve_ternary_branch(chosen, context, as_string=as_string)

    # Evaluate valid Python / Pyxis expressions (including protected quoted ASS strings, numbers, vars)
    py_res = eval_python_expr(b, context, default=_AST_EXPR_SENTINEL)
    if py_res is not _AST_EXPR_SENTINEL:
        if not as_string:
            return py_res
        formatted = _format_scalar_for_template(py_res)
        if formatted is not None:
            return formatted

    # Unquoted ASS tag branches are allowed only in inline string templates (as_string=True)
    if not as_string:
        return ""

    # Unwrap redundant outer parens around unquoted ASS tags (e.g. '(\t(...))')
    work_b = b_unwrapped if (b_unwrapped != b and _looks_like_ass_tag_expr(b_unwrapped)) else b

    # Evaluate any isolated nested ternaries embedded inside unquoted text
    if "(" in work_b:
        nested = evaluate_isolated_ternaries(work_b, context)
        if nested != work_b:
            work_b = nested

    return work_b


def eval_pyxis_expr(expr_str: str, context: Optional[Dict[str, Any]] = None, default: Any = "") -> Any:
    """
    Canonical Pyxis expression evaluator for Variables/Define Vars and Python expressions.

    Supports:
    1. Python and Lua ternary conditionals (parenthesized or bare, single or chained) with quoted
       string branches (e.g. '("\\t(...)" if cond else "")').
    2. Standard Python expressions, math formulas, tuples, function calls, f-strings, and string
       concatenations with protected ASS backslashes inside quoted literals.
    3. ASS hexadecimal colour literals ('&HBBGGRR&').

    Args:
        expr_str: Source expression string.
        context: Active DAG runtime context dictionary.
        default: Fallback sentinel or value returned if evaluation fails.

    Returns:
        Any: Evaluated Python value or fallback default.
    """
    if not expr_str:
        return default
    expr_clean = expr_str.strip()
    if not expr_clean:
        return default

    if _RE_ASS_HEX_LIT.match(expr_clean):
        return expr_clean

    c_tern = _strip_outer_parens(expr_clean)
    parsed = _split_top_level_ternary(c_tern)
    if parsed:
        _, val_true, cond, val_false = parsed
        chosen = val_true if _eval_ternary_condition(cond, context) else val_false
        return _resolve_ternary_branch(chosen, context, as_string=False)

    py_res = eval_python_expr(expr_clean, context, default=_AST_EXPR_SENTINEL)
    if py_res is not _AST_EXPR_SENTINEL:
        return py_res

    return default


def _evaluate_single_ternary_expr(content: str, context: Optional[Dict[str, Any]]) -> Optional[str]:
    """
    Evaluates an isolated parenthesised expression not preceded by an ASS tag name:
    1. Ternary conditionals: '(A if COND else B)' or '(COND and A or B)'.
    2. Function and method invocations: '(Func())'.
    3. Context variables and attributes: '(syl.text)', '(syl.dur)', '(fx.dur)', '(line.text)', '(j)'.
    4. Mathematical and logical expressions: '(syl.dur / 2)', '(j * 15)', '(10 + 20)'.

    Safeguards:
    - Ignores pure numeric literals and atomic quoted strings to preserve subtitle text like '(1999)' or '("word")'.
    - Suppresses raw uninvoked callables, types, or modules (e.g. '(min)' or '(math)').
    - Unpacks text-bearing objects (such as PyxisUnit) via 'text_stripped' or 'text'.

    Args:
        content: Inner string within the isolated parentheses.
        context: Active DAG context dictionary.

    Returns:
        Optional[str]: Formatted string result, or None if content is not a valid evaluable expression.
    """
    c_clean = content.strip()
    if not c_clean:
        return None

    # 1. Check top-level ternaries (also unwrapping redundant outer parens like '((A if cond else B))')
    c_tern = _strip_outer_parens(c_clean)
    parsed = _split_top_level_ternary(c_tern)
    if parsed:
        _, val_true, cond, val_false = parsed
        chosen = val_true if _eval_ternary_condition(cond, context) else val_false
        resolved = _resolve_ternary_branch(chosen, context, as_string=True)
        return str(resolved) if resolved is not None else ""

    # 2. Preserve pure numbers and atomic quoted string literals like '(1999)' or '("word")' in dialogue text
    if _RE_SIMPLE_NUM_LIT.match(c_clean) or _is_single_quoted_literal(c_clean):
        return None

    # 3. Evaluate as Python expression against active runtime context
    res = eval_python_expr(c_clean, context, default=_AST_EXPR_SENTINEL)
    if res is _AST_EXPR_SENTINEL:
        return None

    if isinstance(res, (list, tuple, dict, set)):
        return None

    return _format_scalar_for_template(res)


def evaluate_isolated_ternaries(text: str, context: Optional[Dict[str, Any]] = None) -> str:
    """
    Performs iterative reduction of strictly isolated parenthesised ternary expressions and calls.

    Evaluates:
    - '( value if cond else value2 )' / '( cond and value or value2 )'
    - '( FuncReturningTags() )'
    - Arbitrarily nested expressions evaluated from innermost to outermost (up to depth 25).

    Invariants:
    - Bare or un-parenthesised text is never modified.
    - Parentheses preceded by ASS tag identifiers (e.g. '\\pos(...)', '\\t(...)') are strictly bypassed.

    Args:
        text: Subtitle text or template containing possible isolated parenthesised expressions.
        context: Active DAG context dictionary.

    Returns:
        str: String with all isolated evaluable parenthesised expressions reduced to their computed values.
    """
    if not text or not isinstance(text, str) or "(" not in text:
        return text

    curr = text
    # Iterative reduction from innermost to outermost parenthesized expressions
    for _ in range(25):  # Max nesting depth safeguard
        found_any = False
        n = len(curr)
        i = 0
        in_quote = None
        new_chars = []
        replaced = False

        while i < n:
            ch = curr[i]
            if in_quote:
                if ch == '\\' and i + 1 < n:
                    new_chars.append(curr[i:i+2])
                    i += 2
                    continue
                elif ch == in_quote:
                    in_quote = None
                new_chars.append(ch)
                i += 1
                continue
            if ch in ('"', "'"):
                in_quote = ch
                new_chars.append(ch)
                i += 1
                continue

            # Skip ASS tag argument bodies (\tag(...)) and function/method call arguments (fn(...), obj.method(...))
            # so nested calls like \pos(ink.center+by.char.Rs(0.4*ink.width),...) and arithmetic parens like (x-y)**2
            # are preserved intact for evaluate_tag_parentheses().
            if ch == '(':
                if i > 0 and curr[i - 1] in _ASCII_IDENT_CHARS:
                    end_idx = _find_matching_paren_end(curr, i)
                    if end_idx != -1:
                        new_chars.append(curr[i:end_idx + 1])
                        i = end_idx + 1
                        continue
                else:
                    end_idx = _find_matching_paren_end(curr, i)
                    if end_idx != -1:
                        inner = curr[i + 1:end_idx]
                        tern_res = _evaluate_single_ternary_expr(inner, context)
                        if tern_res is not None:
                            new_chars.append(tern_res)
                            i = end_idx + 1
                            replaced = True
                            found_any = True
                            continue

            new_chars.append(ch)
            i += 1

        curr = "".join(new_chars)
        if not found_any or not replaced:
            break

    return curr


def _get_context_origin(context: Optional[Dict[str, Any]]) -> tuple[str, str]:
    """Retrieves Cartesian origin / pivot coordinates (X, Y) from the active context."""
    if not isinstance(context, dict):
        return ("0", "0")
    active_unit = context.get("active_unit") or context.get("syl") or context.get("char") or context.get("word")
    fx_obj = context.get("fx")

    ox: Any = 0.0
    if "fx_pos_x" in context:
        ox = context["fx_pos_x"]
    elif fx_obj and hasattr(fx_obj, "pos_x"):
        ox = getattr(fx_obj, "pos_x")
    elif "pos_x" in context:
        ox = context["pos_x"]
    elif "x" in context:
        ox = context["x"]
    elif active_unit and hasattr(active_unit, "center"):
        ox = getattr(active_unit, "center")
    elif active_unit and hasattr(active_unit, "x"):
        ox = getattr(active_unit, "x")

    oy: Any = 0.0
    if "fx_pos_y" in context:
        oy = context["fx_pos_y"]
    elif fx_obj and hasattr(fx_obj, "pos_y"):
        oy = getattr(fx_obj, "pos_y")
    elif "pos_y" in context:
        oy = context["pos_y"]
    elif "y" in context:
        oy = context["y"]
    elif active_unit and hasattr(active_unit, "middle"):
        oy = getattr(active_unit, "middle")
    elif active_unit and hasattr(active_unit, "y"):
        oy = getattr(active_unit, "y")

    return (_fmt_num(ox), _fmt_num(oy))


def _get_context_style_props(context: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Safely extracts normalized metric and style properties from the active context (cached per context/line)."""
    if not isinstance(context, dict):
        context = {}
    active_unit = context.get("active_unit") or context.get("syl") or context.get("char") or context.get("word")
    active_line = context.get("active_line", context.get("line"))
    if not active_line and hasattr(active_unit, "line") and getattr(active_unit, "line", None):
        active_line = getattr(active_unit, "line")
    if not active_line and active_unit and hasattr(active_unit, "style_name"):
        active_line = active_unit

    styleref = getattr(active_line, "styleref", None) if active_line else None

    helpers = context.get("_eval_helpers_cache")
    if isinstance(helpers, dict) and context.get("_eval_helpers_cache_ctx_id") == id(context):
        st_cache = helpers.get("_style_props_cache")
        if st_cache is not None and st_cache[0] is styleref and st_cache[1] is active_line:
            return st_cache[2]

    def _get_prop(prop: str, default: Any = "") -> Any:
        if styleref and hasattr(styleref, prop):
            val = getattr(styleref, prop)
            return val() if callable(val) else val
        if active_line and hasattr(active_line, prop):
            val = getattr(active_line, prop)
            return val() if callable(val) else val
        return default

    scale_x_raw = _get_prop("scale_x", 100.0)
    scale_y_raw = _get_prop("scale_y", 100.0)
    fontsize_raw = _get_prop("fontsize", 25.0)

    try:
        scale_x = float(scale_x_raw) if scale_x_raw is not None else 100.0
    except (ValueError, TypeError):
        scale_x = 100.0

    try:
        scale_y = float(scale_y_raw) if scale_y_raw is not None else 100.0
    except (ValueError, TypeError):
        scale_y = 100.0

    try:
        fontsize = float(fontsize_raw) if fontsize_raw is not None else 25.0
    except (ValueError, TypeError):
        fontsize = 25.0

    angle_val = _get_prop("angle", None)
    if angle_val is None or angle_val == "":
        angle_val = _get_prop("frz", 0)

    bold_val = _get_prop("bold", False)
    italic_val = _get_prop("italic", False)
    underline_val = _get_prop("underline", False)
    strikeout_val = _get_prop("strikeout", False)

    def _to_flag_str(v: Any) -> str:
        if isinstance(v, bool):
            return "1" if v else "0"
        return "1" if str(v).strip() in ("1", "-1", "true", "True") else "0"

    res_props = {
        "scale_x": scale_x,
        "scale_y": scale_y,
        "fontsize": fontsize,
        "scale_x_str": _fmt_num(scale_x),
        "scale_y_str": _fmt_num(scale_y),
        "fontsize_str": _fmt_num(fontsize),
        "color1": str(_get_prop("color1", "&H00FFFFFF&")),
        "color2": str(_get_prop("color2", "&H000000FF&")),
        "color3": str(_get_prop("color3", "&H00000000&")),
        "color4": str(_get_prop("color4", "&H00000000&")),
        "alpha1": _format_ass_alpha(_get_prop("alpha1", "&H00&")),
        "alpha2": _format_ass_alpha(_get_prop("alpha2", "&H00&")),
        "alpha3": _format_ass_alpha(_get_prop("alpha3", "&H00&")),
        "alpha4": _format_ass_alpha(_get_prop("alpha4", "&H00&")),
        "spacing": _fmt_num(_get_prop("spacing", 0)),
        "outline": _fmt_num(_get_prop("outline", 2)),
        "shadow": _fmt_num(_get_prop("shadow", 2)),
        "angle": _fmt_num(angle_val),
        "fontname": str(_get_prop("fontname", "Arial")),
        "align": _fmt_num(_get_prop("align", 2)),
        "bold": _to_flag_str(bold_val),
        "italic": _to_flag_str(italic_val),
        "underline": _to_flag_str(underline_val),
        "strikeout": _to_flag_str(strikeout_val),
    }
    res_props["color1_clean"] = _clean_ass_color(res_props["color1"])
    res_props["color2_clean"] = _clean_ass_color(res_props["color2"])
    res_props["color3_clean"] = _clean_ass_color(res_props["color3"])
    res_props["color4_clean"] = _clean_ass_color(res_props["color4"])

    if isinstance(helpers, dict) and context.get("_eval_helpers_cache_ctx_id") == id(context):
        helpers["_style_props_cache"] = (styleref, active_line, res_props)
    return res_props


_RE_STOCHASTIC_TAG = re.compile(r'\\([a-zA-Z0-9]+)R\(')
_RE_MULTI_C_TILDE = re.compile(r'\\([1-4]+)c~')
_RE_MULTI_A_TILDE = re.compile(r'\\([1-4]+)a~')
_RE_LINE_PAREN_TAG_REF = re.compile(r'\\(pos|org|fad|clip|iclip)!line\.(pos|org|fad|clip|iclip)!')
_RE_LINE_TAG_REF = re.compile(r'!line\.([a-zA-Z0-9_]+)!')
_RE_FSCXYR = re.compile(r'\\fscxyr([+-]?\d+(?:\.\d+)?)')
_RE_FSCXR = re.compile(r'\\fscxr([+-]?\d+(?:\.\d+)?)')
_RE_FSCYR = re.compile(r'\\fscyr([+-]?\d+(?:\.\d+)?)')
_RE_FSR = re.compile(r'\\fsr([+-]?\d+(?:\.\d+)?)')
_RE_FRXYZO = re.compile(r'\\frxyzo([+-]?\d+(?:\.\d+)?)')
_RE_FRXYO = re.compile(r'\\frxyo([+-]?\d+(?:\.\d+)?)')
_RE_FRXZO = re.compile(r'\\frxzo([+-]?\d+(?:\.\d+)?)')
_RE_FRYZO = re.compile(r'\\fryzo([+-]?\d+(?:\.\d+)?)')
_RE_FRXO = re.compile(r'\\frxo([+-]?\d+(?:\.\d+)?)')
_RE_FRYO = re.compile(r'\\fryo([+-]?\d+(?:\.\d+)?)')
_RE_FRZO = re.compile(r'\\frzo([+-]?\d+(?:\.\d+)?)')
_RE_FRO = re.compile(r'\\fro([+-]?\d+(?:\.\d+)?)')
_RE_FSCXY = re.compile(r'\\fscxy([+-]?\d+(?:\.\d+)?)')
_RE_FAXY = re.compile(r'\\faxy([+-]?\d+(?:\.\d+)?)')
_RE_FRXYZ = re.compile(r'\\frxyz([+-]?\d+(?:\.\d+)?)')
_RE_FRXY = re.compile(r'\\frxy([+-]?\d+(?:\.\d+)?)')
_RE_FRXZ = re.compile(r'\\frxz([+-]?\d+(?:\.\d+)?)')
_RE_FRYZ = re.compile(r'\\fryz([+-]?\d+(?:\.\d+)?)')
_RE_XYBORD = re.compile(r'\\xybord([+-]?\d+(?:\.\d+)?)')
_RE_XYSHAD = re.compile(r'\\xyshad([+-]?\d+(?:\.\d+)?)')
_RE_BS = re.compile(r'\\bs([+-]?\d+(?:\.\d+)?)')
_COLOR_VAL_RE = re.compile(r'\\([1-4])c(&[hH]?[0-9a-fA-F]+&?|[0-9a-fA-F]{6})(?=[\\\}\s]|$)')
_DARK_COLOR_VAL_RE = re.compile(r'\\([1-4]{2,})c(#[0-9a-fA-F]{3,8}|&[hH]?[0-9a-fA-F]+&?|[0-9a-fA-F]{6})(?=[\\\}\s]|$)')
_ALPHA_VAL_RE = re.compile(r'\\([1-4]+)a(&[hH]?[0-9a-fA-F]+&?|[0-9a-fA-F]{2}|\d+)(?=[\\\}\s]|$)')
_STANDALONE_ALPHA_RE = re.compile(r'\\(alpha|[1-4]a)(\d{1,3})(?=[\\\}\s]|$)')
_RE_TAG_PARENS = re.compile(r'\\([a-zA-Z0-9]+)\(')
_RE_TIME_TRANSFORM_TAG = re.compile(r'\\(te|ts|tc|tw)\(')
_RE_T_TAG = re.compile(r'\\(t)\(')
_RE_CLIP_TAG = re.compile(r'\\(i?clip)\(')
_RE_MULTI_ARG_TAG = re.compile(r'\\(pos|move|org|fad|fade)\(')
_RE_SINGLE_PAREN_TAG = re.compile(r'\\(?!(?:pos|move|org|fad|fade|clip|iclip|t|te|ts|tc|tw)\b)([a-zA-Z0-9]+)\(')
_RE_WHITESPACE_SPACES = re.compile(r'[ \t]+')
_RE_COMMA_SPACES = re.compile(r'\s*,\s*')
_RE_SLASH_SPACES = re.compile(r'\s*\\\s*')


def _replace_balanced_parens_tags(text: str, tag_start_re: re.Pattern, handler_fn) -> str:
    """
    Robustly locates and substitutes ASS tags with parenthesized arguments using balance depth tracking.
    Supports arbitrary nested parentheses (function calls, Python ternaries, and sub-expressions).
    """
    out = []
    pos = 0
    text_len = len(text)
    while pos < text_len:
        m = tag_start_re.search(text, pos)
        if not m:
            out.append(text[pos:])
            break

        tag_name = m.group(1)
        start_idx = m.start()
        open_paren_idx = m.end() - 1

        depth = 1
        i = open_paren_idx + 1
        in_quote = None
        while i < text_len and depth > 0:
            ch = text[i]
            if in_quote:
                if ch == '\\' and i + 1 < text_len:
                    i += 2
                    continue
                elif ch == in_quote:
                    in_quote = None
            elif ch in ('"', "'"):
                in_quote = ch
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            i += 1

        if depth == 0:
            body = text[open_paren_idx + 1 : i - 1]
            out.append(text[pos:start_idx])
            repl = handler_fn(tag_name, body)
            out.append(repl)
            pos = i
        else:
            out.append(text[pos : open_paren_idx + 1])
            pos = open_paren_idx + 1

    return "".join(out)


def _build_line_tag_ref_map(context: Dict[str, Any], style_defaults: Dict[str, Any]) -> Dict[str, str]:
    """Build a canonical property-name -> string value map for !line.<prop>! Dark Tag expansion."""
    line_obj = context.get("line") or context.get("l")
    if line_obj is not None:
        from domain.ass_kinetics import extract_line_org_props
        org = extract_line_org_props(line_obj)
        return {
            "color1": org["color1_org"],
            "color2": org["color2_org"],
            "color3": org["color3_org"],
            "color4": org["color4_org"],
            "alpha": org["alpha_org"],
            "alpha1": org["alpha1_org"],
            "alpha2": org["alpha2_org"],
            "alpha3": org["alpha3_org"],
            "alpha4": org["alpha4_org"],
            "fontname": org["fontname_org"],
            "fontsize": _fmt_num(org["fontsize_org"]),
            "scale_x": _fmt_num(org["scale_x_org"]),
            "scale_y": _fmt_num(org["scale_y_org"]),
            "spacing": _fmt_num(org["spacing_org"]),
            "bold": str(org["bold_org"]),
            "italic": str(org["italic_org"]),
            "underline": str(org["underline_org"]),
            "strikeout": str(org["strikeout_org"]),
            "encoding": str(org["encoding_org"]),
            "q": str(org["q_org"]),
            "align": str(org["align_org"]),
            "frz": _fmt_num(org["frz_org"]),
            "frx": _fmt_num(org["frx_org"]),
            "fry": _fmt_num(org["fry_org"]),
            "fax": _fmt_num(org["fax_org"]),
            "fay": _fmt_num(org["fay_org"]),
            "pos": org["pos_org"],
            "org": org["org_org"],
            "outline": _fmt_num(org["outline_org"]),
            "xbord": _fmt_num(org["xbord_org"]),
            "ybord": _fmt_num(org["ybord_org"]),
            "shadow": _fmt_num(org["shadow_org"]),
            "xshad": _fmt_num(org["xshad_org"]),
            "yshad": _fmt_num(org["yshad_org"]),
            "blur": _fmt_num(org["blur_org"]),
            "be": _fmt_num(org["be_org"]),
            "fad": org["fad_org"],
            "clip": org["clip_org"],
            "iclip": org["iclip_org"],
        }
    return {
        "color1": style_defaults["color1"],
        "color2": style_defaults["color2"],
        "color3": style_defaults["color3"],
        "color4": style_defaults["color4"],
        "alpha": "&H00&",
        "alpha1": style_defaults["alpha1"],
        "alpha2": style_defaults["alpha2"],
        "alpha3": style_defaults["alpha3"],
        "alpha4": style_defaults["alpha4"],
        "fontname": style_defaults["fontname"],
        "fontsize": style_defaults["fontsize"],
        "scale_x": style_defaults["scale_x"],
        "scale_y": style_defaults["scale_y"],
        "spacing": style_defaults["spacing"],
        "bold": style_defaults["bold"],
        "italic": style_defaults["italic"],
        "underline": style_defaults["underline"],
        "strikeout": style_defaults["strikeout"],
        "encoding": "1",
        "q": "0",
        "align": style_defaults["align"],
        "frz": style_defaults["angle"],
        "frx": "0",
        "fry": "0",
        "fax": "0",
        "fay": "0",
        "pos": "",
        "org": "",
        "outline": style_defaults["outline"],
        "xbord": style_defaults["outline"],
        "ybord": style_defaults["outline"],
        "shadow": style_defaults["shadow"],
        "xshad": style_defaults["shadow"],
        "yshad": style_defaults["shadow"],
        "blur": "0",
        "be": "0",
        "fad": "",
        "clip": "",
        "iclip": "",
    }


def expand_custom_dark_tags(text: str, context: Optional[Dict[str, Any]] = None) -> str:
    """
    Expands composite tags, style restoration tags (~), stochastic tags (\\tagR),
    auto-origin rotation Dark Tags, and style ratio tags to pure canonical ASS syntax.
    """
    if not text or "\\" not in text:
        return text

    if (
        "~" not in text
        and "R(" not in text
        and "!line." not in text
        and "\\f" not in text
        and "\\xy" not in text
        and "\\bs" not in text
        and "\\alpha" not in text
        and not (("c" in text or "a" in text) and ("1" in text or "2" in text or "3" in text or "4" in text))
    ):
        return text

    if not isinstance(context, dict):
        context = {}

    s = text
    need_style_props = (
        "~" in s
        or "R(" in s
        or "!line." in s
        or ("r" in s and "\\f" in s)
    )
    need_origin = ("o" in s and "\\fr" in s) or "R(" in s

    style_props = _get_context_style_props(context) if need_style_props else None
    ox, oy = _get_context_origin(context) if need_origin else ("0", "0")

    if style_props is not None:
        style_color1_clean = style_props["color1_clean"]
        style_color2_clean = style_props["color2_clean"]
        style_color3_clean = style_props["color3_clean"]
        style_color4_clean = style_props["color4_clean"]
        style_alpha1 = style_props["alpha1"]
        style_alpha2 = style_props["alpha2"]
        style_alpha3 = style_props["alpha3"]
        style_alpha4 = style_props["alpha4"]
        style_scale_x = style_props["scale_x_str"]
        style_scale_y = style_props["scale_y_str"]
        style_fontsize = style_props["fontsize_str"]
        style_spacing = style_props["spacing"]
        style_outline = style_props["outline"]
        style_shadow = style_props["shadow"]
        style_angle = style_props["angle"]
        style_fontname = style_props["fontname"]
        style_align = style_props["align"]
        style_bold = style_props["bold"]
        style_italic = style_props["italic"]
        style_underline = style_props["underline"]
        style_strikeout = style_props["strikeout"]
        style_scale_x_num = style_props["scale_x"]
        style_scale_y_num = style_props["scale_y"]
        style_fontsize_num = style_props["fontsize"]

    def _replace_stochastic_tag(tag_name: str, body: str) -> str:
        args_str = body.strip()
        args = _split_top_level_commas(args_str) if args_str else []

        eval_globals = _get_eval_globals()
        eval_locals = _prepare_eval_locals(context)

        m_multi_c = _RE_MULTI_C_TAG.match(tag_name)
        if m_multi_c or tag_name == "c":
            if len(args) >= 2:
                v1 = eval_python_expr(args[0], context, args[0])
                v2 = eval_python_expr(args[1], context, args[1])
                c1_arg = f"&H{int(v1):06X}&" if isinstance(v1, (int, float)) else str(v1)
                c2_arg = f"&H{int(v2):06X}&" if isinstance(v2, (int, float)) else str(v2)
                rcol_fn = eval_locals.get("Rcolor")
                col = _clean_ass_color(rcol_fn(c1_arg, c2_arg)) if callable(rcol_fn) else eval_globals["random_color"]()
            else:
                col = eval_globals["random_color"]()
            if tag_name == "c":
                return f"\\c{col}"
            return "".join(f"\\{digit}c{col}" for digit in m_multi_c.group(1))

        m_multi_a = _RE_MULTI_A_TAG.match(tag_name)
        if m_multi_a or tag_name in ("a", "alpha"):
            if args:
                min_v = float(eval_python_expr(args[0], context, 0)) if len(args) > 0 else 0.0
                max_v = float(eval_python_expr(args[1], context, 255)) if len(args) > 1 else 255.0
                step_v = float(eval_python_expr(args[2], context, 1)) if len(args) > 2 else 1.0
                r_fn = eval_locals.get("R", lambda a, b, c: random.randint(int(a), int(b)))
                val = r_fn(min_v, max_v, step_v)
                alp = _format_ass_alpha(val)
            else:
                alp = eval_globals["random_alpha"]()
            if tag_name in ("a", "alpha"):
                return f"\\alpha{alp}"
            return "".join(f"\\{digit}a{alp}" for digit in m_multi_a.group(1))

        min_v = float(eval_python_expr(args[0], context, 0)) if len(args) > 0 else 0.0
        max_v = float(eval_python_expr(args[1], context, 100)) if len(args) > 1 else 100.0
        step_v = float(eval_python_expr(args[2], context, 1)) if len(args) > 2 else 1.0

        r_fn = eval_locals.get("R", lambda a, b, c: random.randint(int(a), int(b)))
        rand_num = r_fn(min_v, max_v, step_v)
        rand_val = _fmt_num(rand_num)

        if tag_name == "fscxy": return f"\\fscx{rand_val}\\fscy{rand_val}"
        if tag_name == "faxy": return f"\\fax{rand_val}\\fay{rand_val}"
        if tag_name == "frxyz": return f"\\frx{rand_val}\\fry{rand_val}\\frz{rand_val}"
        if tag_name == "frxy": return f"\\frx{rand_val}\\fry{rand_val}"
        if tag_name == "frxz": return f"\\frx{rand_val}\\frz{rand_val}"
        if tag_name == "fryz": return f"\\fry{rand_val}\\frz{rand_val}"
        if tag_name == "xybord": return f"\\xbord{rand_val}\\ybord{rand_val}"
        if tag_name == "xyshad": return f"\\xshad{rand_val}\\yshad{rand_val}"
        if tag_name == "bs": return f"\\bord{rand_val}\\shad{rand_val}"

        # Auto-origin stochastic rotations
        if tag_name in ("fro", "frzo"): return f"\\org({ox},{oy})\\frz{rand_val}"
        if tag_name == "frxo": return f"\\org({ox},{oy})\\frx{rand_val}"
        if tag_name == "fryo": return f"\\org({ox},{oy})\\fry{rand_val}"
        if tag_name == "frxyo": return f"\\org({ox},{oy})\\frx{rand_val}\\fry{rand_val}"
        if tag_name == "frxzo": return f"\\org({ox},{oy})\\frx{rand_val}\\frz{rand_val}"
        if tag_name == "fryzo": return f"\\org({ox},{oy})\\fry{rand_val}\\frz{rand_val}"
        if tag_name == "frxyzo": return f"\\org({ox},{oy})\\frx{rand_val}\\fry{rand_val}\\frz{rand_val}"

        # Style ratio stochastic tags
        if tag_name == "fscxyr":
            ratio = float(rand_num)
            return f"\\fscx{_fmt_num(style_scale_x_num * ratio)}\\fscy{_fmt_num(style_scale_y_num * ratio)}"
        if tag_name == "fscxr":
            ratio = float(rand_num)
            return f"\\fscx{_fmt_num(style_scale_x_num * ratio)}"
        if tag_name == "fscyr":
            ratio = float(rand_num)
            return f"\\fscy{_fmt_num(style_scale_y_num * ratio)}"
        if tag_name == "fsr":
            ratio = float(rand_num)
            return f"\\fs{_fmt_num(style_fontsize_num * ratio)}"

        return f"\\{tag_name}{rand_val}"

    if "R(" in s:
        s = _replace_balanced_parens_tags(s, _RE_STOCHASTIC_TAG, _replace_stochastic_tag)

    if "!line." in s:
        line_tag_map = _build_line_tag_ref_map(context, {
            "color1": style_color1_clean,
            "color2": style_color2_clean,
            "color3": style_color3_clean,
            "color4": style_color4_clean,
            "alpha1": style_alpha1,
            "alpha2": style_alpha2,
            "alpha3": style_alpha3,
            "alpha4": style_alpha4,
            "fontname": style_fontname,
            "fontsize": style_fontsize,
            "scale_x": style_scale_x,
            "scale_y": style_scale_y,
            "spacing": style_spacing,
            "bold": style_bold,
            "italic": style_italic,
            "underline": style_underline,
            "strikeout": style_strikeout,
            "align": style_align,
            "angle": style_angle,
            "outline": style_outline,
            "shadow": style_shadow,
        })
        s = _RE_LINE_PAREN_TAG_REF.sub(
            lambda m: f"\\{m.group(1)}({line_tag_map[m.group(2)]})" if line_tag_map.get(m.group(2)) else "",
            s,
        )
        s = _RE_LINE_TAG_REF.sub(
            lambda m: line_tag_map[m.group(1)] if m.group(1) in line_tag_map else m.group(0),
            s,
        )

    if "~" in s:
        tag_restorations = [
            (r'\c~', f"\\c{style_color1_clean}"),
            (r'\alpha~', r"\alpha&H00&"),
            (r'\fscxy~', f"\\fscx{style_scale_x}\\fscy{style_scale_y}"),
            (r'\fscx~', f"\\fscx{style_scale_x}"),
            (r'\fscy~', f"\\fscy{style_scale_y}"),
            (r'\fs~', f"\\fs{style_fontsize}"),
            (r'\fsp~', f"\\fsp{style_spacing}"),
            (r'\fn~', f"\\fn{style_fontname}"),
            (r'\an~', f"\\an{style_align}"),
            (r'\xybord~', f"\\xbord{style_outline}\\ybord{style_outline}"),
            (r'\xbord~', f"\\xbord{style_outline}"),
            (r'\ybord~', f"\\ybord{style_outline}"),
            (r'\bord~', f"\\bord{style_outline}"),
            (r'\xyshad~', f"\\xshad{style_shadow}\\yshad{style_shadow}"),
            (r'\xshad~', f"\\xshad{style_shadow}"),
            (r'\yshad~', f"\\yshad{style_shadow}"),
            (r'\shad~', f"\\shad{style_shadow}"),
            (r'\bs~', f"\\bord{style_outline}\\shad{style_shadow}"),
            (r'\frxyz~', f"\\frx0\\fry0\\frz{style_angle}"),
            (r'\frxy~', r"\frx0\fry0"),
            (r'\frxz~', f"\\frx0\\frz{style_angle}"),
            (r'\fryz~', f"\\fry0\\frz{style_angle}"),
            (r'\frz~', f"\\frz{style_angle}"),
            (r'\fr~', f"\\fr{style_angle}"),
            (r'\frx~', r"\frx0"),
            (r'\fry~', r"\fry0"),
            (r'\blur~', r"\blur0"),
            (r'\be~', r"\be0"),
            (r'\faxy~', r"\fax0\fay0"),
            (r'\fax~', r"\fax0"),
            (r'\fay~', r"\fay0"),
            (r'\b~', f"\\b{style_bold}"),
            (r'\i~', f"\\i{style_italic}"),
            (r'\u~', f"\\u{style_underline}"),
            (r'\s~', f"\\s{style_strikeout}"),
        ]

        for literal_pat, repl in tag_restorations:
            s = s.replace(literal_pat, repl)

        style_colors = {"1": style_color1_clean, "2": style_color2_clean, "3": style_color3_clean, "4": style_color4_clean}
        style_alphas = {"1": style_alpha1, "2": style_alpha2, "3": style_alpha3, "4": style_alpha4}

        s = _RE_MULTI_C_TILDE.sub(lambda m: "".join(f"\\{d}c{style_colors.get(d, style_color1_clean)}" for d in m.group(1)), s)
        s = _RE_MULTI_A_TILDE.sub(lambda m: "".join(f"\\{d}a{style_alphas.get(d, '&H00&')}" for d in m.group(1)), s)

    # Style ratio tags (direct numeric value)
    if "r" in s and "\\f" in s:
        s = _RE_FSCXYR.sub(lambda m: f"\\fscx{_fmt_num(style_scale_x_num * float(m.group(1)))}\\fscy{_fmt_num(style_scale_y_num * float(m.group(1)))}", s)
        s = _RE_FSCXR.sub(lambda m: f"\\fscx{_fmt_num(style_scale_x_num * float(m.group(1)))}", s)
        s = _RE_FSCYR.sub(lambda m: f"\\fscy{_fmt_num(style_scale_y_num * float(m.group(1)))}", s)
        s = _RE_FSR.sub(lambda m: f"\\fs{_fmt_num(style_fontsize_num * float(m.group(1)))}", s)

    # Auto-origin rotations (direct numeric value)
    if "o" in s and "\\fr" in s:
        s = _RE_FRXYZO.sub(lambda m: f"\\org({ox},{oy})\\frx{m.group(1)}\\fry{m.group(1)}\\frz{m.group(1)}", s)
        s = _RE_FRXYO.sub(lambda m: f"\\org({ox},{oy})\\frx{m.group(1)}\\fry{m.group(1)}", s)
        s = _RE_FRXZO.sub(lambda m: f"\\org({ox},{oy})\\frx{m.group(1)}\\frz{m.group(1)}", s)
        s = _RE_FRYZO.sub(lambda m: f"\\org({ox},{oy})\\fry{m.group(1)}\\frz{m.group(1)}", s)
        s = _RE_FRXO.sub(lambda m: f"\\org({ox},{oy})\\frx{m.group(1)}", s)
        s = _RE_FRYO.sub(lambda m: f"\\org({ox},{oy})\\fry{m.group(1)}", s)
        s = _RE_FRZO.sub(lambda m: f"\\org({ox},{oy})\\frz{m.group(1)}", s)
        s = _RE_FRO.sub(lambda m: f"\\org({ox},{oy})\\frz{m.group(1)}", s)

    # Standard composite tags
    if "\\f" in s or "\\xy" in s or "\\bs" in s:
        if any(k in s for k in ("fscxy", "faxy", "frxyz", "frxy", "frxz", "fryz", "xybord", "xyshad", "bs")):
            s = _RE_FSCXY.sub(lambda m: f"\\fscx{m.group(1)}\\fscy{m.group(1)}", s)
            s = _RE_FAXY.sub(lambda m: f"\\fax{m.group(1)}\\fay{m.group(1)}", s)
            s = _RE_FRXYZ.sub(lambda m: f"\\frx{m.group(1)}\\fry{m.group(1)}\\frz{m.group(1)}", s)
            s = _RE_FRXY.sub(lambda m: f"\\frx{m.group(1)}\\fry{m.group(1)}", s)
            s = _RE_FRXZ.sub(lambda m: f"\\frx{m.group(1)}\\frz{m.group(1)}", s)
            s = _RE_FRYZ.sub(lambda m: f"\\fry{m.group(1)}\\frz{m.group(1)}", s)
            s = _RE_XYBORD.sub(lambda m: f"\\xbord{m.group(1)}\\ybord{m.group(1)}", s)
            s = _RE_XYSHAD.sub(lambda m: f"\\xshad{m.group(1)}\\yshad{m.group(1)}", s)
            s = _RE_BS.sub(lambda m: f"\\bord{m.group(1)}\\shad{m.group(1)}", s)

    if "c" in s and ("1" in s or "2" in s or "3" in s or "4" in s):
        s = _COLOR_VAL_RE.sub(lambda m: f"\\{m.group(1)}c{_clean_ass_color(m.group(2))}", s)
        s = _DARK_COLOR_VAL_RE.sub(lambda m: "".join(f"\\{d}c{_clean_ass_color(m.group(2))}" for d in m.group(1)), s)

    if "\\alpha" in s or ("a" in s and ("1" in s or "2" in s or "3" in s or "4" in s)):
        s = _ALPHA_VAL_RE.sub(lambda m: "".join(f"\\{d}a{_format_ass_alpha(m.group(2))}" for d in m.group(1)), s)
        s = _STANDALONE_ALPHA_RE.sub(lambda m: f"\\{m.group(1)}{_format_ass_alpha(m.group(2))}", s)

    return s


def evaluate_tag_parentheses(text: str, context: Optional[Dict[str, Any]] = None) -> str:
    """
    Evaluates dynamic expressions, formulas, and functions within ASS tag parentheses.

    Handles specialised tag families:
    1. Temporal context transforms:
       - '\\te([st,] et, [accel,] \\tags)': End-relative transform calculating start/end times
         relative to total duration ('total_dur - t2', 'total_dur - t1').
       - '\\ts(...)', '\\tc(...)', '\\tw(...)': Relative transforms anchored to syllable start,
         character start, or word start respectively.
    2. Standard ASS transforms ('\\t(...)') and recursive Dark Tag evaluation:
       - Supports both standard time keyframes ('\\t(t1, t2, \\tags)') and parameterless transforms ('\\t(\\tags)').
    3. Rectangular and vector clipping tags ('\\clip(...)', '\\iclip(...)'):
       - Substitutes the 'center' keyword with active unit coordinates ('center, middle').
       - Preserves raw ASSdraw drawing commands ('m ...') intact.
    4. Coordinate and positioning tags ('\\pos(...)', '\\move(...)', '\\org(...)', '\\fad(...)', '\\fade(...)'):
       - Evaluates numeric expressions for each comma-separated argument.
    5. Single and composite tags with embedded expressions:
       - Symmetrical pairs: '\\fscxy(...)', '\\faxy(...)', '\\xybord(...)', '\\xyshad(...)', '\\bs(...)'.
       - 3D rotations: '\\frxyz(...)', '\\frxy(...)', '\\frxz(...)', '\\fryz(...)'.
       - Auto-origin rotations: '\\fro(...)', '\\frzo(...)', '\\frxyzo(...)'.
       - Style ratio scaling: '\\fscxyr(...)', '\\fscxr(...)', '\\fscyr(...)', '\\fsr(...)'.
       - Multi-channel colour and alpha: '\\134c(...)', '\\13a(...)'.

    Args:
        text: Subtitle string or tag block containing parenthesised ASS tags.
        context: Active DAG context dictionary providing metrics, origins, and style properties.

    Returns:
        str: String with all parenthesised tag arguments evaluated to canonical ASS numeric or hex values.
    """
    if not text or "\\" not in text or "(" not in text:
        return text

    if not isinstance(context, dict):
        context = {}

    style_props_cache: Optional[Dict[str, Any]] = None
    origin_cache: Optional[tuple[str, str]] = None

    def _lazy_style_props() -> Dict[str, Any]:
        nonlocal style_props_cache
        if style_props_cache is None:
            style_props_cache = _get_context_style_props(context)
        return style_props_cache

    def _lazy_origin() -> tuple[str, str]:
        nonlocal origin_cache
        if origin_cache is None:
            origin_cache = _get_context_origin(context)
        return origin_cache

    active_unit = context.get("active_unit") or context.get("syl") or context.get("char") or context.get("word")
    unit_dur = getattr(active_unit, "dur", getattr(active_unit, "duration", context.get("dur", context.get("duration", 0.0)))) if active_unit else context.get("dur", context.get("duration", 0.0))
    fx_obj = context.get("fx")
    total_dur = getattr(fx_obj, "dur", unit_dur) if fx_obj else unit_dur

    s = text

    def _eval_context_time_transform(tag_prefix: str, body: str) -> str:
        tag_start_idx = body.find("\\")
        if tag_start_idx != -1:
            times_part = body[:tag_start_idx].strip().rstrip(",")
            tags_part = body[tag_start_idx:].strip()

            eval_tags = evaluate_isolated_ternaries(tags_part, context)
            eval_tags = expand_custom_dark_tags(eval_tags, context)
            eval_tags = evaluate_tag_parentheses(eval_tags, context)

            if not times_part:
                return f"\\t({eval_tags})"

            time_args = _split_top_level_commas(times_part)
            eval_nums = [float(eval_pyxis_expr(arg, context, default=0)) for arg in time_args]

            if tag_prefix == "te":
                if len(eval_nums) >= 2:
                    t1, t2 = eval_nums[0], eval_nums[1]
                    st = max(0.0, float(total_dur) - t2)
                    et = max(0.0, float(total_dur) - t1)
                    if len(eval_nums) >= 3:
                        return f"\\t({_fmt_num(st)}, {_fmt_num(et)}, {_fmt_num(eval_nums[2])}, {eval_tags})"
                    return f"\\t({_fmt_num(st)}, {_fmt_num(et)}, {eval_tags})"
                elif len(eval_nums) == 1:
                    t = eval_nums[0]
                    st = max(0.0, float(total_dur) - t)
                    return f"\\t({_fmt_num(st)}, {_fmt_num(total_dur)}, {eval_tags})"
            elif tag_prefix in ("ts", "tc", "tw"):
                target_obj = context.get("syl" if tag_prefix == "ts" else ("char" if tag_prefix == "tc" else "word"), active_unit)
                if tag_prefix == "ts":
                    base_st = float(getattr(target_obj, "syl_start", getattr(target_obj, "start_time", 0.0)) if target_obj else 0.0)
                elif tag_prefix == "tc":
                    base_st = float(getattr(target_obj, "char_start", getattr(target_obj, "start_time", 0.0)) if target_obj else 0.0)
                else:
                    base_st = float(getattr(target_obj, "word_start", getattr(target_obj, "start_time", 0.0)) if target_obj else 0.0)
                if len(eval_nums) >= 2:
                    st = base_st + eval_nums[0]
                    et = base_st + eval_nums[1]
                    if len(eval_nums) >= 3:
                        return f"\\t({_fmt_num(st)}, {_fmt_num(et)}, {_fmt_num(eval_nums[2])}, {eval_tags})"
                    return f"\\t({_fmt_num(st)}, {_fmt_num(et)}, {eval_tags})"
                elif len(eval_nums) == 1:
                    st = base_st
                    et = base_st + eval_nums[0]
                    return f"\\t({_fmt_num(st)}, {_fmt_num(et)}, {eval_tags})"

            eval_times = [_fmt_num(n) for n in eval_nums]
            return f"\\t({', '.join(eval_times)}, {eval_tags})"
        else:
            args = _split_top_level_commas(body)
            eval_args = [_fmt_num(eval_pyxis_expr(a, context, default=a)) for a in args]
            return f"\\t({', '.join(eval_args)})"

    if "\\te(" in s or "\\ts(" in s or "\\tc(" in s or "\\tw(" in s:
        s = _replace_balanced_parens_tags(s, _RE_TIME_TRANSFORM_TAG, _eval_context_time_transform)

    def _eval_t_tag(tag_name: str, body: str) -> str:
        body_clean = body.strip()
        tag_start_idx = body_clean.find("\\")
        if tag_start_idx != -1:
            times_part = body_clean[:tag_start_idx].strip().rstrip(",")
            tags_part = body_clean[tag_start_idx:].strip()

            eval_tags = evaluate_isolated_ternaries(tags_part, context)
            eval_tags = expand_custom_dark_tags(eval_tags, context)
            eval_tags = evaluate_tag_parentheses(eval_tags, context)

            if not times_part:
                return f"\\t({eval_tags})"

            time_args = _split_top_level_commas(times_part)
            eval_times = []
            for arg in time_args:
                res = eval_pyxis_expr(arg, context, default=arg)
                eval_times.append(_fmt_num(res))

            return f"\\t({', '.join(eval_times)}, {eval_tags})"
        else:
            args = _split_top_level_commas(body_clean)
            eval_args = []
            for arg in args:
                res = eval_pyxis_expr(arg, context, default=arg)
                eval_args.append(_fmt_num(res))
            return f"\\t({', '.join(eval_args)})"

    if "\\t(" in s:
        s = _replace_balanced_parens_tags(s, _RE_T_TAG, _eval_t_tag)

    def _eval_clip_tag(tag_name: str, body: str) -> str:
        args_str = body.strip()
        if "center" in args_str.lower() and ("m " in args_str or "," not in args_str):
            center_x = getattr(active_unit, "center", context.get("x", 0.0))
            middle_y = getattr(active_unit, "middle", context.get("y", 0.0))
            args_clean = _RE_CENTER_WORD_CI.sub(f"{center_x}, {middle_y}", args_str)
            return f"\\{tag_name}({args_clean})"

        args = _split_top_level_commas(args_str)
        has_space = ", " in args_str
        sep = ", " if has_space else ","

        if len(args) == 4:
            eval_args = [_fmt_num(eval_pyxis_expr(a, context, default=a)) for a in args]
            return f"\\{tag_name}({sep.join(eval_args)})"
        elif len(args) == 2:
            eval_args = []
            for a in args:
                if "m " in a:
                    eval_args.append(a)
                else:
                    eval_args.append(_fmt_num(eval_pyxis_expr(a, context, default=a)))
            return f"\\{tag_name}({sep.join(eval_args)})"
        elif len(args) == 1:
            from domain.clipper_engine import ClipperEngine
            if "m " in args[0]:
                return f"\\{tag_name}({ClipperEngine.format_clip_payload(args[0])})"
            res_0 = eval_pyxis_expr(args[0], context, default=args[0])
            res_str = _fmt_num(res_0)
            if "m " in str(res_str):
                res_str = ClipperEngine.format_clip_payload(str(res_str))
            return f"\\{tag_name}({res_str})"

        return f"\\{tag_name}({args_str})"

    if "clip(" in s:
        s = _replace_balanced_parens_tags(s, _RE_CLIP_TAG, _eval_clip_tag)

    def _eval_multi_arg_tag(tag_name: str, body: str) -> str:
        args_str = body.strip()
        has_space = ", " in args_str
        sep = ", " if has_space else ","
        args = _split_top_level_commas(args_str)
        eval_args = []
        for a in args:
            evaluated = eval_pyxis_expr(a, context, default=a)
            if tag_name in ("pos", "move", "org", "fad", "fade"):
                from domain.utils import to_pyxis_num
                parsed_num = to_pyxis_num(evaluated, default=None)
                if parsed_num is None:
                    print(f"[Pyxis Tag Evaluator Warning] Non-numeric argument '{a}' in \\{tag_name}(...) resolved to '{evaluated}'; falling back to 0.", flush=True)
                    evaluated = 0
                else:
                    evaluated = parsed_num
            eval_args.append(_fmt_num(evaluated))
        return f"\\{tag_name}({sep.join(eval_args)})"

    if "\\pos(" in s or "\\move(" in s or "\\org(" in s or "\\fad(" in s or "\\fade(" in s:
        s = _replace_balanced_parens_tags(s, _RE_MULTI_ARG_TAG, _eval_multi_arg_tag)

    def _eval_single_tag(tag_name: str, body: str) -> str:
        expr = body.strip()
        top_args = _split_top_level_commas(expr)

        if len(top_args) > 1:
            eval_vals = [eval_pyxis_expr(a, context, default=a) for a in top_args]
            fmt_vals = [_fmt_num(v) if isinstance(v, (int, float)) else str(v) for v in eval_vals]
            v0 = fmt_vals[0]
            v1 = fmt_vals[1] if len(fmt_vals) > 1 else v0
            v2 = fmt_vals[2] if len(fmt_vals) > 2 else v1

            if tag_name == "fscxy": return f"\\fscx{v0}\\fscy{v1}"
            if tag_name == "faxy": return f"\\fax{v0}\\fay{v1}"
            if tag_name == "xybord": return f"\\xbord{v0}\\ybord{v1}"
            if tag_name == "xyshad": return f"\\xshad{v0}\\yshad{v1}"
            if tag_name == "bs": return f"\\bord{v0}\\shad{v1}"
            if tag_name == "frxy": return f"\\frx{v0}\\fry{v1}"
            if tag_name == "frxz": return f"\\frx{v0}\\frz{v1}"
            if tag_name == "fryz": return f"\\fry{v0}\\frz{v1}"
            if tag_name == "frxyz": return f"\\frx{v0}\\fry{v1}\\frz{v2}"
            if tag_name == "frxyo": ox, oy = _lazy_origin(); return f"\\org({ox},{oy})\\frx{v0}\\fry{v1}"
            if tag_name == "frxzo": ox, oy = _lazy_origin(); return f"\\org({ox},{oy})\\frx{v0}\\frz{v1}"
            if tag_name == "fryzo": ox, oy = _lazy_origin(); return f"\\org({ox},{oy})\\fry{v0}\\frz{v1}"
            if tag_name == "frxyzo": ox, oy = _lazy_origin(); return f"\\org({ox},{oy})\\frx{v0}\\fry{v1}\\frz{v2}"
            if tag_name == "fscxyr":
                try:
                    sp = _lazy_style_props()
                    rx = float(eval_vals[0])
                    ry = float(eval_vals[1])
                    return f"\\fscx{_fmt_num(sp['scale_x'] * rx)}\\fscy{_fmt_num(sp['scale_y'] * ry)}"
                except (ValueError, TypeError):
                    pass

        res = eval_pyxis_expr(expr, context, default=expr)

        m_multi_c = _RE_MULTI_C_TAG.match(tag_name)
        if m_multi_c or tag_name == "c":
            c_val = _clean_ass_color(res)
            if tag_name == "c":
                return f"\\c{c_val}"
            return "".join(f"\\{digit}c{c_val}" for digit in m_multi_c.group(1))

        m_multi_a = _RE_MULTI_A_TAG.match(tag_name)
        if m_multi_a or tag_name in ("a", "alpha"):
            a_val = _format_ass_alpha(res)
            if tag_name in ("a", "alpha"):
                return f"\\alpha{a_val}"
            return "".join(f"\\{digit}a{a_val}" for digit in m_multi_a.group(1))

        fmt_res = _fmt_num(res) if isinstance(res, (int, float)) else str(res)

        # Auto-origin rotations (evaluated)
        if tag_name in ("fro", "frzo"): ox, oy = _lazy_origin(); return f"\\org({ox},{oy})\\frz{fmt_res}"
        if tag_name == "frxo": ox, oy = _lazy_origin(); return f"\\org({ox},{oy})\\frx{fmt_res}"
        if tag_name == "fryo": ox, oy = _lazy_origin(); return f"\\org({ox},{oy})\\fry{fmt_res}"
        if tag_name == "frxyo": ox, oy = _lazy_origin(); return f"\\org({ox},{oy})\\frx{fmt_res}\\fry{fmt_res}"
        if tag_name == "frxzo": ox, oy = _lazy_origin(); return f"\\org({ox},{oy})\\frx{fmt_res}\\frz{fmt_res}"
        if tag_name == "fryzo": ox, oy = _lazy_origin(); return f"\\org({ox},{oy})\\fry{fmt_res}\\frz{fmt_res}"
        if tag_name == "frxyzo": ox, oy = _lazy_origin(); return f"\\org({ox},{oy})\\frx{fmt_res}\\fry{fmt_res}\\frz{fmt_res}"

        # Style ratio tags (evaluated)
        if tag_name in ("fscxyr", "fscxr", "fscyr", "fsr"):
            try:
                sp = _lazy_style_props()
                f_ratio = float(res)
                if tag_name == "fscxyr": return f"\\fscx{_fmt_num(sp['scale_x'] * f_ratio)}\\fscy{_fmt_num(sp['scale_y'] * f_ratio)}"
                if tag_name == "fscxr": return f"\\fscx{_fmt_num(sp['scale_x'] * f_ratio)}"
                if tag_name == "fscyr": return f"\\fscy{_fmt_num(sp['scale_y'] * f_ratio)}"
                if tag_name == "fsr": return f"\\fs{_fmt_num(sp['fontsize'] * f_ratio)}"
            except (ValueError, TypeError):
                pass

        # Standard composite tags
        if tag_name == "fscxy": return f"\\fscx{fmt_res}\\fscy{fmt_res}"
        if tag_name == "faxy": return f"\\fax{fmt_res}\\fay{fmt_res}"
        if tag_name == "frxyz": return f"\\frx{fmt_res}\\fry{fmt_res}\\frz{fmt_res}"
        if tag_name == "frxy": return f"\\frx{fmt_res}\\fry{fmt_res}"
        if tag_name == "frxz": return f"\\frx{fmt_res}\\frz{fmt_res}"
        if tag_name == "fryz": return f"\\fry{fmt_res}\\frz{fmt_res}"
        if tag_name == "xybord": return f"\\xbord{fmt_res}\\ybord{fmt_res}"
        if tag_name == "xyshad": return f"\\xshad{fmt_res}\\yshad{fmt_res}"
        if tag_name == "bs": return f"\\bord{fmt_res}\\shad{fmt_res}"

        return f"\\{tag_name}{fmt_res}"

    if "(" in s and "\\" in s:
        s = _replace_balanced_parens_tags(s, _RE_SINGLE_PAREN_TAG, _eval_single_tag)

    return s


def clean_tag_block_whitespace(block_str: str) -> str:
    """
    Cleans redundant whitespace within ASS override tag blocks {...} or tag sequences.

    Processing Rules:
    1. Trims leading and trailing whitespace immediately following '{' and preceding '}'.
    2. Removes whitespace separating contiguous tags (e.g. '\\pos(10,10)   \\blur2' -> '\\pos(10,10)\\blur2').
    3. Collapses spaces around commas and inside parentheses for non-vector tags
       (e.g. '\\pos( 10 , 20 )' -> '\\pos(10,20)', '\\t( 0 , 150 , \\blur2 )' -> '\\t(0,150,\\blur2)').
    4. Strictly preserves required spatial whitespace in vector clipping paths within '\\clip(m ...)' or '\\iclip(m ...)'.

    Args:
        block_str: ASS tag block or segment to sanitise.

    Returns:
        str: Compacted ASS tag block optimising file size and libass parsing efficiency.
    """
    if not block_str or "\\" not in block_str:
        return block_str

    if " " not in block_str and "\t" not in block_str and "\n" not in block_str:
        return block_str

    s = block_str

    # Determine if 's' is a single contiguous block enclosed in {...}
    has_outer_braces = False
    if s.startswith("{") and s.endswith("}"):
        d = 0
        in_q = None
        match_idx = -1
        for idx, ch in enumerate(s):
            if in_q:
                if ch == '\\' and idx + 1 < len(s):
                    continue
                elif ch == in_q:
                    in_q = None
            elif ch in ('"', "'"):
                in_q = ch
            elif ch == '{':
                d += 1
            elif ch == '}':
                d -= 1
                if d == 0:
                    match_idx = idx
                    break
        if match_idx == len(s) - 1:
            has_outer_braces = True

    if has_outer_braces:
        inner = s[1:-1].strip()
    else:
        inner = s.strip()

    def _clean_parens(tag_name: str, args_str: str) -> str:
        args_clean_body = args_str.strip()
        if tag_name in ("clip", "iclip") and _RE_CLIP_DRAW_MOVE.search(args_clean_body):
            args_clean = _RE_HORIZ_WS.sub(' ', args_clean_body)
            return f"\\{tag_name}({args_clean})"

        args_clean = _replace_balanced_parens_tags(args_clean_body, _RE_TAG_PARENS, _clean_parens)
        # Protect quoted function arguments from comma/space stripping
        args_clean = _transform_outside_quotes(args_clean, lambda txt: _RE_COMMA_SPACES.sub(',', _RE_SLASH_SPACES.sub(r'\\', txt)))
        return f"\\{tag_name}({args_clean})"

    if "(" in inner:
        inner = _replace_balanced_parens_tags(inner, _RE_TAG_PARENS, _clean_parens)
    inner = _transform_outside_quotes(inner, lambda txt: _RE_SLASH_SPACES.sub(r'\\', txt))
    inner = inner.strip()

    if has_outer_braces:
        return f"{{{inner}}}"
    return inner


def eval_string_template(template_str: Any, context: Optional[Dict[str, Any]] = None) -> str:
    """
    Master pipeline evaluator for strings, expressions, and composite tags in Pyxis Nodes.

    Executes the 5-stage canonical evaluation pipeline:
    1. Unit shortcut expansion: Converts '10f' (frames to ms) and '2r' (resolution ratio scaling).
    2. Isolated ternary and callable reduction: Evaluates '(...)' expressions not preceded by ASS tags.
    3. Dark Tag expansion: Unrolls composite tags, style restoration ('~'), and stochastic calls ('\\tagR').
    4. Parenthesised tag evaluation: Computes formulas inside '\\pos(...)', '\\t(...)', '\\te(...)', etc.
    5. Tag block whitespace cleanup: Compacts whitespace between tags and within tag brackets.

    Args:
        template_str: Source template string or expression.
        context: Active DAG runtime context dictionary.

    Returns:
        str: Fully evaluated and sanitised ASS override string ready for dialogue rendering.
    """
    if template_str is None:
        return ""
    raw = str(template_str)
    if not raw:
        return ""

    if "(" not in raw and "\\" not in raw and "~" not in raw and "{" not in raw and "$" not in raw and "f" not in raw and "r" not in raw:
        return raw

    if not isinstance(context, dict):
        context = {}

    res = expand_unit_shortcuts(raw, context)

    res = evaluate_isolated_ternaries(res, context)

    res = expand_custom_dark_tags(res, context)

    res = evaluate_tag_parentheses(res, context)

    res = clean_tag_block_whitespace(res)

    return res


def evaluate_ass_line_tag_blocks(ass_text: Any, context: Optional[Dict[str, Any]] = None) -> str:
    """
    Evaluates exclusively the contents of override blocks {...} within a full ASS line.

    Features:
    - Robust brace-depth parser ignoring braces embedded inside quotes or sub-expressions.
    - Routes the interior of each '{...}' block through 'eval_string_template'.
    - Leaves plain text, punctuation, and external ASSdraw vector commands outside braces 100% untouched.

    Args:
        ass_text: Full ASS dialogue line or text string containing override tag blocks.
        context: Active DAG runtime context dictionary.

    Returns:
        str: Processed ASS line with evaluated override blocks and preserved dialogue text.
    """
    if ass_text is None:
        return ""
    raw = str(ass_text)
    if not raw or "{" not in raw:
        return raw

    if not isinstance(context, dict):
        context = {}

    out = []
    n = len(raw)
    i = 0
    while i < n:
        if raw[i] == '{':
            start = i
            d_paren = 0
            d_bracket = 0
            d_brace = 1
            in_q = None
            j = i + 1
            while j < n:
                ch = raw[j]
                if in_q:
                    if ch == '\\' and j + 1 < n:
                        j += 2
                        continue
                    elif ch == in_q:
                        in_q = None
                elif ch in ('"', "'"):
                    in_q = ch
                elif ch == '(':
                    d_paren += 1
                elif ch == ')':
                    d_paren = max(0, d_paren - 1)
                elif ch == '[':
                    d_bracket += 1
                elif ch == ']':
                    d_bracket = max(0, d_bracket - 1)
                elif ch == '{':
                    d_brace += 1
                elif ch == '}':
                    if d_paren == 0 and d_bracket == 0 and d_brace == 1:
                        d_brace = 0
                        j += 1
                        break
                    else:
                        d_brace = max(0, d_brace - 1)
                j += 1

            block = raw[start:j]
            out.append(eval_string_template(block, context))
            i = j
        else:
            out.append(raw[i])
            i += 1

    return "".join(out)


# =============================================================================
# TAG TOKENIZATION & SCOPE-AWARE MERGE ENGINE
# =============================================================================

# Known multi-letter ASS tags that must be matched as atomic tag names before
# fallback single-character prefixes.
_KNOWN_TAG_NAMES = (
    # Positional & Transformative
    "pos", "move", "org", "fade", "fad", "clip", "iclip",
    # Transform variations
    "te", "ts", "tc", "tw", "t",
    # Geometry & Scaling
    "fscx", "fscy", "fsp", "fs",
    "frz", "frx", "fry", "fr",
    "fax", "fay",
    # Font & Styling
    "fn", "fe", "b", "i", "u", "s",
    # Colors & Alphas
    "1c", "2c", "3c", "4c", "c",
    "1a", "2a", "3a", "4a", "alpha",
    # Border & Shadow
    "xbord", "ybord", "bord",
    "xshad", "yshad", "shad",
    "blur", "be",
    # Alignment & Kara
    "an", "a",
    "k", "kf", "ko", "K", "kt",
    # Drawing & Wrapping
    "pbo", "p", "q", "r"
)

# Sort longest tag names first so "fscx" matches before "fs", "frz" before "fr", etc.
_KNOWN_TAG_NAMES_SORTED = sorted(_KNOWN_TAG_NAMES, key=len, reverse=True)

# Collision key mapping to ensure conflicting / alias tags overwrite each other
# (e.g. \c overrides \1c, \fr overrides \frz, \move overrides \pos).
_COLLISION_KEY_MAP = {
    "c": "1c",
    "1c": "1c",
    "2c": "2c",
    "3c": "3c",
    "4c": "4c",
    "fr": "frz",
    "frz": "frz",
    "fry": "fry",
    "frx": "frx",
    "pos": "pos_move",
    "move": "pos_move",
    "fad": "fade",
    "fade": "fade",
    "a": "an",
    "an": "an",
}


class TagToken:
    """Represents a single parsed ASS override tag token."""

    __slots__ = ("name", "body", "raw", "is_transform", "collision_key")

    def __init__(self, name: str, body: str, raw: str, is_transform: bool = False, collision_key: str = ""):
        self.name = name
        self.body = body
        self.raw = raw
        self.is_transform = is_transform
        self.collision_key = collision_key or _COLLISION_KEY_MAP.get(name, name)

    def __repr__(self) -> str:
        return f"TagToken(name={self.name!r}, body={self.body!r}, is_transform={self.is_transform})"

    def get_nested_tokens(self) -> list:
        """If this token is a transform tag (\\t), parses and returns the tokens inside its argument block."""
        if not self.is_transform or not self.body.startswith("(") or not self.body.endswith(")"):
            return []
        inner = self.body[1:-1]
        first_slash = inner.find("\\")
        if first_slash == -1:
            return []
        tags_subpart = inner[first_slash:]
        return tokenize_ass_tags(tags_subpart)


def tokenize_ass_tags(text: str) -> list[TagToken]:
    """Tokenizes an ASS tag string or tag block into a flat list of root-level TagToken objects.

    Handles:
    - Outer curly braces: '{...}' or raw tag strings without braces.
    - Multiple tag blocks: '{...}{...}'.
    - Parenthesis depth tracking for arguments with nested commas/parens (e.g. \\pos(x, y), \\t(0, 100, \\frz30)).
    - Quote awareness (' and \") inside expressions so commas/parens in strings are not misparsed.
    """
    if not text or not isinstance(text, str):
        return []

    clean_text = text.strip()
    if "{" in clean_text or "}" in clean_text:
        raw_stream = _RE_BRACES.sub("", clean_text)
    else:
        raw_stream = clean_text

    tokens: list[TagToken] = []
    n = len(raw_stream)
    i = 0

    while i < n:
        if raw_stream[i] != "\\":
            i += 1
            continue

        token_start = i
        i += 1  # Skip the leading backslash

        if i >= n:
            break

        # Match tag name
        matched_name = None
        for tag_name in _KNOWN_TAG_NAMES_SORTED:
            if raw_stream.startswith(tag_name, i):
                matched_name = tag_name
                break

        if matched_name is None:
            name_chars = []
            while i < n and (raw_stream[i].isalnum() or raw_stream[i] == "_"):
                name_chars.append(raw_stream[i])
                i += 1
            matched_name = "".join(name_chars)
        else:
            i += len(matched_name)

        # Now extract the tag body (argument value)
        body_start = i
        if i < n and raw_stream[i] == "(":
            depth = 0
            in_quote = None
            while i < n:
                ch = raw_stream[i]
                if in_quote:
                    if ch == in_quote:
                        in_quote = None
                elif ch in ("'", '"'):
                    in_quote = ch
                elif ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        i += 1
                        break
                i += 1
        else:
            while i < n and raw_stream[i] != "\\":
                i += 1

        body = raw_stream[body_start:i].strip()
        raw_token = raw_stream[token_start:i].strip()
        is_transform = matched_name in ("t", "te", "ts", "tc", "tw")

        tokens.append(TagToken(
            name=matched_name,
            body=body,
            raw=raw_token,
            is_transform=is_transform
        ))

    return tokens


def merge_override_tags(tags_prefix: str, override_tag: str) -> str:
    """Merges an override tag string into an existing tags prefix string in a scope-aware manner.

    Guarantees:
    1. Transform tags (\\t, \\te, etc.) are cumulative: they are never overwritten or replaced,
       and their nested tags are preserved completely intact.
    2. Overriding tags (e.g. \\pos, \\1c, \\fscx) replace conflicting root-level tags in `tags_prefix`.
    3. Root-level tags never overwrite or erase tags nested inside \\t(...) transformations.
    4. Conflicting tag aliases (e.g. \\pos vs \\move, \\c vs \\1c, \\fr vs \\frz) correctly resolve
       to the override value.
    5. Returns a properly formatted ASS override tag string enclosed in '{...} '.
    """
    if not override_tag:
        return tags_prefix or ""

    if not tags_prefix:
        clean_override = override_tag.strip()
        if clean_override.startswith("{") and clean_override.endswith("}"):
            return clean_override + " "
        return f"{{{clean_override}}} "

    base_tokens = tokenize_ass_tags(tags_prefix)
    override_tokens = tokenize_ass_tags(override_tag)

    if not override_tokens:
        clean_base = tags_prefix.strip()
        if clean_base.startswith("{") and clean_base.endswith("}"):
            return clean_base + " "
        return f"{{{clean_base}}} "

    # Organize base tokens:
    # - Root non-transform tokens stored in an ordered dictionary by collision_key
    # - Transform tokens collected in a list to preserve order and avoid overwrites
    root_tokens: dict[str, TagToken] = {}
    transform_tokens: list[TagToken] = []

    for tok in base_tokens:
        if tok.is_transform:
            transform_tokens.append(tok)
        else:
            root_tokens[tok.collision_key] = tok

    # Process override tokens:
    for tok in override_tokens:
        if tok.is_transform:
            # Transforms are cumulative; append to list
            transform_tokens.append(tok)
        else:
            # Root tag replaces existing root tag with same collision key
            root_tokens[tok.collision_key] = tok

    # Assemble output tokens: root tags first, then transform tags
    merged_tokens = list(root_tokens.values()) + transform_tokens
    merged_body = "".join(tok.raw for tok in merged_tokens)

    return f"{{{merged_body}}} "


