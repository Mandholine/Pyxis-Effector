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

"""Master ASS tag generation, modulation, and manipulation nodes.

This module provides the core tag manipulation architecture of Pyxis Effector,
enabling multi-tag generation, continuous periodic oscillation, stochastic glitter
and pulses, and algebraic tag inversion and introspection for ASS subtitle workflows.
"""

import re
import math
import random
from domain.utils import parse_color_to_rgb, rgb_to_ass_color

def _clean_num(val, default=0.0, decimals=2, context=None):
    """Safely coerces and rounds an arbitrary input into an integer or float scalar.

    Evaluates expressions dynamically within the execution context if direct
    scalar parsing fails.

    Args:
        val (Any): Input expression or numeric value.
        default (float): Fallback value on failure. Defaults to 0.0.
        decimals (int): Maximum decimal precision to retain. Defaults to 2.
        context (dict, optional): Active DAG execution context.

    Returns:
        int | float: Clean numeric representation.
    """
    if val is None or str(val).strip() == "":
        return default
    try:
        f = float(val)
        if f.is_integer():
            return int(f)
        return round(f, decimals)
    except:
        pass
    try:
        from domain.node_engine import _eval_num_expr
        res = _eval_num_expr(val, context=context, default=default)
        f = float(res)
        if f.is_integer():
            return int(f)
        return round(f, decimals)
    except:
        return default

def _clean_alpha(val, default=0, context=None):
    """Parses and formats an alpha transparency value into canonical ASS format '&HAA&'.

    Supports decimal integers [0, 255], hex strings, and mathematical expressions.

    Args:
        val (Any): Alpha value expression or string.
        default (int): Default fallback opacity byte (0-255). Defaults to 0.
        context (dict, optional): Active DAG execution context.

    Returns:
        str: Canonical ASS alpha override tag value '&HAA&'.
    """
    v_str = str(val).strip()
    if not v_str:
        return f"&H{default:02X}&"
    if v_str.startswith("&H") or v_str.endswith("&"):
        clean = v_str.replace("&H", "").replace("&", "").strip()
        if len(clean) <= 2 and all(c in "0123456789abcdefABCDEF" for c in clean):
            return f"&H{clean.upper():>02}&"
        try:
            num = int(clean, 16)
            return f"&H{max(0, min(255, num)):02X}&"
        except:
            pass
    try:
        num = int(float(v_str))
        num = max(0, min(255, num))
        return f"&H{num:02X}&"
    except:
        pass
    try:
        from domain.node_engine import _eval_num_expr
        res = _eval_num_expr(v_str, context=context, default=default)
        num = int(round(float(res)))
        num = max(0, min(255, num))
        return f"&H{num:02X}&"
    except:
        return "&H00&"

def _clean_color(val, default="&HFFFFFF&", context=None):
    """Parses and normalises an arbitrary colour input into canonical ASS hex '&HBBGGRR&'.

    Accepts hex strings, CSS-style hex, RGB definitions, and context variables when `context` is provided.
    """
    if context is not None:
        from domain.property_schema import resolve_color_value
        return resolve_color_value(val, context, default=default)
    v_str = str(val).strip()
    if not v_str:
        return default
    if v_str.startswith("&H") or v_str.startswith("&h"):
        return v_str.upper()
    r, g, b = parse_color_to_rgb(v_str)
    return rgb_to_ass_color(r, g, b)


def tag_master(context, tag_type="pos", **kwargs):
    """Universal dispatcher for atomic ASS tag generation (MultiTag node).

    Generates formatted ASS override tags for positional (pos, org), transformation
    (fscx, fscy, frz, frx, fry, fax, fay), styling (c, 1c, 2c, 3c, 4c, alpha, 1a,
    2a, 3a, 4a, bord, shad, blur), clip masks, and vector drawings.

    Args:
        context (dict): DAG execution context containing active units and styles.
        tag_type (str): Canonical ASS tag identifier (e.g. 'pos', 'fscx', 'frz', '1c').
        **kwargs: Parameter dictionary supplying widget and socket inputs.

    Returns:
        str: Formatted ASS tag string (e.g. '\\pos(100, 200)').
    """
    raw_tag_input = str(tag_type or "pos").strip().lstrip("\\")
    tag = raw_tag_input.lower()
    
    def clean_n(v, d=0.0, dec=2):
        return _clean_num(v, default=d, decimals=dec, context=context)

    def clean_a(v, d=0):
        return _clean_alpha(v, default=d, context=context)

    def get_val(keys, default="", pos_idx=None):
        if pos_idx is not None:
            for k in [str(pos_idx), pos_idx, f"in_{pos_idx}", f"in{pos_idx}", f"in_{pos_idx+1}", f"in{pos_idx+1}"]:
                if k in kwargs and kwargs[k] is not None and str(kwargs[k]).strip() != "":
                    return kwargs[k]

        if isinstance(keys, str):
            key_list = [keys]
        else:
            key_list = list(keys)
        
        for k_target in key_list:
            if k_target in kwargs and kwargs[k_target] is not None and str(kwargs[k_target]).strip() != "":
                return kwargs[k_target]

        for k_target in key_list:
            target_clean = str(k_target).lower().replace(" ", "").replace("_", "").replace("(", "").replace(")", "").replace("-", "").replace("/", "")
            for k, v in kwargs.items():
                if v is not None and str(v).strip() != "":
                    k_clean = str(k).lower().replace(" ", "").replace("_", "").replace("(", "").replace(")", "").replace("-", "").replace("/", "")
                    if k_clean == target_clean:
                        return v
        return default

    unit = context.get('active_unit') if isinstance(context, dict) else (context.get('syl') if isinstance(context, dict) else None)
    line = context.get('active_line') if isinstance(context, dict) else (context.get('line') if isinstance(context, dict) else None)
    ctx_pos_x = context.get('fx_pos_x', context.get('x', getattr(unit, 'center', getattr(unit, 'x', getattr(line, 'center', getattr(line, 'x', 0.0)))) if (unit or line) else 0.0)) if isinstance(context, dict) else 0.0
    ctx_pos_y = context.get('fx_pos_y', context.get('y', getattr(unit, 'middle', getattr(unit, 'y', getattr(line, 'middle', getattr(line, 'y', 0.0)))) if (unit or line) else 0.0)) if isinstance(context, dict) else 0.0

    if tag == "pos":
        x = get_val(["x", "pos_x", "x_val", "x / valor", "x (px)", "valor", "value", "val", "0"], ctx_pos_x, pos_idx=0)
        y = get_val(["y", "pos_y", "y_val", "y / valor b", "y (px)", "valor b", "val b", "1"], ctx_pos_y, pos_idx=1)
        return f"\\pos({clean_n(x)},{clean_n(y)})"
    elif tag == "move":
        x1 = get_val(["x1", "x_start", "x1_val", "x1 (px)", "x_inicio", "0"], ctx_pos_x, pos_idx=0)
        y1 = get_val(["y1", "y_start", "y1_val", "y1 (px)", "y_inicio", "1"], ctx_pos_y, pos_idx=1)
        x2 = get_val(["x2", "x_end", "x2_val", "x2 (px)", "x_fin", "2"], ctx_pos_x, pos_idx=2)
        y2 = get_val(["y2", "y_end", "y2_val", "y2 (px)", "y_fin", "3"], ctx_pos_y, pos_idx=3)
        t1 = get_val(["t1", "time1", "start_time", "t1 (ms)", "tiempo 1", "4"], "", pos_idx=4)
        t2 = get_val(["t2", "time2", "end_time", "t2 (ms)", "tiempo 2", "5"], "", pos_idx=5)
        if t1 != "" and t2 != "":
            return f"\\move({clean_n(x1)},{clean_n(y1)},{clean_n(x2)},{clean_n(y2)},{int(clean_n(t1))},{int(clean_n(t2))})"
        return f"\\move({clean_n(x1)},{clean_n(y1)},{clean_n(x2)},{clean_n(y2)})"
    elif tag == "org":
        x = get_val(["x", "org_x", "x_val", "x / valor", "x (px)", "valor", "value", "val", "0"], ctx_pos_x, pos_idx=0)
        y = get_val(["y", "org_y", "y_val", "y / valor b", "y (px)", "valor b", "val b", "1"], ctx_pos_y, pos_idx=1)
        return f"\\org({clean_n(x)},{clean_n(y)})"
    
    elif tag == "fad":
        t1 = get_val(["fade_in", "fadein", "fade in (ms)", "in", "t1"], 0, pos_idx=0)
        t2 = get_val(["fade_out", "fadeout", "fade out (ms)", "out", "t2"], 0, pos_idx=1)
        return f"\\fad({int(clean_n(t1))},{int(clean_n(t2))})"
    elif tag == "fade":
        a1 = get_val(["a1", "alpha1"], 255, pos_idx=0)
        a2 = get_val(["a2", "alpha2"], 0, pos_idx=1)
        a3 = get_val(["a3", "alpha3"], 255, pos_idx=2)
        t1 = get_val(["t1", "time1"], 0, pos_idx=3)
        t2 = get_val(["t2", "time2"], 100, pos_idx=4)
        t3 = get_val(["t3", "time3"], 200, pos_idx=5)
        t4 = get_val(["t4", "time4"], 300, pos_idx=6)
        return f"\\fade({int(clean_n(a1))},{int(clean_n(a2))},{int(clean_n(a3))},{int(clean_n(t1))},{int(clean_n(t2))},{int(clean_n(t3))},{int(clean_n(t4))})"

    elif tag in ("clip", "iclip"):
        key_list = ["value", "valor", tag, "val", "shape", "drawing"]
        val = str(get_val(key_list, "", pos_idx=0)).strip()
        from domain.nodes.shape_nodes import resolve_shape_value
        from domain.clipper_engine import ClipperEngine
        val = resolve_shape_value(val, context)
        return ClipperEngine.format_clip_tag(val, is_iclip=(tag == "iclip"), braces=False)

    elif tag in ("c", "1c"):
        c = get_val(["value", "valor", "color", "1c", "c1", "val"], "&HFFFFFF&", pos_idx=0)
        return f"\\1c{_clean_color(c, context=context)}"
    elif tag == "2c":
        c = get_val(["value", "valor", "color", "2c", "c2", "val"], "&HFFFFFF&", pos_idx=0)
        return f"\\2c{_clean_color(c, context=context)}"
    elif tag == "3c":
        c = get_val(["value", "valor", "color", "3c", "c3", "val"], "&H000000&", pos_idx=0)
        return f"\\3c{_clean_color(c, context=context)}"
    elif tag == "4c":
        c = get_val(["value", "valor", "color", "4c", "c4", "val"], "&H000000&", pos_idx=0)
        return f"\\4c{_clean_color(c, context=context)}"

    elif tag == "alpha":
        a = get_val(["value", "valor", "alpha", "val"], 0, pos_idx=0)
        return f"\\alpha{clean_a(a)}"
    elif tag == "1a":
        a = get_val(["value", "valor", "alpha", "1a", "a1", "val"], 0, pos_idx=0)
        return f"\\1a{clean_a(a)}"
    elif tag == "2a":
        a = get_val(["value", "valor", "alpha", "2a", "a2", "val"], 0, pos_idx=0)
        return f"\\2a{clean_a(a)}"
    elif tag == "3a":
        a = get_val(["value", "valor", "alpha", "3a", "a3", "val"], 0, pos_idx=0)
        return f"\\3a{clean_a(a)}"
    elif tag == "4a":
        a = get_val(["value", "valor", "alpha", "4a", "a4", "val"], 0, pos_idx=0)
        return f"\\4a{clean_a(a)}"

    elif tag == "t":
        stags = str(get_val(["tags", "tag", "efecto", "anim"], "", pos_idx=0)).strip()
        t1 = get_val(["t1", "start", "time1"], "", pos_idx=1)
        t2 = get_val(["t2", "end", "time2"], "", pos_idx=2)
        accel = get_val(["accel", "aceleracion"], "", pos_idx=3)
        if t1 != "" and t2 != "":
            st1, st2 = int(clean_n(t1)), int(clean_n(t2))
            if accel != "":
                return f"\\t({st1},{st2},{clean_n(accel)},{stags})"
            return f"\\t({st1},{st2},{stags})"
        elif accel != "":
            return f"\\t({clean_n(accel)},{stags})"
        return f"\\t({stags})"

    elif tag.endswith("~"):
        raw_tag = f"\\{tag}"
        from domain.string_evaluator import expand_custom_dark_tags
        return expand_custom_dark_tags(raw_tag, context)

    elif tag.endswith("r") and tag[:-1] in ("fscxy", "fscx", "fscy", "fs"):
        ratio = get_val(["ratio", "value", "valor", "val", "v"], 1.0, pos_idx=0)
        raw_tag = f"\\{tag}{clean_n(ratio, d=1.0)}"
        from domain.string_evaluator import expand_custom_dark_tags
        return expand_custom_dark_tags(raw_tag, context)

    elif raw_tag_input.endswith("R"):
        min_v = get_val(["min", "min_val", "v1", "start", "0"], "", pos_idx=0)
        max_v = get_val(["max", "max_val", "v2", "end", "1"], "", pos_idx=1)
        step_v = get_val(["step", "paso", "2"], "", pos_idx=2)
        args = [str(x).strip() for x in [min_v, max_v, step_v] if str(x).strip() != ""]
        args_str = ", ".join(args)
        raw_tag = f"\\{raw_tag_input}({args_str})"
        from domain.string_evaluator import expand_custom_dark_tags
        return expand_custom_dark_tags(raw_tag, context)

    elif tag in ("fro", "frzo", "frxo", "fryo", "frxyo", "frxzo", "fryzo", "frxyzo"):
        angle = get_val(["angle", "value", "valor", "val", "v"], 0.0, pos_idx=0)
        raw_tag = f"\\{tag}{clean_n(angle)}"
        from domain.string_evaluator import expand_custom_dark_tags
        return expand_custom_dark_tags(raw_tag, context)

    elif tag in ("fscxy", "faxy", "xybord", "xyshad", "bs", "frxy", "frxz", "fryz", "frxyz"):
        val = get_val(["value", "valor", "val", "v", "scale", "angle", "width", "dist"], "", pos_idx=0)
        raw_tag = f"\\{tag}{clean_n(val)}"
        from domain.string_evaluator import expand_custom_dark_tags
        return expand_custom_dark_tags(raw_tag, context)

    elif re.match(r"^[1-4]{2,}c$", tag):
        c = get_val(["value", "valor", "color", "c", "val"], "&HFFFFFF&", pos_idx=0)
        raw_tag = f"\\{tag}{_clean_color(c, context=context)}"
        from domain.string_evaluator import expand_custom_dark_tags
        return expand_custom_dark_tags(raw_tag, context)

    elif re.match(r"^[1-4]{2,}a$", tag):
        a = get_val(["value", "valor", "alpha", "a", "val"], 0, pos_idx=0)
        raw_tag = f"\\{tag}{clean_a(a)}"
        from domain.string_evaluator import expand_custom_dark_tags
        return expand_custom_dark_tags(raw_tag, context)

    else:
        val = get_val(["value", "valor", "val", "value", "v"], "", pos_idx=0)
        if tag in ("fscx", "fscy", "frz", "frx", "fry", "fax", "fay", "bord", "xbord", "ybord", "shad", "xshad", "yshad", "blur", "be", "fs", "fsp"):
            return f"\\{tag}{clean_n(val)}"
        elif tag in ("an", "b", "i", "u", "s", "k", "kf", "ko", "p", "pbo", "q"):
            return f"\\{tag}{int(clean_n(val))}"
        elif tag in ("fn", "r"):
            from domain.property_schema import resolve_text_ref
            txt_v = get_val(["font", "style", "value", "valor", "val", "v"], "", pos_idx=0)
            return f"\\{tag}{resolve_text_ref(txt_v, context)}"
        else:
            from domain.property_schema import resolve_text_ref
            return f"\\{tag}{resolve_text_ref(val, context)}"


from domain.decorators import pyxis_node

def eval_condition_bool(condition, context=None) -> bool:
    """Safely evaluates a boolean or conditional expression in the Pyxis DAG context.

    Resolves literal booleans, numerical truth values, string truth tokens
    ('true', 'false', 'yes', 'no', '1', '0', 'nil', etc.), or evaluates Python
    expressions dynamically via the string evaluator engine with syntax sanitisation.

    Args:
        condition (Any): Condition value, boolean token, or Python expression string.
        context (Optional[Dict[str, Any]]): Active DAG execution context and variable table.

    Returns:
        bool: Evaluated boolean truth value.
    """
    if isinstance(condition, bool):
        return condition
    if isinstance(condition, (int, float)):
        return (float(condition) != 0.0)
    if isinstance(condition, str):
        v = str(condition).strip()
        v_lower = v.lower()
        if v_lower in ("true", "1", "yes", "t"):
            return True
        elif v_lower in ("false", "0", "no", "nil", "f", ""):
            return False
        else:
            try:
                from domain.string_evaluator import eval_python_expr, _transform_outside_quotes
                v_eval = _transform_outside_quotes(v, lambda seg: seg.replace("^", "**"))
                res = eval_python_expr(v_eval, context, default=None)
                if res is not None:
                    return bool(res)
                return len(v) > 0
            except Exception:
                return len(v) > 0
    return bool(condition)


@pyxis_node("Functions", "Conditioner", ["Condition", "If True", "If False"])
def node_conditioner(context, condition=True, if_true="", if_false="", **kwargs):
    """Evaluates a conditional expression and routes either the true or false branch.

    Acts as a ternary logic branch node in the Pyxis DAG pipeline. Evaluates
    arbitrary expressions (AST/comparison) against the context and emits the
    matching payload. Supports scalar strings, numerical values, lists, or tuples.

    Args:
        context (Optional[Dict[str, Any]]): Active DAG execution context and variable table.
        condition (Any): Boolean flag, expression string, or variable resolving to truth value. Defaults to True.
        if_true (Any): Payload returned when condition evaluates to True. Defaults to "".
        if_false (Any): Payload returned when condition evaluates to False. Defaults to "".
        **kwargs: Fallback keyword aliases (e.g. 'condicion', 'si_verdadero', 'si_falso').

    Returns:
        str: String representation or comma-joined sequence of the selected branch.
    """
    cond = kwargs.get("condition", kwargs.get("condicion", condition))
    t_val = kwargs.get("if_true", kwargs.get("si_verdadero", if_true))
    f_val = kwargs.get("if_false", kwargs.get("si_falso", if_false))
    cond_bool = eval_condition_bool(cond, context)
    chosen = t_val if cond_bool else f_val
    if isinstance(chosen, (list, tuple)):
        return ", ".join(str(x) for x in chosen if x is not None)
    return str(chosen)

node_tag_only = node_conditioner
node_condicionador = node_conditioner


