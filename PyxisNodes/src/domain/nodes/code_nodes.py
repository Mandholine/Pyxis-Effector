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

"""Inline script code and variable execution nodes.

Provides embedded sandboxed scripting environments for Python and Lua,
including AST bytecode compilation, caching mechanisms, context synchronisation,
time modifier wrappers, and stochastic dispatcher bindings.
"""

import math
import sys
from collections import OrderedDict
from domain.decorators import system_node

_COMPILED_SCRIPT_CACHE = OrderedDict()
_MAX_COMPILED_SCRIPT_CACHE = 512

def clear_compiled_script_cache():
    """Clears cached compiled script code, AST structures, and static scopes."""
    global _STATIC_BASE_SCOPE, _EXCLUDED_SYNC_KEYS
    _COMPILED_SCRIPT_CACHE.clear()
    _STATIC_BASE_SCOPE = None
    _EXCLUDED_SYNC_KEYS = None


class DirtyTrackingDict(dict):
    """Execution scope dictionary that tracks keys modified or added during script execution."""
    __slots__ = ("dirty_keys",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.dirty_keys = set()

    def __setitem__(self, key, value):
        self.dirty_keys.add(key)
        super().__setitem__(key, value)

    def update(self, *args, **kwargs):
        if args:
            other = args[0]
            if isinstance(other, dict):
                self.dirty_keys.update(other.keys())
            elif hasattr(other, "keys"):
                self.dirty_keys.update(other.keys())
            else:
                for k, v in other:
                    self.dirty_keys.add(k)
        if kwargs:
            self.dirty_keys.update(kwargs.keys())
        super().update(*args, **kwargs)

    def setdefault(self, key, default=None):
        if key not in self:
            self.dirty_keys.add(key)
        return super().setdefault(key, default)

    def pop(self, key, *args):
        self.dirty_keys.add(key)
        return super().pop(key, *args)


class ScriptMutationMeta:
    """Pre-compiled AST metadata describing variable assignments and object mutations."""
    __slots__ = ("assigned_vars", "mutated_unit_attrs", "mutated_fx_attrs", "has_dynamic_mutation")

    def __init__(self, assigned_vars, mutated_unit_attrs, mutated_fx_attrs, has_dynamic_mutation):
        self.assigned_vars = assigned_vars
        self.mutated_unit_attrs = mutated_unit_attrs
        self.mutated_fx_attrs = mutated_fx_attrs
        self.has_dynamic_mutation = has_dynamic_mutation


def _analyze_script_mutations(tree):
    """Analyses script AST to discover statically assigned variables and object mutations.

    Extracts stored names, attribute assignments on typographical units (syl, char, word, line, fx),
    and flags dynamic mutation attempts (setattr, exec, eval, globals, locals) to allow
    skipping full scope diffing when safe.

    Args:
        tree (ast.AST): Parsed AST of the user script.

    Returns:
        ScriptMutationMeta: Metadata container with mutation targets and dynamic flags.
    """
    import ast
    assigned_vars = set()
    mutated_unit_attrs = set()
    mutated_fx_attrs = set()
    has_dynamic_mutation = False

    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            assigned_vars.add(node.id)
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
            if isinstance(node.value, ast.Name):
                obj_id = node.value.id
                if obj_id in ("syl", "char", "word", "active_unit"):
                    mutated_unit_attrs.add((obj_id, node.attr))
                elif obj_id == "fx":
                    mutated_fx_attrs.add(node.attr)
                elif obj_id in ("line", "l"):
                    mutated_unit_attrs.add(("line", node.attr))
                else:
                    has_dynamic_mutation = True
            else:
                has_dynamic_mutation = True
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                fn_id = node.func.id
                if fn_id in ("setattr", "exec", "eval", "globals", "locals", "vars"):
                    has_dynamic_mutation = True
            elif isinstance(node.func, ast.Attribute):
                if node.func.attr in ("update", "pop", "clear", "popitem", "setdefault"):
                    has_dynamic_mutation = True
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            assigned_vars.update(node.names)

    return ScriptMutationMeta(assigned_vars, mutated_unit_attrs, mutated_fx_attrs, has_dynamic_mutation)


_STATIC_BASE_SCOPE = None
_EXCLUDED_SYNC_KEYS = None

def _get_static_base_scope():
    """Initialises and caches the immutable base execution scope.

    Pre-populates the dictionary with standard mathematical routines, type casting
    built-ins, ASS formatting wrappers, vector shape resolvers, easing curves,
    registered node functions, neutral subloop defaults, and output ports to optimise
    per-iteration execution overhead.

    Returns:
        dict: A reusable global mapping of base functions and utilities.
    """
    global _STATIC_BASE_SCOPE
    if _STATIC_BASE_SCOPE is not None:
        return _STATIC_BASE_SCOPE

    scope = {}
    import builtins
    math_fns = {k: getattr(math, k) for k in dir(math) if not k.startswith("_")}
    scope.update(math_fns)
    scope.update({
        "abs": abs, "min": min, "max": max, "round": round,
        "int": int, "float": float, "str": str, "len": len, "bool": bool,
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

    try:
        from domain.nodes.shape_nodes import (
            shape_circle, shape_square, shape_rectangle, shape_triangle, shape_rhombus,
            shape_rounded_corners, shape_pentagon, shape_hexagon, shape_octagon,
            shape_star, shape_heart, resolve_shape_value
        )
        scope.update({
            "shape_circle": lambda ctx=None: shape_circle(ctx),
            "shape_square": lambda ctx=None: shape_square(ctx),
            "shape_rectangle": lambda ctx=None: shape_rectangle(ctx),
            "shape_triangle": lambda ctx=None: shape_triangle(ctx),
            "shape_rhombus": lambda ctx=None: shape_rhombus(ctx),
            "shape_rounded_corners": lambda ctx=None: shape_rounded_corners(ctx),
            "shape_pentagon": lambda ctx=None: shape_pentagon(ctx),
            "shape_hexagon": lambda ctx=None: shape_hexagon(ctx),
            "shape_octagon": lambda ctx=None: shape_octagon(ctx),
            "shape_star": lambda ctx=None: shape_star(ctx),
            "shape_heart": lambda ctx=None: shape_heart(ctx),
            "resolve_shape": lambda name, ctx=None: resolve_shape_value(name, ctx)
        })
    except ImportError:
        pass

    from domain.decorators import NODE_REGISTRY
    for k, v in NODE_REGISTRY.items():
        fn_name = v.__name__
        scope[fn_name] = v

    # Neutral output port defaults
    for i in range(1, 17):
        scope[f"out{i}"] = None
        scope[f"out_{i}"] = None
        scope[f"Out{i}"] = None

    # Canonical neutral defaults for subloop indices/pieces (additive identity)
    for subloop_i in (
        "s_i", "slice_i", "d_i", "divide_i", "p_i", "particle_i", "b_i", "ring_i",
        "a_i", "array_i", "m_i", "multi_i", "tp_i", "text_p_i", "ip_i", "img_p_i",
        "c_i", "clip_i", "an_i", "anim_i", "an_j"
    ):
        scope[subloop_i] = 0

    # Canonical neutral defaults for subloop totals/denominators (multiplicative identity)
    for subloop_n in (
        "s_n", "s_max", "slice_n", "slice_max", "slicer_loop_count",
        "d_n", "d_max", "divide_n", "divide_max",
        "p_n", "p_max", "particle_n", "particle_max",
        "b_n", "b_max", "ring_n", "ring_max",
        "a_n", "a_max", "array_n", "array_max",
        "m_n", "m_max", "multi_n", "multi_max",
        "tp_n", "tp_max", "text_p_n", "text_p_max",
        "ip_n", "ip_max", "img_p_n", "img_p_max", "total_pixels",
        "c_n", "c_max", "clip_n", "clip_max",
        "an_n", "an_max", "anim_n", "anim_max"
    ):
        scope[subloop_n] = 1

    for k_alias in ("order", "style", "actor", "effect", "layer"):
        scope[k_alias] = k_alias

    _STATIC_BASE_SCOPE = scope
    return _STATIC_BASE_SCOPE


def _get_excluded_sync_keys():
    """Initialises and caches the set of internal keys excluded from context synchronisation."""
    global _EXCLUDED_SYNC_KEYS
    if _EXCLUDED_SYNC_KEYS is not None:
        return _EXCLUDED_SYNC_KEYS
    base_scope = _get_static_base_scope()
    keys = set(base_scope.keys()) | {
        "__builtins__", "inputs", "outputs", "out", "active_unit", "syl", "char", "word", "line", "l", "fx", "ink",
        "prev", "next", "is_first", "is_last", "has_prev", "has_next",
        "frame_dur", "ratio", "R", "Rs", "Rc", "Rd", "Rm", "Re", "Rfake", "Rcolor", "Rds", "Rcs",
        "Rms", "R2d", "Rbool", "Rstep", "Rr", "clamp", "lerp", "tag_only", "time_lead_in",
        "time_lead_out", "time_middle_1", "time_middle_2", "time_loop_1", "time_loop_2",
        "li", "lo", "m1", "m2", "l1", "l2", "audio_rms", "audio_peak", "audio_band", "audio_fft", "result",
        "by", "sync", "calculate_sync_gap", "rand"
    }
    for i in range(1, 17):
        keys.update({f"in{i}", f"in_{i}", f"In{i}", f"out{i}", f"out_{i}", f"Out{i}"})
    _EXCLUDED_SYNC_KEYS = keys
    return _EXCLUDED_SYNC_KEYS


def _pyxis_fmt_num(val):
    """Formats a numerical value for ASS tag output with trimmed trailing zeroes.

    Args:
        val: Numerical or boolean scalar to format.

    Returns:
        str: Sanitised string representation suitable for ASS parameters.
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


def _pyxis_pos(x, y):
    """Formats an ASS coordinate positioning tag: \\pos(x, y)."""
    return f"\\pos({_pyxis_fmt_num(x)},{_pyxis_fmt_num(y)})"


def _pyxis_move(x1, y1, x2, y2, t1=None, t2=None):
    """Formats an ASS trajectory motion tag: \\move(x1, y1, x2, y2[, t1, t2])."""
    if t1 is None:
        return f"\\move({_pyxis_fmt_num(x1)},{_pyxis_fmt_num(y1)},{_pyxis_fmt_num(x2)},{_pyxis_fmt_num(y2)})"
    return f"\\move({_pyxis_fmt_num(x1)},{_pyxis_fmt_num(y1)},{_pyxis_fmt_num(x2)},{_pyxis_fmt_num(y2)},{_pyxis_fmt_num(t1)},{_pyxis_fmt_num(t2)})"


def _pyxis_org(x, y):
    """Formats an ASS transformation origin tag: \\org(x, y)."""
    return f"\\org({_pyxis_fmt_num(x)},{_pyxis_fmt_num(y)})"


def _pyxis_fad(in_dur, out_dur):
    """Formats a simple ASS fade-in and fade-out tag: \\fad(in_dur, out_dur)."""
    return f"\\fad({_pyxis_fmt_num(in_dur)},{_pyxis_fmt_num(out_dur)})"


def _pyxis_fade(a1, a2, a3, t1, t2, t3, t4):
    """Formats a complex multi-point ASS alpha fade tag: \\fade(a1, a2, a3, t1, t2, t3, t4)."""
    return f"\\fade({_pyxis_fmt_num(a1)},{_pyxis_fmt_num(a2)},{_pyxis_fmt_num(a3)},{_pyxis_fmt_num(t1)},{_pyxis_fmt_num(t2)},{_pyxis_fmt_num(t3)},{_pyxis_fmt_num(t4)})"


def _pyxis_clip(*args):
    """Formats an ASS rectangular or vector contour clipping tag: \\clip(...)."""
    if len(args) == 4:
        return f"\\clip({_pyxis_fmt_num(args[0])},{_pyxis_fmt_num(args[1])},{_pyxis_fmt_num(args[2])},{_pyxis_fmt_num(args[3])})"
    elif len(args) == 2:
        return f"\\clip({_pyxis_fmt_num(args[0])},{args[1]})"
    elif len(args) == 1:
        from domain.clipper_engine import ClipperEngine
        return ClipperEngine.format_clip_tag(str(args[0]), is_iclip=False, braces=False)
    return "\\clip()"


def _pyxis_iclip(*args):
    """Formats an inverse ASS clipping tag: \\iclip(...)."""
    if len(args) == 4:
        return f"\\iclip({_pyxis_fmt_num(args[0])},{_pyxis_fmt_num(args[1])},{_pyxis_fmt_num(args[2])},{_pyxis_fmt_num(args[3])})"
    elif len(args) == 2:
        return f"\\iclip({_pyxis_fmt_num(args[0])},{args[1]})"
    elif len(args) == 1:
        from domain.clipper_engine import ClipperEngine
        return ClipperEngine.format_clip_tag(str(args[0]), is_iclip=True, braces=False)
    return "\\iclip()"


def _pyxis_c1(color):
    from domain.nodes.tag_nodes import _clean_color
    return f"\\1c{_clean_color(color)}"


def _pyxis_c2(color):
    from domain.nodes.tag_nodes import _clean_color
    return f"\\2c{_clean_color(color)}"


def _pyxis_c3(color):
    from domain.nodes.tag_nodes import _clean_color
    return f"\\3c{_clean_color(color)}"


def _pyxis_c4(color):
    from domain.nodes.tag_nodes import _clean_color
    return f"\\4c{_clean_color(color)}"


def _pyxis_a1(val):
    from domain.nodes.tag_nodes import _clean_alpha
    return f"\\1a{_clean_alpha(val)}"


def _pyxis_a2(val):
    from domain.nodes.tag_nodes import _clean_alpha
    return f"\\2a{_clean_alpha(val)}"


def _pyxis_a3(val):
    from domain.nodes.tag_nodes import _clean_alpha
    return f"\\3a{_clean_alpha(val)}"


def _pyxis_a4(val):
    from domain.nodes.tag_nodes import _clean_alpha
    return f"\\4a{_clean_alpha(val)}"


def _pyxis_alpha(val):
    from domain.nodes.tag_nodes import _clean_alpha
    return f"\\alpha{_clean_alpha(val)}"


def _pyxis_trans(*args):
    """Formats an animated transformation tag: \\t([t1, t2,] [accel,] tags)."""
    if len(args) == 1:
        return f"\\t({args[0]})"
    elif len(args) == 3:
        return f"\\t({_pyxis_fmt_num(args[0])},{_pyxis_fmt_num(args[1])},{args[2]})"
    elif len(args) >= 4:
        return f"\\t({_pyxis_fmt_num(args[0])},{_pyxis_fmt_num(args[1])},{_pyxis_fmt_num(args[2])},{args[3]})"
    return "\\t()"


def _pyxis_fscx(v):
    return f"\\fscx({_pyxis_fmt_num(v)})"


def _pyxis_fscy(v):
    return f"\\fscy({_pyxis_fmt_num(v)})"


def _pyxis_fscxy(x, y=None):
    if y is None:
        return f"\\fscx({_pyxis_fmt_num(x)})\\fscy({_pyxis_fmt_num(x)})"
    return f"\\fscx({_pyxis_fmt_num(x)})\\fscy({_pyxis_fmt_num(y)})"


def _pyxis_frz(v):
    return f"\\frz({_pyxis_fmt_num(v)})"


def _pyxis_frx(v):
    return f"\\frx({_pyxis_fmt_num(v)})"


def _pyxis_fry(v):
    return f"\\fry({_pyxis_fmt_num(v)})"


def _pyxis_fax(v):
    return f"\\fax({_pyxis_fmt_num(v)})"


def _pyxis_fay(v):
    return f"\\fay({_pyxis_fmt_num(v)})"


def _pyxis_bord(v):
    return f"\\bord({_pyxis_fmt_num(v)})"


def _pyxis_shad(v):
    return f"\\shad({_pyxis_fmt_num(v)})"


def _pyxis_blur(v):
    return f"\\blur({_pyxis_fmt_num(v)})"


def _pyxis_an(v):
    return f"\\an({_pyxis_fmt_num(v)})"


def _pyxis_ass_color(r, g=None, b=None):
    if g is not None and b is not None:
        from domain.utils import rgb_to_ass_color
        return rgb_to_ass_color(int(r), int(g), int(b))
    from domain.nodes.tag_nodes import _clean_color
    return _clean_color(r)


def _pyxis_ass_alpha(a):
    from domain.nodes.tag_nodes import _clean_alpha
    return _clean_alpha(a)


def _pyxis_random_color():
    import random
    return f"&H{random.randint(0, 255):02X}{random.randint(0, 255):02X}{random.randint(0, 255):02X}&"


def _pyxis_random_alpha():
    import random
    return f"&H{random.randint(0, 255):02X}&"


def _pyxis_map_range(val, in_min, in_max, out_min, out_max):
    try:
        v = float(val)
        imn, imx = float(in_min), float(in_max)
        omn, omx = float(out_min), float(out_max)
        if imx == imn:
            return omn
        t = (v - imn) / (imx - imn)
        return omn + t * (omx - omn)
    except Exception:
        return float(out_min)


def _pyxis_ease_in(t):
    tf = max(0.0, min(1.0, float(t)))
    return tf * tf


def _pyxis_ease_out(t):
    tf = max(0.0, min(1.0, float(t)))
    return 1.0 - (1.0 - tf) * (1.0 - tf)


def _pyxis_ease_in_out(t):
    tf = max(0.0, min(1.0, float(t)))
    if tf < 0.5:
        return 2.0 * tf * tf
    return 1.0 - math.pow(-2.0 * tf + 2.0, 2) / 2.0


def _pyxis_cubic_in(t):
    tf = max(0.0, min(1.0, float(t)))
    return tf * tf * tf


def _pyxis_cubic_out(t):
    tf = max(0.0, min(1.0, float(t)))
    return 1.0 - (1.0 - tf) ** 3


def _pyxis_elastic(t):
    tf = max(0.0, min(1.0, float(t)))
    if tf <= 0.0:
        return 0.0
    if tf >= 1.0:
        return 1.0
    c4 = (2.0 * math.pi) / 3.0
    return -math.pow(2.0, 10.0 * tf - 10.0) * math.sin((tf * 10.0 - 10.75) * c4)


def _pyxis_bounce(t):
    tf = max(0.0, min(1.0, float(t)))
    n1 = 7.5625
    d1 = 2.75
    if tf < 1.0 / d1:
        return n1 * tf * tf
    elif tf < 2.0 / d1:
        tf -= 1.5 / d1
        return n1 * tf * tf + 0.75
    elif tf < 2.5 / d1:
        tf -= 2.25 / d1
        return n1 * tf * tf + 0.9375
    else:
        tf -= 2.625 / d1
        return n1 * tf * tf + 0.984375


def _pyxis_back(t):
    tf = max(0.0, min(1.0, float(t)))
    c1 = 1.70158
    c3 = c1 + 1.0
    return c3 * (tf ** 3) - c1 * (tf ** 2)


def _pyxis_sine_wave(t, freq=1.0, amp=1.0, offset=0.0):
    return float(amp) * math.sin(2.0 * math.pi * float(freq) * float(t)) + float(offset)


def _pyxis_square_wave(t, freq=1.0, amp=1.0, offset=0.0):
    val = math.sin(2.0 * math.pi * float(freq) * float(t))
    return (float(amp) if val >= 0.0 else -float(amp)) + float(offset)


def _pyxis_triangle_wave(t, freq=1.0, amp=1.0, offset=0.0):
    phase = (float(t) * float(freq)) % 1.0
    val = 2.0 * abs(2.0 * phase - 1.0) - 1.0
    return float(amp) * val + float(offset)


def _pyxis_sawtooth_wave(t, freq=1.0, amp=1.0, offset=0.0):
    phase = (float(t) * float(freq)) % 1.0
    val = 2.0 * phase - 1.0
    return float(amp) * val + float(offset)


def _pyxis_polar(angle, dist):
    rad = math.radians(float(angle))
    d = float(dist)
    return d * math.cos(rad), d * math.sin(rad)


def _pyxis_bezier(t, p0, p1, p2, p3):
    tf = float(t)
    u = 1.0 - tf
    return u**3 * float(p0) + 3 * u**2 * tf * float(p1) + 3 * u * tf**2 * float(p2) + tf**3 * float(p3)


def _pyxis_ipol(t, a, b, curve="linear"):
    tf = max(0.0, min(1.0, float(t)))
    af, bf = float(a), float(b)
    c = str(curve).lower()
    if c in ("easein", "ease_in"):
        factor = tf * tf
    elif c in ("easeout", "ease_out"):
        factor = 1.0 - (1.0 - tf) ** 2
    elif c in ("easeinout", "ease_in_out"):
        factor = 2.0 * tf * tf if tf < 0.5 else 1.0 - math.pow(-2.0 * tf + 2.0, 2) / 2.0
    elif c in ("cubicin", "cubic_in"):
        factor = tf ** 3
    elif c in ("cubicout", "cubic_out"):
        factor = 1.0 - (1.0 - tf) ** 3
    else:
        factor = tf
    return af + (bf - af) * factor


def _pyxis_time_to_frame(ms, fps=23.976):
    try:
        return int(float(ms) / (1000.0 / float(fps)))
    except Exception:
        return 0


def _pyxis_duration(obj=None, context=None):
    if obj is not None:
        if hasattr(obj, "duration"):
            return float(getattr(obj, "duration"))
        if hasattr(obj, "dur"):
            return float(getattr(obj, "dur"))
    if isinstance(context, dict):
        return float(context.get("dur", context.get("duration", 0.0)))
    return 0.0


def _pyxis_parse_ass_time(time_str):
    try:
        s = str(time_str).strip()
        parts = s.split(":")
        if len(parts) == 3:
            h = int(parts[0])
            m = int(parts[1])
            s_cs = parts[2].split(".")
            sec = int(s_cs[0])
            cs = int(s_cs[1]) if len(s_cs) > 1 else 0
            return (h * 3600 + m * 60 + sec) * 1000 + cs * 10
    except Exception:
        pass
    return 0


def _pyxis_format_ass_time(ms):
    try:
        total_cs = int(round(float(ms) / 10.0))
        cs = total_cs % 100
        total_sec = total_cs // 100
        sec = total_sec % 60
        total_min = total_sec // 60
        mins = total_min % 60
        hours = total_min // 60
        return f"{hours}:{mins:02d}:{sec:02d}.{cs:02d}"
    except Exception:
        return "0:00:00.00"


def _pyxis_strip_tags(text):
    import re
    return re.sub(r'\{[^}]*\}', '', str(text or ""))


def _pyxis_kana(text):
    try:
        from domain.nodes.text_nodes import text_strip_and_clean
        return text_strip_and_clean(context=None, text=text)
    except Exception:
        return str(text or "")


def _build_unit_lua_table(lua, unit_obj, line_tbl=None):
    """Constructs a Lua table representing a Pyxis typographic unit.

    Extracts temporal, geometric, typographic, and ink metrics from the given
    PyxisUnit instance (syllable, character, or word) and converts them into
    a native Lua table compatible with the embedded Lua runtime.

    Args:
        lua: Active Lupa LuaRuntime instance.
        unit_obj: Source PyxisUnit instance.
        line_tbl (optional): Pre-built Lua table for the parent dialogue line.

    Returns:
        LuaTable: Native table populated with unit attributes and ink bounds.
    """
    if not unit_obj:
        return None
    st = getattr(unit_obj, "start_time", 0)
    et = getattr(unit_obj, "end_time", 0)
    dur = getattr(unit_obj, "duration", getattr(unit_obj, "dur", max(0, et - st)))
    mid = getattr(unit_obj, "mid_time", st + dur / 2.0)

    d = {
        "i": getattr(unit_obj, "i", getattr(unit_obj, "syl_i", getattr(unit_obj, "char_i", getattr(unit_obj, "word_i", 1)))),
        "n": getattr(unit_obj, "n", 1),
        "dur": dur,
        "duration": dur,
        "start_time": st,
        "end_time": et,
        "mid_time": mid,
        "syl_start": getattr(unit_obj, "syl_start", 0),
        "syl_end": getattr(unit_obj, "syl_end", 0),
        "syl_mid": getattr(unit_obj, "syl_mid", 0),
        "char_start": getattr(unit_obj, "char_start", 0),
        "char_end": getattr(unit_obj, "char_end", 0),
        "char_mid": getattr(unit_obj, "char_mid", 0),
        "word_start": getattr(unit_obj, "word_start", 0),
        "word_end": getattr(unit_obj, "word_end", 0),
        "word_mid": getattr(unit_obj, "word_mid", 0),
        "prespace": getattr(unit_obj, "prespace", ""),
        "postspace": getattr(unit_obj, "postspace", ""),
        "syl_i": getattr(unit_obj, "syl_i", getattr(unit_obj, "i", 1)),
        "char_i": getattr(unit_obj, "char_i", getattr(unit_obj, "i", 1)),
        "word_i": getattr(unit_obj, "word_i", getattr(unit_obj, "i", 1)),
        "x": getattr(unit_obj, "x", getattr(unit_obj, "center", 0.0)),
        "y": getattr(unit_obj, "y", getattr(unit_obj, "middle", 0.0)),
        "left": getattr(unit_obj, "left", 0.0),
        "center": getattr(unit_obj, "center", 0.0),
        "right": getattr(unit_obj, "right", 0.0),
        "top": getattr(unit_obj, "top", 0.0),
        "middle": getattr(unit_obj, "middle", 0.0),
        "bottom": getattr(unit_obj, "bottom", 0.0),
        "width": getattr(unit_obj, "width", 0.0),
        "height": getattr(unit_obj, "height", 0.0),
        "descent": getattr(unit_obj, "descent", 0.0),
        "extlead": getattr(unit_obj, "extlead", 0.0),
        "text": getattr(unit_obj, "text", ""),
        "text_stripped": getattr(unit_obj, "text_stripped", getattr(unit_obj, "text", "")),
        "tags": getattr(unit_obj, "tags", "")
    }
    ink_obj = getattr(unit_obj, "ink", None)
    if ink_obj is not None:
        d["ink"] = lua.table_from({
            "left": ink_obj.left,
            "right": ink_obj.right,
            "top": ink_obj.top,
            "bottom": ink_obj.bottom,
            "width": ink_obj.width,
            "height": ink_obj.height,
            "center": ink_obj.center,
            "middle": ink_obj.middle,
            "x": ink_obj.x,
            "y": ink_obj.y
        })
    if line_tbl is not None:
        d["line"] = line_tbl
    return lua.table_from(d)


# Bidirectional alias clusters for synchronising spatial, temporal, and metadata
# mutations between execution scopes, active units, and dialogue line instances.
VAR_ALIAS_GROUPS = {
    # Position X group
    "x": ["x", "pos_x", "fx_pos_x", "val_x"],
    "pos_x": ["x", "pos_x", "fx_pos_x", "val_x"],
    "fx_pos_x": ["x", "pos_x", "fx_pos_x", "val_x"],
    "val_x": ["x", "pos_x", "fx_pos_x", "val_x"],

    # Position Y group
    "y": ["y", "pos_y", "fx_pos_y", "val_y"],
    "pos_y": ["y", "pos_y", "fx_pos_y", "val_y"],
    "fx_pos_y": ["y", "pos_y", "fx_pos_y", "val_y"],
    "val_y": ["y", "pos_y", "fx_pos_y", "val_y"],

    # Start time group (Unit relative)
    "start_time": ["start_time", "st", "val_start"],
    "st": ["start_time", "st", "val_start"],
    "val_start": ["start_time", "st", "val_start"],

    # End time group (Unit relative)
    "end_time": ["end_time", "et", "val_end"],
    "et": ["end_time", "et", "val_end"],
    "val_end": ["end_time", "et", "val_end"],

    # Duration group
    "dur": ["dur", "duration", "val_dur", "time_dur"],
    "duration": ["dur", "duration", "val_dur", "time_dur"],
    "val_dur": ["dur", "duration", "val_dur", "time_dur"],
    "time_dur": ["dur", "duration", "val_dur", "time_dur"],

    # Origin group
    "org_x": ["org_x", "fx_org_x"],
    "fx_org_x": ["org_x", "fx_org_x"],
    "org_y": ["org_y", "fx_org_y"],
    "fx_org_y": ["org_y", "fx_org_y"],

    # Alignment group
    "align": ["align", "an", "fx_align"],
    "an": ["align", "an", "fx_align"],
    "fx_align": ["align", "an", "fx_align"],

    # Line & Queue group
    "layer": ["layer", "fx_layer", "line_layer"],
    "fx_layer": ["layer", "fx_layer", "line_layer"],
    "actor": ["actor", "queue_id", "line_actor"],
    "queue_id": ["actor", "queue_id", "line_actor"],
    "queue_order": ["queue_order"],
    "style": ["style", "style_name", "line_style", "line_style_name"],
    "style_name": ["style", "style_name", "line_style", "line_style_name"],
    "effect": ["effect", "line_effect"]
}


def _propagate_alias_changes(context, user_modified_keys, active_unit=None, line_obj=None):
    """Propagates mutated variable aliases across context dictionaries while protecting unit ground-truth metrics.

    Identifies modified attributes (such as position coordinates, timing bounds,
    alignment, layer, or duration), reflects updates to all canonical aliases in the
    cluster, and flags override states (`pos_overridden`, `has_org`, `st_overridden`,
    `et_overridden`, `align_overridden`, `layer_overridden`). Subtitle timing attributes
    (start_time, end_time, st, et, dur, duration, val_dur, layer) on active_unit and line_obj
    are strictly shielded from direct mutation to preserve original karaoke ground truth
    and prevent compounding timing errors across sub-loops and downstream iterations.

    Args:
        context (dict): The active Pyxis DAG context dictionary.
        user_modified_keys (set): Collection of variable names modified by user script.
        active_unit (optional): The currently active PyxisUnit instance.
        line_obj (optional): The current PyxisLine dialogue instance.

    Returns:
        set: Comprehensive set of all affected variable aliases.
    """
    raw_modified_keys = set(user_modified_keys)
    all_modified_aliases = set(raw_modified_keys)

    for mod_key in list(raw_modified_keys):
        val = context.get(mod_key)
        if val is not None and mod_key in VAR_ALIAS_GROUPS:
            for alias in VAR_ALIAS_GROUPS[mod_key]:
                all_modified_aliases.add(alias)
                all_modified_aliases.add(f"line_{alias}")
                all_modified_aliases.add(f"syl_{alias}")
                all_modified_aliases.add(f"char_{alias}")
                all_modified_aliases.add(f"word_{alias}")
                context[alias] = val
                if active_unit and hasattr(active_unit, alias) and alias not in ("start_time", "end_time", "st", "et", "start", "end", "val_start", "val_end", "dur", "duration", "val_dur", "layer"):
                    try: setattr(active_unit, alias, val)
                    except Exception: pass
                if line_obj and hasattr(line_obj, alias) and alias not in ("start_time", "end_time", "st", "et", "start", "end", "val_start", "val_end", "dur", "duration", "val_dur", "layer"):
                    try: setattr(line_obj, alias, val)
                    except Exception: pass
        elif val is not None and active_unit and hasattr(active_unit, mod_key) and mod_key not in ("start_time", "end_time", "st", "et", "start", "end", "val_start", "val_end", "dur", "duration", "val_dur", "layer"):
            try: setattr(active_unit, mod_key, val)
            except Exception: pass
        elif val is not None and line_obj and hasattr(line_obj, mod_key) and mod_key not in ("start_time", "end_time", "st", "et", "dur", "duration", "layer"):
            try: setattr(line_obj, mod_key, val)
            except Exception: pass

    if any(k in all_modified_aliases for k in ("x", "pos_x", "fx_pos_x", "val_x", "y", "pos_y", "fx_pos_y", "val_y", "syl_x", "syl_y", "char_x", "char_y", "word_x", "word_y", "line_x", "line_y")):
        context["pos_overridden"] = True

    if any(k in all_modified_aliases for k in ("org_x", "org_y", "fx_org_x", "fx_org_y", "syl_org_x", "syl_org_y", "char_org_x", "char_org_y", "word_org_x", "word_org_y", "line_org_x", "line_org_y")):
        context["has_org"] = True
        context["org_overridden"] = True
        if "org_x" in context or "fx_org_x" in context:
            context["defvars_org_x"] = float(context.get("org_x", context.get("fx_org_x", 0.0)))
        if "org_y" in context or "fx_org_y" in context:
            context["defvars_org_y"] = float(context.get("org_y", context.get("fx_org_y", 0.0)))

    if any(k in all_modified_aliases for k in ("start_time", "st", "val_start", "start", "fx_start_time", "fx_st")):
        try:
            st_over_val = float(context.get("start_time", context.get("st", 0.0)))
            context["st_overridden"] = True
            context["defvars_st"] = st_over_val
            context["fx_start_time"] = st_over_val
            context["fx_st"] = st_over_val
            context["effect_st"] = st_over_val
        except Exception:
            pass

    if any(k in all_modified_aliases for k in ("end_time", "et", "val_end", "end", "fx_end_time", "fx_et")):
        try:
            et_over_val = float(context.get("end_time", context.get("et", 0.0)))
            context["et_overridden"] = True
            context["defvars_et"] = et_over_val
            context["fx_end_time"] = et_over_val
            context["fx_et"] = et_over_val
            context["effect_et"] = et_over_val
        except Exception:
            pass
    elif any(k in all_modified_aliases for k in ("dur", "duration", "val_dur", "fx_dur", "time_dur")):
        try:
            dur_over_val = float(context.get("dur", context.get("duration", context.get("fx_dur", 0.0))))
            st_ref = float(context.get("defvars_st", context.get("start_time", context.get("st", 0.0))))
            et_over_val = round(st_ref + dur_over_val, 3)
            for et_alias in ("end_time", "et", "val_end", "end", "fx_end_time", "fx_et", "effect_et"):
                context[et_alias] = et_over_val
            context["et_overridden"] = True
            context["defvars_et"] = et_over_val
        except Exception:
            pass

    if any(k in all_modified_aliases for k in ("align", "an", "fx_align")):
        try:
            al_val = max(1, min(9, int(round(float(context.get("fx_align", context.get("align", context.get("an", 5))))))))
            context["fx_align"] = al_val
            context["align"] = al_val
            context["an"] = al_val
            context["align_overridden"] = True
            context["defvars_align"] = al_val
        except Exception:
            pass

    if any(k in all_modified_aliases for k in ("layer", "fx_layer", "line_layer")):
        try:
            ly_val = int(round(float(context.get("fx_layer", context.get("layer", 0)))))
            context["fx_layer"] = ly_val
            context["layer"] = ly_val
            context["layer_overridden"] = True
            context["defvars_layer"] = ly_val
        except Exception:
            pass

    if any(k in all_modified_aliases for k in ("start_time", "st", "val_start", "start", "end_time", "et", "val_end", "end")):
        st_val = float(context.get("start_time", context.get("st", getattr(active_unit, "start_time", 0.0))))
        et_val = float(context.get("end_time", context.get("et", getattr(active_unit, "end_time", 0.0))))
        dur_val = round(et_val - st_val, 3)
        for d_alias in ("dur", "duration", "val_dur", "fx_dur", "time_dur"):
            context[d_alias] = dur_val
            all_modified_aliases.add(d_alias)

    return all_modified_aliases


def _sync_python_scope_to_context(eval_scope, context, initial_vals=None, ast_meta=None):
    """Synchronises modified global variables from the Python sandbox back to the DAG context.

    Inspects variables mutated during script execution, filters out internal and
    system primitives, updates the active unit and line attributes, and synchronises
    all alias groups. Employs pre-compiled AST metadata when dynamic execution is absent
    to eliminate full-scope diffing overhead.

    Args:
        eval_scope (dict): Local execution namespace populated during script run.
        context (dict): Active Pyxis DAG context to update.
        initial_vals (dict, optional): Baseline snapshot of variable values prior to execution.
        ast_meta (ScriptMutationMeta, optional): Pre-compiled AST mutation metadata.
    """
    if not isinstance(context, dict):
        return

    excluded_keys = _get_excluded_sync_keys()
    user_modified_keys = set()

    # Fast path: targeted sync based on pre-compiled AST write-set analysis
    if ast_meta is not None and not ast_meta.has_dynamic_mutation:
        dirty = getattr(eval_scope, "dirty_keys", None)
        candidate_keys = (dirty | ast_meta.assigned_vars) if dirty is not None else set(ast_meta.assigned_vars)
        for k in candidate_keys:
            if isinstance(k, str) and not k.startswith("_") and k not in excluded_keys:
                if k in eval_scope:
                    v = eval_scope[k]
                    if not callable(v):
                        if k not in context or context[k] != v:
                            user_modified_keys.add(k)
                    context[k] = v

        for unit_key, attr in ast_meta.mutated_unit_attrs:
            if unit_key == "line":
                line_obj = eval_scope.get("line") or context.get("line")
                if line_obj and hasattr(line_obj, attr):
                    val = getattr(line_obj, attr)
                    user_modified_keys.add(attr)
                    user_modified_keys.add(f"line_{attr}")
                    context[attr] = val
                    context[f"line_{attr}"] = val
            else:
                unit_obj = eval_scope.get(unit_key)
                if unit_obj and hasattr(unit_obj, attr):
                    val = getattr(unit_obj, attr)
                    init_key = f"{unit_key}_{attr}"
                    user_modified_keys.add(attr)
                    user_modified_keys.add(init_key)
                    context[attr] = val
                    context[init_key] = val

        if ast_meta.mutated_fx_attrs:
            py_fx = eval_scope.get("fx")
            if py_fx is not None:
                from domain.node_engine import _apply_fx_setting
                for attr in ast_meta.mutated_fx_attrs:
                    try:
                        val = getattr(py_fx, attr, None)
                        if val is not None:
                            _apply_fx_setting(attr, val, context)
                            user_modified_keys.add(attr)
                            user_modified_keys.add(f"fx_{attr}")
                    except Exception:
                        pass
    else:
        # Fallback path: comprehensive iteration when dynamic metaprogramming is detected
        for k, v in eval_scope.items():
            if isinstance(k, str) and not k.startswith("_") and k not in excluded_keys:
                context[k] = v
                if not callable(v):
                    if initial_vals is None or k not in initial_vals or initial_vals[k] != v:
                        user_modified_keys.add(k)

        for unit_key in ("syl", "char", "word"):
            unit_obj = eval_scope.get(unit_key)
            if unit_obj:
                for attr in ("x", "y", "center", "middle", "left", "right", "top", "bottom", "start_time", "end_time", "st", "et", "start", "end", "val_start", "val_end", "dur", "duration", "val_dur", "text", "text_stripped"):
                    if hasattr(unit_obj, attr):
                        val = getattr(unit_obj, attr)
                        init_key = f"{unit_key}_{attr}"
                        if initial_vals is not None and (init_key in initial_vals and initial_vals[init_key] != val):
                            user_modified_keys.add(attr)
                            user_modified_keys.add(init_key)
                            context[attr] = val
                            context[init_key] = val

        py_fx = eval_scope.get("fx")
        if py_fx is not None:
            for attr in ("pos_x", "x", "pos_y", "y", "start_time", "st", "end_time", "et", "dur", "duration", "align", "i", "n"):
                try:
                    val = getattr(py_fx, attr, None)
                    if val is not None:
                        init_key = f"fx_{attr}"
                        if initial_vals is not None and (init_key in initial_vals and initial_vals[init_key] != val):
                            from domain.node_engine import _apply_fx_setting
                            _apply_fx_setting(attr, val, context)
                            user_modified_keys.add(attr)
                            user_modified_keys.add(init_key)
                except Exception:
                    pass

    # If no variables or unit attributes were modified, skip redundant propagation
    if not user_modified_keys:
        return

    active_unit = context.get("active_unit") or eval_scope.get("active_unit")
    line_obj = eval_scope.get("line") or context.get("line")

    all_modified_aliases = _propagate_alias_changes(context, user_modified_keys, active_unit, line_obj)

    for unit_key in ("syl", "char", "word"):
        unit_obj = eval_scope.get(unit_key)
        if unit_obj:
            is_active = (active_unit is unit_obj) or (active_unit is None and unit_key == "syl")
            for attr in ("x", "y", "center", "middle", "left", "right", "top", "bottom", "start_time", "end_time", "dur", "duration", "text", "text_stripped"):
                if hasattr(unit_obj, attr):
                    if attr in all_modified_aliases or f"{unit_key}_{attr}" in all_modified_aliases:
                        continue
                    val = getattr(unit_obj, attr)
                    context[f"{unit_key}_{attr}"] = val
                    if is_active:
                        if attr in ("x", "y", "center", "middle") and context.get("pos_overridden"):
                            pass
                        else:
                            context[f"val_{attr}"] = val
                            context[attr] = val

    if line_obj:
        for attr in ("text", "raw_text", "style_name", "style", "layer", "start_time", "end_time", "duration", "dur", "margin_l", "margin_r", "margin_v", "actor", "effect"):
            if hasattr(line_obj, attr):
                if attr in all_modified_aliases or f"line_{attr}" in all_modified_aliases:
                    continue
                val = getattr(line_obj, attr)
                if attr in ("style", "style_name"):
                    setattr(line_obj, "style_name", str(val))
                    setattr(line_obj, "style", str(val))
                    context["line_style_name"] = str(val)
                    context["line_style"] = str(val)
                else:
                    context[f"line_{attr}"] = val


def _get_val_safe(obj, field):
    """Safely retrieves a field from a dictionary or object attribute."""
    if obj is None:
        return None
    try:
        val = obj[field]
        if val is not None:
            return val
    except Exception:
        pass
    try:
        return getattr(obj, field, None)
    except Exception:
        return None


def _is_lua_callable_or_fn(val):
    """Determines whether a Lua object represents an executable function."""
    if val is None:
        return False
    if type(val).__name__ == "_LuaTable":
        return False
    try:
        import lupa
        if lupa.lua_type(val) == "table":
            return False
        if lupa.lua_type(val) == "function":
            return True
    except Exception:
        pass
    if type(val).__name__ == "_LuaFunction":
        return True
    return callable(val)


def _lua_val_to_python(val, seen=None):
    """Recursively converts a Lua value or table into a native Python data structure."""
    if val is None:
        return None
    if isinstance(val, (int, float, str, bool)):
        return val
    type_name = type(val).__name__
    if type_name == "_LuaTable":
        if seen is None:
            seen = set()
        ptr = id(val)
        if ptr in seen:
            return None
        seen.add(ptr)
        try:
            keys = list(val.keys())
            is_seq = len(keys) > 0 and all(isinstance(k, int) and 1 <= k <= len(keys) for k in keys)
            if is_seq:
                return [_lua_val_to_python(val[k], seen) for k in sorted(keys)]
            else:
                return {str(k): _lua_val_to_python(val[k], seen) for k in keys}
        except Exception:
            return str(val)
    if type_name == "_LuaFunction" or callable(val):
        return val
    return val


def _sync_lua_globals_to_context(g, context, ctx_dict, initial_vals=None):
    """Reflects user-modified global variables from the Lua runtime into the DAG context.

    Scans the Lua global environment table (_G), extracts user-defined or mutated
    variables (excluding Lua built-ins and pre-injected Pyxis helpers), and writes
    them back to the active context dictionary and unit models.

    Args:
        g: Global table of the active LuaRuntime instance.
        context (dict): Pyxis DAG context to receive modified variables.
        ctx_dict (dict): Read-only snapshot of the context provided to the runtime.
        initial_vals (dict, optional): Baseline snapshot of values prior to script execution.
    """
    if not isinstance(context, dict):
        return

    if initial_vals is None:
        initial_vals = {}

    active_unit = context.get("active_unit") or ctx_dict.get("active_unit")
    line_obj = ctx_dict.get("line") or ctx_dict.get("l") or context.get("line") or context.get("l")

    lua_builtins = {
        "_G", "_VERSION", "assert", "collectgarbage", "dofile", "error", "getmetatable",
        "ipairs", "load", "loadfile", "loadstring", "module", "next", "pairs", "pcall",
        "print", "rawequal", "rawget", "rawlen", "rawset", "require", "setmetatable",
        "tonumber", "tostring", "type", "unpack", "xpcall", "coroutine", "debug", "io",
        "math", "os", "package", "string", "table", "utf8", "bit32"
    }
    injected_keys = {
        "inputs", "outputs", "out", "result", "_pyxis_main", "g", "syl", "char", "word", "line", "l", "fx", "ink",
        "prev", "next", "is_first", "is_last", "has_prev", "has_next",
        "order", "style", "actor", "effect", "layer",
        "context", "frame_dur", "ratio", "active_unit", "all_lines", "selected_lines", "engine", "processor",
        "format", "floor", "ceil", "deg", "rad", "round",
        "R", "Rs", "Rc", "Rd", "Rm", "Re", "Rfake", "Rcolor",
        "Rds", "Rcs", "Rms", "R2d", "Rbool", "Rstep", "Rr", "clamp", "lerp", "tag_only",
        "pos", "move", "org", "fad", "fade", "clip", "iclip", "c1", "c2", "c3", "c4",
        "color_1", "color_2", "color_3", "color_4", "a1", "a2", "a3", "a4", "alpha",
        "trans", "fscx", "fscy", "fscxy", "frz", "frx", "fry", "fax", "fay", "bord",
        "shad", "blur", "an", "ass_color", "ass_alpha", "random_color", "random_alpha",
        "map_range", "map_value", "ease_in", "ease_out", "ease_in_out", "cubic_in", "cubic_out",
        "elastic", "bounce", "back", "sine_wave", "square_wave", "triangle_wave", "sawtooth_wave",
        "polar", "bezier", "ipol", "time_to_frame", "duration", "parse_ass_time", "format_ass_time",
        "strip_tags", "kana", "shape_circle", "shape_square", "shape_rectangle", "shape_triangle",
        "shape_rhombus", "shape_rounded_corners", "shape_pentagon", "shape_hexagon", "shape_octagon",
        "shape_star", "shape_heart", "resolve_shape", "time_lead_in", "time_lead_out",
        "time_middle_1", "time_middle_2", "time_loop_1", "time_loop_2", "li", "lo", "m1", "m2",
        "l1", "l2", "remember", "recall", "audio_rms", "audio_peak", "audio_band", "audio_fft"
    }
    for i in range(1, 17):
        injected_keys.update({f"in{i}", f"in_{i}", f"In{i}", f"out{i}", f"out_{i}", f"Out{i}"})

    user_modified_keys = set()
    for k in g:
        if isinstance(k, str) and not k.startswith("_") and k not in lua_builtins and k not in injected_keys:
            try:
                val = g[k]
                if val is not None:
                    should_sync = False
                    if k not in initial_vals:
                        should_sync = True
                    else:
                        init_v = initial_vals[k]
                        try:
                            if init_v is not val and init_v != val:
                                should_sync = True
                        except Exception:
                            should_sync = True
                    if should_sync:
                        py_val = _lua_val_to_python(val)
                        if py_val is not None:
                            context[k] = py_val
                            if not _is_lua_callable_or_fn(val):
                                user_modified_keys.add(k)
            except Exception:
                pass

    for unit_key in ("syl", "char", "word"):
        unit_obj = ctx_dict.get(unit_key) or (active_unit if unit_key == "syl" else None)
        if unit_obj and hasattr(g, unit_key):
            lua_unit = getattr(g, unit_key)
            for field in ("x", "y", "center", "middle", "left", "right", "top", "bottom", "start_time", "end_time", "st", "et", "start", "end", "val_start", "val_end", "dur", "duration", "val_dur", "text", "text_stripped"):
                try:
                    val = _get_val_safe(lua_unit, field)
                    if val is not None:
                        init_key = f"{unit_key}_{field}"
                        if init_key not in initial_vals or initial_vals[init_key] != val:
                            user_modified_keys.add(field)
                            user_modified_keys.add(init_key)
                            setattr(unit_obj, field, val)
                            context[init_key] = val
                            context[field] = val
                except Exception:
                    pass

    lua_line = getattr(g, "line", getattr(g, "l", getattr(g, "L", None)))
    if lua_line and line_obj:
        for field in ("text", "raw_text", "style_name", "style", "layer", "start_time", "end_time", "st", "et", "start", "end", "val_start", "val_end", "duration", "dur", "val_dur", "margin_l", "margin_r", "margin_v", "actor", "effect"):
            try:
                val = _get_val_safe(lua_line, field)
                if val is not None:
                    init_key = f"line_{field}"
                    if init_key not in initial_vals or initial_vals[init_key] != val:
                        user_modified_keys.add(field)
                        user_modified_keys.add(init_key)
                        if field in ("style", "style_name"):
                            setattr(line_obj, "style_name", str(val))
                            setattr(line_obj, "style", str(val))
                            context["line_style_name"] = str(val)
                            context["line_style"] = str(val)
                        else:
                            setattr(line_obj, field, val)
                            context[f"line_{field}"] = val
            except Exception:
                pass

    if hasattr(g, "fx") and g.fx is not None:
        from domain.node_engine import _apply_fx_setting
        lua_fx = g.fx
        for field in ("pos_x", "x", "pos_y", "y", "org_x", "org_y", "start_time", "st", "time_start", "end_time", "et", "time_end", "dur", "duration", "time_dur", "align", "layer", "i", "n"):
            try:
                val = _get_val_safe(lua_fx, field)
                if val is not None:
                    init_key = f"fx_{field}"
                    if init_key not in initial_vals or initial_vals[init_key] != val:
                        _apply_fx_setting(field, val, context)
                        user_modified_keys.add(field)
                        user_modified_keys.add(init_key)
            except Exception:
                pass

    all_modified_aliases = _propagate_alias_changes(context, user_modified_keys, active_unit, line_obj)

    for unit_key in ("syl", "char", "word"):
        unit_obj = ctx_dict.get(unit_key)
        if not unit_obj and active_unit:
            unit_type = getattr(active_unit, 'unit_type', '')
            if unit_type == unit_key or (unit_key == 'syl' and type(active_unit).__name__ == 'PyxisSyllable'):
                unit_obj = active_unit
        if unit_obj and hasattr(g, unit_key):
            lua_unit = getattr(g, unit_key)
            is_active = (active_unit is unit_obj)
            for field in ("x", "y", "center", "middle", "left", "right", "top", "bottom", "start_time", "end_time", "st", "et", "start", "end", "val_start", "val_end", "dur", "duration", "val_dur", "text", "text_stripped"):
                try:
                    if field in all_modified_aliases or f"{unit_key}_{field}" in all_modified_aliases:
                        continue
                    val = _get_val_safe(lua_unit, field)
                    if val is not None:
                        setattr(unit_obj, field, val)
                        context[f"{unit_key}_{field}"] = val
                        if is_active:
                            context[f"val_{field}"] = val
                            context[field] = val
                except Exception:
                    pass

    if lua_line and line_obj:
        for field in ("text", "raw_text", "style_name", "style", "layer", "start_time", "end_time", "st", "et", "start", "end", "duration", "dur", "val_dur", "margin_l", "margin_r", "margin_v", "actor", "effect"):
            try:
                if f"line_{field}" in all_modified_aliases or field in all_modified_aliases:
                    continue
                val = _get_val_safe(lua_line, field)
                if val is not None:
                    if field in ("style", "style_name"):
                        setattr(line_obj, "style_name", str(val))
                        setattr(line_obj, "style", str(val))
                        context["line_style_name"] = str(val)
                        context["line_style"] = str(val)
                    else:
                        setattr(line_obj, field, val)
                        context[f"line_{field}"] = val
            except Exception:
                pass



def _pyxis_clamp(val, min_val=0.0, max_val=1.0):
    """Restricts a numerical value within upper and lower inclusive bounds."""
    try:
        v = float(val)
        mn = float(min_val)
        mx = float(max_val)
        low = min(mn, mx)
        high = max(mn, mx)
        return max(low, min(high, v))
    except Exception:
        return val


def _pyxis_lerp(a, b, t):
    """Computes linear interpolation between values a and b at progress factor t."""
    try:
        a_f = float(a)
        b_f = float(b)
        t_f = float(t)
        return a_f + (b_f - a_f) * t_f
    except Exception:
        return a


def _pyxis_tag_only(cond, tag):
    """Conditionally emits an ASS tag string if the boolean condition evaluates to True."""
    return str(tag) if cond else ""


class PyxisTimeModifier:
    """Callable modifier proxy for short timing variables (li, lo, m1, m2, l1, l2).

    Supports functional calls with custom delays and operator overloading for arithmetic
    expressions directly inside user scripts (e.g. `2 * li`, `li + 10`, `float(lo)`).
    """
    def __init__(self, func, context, default_delay=40.0, **default_kwargs):
        self.func = func
        self.context = context
        self.default_delay = default_delay
        self.default_kwargs = default_kwargs

    def __call__(self, delay=None, *args, **kwargs):
        d = self.default_delay if delay is None else delay
        kw = dict(self.default_kwargs)
        kw.update(kwargs)
        return self.func(self.context, d, *args, **kw)

    def _eval(self, delay=None):
        d = self.default_delay if delay is None else delay
        return float(self.func(self.context, d, **self.default_kwargs))

    def __mul__(self, other):
        if isinstance(other, (int, float)):
            return self.func(self.context, float(other), **self.default_kwargs)
        try:
            return self._eval() * float(other)
        except Exception:
            return self._eval()

    def __rmul__(self, other):
        if isinstance(other, (int, float)):
            return self.func(self.context, float(other), **self.default_kwargs)
        try:
            return float(other) * self._eval()
        except Exception:
            return self._eval()

    def __add__(self, other):
        try:
            return self._eval() + float(other)
        except Exception:
            return self._eval()

    def __radd__(self, other):
        try:
            return float(other) + self._eval()
        except Exception:
            return self._eval()

    def __sub__(self, other):
        try:
            return self._eval() - float(other)
        except Exception:
            return self._eval()

    def __rsub__(self, other):
        try:
            return float(other) - self._eval()
        except Exception:
            return self._eval()

    def __truediv__(self, other):
        try:
            return self._eval() / float(other)
        except Exception:
            return self._eval()

    def __rtruediv__(self, other):
        try:
            return float(other) / self._eval()
        except Exception:
            return self._eval()

    def __neg__(self):
        return -self._eval()

    def __pos__(self):
        return self._eval()

    def __abs__(self):
        return abs(self._eval())

    def __float__(self):
        return self._eval()

    def __int__(self):
        return int(self._eval())

    def __round__(self, n=None):
        return round(self._eval(), n)

    def __repr__(self):
        return str(self._eval())

    def __str__(self):
        return str(self._eval())


def execute_python_script(context, script, inputs_map):
    """Executes a Python script within an optimised sandbox with bytecode compilation caching.

    Parses the script into an AST structure, detecting trailing expressions for automatic
    result evaluation ('ast_split'). Injects standard Pyxis helpers (stochastic dispatchers,
    timing modifiers, ASS tag generators, and unit references) and synchronises modified
    variables back to the DAG context.

    Args:
        context (dict): The active Pyxis DAG iteration context.
        script (str): Python script code to compile and execute.
        inputs_map (dict): Mapping of dynamic input port values ('in1'..'in16').

    Returns:
        str: The resulting string representation or generated ASS tags.
    """
    if not script:
        return ""

    script_str = str(script).strip()
    if not script_str:
        return ""

    frame_dur = float(context.get("frame_dur", 41.708333333333336)) if isinstance(context, dict) else 41.708333333333336
    ratio = float(context.get("ratio", context.get("module", 1.0))) if isinstance(context, dict) else 1.0

    import re
    script_str = re.sub(r'(?<![a-zA-Z0-9_])([+-]?\d+(?:\.\d+)?)\s*(li|lo|m1|m2|l1|l2)\b', r'\1 * \2', script_str)
    script_str = re.sub(r'(?<![a-zA-Z0-9_])([+-]?\d+(?:\.\d+)?)\s*f\b', rf'(\1 * {frame_dur})', script_str)
    script_str = re.sub(r'(?<![a-zA-Z0-9_])([+-]?\d+(?:\.\d+)?)\s*r\b', rf'(\1 * {ratio})', script_str)

    eval_scope = DirtyTrackingDict(_get_static_base_scope())
    if context and isinstance(context, dict):
        eval_scope.update(context)

    eval_scope["frame_dur"] = frame_dur
    eval_scope["ratio"] = ratio

    active_unit = eval_scope.get("active_unit")
    if active_unit:
        eval_scope.setdefault("syl", getattr(active_unit, "syl", active_unit))
        eval_scope.setdefault("char", getattr(active_unit, "char", None))
        eval_scope.setdefault("word", getattr(active_unit, "word", None))
        eval_scope.setdefault("line", getattr(active_unit, "line", None))

    eval_scope["l"] = eval_scope.get("line")
    from domain.node_engine import FxContext
    eval_scope["fx"] = FxContext(eval_scope)
    from domain.models import InkNamespace
    eval_scope["ink"] = InkNamespace(eval_scope)

    prev_obj = getattr(active_unit, "prev", None) if active_unit else eval_scope.get("prev")
    next_obj = getattr(active_unit, "next", None) if active_unit else eval_scope.get("next")
    eval_scope["prev"] = prev_obj
    eval_scope["next"] = next_obj
    i_val = int(eval_scope.get("i", getattr(active_unit, "i", 1)))
    n_val = int(eval_scope.get("n", getattr(active_unit, "n", 1)))
    eval_scope["is_first"] = (i_val == 1) or (prev_obj is None)
    eval_scope["is_last"] = (i_val == n_val) or (next_obj is None)
    eval_scope["has_prev"] = (prev_obj is not None)
    eval_scope["has_next"] = (next_obj is not None)
    eval_scope["outputs"] = {}
    eval_scope["out"] = eval_scope["outputs"]

    if inputs_map and isinstance(inputs_map, dict):
        eval_scope["inputs"] = inputs_map
        for k, v in inputs_map.items():
            if isinstance(k, str):
                eval_scope[k] = v
                eval_scope[k.lower()] = v

    from domain.nodes.math_nodes import math_random_master, PyxisByDispatcher

    eval_scope["by"] = PyxisByDispatcher(context)

    def _make_rnd_caller(mode_name, default_step=None):
        """Constructs a callable wrapper for a specific pseudo-random generation mode.

        Supports dynamic argument unpacking (min, max, step) and extracts optional
        iterator scoping keywords ('by', 'iter', 'iterator') to delegate execution
        to math_random_master with deterministic seeding.
        """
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
            clean_kwargs = {k: v for k, v in kwargs.items() if k not in ("min_val", "min", "max_val", "max", "step", "by", "iter", "iterator")}
            return math_random_master(context, mode=mode_name, min_val=mn, max_val=mx, step=st, by=by_val, **clean_kwargs)
        return _caller

    eval_scope["R"] = _make_rnd_caller("R", 1.0)
    eval_scope["Rs"] = _make_rnd_caller("Rs", 1.0)
    eval_scope["Rc"] = _make_rnd_caller("Rc", 0.01)
    eval_scope["Rd"] = _make_rnd_caller("Rd", 0.1)
    eval_scope["Rm"] = _make_rnd_caller("Rm", 0.001)
    eval_scope["Rds"] = _make_rnd_caller("Rds", 0.1)
    eval_scope["Rcs"] = _make_rnd_caller("Rcs", 0.01)
    eval_scope["Rms"] = _make_rnd_caller("Rms", 0.001)
    eval_scope["Rr"] = _make_rnd_caller("Rr", 1.0)
    eval_scope["Rstep"] = _make_rnd_caller("Rstep", 45.0)
    eval_scope["R2d"] = _make_rnd_caller("R2d", 1.0)
    eval_scope["Rbool"] = lambda prob=50.0, **kwargs: math_random_master(context, mode="Rbool", min_val=prob, **kwargs)
    eval_scope["Rcolor"] = lambda c1="#FFFFFF", c2="#000000", **kwargs: math_random_master(context, mode="Rcolor", min_val=c1, max_val=c2, **kwargs)
    eval_scope["Re"] = lambda options="", **kwargs: math_random_master(context, mode="Re", options=options, **kwargs)
    eval_scope["Rfake"] = lambda *args, **kwargs: math_random_master(context, mode="Rfake", *args, **kwargs)
    eval_scope["rand"] = eval_scope["R"]

    eval_scope["clamp"] = _pyxis_clamp
    eval_scope["lerp"] = _pyxis_lerp
    eval_scope["tag_only"] = _pyxis_tag_only

    from domain.nodes.time_nodes import time_lead_in, time_lead_out, time_middle_1, time_middle_2, time_loop_1, time_loop_2
    eval_scope["time_lead_in"] = lambda delay=40, base=None: time_lead_in(context, delay=delay, base=base)
    eval_scope["time_lead_out"] = lambda delay=40, base=None: time_lead_out(context, delay=delay, base=base)
    eval_scope["time_middle_1"] = lambda delay=30, base=None: time_middle_1(context, delay=delay, base=base)
    eval_scope["time_middle_2"] = lambda delay=30, base=None: time_middle_2(context, delay=delay, base=base)
    eval_scope["time_loop_1"] = lambda delay=30, mode="leadin", base=None: time_loop_1(context, delay=delay, mode=mode, base=base)
    eval_scope["time_loop_2"] = lambda delay=30, mode="leadin", base=None: time_loop_2(context, delay=delay, mode=mode, base=base)

    eval_scope["li"] = PyxisTimeModifier(time_lead_in, context, default_delay=40.0)
    eval_scope["lo"] = PyxisTimeModifier(time_lead_out, context, default_delay=40.0)
    eval_scope["m1"] = PyxisTimeModifier(time_middle_1, context, default_delay=30.0)
    eval_scope["m2"] = PyxisTimeModifier(time_middle_2, context, default_delay=30.0)
    eval_scope["l1"] = PyxisTimeModifier(time_loop_1, context, default_delay=30.0, mode="leadin")
    eval_scope["l2"] = PyxisTimeModifier(time_loop_2, context, default_delay=30.0, mode="leadin")

    from domain.nodes.time_nodes import PyxisSyncHelper, calculate_sync_gap
    from domain.models import AdjacentUnitProxy
    eval_scope["sync"] = PyxisSyncHelper(context)
    eval_scope["calculate_sync_gap"] = lambda *a, **kw: calculate_sync_gap(context, *a, **kw)
    eval_scope["prev"] = AdjacentUnitProxy("prev", eval_scope.get("prev"))
    eval_scope["next"] = AdjacentUnitProxy("next", eval_scope.get("next"))

    from domain.nodes.audio_nodes import audio_rms, audio_peak, audio_band, audio_fft
    eval_scope["audio_rms"] = lambda *args, **kwargs: audio_rms(*args, context=context, **kwargs)
    eval_scope["audio_peak"] = lambda *args, **kwargs: audio_peak(*args, context=context, **kwargs)
    eval_scope["audio_band"] = lambda *args, **kwargs: audio_band(*args, context=context, **kwargs)
    eval_scope["audio_fft"] = lambda *args, **kwargs: audio_fft(*args, context=context, **kwargs)

    eval_scope["result"] = ""

    if script_str in _COMPILED_SCRIPT_CACHE:
        compiled_entry = _COMPILED_SCRIPT_CACHE[script_str]
        _COMPILED_SCRIPT_CACHE.move_to_end(script_str)
    else:
        import ast
        try:
            tree = ast.parse(script_str, "<pyxis_script>", "exec")
            ast_meta = _analyze_script_mutations(tree)
            if tree.body and isinstance(tree.body[-1], ast.Expr):
                exec_body = tree.body[:-1]
                eval_expr = ast.Expression(tree.body[-1].value)
                code_exec = compile(ast.Module(body=exec_body, type_ignores=[]), "<pyxis_script>", "exec") if exec_body else None
                code_eval = compile(eval_expr, "<pyxis_script>", "eval")
                compiled_entry = ("ast_split", (code_exec, code_eval), ast_meta)
            else:
                code_exec = compile(tree, "<pyxis_script>", "exec")
                compiled_entry = ("exec", code_exec, ast_meta)
        except Exception:
            try:
                tree = ast.parse(script_str, "<pyxis_script>", "eval")
                code_eval = compile(tree, "<pyxis_script>", "eval")
                ast_meta = _analyze_script_mutations(tree)
                compiled_entry = ("eval", code_eval, ast_meta)
            except Exception:
                try:
                    tree = ast.parse(script_str, "<pyxis_script>", "exec")
                    code_exec = compile(tree, "<pyxis_script>", "exec")
                    ast_meta = _analyze_script_mutations(tree)
                    compiled_entry = ("exec", code_exec, ast_meta)
                except Exception as comp_err:
                    compiled_entry = ("err", str(comp_err), None)
        if len(_COMPILED_SCRIPT_CACHE) >= _MAX_COMPILED_SCRIPT_CACHE:
            _COMPILED_SCRIPT_CACHE.popitem(last=False)
        _COMPILED_SCRIPT_CACHE[script_str] = compiled_entry

    kind, code_obj, ast_meta = compiled_entry

    initial_vals = None
    if ast_meta is None or ast_meta.has_dynamic_mutation:
        initial_vals = {k: eval_scope[k] for k in eval_scope if isinstance(k, str) and not callable(eval_scope[k])}
        for unit_key in ("syl", "char", "word"):
            u_obj = eval_scope.get(unit_key)
            if u_obj:
                for attr in ("x", "y", "center", "middle", "left", "right", "top", "bottom", "start_time", "end_time", "st", "et", "start", "end", "dur", "duration", "text", "text_stripped"):
                    val = getattr(u_obj, attr, None)
                    if val is not None:
                        initial_vals[f"{unit_key}_{attr}"] = val

    eval_scope.dirty_keys.clear()
    import builtins
    eval_scope["__builtins__"] = builtins
    res_str = ""
    res = None
    res_eval = None
    explicit_res = None
    if kind == "ast_split":
        code_exec, code_eval = code_obj
        try:
            if code_exec:
                exec(code_exec, eval_scope)
            res_eval = eval(code_eval, eval_scope)
            explicit_res = eval_scope.get("result", "")
            if explicit_res != "":
                res_str = str(explicit_res)
            elif res_eval is not None:
                res_str = str(res_eval)
            else:
                res_str = ""
        except Exception as e:
            res_str = f"[Err Python Script: {e}]"
    elif kind == "eval":
        try:
            res = eval(code_obj, eval_scope)
            res_str = str(res) if res is not None else str(eval_scope.get("result", ""))
        except Exception as e:
            res_str = f"[Err Python Script: {e}]"
    elif kind == "exec":
        try:
            exec(code_obj, eval_scope)
            res = eval_scope.get("result", "")
            res_str = str(res) if res is not None else ""
        except Exception as e:
            res_str = f"[Err Python Script: {e}]"
    else:
        res_str = f"[Err Python Script: {code_obj}]"

    _sync_python_scope_to_context(eval_scope, context, initial_vals=initial_vals, ast_meta=ast_meta)

    script_outputs = {}
    py_outputs = eval_scope.get("outputs")
    if isinstance(py_outputs, dict):
        for k, v in py_outputs.items():
            script_outputs[k] = v
            if isinstance(k, int):
                script_outputs[f"out{k}"] = v
    py_out = eval_scope.get("out")
    if isinstance(py_out, dict) and py_out is not py_outputs:
        for k, v in py_out.items():
            script_outputs[k] = v
    for i in range(1, 17):
        for prefix in (f"out{i}", f"out_{i}", f"Out{i}"):
            v = eval_scope.get(prefix)
            if v is not None:
                script_outputs[f"out{i}"] = v
                script_outputs[i] = v
                break

    if kind == "ast_split":
        if isinstance(eval_scope.get("result"), dict):
            for k, v in eval_scope["result"].items():
                script_outputs[k] = v
        elif isinstance(res_eval, dict):
            for k, v in res_eval.items():
                script_outputs[k] = v
    elif kind in ("eval", "exec"):
        res_raw = eval_scope.get("result") if kind == "exec" else res
        if isinstance(res_raw, dict):
            for k, v in res_raw.items():
                script_outputs[k] = v

    if isinstance(context, dict):
        context["_script_outputs"] = script_outputs
        context["outputs"] = script_outputs
        if res_str and not res_str.startswith("[Err"):
            context["script_result"] = res_str

    return res_str


def execute_lua_script(context, script, inputs_map):
    """Executes a Lua script via Lupa with injected Pyxis Nodes contextual environment.

    Initialises an isolated Lua 5.1/LuaJIT runtime, sets up numerical and ASS formatting
    helpers, binds typographic unit and line tables, executes the script wrapped in a
    protected entry point, and synchronises mutated global variables back to Python.

    Args:
        context (dict): The active Pyxis DAG iteration context.
        script (str): Lua script code to evaluate.
        inputs_map (dict): Mapping of dynamic input port values ('in1'..'in16').

    Returns:
        str: The resulting string representation or generated ASS tags.
    """
    try:
        import lupa
    except ImportError:
        return "[Err Lua: 'lupa' library not installed in Python]"

    try:
        frame_dur = float(context.get("frame_dur", 41.708333333333336)) if isinstance(context, dict) else 41.708333333333336
        ratio = float(context.get("ratio", context.get("module", 1.0))) if isinstance(context, dict) else 1.0

        import re
        script_str = re.sub(r'(?<![a-zA-Z0-9_])([+-]?\d+(?:\.\d+)?)\s*(li|lo|m1|m2|l1|l2)\b', r'\1 * \2', str(script or ""))
        script_str = re.sub(r'(?<![a-zA-Z0-9_])([+-]?\d+(?:\.\d+)?)\s*f\b', rf'(\1 * {frame_dur})', script_str)
        script_str = re.sub(r'(?<![a-zA-Z0-9_])([+-]?\d+(?:\.\d+)?)\s*r\b', rf'(\1 * {ratio})', script_str)
        script_str = re.sub(r'\b(l|line|syl|char|word|L|S|C|W)\.end\b', r'\1.end_time', script_str)
        script_str = re.sub(r'\b(l|line|syl|char|word|L|S|C|W)\.start\b', r'\1.start_time', script_str)

        lua = lupa.LuaRuntime(unpack_returned_tuples=True)
        g = lua.globals()

        lua.execute("format = string.format")
        lua.execute("floor = math.floor; ceil = math.ceil; deg = math.deg; rad = math.rad")
        lua.execute("""
        math.round = function(num, idp)
            if not num then return 0 end
            local mult = 10^(idp or 0)
            return math.floor(num * mult + 0.5) / mult
        end
        round = math.round
        """)

        g.frame_dur = frame_dur
        g.ratio = ratio

        for i in range(1, 17):
            g[f"in{i}"] = ""
            g[f"in_{i}"] = ""
            g[f"In{i}"] = ""

        g.inputs = lua.table_from(inputs_map)
        for k, v in inputs_map.items():
            if isinstance(k, str):
                g[k] = v
                g[k.lower()] = v

        ctx_dict = dict(context or {})
        for k, v in ctx_dict.items():
            if isinstance(k, str) and not k.startswith("_"):
                if hasattr(v, '__class__') and ('lupa' in str(type(v)) or type(v).__name__.startswith('_Lua')):
                    continue
                if isinstance(v, (int, float, str, bool)):
                    g[k] = v
                elif isinstance(v, (list, tuple)):
                    try:
                        g[k] = lua.table_from(v)
                    except Exception:
                        pass
                elif isinstance(v, dict):
                    try:
                        g[k] = lua.table_from(v)
                    except Exception:
                        pass

        from domain.nodes.math_nodes import math_random_master, PyxisByDispatcher

        g.by = PyxisByDispatcher(context)

        def _make_lua_rnd_caller(mode_name, default_step=None):
            """Constructs a Lua-callable wrapper for a pseudo-random generation mode.

            Extracts positional arguments and keyword bounds from Lua calls and invokes
            math_random_master within the active Pyxis execution context.
            """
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
                clean_kwargs = {k: v for k, v in kwargs.items() if k not in ("min_val", "min", "max_val", "max", "step", "by", "iter", "iterator")}
                return math_random_master(context, mode=mode_name, min_val=mn, max_val=mx, step=st, by=by_val, **clean_kwargs)
            return _caller

        g.R = _make_lua_rnd_caller("R", 1.0)
        g.Rs = _make_lua_rnd_caller("Rs", 1.0)
        g.Rc = _make_lua_rnd_caller("Rc", 0.01)
        g.Rd = _make_lua_rnd_caller("Rd", 0.1)
        g.Rm = _make_lua_rnd_caller("Rm", 0.001)
        g.Rds = _make_lua_rnd_caller("Rds", 0.1)
        g.Rcs = _make_lua_rnd_caller("Rcs", 0.01)
        g.Rms = _make_lua_rnd_caller("Rms", 0.001)
        g.Rr = _make_lua_rnd_caller("Rr", 1.0)
        g.Rstep = _make_lua_rnd_caller("Rstep", 45.0)
        g.R2d = _make_lua_rnd_caller("R2d", 1.0)
        g.Rbool = lambda prob=50.0, **kwargs: math_random_master(context, mode="Rbool", min_val=prob, **kwargs)
        g.Rcolor = lambda c1="#FFFFFF", c2="#000000", **kwargs: math_random_master(context, mode="Rcolor", min_val=c1, max_val=c2, **kwargs)
        g.Re = lambda options="", **kwargs: math_random_master(context, mode="Re", options=options, **kwargs)
        g.Rfake = lambda *args, **kwargs: math_random_master(context, mode="Rfake", *args, **kwargs)
        g.rand = g.R

        g.clamp = _pyxis_clamp
        g.lerp = _pyxis_lerp
        g.tag_only = _pyxis_tag_only
        g.pos = _pyxis_pos
        g.move = _pyxis_move
        g.org = _pyxis_org
        g.fad = _pyxis_fad
        g.fade = _pyxis_fade
        g.clip = _pyxis_clip
        g.iclip = _pyxis_iclip
        g.c1 = _pyxis_c1
        g.c2 = _pyxis_c2
        g.c3 = _pyxis_c3
        g.c4 = _pyxis_c4
        g.color_1 = _pyxis_c1
        g.color_2 = _pyxis_c2
        g.color_3 = _pyxis_c3
        g.color_4 = _pyxis_c4
        g.a1 = _pyxis_a1
        g.a2 = _pyxis_a2
        g.a3 = _pyxis_a3
        g.a4 = _pyxis_a4
        g.alpha = _pyxis_alpha
        g.trans = _pyxis_trans
        g.fscx = _pyxis_fscx
        g.fscy = _pyxis_fscy
        g.fscxy = _pyxis_fscxy
        g.frz = _pyxis_frz
        g.frx = _pyxis_frx
        g.fry = _pyxis_fry
        g.fax = _pyxis_fax
        g.fay = _pyxis_fay
        g.bord = _pyxis_bord
        g.shad = _pyxis_shad
        g.blur = _pyxis_blur
        g.an = _pyxis_an
        g.ass_color = _pyxis_ass_color
        g.ass_alpha = _pyxis_ass_alpha
        g.random_color = _pyxis_random_color
        g.random_alpha = _pyxis_random_alpha
        g.map_range = _pyxis_map_range
        g.map_value = _pyxis_map_range
        g.ease_in = _pyxis_ease_in
        g.ease_out = _pyxis_ease_out
        g.ease_in_out = _pyxis_ease_in_out
        g.cubic_in = _pyxis_cubic_in
        g.cubic_out = _pyxis_cubic_out
        g.elastic = _pyxis_elastic
        g.bounce = _pyxis_bounce
        g.back = _pyxis_back
        g.sine_wave = _pyxis_sine_wave
        g.square_wave = _pyxis_square_wave
        g.triangle_wave = _pyxis_triangle_wave
        g.sawtooth_wave = _pyxis_sawtooth_wave
        g.polar = _pyxis_polar
        g.bezier = _pyxis_bezier
        g.ipol = _pyxis_ipol
        g.time_to_frame = _pyxis_time_to_frame
        g.duration = lambda obj=None: _pyxis_duration(obj, context)
        g.parse_ass_time = _pyxis_parse_ass_time
        g.format_ass_time = _pyxis_format_ass_time
        g.strip_tags = _pyxis_strip_tags
        g.kana = _pyxis_kana

        try:
            from domain.nodes.shape_nodes import (
                shape_circle, shape_square, shape_rectangle, shape_triangle, shape_rhombus,
                shape_rounded_corners, shape_pentagon, shape_hexagon, shape_octagon,
                shape_star, shape_heart, resolve_shape_value
            )
            g.shape_circle = lambda: shape_circle(context)
            g.shape_square = lambda: shape_square(context)
            g.shape_rectangle = lambda: shape_rectangle(context)
            g.shape_triangle = lambda: shape_triangle(context)
            g.shape_rhombus = lambda: shape_rhombus(context)
            g.shape_rounded_corners = lambda: shape_rounded_corners(context)
            g.shape_pentagon = lambda: shape_pentagon(context)
            g.shape_hexagon = lambda: shape_hexagon(context)
            g.shape_octagon = lambda: shape_octagon(context)
            g.shape_star = lambda: shape_star(context)
            g.shape_heart = lambda: shape_heart(context)
            g.resolve_shape = lambda name: resolve_shape_value(name, context)
        except ImportError:
            pass

        from domain.nodes.time_nodes import time_lead_in, time_lead_out, time_middle_1, time_middle_2, time_loop_1, time_loop_2
        g.time_lead_in = lambda delay=40, base=None: time_lead_in(context, delay=delay, base=base)
        g.time_lead_out = lambda delay=40, base=None: time_lead_out(context, delay=delay, base=base)
        g.time_middle_1 = lambda delay=30, base=None: time_middle_1(context, delay=delay, base=base)
        g.time_middle_2 = lambda delay=30, base=None: time_middle_2(context, delay=delay, base=base)
        g.time_loop_1 = lambda delay=30, mode="leadin", base=None: time_loop_1(context, delay=delay, mode=mode, base=base)
        g.time_loop_2 = lambda delay=30, mode="leadin", base=None: time_loop_2(context, delay=delay, mode=mode, base=base)

        lua.execute("""
        local function _make_mod(fn, def_d)
            local obj = {}
            setmetatable(obj, {
                __call = function(t, d, base)
                    return fn(d or def_d, base)
                end,
                __mul = function(a, b)
                    if type(a) == "number" then return fn(a)
                    elseif type(b) == "number" then return fn(b)
                    else
                        local va = (type(a) == "number") and a or fn(def_d)
                        local vb = (type(b) == "number") and b or fn(def_d)
                        return va * vb
                    end
                end,
                __add = function(a, b)
                    local va = (type(a) == "number") and a or fn(def_d)
                    local vb = (type(b) == "number") and b or fn(def_d)
                    return va + vb
                end,
                __sub = function(a, b)
                    local va = (type(a) == "number") and a or fn(def_d)
                    local vb = (type(b) == "number") and b or fn(def_d)
                    return va - vb
                end,
                __unm = function(t) return -fn(def_d) end
            })
            return obj
        end
        li = _make_mod(time_lead_in, 40)
        lo = _make_mod(time_lead_out, 40)
        m1 = _make_mod(time_middle_1, 30)
        m2 = _make_mod(time_middle_2, 30)
        l1 = _make_mod(time_loop_1, 30)
        l2 = _make_mod(time_loop_2, 30)
        """)

        from domain.nodes.time_nodes import calculate_sync_gap
        g._py_calculate_sync_gap = lambda d="next", m="order", mg=None: calculate_sync_gap(context, direction=d, mode=m, max_gap=mg)
        for k_alias in ("prev", "next", "order", "style", "actor", "effect", "layer"):
            setattr(g, k_alias, k_alias)

        lua.execute("""
        local _sync_obj = {}
        setmetatable(_sync_obj, {
            __call = function(t, d, m, mg)
                return _py_calculate_sync_gap(d or "next", m or "order", mg)
            end,
            __index = function(t, k)
                local name = string.lower(tostring(k))
                local d = "next"
                local m = "order"
                if string.find(name, "prev") or name == "p" then d = "prev" end
                if string.find(name, "next") or name == "n" then d = "next" end
                for _, mode_name in ipairs({"style", "actor", "effect", "layer", "order"}) do
                    if string.find(name, mode_name) then
                        m = mode_name
                        break
                    end
                end
                return _py_calculate_sync_gap(d, m, nil)
            end
        })
        sync = _sync_obj
        """)

        remember_fn = ctx_dict.get("remember")
        recall_fn = ctx_dict.get("recall")
        g.remember = lambda k, v: remember_fn(k, v) if callable(remember_fn) else v
        g.recall = lambda k, default=None: recall_fn(k, default) if callable(recall_fn) else default

        from domain.nodes.audio_nodes import audio_rms, audio_peak, audio_band, audio_fft
        g.audio_rms = lambda start_ms=None, end_ms=None, path=None: audio_rms(start_ms, end_ms, path, context=context)
        g.audio_peak = lambda start_ms=None, end_ms=None, path=None: audio_peak(start_ms, end_ms, path, context=context)
        g.audio_band = lambda start_ms=None, end_ms=None, min_hz=20, max_hz=250, path=None: audio_band(start_ms, end_ms, min_hz, max_hz, path, context=context)
        g.audio_fft = lambda start_ms=None, end_ms=None, num_bands=16, min_hz=20, max_hz=16000, path=None: lua.table_from(audio_fft(start_ms, end_ms, num_bands, min_hz, max_hz, path, context=context))

        line_tbl = None
        line_ink_tbl = None
        line_obj = ctx_dict.get("line") or ctx_dict.get("l") or ctx_dict.get("L")
        if line_obj:
            line_ink = getattr(line_obj, "ink", None)
            if line_ink is not None:
                line_ink_tbl = lua.table_from({
                    "left": line_ink.left,
                    "right": line_ink.right,
                    "top": line_ink.top,
                    "bottom": line_ink.bottom,
                    "width": line_ink.width,
                    "height": line_ink.height,
                    "center": line_ink.center,
                    "middle": line_ink.middle,
                    "x": line_ink.x,
                    "y": line_ink.y
                })
            line_dict = {
                "layer": getattr(line_obj, "layer", 0),
                "style_name": getattr(line_obj, "style_name", getattr(line_obj, "style", "Default")),
                "style": getattr(line_obj, "style", getattr(line_obj, "style_name", "Default")),
                "text": getattr(line_obj, "text", ""),
                "raw_text": getattr(line_obj, "raw_text", getattr(line_obj, "text", "")),
                "start_time": getattr(line_obj, "start_time", 0),
                "end_time": getattr(line_obj, "end_time", 0),
                "start": getattr(line_obj, "start_time", 0),
                "end": getattr(line_obj, "end_time", 0),
                "st": getattr(line_obj, "start_time", 0),
                "et": getattr(line_obj, "end_time", 0),
                "duration": getattr(line_obj, "duration", 0),
                "dur": getattr(line_obj, "dur", getattr(line_obj, "duration", 0)),
                "width": getattr(line_obj, "width", 0.0),
                "height": getattr(line_obj, "height", 0.0),
                "left": getattr(line_obj, "left", 0.0),
                "right": getattr(line_obj, "right", 0.0),
                "top": getattr(line_obj, "top", 0.0),
                "bottom": getattr(line_obj, "bottom", 0.0),
                "center": getattr(line_obj, "center", 0.0),
                "middle": getattr(line_obj, "middle", 0.0),
                "x": getattr(line_obj, "x", getattr(line_obj, "center", 0.0)),
                "y": getattr(line_obj, "y", getattr(line_obj, "middle", 0.0)),
                "margin_l": getattr(line_obj, "margin_l", 0),
                "margin_r": getattr(line_obj, "margin_r", 0),
                "margin_v": getattr(line_obj, "margin_v", 0),
                "actor": getattr(line_obj, "actor", ""),
                "effect": getattr(line_obj, "effect", ""),
                "tags": getattr(line_obj, "tags", ""),
                "i": getattr(line_obj, "i", 1),
                "n": getattr(line_obj, "n", 1)
            }
            from domain.ass_kinetics import extract_line_org_props
            line_dict.update(extract_line_org_props(line_obj))
            if line_ink_tbl is not None:
                line_dict["ink"] = line_ink_tbl
            line_tbl = lua.table_from(line_dict)
            g.line = line_tbl
            g.l = line_tbl

        active_unit_obj = ctx_dict.get("active_unit")
        syl_tbl = None
        syl_unit = ctx_dict.get("syl") or active_unit_obj
        if syl_unit:
            syl_tbl = _build_unit_lua_table(lua, syl_unit, line_tbl)
            g.syl = syl_tbl
        word_tbl = None
        word_unit = ctx_dict.get("word") or getattr(active_unit_obj, "word", None)
        if word_unit:
            word_tbl = _build_unit_lua_table(lua, word_unit, line_tbl)
            g.word = word_tbl
        char_tbl = None
        char_unit = ctx_dict.get("char") or getattr(active_unit_obj, "char", None)
        if char_unit:
            char_tbl = _build_unit_lua_table(lua, char_unit, line_tbl)
            g.char = char_tbl

        prev_tbl = None
        prev_obj = getattr(active_unit_obj, "prev", None) if active_unit_obj else ctx_dict.get("prev")
        if prev_obj:
            prev_tbl = _build_unit_lua_table(lua, prev_obj, line_tbl)
            g.prev = prev_tbl
        else:
            g.prev = None

        next_tbl = None
        next_obj = getattr(active_unit_obj, "next", None) if active_unit_obj else ctx_dict.get("next")
        if next_obj:
            next_tbl = _build_unit_lua_table(lua, next_obj, line_tbl)
            g.next = next_tbl
        else:
            g.next = None

        i_val = int(ctx_dict.get("i", getattr(active_unit_obj, "i", 1)))
        n_val = int(ctx_dict.get("n", getattr(active_unit_obj, "n", 1)))
        g.is_first = (i_val == 1) or (prev_obj is None)
        g.is_last = (i_val == n_val) or (next_obj is None)
        g.has_prev = (prev_obj is not None)
        g.has_next = (next_obj is not None)

        g.outputs = lua.table_from({})
        g.out = g.outputs
        for i in range(1, 17):
            g[f"out{i}"] = None
            g[f"out_{i}"] = None
            g[f"Out{i}"] = None

        ink_tbl_dict = {
            "l": line_ink_tbl,
            "line": line_ink_tbl,
            "syl": syl_tbl["ink"] if (syl_tbl and "ink" in syl_tbl) else None,
            "char": char_tbl["ink"] if (char_tbl and "ink" in char_tbl) else None,
            "word": word_tbl["ink"] if (word_tbl and "ink" in word_tbl) else None,
        }
        active_ink = getattr(active_unit_obj or syl_unit or line_obj, "ink", None)
        if active_ink is not None:
            ink_tbl_dict.update({
                "left": active_ink.left,
                "right": active_ink.right,
                "top": active_ink.top,
                "bottom": active_ink.bottom,
                "width": active_ink.width,
                "height": active_ink.height,
                "center": active_ink.center,
                "middle": active_ink.middle,
                "x": active_ink.x,
                "y": active_ink.y
            })
        g.ink = lua.table_from(ink_tbl_dict)

        fx_pos_x = ctx_dict.get("fx_pos_x", ctx_dict.get("x", 0.0))
        fx_pos_y = ctx_dict.get("fx_pos_y", ctx_dict.get("y", 0.0))
        fx_st = ctx_dict.get("fx_start_time", ctx_dict.get("start_time", 0.0))
        fx_et = ctx_dict.get("fx_end_time", ctx_dict.get("end_time", 0.0))
        fx_dur = ctx_dict.get("fx_dur", ctx_dict.get("dur", 0.0))
        fx_align = ctx_dict.get("fx_align", 5)
        fx_i = ctx_dict.get("fx_i", ctx_dict.get("i", 1))
        fx_n = ctx_dict.get("fx_n", ctx_dict.get("n", 1))

        g._fx_data = lua.table_from({
            "pos_x": fx_pos_x,
            "pos_y": fx_pos_y,
            "x": fx_pos_x,
            "y": fx_pos_y,
            "i": fx_i,
            "n": fx_n,
            "start_time": fx_st,
            "st": fx_st,
            "time_start": fx_st,
            "end_time": fx_et,
            "et": fx_et,
            "time_end": fx_et,
            "dur": fx_dur,
            "duration": fx_dur,
            "time_dur": fx_dur,
            "align": fx_align
        })
        lua.execute("""
        do
            local _init_st = st
            local _init_start_time = start_time
            local _init_et = et
            local _init_end_time = end_time
            local _init_dur = dur
            local _init_duration = duration
            local _dur_override = nil
            local _data = _fx_data
            local function _resolve_st()
                if st ~= _init_st and type(st) == "number" then return st end
                if start_time ~= _init_start_time and type(start_time) == "number" then return start_time end
                return rawget(_data, "start_time")
            end
            local function _resolve_et()
                if et ~= _init_et and type(et) == "number" then return et end
                if end_time ~= _init_end_time and type(end_time) == "number" then return end_time end
                return rawget(_data, "end_time")
            end
            fx = setmetatable({}, {
                __index = function(_, k)
                    if k == "start_time" or k == "st" or k == "time_start" then
                        return _resolve_st()
                    elseif k == "end_time" or k == "et" or k == "time_end" then
                        return _resolve_et()
                    elseif k == "dur" or k == "duration" or k == "time_dur" then
                        local st_changed = (st ~= _init_st) or (start_time ~= _init_start_time)
                        local et_changed = (et ~= _init_et) or (end_time ~= _init_end_time)
                        if _dur_override ~= nil and not st_changed and not et_changed then
                            return _dur_override
                        end
                        if dur ~= _init_dur and type(dur) == "number" and not st_changed and not et_changed then
                            return dur
                        end
                        if duration ~= _init_duration and type(duration) == "number" and not st_changed and not et_changed then
                            return duration
                        end
                        local s = _resolve_st()
                        local e = _resolve_et()
                        if type(s) == "number" and type(e) == "number" then
                            local d = e - s
                            if d < 0 then d = 0 end
                            return math.floor(d * 1000 + 0.5) / 1000
                        end
                        return rawget(_data, "dur")
                    end
                    return rawget(_data, k)
                end,
                __newindex = function(_, k, v)
                    if k == "start_time" or k == "st" or k == "time_start" then
                        rawset(_data, "start_time", v)
                        rawset(_data, "st", v)
                        rawset(_data, "time_start", v)
                        st = v
                        start_time = v
                        _init_st = v
                        _init_start_time = v
                        _dur_override = nil
                    elseif k == "end_time" or k == "et" or k == "time_end" then
                        rawset(_data, "end_time", v)
                        rawset(_data, "et", v)
                        rawset(_data, "time_end", v)
                        et = v
                        end_time = v
                        _init_et = v
                        _init_end_time = v
                        _dur_override = nil
                    elseif k == "dur" or k == "duration" or k == "time_dur" then
                        rawset(_data, "dur", v)
                        rawset(_data, "duration", v)
                        rawset(_data, "time_dur", v)
                        _dur_override = v
                        if type(v) == "number" then
                            local s = _resolve_st()
                            if type(s) == "number" then
                                local new_et = math.floor((s + v) * 1000 + 0.5) / 1000
                                rawset(_data, "end_time", new_et)
                                rawset(_data, "et", new_et)
                                rawset(_data, "time_end", new_et)
                                et = new_et
                                end_time = new_et
                                _init_et = new_et
                                _init_end_time = new_et
                            end
                        end
                    else
                        rawset(_data, k, v)
                    end
                end
            })
        end
        """)

        g.result = ""

        initial_vals = {
            "fx_pos_x": fx_pos_x,
            "fx_x": fx_pos_x,
            "fx_pos_y": fx_pos_y,
            "fx_y": fx_pos_y,
            "fx_start_time": fx_st,
            "fx_st": fx_st,
            "fx_time_start": fx_st,
            "fx_end_time": fx_et,
            "fx_et": fx_et,
            "fx_time_end": fx_et,
            "fx_dur": fx_dur,
            "fx_duration": fx_dur,
            "fx_time_dur": fx_dur,
            "fx_align": fx_align,
            "fx_i": fx_i,
            "fx_n": fx_n
        }
        for k, v in ctx_dict.items():
            if isinstance(k, str) and not _is_lua_callable_or_fn(v):
                if isinstance(v, (int, float, str, bool)):
                    initial_vals[k] = v

        for unit_key in ("syl", "char", "word"):
            u_obj = ctx_dict.get(unit_key) or (active_unit_obj if unit_key == "syl" else getattr(active_unit_obj, unit_key, None))
            if u_obj:
                st_u = getattr(u_obj, "start_time", getattr(u_obj, "start", getattr(u_obj, "st", None)))
                et_u = getattr(u_obj, "end_time", getattr(u_obj, "end", getattr(u_obj, "et", None)))
                dur_u = getattr(u_obj, "duration", getattr(u_obj, "dur", None))
                for attr in ("x", "y", "center", "middle", "left", "right", "top", "bottom", "text", "text_stripped"):
                    val = getattr(u_obj, attr, None)
                    if val is not None:
                        initial_vals[f"{unit_key}_{attr}"] = val
                        if attr not in initial_vals:
                            initial_vals[attr] = val
                if st_u is not None:
                    for alias in ("start_time", "st", "val_start", "start"):
                        initial_vals[f"{unit_key}_{alias}"] = st_u
                        if alias not in initial_vals:
                            initial_vals[alias] = st_u
                if et_u is not None:
                    for alias in ("end_time", "et", "val_end", "end"):
                        initial_vals[f"{unit_key}_{alias}"] = et_u
                        if alias not in initial_vals:
                            initial_vals[alias] = et_u
                if dur_u is not None:
                    for alias in ("dur", "duration", "val_dur"):
                        initial_vals[f"{unit_key}_{alias}"] = dur_u
                        if alias not in initial_vals:
                            initial_vals[alias] = dur_u

        line_obj_init = ctx_dict.get("line") or ctx_dict.get("l") or ctx_dict.get("L")
        if line_obj_init:
            st_l = getattr(line_obj_init, "start_time", getattr(line_obj_init, "start", getattr(line_obj_init, "st", None)))
            et_l = getattr(line_obj_init, "end_time", getattr(line_obj_init, "end", getattr(line_obj_init, "et", None)))
            dur_l = getattr(line_obj_init, "duration", getattr(line_obj_init, "dur", None))
            for attr in ("text", "raw_text", "style_name", "style", "layer", "margin_l", "margin_r", "margin_v", "actor", "effect"):
                val = getattr(line_obj_init, attr, None)
                if val is not None:
                    initial_vals[f"line_{attr}"] = val
                    if attr not in initial_vals:
                        initial_vals[attr] = val
            if st_l is not None:
                for alias in ("start_time", "st", "val_start", "start"):
                    initial_vals[f"line_{alias}"] = st_l
            if et_l is not None:
                for alias in ("end_time", "et", "val_end", "end"):
                    initial_vals[f"line_{alias}"] = et_l
            if dur_l is not None:
                for alias in ("dur", "duration", "val_dur"):
                    initial_vals[f"line_{alias}"] = dur_l

        lua_wrapper = f"function _pyxis_main()\n{script_str}\nend"
        lua.execute(lua_wrapper)
        res = lua.globals()._pyxis_main()
        if res is None:
            res = lua.globals().result
        res_str = str(res) if res is not None else ""

        _sync_lua_globals_to_context(g, context, ctx_dict, initial_vals=initial_vals)

        script_outputs = {}
        lua_outputs = getattr(g, "outputs", getattr(g, "out", None))
        if lua_outputs is not None:
            try:
                for k, v in lua_outputs.items():
                    script_outputs[k] = v
                    if isinstance(k, int):
                        script_outputs[f"out{k}"] = v
            except Exception:
                pass
        for i in range(1, 17):
            for prefix in (f"out{i}", f"out_{i}", f"Out{i}"):
                v = getattr(g, prefix, None)
                if v is not None:
                    script_outputs[f"out{i}"] = v
                    script_outputs[i] = v
                    break

        if type(res).__name__ == "_LuaTable":
            try:
                for k, v in res.items():
                    script_outputs[k] = v
            except Exception:
                pass
        elif isinstance(res, dict):
            for k, v in res.items():
                script_outputs[k] = v

        if isinstance(context, dict):
            context["_script_outputs"] = script_outputs
            context["outputs"] = script_outputs
            if res_str and not res_str.startswith("[Err"):
                context["script_result"] = res_str

        return res_str
    except Exception as e:
        err_msg = str(e)
        import re
        m = re.search(r':(\d+):', err_msg)
        if m:
            raw_ln = int(m.group(1))
            adj_ln = max(1, raw_ln - 1)
            err_msg = err_msg.replace(f":{raw_ln}:", f":{adj_ln}:", 1)
        return f"[Err Lua Script: {err_msg}]"

def code_script_master(context, script="", language="Python", **inputs_map):
    """Dispatches code execution for the System/Script Code node.

    Routes execution to either the Python sandbox or the Lua Lupa runtime based
    on the selected language property.

    Args:
        context (dict): The active Pyxis DAG iteration context.
        script (str): Embedded source code to execute.
        language (str): Target runtime language ("Python" or "Lua").
        **inputs_map: Dynamic input arguments connected to node input ports.

    Returns:
        str: Resulting formatted string, ASS tags, or diagnostic error message.
    """
    script_str = str(script or "").strip()
    if not script_str:
        return ""

    chosen_lang = language or "Python"
    lang = str(chosen_lang).strip().lower()
    if lang == "lua":
        return execute_lua_script(context, script_str, inputs_map)
    else:
        return execute_python_script(context, script_str, inputs_map)

system_node(
    "System", "Script Code", node_kind="step", color="#3B82F6",
    inputs=["Loop In", "In1", "In2"],
    outputs=["Loop Out", "Result"],
    properties={
        "language": "Python",
        "script": "result = 'Hello Pyxis ' + str(in1 if in1 else syl.text)",
        "inputs_count": 2
    },
    widgets=[
        {"type": "combo", "name": "Language", "property": "language", "values": ["Python", "Lua"]}
    ]
)