@pyxis_node("Functions", "Color Gradient", ["Progress (0-1)", "Color List", "Total (N)", "Accel"])
def node_color_gradient(context, prog="char.i / char.n", colors_str="#95E648,#3E750C,#ED38CA", total=1, accel=1.0, tag_type="\\1c", output_slot_index=0, **kwargs):
    """Multi-stop colour interpolator and gradient generator with batch list outputs.

    Interpolates smoothly across an arbitrary sequence of colour stops (RGB hex or ASS format)
    using non-linear power-law acceleration/easing. Supports single-step colour sampling,
    complete comma-separated batch lists for N particles/characters, and fully formatted
    ASS override tag sequences (e.g. '\\1c&H95E648&').

    Args:
        context (Optional[Dict[str, Any]]): Active DAG execution context and variable table.
        prog (Any): Normalised progress fraction [0.0, 1.0] or mathematical expression string. Defaults to 'char.i / char.n'.
        colors_str (str): Comma-separated or whitespace-separated list of hex or ASS colour tokens.
        total (Any): Total number of interpolation points (N) for batch outputs. Defaults to 1.
        accel (Any): Exponential acceleration factor (power law) applied to progress fraction. Defaults to 1.0.
        tag_type (str): ASS colour override tag prefix (e.g. '\\1c', '\\2c', '\\3c', '\\4c'). Defaults to '\\1c'.
        output_slot_index (int): Output connector slot:
            - 0: Evaluated ASS colour string at current progress fraction.
            - 1: Batch comma-separated colour sequence across N subdivisions.
            - 2: Batch comma-separated ASS override tag sequence (e.g. '\\1c&H...').
        **kwargs: Additional configuration parameters, including 'colors', 'progress', 'tag', 'return_batch', 'return_tags'.

    Returns:
        str: Interpolated ASS colour hexadecimal string or comma-separated batch sequence.
    """
    from domain.node_engine import _eval_num_expr
    from domain.property_schema import resolve_color_value, split_top_level

    raw_str = str(colors_str if (colors_str is not None and str(colors_str).strip() != "") else kwargs.get("colors", "#95E648,#3E750C,#ED38CA")).strip()
    if not raw_str:
        return "&HFFFFFF&"

    raw_tokens = [t.strip() for t in split_top_level(raw_str.replace(";", ",").replace("\n", ","), ",") if t.strip()]
    if not raw_tokens:
        raw_tokens = [t.strip() for t in raw_str.split() if t.strip()]

    if not raw_tokens:
        return "&HFFFFFF&"
    raw_tokens = [resolve_color_value(tok, context, default="&HFFFFFF&") for tok in raw_tokens]

    tag_clean = str(tag_type if (tag_type is not None and str(tag_type).strip() != "") else kwargs.get("tag", "\\1c")).strip()
    if not tag_clean.startswith("\\"):
        tag_clean = "\\" + tag_clean

    try:
        accel_val = max(0.001, float(_eval_num_expr(accel, context, 1.0)))
    except Exception:
        accel_val = 1.0

    def _apply_easing(t_norm):
        if accel_val != 1.0 and 0.0 < t_norm < 1.0:
            if accel_val > 1.0:
                return t_norm ** accel_val
            elif accel_val > 0.0:
                p = 1.0 / accel_val
                return 1.0 - ((1.0 - t_norm) ** p)
        return t_norm

    def _eval_at_t(t_in):
        t_clamped = max(0.0, min(1.0, _apply_easing(t_in)))
        if len(raw_tokens) == 1:
            return _clean_color(raw_tokens[0], context=context)

        n_segments = len(raw_tokens) - 1
        pos = t_clamped * n_segments
        idx = int(pos)
        if idx >= n_segments:
            idx = n_segments - 1
            local_t = 1.0
        else:
            local_t = pos - idx

        c1_str = raw_tokens[idx]
        c2_str = raw_tokens[idx + 1]

        r1, g1, b1 = parse_color_to_rgb(c1_str)
        r2, g2, b2 = parse_color_to_rgb(c2_str)

        r = int(round(r1 + (r2 - r1) * local_t))
        g = int(round(g1 + (g2 - g1) * local_t))
        b = int(round(b1 + (b2 - b1) * local_t))

        return rgb_to_ass_color(r, g, b)

    try:
        raw_prog = prog if prog is not None else kwargs.get("progress", 0.0)
        pct = float(_eval_num_expr(raw_prog, context, 0.0))
    except (ValueError, TypeError):
        pct = 0.0

    try:
        raw_total = total if total is not None else kwargs.get("n", kwargs.get("count", 1))
        n_val = max(1, int(round(float(_eval_num_expr(raw_total, context, 1)))))
    except Exception:
        n_val = 1

    if output_slot_index == 0:
        return _eval_at_t(pct)

    if output_slot_index == 1:
        if n_val > 1 or kwargs.get("return_batch", False):
            colors_batch = []
            for k in range(1, n_val + 1):
                tk = (k - 1.0) / (n_val - 1.0) if n_val > 1 else 0.0
                colors_batch.append(_eval_at_t(tk))
            return ", ".join(colors_batch)
        return _eval_at_t(pct)

    def _format_color_tag(tag_str, col_val):
        clean = str(tag_str or "\\1c").strip()
        if not clean.startswith("\\"):
            clean = "\\" + clean
        lower = clean.lower()
        if lower == "\\c":
            return f"\\c{col_val}"
        m = re.match(r"^\\([1-4]+)c$", lower)
        if m:
            return "".join(f"\\{d}c{col_val}" for d in m.group(1))
        return f"{clean}{col_val}"

    if output_slot_index == 2 or kwargs.get("return_tags", False):
        if n_val > 1 or kwargs.get("return_batch", False):
            tags_batch = []
            for k in range(1, n_val + 1):
                tk = (k - 1.0) / (n_val - 1.0) if n_val > 1 else 0.0
                tags_batch.append(_format_color_tag(tag_clean, _eval_at_t(tk)))
            return ", ".join(tags_batch)
        return _format_color_tag(tag_clean, _eval_at_t(pct))

    return _eval_at_t(pct)


def parse_colorset_time_ms(raw_value):
    """Parse a global video timestamp into milliseconds.

    Accepts canonical ``H:MM:SS.mmm`` timestamps, Aegisub centisecond
    ``H:MM:SS.cc`` strings, ``MM:SS.mmm``, or raw numeric millisecond values.
    Returns ``0.0`` for empty or unparseable inputs.
    """
    if raw_value is None:
        return 0.0
    if isinstance(raw_value, (int, float)):
        return max(0.0, float(raw_value))
    text = str(raw_value).strip()
    if not text:
        return 0.0
    match = re.match(r"^(?:(\d+):)?(\d{1,2}):(\d{1,2})(?:\.(\d+))?$", text)
    if match:
        hours = int(match.group(1)) if match.group(1) is not None else 0
        minutes = int(match.group(2))
        seconds = int(match.group(3))
        frac = match.group(4) or ""
        if len(frac) == 0:
            ms = 0.0
        elif len(frac) == 1:
            ms = int(frac) * 100.0
        elif len(frac) == 2:
            ms = int(frac) * 10.0
        elif len(frac) == 3:
            ms = float(int(frac))
        else:
            ms = float(int(frac[:3])) + float(f"0.{frac[3:]}")
        return max(0.0, ((hours * 3600) + (minutes * 60) + seconds) * 1000.0 + ms)
    try:
        return max(0.0, float(text))
    except (ValueError, TypeError):
        return 0.0


def _format_colorset_tag(tag_type, ass_color):
    """Format an ASS colour tag, expanding multi-channel Dark Tags."""
    clean = str(tag_type or "\\1c").strip()
    if not clean.startswith("\\"):
        clean = "\\" + clean
    lower = clean.lower()
    if lower == "\\c":
        return f"\\c{ass_color}"
    m = re.match(r"^\\([1-4]+)c$", lower)
    if m:
        return "".join(f"\\{d}c{ass_color}" for d in m.group(1))
    return f"{clean}{ass_color}"


@pyxis_node("Functions", "Colorset", ["Color 1"])
def node_colorset(
    context=None,
    stops=None,
    tag_type="\\1c",
    input_colors=None,
    output_slot_index=0,
    **kwargs,
):
    """Global video-time colour scheduler with automatic ASS transform injection.

    Evaluates a chronologically ordered list of global video-time colour stops
    against the active object's lifetime ``[fx_start_time, fx_end_time]``:
    - Does not inject a base colour tag before ``\\t(...)`` transforms; the
      downstream ``Output`` node decides the colour active before any transition.
    - When one or more transitions fall inside ``[fx_start_time, fx_end_time]``,
      emits only the sequential ``\\t(t1,t2,...)`` transforms. Smooth
      transitions interpolate linearly across ``[time, time + smooth]`` with
      exact boundary clamping; zero-smoothing hard cuts emit ``\\t(t,t+1,...)``.
    - When no transition crosses the object's lifetime: emits the static ASS
      colour tag if the full lifetime lies under an active stop, or ``""`` if
      the object ends before the first stop.
    """
    ctx = context if isinstance(context, dict) else {}
    raw_stops = stops if isinstance(stops, list) and len(stops) > 0 else [
        {"color": "#FFFFFF", "time": "0:00:00.000", "smooth": "0"}
    ]
    overrides = input_colors if isinstance(input_colors, list) else []

    resolved = []
    for idx, item in enumerate(raw_stops):
        if not isinstance(item, dict):
            continue
        wire_val = overrides[idx] if idx < len(overrides) else ""
        wire_str = str(wire_val).strip() if wire_val is not None else ""
        raw_color = wire_str if wire_str else str(item.get("color", "#FFFFFF")).strip()
        if not raw_color:
            raw_color = "#FFFFFF"
        from domain.property_schema import resolve_color_value
        rgb = parse_color_to_rgb(resolve_color_value(raw_color, ctx, default="#FFFFFF"))
        t_ms = parse_colorset_time_ms(item.get("time", "0:00:00.000"))
        try:
            smooth_ms = max(0.0, float(str(item.get("smooth", "0")).strip() or "0"))
        except (ValueError, TypeError):
            smooth_ms = 0.0
        resolved.append((t_ms, idx, rgb, smooth_ms))

    if not resolved:
        return ""

    # Stable chronological sort preserving row order on equal timestamps.
    resolved.sort(key=lambda entry: (entry[0], entry[1]))

    def _lerp_rgb(c1, c2, u):
        u_c = max(0.0, min(1.0, float(u)))
        return (
            int(round(c1[0] + (c2[0] - c1[0]) * u_c)),
            int(round(c1[1] + (c2[1] - c1[1]) * u_c)),
            int(round(c1[2] + (c2[2] - c1[2]) * u_c)),
        )

    def _sample_color_at(t_global):
        if t_global < resolved[0][0]:
            return None
        cur_rgb = None
        for i in range(len(resolved)):
            t_i, _, target_rgb, s_i = resolved[i]
            if t_global < t_i:
                break
            if s_i > 0.0 and t_global < (t_i + s_i):
                if cur_rgb is None:
                    return target_rgb
                return _lerp_rgb(cur_rgb, target_rgb, (t_global - t_i) / s_i)
            cur_rgb = target_rgb
        return cur_rgb

    fx_st_raw = ctx.get("fx_start_time")
    if fx_st_raw is None:
        fx_st_raw = ctx.get("line_start_time", 0.0)
    fx_et_raw = ctx.get("fx_end_time")
    if fx_et_raw is None:
        fx_et_raw = ctx.get("line_end_time", fx_st_raw)

    try:
        fx_st = float(fx_st_raw)
    except (ValueError, TypeError):
        fx_st = 0.0
    try:
        fx_et = float(fx_et_raw)
    except (ValueError, TypeError):
        fx_et = fx_st
    fx_dur = max(0.0, fx_et - fx_st)

    base_rgb = _sample_color_at(fx_st)

    if output_slot_index == 0:
        return rgb_to_ass_color(*base_rgb) if base_rgb is not None else ""

    transforms = []
    if fx_dur > 0.0:
        for i in range(len(resolved)):
            t_i, _, target_rgb, s_i = resolved[i]
            is_hard_cut = (s_i <= 0.0)
            w_start = t_i
            w_end = (t_i + 1.0) if is_hard_cut else (t_i + s_i)

            # Skip transitions entirely outside the object's active lifetime.
            if is_hard_cut and w_start <= fx_st:
                continue
            if w_end <= fx_st or w_start >= fx_et:
                continue

            rel_t1 = max(0, int(round(w_start - fx_st)))
            if is_hard_cut:
                rel_t2 = rel_t1 + 1
                end_rgb = target_rgb
            else:
                rel_t2 = min(int(round(fx_dur)), int(round(w_end - fx_st)))
                if rel_t2 < rel_t1:
                    rel_t2 = rel_t1
                if fx_et >= w_end:
                    end_rgb = target_rgb
                else:
                    sampled_end = _sample_color_at(fx_et)
                    end_rgb = sampled_end if sampled_end is not None else target_rgb

            target_ass = rgb_to_ass_color(*end_rgb)
            target_tag = _format_colorset_tag(tag_type, target_ass)
            transforms.append(f"\\t({rel_t1},{rel_t2},{target_tag})")

    if transforms:
        return "".join(transforms)

    # Full lifetime falls inside a single colour: emit static tag only if a stop is active.
    if base_rgb is None:
        return ""
    return _format_colorset_tag(tag_type, rgb_to_ass_color(*base_rgb))

import random

def _split_top_level_time_items(raw_val):
    """Split a time parameter into top-level items respecting nested delimiters.

    Accepts Python lists/tuples directly or strings separated by commas/semicolons
    outside parentheses and brackets (e.g. "0, 1000", "[0, 1000]", "max(0, 50), 800").
    """
    if raw_val is None:
        return []
    if isinstance(raw_val, (list, tuple)):
        return [x for x in raw_val if x is not None and str(x).strip() != ""]

    s = str(raw_val).strip()
    if not s:
        return []

    # Unwrap matching outer list/tuple brackets once
    if (s.startswith("[") and s.endswith("]")) or (s.startswith("(") and s.endswith(")")):
        depth = 0
        wraps_whole = True
        for idx, ch in enumerate(s):
            if ch in "([":
                depth += 1
            elif ch in ")]":
                depth -= 1
                if depth == 0 and idx < len(s) - 1:
                    wraps_whole = False
                    break
        if wraps_whole and depth == 0:
            s = s[1:-1].strip()
            if not s:
                return []

    parts = []
    buf = []
    depth = 0
    for ch in s:
        if ch in "([":
            depth += 1
            buf.append(ch)
        elif ch in ")]":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch in ",;" and depth == 0:
            token = "".join(buf).strip()
            if token:
                parts.append(token)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _parse_oscillator_intervals(start_time, end_time, default_end, eval_num_fn, ctx):
    """Parse scalar or list start/end time inputs into explicit (start, end) pairs.

    Broadcasts the last value when list lengths differ so users can pass e.g.
    start_time="0, 1000", end_time="500, 1500" or start_time="0, 1000", end_time="fx.dur".
    Explicit end times beyond the line duration are honored without clamping.
    """
    st_items = _split_top_level_time_items(start_time)
    et_items = _split_top_level_time_items(end_time)

    st_vals = [float(eval_num_fn(item, ctx, 0.0)) for item in st_items] if st_items else [0.0]
    et_vals = [float(eval_num_fn(item, ctx, default_end)) for item in et_items] if et_items else [float(default_end)]

    count = max(len(st_vals), len(et_vals))
    intervals = []
    for idx in range(count):
        s_val = st_vals[idx] if idx < len(st_vals) else st_vals[-1]
        e_val = et_vals[idx] if idx < len(et_vals) else et_vals[-1]
        intervals.append((s_val, e_val))
    return intervals


def _compute_wave_resume_state(mid_end, st, n_tags, p_step, p_dilat_step, p_offset_seq, rhythm_steps):
    """Return (resume_t_rel, resume_i) locked to the oscillator's original wave grid.

    Walks cycles starting at t=0 without drifting:
    - If mid_end falls inside an active step of cycle k, resumes immediately at
      (mid_end - st) with that step's index i so phase stays locked to neighbours.
    - If mid_end falls inside the offset_seq_ms rest gap after cycle k, snaps to
      the exact start of cycle k+1 so the wave never shifts out of sync.
    """
    target_rel = max(0.0, float(mid_end) - float(st))
    t = 0.0
    i = 0
    max_iters = 100000
    while i < max_iters:
        if rhythm_steps:
            curr_step = rhythm_steps[i % len(rhythm_steps)]
        else:
            curr_step = max(5.0, p_step + p_dilat_step * i)

        step_end = t + curr_step
        if target_rel < step_end:
            if target_rel <= t:
                return (t, i)
            return (target_rel, i)

        t = step_end
        if (i + 1) % n_tags == 0 and p_offset_seq > 0:
            gap_end = t + p_offset_seq
            if target_rel < gap_end:
                return (gap_end, i + 1)
            t = gap_end
        i += 1
    return (target_rel, i)


def _extract_t_bounds(raw_tags, eval_num_fn, ctx):
    """Extract (first_t1, last_t2) from top-level ASS \\t(t1, t2, ...) blocks.

    Walks balanced parentheses so nested expressions inside \\t arguments are
    preserved cleanly. Returns None when no valid \\t(t1, t2, ...) block exists.
    """
    if not raw_tags:
        return None
    s = str(raw_tags)
    n = len(s)
    idx = 0
    first_t1 = None
    last_t2 = None
    while idx < n - 2:
        if s[idx] == "\\" and s[idx + 1] == "t" and s[idx + 2] == "(":
            depth = 1
            j = idx + 3
            while j < n and depth > 0:
                ch = s[j]
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                j += 1
            if depth == 0:
                inner = s[idx + 3:j - 1]
                args = _split_top_level_time_items(inner)
                if len(args) >= 3:
                    try:
                        t1_val = float(eval_num_fn(args[0], ctx, 0.0))
                        t2_val = float(eval_num_fn(args[1], ctx, t1_val))
                    except Exception:
                        t1_val = None
                        t2_val = None
                    if t1_val is not None and t2_val is not None:
                        if first_t1 is None:
                            first_t1 = t1_val
                        last_t2 = t2_val
                idx = j
                continue
        idx += 1
    if first_t1 is None or last_t2 is None:
        return None
    return (first_t1, max(first_t1, last_t2))


@pyxis_node("Functions", "Tag Oscillator", [
    "Start Time", "End Time", "Tags", "Custom Trans In Mid",
    "Step (ms)", "Trans (ms)", "Duty Cycle", "Accel",
    "Dilate Step", "Dilate Trans", "Seq Offset", "Rhythm Pattern"
])
def tag_oscillator_node(
    context=None,
    start_time=None,
    end_time=None,
    step_ms=200.0,
    trans_ms=None,
    duty_cycle=None,
    tags=r"\frz30\fry20,\frz-20\fry-20",
    accel=1.0,
    dilat_step_ms=0.0,
    dilat_trans_ms=0.0,
    offset_seq_ms=0.0,
    custom_trans_in_mid="",
    rhythm_pattern="",
    oscillation_mode=None,
    order_mode=None,
    output_slot_index=0,
    **kwargs
):
    """Continuous periodic ASS tag oscillation generator (Standard Polars).

    Generates recurring modulated transition blocks \\t(t1, t2, [accel], tags)
    cycling between discrete polar states or multi-state sequences across one or
    multiple start/end time intervals. Supports rest periods between full tag
    cycles (offset_seq_ms), free intermediate \\t(...) injection via
    custom_trans_in_mid (without auto-wrapping: stops the wave at the first
    \\t start time and resumes from the last \\t end time), step/transition
    dilation, duty cycle adjustments, and discrete rhythm patterns without
    forcing default tags or clamping explicit end times to the line duration.

    Args:
        context (dict, optional): Active DAG execution context.
        start_time (float | str | list, optional): Start timestamp(s) in ms. Defaults to 0.0.
        end_time (float | str | list, optional): End timestamp(s) in ms. Defaults to effect duration.
        step_ms (float | str, optional): Steady-state duration per oscillation step. Defaults to 200.0.
        trans_ms (float | str, optional): Interpolation transition time in ms. Empty or 0 auto-matches step_ms (0.5x in pulse mode).
        duty_cycle (float | str, optional): Relative proportion of step duration in [0.0, 1.0].
        tags (str | list, optional): Comma-separated or list of target state ASS tags.
        accel (float | str, optional): Exponential acceleration factor for \\t blocks. Defaults to 1.0.
        dilat_step_ms (float | str, optional): Progressive dilation delta applied to step intervals.
        dilat_trans_ms (float | str, optional): Progressive dilation delta applied to transition intervals.
        offset_seq_ms (float | str, optional): Rest period in ms inserted after each full cycle of tags.
        custom_trans_in_mid (str | list, optional): Free ASS \\t(...) block(s) inserted verbatim inside the wave; ignored if no \\t(t1, t2, ...) block is present.
        rhythm_pattern (str, optional): Custom rhythm pattern descriptor string.
        oscillation_mode (str, optional): Oscillation cycle profile (e.g. 'wave', 'steps', 'pulses', 'rhythmic', 'custom').
        order_mode (str, optional): Order direction for sequencing ('sequential', 'pingpong', 'random', 'shuffle').
        output_slot_index (int, optional): Output port index (0: tags, 1: current val, 2: keyframes, 3: values).
        **kwargs: Additional parameters and legacy socket inputs.

    Returns:
        str | list: Sequence of ASS \\t(...) blocks or structured slot output.
    """
    from domain.node_engine import _eval_num_expr
    from domain.string_evaluator import eval_string_template

    ctx = context if isinstance(context, dict) else {}
    unit = ctx.get("active_unit")
    line = ctx.get("line")

    if "effect_dur" in ctx and float(ctx.get("effect_dur", 0)) > 0:
        default_end = float(ctx["effect_dur"])
    elif unit is not None and hasattr(unit, "duration") and float(getattr(unit, "duration", 0)) > 0:
        default_end = float(unit.duration)
    elif unit is not None and hasattr(unit, "end_time") and hasattr(unit, "start_time"):
        default_end = float(unit.end_time - unit.start_time)
    elif "fx_dur" in ctx and float(ctx.get("fx_dur", 0)) > 0:
        default_end = float(ctx["fx_dur"])
    elif line is not None and hasattr(line, "duration") and float(getattr(line, "duration", 0)) > 0:
        default_end = float(line.duration)
    else:
        default_end = float(ctx.get("end_time", getattr(unit, "end_time", 1000.0)))

    intervals = _parse_oscillator_intervals(start_time, end_time, default_end, _eval_num_expr, ctx)

    p_step = float(_eval_num_expr(step_ms, ctx, 200.0))
    if trans_ms is None or str(trans_ms).strip() == "":
        p_trans = 0.0
    else:
        p_trans = float(_eval_num_expr(trans_ms, ctx, 0.0))
    p_accel = float(_eval_num_expr(accel, ctx, 1.0))
    p_dilat_step = float(_eval_num_expr(dilat_step_ms, ctx, 0.0))
    p_dilat_trans = float(_eval_num_expr(dilat_trans_ms, ctx, 0.0))
    p_offset_seq = float(_eval_num_expr(offset_seq_ms, ctx, 0.0))

    if isinstance(custom_trans_in_mid, (list, tuple)):
        mid_raw_source = "".join(str(x) for x in custom_trans_in_mid if x is not None).strip()
    else:
        mid_raw_source = str(custom_trans_in_mid or "").strip()
    mid_eval = ""
    mid_bounds = None
    if mid_raw_source:
        try:
            mid_eval = str(eval_string_template(mid_raw_source, ctx) or "").strip()
        except Exception:
            mid_eval = mid_raw_source
        mid_bounds = _extract_t_bounds(mid_eval, _eval_num_expr, ctx)
        if mid_bounds is None:
            mid_eval = ""

    if isinstance(tags, (list, tuple)):
        tag_list = [str(x).strip() for x in tags if str(x).strip()]
    else:
        raw_s = str(tags or r"\frz30\fry20,\frz-20\fry-20").strip()
        tag_list = [x.strip() for x in raw_s.replace(";", ",").replace("\n", ",").split(",") if x.strip()]

    if not tag_list:
        tag_list = [r"\fscx100\fscy100"]

    rhythm_steps = []
    if rhythm_pattern:
        if isinstance(rhythm_pattern, (list, tuple)):
            rhythm_steps = [float(x) for x in rhythm_pattern if float(x) > 0]
        else:
            raw_r = str(rhythm_pattern).replace(";", ",").split(",")
            for p in raw_r:
                try:
                    v = float(p.strip())
                    if v > 0:
                        rhythm_steps.append(v)
                except Exception:
                    pass

    mode_osc = str(oscillation_mode if (oscillation_mode is not None and str(oscillation_mode).strip() != "") else kwargs.get("modo_oscilacion", kwargs.get("mode", "wave"))).strip().lower()
    mode_ord = str(order_mode if (order_mode is not None and str(order_mode).strip() != "") else kwargs.get("modo_orden", kwargs.get("order_mode", kwargs.get("order", "sequential")))).strip().lower()
    is_strobe = ("strobe" in mode_osc or "destello" in mode_osc or "step" in mode_osc or "flashes" in mode_osc)

    keyframes = []
    raw_flags = []
    n_tags = len(tag_list)
    for st, et in intervals:
        dur = max(1.0, et - st)
        t_curr = 0.0
        i = 0
        prev_idx = -1
        mid_inserted = False

        while t_curr < dur:
            if mid_bounds is not None and not mid_inserted:
                mid_start, mid_end = mid_bounds
                if st + t_curr >= mid_start:
                    keyframes.append((int(round(mid_start)), int(round(mid_end)), mid_eval, 1.0))
                    raw_flags.append(True)
                    mid_inserted = True
                    resume_t, resume_i = _compute_wave_resume_state(
                        mid_end, st, n_tags, p_step, p_dilat_step, p_offset_seq, rhythm_steps
                    )
                    t_curr = resume_t
                    i = resume_i
                    prev_idx = -1
                    continue

            if rhythm_steps:
                curr_step = rhythm_steps[i % len(rhythm_steps)]
            else:
                curr_step = max(5.0, p_step + p_dilat_step * i)

            if is_strobe:
                curr_trans = 0.0
            elif duty_cycle is not None and str(duty_cycle).strip() != "":
                dc_val = float(_eval_num_expr(duty_cycle, ctx, 0.5))
                curr_trans = curr_step * max(0.01, min(1.0, dc_val))
            else:
                curr_trans = p_trans + p_dilat_trans * i
                if curr_trans <= 0 and ("onda" in mode_osc or "wave" in mode_osc):
                    curr_trans = curr_step
                elif curr_trans <= 0 and ("pulso" in mode_osc or "pulse" in mode_osc):
                    curr_trans = curr_step * 0.5
                elif curr_trans <= 0 and not is_strobe:
                    curr_trans = curr_step

            curr_trans = min(curr_step, max(0.0, curr_trans))

            if "pong" in mode_ord or "ping" in mode_ord:
                cycle = (2 * n_tags - 2) if n_tags > 1 else 1
                mod = i % cycle
                tag_idx = mod if mod < n_tags else (2 * n_tags - 2 - mod)
            elif "rand" in mode_ord or "aleatorio" in mode_ord:
                rnd = random.Random(42 + i)
                tag_idx = rnd.randint(0, n_tags - 1)
            elif "shuff" in mode_ord:
                rnd = random.Random(42 + i)
                candidates = [k for k in range(n_tags) if k != prev_idx] or [0]
                tag_idx = rnd.choice(candidates)
            else:
                tag_idx = i % n_tags

            prev_idx = tag_idx
            tag_str = tag_list[tag_idx]

            t1 = int(round(st + t_curr))
            if is_strobe or curr_trans <= 0:
                t2 = t1
            else:
                t2 = int(round(st + t_curr + curr_trans))
                if t2 > st + dur:
                    t2 = int(round(st + dur))
                elif (t_curr + curr_step >= dur) and (p_trans <= 0 or curr_trans >= curr_step * 0.99):
                    t2 = int(round(st + dur))

            if mid_bounds is not None and not mid_inserted:
                mid_start, mid_end = mid_bounds
                if t1 < mid_start < t2:
                    t2 = int(round(mid_start))
                    keyframes.append((t1, t2, tag_str, p_accel))
                    raw_flags.append(False)
                    keyframes.append((int(round(mid_start)), int(round(mid_end)), mid_eval, 1.0))
                    raw_flags.append(True)
                    mid_inserted = True
                    resume_t, resume_i = _compute_wave_resume_state(
                        mid_end, st, n_tags, p_step, p_dilat_step, p_offset_seq, rhythm_steps
                    )
                    t_curr = resume_t
                    i = resume_i
                    prev_idx = -1
                    continue

            keyframes.append((t1, t2, tag_str, p_accel))
            raw_flags.append(False)

            t_next = t_curr + curr_step
            if (i + 1) % n_tags == 0 and p_offset_seq > 0:
                t_next += p_offset_seq

            if mid_bounds is not None and not mid_inserted:
                mid_start, mid_end = mid_bounds
                if st + t_next >= mid_start:
                    keyframes.append((int(round(mid_start)), int(round(mid_end)), mid_eval, 1.0))
                    raw_flags.append(True)
                    mid_inserted = True
                    resume_t, resume_i = _compute_wave_resume_state(
                        mid_end, st, n_tags, p_step, p_dilat_step, p_offset_seq, rhythm_steps
                    )
                    t_curr = resume_t
                    i = resume_i
                    prev_idx = -1
                    continue

            if t_next <= t_curr:
                t_next = t_curr + 1.0

            t_curr = t_next
            i += 1

    if output_slot_index == 2:
        return keyframes

    if output_slot_index == 3:
        return [k[2] for k in keyframes]

    if output_slot_index == 1:
        first_st = intervals[0][0] if intervals else 0.0
        current_time = float(ctx.get("frame_time", ctx.get("fx_start_time", first_st)))
        active_tag = keyframes[0][2] if keyframes else ""
        for t1, t2, tag_str, acc in keyframes:
            if current_time >= t1:
                active_tag = tag_str
            if current_time <= t2:
                break
        return active_tag

    parts = []
    for (t1, t2, tag_str, acc), is_raw in zip(keyframes, raw_flags):
        if is_raw:
            parts.append(tag_str)
        elif t2 <= t1 or is_strobe:
            parts.append(f"\\t({t1},{t1+1},{tag_str})")
        else:
            if abs(acc - 1.0) > 0.001:
                parts.append(f"\\t({t1},{t2},{acc:.2f},{tag_str})")
            else:
                parts.append(f"\\t({t1},{t2},{tag_str})")

    return "".join(parts)


@pyxis_node("Functions", "Glitter", [
    "Start Time", "End Time", "Density", "In 1"
])
def glitter_node(
    context=None,
    start_time=None,
    end_time=None,
    density=1.0,
    random_profile=None,
    seed=0,
    tags=None,
    mins=None,
    maxs=None,
    output_slot_index=0,
    **kwargs
):
    """Dynamic stochastic generator for flashes (Glitter), sparks, waves, and tag pulses.

    Synthesises pseudo-random or rhythmic bursts of ASS tag modulations (e.g. \\fscx,
    \\fscy, \\alpha, \\blur, \\c) across an active time interval based on a density threshold,
    stochastic distribution profiles, and customizable value bounds.

    Args:
        context (dict, optional): Active DAG execution context.
        start_time (float | str, optional): Burst initiation timestamp in milliseconds. Defaults to 0.0.
        end_time (float | str, optional): Burst completion timestamp in milliseconds. Defaults to effect duration.
        density (float | str, optional): Frequency density threshold regulating pulse occurrence. Defaults to 1.0.
        random_profile (str, optional): Probability profile ('uniform', 'gaussian', 'burst', 'wave').
        seed (int, optional): Deterministic pseudo-random generator seed. Defaults to 0.
        tags (list | str, optional): Collection of ASS tags targeted for stochastic variation.
        mins (list | str, optional): Lower parameter bounds corresponding to each target tag.
        maxs (list | str, optional): Upper parameter bounds corresponding to each target tag.
        output_slot_index (int, optional): Port index (0: generated ASS \\t blocks string).
        **kwargs: Dynamic tag and bound socket parameters (tag_0, min_0, max_0, etc.).

    Returns:
        str: Formatted ASS override tags containing scheduled \\t(...) spark pulses.
    """
    from domain.node_engine import _eval_num_expr
    from domain.utils import parse_color_to_rgb, rgb_to_ass_color

    ctx = context if isinstance(context, dict) else {}
    unit = ctx.get("active_unit")
    line = ctx.get("line")

    if start_time is None or str(start_time).strip() == "":
        st = 0.0
    else:
        try:
            st = float(_eval_num_expr(start_time, ctx, 0.0))
        except Exception:
            st = 0.0

    if end_time is None or str(end_time).strip() == "":
        end_time = "fx.dur"

    try:
        et = float(_eval_num_expr(end_time, ctx, 1000.0))
        if et <= 0.0 and str(end_time).strip().lower() in ("fx.dur", "fx_dur", "dur"):
            et = 1000.0
    except Exception:
        et = 1000.0

    dur = max(1.0, et - st)

    if tags is None:
        tags = [kwargs.get("tag_0", kwargs.get("tag", r"\fscx"))]
    elif not isinstance(tags, list):
        tags = [tags]

    if mins is None:
        mins = [kwargs.get("min_0", kwargs.get("min", "150"))]
    elif not isinstance(mins, list):
        mins = [mins]

    if maxs is None:
        maxs = [kwargs.get("max_0", kwargs.get("max", "250"))]
    elif not isinstance(maxs, list):
        maxs = [maxs]

    idx = 0
    clean_tags = []
    clean_mins = []
    clean_maxs = []
    while f"tag_{idx}" in kwargs or idx < len(tags):
        t_val = kwargs.get(f"tag_{idx}", tags[idx] if idx < len(tags) else r"\fscx")
        m_val = kwargs.get(f"min_{idx}", mins[idx] if idx < len(mins) else "150")
        x_val = kwargs.get(f"max_{idx}", maxs[idx] if idx < len(maxs) else "250")
        clean_tags.append(str(t_val if t_val is not None else "").strip())
        clean_mins.append(str(m_val if m_val is not None else "").strip())
        clean_maxs.append(str(x_val if x_val is not None else "").strip())
        idx += 1

    if not clean_tags:
        clean_tags = [r"\fscx"]
        clean_mins = ["150"]
        clean_maxs = ["250"]

    expanded_tags = []
    expanded_mins = []
    expanded_maxs = []
    for t_raw, m_raw, x_raw in zip(clean_tags, clean_mins, clean_maxs):
        sub_tags = re.findall(r"\\[a-zA-Z0-9]+", t_raw)
        if len(sub_tags) > 1:
            m_parts = [p.strip() for p in m_raw.replace(";", ",").split(",") if p.strip()]
            x_parts = [p.strip() for p in x_raw.replace(";", ",").split(",") if p.strip()]
            for s_i, stg in enumerate(sub_tags):
                expanded_tags.append(stg)
                expanded_mins.append(m_parts[s_i] if s_i < len(m_parts) else (m_parts[0] if m_parts else "150"))
                expanded_maxs.append(x_parts[s_i] if s_i < len(x_parts) else (x_parts[0] if x_parts else "250"))
        else:
            expanded_tags.append(t_raw)
            expanded_mins.append(m_raw)
            expanded_maxs.append(x_raw)

    clean_tags = expanded_tags
    clean_mins = expanded_mins
    clean_maxs = expanded_maxs

    profile_mode = str(random_profile if (random_profile is not None and str(random_profile).strip() != "") else kwargs.get("modo_oscilacion", kwargs.get("mode", kwargs.get("profile", "flashes")))).strip().lower()
    is_destello = ("destello" in profile_mode or "strobe" in profile_mode or "flash" in profile_mode or "glitter" in profile_mode)
    is_pulso = ("pulso" in profile_mode or "pulse" in profile_mode or "beat" in profile_mode)
    is_oleaje = ("oleaje" in profile_mode or "onda" in profile_mode or "wave" in profile_mode or "smooth" in profile_mode)

    try:
        dens_val = max(0.05, float(_eval_num_expr(density, ctx, 1.0)))
    except Exception:
        dens_val = 1.0

    unit_i = getattr(unit, "i", ctx.get("fx_i", ctx.get("j", ctx.get("i", 0)))) if unit else ctx.get("fx_i", ctx.get("j", ctx.get("i", 0)))
    try:
        seed_val = int(float(_eval_num_expr(seed, ctx, 0.0)))
    except Exception:
        seed_val = 0
    rng = random.Random(seed_val * 1000 + int(unit_i or 0) + 1337)

    DARK_TAGS_EXPANSION = {
        r"\fscxy": (r"\fscx", r"\fscy"),
        r"\faxy": (r"\fax", r"\fay"),
        r"\frxyz": (r"\frx", r"\fry", r"\frz"),
        r"\frxy": (r"\frx", r"\fry"),
        r"\frxz": (r"\frx", r"\frz"),
        r"\fryz": (r"\fry", r"\frz"),
        r"\xybord": (r"\xbord", r"\ybord"),
        r"\xyshad": (r"\xshad", r"\yshad"),
        r"\bs": (r"\bord", r"\shad"),
        r"\134c": (r"\1c", r"\3c", r"\4c"),
        r"\13c": (r"\1c", r"\3c"),
        r"\14c": (r"\1c", r"\4c"),
        r"\12c": (r"\1c", r"\2c"),
        r"\23c": (r"\2c", r"\3c"),
        r"\24c": (r"\2c", r"\4c"),
        r"\34c": (r"\3c", r"\4c"),
        r"\123c": (r"\1c", r"\2c", r"\3c"),
        r"\124c": (r"\1c", r"\2c", r"\4c"),
        r"\234c": (r"\2c", r"\3c", r"\4c"),
        r"\1234c": (r"\1c", r"\2c", r"\3c", r"\4c"),
        r"\134a": (r"\1a", r"\3a", r"\4a"),
        r"\13a": (r"\1a", r"\3a"),
        r"\14a": (r"\1a", r"\4a"),
        r"\12a": (r"\1a", r"\2a"),
        r"\23a": (r"\2a", r"\3a"),
        r"\24a": (r"\2a", r"\4a"),
        r"\34a": (r"\3a", r"\4a"),
        r"\123a": (r"\1a", r"\2a", r"\3a"),
        r"\124a": (r"\1a", r"\2a", r"\4a"),
        r"\234a": (r"\2a", r"\3a", r"\4a"),
        r"\1234a": (r"\1a", r"\2a", r"\3a", r"\4a"),
    }

    def _format_tag_with_val(t_name, val):
        clean_t = str(t_name or "").strip()
        if not clean_t.startswith("\\"):
            clean_t = "\\" + clean_t
        lower_t = clean_t.lower()
        if lower_t in DARK_TAGS_EXPANSION:
            target_tags = DARK_TAGS_EXPANSION[lower_t]
            return "".join(f"{stg}{val}" for stg in target_tags)
        return f"{clean_t}{val}"

    def _get_random_value(min_str, max_str, rnd_factor, tag_hint=""):
        min_s = str(min_str).strip()
        max_s = str(max_str).strip()
        is_color = (min_s.startswith("&H") or min_s.startswith("&h") or min_s.startswith("#") or
                    max_s.startswith("&H") or max_s.startswith("&h") or max_s.startswith("#") or
                    tag_hint.lower().endswith("c"))
        if is_color:
            r1, g1, b1 = parse_color_to_rgb(min_s)
            r2, g2, b2 = parse_color_to_rgb(max_s)
            r_int = int(round(r1 + (r2 - r1) * rnd_factor))
            g_int = int(round(g1 + (g2 - g1) * rnd_factor))
            b_int = int(round(b1 + (b2 - b1) * rnd_factor))
            return rgb_to_ass_color(r_int, g_int, b_int)
        else:
            try:
                v1 = float(_eval_num_expr(min_s, ctx, 0.0))
                v2 = float(_eval_num_expr(max_s, ctx, 100.0))
                val = v1 + (v2 - v1) * rnd_factor
                if "." not in min_s and "." not in max_s:
                    return str(int(round(val)))
                if abs(val - round(val)) < 1e-4:
                    return str(int(round(val)))
                return f"{val:.2f}"
            except Exception:
                return min_s

    row_results = [[] for _ in range(len(clean_tags))]
    combined_results = []
    t_curr = 0.0

    while t_curr < dur:
        if is_destello:
            pause_len = rng.uniform(20.0, max(40.0, dur * 0.35)) / dens_val
            rise_len = rng.uniform(1.0, 3.0)
            hold_len = rng.uniform(5.0, 15.0)
            decay_len = rng.uniform(40.0, 100.0)

            t1 = int(round(st + t_curr + pause_len))
            t2 = int(round(t1 + rise_len))
            t3 = int(round(t2 + hold_len))
            t4 = int(round(t3 + decay_len))

            if t1 >= st + dur:
                break
            t2 = min(t2, int(round(st + dur)))
            t3 = min(t3, int(round(st + dur)))
            t4 = min(t4, int(round(st + dur)))

            step_peak_tags = []
            step_base_tags = []

            for r_idx in range(len(clean_tags)):
                t_name = clean_tags[r_idx]
                if not t_name:
                    continue
                if not t_name.startswith("\\"):
                    t_name = "\\" + t_name

                mn = clean_mins[r_idx]
                mx = clean_maxs[r_idx]

                rnd_f1 = rng.uniform(0.65, 1.0)
                rnd_f2 = rng.uniform(0.0, 0.25)
                val_peak = _get_random_value(mn, mx, rnd_f1, t_name)
                val_base = _get_random_value(mn, mx, rnd_f2, t_name)

                peak_str = _format_tag_with_val(t_name, val_peak)
                base_str = _format_tag_with_val(t_name, val_base)
                step_peak_tags.append(peak_str)
                step_base_tags.append(base_str)

                if t4 > t3:
                    row_results[r_idx].append(f"\\t({t1},{t2},{peak_str})\\t({t3},{t4},{base_str})")
                else:
                    row_results[r_idx].append(f"\\t({t1},{t2},{peak_str})")

            if step_peak_tags:
                all_peak = "".join(step_peak_tags)
                all_base = "".join(step_base_tags)
                if t4 > t3:
                    combined_results.append(f"\\t({t1},{t2},{all_peak})\\t({t3},{t4},{all_base})")
                else:
                    combined_results.append(f"\\t({t1},{t2},{all_peak})")

            t_curr = max(t_curr + 10.0, (t4 - st))

        elif is_pulso:
            pause_len = rng.uniform(30.0, 100.0) / dens_val
            rise_len = rng.uniform(150.0, 250.0)
            hold_len = rng.uniform(10.0, 30.0)
            decay_len = rng.uniform(150.0, 250.0)
            accel_val = rng.uniform(0.75, 1.35)

            t1 = int(round(st + t_curr + pause_len))
            t2 = int(round(t1 + rise_len))
            t3 = int(round(t2 + hold_len))
            t4 = int(round(t3 + decay_len))

            if t1 >= st + dur:
                break
            t2 = min(t2, int(round(st + dur)))
            t3 = min(t3, int(round(st + dur)))
            t4 = min(t4, int(round(st + dur)))

            step_peak_tags = []
            step_base_tags = []

            for r_idx in range(len(clean_tags)):
                t_name = clean_tags[r_idx]
                if not t_name:
                    continue
                if not t_name.startswith("\\"):
                    t_name = "\\" + t_name

                mn = clean_mins[r_idx]
                mx = clean_maxs[r_idx]

                rnd_f1 = rng.uniform(0.7, 1.0)
                rnd_f2 = rng.uniform(0.0, 0.2)
                val_peak = _get_random_value(mn, mx, rnd_f1, t_name)
                val_base = _get_random_value(mn, mx, rnd_f2, t_name)

                peak_str = _format_tag_with_val(t_name, val_peak)
                base_str = _format_tag_with_val(t_name, val_base)
                step_peak_tags.append(peak_str)
                step_base_tags.append(base_str)

                accel_prefix = f"{accel_val:.2f}," if abs(accel_val - 1.0) > 0.05 else ""
                if t4 > t3:
                    row_results[r_idx].append(f"\\t({t1},{t2},{accel_prefix}{peak_str})\\t({t3},{t4},{base_str})")
                else:
                    row_results[r_idx].append(f"\\t({t1},{t2},{accel_prefix}{peak_str})")

            if step_peak_tags:
                all_peak = "".join(step_peak_tags)
                all_base = "".join(step_base_tags)
                accel_prefix = f"{accel_val:.2f}," if abs(accel_val - 1.0) > 0.05 else ""
                if t4 > t3:
                    combined_results.append(f"\\t({t1},{t2},{accel_prefix}{all_peak})\\t({t3},{t4},{all_base})")
                else:
                    combined_results.append(f"\\t({t1},{t2},{accel_prefix}{all_peak})")

            t_curr = max(t_curr + 10.0, (t4 - st))

        elif is_oleaje:
            pause_len = rng.uniform(0.0, 10.0) / dens_val
            rise_len = rng.uniform(250.0, 400.0)
            decay_len = rng.uniform(250.0, 400.0)

            t1 = int(round(st + t_curr + pause_len))
            t2 = int(round(t1 + rise_len))
            t3 = int(round(t2 + decay_len))

            if t1 >= st + dur:
                break
            t2 = min(t2, int(round(st + dur)))
            t3 = min(t3, int(round(st + dur)))

            step_peak_tags = []
            step_base_tags = []

            for r_idx in range(len(clean_tags)):
                t_name = clean_tags[r_idx]
                if not t_name:
                    continue
                if not t_name.startswith("\\"):
                    t_name = "\\" + t_name

                mn = clean_mins[r_idx]
                mx = clean_maxs[r_idx]

                rnd_f1 = rng.uniform(0.75, 1.0)
                rnd_f2 = rng.uniform(0.0, 0.25)
                val_peak = _get_random_value(mn, mx, rnd_f1, t_name)
                val_base = _get_random_value(mn, mx, rnd_f2, t_name)

                peak_str = _format_tag_with_val(t_name, val_peak)
                base_str = _format_tag_with_val(t_name, val_base)
                step_peak_tags.append(peak_str)
                step_base_tags.append(base_str)

                if t3 > t2:
                    row_results[r_idx].append(f"\\t({t1},{t2},{peak_str})\\t({t2},{t3},{base_str})")
                else:
                    row_results[r_idx].append(f"\\t({t1},{t2},{peak_str})")

            if step_peak_tags:
                all_peak = "".join(step_peak_tags)
                all_base = "".join(step_base_tags)
                if t3 > t2:
                    combined_results.append(f"\\t({t1},{t2},{all_peak})\\t({t2},{t3},{all_base})")
                else:
                    combined_results.append(f"\\t({t1},{t2},{all_peak})")

            t_curr = max(t_curr + 10.0, (t3 - st))

        else:
            pause_len = rng.uniform(0.0, 15.0) / dens_val
            trans_len = rng.uniform(15.0, 50.0)
            accel_val = rng.uniform(0.5, 2.0)

            t1 = int(round(st + t_curr + pause_len))
            t2 = int(round(t1 + trans_len))

            if t1 >= st + dur:
                break
            t2 = min(t2, int(round(st + dur)))

            step_tags = []
            for r_idx in range(len(clean_tags)):
                t_name = clean_tags[r_idx]
                if not t_name:
                    continue
                if not t_name.startswith("\\"):
                    t_name = "\\" + t_name

                mn = clean_mins[r_idx]
                mx = clean_maxs[r_idx]
                rnd_f = rng.random()
                val_rnd = _get_random_value(mn, mx, rnd_f, t_name)
                tag_str = _format_tag_with_val(t_name, val_rnd)
                step_tags.append(tag_str)
                accel_prefix = f"{accel_val:.2f}," if abs(accel_val - 1.0) > 0.05 else ""
                row_results[r_idx].append(f"\\t({t1},{t2},{accel_prefix}{tag_str})")

            if step_tags:
                all_tags = "".join(step_tags)
                accel_prefix = f"{accel_val:.2f}," if abs(accel_val - 1.0) > 0.05 else ""
                combined_results.append(f"\\t({t1},{t2},{accel_prefix}{all_tags})")

            t_curr = max(t_curr + 10.0, (t2 - st))

    comb_str = "".join(combined_results)
    row_strs = ["".join(r) for r in row_results]

    try:
        from domain.string_evaluator import expand_custom_dark_tags
        comb_str = expand_custom_dark_tags(comb_str, ctx)
        row_strs = [expand_custom_dark_tags(r, ctx) for r in row_strs]
    except Exception:
        pass

    if output_slot_index == -1:
        return (comb_str, row_strs)
    if output_slot_index == 0 or output_slot_index is None:
        return comb_str
    else:
        target_r = output_slot_index - 1
        if 0 <= target_r < len(row_strs):
            return row_strs[target_r]
        return ""


from domain.decorators import NODE_REGISTRY
NODE_REGISTRY["MultiTag"] = tag_master
NODE_REGISTRY["Basics/MultiTag"] = tag_master
NODE_REGISTRY["Functions/Conditioner"] = node_conditioner
NODE_REGISTRY["Conditioner"] = node_conditioner
NODE_REGISTRY["Functions/Tag Oscillator"] = tag_oscillator_node
NODE_REGISTRY["Tag Oscillator"] = tag_oscillator_node
NODE_REGISTRY["Functions/Glitter"] = glitter_node
NODE_REGISTRY["Glitter"] = glitter_node


def _resample_shape_arc_length(shape_str, step_px=7.5):
    """Resamples an ASSdraw vector drawing into equidistant spatial waypoints.

    Tokenises ASSdraw drawing commands ('m', 'l', 'b', 's', 'p', 'c') and
    decomposes continuous geometry into discrete coordinates. Straight lines
    ('l') and cubic Bézier splines ('b') are parameterised along their arc length:
    cubic Bézier segments are evaluated using Bernstein polynomials:
    B(t) = (1-t)³ P₀ + 3(1-t)² t P₁ + 3(1-t) t² P₂ + t³ P₃,
    accumulating exact Euclidean travel distance to yield a uniform spatial progression.

    Args:
        shape_str (str): Raw ASSdraw drawing command string.
        step_px (float): Target spatial interval distance in pixels between
            consecutive waypoints. Clamped to a minimum of 0.5 px. Defaults to 7.5.

    Returns:
        list[tuple[float, float, float]]: List of waypoints represented as
            (x, y, cumulative_distance) tuples. If parsing fails, returns an empty list.
    """
    if not shape_str or not isinstance(shape_str, str):
        return []

    tokens = shape_str.strip().split()
    i = 0
    cmd = 'm'
    curr_x, curr_y = 0.0, 0.0
    segments = []
    
    while i < len(tokens):
        tok = tokens[i]
        if tok in ('m', 'l', 'b', 's', 'p', 'c'):
            cmd = tok
            i += 1
            continue
        if cmd == 'm':
            try:
                curr_x = float(tokens[i])
                curr_y = float(tokens[i+1])
                i += 2
            except (ValueError, IndexError):
                i += 1
        elif cmd == 'l':
            try:
                next_x = float(tokens[i])
                next_y = float(tokens[i+1])
                segments.append(('l', curr_x, curr_y, next_x, next_y))
                curr_x, curr_y = next_x, next_y
                i += 2
            except (ValueError, IndexError):
                i += 1
        elif cmd == 'b':
            try:
                x1, y1 = float(tokens[i]), float(tokens[i+1])
                x2, y2 = float(tokens[i+2]), float(tokens[i+3])
                x3, y3 = float(tokens[i+4]), float(tokens[i+5])
                segments.append(('b', curr_x, curr_y, x1, y1, x2, y2, x3, y3))
                curr_x, curr_y = x3, y3
                i += 6
            except (ValueError, IndexError):
                i += 1
        else:
            i += 1

    if not segments:
        return [(curr_x, curr_y, 0.0)]

    step_px = max(0.5, float(step_px or 7.5))
    resampled = []
    
    start_x, start_y = segments[0][1], segments[0][2]
    resampled.append((start_x, start_y, 0.0))
    cum_dist = 0.0

    for seg in segments:
        stype = seg[0]
        if stype == 'l':
            _, x0, y0, x1, y1 = seg
            seg_len = math.hypot(x1 - x0, y1 - y0)
            if seg_len < 1e-6:
                continue
            n_sub = max(1, int(round(seg_len / step_px)))
            for k in range(1, n_sub + 1):
                t = k / n_sub
                px = x0 + (x1 - x0) * t
                py = y0 + (y1 - y0) * t
                step_d = math.hypot(px - resampled[-1][0], py - resampled[-1][1])
                cum_dist += step_d
                resampled.append((px, py, cum_dist))
        elif stype == 'b':
            _, x0, y0, x1, y1, x2, y2, x3, y3 = seg
            fine_steps = 30
            b_len = 0.0
            prev_bx, prev_by = x0, y0
            for k in range(1, fine_steps + 1):
                t = k / fine_steps
                mt = 1 - t
                bx = mt**3 * x0 + 3*mt**2*t * x1 + 3*mt*t**2 * x2 + t**3 * x3
                by = mt**3 * y0 + 3*mt**2*t * y1 + 3*mt*t**2 * y2 + t**3 * y3
                b_len += math.hypot(bx - prev_bx, by - prev_by)
                prev_bx, prev_by = bx, by

            n_sub = max(1, int(round(b_len / step_px)))
            for k in range(1, n_sub + 1):
                t = k / n_sub
                mt = 1 - t
                px = mt**3 * x0 + 3*mt**2*t * x1 + 3*mt*t**2 * x2 + t**3 * x3
                py = mt**3 * y0 + 3*mt**2*t * y1 + 3*mt*t**2 * y2 + t**3 * y3
                step_d = math.hypot(px - resampled[-1][0], py - resampled[-1][1])
                cum_dist += step_d
                resampled.append((px, py, cum_dist))

    return resampled


def _split_top_level_commas(text):
    """Splits a string by commas outside nested parentheses or brackets."""
    parts = []
    buf = []
    depth = 0
    for ch in text:
        if ch in "([{":
            depth += 1
            buf.append(ch)
        elif ch in ")]}":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "," and depth == 0:
            item = "".join(buf).strip()
            if item:
                parts.append(item)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _parse_points_input(points_raw, step_px=7.5, context=None, resample=True):
    """Parses coordinate inputs into a normalised trajectory list.

    Supports:
    1. Vector drawing commands (ASSdraw 'm ...', 'b ...', 'l ...').
    2. Python iterables of 2D coordinates: [(x, y), ...] or [{'x': ..., 'y': ...}].
    3. Flat comma-separated coordinate/expression lists: 'x1, y1, x2, y2, x3, y3, ...'.
       Each coordinate token is evaluated against the active DAG execution context.

    Line segments between consecutive discrete waypoints are resampled at
    equidistant intervals of `step_px` pixels with accumulated Euclidean distances.

    Args:
        points_raw (Union[str, list, tuple]): Input waypoint specification.
        step_px (float): Spatial distance between resampled points. Defaults to 7.5.
        context (dict, optional): Active DAG execution context for expression evaluation.

    Returns:
        list[tuple[float, float, float]]: Uniform list of (x, y, cumulative_distance) tuples.
    """
    if isinstance(points_raw, str):
        cleaned = re.sub(r"\{[^}]*\}", "", points_raw).strip()
        if cleaned.lower().startswith('m ') or re.search(r'\b[mlbc]\s+[-?\d]', cleaned, re.IGNORECASE):
            shp_pts = _resample_shape_arc_length(cleaned, step_px=step_px)
            if shp_pts:
                return shp_pts

    pairs = []
    if isinstance(points_raw, (list, tuple)):
        for item in points_raw:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                try:
                    pairs.append((float(item[0]), float(item[1])))
                except (ValueError, TypeError):
                    pass
            elif isinstance(item, dict) and 'x' in item and 'y' in item:
                try:
                    pairs.append((float(item['x']), float(item['y'])))
                except (ValueError, TypeError):
                    pass
    elif isinstance(points_raw, str):
        tokens = _split_top_level_commas(points_raw)
        values = []
        prev_label = context.get("_active_callsite_label") if isinstance(context, dict) else None
        for idx, tok in enumerate(tokens):
            try:
                values.append(float(tok))
            except ValueError:
                if isinstance(context, dict):
                    context["_active_callsite_label"] = f"pts:{idx}"
                try:
                    val = float(_clean_num(tok, default=float("nan"), decimals=3, context=context))
                finally:
                    if isinstance(context, dict):
                        if prev_label is None:
                            context.pop("_active_callsite_label", None)
                        else:
                            context["_active_callsite_label"] = prev_label
                if not math.isnan(val):
                    values.append(val)
        for i in range(0, len(values) - 1, 2):
            pairs.append((values[i], values[i + 1]))

    if not pairs and isinstance(points_raw, str) and points_raw.strip():
        shp_pts = _resample_shape_arc_length(points_raw.strip(), step_px=step_px)
        if shp_pts:
            return shp_pts

    if not pairs:
        return []

    if len(pairs) == 1:
        return [(pairs[0][0], pairs[0][1], 0.0)]

    if not resample:
        pts_out = [(pairs[0][0], pairs[0][1], 0.0)]
        cum_dist = 0.0
        for i in range(1, len(pairs)):
            x0, y0 = pairs[i - 1]
            x1, y1 = pairs[i]
            cum_dist += math.hypot(x1 - x0, y1 - y0)
            pts_out.append((x1, y1, cum_dist))
        return pts_out

    step_px = max(0.5, float(step_px or 7.5))
    resampled = [(pairs[0][0], pairs[0][1], 0.0)]
    cum_dist = 0.0

    for i in range(1, len(pairs)):
        x0, y0 = pairs[i-1]
        x1, y1 = pairs[i]
        seg_len = math.hypot(x1 - x0, y1 - y0)
        if seg_len < 1e-6:
            continue
        n_sub = max(1, int(round(seg_len / step_px)))
        for k in range(1, n_sub + 1):
            t = k / n_sub
            px = x0 + (x1 - x0) * t
            py = y0 + (y1 - y0) * t
            step_d = math.hypot(px - resampled[-1][0], py - resampled[-1][1])
            cum_dist += step_d
            resampled.append((px, py, cum_dist))

    return resampled


def _get_shape_add_y(shape_str):
    """Calculates vertical baseline compensation for vector shape drawing alignment.

    Evaluates the vertical bounding box bounds [min_y, max_y] of an ASSdraw shape
    to calculate the vertical offset needed to align the geometric centroid
    (cy = (min_y + max_y) / 2) with the ASS drawing baseline:
    add_y = (max_y - min_y) - cy.

    Args:
        shape_str (str): ASSdraw drawing commands containing 2D coordinates.

    Returns:
        float: Vertical compensation offset in pixels.
    """
    if not shape_str or not isinstance(shape_str, str):
        return 0.0
    tokens = shape_str.replace(",", " ").split()
    ys = []
    i = 0
    while i < len(tokens):
        t_token = tokens[i]
        if t_token in ("m", "l", "b", "s", "p", "c"):
            i += 1
            continue
        try:
            x_val = float(tokens[i])
            if i + 1 < len(tokens):
                y_val = float(tokens[i+1])
                ys.append(y_val)
                i += 2
                continue
        except ValueError:
            pass
        i += 1
    if not ys:
        return 0.0
    min_y = min(ys)
    max_y = max(ys)
    cy = (min_y + max_y) / 2.0
    return (max_y - min_y) - cy


def _relocate_points(points, anchor="center", context=None, is_text_vector=False):
    """Translates spatial trajectory coordinates relative to a target reference anchor.

    Adjusts trajectory waypoints so that the motion is rooted at the active unit's
    typographical position (center, middle, pos_x, pos_y) according to the chosen anchor mode:
    - 'origin': Retains absolute raw coordinate values without translation.
    - 'first_point': Aligns the first waypoint P₀ with the target unit centroid.
    - 'center': Aligns the geometric bounding box centre of all waypoints with the centroid.

    For text vectors extracted via FontVectorEngine, coordinates are already centred
    at (0, 0), directly matching the unit's typographical origin.

    Args:
        points (list[tuple[float, float, float]]): List of (x, y, cum_dist) waypoints.
        anchor (str): Reference anchor mode ('center', 'origin', 'first_point').
            Defaults to 'center'.
        context (dict, optional): Active DAG execution context containing 'active_unit'.
        is_text_vector (bool): Indicates whether waypoints represent pre-centred text vectors.

    Returns:
        list[tuple[float, float, float]]: Transformed list of relocated waypoints.
    """
    if not points:
        return []

    anchor_str = str(anchor or "center").strip().lower()
    if anchor_str == "origin":
        return points

    cx, cy = 0.0, 0.0
    if context:
        active_unit = getattr(context, "active_unit", None) or (context.get("active_unit") if isinstance(context, dict) else None)
        if active_unit:
            cx = float(getattr(active_unit, "center", 0.0) or getattr(active_unit, "pos_x", 0.0) or getattr(active_unit, "x", 0.0) or 0.0)
            cy = float(getattr(active_unit, "middle", 0.0) or getattr(active_unit, "pos_y", 0.0) or getattr(active_unit, "y", 0.0) or 0.0)

    if is_text_vector:
        # FontVectorEngine typographical vectors are already centred at (0, 0)
        # in direct alignment with the typographical bounding box (center, middle).
        return [(p[0] + cx, p[1] + cy, p[2]) for p in points]

    if anchor_str == "first_point":
        p0_x, p0_y = points[0][0], points[0][1]
        dx = cx - p0_x
        dy = cy - p0_y
    else:
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        bx = (min(xs) + max(xs)) / 2.0
        by = (min(ys) + max(ys)) / 2.0
        dx = cx - bx
        dy = cy - by

    return [(p[0] + dx, p[1] + dy, p[2]) for p in points]


def _get_default_dur(context, default_val=300.0):
    """Extracts fallback effect duration from the active execution context.

    Inspects context['fx']['dur'], context['fx.dur'], or evaluates 'fx.dur'
    via expression parsing.

    Args:
        context (dict, optional): Active DAG execution context.
        default_val (float): Fallback value in milliseconds if duration is absent. Defaults to 300.0.

    Returns:
        float: Duration in milliseconds.
    """
    if context:
        fx = getattr(context, "fx", None) or (context.get("fx") if isinstance(context, dict) else None)
        if fx:
            dur = getattr(fx, "dur", None) or (fx.get("dur") if isinstance(fx, dict) else None)
            if dur is not None:
                try:
                    return float(dur)
                except (ValueError, TypeError):
                    pass
        try:
            val = _clean_num("fx.dur", default=None, context=context)
            if val is not None and isinstance(val, (int, float)):
                return float(val)
        except Exception:
            pass
    return float(default_val)


def _get_style_prop(context, prop_name, default_val=0.0):
    """Retrieves a numerical font or style metric from the active context style descriptor.

    Inspects context['style'] or context['active_style'] for attributes matching
    `prop_name` (e.g. 'descent', 'fontsize', 'spacing').

    Args:
        context (dict, optional): Active execution context.
        prop_name (str): Style attribute name to query.
        default_val (float): Fallback value if attribute is absent. Defaults to 0.0.

    Returns:
        float: Resolved numerical metric value.
    """
    if context and isinstance(context, dict):
        style = context.get('style') or context.get('active_style')
        if style:
            val = getattr(style, prop_name, None) if not isinstance(style, dict) else style.get(prop_name)
            if val is None:
                cap_name = prop_name.capitalize() if prop_name.islower() else prop_name
                val = getattr(style, cap_name, None) if not isinstance(style, dict) else style.get(cap_name)
            if val is not None:
                try:
                    return float(val)
                except (ValueError, TypeError):
                    pass
    return float(default_val)


def _eval_movetag_base_tags(raw_tags, context):
    """Evaluates and normalises base override tags emitted after the pivot reset."""
    text = str(raw_tags or "").strip()
    if not text:
        return ""
    try:
        from domain.string_evaluator import eval_string_template
        text = str(eval_string_template(text, context if isinstance(context, dict) else {}) or "").strip()
    except Exception:
        pass
    if text.startswith("{") and text.endswith("}"):
        text = text[1:-1].strip()
    return text.replace(r"\\", "\\")


def _format_single_line_scale_trajectory(
    start_x,
    start_y,
    segs,
    tags="",
    context=None,
    extra_trans=None,
):
    """Encodes a 2D spatial trajectory into a single-line \\an7\\q2 pivot ASS sequence.

    Does not emit \\pos(...). Instead, shifts all \\fscx/\\fscy values into the
    non-negative domain by subtracting `(bias_x, bias_y)` where
    `bias_x = min(0.0, min_x)` and `bias_y = min(0.0, min_y)`, and publishes
    `context["_move_tag_bias"] = (bias_x, bias_y)` and
    `context["_move_tag_pivot"] = True` for final emission compensation in
    `System/Output`.

    All base override tags and per-segment `extra_trans` transforms are placed
    strictly after `{\\p0\\r...}` so the pivot reset never wipes visual styling.

    Args:
        start_x (float): Initial X offset before scaling bias.
        start_y (float): Initial Y offset before scaling bias.
        segs (list[tuple[float, float, float, float, float]]): Sequence of
            `(st_ms, et_ms, accel, target_x, target_y)` tuples.
        tags (str): Base ASS override tags emitted after the pivot reset.
        context (dict, optional): Execution context receiving `_move_tag_bias`
            and `_move_tag_pivot`.
        extra_trans (list[tuple[float, float, float, str]], optional): Per-segment
            `(st_ms, et_ms, accel, extra_tag_str)` transforms emitted post-pivot.

    Returns:
        str: ASS override tag sequence encoding the pivot trajectory.
    """
    sx = float(start_x)
    sy = float(start_y)
    min_x = sx
    min_y = sy
    for _, _, _, px, py in (segs or ()):
        if px < min_x:
            min_x = float(px)
        if py < min_y:
            min_y = float(py)

    bias_x = min(0.0, min_x)
    raw_bias_y = min(0.0, min_y)

    # For text payloads, libass/VSFilter places the shared line baseline at
    # pos_y + max(text_ascent, fscy). Setting a vertical floor y_floor = height
    # (>= ascent = height - descent) guarantees fscy >= ascent everywhere (zero
    # dead-zone for negative/zero Y), while shifting pos_y by -descent keeps
    # baseline_y(0) = u_top + ascent exact to the pixel.
    y_floor = 0.0
    y_descent = 0.0
    if isinstance(context, dict):
        is_shape_payload = bool(context.get("_return_node_is_shape"))
        if not is_shape_payload and context.get("_return_port_connected"):
            ret_raw = str(context.get("return_raw", "") or "").lstrip()
            if ret_raw.startswith(("m ", "c ", "l ", "b ", "s ", "p ")) or re.search(r"\bm\s+-?\d+", ret_raw):
                is_shape_payload = True
        if not is_shape_payload:
            unit_obj = context.get("active_unit") or context.get("line") or context.get("l")
            if unit_obj is not None:
                try:
                    h_val = float(getattr(unit_obj, "height", 0.0) or 0.0)
                    d_val = float(getattr(unit_obj, "descent", 0.0) or 0.0)
                    if h_val > 0.0:
                        y_floor = h_val
                        y_descent = d_val
                except (TypeError, ValueError):
                    pass

    scale_bias_y = raw_bias_y - y_floor
    pos_bias_y = raw_bias_y - y_descent

    if isinstance(context, dict):
        context["_move_tag_bias"] = (bias_x, pos_bias_y)
        context["_move_tag_pivot"] = True
        context["_move_tag_y_floor"] = y_floor
        context["_move_tag_y_descent"] = y_descent
        biases = context.setdefault("_move_tag_biases", [])
        if isinstance(biases, list):
            biases.append((bias_x, scale_bias_y))

    init_x = max(0.0, sx - bias_x)
    init_y = max(0.0, sy - scale_bias_y)

    tag_parts = [f"\\an7\\q2\\fscx{init_x:.2f}\\fscy{init_y:.2f}"]
    for st_f, et_f, acc_f, px, py in (segs or ()):
        st_i = int(round(float(st_f)))
        et_i = int(round(float(et_f)))
        acc_val = float(acc_f) if acc_f and float(acc_f) > 0.0 else 1.0
        acc_str = f"{acc_val:.2f}," if abs(acc_val - 1.0) > 0.05 else ""
        fx = max(0.0, float(px) - bias_x)
        fy = max(0.0, float(py) - scale_bias_y)
        tag_parts.append(f"\\t({st_i},{et_i},{acc_str}\\fscx{fx:.2f}\\fscy{fy:.2f})")

    clean_tags = _eval_movetag_base_tags(tags, context)
    if clean_tags and not clean_tags.startswith("\\"):
        clean_tags = "\\" + clean_tags
    post_lead = clean_tags if clean_tags.startswith(r"\r") else (f"\\r{clean_tags}" if clean_tags else "\\r")

    extra_parts = []
    for st_f, et_f, acc_f, ext_str in (extra_trans or ()):
        if not ext_str:
            continue
        st_i = int(round(float(st_f)))
        et_i = int(round(float(et_f)))
        acc_val = float(acc_f) if acc_f and float(acc_f) > 0.0 else 1.0
        acc_str = f"{acc_val:.2f}," if abs(acc_val - 1.0) > 0.05 else ""
        extra_parts.append(f"\\t({st_i},{et_i},{acc_str}{ext_str})")

    return "".join(tag_parts) + "\\p1}m 0 0 m 100 100 {\\p0" + post_lead + "".join(extra_parts)


def move_tag_node(
    context=None,
    mode="trajectory",
    input_interpret="trajectory",
    path_sample_mode="step",
    order="normal",
    tags="",
    path_data="",
    sample_value="0",
    start_time="0",
    t1_list=None,
    t2_list=None,
    accel_list=None,
    extra_tags_list=None,
    tags_in=None,
    dx=10.0,
    dy=10.0,
    dur=50.0,
    seed=0,
    t1=0.0,
    t2=None,
    accel=1.0,
    extra_tags="",
    close_path=False,
    **kwargs
):
    """Generates kinetic motion ASS override tags using an \\an7\\q2 pivot rectangle.

    Supports three canonical modes (without `anchor`, `waypoints`, or `shadtrick`):
        - `advanced`: Unified path/coordinate trajectory with `input_interpret`
          (`"trajectory"` flattens Bezier curves to P1->P4; `"path"` resamples
          along real arc length by `"step"` px or hardcoded `"points"` count),
          1D traversal `order` (plus `"pingpong"`), expandable `\\t` rows with
          per-row post-pivot `extra_tags` / wired `tags_in`, and `mtg_i` / `mtg_n`.
        - `trajectory`: Continuous resampling using shared `path_data` and
          `path_sample_mode` (`"step"` / `"points"`), global `t1`/`t2`/`accel`
          interpolated by cumulative distance, and `mtg_i` / `mtg_n`.
        - `jitter`: Deterministic stochastic oscillation within `[-dx, dx]` and
          `[-dy, dy]` returning to `(0, 0)`, with per-step `dur`, `accel`, and
          post-pivot `extra_tags` / wired `tags_in`, plus `mtg_i` / `mtg_n`.
    """
    from domain.nodes.text_nodes import (
        _apply_traversal_order,
        _eval_movetext_extra_tags,
        _eval_movetext_num,
        _get_video_frame_dur_ms,
        _resolve_movetext_path_data,
        _thin_step_points_to_frame_dur,
    )

    mode_str = str(mode or "trajectory").strip().lower()
    raw_tags = tags if tags is not None else ""
    def_dur = _get_default_dur(context)
    wired_tags_map = tags_in if isinstance(tags_in, dict) else {}

    if mode_str == "advanced":
        base_t = _eval_movetext_num(start_time, 0.0, "movetag:start_time", context)
        pts = _resolve_movetext_path_data(
            path_data, input_interpret, path_sample_mode, sample_value, context, close_path=close_path
        )
        pts = _apply_traversal_order(pts, order, context)
        if len(pts) < 2:
            sx = pts[0][0] if pts else 0.0
            sy = pts[0][1] if pts else 0.0
            return _format_single_line_scale_trajectory(sx, sy, [], tags=raw_tags, context=context)

        t1_rows = list(t1_list) if isinstance(t1_list, (list, tuple)) and len(t1_list) > 0 else ["0"]
        t2_rows = list(t2_list) if isinstance(t2_list, (list, tuple)) and len(t2_list) > 0 else ["fx.dur"]
        acc_rows = list(accel_list) if isinstance(accel_list, (list, tuple)) and len(accel_list) > 0 else ["1.0"]
        ext_rows = list(extra_tags_list) if isinstance(extra_tags_list, (list, tuple)) and len(extra_tags_list) > 0 else [""]
        num_rows = max(len(t1_rows), len(t2_rows), len(acc_rows), len(ext_rows), 1)

        if (
            str(input_interpret or "trajectory").strip().lower() == "path"
            and str(path_sample_mode or "step").strip().lower() == "step"
            and num_rows == 1
            and len(pts) > 2
        ):
            t1_tpl = str(t1_rows[0] if len(t1_rows) > 0 else "").strip()
            t2_tpl = str(t2_rows[0] if len(t2_rows) > 0 else "").strip()
            uses_mtg_tpl = bool(re.search(r"\bmtg_[in]\b", t1_tpl) or re.search(r"\bmtg_[in]\b", t2_tpl))
            if not uses_mtg_tpl:
                win_s = base_t + (_eval_movetext_num(t1_tpl, 0.0, "movetag:step_win:t1", context) if t1_tpl else 0.0)
                win_e = base_t + (_eval_movetext_num(t2_tpl, def_dur, "movetag:step_win:t2", context) if t2_tpl else def_dur)
                pts = _thin_step_points_to_frame_dur(pts, abs(win_e - win_s), _get_video_frame_dur_ms(context))

        num_segs = len(pts) - 1
        total_dist = max(1e-6, pts[-1][2])
        start_x, start_y = pts[0][0], pts[0][1]
        prev_x, prev_y = start_x, start_y
        segs = []
        extra_trans = []

        for idx in range(num_segs):
            row_ctx = context.copy() if isinstance(context, dict) else {}
            row_ctx["mtg_i"] = idx + 1
            row_ctx["mtg_n"] = num_segs

            r = min(idx, num_rows - 1)
            t1_raw = str(t1_rows[r] if r < len(t1_rows) else "").strip()
            t2_raw = str(t2_rows[r] if r < len(t2_rows) else "").strip()
            acc_raw = str(acc_rows[r] if r < len(acc_rows) else "1.0").strip()
            ext_raw = ext_rows[r] if r < len(ext_rows) else ""
            wired_ext = wired_tags_map.get(r, "")

            # Split static shared template rows proportionally by cumulative arc length.
            is_shared_row = (num_segs > 1 and (num_rows == 1 or idx >= num_rows))
            uses_mtg_var = bool(re.search(r"\bmtg_[in]\b", t1_raw) or re.search(r"\bmtg_[in]\b", t2_raw))

            if t1_raw == "" or t2_raw == "":
                d1 = pts[idx][2] / total_dist
                d2 = pts[idx + 1][2] / total_dist
                st_f = base_t + def_dur * d1
                et_f = base_t + def_dur * d2
            elif is_shared_row and not uses_mtg_var:
                win_start = base_t + _eval_movetext_num(t1_raw, 0.0, f"movetag:r{idx}:t1", row_ctx)
                win_end = base_t + _eval_movetext_num(t2_raw, def_dur, f"movetag:r{idx}:t2", row_ctx)
                win_span = win_end - win_start
                st_f = win_start + win_span * (pts[idx][2] / total_dist)
                et_f = win_start + win_span * (pts[idx + 1][2] / total_dist)
            else:
                st_f = base_t + _eval_movetext_num(t1_raw, 0.0, f"movetag:r{idx}:t1", row_ctx)
                et_f = base_t + _eval_movetext_num(t2_raw, def_dur, f"movetag:r{idx}:t2", row_ctx)

            acc_f = max(0.01, _eval_movetext_num(acc_raw or "1.0", 1.0, f"movetag:r{idx}:acc", row_ctx))
            px, py = pts[idx + 1][0], pts[idx + 1][1]

            if abs(px - prev_x) > 1e-5 or abs(py - prev_y) > 1e-5:
                segs.append((st_f, et_f, acc_f, px, py))
            prev_x, prev_y = px, py

            merged_extra = _eval_movetext_extra_tags(ext_raw, wired_ext, row_ctx, f"movetag:r{idx}:extra")
            if merged_extra:
                extra_trans.append((st_f, et_f, acc_f, merged_extra))

        return _format_single_line_scale_trajectory(
            start_x, start_y, segs, tags=raw_tags, context=context, extra_trans=extra_trans
        )

    if mode_str == "trajectory":
        t1_f = _eval_movetext_num(t1, 0.0, "movetag:t1", context)
        t2_f = _eval_movetext_num(t2, def_dur, "movetag:t2", context) if t2 is not None else float(def_dur)
        acc_f = _eval_movetext_num(accel, 1.0, "movetag:accel", context)
        if acc_f <= 0.0:
            acc_f = 1.0

        traj_source = path_data
        if not traj_source or (isinstance(traj_source, str) and not traj_source.strip()):
            try:
                from infrastructure.font_vector_engine import FontVectorEngine
                traj_source = FontVectorEngine.from_context(context=context) or ""
            except Exception:
                traj_source = ""
            if not traj_source:
                traj_source = "m 0 0 l 100 0"

        pts = _resolve_movetext_path_data(
            traj_source, "path", path_sample_mode, sample_value, context, close_path=close_path
        )
        if not pts:
            pts = _resolve_movetext_path_data("m 0 0 l 100 0", "path", "step", "7.5", context)
        if str(path_sample_mode or "step").strip().lower() == "step" and len(pts) > 2:
            pts = _thin_step_points_to_frame_dur(
                pts,
                max(1.0, abs(t2_f - t1_f)),
                _get_video_frame_dur_ms(context),
                accel=acc_f,
            )

        start_x = pts[0][0] if pts else 0.0
        start_y = pts[0][1] if pts else 0.0
        segs = []
        if len(pts) > 1:
            num_segs = len(pts) - 1
            tot_time = max(1.0, t2_f - t1_f)
            total_dist = max(1e-6, pts[-1][2])
            for i in range(1, len(pts)):
                row_ctx = context.copy() if isinstance(context, dict) else {}
                row_ctx["mtg_i"] = i
                row_ctx["mtg_n"] = num_segs
                norm_d1 = (pts[i - 1][2] / total_dist) ** acc_f
                norm_d2 = (pts[i][2] / total_dist) ** acc_f
                st = float(int(round(t1_f + tot_time * norm_d1)))
                et = float(int(round(t1_f + tot_time * norm_d2)))
                segs.append((st, et, 1.0, pts[i][0], pts[i][1]))

        return _format_single_line_scale_trajectory(
            start_x, start_y, segs, tags=raw_tags, context=context
        )

    if mode_str == "jitter":
        t1_f = _eval_movetext_num(t1, 0.0, "movetag:t1", context)
        t2_f = _eval_movetext_num(t2, def_dur, "movetag:t2", context) if t2 is not None else float(def_dur)
        dx_f = _eval_movetext_num(dx, 10.0, "movetag:dx", context)
        dy_f = _eval_movetext_num(dy, 10.0, "movetag:dy", context)
        seed_i = int(round(_eval_movetext_num(seed, 0, "movetag:seed", context)))

        if seed_i != 0:
            rng = random.Random(seed_i)
        else:
            from domain.nodes.math_nodes import _get_callsite_id
            rng = random.Random(str(_get_callsite_id({}, context)))

        steps_meta = []
        cur_t = t1_f
        end_t = max(t1_f + 1.0, t2_f)
        safety_max = 500
        idx = 0
        while cur_t < end_t - 1e-6 and idx < safety_max:
            step_ctx = context.copy() if isinstance(context, dict) else {}
            step_ctx["mtg_i"] = idx + 1
            step_ctx["mtg_n"] = idx + 1
            step_dur = max(10.0, _eval_movetext_num(dur, 50.0, f"movetag:jitter:dur:{idx}", step_ctx))
            next_t = min(end_t, cur_t + step_dur)
            is_last = next_t >= end_t - 1e-6
            tx = 0.0 if is_last else rng.uniform(-dx_f, dx_f)
            ty = 0.0 if is_last else rng.uniform(-dy_f, dy_f)
            steps_meta.append((cur_t, next_t, tx, ty))
            cur_t = next_t
            idx += 1

        if not steps_meta:
            steps_meta.append((t1_f, end_t, 0.0, 0.0))

        num_segs = len(steps_meta)
        segs = []
        extra_trans = []
        wired_ext = wired_tags_map.get(0, "")
        for s_idx, (st_f, et_f, tx, ty) in enumerate(steps_meta):
            row_ctx = context.copy() if isinstance(context, dict) else {}
            row_ctx["mtg_i"] = s_idx + 1
            row_ctx["mtg_n"] = num_segs
            step_acc = max(0.01, _eval_movetext_num(accel, 1.0, f"movetag:jitter:acc:{s_idx}", row_ctx))
            segs.append((st_f, et_f, step_acc, tx, ty))
            merged_extra = _eval_movetext_extra_tags(extra_tags, wired_ext, row_ctx, f"movetag:jitter:extra:{s_idx}")
            if merged_extra:
                extra_trans.append((st_f, et_f, step_acc, merged_extra))

        return _format_single_line_scale_trajectory(
            0.0, 0.0, segs, tags=raw_tags, context=context, extra_trans=extra_trans
        )

    return ""


def _fmt_shad_val(val):
    """Format a shadow coordinate up to 3 decimals, removing trailing zeros."""
    from domain.engine.ass_tags import fmt_shad_val
    return fmt_shad_val(val)


def _clamp_shad_val(x, y, min_shad):
    """Clamp `(x, y)` away from the `(0, 0)` shadow-vanishing dead-zone."""
    from domain.engine.ass_tags import clamp_shad_point
    return clamp_shad_point(x, y, min_shad)


def _format_shadtrick_sequence(start_x, start_y, segs, tags="", min_shad=0.01, context=None):
    """Format a pure shadow-channel kinetic ASS override tag sequence.

    Emits a single `\\1a&HFF&\\3a&HFF&\\ko0\\xshad{x0}\\yshad{y0}` prefix followed
    by `\\t(...)` shadow transforms (with any per-segment `extra_tags` placed directly
    inside the same `\\t(...)`). Never emits pivot rectangles, `\\pos`, `\\an`,
    `\\shad`, `\\fscx`/`\\fscy`, or spacer characters.
    """
    from domain.engine.ass_tags import (
        clamp_shad_point,
        fmt_shad_val,
        merge_shadtrick_blocks,
        protect_shad_segment,
    )

    ms = max(0.0, float(min_shad if min_shad is not None else 0.01))
    clean_tags = _eval_movetag_base_tags(tags, context)

    # Record active min_shad so inter-node merging preserves the strongest guard.
    if isinstance(context, dict):
        ms_list = context.setdefault("_shadtrick_min_shads", [])
        if isinstance(ms_list, list):
            ms_list.append(ms)

    sx, sy = clamp_shad_point(start_x, start_y, ms)
    prev_x, prev_y = sx, sy
    t_parts = []
    first_seg = True

    for seg in (segs or ()):
        if len(seg) >= 6:
            st_f, et_f, acc_f, px, py, extra_str = seg[:6]
        else:
            st_f, et_f, acc_f, px, py = seg[:5]
            extra_str = ""
        ext_clean = str(extra_str or "").strip()
        if ext_clean and not ext_clean.startswith("\\"):
            ext_clean = "\\" + ext_clean

        adj_start, protected = protect_shad_segment(st_f, et_f, acc_f, prev_x, prev_y, px, py, ms)
        if first_seg:
            sx, sy = adj_start
            first_seg = False
        for p_idx, (pst, pet, pacc, ppx, ppy) in enumerate(protected):
            st_i = int(round(float(pst)))
            et_i = int(round(float(pet)))
            acc_val = float(pacc) if pacc and float(pacc) > 0.0 else 1.0
            acc_str = f"{acc_val:.2f}," if abs(acc_val - 1.0) > 0.05 else ""
            seg_ext = ext_clean if (p_idx == len(protected) - 1) else ""
            t_parts.append(
                f"\\t({st_i},{et_i},{acc_str}\\xshad{fmt_shad_val(ppx)}\\yshad{fmt_shad_val(ppy)}{seg_ext})"
            )
            prev_x, prev_y = ppx, ppy

    # If the incoming tags already contain a shadtrick block (series chaining), merge cleanly.
    has_upstream_shad = bool(
        clean_tags and re.search(r"\\1a&HFF&\\3a&HFF&\\ko0", clean_tags, re.IGNORECASE)
    )

    if has_upstream_shad:
        cur_seq = (
            f"\\1a&HFF&\\3a&HFF&\\ko0\\xshad{fmt_shad_val(sx)}\\yshad{fmt_shad_val(sy)}"
            + "".join(t_parts)
        )
        return merge_shadtrick_blocks(f"{clean_tags}{cur_seq}", context=context, default_min_shad=ms)

    # Preserve canonical prefix tokens unless the user explicitly overrode them in base tags.
    prefix = ""
    if not re.search(r"\\1a(?![0-9])", clean_tags):
        prefix += r"\1a&HFF&"
    if not re.search(r"\\3a(?![0-9])", clean_tags):
        prefix += r"\3a&HFF&"
    if not re.search(r"\\ko\d+", clean_tags):
        prefix += r"\ko0"

    base_part = ""
    if clean_tags:
        base_part = clean_tags if clean_tags.startswith("\\") else ("\\" + clean_tags)

    return f"{prefix}{base_part}\\xshad{fmt_shad_val(sx)}\\yshad{fmt_shad_val(sy)}" + "".join(t_parts)


def move_by_shadtrick_node(
    context=None,
    mode="trajectory",
    input_interpret="trajectory",
    path_sample_mode="step",
    order="normal",
    tags="",
    path_data="",
    min_shad="0.01",
    sample_value="0",
    start_time="0",
    t1_list=None,
    t2_list=None,
    accel_list=None,
    extra_tags_list=None,
    tags_in=None,
    dx=10.0,
    dy=10.0,
    dur=50.0,
    seed=0,
    t1=0.0,
    t2=None,
    accel=1.0,
    extra_tags="",
    close_path=False,
    **kwargs,
):
    """Generates pure shadow-channel kinetic ASS override tags (`\\xshad`/`\\yshad`).

    Emits `\\1a&HFF&\\3a&HFF&\\ko0\\xshad...\\yshad...` + `\\t(...)` without pivot
    rectangles, `_move_tag_bias`, `\\pos`, `\\an`, `\\shad`, or spacer characters.
    Fully compatible with `Basics/Builder`, `\\pos`, `\\move`, any `\\an1..\\an9`,
    and `\\clip`/`\\iclip`.

    Supports three canonical modes (`advanced`, `trajectory`, `jitter`), exposes
    local segment iterators `sh_i` and `sh_n`, and enforces configurable `(0, 0)`
    anti-flicker protection via `min_shad` (disabled when `<= 0`).
    """
    from domain.nodes.text_nodes import (
        _apply_traversal_order,
        _eval_movetext_extra_tags,
        _eval_movetext_num,
        _get_video_frame_dur_ms,
        _resolve_movetext_path_data,
        _thin_step_points_to_frame_dur,
    )

    mode_str = str(mode or "trajectory").strip().lower()
    raw_tags = tags if tags is not None else ""
    def_dur = _get_default_dur(context)
    wired_tags_map = tags_in if isinstance(tags_in, dict) else {}
    ms_val = max(0.0, _eval_movetext_num(min_shad, 0.01, "moveshadtrick:min_shad", context))

    if mode_str == "advanced":
        base_t = _eval_movetext_num(start_time, 0.0, "moveshadtrick:start_time", context)
        pts = _resolve_movetext_path_data(
            path_data, input_interpret, path_sample_mode, sample_value, context, close_path=close_path
        )
        pts = _apply_traversal_order(pts, order, context)
        if len(pts) < 2:
            sx = pts[0][0] if pts else 0.0
            sy = pts[0][1] if pts else 0.0
            return _format_shadtrick_sequence(sx, sy, [], tags=raw_tags, min_shad=ms_val, context=context)

        t1_rows = list(t1_list) if isinstance(t1_list, (list, tuple)) and len(t1_list) > 0 else ["0"]
        t2_rows = list(t2_list) if isinstance(t2_list, (list, tuple)) and len(t2_list) > 0 else ["fx.dur"]
        acc_rows = list(accel_list) if isinstance(accel_list, (list, tuple)) and len(accel_list) > 0 else ["1.0"]
        ext_rows = list(extra_tags_list) if isinstance(extra_tags_list, (list, tuple)) and len(extra_tags_list) > 0 else [""]
        num_rows = max(len(t1_rows), len(t2_rows), len(acc_rows), len(ext_rows), 1)

        if (
            str(input_interpret or "trajectory").strip().lower() == "path"
            and str(path_sample_mode or "step").strip().lower() == "step"
            and num_rows == 1
            and len(pts) > 2
        ):
            t1_tpl = str(t1_rows[0] if len(t1_rows) > 0 else "").strip()
            t2_tpl = str(t2_rows[0] if len(t2_rows) > 0 else "").strip()
            uses_sh_tpl = bool(re.search(r"\bsh_[in]\b", t1_tpl) or re.search(r"\bsh_[in]\b", t2_tpl))
            if not uses_sh_tpl:
                win_s = base_t + (_eval_movetext_num(t1_tpl, 0.0, "moveshadtrick:step_win:t1", context) if t1_tpl else 0.0)
                win_e = base_t + (_eval_movetext_num(t2_tpl, def_dur, "moveshadtrick:step_win:t2", context) if t2_tpl else def_dur)
                pts = _thin_step_points_to_frame_dur(pts, abs(win_e - win_s), _get_video_frame_dur_ms(context))

        num_segs = len(pts) - 1
        total_dist = max(1e-6, pts[-1][2])
        start_x, start_y = pts[0][0], pts[0][1]
        prev_x, prev_y = start_x, start_y
        segs = []

        for idx in range(num_segs):
            row_ctx = context.copy() if isinstance(context, dict) else {}
            row_ctx["sh_i"] = idx + 1
            row_ctx["sh_n"] = num_segs

            r = min(idx, num_rows - 1)
            t1_raw = str(t1_rows[r] if r < len(t1_rows) else "").strip()
            t2_raw = str(t2_rows[r] if r < len(t2_rows) else "").strip()
            acc_raw = str(acc_rows[r] if r < len(acc_rows) else "1.0").strip()
            ext_raw = ext_rows[r] if r < len(ext_rows) else ""
            wired_ext = wired_tags_map.get(r, "")

            # Split static shared template rows proportionally by cumulative arc length.
            is_shared_row = (num_segs > 1 and (num_rows == 1 or idx >= num_rows))
            uses_sh_var = bool(re.search(r"\bsh_[in]\b", t1_raw) or re.search(r"\bsh_[in]\b", t2_raw))

            if t1_raw == "" or t2_raw == "":
                d1 = pts[idx][2] / total_dist
                d2 = pts[idx + 1][2] / total_dist
                st_f = base_t + def_dur * d1
                et_f = base_t + def_dur * d2
            elif is_shared_row and not uses_sh_var:
                win_start = base_t + _eval_movetext_num(t1_raw, 0.0, f"moveshadtrick:r{idx}:t1", row_ctx)
                win_end = base_t + _eval_movetext_num(t2_raw, def_dur, f"moveshadtrick:r{idx}:t2", row_ctx)
                win_span = win_end - win_start
                st_f = win_start + win_span * (pts[idx][2] / total_dist)
                et_f = win_start + win_span * (pts[idx + 1][2] / total_dist)
            else:
                st_f = base_t + _eval_movetext_num(t1_raw, 0.0, f"moveshadtrick:r{idx}:t1", row_ctx)
                et_f = base_t + _eval_movetext_num(t2_raw, def_dur, f"moveshadtrick:r{idx}:t2", row_ctx)

            acc_f = max(0.01, _eval_movetext_num(acc_raw or "1.0", 1.0, f"moveshadtrick:r{idx}:acc", row_ctx))
            px, py = pts[idx + 1][0], pts[idx + 1][1]
            merged_extra = _eval_movetext_extra_tags(ext_raw, wired_ext, row_ctx, f"moveshadtrick:r{idx}:extra")

            if abs(px - prev_x) > 1e-5 or abs(py - prev_y) > 1e-5 or merged_extra:
                segs.append((st_f, et_f, acc_f, px, py, merged_extra))
            prev_x, prev_y = px, py

        return _format_shadtrick_sequence(
            start_x, start_y, segs, tags=raw_tags, min_shad=ms_val, context=context
        )

    if mode_str == "trajectory":
        t1_f = _eval_movetext_num(t1, 0.0, "moveshadtrick:t1", context)
        t2_f = _eval_movetext_num(t2, def_dur, "moveshadtrick:t2", context) if t2 is not None else float(def_dur)
        acc_f = _eval_movetext_num(accel, 1.0, "moveshadtrick:accel", context)
        if acc_f <= 0.0:
            acc_f = 1.0

        traj_source = path_data
        if not traj_source or (isinstance(traj_source, str) and not traj_source.strip()):
            try:
                from infrastructure.font_vector_engine import FontVectorEngine
                traj_source = FontVectorEngine.from_context(context=context) or ""
            except Exception:
                traj_source = ""
            if not traj_source:
                traj_source = "m 0 0 l 100 0"

        pts = _resolve_movetext_path_data(
            traj_source, "path", path_sample_mode, sample_value, context, close_path=close_path
        )
        if not pts:
            pts = _resolve_movetext_path_data("m 0 0 l 100 0", "path", "step", "7.5", context)
        if str(path_sample_mode or "step").strip().lower() == "step" and len(pts) > 2:
            pts = _thin_step_points_to_frame_dur(
                pts,
                max(1.0, abs(t2_f - t1_f)),
                _get_video_frame_dur_ms(context),
                accel=acc_f,
            )

        start_x = pts[0][0] if pts else 0.0
        start_y = pts[0][1] if pts else 0.0
        segs = []
        if len(pts) > 1:
            num_segs = len(pts) - 1
            tot_time = max(1.0, t2_f - t1_f)
            total_dist = max(1e-6, pts[-1][2])
            for i in range(1, len(pts)):
                row_ctx = context.copy() if isinstance(context, dict) else {}
                row_ctx["sh_i"] = i
                row_ctx["sh_n"] = num_segs
                norm_d1 = (pts[i - 1][2] / total_dist) ** acc_f
                norm_d2 = (pts[i][2] / total_dist) ** acc_f
                st = float(int(round(t1_f + tot_time * norm_d1)))
                et = float(int(round(t1_f + tot_time * norm_d2)))
                segs.append((st, et, 1.0, pts[i][0], pts[i][1], ""))

        return _format_shadtrick_sequence(
            start_x, start_y, segs, tags=raw_tags, min_shad=ms_val, context=context
        )

    if mode_str == "jitter":
        t1_f = _eval_movetext_num(t1, 0.0, "moveshadtrick:t1", context)
        t2_f = _eval_movetext_num(t2, def_dur, "moveshadtrick:t2", context) if t2 is not None else float(def_dur)
        dx_f = _eval_movetext_num(dx, 10.0, "moveshadtrick:dx", context)
        dy_f = _eval_movetext_num(dy, 10.0, "moveshadtrick:dy", context)
        seed_i = int(round(_eval_movetext_num(seed, 0, "moveshadtrick:seed", context)))

        if seed_i != 0:
            rng = random.Random(seed_i)
        else:
            from domain.nodes.math_nodes import _get_callsite_id
            rng = random.Random(str(_get_callsite_id({}, context)))

        origin_x = ms_val if ms_val > 0.0 else 0.0
        origin_y = ms_val if ms_val > 0.0 else 0.0

        steps_meta = []
        cur_t = t1_f
        end_t = max(t1_f + 1.0, t2_f)
        safety_max = 500
        idx = 0
        while cur_t < end_t - 1e-6 and idx < safety_max:
            step_ctx = context.copy() if isinstance(context, dict) else {}
            step_ctx["sh_i"] = idx + 1
            step_ctx["sh_n"] = idx + 1
            step_dur = max(10.0, _eval_movetext_num(dur, 50.0, f"moveshadtrick:jitter:dur:{idx}", step_ctx))
            next_t = min(end_t, cur_t + step_dur)
            is_last = next_t >= end_t - 1e-6
            tx = origin_x if is_last else rng.uniform(-dx_f, dx_f)
            ty = origin_y if is_last else rng.uniform(-dy_f, dy_f)
            steps_meta.append((cur_t, next_t, tx, ty))
            cur_t = next_t
            idx += 1

        if not steps_meta:
            steps_meta.append((t1_f, end_t, origin_x, origin_y))

        num_segs = len(steps_meta)
        segs = []
        wired_ext = wired_tags_map.get(0, "")
        for s_idx, (st_f, et_f, tx, ty) in enumerate(steps_meta):
            row_ctx = context.copy() if isinstance(context, dict) else {}
            row_ctx["sh_i"] = s_idx + 1
            row_ctx["sh_n"] = num_segs
            step_acc = max(0.01, _eval_movetext_num(accel, 1.0, f"moveshadtrick:jitter:acc:{s_idx}", row_ctx))
            merged_extra = _eval_movetext_extra_tags(extra_tags, wired_ext, row_ctx, f"moveshadtrick:jitter:extra:{s_idx}")
            segs.append((st_f, et_f, step_acc, tx, ty, merged_extra))

        return _format_shadtrick_sequence(
            origin_x, origin_y, segs, tags=raw_tags, min_shad=ms_val, context=context
        )

    return ""
# ==============================================================================

def _get_context_style_ref(context):
    """Safely retrieves the active style reference object from the DAG execution context.

    Inspects active unit styleref, line styleref, or top-level style objects in the context.

    Args:
        context (dict, optional): Active DAG execution context.

    Returns:
        StyleRef | dict | None: Active style reference or None if unresolvable.
    """
    if not isinstance(context, dict):
        return None
    unit = context.get('active_unit')
    line = context.get('active_line') or context.get('line')
    styleref = None
    if unit and hasattr(unit, 'styleref') and getattr(unit, 'styleref', None):
        styleref = getattr(unit, 'styleref')
    elif line and hasattr(line, 'styleref') and getattr(line, 'styleref', None):
        styleref = getattr(line, 'styleref')
    elif 'styleref' in context:
        styleref = context.get('styleref')
    elif 'style' in context:
        styleref = context.get('style')
    return styleref


def _format_clean_scalar(val):
    """Formats a numeric scalar cleanly without trailing decimal zeros.

    Args:
        val (int | float | str): Input numeric value.

    Returns:
        str: Clean string representation (e.g. '100' instead of '100.0').
    """
    try:
        f = float(val)
        if f.is_integer():
            return str(int(f))
        return f"{round(f, 2):.2f}".rstrip('0').rstrip('.')
    except:
        return str(val)


def _clean_ass_hex_color(val):
    """Normalises an arbitrary colour input into canonical 6-digit ASS format '&HBBGGRR&'.

    Args:
        val (str): Raw colour string, ASS hex, or CSS hex.

    Returns:
        str: Canonical uppercase ASS colour string '&HBBGGRR&'.
    """
    c = str(val).strip().upper()
    clean = c.replace("&H", "").replace("&", "").strip()
    if len(clean) == 8:
        clean = clean[2:8]
    elif len(clean) == 6:
        pass
    else:
        r, g, b = parse_color_to_rgb(c)
        return f"&H{b:02X}{g:02X}{r:02X}&"
    return f"&H{clean}&"


def _invert_single_tag(tag_name, tag_val, styleref=None):
    """Inverts an individual ASS tag according to its algebraic transformation rules.

    Transformation rules:
        - Colours (\\c, \\1c, \\2c, \\3c, \\4c): Bitwise negative RGB (255-R, 255-G, 255-B).
        - Alpha channels (\\alpha, \\1a, \\2a, \\3a, \\4a): Hex complement (255 - alpha).
        - Rotations and shears (\\frz, \\frx, \\fry, \\fax, \\fay, \\fsp, \\xshad, \\yshad): Algebraic sign negation (-x).
        - Borders, blur, and scalar shadow (\\bord, \\blur, \\be, \\shad): Reset to zero.
        - Scaling factors (\\fscx, \\fscy): Reversion to style baseline scale or 100%.
        - Clip masks (\\clip <-> \\iclip): Logical inversion between positive and negative clips.

    Args:
        tag_name (str): The ASS tag identifier (e.g. '\\frz', '\\1c', '\\clip').
        tag_val (str): The current tag argument string.
        styleref (StyleRef, optional): Baseline style reference for scale and color queries.

    Returns:
        str: Algebrically inverted ASS tag string.
    """
    tn = tag_name.lower()
    tv = str(tag_val).strip()

    # Colors (\c, \1c, \2c, \3c, \4c) -> Negative RGB (255-R, 255-G, 255-B)
    if tn in (r"\c", r"\1c", r"\2c", r"\3c", r"\4c"):
        r, g, b = parse_color_to_rgb(tv)
        inv_r, inv_g, inv_b = 255 - r, 255 - g, 255 - b
        return f"{tag_name}{rgb_to_ass_color(inv_r, inv_g, inv_b)}"

    # Alphas (\alpha, \1a, \2a, \3a, \4a) -> Hex complement (255 - alpha)
    elif tn in (r"\alpha", r"\1a", r"\2a", r"\3a", r"\4a"):
        clean_hex = tv.replace("&H", "").replace("&h", "").replace("&", "").strip()
        try:
            alpha_int = int(clean_hex, 16) if clean_hex else 0
        except:
            try:
                alpha_int = int(float(tv))
            except:
                alpha_int = 0
        inv_alpha = max(0, min(255, 255 - alpha_int))
        return f"{tag_name}&H{inv_alpha:02X}&"

    # Rotations, shear, spacing, and directional shadow -> Algebraic sign inversion
    elif tn in (r"\frz", r"\frx", r"\fry", r"\fr", r"\fax", r"\fay", r"\fsp", r"\xshad", r"\yshad"):
        try:
            num = float(tv)
            inv_num = -num
            return f"{tag_name}{_format_clean_scalar(inv_num)}"
        except:
            return f"{tag_name}{tv}"

    # Borders, blur, and scalar shadow -> Reset to 0
    elif tn in (r"\bord", r"\xbord", r"\ybord", r"\blur", r"\be", r"\shad"):
        return f"{tag_name}0"

    # Scales (\fscx, \fscy) -> Style scale or 100
    elif tn in (r"\fscx", r"\fscy"):
        def_sc = 100.0
        if styleref:
            if tn == r"\fscx":
                def_sc = float(getattr(styleref, 'scale_x', getattr(styleref, 'ScaleX', 100.0)))
            else:
                def_sc = float(getattr(styleref, 'scale_y', getattr(styleref, 'ScaleY', 100.0)))
        return f"{tag_name}{_format_clean_scalar(def_sc)}"

    # Clip masks (\clip <-> \iclip)
    elif tn == r"\clip":
        return f"\\iclip{tv}"
    elif tn == r"\iclip":
        return f"\\clip{tv}"

    return f"{tag_name}{tv}"


def _invert_ass_tags(tag_str, styleref=None):
    """Recursively inverts an ASS tag string, including nested \\t(...) animation blocks.

    Args:
        tag_str (str): Input ASS override tags string.
        styleref (StyleRef, optional): Active style reference for baseline queries.

    Returns:
        str: Transformed string where each constituent tag is algebraically inverted.
    """
    if not tag_str:
        return ""
    str_val = str(tag_str)

    # 1. Process \t(...) blocks
    def _invert_t_block(match):
        inner = match.group(0)
        t_body = inner[3:-1]  # Strip \t( and )
        parts = t_body.split("\\", 1)
        if len(parts) == 2:
            time_part = parts[0]
            tags_part = "\\" + parts[1]
            inv_inner_tags = _invert_ass_tags(tags_part, styleref=styleref)
            return f"\\t({time_part}{inv_inner_tags})"
        return inner

    t_pattern = re.compile(r'\\t\([^)]*\)')
    t_blocks = []
    def _save_t(m):
        t_blocks.append(_invert_t_block(m))
        return f"__T_BLOCK_{len(t_blocks)-1}__"

    str_no_t = t_pattern.sub(_save_t, str_val)

    # 2. Process remaining atomic tags
    tag_regex = re.compile(r'(\\[0-9]*[a-zA-Z]+)(\([^)]*\)|-?[0-9&]+[0-9a-zA-Z.&]*)?')

    def _replace_atomic_tag(m):
        t_name = m.group(1)
        t_val = m.group(2) or ""
        return _invert_single_tag(t_name, t_val, styleref=styleref)

    result = tag_regex.sub(_replace_atomic_tag, str_no_t)

    # 3. Restore \t blocks
    for idx, tb in enumerate(t_blocks):
        result = result.replace(f"__T_BLOCK_{idx}__", tb)

    return result


def _default_style_tags(tags_filter="", styleref=None):
    """Generates baseline style reset tags for filtered tags or the complete style specification.

    Constructs explicit override tags resetting font size, scales, spacing, border,
    shadow, colours, and alphas back to the style definition.

    Args:
        tags_filter (str, optional): Tag filter string or 'all' to generate full baseline reset.
        styleref (StyleRef, optional): Active style reference object.

    Returns:
        str: Formatted ASS tag string representing baseline resets.
    """
    c1 = getattr(styleref, 'color1', '&H00FFFFFF&') if styleref else '&H00FFFFFF&'
    c2 = getattr(styleref, 'color2', '&H000000FF&') if styleref else '&H000000FF&'
    c3 = getattr(styleref, 'color3', '&H00000000&') if styleref else '&H00000000&'
    c4 = getattr(styleref, 'color4', '&H00000000&') if styleref else '&H00000000&'

    c1_ass = _clean_ass_hex_color(c1)
    c2_ass = _clean_ass_hex_color(c2)
    c3_ass = _clean_ass_hex_color(c3)
    c4_ass = _clean_ass_hex_color(c4)

    a1 = getattr(styleref, 'alpha1', '&H00&') if styleref else '&H00&'
    a2 = getattr(styleref, 'alpha2', '&H00&') if styleref else '&H00&'
    a3 = getattr(styleref, 'alpha3', '&H00&') if styleref else '&H00&'
    a4 = getattr(styleref, 'alpha4', '&H00&') if styleref else '&H00&'

    a1_ass = f"&H{a1.replace('&H','').replace('&',''):>02}&" if str(a1).startswith('&H') else '&H00&'
    a2_ass = f"&H{a2.replace('&H','').replace('&',''):>02}&" if str(a2).startswith('&H') else '&H00&'
    a3_ass = f"&H{a3.replace('&H','').replace('&',''):>02}&" if str(a3).startswith('&H') else '&H00&'
    a4_ass = f"&H{a4.replace('&H','').replace('&',''):>02}&" if str(a4).startswith('&H') else '&H00&'

    fs = _format_clean_scalar(getattr(styleref, 'fontsize', 40.0) if styleref else 40.0)
    scx = _format_clean_scalar(getattr(styleref, 'scale_x', 100.0) if styleref else 100.0)
    scy = _format_clean_scalar(getattr(styleref, 'scale_y', 100.0) if styleref else 100.0)
    fsp = _format_clean_scalar(getattr(styleref, 'spacing', 0.0) if styleref else 0.0)
    bord = _format_clean_scalar(getattr(styleref, 'outline', 2.0) if styleref else 2.0)
    shad = _format_clean_scalar(getattr(styleref, 'shadow', 0.0) if styleref else 0.0)
    angle = _format_clean_scalar(getattr(styleref, 'angle', 0.0) if styleref else 0.0)

    defaults_map = {
        r"\1c": f"\\1c{c1_ass}",
        r"\2c": f"\\2c{c2_ass}",
        r"\3c": f"\\3c{c3_ass}",
        r"\4c": f"\\4c{c4_ass}",
        r"\c": f"\\1c{c1_ass}",
        r"\1a": f"\\1a{a1_ass}",
        r"\2a": f"\\2a{a2_ass}",
        r"\3a": f"\\3a{a3_ass}",
        r"\4a": f"\\4a{a4_ass}",
        r"\alpha": r"\alpha&H00&",
        r"\fs": f"\\fs{fs}",
        r"\fscx": f"\\fscx{scx}",
        r"\fscy": f"\\fscy{scy}",
        r"\fsp": f"\\fsp{fsp}",
        r"\bord": f"\\bord{bord}",
        r"\xbord": f"\\xbord{bord}",
        r"\ybord": f"\\ybord{bord}",
        r"\shad": f"\\shad{shad}",
        r"\xshad": f"\\xshad{shad}",
        r"\yshad": f"\\yshad{shad}",
        r"\frz": f"\\frz{angle}",
        r"\fr": f"\\fr{angle}",
        r"\frx": r"\frx0",
        r"\fry": r"\fry0",
        r"\fax": r"\fax0",
        r"\fay": r"\fay0",
        r"\blur": r"\blur0",
        r"\be": r"\be0",
    }

    tf = str(tags_filter or "").strip()
    if not tf or tf.lower() == "all" or tf.lower() == "todo":
        return (
            f"\\1c{c1_ass}\\2c{c2_ass}\\3c{c3_ass}\\4c{c4_ass}"
            f"\\1a{a1_ass}\\2a{a2_ass}\\3a{a3_ass}\\4a{a4_ass}\\alpha&H00&"
            f"\\fscx{scx}\\fscy{scy}\\fs{fs}\\fsp{fsp}"
            f"\\bord{bord}\\shad{shad}\\frz{angle}\\frx0\\fry0\\fax0\\fay0\\blur0\\be0"
        )

    # Identifies which tags are present in tags_filter
    found_resets = []
    seen = set()
    tag_regex = re.compile(r'(\\[0-9]*[a-zA-Z]+)')
    for match in tag_regex.finditer(tf):
        tn = match.group(1).lower()
        if tn in defaults_map and tn not in seen:
            seen.add(tn)
            found_resets.append(defaults_map[tn])

    if not found_resets:
        return defaults_map.get(r"\1c", "")
    return "".join(found_resets)


def _get_kwarg(kwargs, *keys, default=""):
    """Extracts the first non-empty value from kwargs matching the given candidate keys.

    Args:
        kwargs (dict): Arguments dictionary.
        *keys: Candidate key names in order of preference.
        default (str, optional): Fallback value. Defaults to ''.

    Returns:
        str: Found string value or default.
    """
    for k in keys:
        if k in kwargs and kwargs[k] is not None and str(kwargs[k]).strip() != "":
            return str(kwargs[k]).strip()
    return default


def _extract_tag_value(tag_str, target_tag):
    """Extracts clean string, numeric, and full literal representation of a target tag.

    Args:
        tag_str (str): Source ASS override tag string.
        target_tag (str): Target tag identifier (e.g. 'frz', '1c', 'pos').

    Returns:
        tuple[str, float, str]: Triple containing (clean_string_val, numeric_scalar_val, full_literal_tag).
    """
    if not tag_str or not target_tag:
        return "", 0.0, ""

    tt = str(target_tag).strip().lstrip('\\').strip()
    if not tt:
        return "", 0.0, ""

    # Handle standard ASS aliases (\c <-> \1c, \fr <-> \frz)
    if tt in ("c", "1c"):
        pattern_str = r'\\(?:1c|c)(?![a-zA-Z])(\([^)]*\)|-?[0-9&]+[0-9a-zA-Z.&]*)?'
    elif tt in ("fr", "frz"):
        pattern_str = r'\\(?:frz|fr)(?![xya-zA-Z])(\([^)]*\)|-?[0-9&]+[0-9a-zA-Z.&]*)?'
    else:
        escaped_target = re.escape("\\" + tt)
        pattern_str = rf'{escaped_target}(\([^)]*\)|-?[0-9&]+[0-9a-zA-Z.&]*)?'

    pattern = re.compile(pattern_str, re.IGNORECASE)
    matches = list(pattern.finditer(str(tag_str)))

    if not matches:
        return "", 0.0, ""

    last_match = matches[-1]
    raw_val = last_match.group(1) or ""
    full_tag = last_match.group(0)

    # Extract clean value
    clean_val = raw_val.strip()
    if clean_val.startswith("(") and clean_val.endswith(")"):
        clean_val = clean_val[1:-1].strip()

    num_val = 0.0
    # Attempt numeric conversion
    if clean_val.startswith("&H") or clean_val.startswith("&h"):
        hex_clean = clean_val.replace("&H", "").replace("&h", "").replace("&", "").strip()
        if len(hex_clean) <= 2:
            try:
                num_val = float(int(hex_clean, 16))
            except:
                num_val = 0.0
        else:
            num_val = 0.0
    else:
        try:
            if "," in clean_val:
                first_part = clean_val.split(",")[0].strip()
                num_val = float(first_part)
            else:
                num_val = float(clean_val)
        except:
            num_val = 0.0

    return clean_val, num_val, full_tag


def eval_tag_manipulator_node(context=None, *args, **kwargs):
    """Evaluates the master Tag Manipulator node across Invert, Reset, and Extractor modes.

    Modes ('mode'):
        - 'Invert': Algebraically inverts signs, negative colours, and complementary alphas.
        - 'Reset': Emits baseline style reset tags to restore un-animated typography.
        - 'Extractor': Inspects input tags to extract numeric or text values of a target tag.

    Args:
        context (dict, optional): Active DAG execution context.
        *args: Positional node arguments.
        **kwargs: Keyword arguments containing 'mode', 'tags', 'target_tag', etc.

    Returns:
        str | float: Inverted tags string, reset tags, or extracted scalar/string value.
    """
    if len(args) > 0 and isinstance(args[0], dict) and context is None:
        context = args[0]

    raw_mode = _get_kwarg(kwargs, "mode", "modo", default="Invert").lower()
    raw_tags = _get_kwarg(kwargs, "Tags In", "tags_in", "tags", "in_0", "0", "in", default="")
    if raw_tags and context:
        from domain.property_schema import resolve_property_value
        raw_tags = str(resolve_property_value("Functions/Tag Manipulator", "tags", raw_tags, context))
    target_tag = _get_kwarg(kwargs, "Target Tag", "target_tag", "target", "tag", "in_1", "1", default="frz")
    output_slot_index = int(kwargs.get("output_slot_index", 0))

    styleref = _get_context_style_ref(context)

    if raw_mode in ("invert", "inverso", "inv", "negative", "negativo"):
        inverted = _invert_ass_tags(raw_tags, styleref=styleref)
        return inverted

    elif raw_mode in ("reset", "default", "restablecer", "estilo", "style"):
        reset_tags = _default_style_tags(tags_filter=raw_tags, styleref=styleref)
        return reset_tags

    elif raw_mode in ("extractor", "extract", "extraer", "inspect", "inspector"):
        str_val, num_val, full_tag = _extract_tag_value(raw_tags, target_tag)
        if output_slot_index == 1:
            return num_val
        elif output_slot_index == 2:
            return full_tag
        return str_val

    # Modo Invert por defecto
    return _invert_ass_tags(raw_tags, styleref=styleref)


def resolve_animation_frames_list(frames="", context=None):
    """Parses and resolves a raw frame sequence input into a list of ASSdraw vector shape strings.

    Supports Python lists/tuples, Lua tables, JSON arrays, delimited strings (newline,
    semicolon, comma), preset shape identifiers (via `resolve_shape_value`), raw ASSdraw
    vector paths (`m ...`), contextual variables/attributes (`syl.text`, `line.text`, etc.),
    and typographic glyphs converted to outlines via `FontVectorEngine`.

    Args:
        frames (Union[str, list, tuple, dict]): Raw frame sequence specification.
        context (dict, optional): Active execution or preview context.

    Returns:
        list[str]: Non-empty list of resolved ASSdraw vector shape strings.
    """
    from infrastructure.font_vector_engine import FontVectorEngine
    from domain.nodes.shape_nodes import resolve_shape_value

    ctx = context if isinstance(context, dict) else {}
    raw_input = frames if frames is not None else ""

    _SENTINEL = object()

    def _eval_frame_var_or_expr(cand_val, eval_ctx):
        if not isinstance(cand_val, str):
            return cand_val
        cand_str = cand_val.strip()
        if not cand_str:
            return _SENTINEL

        # 1. Direct dictionary / context key check
        if isinstance(eval_ctx, dict) and cand_str in eval_ctx:
            return eval_ctx[cand_str]

        # 2. Quick skip for obvious non-variable strings (raw ASSdraw paths, shape presets)
        if cand_str.startswith("m ") or cand_str.startswith("m-") or cand_str.startswith("m0"):
            return _SENTINEL
        if cand_str.lower().startswith("shape."):
            return _SENTINEL

        # 3. Evaluate expression/variable using string_evaluator
        try:
            from domain.string_evaluator import eval_python_expr
            res = eval_python_expr(cand_str, eval_ctx, default=_SENTINEL)
            if res is not _SENTINEL:
                return res
        except Exception:
            pass

        return _SENTINEL

    if isinstance(raw_input, str):
        s_candidate = raw_input.strip()
        # Lua array syntax {"item1", "item2"} or JSON array ["item1", "item2"] should be parsed as array directly, not evaluated as a Python set expression
        is_lua_array = s_candidate.startswith("{") and s_candidate.endswith("}") and ":" not in s_candidate
        is_json_array = s_candidate.startswith("[") and s_candidate.endswith("]")
        if not (is_lua_array or is_json_array):
            evaluated_top = _eval_frame_var_or_expr(s_candidate, ctx)
            if evaluated_top is not _SENTINEL:
                raw_input = evaluated_top

    if hasattr(raw_input, "text_stripped") and getattr(raw_input, "text_stripped"):
        raw_input = raw_input.text_stripped
    elif hasattr(raw_input, "text") and getattr(raw_input, "text"):
        raw_input = raw_input.text

    raw_items = []
    if isinstance(raw_input, (list, tuple)):
        raw_items = list(raw_input)
    elif hasattr(raw_input, "values") and callable(getattr(raw_input, "values")):
        try:
            raw_items = list(raw_input.values())
        except Exception:
            raw_items = [v for k, v in getattr(raw_input, "items")()]
    elif hasattr(raw_input, "__iter__") and not isinstance(raw_input, (str, bytes)):
        try:
            raw_items = [raw_input[k] for k in raw_input]
        except Exception:
            raw_items = list(raw_input)
    elif isinstance(raw_input, str):
        s = raw_input.strip()
        if not s:
            unit = ctx.get("active_unit") or ctx.get("syl") or ctx.get("char") or ctx.get("word")
            txt = getattr(unit, "text_stripped", getattr(unit, "text", "")) if unit else ""
            if not txt:
                line = ctx.get("active_line") or ctx.get("line")
                txt = getattr(line, "text_stripped", getattr(line, "text", "")) if line else ""
            s = txt if txt else "circle"

        if (s.startswith("[") and s.endswith("]")) or (s.startswith("{") and s.endswith("}")):
            try:
                import json
                json_str = s
                if json_str.startswith("{") and json_str.endswith("}"):
                    json_str = "[" + json_str[1:-1] + "]"
                parsed = json.loads(json_str)
                if isinstance(parsed, list):
                    raw_items = parsed
                else:
                    raw_items = [parsed]
            except Exception:
                inner = s[1:-1].strip()
                raw_items = [x.strip().strip('"').strip("'") for x in re.split(r"[,;\n]+", inner) if x.strip()]
        elif "\n" in s:
            raw_items = [x.strip().rstrip(",") for x in s.split("\n") if x.strip().rstrip(",")]
        elif ";" in s:
            raw_items = [x.strip() for x in s.split(";") if x.strip()]
        elif "," in s:
            raw_items = [x.strip() for x in s.split(",") if x.strip()]
        else:
            raw_items = [s]
    else:
        raw_items = [str(raw_input)]

    processed_shapes = []
    for item in raw_items:
        if item is None:
            continue
        item_val = item
        if isinstance(item, str):
            item_cand = item.strip()
            evaluated_item = _eval_frame_var_or_expr(item_cand, ctx)
            if evaluated_item is not _SENTINEL:
                item_val = evaluated_item

        sub_items = list(item_val) if isinstance(item_val, (list, tuple)) else [item_val]
        for sub_item in sub_items:
            if sub_item is None:
                continue
            if hasattr(sub_item, "text_stripped") and getattr(sub_item, "text_stripped"):
                sub_item = sub_item.text_stripped
            elif hasattr(sub_item, "text") and getattr(sub_item, "text"):
                sub_item = sub_item.text
            elif isinstance(sub_item, dict) and "text_stripped" in sub_item:
                sub_item = sub_item["text_stripped"]
            elif isinstance(sub_item, dict) and "text" in sub_item:
                sub_item = sub_item["text"]

            item_str = str(sub_item).strip()
            if not item_str:
                continue
            # Strip leading ASS override tag blocks if a tagged shape was passed
            if item_str.startswith("{") and "}" in item_str:
                stripped_after_tags = re.sub(r"^(\{[^}]*\})+", "", item_str).strip()
                if stripped_after_tags.startswith("m ") or stripped_after_tags.startswith("m-") or stripped_after_tags.startswith("m0"):
                    item_str = stripped_after_tags

            shp = resolve_shape_value(item_str, ctx)
            if shp and (shp.startswith("m ") or shp.startswith("m-") or shp.startswith("m0")):
                processed_shapes.append(shp)
            else:
                vec = FontVectorEngine.from_context(text=item_str, context=ctx)
                if vec and vec.strip():
                    processed_shapes.append(vec.strip())
                else:
                    processed_shapes.append(shp if shp else item_str)

    if not processed_shapes:
        processed_shapes = [
            resolve_shape_value("shape.circle", ctx)
            or "m 50 0 b 22 0 0 22 0 50 b 0 78 22 100 50 100 b 78 100 100 78 100 50 b 100 22 78 0 50 0 "
        ]

    return processed_shapes


def map_animation_step_to_frame_index(step_idx_zero_based, num_frames, order="sequential", seed_base=0):
    """Maps a 0-based animation step index to a 0-based frame index according to `order`.

    Args:
        step_idx_zero_based (int): Non-negative step counter (0, 1, 2, ...).
        num_frames (int): Total number of unique frames in the sequence.
        order (str): Playback sequence order ('sequential', 'reverse', 'pingpong', 'random').
        seed_base (int, optional): Deterministic seed offset for 'random' order.

    Returns:
        int: Resolved 0-based frame index in `[0, num_frames - 1]`.
    """
    if num_frames <= 1:
        return 0
    step_i = max(0, int(step_idx_zero_based))
    ord_mode = str(order or "sequential").strip().lower()
    if ord_mode == "reverse":
        return (num_frames - 1) - (step_i % num_frames)
    elif ord_mode == "pingpong":
        period = 2 * num_frames - 2
        if period <= 0:
            return 0
        pos = step_i % period
        return pos if pos < num_frames else period - pos
    elif ord_mode == "random":
        rng = random.Random(int(seed_base) * 10007 + step_i * 7919 + num_frames * 31)
        return rng.randint(0, num_frames - 1)
    return step_i % num_frames


def normalize_animation_frames(frames_list, anchor="relative"):
    """Normalises an animation frame sequence using a common global bounding box.

    Preserves frame-to-frame translation, trajectory delta, and scale variations.

    Args:
        frames_list (list[str]): List of ASSDraw drawing strings.
        anchor (str): Normalisation anchor mode ('relative', 'center', 'origin').

    Returns:
        list[str]: Normalised ASSDraw drawing strings.
    """
    if not frames_list or not isinstance(frames_list, list):
        return frames_list
    anchor_mode = str(anchor or "relative").strip().lower()
    if anchor_mode in ("relative", "none", "raw", "0"):
        return frames_list

    from domain.clipper_engine import ClipperEngine

    bboxes = []
    for shp in frames_list:
        if shp and isinstance(shp, str) and shp.strip():
            cnt = ClipperEngine.parse_assdraw(shp)
            if cnt:
                bx = ClipperEngine.get_bbox(cnt)
                bboxes.append(bx)

    if not bboxes:
        return frames_list

    g_min_x = min(b[0] for b in bboxes)
    g_min_y = min(b[1] for b in bboxes)
    g_max_x = max(b[2] for b in bboxes)
    g_max_y = max(b[3] for b in bboxes)
    g_cx = (g_min_x + g_max_x) * 0.5
    g_cy = (g_min_y + g_max_y) * 0.5

    if anchor_mode in ("center", "5", "centro"):
        dx = -g_cx
        dy = -g_cy
    elif anchor_mode in ("origin", "7", "origen", "topleft"):
        dx = -g_min_x
        dy = -g_min_y
    else:
        return frames_list

    if abs(dx) < 0.0001 and abs(dy) < 0.0001:
        return frames_list

    normalized = []
    for shp in frames_list:
        if shp and isinstance(shp, str) and shp.strip():
            shifted = ClipperEngine.translate_shape(shp, dx, dy)
            normalized.append(shifted)
        else:
            normalized.append(shp)
    return normalized


def node_animation(
    context=None,
    frames="",
    step_ms=41.7,
    start_time="",
    end_time="",
    mode="fbf",
    alpha_tag=r"\alpha",
    order="sequential",
    output_slot_index=0,
    anchor="relative",
    base="0",
    **kwargs
):
    """Animation node supporting Frame-by-Frame (fbf) and Synchronised Alpha Transformation (alpha) modes.

    Accepts lists, Lua tables, JSON arrays, or delimited strings of vector shapes
    or typographic glyphs (converted to vector outlines via FontVectorEngine).
    Exposes canonical loop cycle registration and context injection (an_i, an_n,
    an_max, an_loop_count, anim_step_ms) and returns appropriate outputs per slot and mode:

    Modes:
    1. 'fbf' (Frame-by-Frame):
       - Slot 0: Active frame vector shape (with \\an7 alignment prefix if absent).
       - Slot 1: Active 1-based frame index number.
       - Slot 2: Full list of processed vector shape frames.
    2. 'alpha' (Synchronised Transparency Transform):
       - Generates cyclical stroboscopic \\t(...) blocks toggling between opaque (&H00&)
         and transparent (&HFF&) states across the timeline using the target `alpha_tag`.
       - Slot 0: Composite shape tagged with inline visibility transforms: {\\an7...\\p1}m...
       - Slot 1: ASS visibility override tags alone.
       - Slot 2: Active frame index.
       - Slot 3: Full list of processed vector shape frames.

    Args:
        context (dict, optional): Active DAG execution context.
        frames (Union[str, list, tuple, dict]): Frame sequence input.
        step_ms (Union[float, str]): Duration per frame in milliseconds. Defaults to 41.7 (24 FPS).
        start_time (Union[float, str]): Custom animation start timestamp. Defaults to effect_st.
        end_time (Union[float, str]): Custom animation end timestamp. Defaults to effect_st + effect_dur.
        mode (str): Animation mode ('fbf' or 'alpha'). Defaults to 'fbf'.
        alpha_tag (str): Transparency tag to modulate in alpha mode ('\\alpha', '\\1a', etc.). Defaults to '\\alpha'.
        order (str): Frame playback sequence order ('sequential', 'reverse', 'pingpong', 'random'). Defaults to 'sequential'.
        output_slot_index (int): Output connector pin index (0 to 3). Defaults to 0.
        anchor (str): Sequence normalisation mode ('relative', 'center', 'origin'). Defaults to 'relative'.
        base (str): Base active alpha visibility value ('0' to '255', '&HXX&', or expression). Defaults to '0'.
        **kwargs: Additional parameters.

    Returns:
        Union[str, int, list]: Active shape string, ASS tag block, frame index, or frame list.
    """
    from domain.node_engine import _eval_num_expr

    ctx = context if isinstance(context, dict) else {}

    # 1. Parse and extract frames
    raw_input = frames if frames is not None and str(frames).strip() != "" else kwargs.get("shape", kwargs.get("shapes", kwargs.get("text", "")))
    processed_shapes = resolve_animation_frames_list(raw_input, ctx)
    eff_anchor = anchor if anchor is not None and str(anchor).strip() != "" else kwargs.get("anchor", "relative")
    processed_shapes = normalize_animation_frames(processed_shapes, anchor=eff_anchor)
    num_frames = len(processed_shapes)

    # Resolve timing
    try:
        f_dur = max(1.0, float(_eval_num_expr(step_ms, ctx, 41.7)))
    except Exception:
        f_dur = 41.7

    mode_str = str(mode or "fbf").strip().lower()
    is_alpha_mode = mode_str == "alpha"
    order_str = str(order or "sequential").strip().lower()

    unit = ctx.get("active_unit") or ctx.get("syl") or ctx.get("char") or ctx.get("word")
    line = ctx.get("active_line") or ctx.get("line")

    # Use effect-calculated timing from Output / fx context
    eff_st = float(ctx.get("effect_st", ctx.get("fx_start_time", ctx.get("fx_st", ctx.get("start_time", getattr(unit, "start_time", getattr(line, "start_time", 0.0)))))))
    eff_et = float(ctx.get("effect_et", ctx.get("fx_end_time", ctx.get("fx_et", ctx.get("end_time", getattr(unit, "end_time", getattr(line, "end_time", 0.0)))))))
    eff_dur = float(ctx.get("effect_dur", ctx.get("fx_dur", ctx.get("dur", ctx.get("duration", eff_et - eff_st)))))
    if eff_dur <= 0:
        eff_dur = max(eff_et - eff_st, float(num_frames * f_dur))

    st_raw = start_time if start_time is not None and str(start_time).strip() != "" else kwargs.get("st", "")
    et_raw = end_time if end_time is not None and str(end_time).strip() != "" else kwargs.get("et", "")

    st_raw_clean = str(st_raw).strip().lower()
    et_raw_clean = str(et_raw).strip().lower()

    # Start time: local 0 means eff_st (relative to the effect calculated by Output)
    if st_raw_clean in ["", "0", "0.0", "start_time", "st", "effect_st", "fx_st", "fx_start_time", "fx.start_time", "fx.st"]:
        st_val = eff_st
    else:
        try:
            val = float(_eval_num_expr(st_raw, ctx, 0.0))
            if 0.0 < val <= eff_dur and (eff_st > 0 and val < eff_st):
                st_val = eff_st + val
            elif val < 0.0:
                st_val = eff_st + val
            else:
                st_val = val
        except Exception:
            st_val = eff_st

    # End time: local fx.dur means eff_st + eff_dur (relative to the effect calculated by Output)
    if et_raw_clean in ["", "fx.dur", "dur", "duration", "effect_dur", "fx_dur", "end_time", "et", "effect_et", "fx_et", "fx_end_time", "fx.end_time", "fx.et"]:
        et_val = eff_st + eff_dur
    else:
        try:
            val = float(_eval_num_expr(et_raw, ctx, eff_dur))
            if 0.0 < val <= eff_dur and (eff_st > 0 and val < eff_st):
                et_val = eff_st + val
            elif val <= st_val and 0.0 < val:
                et_val = eff_st + val
            else:
                et_val = val
        except Exception:
            et_val = eff_st + eff_dur

    dur = max(f_dur, et_val - st_val)
    total_frames = max(1, int(math.ceil(dur / f_dur)))

    # 2. Register loop counts in context
    if isinstance(context, dict):
        context["an_n"] = num_frames
        context["an_max"] = num_frames
        context["anim_base_st"] = st_val
        context["anim_base_et"] = et_val
        context["an_total_cycles"] = total_frames
        if not is_alpha_mode:
            context["an_loop_count"] = total_frames
            context["anim_step_ms"] = f_dur
        else:
            context["an_loop_count"] = num_frames
            context.pop("anim_step_ms", None)

    # 3. Resolve current iterator index strictly from an_i (zero fallbacks, no j)
    try:
        cur_idx = int(float(ctx.get("an_i", 1)))
    except Exception:
        cur_idx = 1

    seed_base = int(getattr(unit, "i", getattr(line, "i", 0)) or 0)
    if not is_alpha_mode:
        active_frame_idx = map_animation_step_to_frame_index(cur_idx - 1, num_frames, order_str, seed_base)
    else:
        active_frame_idx = (cur_idx - 1) % num_frames

    current_shape = processed_shapes[active_frame_idx]
    current_frame_num = active_frame_idx + 1

    if isinstance(context, dict):
        context["an_i"] = current_frame_num

    # 4. Handle output slots per mode
    output_slot = int(output_slot_index or 0)

    if not is_alpha_mode:
        # FBF Mode
        # Slot 0: Shape
        # Slot 1: Frame number (1-based)
        # Slot 2: Frames List
        if output_slot == 1:
            return current_frame_num
        elif output_slot == 2:
            return processed_shapes
        return current_shape

    else:
        # Alpha Transformation Mode
        from domain.string_evaluator import _format_ass_alpha

        raw_base = base if base is not None and str(base).strip() != "" else kwargs.get("base", kwargs.get("base_alpha", "0"))
        base_a_val = "&H00&"
        if raw_base is not None and str(raw_base).strip() != "":
            try:
                num_eval = _eval_num_expr(raw_base, ctx, None)
                if num_eval is not None:
                    base_a_val = _format_ass_alpha(num_eval)
                else:
                    base_a_val = _format_ass_alpha(raw_base)
            except Exception:
                base_a_val = _format_ass_alpha(raw_base)

        raw_tag = str(alpha_tag or r"\alpha").strip()
        if not raw_tag.startswith("\\"):
            raw_tag = "\\" + raw_tag
        if not (re.match(r"^\\[1-4]+a$", raw_tag) or raw_tag.lower() == r"\alpha"):
            raw_tag = r"\alpha"

        tag_prefix = raw_tag
        tag_fx_parts = [r"\an7", f"{tag_prefix}&HFF&"]

        for step_k in range(total_frames):
            mapped_idx = map_animation_step_to_frame_index(step_k, num_frames, order_str, seed_base)
            if mapped_idx != active_frame_idx:
                continue
            t1_f = f_dur * step_k
            if t1_f >= dur:
                break
            t2_f = t1_f + 1.0
            t3_f = f_dur * (step_k + 1)
            t4_f = t3_f + 1.0

            t1 = int(t1_f) if t1_f.is_integer() else round(t1_f, 2)
            t2 = int(t2_f) if t2_f.is_integer() else round(t2_f, 2)
            t3 = int(t3_f) if t3_f.is_integer() else round(t3_f, 2)
            t4 = int(t4_f) if t4_f.is_integer() else round(t4_f, 2)

            last_a = f"{tag_prefix}{base_a_val}" if t2_f >= dur else f"{tag_prefix}&HFF&"
            t_end_hide_f = min(dur, t4_f)
            t_end_hide = int(t_end_hide_f) if t_end_hide_f.is_integer() else round(t_end_hide_f, 2)

            tag_fx_parts.append(f"\\t({t1},{t2},{tag_prefix}{base_a_val})\\t({t3},{t_end_hide},{last_a})")

        tag_fx = "".join(tag_fx_parts)
        shape_with_tags = f"{{{tag_fx}\\p1}}{current_shape}"

        # Slot 0: Shape with Tags
        # Slot 1: Tags alone
        # Slot 2: Frame number
        # Slot 3: Frames List
        if output_slot == 1:
            return tag_fx
        elif output_slot == 2:
            return current_frame_num
        elif output_slot == 3:
            return processed_shapes
        return shape_with_tags


from domain.decorators import pyxis_node, NODE_REGISTRY

@pyxis_node("Functions", "Move by Tags", [])
def MoveTagNode(context=None, *args, **kwargs):
    """Bridge node wrapper for Functions/Move by Tags registration.

    Forwarding gateway to `move_tag_node` for spatial kinetic motion,
    arc-length parameterised trajectory tracking, and stochastic jitter displacement.

    Args:
        context (Optional[Dict[str, Any]]): Active DAG execution context.
        *args: Variable positional arguments forwarded to `move_tag_node`.
        **kwargs: Configuration dictionary containing trajectory parameters.

    Returns:
        str: Continuous ASS override tag sequence modulating position and scale over time.
    """
    return move_tag_node(context=context, *args, **kwargs)

NODE_REGISTRY["Functions/Move by Tags"] = MoveTagNode

@pyxis_node("Functions", "Tag Manipulator", ["Tags In"])
def TagManipulatorNode(context=None, *args, **kwargs):
    """Bridge node wrapper for the Tag Manipulator node registry.

    Dispatches input ASS override tags and configuration parameters to
    `eval_tag_manipulator_node` for algebraic inversion, typographic style
    reset, or tag property extraction.

    Args:
        context (Optional[Dict[str, Any]]): DAG execution state and variables.
        *args: Variable positional arguments forwarded to evaluator.
        **kwargs: Configuration dictionary containing mode, tags, and parameters.

    Returns:
        Union[str, float, int]: Processed ASS tag string or extracted scalar value.
    """
    return eval_tag_manipulator_node(context=context, *args, **kwargs)

NODE_REGISTRY["Functions/Tag Manipulator"] = TagManipulatorNode
NODE_REGISTRY["Tag Manipulator"] = TagManipulatorNode

@pyxis_node("Functions", "Animation", ["Shape list", "Step ms", "Start Time", "End Time"])
def AnimationNode(context=None, *args, **kwargs):
    """Bridge node wrapper for Functions/Animation registration.

    Forwarding gateway to `node_animation` for cyclic frame-by-frame (FBF) vector animation
    and synchronised stroboscopic alpha transparency modulation.

    Args:
        context (Optional[Dict[str, Any]]): Active DAG execution context.
        *args: Variable positional arguments forwarded to `node_animation`.
        **kwargs: Configuration dictionary containing animation parameters and timing.

    Returns:
        Union[str, int, list]: Active shape string, ASS tag block, frame index, or frame list.
    """
    return node_animation(context=context, *args, **kwargs)

NODE_REGISTRY["Functions/Animation"] = AnimationNode
NODE_REGISTRY["Animation"] = AnimationNode







