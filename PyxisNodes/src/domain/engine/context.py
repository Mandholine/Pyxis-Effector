# -*- coding: utf-8 -*-
"""Execution context, variable resolution, and expression evaluation helpers."""

from __future__ import annotations

import functools
import re
from collections import OrderedDict
from typing import Any, Dict, Optional

_CLEAN_KEY_TRANS = str.maketrans(
    {
        "ñ": "n",
        "º": "",
        "°": "",
        "(": "",
        ")": "",
        ",": "",
        "[": "",
        "]": "",
        "\\": "",
        "/": "_",
        "-": "_",
        ".": "",
        "í": "i",
        "á": "a",
        "é": "e",
        "ó": "o",
        "ú": "u",
    }
)
_RE_CLEAN_SPACES = re.compile(r"\s+")
_RE_CLEAN_UNDERSCORES = re.compile(r"_+")


@functools.lru_cache(maxsize=4096)
def _clean_key(k):
    """Normalise property or input port names to lowercase snake_case without accents or symbols."""
    s = str(k).lower().strip().translate(_CLEAN_KEY_TRANS)
    s = _RE_CLEAN_SPACES.sub("_", s)
    s = _RE_CLEAN_UNDERSCORES.sub("_", s)
    return s.strip("_")


def _get_prop_value(props, key, default=""):
    """Retrieve property value from dictionary with exact matching or normalised key matching."""
    if not isinstance(props, dict):
        return default
    if key in props and props[key] is not None and str(props[key]).strip() != "":
        return props[key]
    k_lower = key.lower()
    if k_lower in props and props[k_lower] is not None and str(props[k_lower]).strip() != "":
        return props[k_lower]

    ck = _clean_key(key)
    for p, v in props.items():
        if p == "_clean_props":
            continue
        if v is not None and str(v).strip() != "":
            if _clean_key(p) == ck:
                return v

    return default


class ShapePresetsNamespace:
    """Namespace resolver exposing pre-defined vector shapes via shape.<name> syntax.

    Dynamically delegates attribute and key lookups (e.g. shape.circle, shape.heart,
    shape.flower1t) to ``resolve_shape_value`` for ASSdraw vector paths.
    """

    def __getattr__(self, name):
        from domain.nodes.shape_nodes import resolve_shape_value

        return resolve_shape_value(f"shape.{name}")

    def __getitem__(self, name):
        return getattr(self, name)

    def get(self, name, default=""):
        res = getattr(self, name)
        return res if res else default

    def __str__(self):
        return "ShapePresetsNamespace"


# Reserved system metadata variables that cannot be overridden via Variables/Define Vars.
# These attributes belong strictly to the original ASS dialogue event or Output queue routing.
_DEFVARS_RESERVED_SYSTEM_VARS = frozenset(
    {
        "effect",
        "line_effect",
        "actor",
        "line_actor",
        "margins",
        "margin_l",
        "margin_r",
        "margin_v",
        "line_margins",
        "line_margin_l",
        "line_margin_r",
        "line_margin_v",
        "queueid",
        "queue_id",
        "queueorder",
        "queue_order",
    }
)


def _is_reserved_defvars_target(key: str) -> bool:
    """Return True if an assignment target in Define Vars references a reserved system variable."""
    k = str(key or "").strip().lower()
    for pref in ("line.", "l.", "fx.", "syl.", "char.", "word."):
        if k.startswith(pref):
            k = k[len(pref) :].strip()
            break
    return k in _DEFVARS_RESERVED_SYSTEM_VARS


def _apply_fx_setting(name, value, context):
    """Mutate effect parameters and synchronise active unit coordinates while shielding ground-truth metrics.

    Updates particle and effect context variables (coordinates, boundaries, timings,
    alignment, layer, and iteration counters) whilst synchronising spatial coordinates
    (x, y, center, middle) on the active PyxisUnit instance and marking canonical override flags
    (``pos_overridden``, ``st_overridden``, ``et_overridden``, ``align_overridden``, ``layer_overridden``).

    Subtitle timing attributes (start_time, end_time, dur, duration, layer) on active_unit are
    strictly shielded from in-place mutation to preserve immutable karaoke ground-truth metrics
    and ensure sovereign global timing overrides across downstream loop iterations.
    """
    if not isinstance(context, dict):
        return
    u = context.get("active_unit")
    if name in ("pos_x", "x"):
        val = float(value)
        context["fx_pos_x"] = val
        context["x"] = val
        context["val_x"] = val
        context["pos_x"] = val
        context["pos_overridden"] = True
        if u:
            try:
                setattr(u, "x", val)
            except Exception:
                pass
            try:
                setattr(u, "center", val)
            except Exception:
                pass
    elif name in ("pos_y", "y"):
        val = float(value)
        context["fx_pos_y"] = val
        context["y"] = val
        context["val_y"] = val
        context["pos_y"] = val
        context["pos_overridden"] = True
        if u:
            try:
                setattr(u, "y", val)
            except Exception:
                pass
            try:
                setattr(u, "middle", val)
            except Exception:
                pass
    elif name in ("start_time", "st", "time_start", "fx_start_time", "fx_st"):
        val = float(value)
        context["fx_start_time"] = val
        context["fx_st"] = val
        context["effect_st"] = val
        context["start_time"] = val
        context["st"] = val
        context["val_start"] = val
        context["st_overridden"] = True
        context["defvars_st"] = val
        if "fx_end_time" in context and context["fx_end_time"] is not None:
            try:
                dyn_dur = round(max(0.0, float(context["fx_end_time"]) - val), 3)
                context["fx_dur"] = dyn_dur
                context["effect_dur"] = dyn_dur
                context["dur"] = dyn_dur
                context["duration"] = dyn_dur
                context["val_dur"] = dyn_dur
            except Exception:
                pass
    elif name in ("end_time", "et", "time_end", "time_fin", "fx_end_time", "fx_et"):
        val = float(value)
        context["fx_end_time"] = val
        context["fx_et"] = val
        context["effect_et"] = val
        context["end_time"] = val
        context["et"] = val
        context["val_end"] = val
        context["et_overridden"] = True
        context["defvars_et"] = val
        if "fx_start_time" in context and context["fx_start_time"] is not None:
            try:
                dyn_dur = round(max(0.0, val - float(context["fx_start_time"])), 3)
                context["fx_dur"] = dyn_dur
                context["effect_dur"] = dyn_dur
                context["dur"] = dyn_dur
                context["duration"] = dyn_dur
                context["val_dur"] = dyn_dur
            except Exception:
                pass
    elif name in ("dur", "duration", "time_dur", "fx_dur"):
        val = float(value)
        context["fx_dur"] = val
        context["effect_dur"] = val
        context["dur"] = val
        context["duration"] = val
        context["val_dur"] = val
        if "fx_start_time" in context and context["fx_start_time"] is not None:
            try:
                et_val = round(float(context["fx_start_time"]) + val, 3)
                context["fx_end_time"] = et_val
                context["fx_et"] = et_val
                context["effect_et"] = et_val
                context["end_time"] = et_val
                context["et"] = et_val
                context["val_end"] = et_val
                context["et_overridden"] = True
                context["defvars_et"] = et_val
            except Exception:
                pass
    elif name in ("org_x", "fx_org_x"):
        val = float(value)
        context["fx_org_x"] = val
        context["org_x"] = val
        context["has_org"] = True
        context["org_overridden"] = True
        context["defvars_org_x"] = val
    elif name in ("org_y", "fx_org_y"):
        val = float(value)
        context["fx_org_y"] = val
        context["org_y"] = val
        context["has_org"] = True
        context["org_overridden"] = True
        context["defvars_org_y"] = val
    elif name in ("align", "fx_align", "an"):
        val = max(1, min(9, int(round(float(value)))))
        context["fx_align"] = val
        context["align"] = val
        context["an"] = val
        context["align_overridden"] = True
        context["defvars_align"] = val
    elif name in ("layer", "fx_layer"):
        val = int(round(float(value)))
        context["fx_layer"] = val
        context["layer"] = val
        context["layer_overridden"] = True
        context["defvars_layer"] = val
    elif name == "origin_align":
        val = int(value)
        context["origin_align"] = val
    elif name in ("i", "fx_i"):
        val = int(value)
        context["fx_i"] = val
        context["i"] = val
        context["val_i"] = val
    elif name in ("n", "fx_n"):
        val = int(value)
        context["fx_n"] = val
        context["n"] = val
        context["val_n"] = val
    else:
        context[f"fx_{name}"] = value
        context[name] = value


_DEFVARS_PARSED_CACHE: OrderedDict[str, tuple] = OrderedDict()
_MAX_DEFVARS_PARSED_CACHE = 512


def _get_parsed_defvars_statements(vars_str: str) -> tuple:
    """Split, strip inline comments, and cache Define Vars assignment tuples by raw string."""
    cached = _DEFVARS_PARSED_CACHE.get(vars_str)
    if cached is not None:
        _DEFVARS_PARSED_CACHE.move_to_end(vars_str)
        return cached

    from domain.string_evaluator import (
        protect_ass_backslashes_in_quotes,
        split_statements_outside_quotes,
        strip_inline_comments_outside_quotes,
    )

    parsed_stmts = []
    for part in split_statements_outside_quotes(vars_str):
        part_clean = part.strip()
        if not part_clean or part_clean.startswith("#") or part_clean.startswith("--"):
            continue
        if "=" in part_clean:
            key, val_expr = part_clean.split("=", 1)
            key = key.strip()
            val_expr = strip_inline_comments_outside_quotes(val_expr)
            if key and val_expr:
                targets = tuple(t.strip() for t in key.split(",") if t.strip())
                if not targets or all(_is_reserved_defvars_target(t) for t in targets):
                    continue
                val_expr_safe = protect_ass_backslashes_in_quotes(val_expr)
                parsed_stmts.append((True, key, targets, val_expr, val_expr_safe))
        else:
            part_safe = protect_ass_backslashes_in_quotes(strip_inline_comments_outside_quotes(part_clean))
            if part_safe:
                parsed_stmts.append((False, "", (), part_safe, part_safe))

    result = tuple(parsed_stmts)
    if len(_DEFVARS_PARSED_CACHE) >= _MAX_DEFVARS_PARSED_CACHE:
        _DEFVARS_PARSED_CACHE.popitem(last=False)
    _DEFVARS_PARSED_CACHE[vars_str] = result
    return result


def _apply_set_vars_to_context_helper(vars_str, context, active_unit=None):
    """Parse, evaluate and inject multi-line variable definitions into the execution context.

    Processes newline- or semicolon-separated assignment expressions ('var = expression'),
    evaluating values via the Python execution sandbox (``execute_python_script``) and
    routing targets into specific namespaces (``fx.*``, ``syl.*``, ``char.*``, ``word.*``,
    ``line.*``) with automated alias propagation.
    """
    if not vars_str or not isinstance(context, dict):
        return
    from domain.nodes.code_nodes import _propagate_alias_changes, execute_python_script

    line_obj = context.get("line") or context.get("l")

    # Snapshot reserved system state so sandboxed evaluation cannot mutate immutable line/queue properties
    reserved_ctx_keys = (
        "effect",
        "line_effect",
        "actor",
        "line_actor",
        "margins",
        "margin_l",
        "margin_r",
        "margin_v",
        "line_margins",
        "line_margin_l",
        "line_margin_r",
        "line_margin_v",
        "queueid",
        "queue_id",
        "queueorder",
        "queue_order",
    )
    saved_ctx_reserved = {rk: context[rk] for rk in reserved_ctx_keys if rk in context}
    saved_line_reserved = {}
    if line_obj is not None:
        for l_rk in ("effect", "actor", "margin_l", "margin_r", "margin_v"):
            if hasattr(line_obj, l_rk):
                saved_line_reserved[l_rk] = getattr(line_obj, l_rk)

    def _restore_reserved():
        for rk in reserved_ctx_keys:
            if rk in saved_ctx_reserved:
                context[rk] = saved_ctx_reserved[rk]
            elif rk in context:
                del context[rk]
        if line_obj is not None:
            for l_rk, l_rv in saved_line_reserved.items():
                try:
                    setattr(line_obj, l_rk, l_rv)
                except Exception:
                    pass

    def _assign_single_target(target_key, val_typed):
        if _is_reserved_defvars_target(target_key):
            return
        if target_key.startswith("fx."):
            fx_field = target_key[3:].strip()
            _apply_fx_setting(fx_field, val_typed, context)
            _propagate_alias_changes(context, [fx_field, f"fx_{fx_field}"], active_unit, line_obj)
        elif target_key.startswith(("syl.", "char.", "word.")):
            unit_prefix, unit_attr = target_key.split(".", 1)
            unit_prefix = unit_prefix.strip()
            unit_attr = unit_attr.strip()
            u_target = context.get(unit_prefix) or (active_unit if unit_prefix == "syl" else None)
            if u_target and hasattr(u_target, unit_attr):
                try:
                    setattr(u_target, unit_attr, val_typed)
                except Exception:
                    pass
            context[f"{unit_prefix}_{unit_attr}"] = val_typed
            context[unit_attr] = val_typed
            if unit_attr in ("st", "start_time", "et", "end_time", "align", "an", "layer", "x", "y", "pos_x", "pos_y"):
                _apply_fx_setting(unit_attr, val_typed, context)
            _propagate_alias_changes(context, [unit_attr, f"{unit_prefix}_{unit_attr}"], active_unit, line_obj)
        elif target_key.startswith(("line.", "l.", "L.")):
            l_attr = target_key.split(".", 1)[1].strip()
            if line_obj and hasattr(line_obj, l_attr) and l_attr not in (
                "start_time",
                "end_time",
                "st",
                "et",
                "dur",
                "duration",
                "layer",
            ):
                try:
                    setattr(line_obj, l_attr, val_typed)
                except Exception:
                    pass
            context[f"line_{l_attr}"] = val_typed
            context[l_attr] = val_typed
            if l_attr in ("st", "start_time", "et", "end_time", "align", "an", "layer", "x", "y", "pos_x", "pos_y"):
                _apply_fx_setting(l_attr, val_typed, context)
            _propagate_alias_changes(context, [l_attr, f"line_{l_attr}"], active_unit, line_obj)
        else:
            context[target_key] = val_typed
            _apply_fx_setting(target_key, val_typed, context)
            _propagate_alias_changes(context, [target_key], active_unit, line_obj)

    from domain.string_evaluator import eval_pyxis_expr
    from domain.utils import to_pyxis_num

    vars_raw_str = vars_str if isinstance(vars_str, str) else str(vars_str)
    parsed_stmts = _get_parsed_defvars_statements(vars_raw_str)
    _EVAL_SENTINEL = object()

    for is_assign, key, targets, val_expr, val_expr_safe in parsed_stmts:
        if is_assign:
            eval_res = _EVAL_SENTINEL
            prev_label = context.get("_active_callsite_label")
            context["_active_callsite_label"] = f"defvar:{key}"
            try:
                try:
                    eval_res = eval_pyxis_expr(val_expr, context, default=_EVAL_SENTINEL)
                except Exception:
                    eval_res = _EVAL_SENTINEL

                if eval_res is _EVAL_SENTINEL:
                    eval_res = execute_python_script(context, val_expr_safe, {})
            finally:
                if prev_label is None:
                    context.pop("_active_callsite_label", None)
                else:
                    context["_active_callsite_label"] = prev_label
            _restore_reserved()
            if eval_res is not _EVAL_SENTINEL and not str(eval_res).startswith("[Err Python Script:"):
                val_typed = to_pyxis_num(eval_res, default=eval_res)
            else:
                val_typed = ""

            if len(targets) > 1 and isinstance(val_typed, (list, tuple)) and len(val_typed) == len(targets):
                for t_k, t_v in zip(targets, val_typed):
                    _assign_single_target(t_k, t_v)
            else:
                for t_k in targets:
                    _assign_single_target(t_k, val_typed)
            _restore_reserved()
        else:
            execute_python_script(context, val_expr_safe, {})
            _restore_reserved()


class FxContext:
    """Proxy object providing transparent access and mutation over effect and particle variables.

    Exposes effect coordinates, temporal spans (start, end, duration), metric boundaries,
    alignment, layer, and iteration counters (fx.pos_x, fx.pos_y, fx.dur, fx.align, fx.layer,
    fx.i, fx.n). Intercepts mutations via ``__setattr__`` to dispatch to ``_apply_fx_setting``,
    and resolves missing metrics by evaluating active unit and line fallbacks.
    """

    def __init__(self, ctx):
        object.__setattr__(self, "_ctx", ctx if isinstance(ctx, dict) else {})

    def __setattr__(self, name, value):
        if name == "_ctx":
            object.__setattr__(self, "_ctx", value)
            return
        ctx = object.__getattribute__(self, "_ctx")
        if isinstance(ctx, dict):
            _apply_fx_setting(name, value, ctx)

    def __setitem__(self, name, value):
        self.__setattr__(name, value)

    def __getattr__(self, name):
        if name == "shape":
            return ShapePresetsNamespace()
        if name.startswith("shape."):
            return getattr(ShapePresetsNamespace(), name[6:])

        dirty = getattr(self._ctx, "dirty_keys", None)

        if name in ("start_time", "st", "time_start"):
            if dirty:
                for k in ("st", "start_time", "val_start", "start", "fx_start_time", "fx_st"):
                    if k in dirty and k in self._ctx and self._ctx[k] is not None:
                        return self._ctx[k]
            for k in ("fx_start_time", "fx_st", "effect_st", "start_time", "st", "unit_abs_start_time"):
                if k in self._ctx and self._ctx[k] is not None:
                    return self._ctx[k]
            u = self._ctx.get("active_unit")
            l = self._ctx.get("line")
            line_st = float(getattr(l, "start_time", 0.0)) if l else 0.0
            if u is not None and u is not l and hasattr(u, "start_time"):
                return line_st + float(getattr(u, "start_time", 0.0))
            return getattr(l, "start_time", 0.0)

        if name in ("end_time", "et", "time_end"):
            if dirty:
                for k in ("et", "end_time", "val_end", "end", "fx_end_time", "fx_et"):
                    if k in dirty and k in self._ctx and self._ctx[k] is not None:
                        return self._ctx[k]
            for k in ("fx_end_time", "fx_et", "effect_et", "end_time", "et", "unit_abs_end_time"):
                if k in self._ctx and self._ctx[k] is not None:
                    return self._ctx[k]
            u = self._ctx.get("active_unit")
            l = self._ctx.get("line")
            line_st = float(getattr(l, "start_time", 0.0)) if l else 0.0
            if u is not None and u is not l and hasattr(u, "end_time"):
                return line_st + float(getattr(u, "end_time", 0.0))
            return getattr(l, "end_time", 0.0)

        if name in ("dur", "duration", "time_dur"):
            if dirty:
                st_or_et_dirty = any(
                    k in dirty
                    for k in (
                        "st",
                        "start_time",
                        "val_start",
                        "start",
                        "fx_start_time",
                        "fx_st",
                        "et",
                        "end_time",
                        "val_end",
                        "end",
                        "fx_end_time",
                        "fx_et",
                    )
                )
                dur_dirty = any(k in dirty for k in ("dur", "duration", "val_dur", "fx_dur", "time_dur"))
                if dur_dirty and not st_or_et_dirty:
                    for k in ("dur", "duration", "val_dur", "fx_dur", "time_dur"):
                        if k in dirty and k in self._ctx and self._ctx[k] is not None:
                            return self._ctx[k]
                if st_or_et_dirty:
                    st_val = self.__getattr__("start_time")
                    et_val = self.__getattr__("end_time")
                    if st_val is not None and et_val is not None:
                        return round(max(0.0, float(et_val) - float(st_val)), 3)
            has_start_bound = (
                self._ctx.get("active_unit") is not None
                or self._ctx.get("line") is not None
                or any(
                    self._ctx.get(k) is not None
                    for k in ("fx_start_time", "fx_st", "effect_st", "start_time", "st", "unit_abs_start_time")
                )
            )
            has_end_bound = (
                self._ctx.get("active_unit") is not None
                or self._ctx.get("line") is not None
                or any(
                    self._ctx.get(k) is not None
                    for k in ("fx_end_time", "fx_et", "effect_et", "end_time", "et", "unit_abs_end_time")
                )
            )
            if has_start_bound and has_end_bound:
                st_val = self.__getattr__("start_time")
                et_val = self.__getattr__("end_time")
                if st_val is not None and et_val is not None:
                    return round(max(0.0, float(et_val) - float(st_val)), 3)
            for k in ("fx_dur", "effect_dur", "dur", "duration"):
                if k in self._ctx and self._ctx[k] is not None:
                    return self._ctx[k]
            u = self._ctx.get("active_unit")
            l = self._ctx.get("line")
            return getattr(u, "duration", getattr(u, "dur", getattr(l, "duration", 0.0)))

        if name in ("x", "pos_x"):
            return self._ctx.get("fx_pos_x", self._ctx.get("x", 0.0))
        if name in ("y", "pos_y"):
            return self._ctx.get("fx_pos_y", self._ctx.get("y", 0.0))
        if name in ("align", "an"):
            return self._ctx.get("fx_align", self._ctx.get("align", 5))
        if name == "layer":
            l_obj = self._ctx.get("line")
            return self._ctx.get("fx_layer", self._ctx.get("layer", getattr(l_obj, "layer", 0) if l_obj else 0))

        if name == "i":
            return self._ctx.get("fx_i", self._ctx.get("i", 1))
        if name == "n":
            return self._ctx.get("fx_n", self._ctx.get("n", 1))

        fx_name = f"fx_{name}"
        if fx_name in self._ctx:
            return self._ctx[fx_name]

        if name in ("val_left", "left"):
            return self._ctx.get("val_left", getattr(self._ctx.get("active_unit"), "left", 0.0))
        if name in ("val_center", "center"):
            return self._ctx.get("val_center", getattr(self._ctx.get("active_unit"), "center", 0.0))
        if name in ("val_right", "right"):
            return self._ctx.get("val_right", getattr(self._ctx.get("active_unit"), "right", 0.0))
        if name in ("val_top", "top"):
            return self._ctx.get("val_top", getattr(self._ctx.get("active_unit"), "top", 0.0))
        if name in ("val_middle", "middle"):
            return self._ctx.get("val_middle", getattr(self._ctx.get("active_unit"), "middle", 0.0))
        if name in ("val_bottom", "bottom"):
            return self._ctx.get("val_bottom", getattr(self._ctx.get("active_unit"), "bottom", 0.0))
        if name in ("val_width", "width"):
            return self._ctx.get("val_width", getattr(self._ctx.get("active_unit"), "width", 0.0))
        if name in ("val_height", "height"):
            return self._ctx.get("val_height", getattr(self._ctx.get("active_unit"), "height", 0.0))
        if name in ("val_start", "val_st"):
            return self._ctx.get("val_start", 0.0)
        if name in ("val_end", "val_et"):
            return self._ctx.get("val_end", 0.0)
        if name in ("val_dur",):
            return self._ctx.get("val_dur", 0.0)
        if name in ("val_mid",):
            return self._ctx.get("val_mid", 0.0)
        if name in ("val_i",):
            return self._ctx.get("val_i", 1)
        if name in ("val_n",):
            return self._ctx.get("val_n", 1)

        if name in self._ctx:
            return self._ctx[name]
        return 0.0

    def __getitem__(self, name):
        return getattr(self, name)


def _eval_sys_var(var_name: Any, context: Any, default: Any = "") -> Any:
    """Evaluate system, context, metric, or temporal variable queries against execution state."""
    if not var_name:
        return default
    if not isinstance(context, dict):
        context = {}

    var_str = str(var_name).strip()

    if var_str.startswith("sync."):
        from domain.nodes.time_nodes import PyxisSyncHelper

        sync_helper = PyxisSyncHelper(context)
        attr_name = var_str.split(".", 1)[1].strip()
        try:
            return getattr(sync_helper, attr_name)
        except Exception:
            return 2000.0

    if var_str.lower().startswith("ink."):
        ink_ns = context.get("ink")
        if not ink_ns:
            from domain.models import InkNamespace

            ink_ns = InkNamespace(context)
        parts = var_str.split(".")
        curr = ink_ns
        for part in parts[1:]:
            if curr is None:
                break
            if isinstance(curr, dict):
                curr = curr.get(part, None)
            elif hasattr(curr, part):
                curr = getattr(curr, part)
                if callable(curr):
                    curr = curr()
            else:
                curr = None
                break
        if curr is not None:
            return curr
        return 0.0

    active_unit = context.get("active_unit") or context.get("syl") or context.get("char") or context.get("word")
    active_line = context.get("active_line", context.get("line"))
    if not active_line and hasattr(active_unit, "line") and getattr(active_unit, "line", None):
        active_line = getattr(active_unit, "line")
    if not active_line and active_unit and hasattr(active_unit, "style_name"):
        active_line = active_unit

    if var_str.lower() in ("is_first", "is_last", "has_prev", "has_next"):
        v_low = var_str.lower()
        if v_low in context and context[v_low] is not None:
            return bool(context[v_low])
        if active_unit and hasattr(active_unit, v_low):
            return bool(getattr(active_unit, v_low))
        prev_obj = getattr(active_unit, "prev", None) if active_unit else context.get("prev")
        next_obj = getattr(active_unit, "next", None) if active_unit else context.get("next")
        i_curr = int(context.get("i", getattr(active_unit, "i", 1)))
        n_curr = int(context.get("n", getattr(active_unit, "n", 1)))
        if v_low == "is_first":
            return (i_curr == 1) or (prev_obj is None)
        if v_low == "is_last":
            return (i_curr == n_curr) or (next_obj is None)
        if v_low == "has_prev":
            return prev_obj is not None
        if v_low == "has_next":
            return next_obj is not None
        return False

    if var_str in ("frame_dur", "fd"):
        proc = context.get("processor")
        return context.get("frame_dur", context.get("fd", getattr(proc, "frame_dur", 41.708)))
    if var_str == "ratio":
        return context.get("ratio", context.get("module", 0.0))

    if var_str.startswith("val_"):
        attr_name = var_str[4:]
        if var_str in context:
            return context[var_str]
        if attr_name in ("left", "right", "center", "top", "middle", "bottom", "width", "height", "x", "y"):
            return getattr(active_unit, attr_name, 0.0) if active_unit else 0.0
        if attr_name in ("start", "st"):
            return getattr(active_unit, "start_time", 0.0) if active_unit else 0.0
        if attr_name in ("end", "et"):
            return getattr(active_unit, "end_time", 0.0) if active_unit else 0.0
        if attr_name == "dur":
            return getattr(active_unit, "dur", getattr(active_unit, "duration", 0.0)) if active_unit else 0.0
        if attr_name == "mid":
            st = getattr(active_unit, "start_time", 0.0) if active_unit else 0.0
            dur = getattr(active_unit, "dur", getattr(active_unit, "duration", 0.0)) if active_unit else 0.0
            return st + (dur / 2.0)
        if attr_name == "i":
            return getattr(active_unit, "i", 1) if active_unit else 1
        if attr_name == "n":
            return getattr(active_unit, "n", 1) if active_unit else 1

    lookup_str = var_str
    if lookup_str.startswith("l."):
        lookup_str = "line." + lookup_str[2:]
    if lookup_str == "line.style_name":
        lookup_str = "line.style"

    if lookup_str.startswith("fx."):
        attr_name = lookup_str[3:]
        fx_obj = context.get("fx")
        if isinstance(fx_obj, FxContext):
            try:
                return getattr(fx_obj, attr_name)
            except AttributeError:
                pass
        if attr_name in ("start_time", "st"):
            return context.get(
                "fx_start_time",
                context.get(
                    "unit_abs_start_time",
                    context.get("start_time", getattr(active_unit, "start_time", 0.0)),
                ),
            )
        if attr_name in ("end_time", "et"):
            return context.get(
                "fx_end_time",
                context.get(
                    "unit_abs_end_time",
                    context.get("end_time", getattr(active_unit, "end_time", 0.0)),
                ),
            )
        if attr_name in ("dur", "duration"):
            return context.get(
                "fx_dur",
                context.get(
                    "effect_dur",
                    context.get("dur", getattr(active_unit, "dur", getattr(active_unit, "duration", 0.0))),
                ),
            )
        if attr_name == "i":
            return context.get("fx_i", context.get("i", getattr(active_unit, "i", 1)))
        if attr_name == "n":
            return context.get("fx_n", context.get("n", getattr(active_unit, "n", 1)))
        if attr_name in ("x", "pos_x"):
            return context.get("fx_pos_x", context.get("x", getattr(active_unit, "x", 0.0)))
        if attr_name in ("y", "pos_y"):
            return context.get("fx_pos_y", context.get("y", getattr(active_unit, "y", 0.0)))
        if attr_name == "module":
            return context.get("module", 0.0)
        return context.get(f"fx_{attr_name}", context.get(attr_name, 0.0))

    if lookup_str.startswith("time."):
        time_type = lookup_str[5:]
        from domain.nodes.time_nodes import (
            time_lead_in,
            time_lead_out,
            time_loop_1,
            time_loop_2,
            time_middle_1,
            time_middle_2,
        )

        if time_type == "lead_in":
            return time_lead_in(context)
        if time_type == "lead_out":
            return time_lead_out(context)
        if time_type == "middle_1":
            return time_middle_1(context)
        if time_type == "middle_2":
            return time_middle_2(context)
        if time_type == "loop_1":
            return time_loop_1(context)
        if time_type == "loop_2":
            return time_loop_2(context)

    if lookup_str.startswith("meta."):
        attr_name = lookup_str[5:]
        proc = context.get("processor")
        if attr_name in ("res_x", "width"):
            return proc.res_x if proc else context.get("res_x", 1280)
        if attr_name in ("res_y", "height"):
            return proc.res_y if proc else context.get("res_y", 720)
        if attr_name == "fps":
            return context.get("fps", 23.976)
        if attr_name in ("frame_dur", "fd"):
            return context.get(
                "frame_dur",
                context.get("fd", proc.frame_dur if (proc and hasattr(proc, "frame_dur")) else 41.708),
            )

    if lookup_str in context:
        return context[lookup_str]

    parts = lookup_str.split(".")
    if len(parts) > 1:
        root_name = parts[0]
        root_low = root_name.lower()
        if root_low in ("prev", "next"):
            raw_t = getattr(active_unit, root_low, None) if active_unit else context.get(root_low)
            if not raw_t and root_low in context:
                raw_t = context.get(root_low)
            if hasattr(raw_t, "_unit"):
                raw_t = raw_t._unit
            if not raw_t:
                last_attr = parts[-1].lower()
                return (
                    0.0
                    if last_attr
                    in (
                        "x",
                        "y",
                        "center",
                        "middle",
                        "left",
                        "right",
                        "top",
                        "bottom",
                        "width",
                        "height",
                        "start_time",
                        "end_time",
                        "dur",
                        "duration",
                        "mid_time",
                        "i",
                        "n",
                        "descent",
                        "descend",
                        "extlead",
                    )
                    else ""
                )
            root_obj = raw_t
        elif root_name == "line":
            root_obj = active_line if active_line else active_unit
        elif root_name in ("syl", "char", "word", "furi"):
            root_obj = context.get(root_name, active_unit)
        else:
            root_obj = context.get(root_name)
            if not root_obj and active_unit and getattr(active_unit, "unit_type", None) == root_name:
                root_obj = active_unit

        if root_obj is not None:
            curr = root_obj
            for part in parts[1:]:
                if curr is None:
                    break
                if isinstance(curr, dict):
                    curr = curr.get(part, None)
                elif part == "text" and (hasattr(curr, "text_stripped") or hasattr(curr, "text")):
                    curr = getattr(curr, "text_stripped", getattr(curr, "text", ""))
                elif part in ("dur", "duration") and (hasattr(curr, "dur") or hasattr(curr, "duration")):
                    curr = getattr(curr, "dur", getattr(curr, "duration", 0))
                elif part == "style" and (hasattr(curr, "style") or hasattr(curr, "style_name")):
                    curr = getattr(curr, "style", getattr(curr, "style_name", "Default"))
                elif hasattr(curr, part):
                    curr = getattr(curr, part)
                    if callable(curr):
                        curr = curr()
                elif (
                    hasattr(curr, "styleref")
                    and getattr(curr, "styleref", None) is not None
                    and hasattr(curr.styleref, part)
                ):
                    curr = getattr(curr.styleref, part)
                    if callable(curr):
                        curr = curr()
                else:
                    curr = None
                    break
            if curr is not None:
                return curr
        return default

    if lookup_str == "st" and (active_unit or "start_time" in context):
        return getattr(active_unit, "start_time", context.get("start_time", 0.0)) if active_unit else context.get("start_time", 0.0)
    if lookup_str == "et" and (active_unit or "end_time" in context):
        return getattr(active_unit, "end_time", context.get("end_time", 0.0)) if active_unit else context.get("end_time", 0.0)
    if lookup_str == "text":
        target_t = active_unit if active_unit else active_line
        if target_t and (hasattr(target_t, "text_stripped") or hasattr(target_t, "text")):
            return getattr(target_t, "text_stripped", getattr(target_t, "text", ""))
    if lookup_str in ("dur", "duration") and active_unit and (hasattr(active_unit, "dur") or hasattr(active_unit, "duration")):
        return getattr(active_unit, "dur", getattr(active_unit, "duration", 0))
    if active_unit and hasattr(active_unit, lookup_str):
        val = getattr(active_unit, lookup_str)
        return val() if callable(val) else val
    if active_line and hasattr(active_line, lookup_str):
        val = getattr(active_line, lookup_str)
        return val() if callable(val) else val

    return default


_EVAL_EXPR_CACHE: OrderedDict[str, Any] = OrderedDict()
_MAX_EVAL_EXPR_CACHE = 2048


def clear_eval_expr_cache():
    """Clear cached compiled mathematical and AST expressions from the evaluation cache."""
    _EVAL_EXPR_CACHE.clear()


_STATIC_EVAL_GLOBALS = None


def _get_static_eval_globals():
    """Initialise and return the singleton execution globals sandbox for mathematical evaluation."""
    global _STATIC_EVAL_GLOBALS
    if _STATIC_EVAL_GLOBALS is not None:
        return _STATIC_EVAL_GLOBALS

    import math

    safe_builtins = {
        "min": min,
        "max": max,
        "abs": abs,
        "round": round,
        "int": int,
        "float": float,
        "pow": pow,
        "sum": sum,
        "len": len,
        "str": str,
        "bool": bool,
        "range": range,
        "list": list,
        "dict": dict,
        "tuple": tuple,
        "set": set,
        "true": True,
        "false": False,
        "null": None,
        "nil": None,
    }
    g = {"math": math, "__builtins__": safe_builtins}
    for k, v in safe_builtins.items():
        g[k] = v
    for fn in ("sin", "cos", "tan", "sqrt", "ceil", "floor", "atan2", "degrees", "radians", "hypot", "log", "exp", "pi"):
        if hasattr(math, fn):
            g[fn] = getattr(math, fn)
    from domain.decorators import NODE_REGISTRY

    for k, v in NODE_REGISTRY.items():
        fn_name = v.__name__
        g[fn_name] = v

    from domain.nodes.audio_nodes import audio_band, audio_fft, audio_peak, audio_rms

    g["audio_rms"] = audio_rms
    g["audio_peak"] = audio_peak
    g["audio_band"] = audio_band
    g["audio_fft"] = audio_fft

    from domain.nodes.math_nodes import PyxisByDispatcher, math_random_master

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
    g["shape"] = ShapePresetsNamespace()
    from domain.nodes.time_nodes import PyxisSyncHelper, calculate_sync_gap

    g["calculate_sync_gap"] = calculate_sync_gap
    g["sync"] = PyxisSyncHelper

    try:
        from domain.nodes.code_nodes import (
            _pyxis_a1,
            _pyxis_a2,
            _pyxis_a3,
            _pyxis_a4,
            _pyxis_alpha,
            _pyxis_an,
            _pyxis_ass_alpha,
            _pyxis_ass_color,
            _pyxis_back,
            _pyxis_bezier,
            _pyxis_blur,
            _pyxis_bord,
            _pyxis_bounce,
            _pyxis_c1,
            _pyxis_c2,
            _pyxis_c3,
            _pyxis_c4,
            _pyxis_clamp,
            _pyxis_clip,
            _pyxis_cubic_in,
            _pyxis_cubic_out,
            _pyxis_duration,
            _pyxis_ease_in,
            _pyxis_ease_in_out,
            _pyxis_ease_out,
            _pyxis_elastic,
            _pyxis_fad,
            _pyxis_fade,
            _pyxis_fax,
            _pyxis_fay,
            _pyxis_format_ass_time,
            _pyxis_frx,
            _pyxis_fry,
            _pyxis_frz,
            _pyxis_fscx,
            _pyxis_fscxy,
            _pyxis_fscy,
            _pyxis_iclip,
            _pyxis_ipol,
            _pyxis_kana,
            _pyxis_lerp,
            _pyxis_map_range,
            _pyxis_move,
            _pyxis_org,
            _pyxis_parse_ass_time,
            _pyxis_polar,
            _pyxis_pos,
            _pyxis_random_alpha,
            _pyxis_random_color,
            _pyxis_sawtooth_wave,
            _pyxis_shad,
            _pyxis_sine_wave,
            _pyxis_square_wave,
            _pyxis_strip_tags,
            _pyxis_time_to_frame,
            _pyxis_trans,
            _pyxis_triangle_wave,
        )

        g.update(
            {
                "pos": _pyxis_pos,
                "move": _pyxis_move,
                "org": _pyxis_org,
                "fad": _pyxis_fad,
                "fade": _pyxis_fade,
                "clip": _pyxis_clip,
                "iclip": _pyxis_iclip,
                "c1": _pyxis_c1,
                "c2": _pyxis_c2,
                "c3": _pyxis_c3,
                "c4": _pyxis_c4,
                "color_1": _pyxis_c1,
                "color_2": _pyxis_c2,
                "color_3": _pyxis_c3,
                "color_4": _pyxis_c4,
                "a1": _pyxis_a1,
                "a2": _pyxis_a2,
                "a3": _pyxis_a3,
                "a4": _pyxis_a4,
                "alpha": _pyxis_alpha,
                "trans": _pyxis_trans,
                "fscx": _pyxis_fscx,
                "fscy": _pyxis_fscy,
                "fscxy": _pyxis_fscxy,
                "frz": _pyxis_frz,
                "frx": _pyxis_frx,
                "fry": _pyxis_fry,
                "fax": _pyxis_fax,
                "fay": _pyxis_fay,
                "bord": _pyxis_bord,
                "shad": _pyxis_shad,
                "blur": _pyxis_blur,
                "an": _pyxis_an,
                "ass_color": _pyxis_ass_color,
                "ass_alpha": _pyxis_ass_alpha,
                "random_color": _pyxis_random_color,
                "random_alpha": _pyxis_random_alpha,
                "clamp": _pyxis_clamp,
                "lerp": _pyxis_lerp,
                "map_range": _pyxis_map_range,
                "map_value": _pyxis_map_range,
                "ease_in": _pyxis_ease_in,
                "ease_out": _pyxis_ease_out,
                "ease_in_out": _pyxis_ease_in_out,
                "cubic_in": _pyxis_cubic_in,
                "cubic_out": _pyxis_cubic_out,
                "elastic": _pyxis_elastic,
                "bounce": _pyxis_bounce,
                "back": _pyxis_back,
                "sine_wave": _pyxis_sine_wave,
                "square_wave": _pyxis_square_wave,
                "triangle_wave": _pyxis_triangle_wave,
                "sawtooth_wave": _pyxis_sawtooth_wave,
                "polar": _pyxis_polar,
                "bezier": _pyxis_bezier,
                "ipol": _pyxis_ipol,
                "time_to_frame": _pyxis_time_to_frame,
                "duration": _pyxis_duration,
                "parse_ass_time": _pyxis_parse_ass_time,
                "format_ass_time": _pyxis_format_ass_time,
                "strip_tags": _pyxis_strip_tags,
                "kana": _pyxis_kana,
            }
        )
    except ImportError:
        pass

    try:
        from domain.nodes.shape_nodes import (
            resolve_shape_value,
            shape_circle,
            shape_heart,
            shape_hexagon,
            shape_octagon,
            shape_pentagon,
            shape_rectangle,
            shape_rhombus,
            shape_rounded_corners,
            shape_square,
            shape_star,
            shape_triangle,
        )

        g.update(
            {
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
                "resolve_shape": lambda name, ctx=None: resolve_shape_value(name, ctx),
            }
        )
    except ImportError:
        pass

    _STATIC_EVAL_GLOBALS = g
    return _STATIC_EVAL_GLOBALS


class AttrDict(dict):
    """Dictionary subclass providing attribute-style property access for mathematical expressions.

    Enables dot-notation lookup (``d.attr``) over dictionary keys, recursively wrapping nested
    dictionaries into ``AttrDict`` instances to allow deep expression traversal in ``eval()``.
    """

    def __getattr__(self, name):
        if name in self:
            val = self[name]
            return AttrDict(val) if isinstance(val, dict) else val
        raise AttributeError(f"'dict' object has no attribute '{name}'")

    def __setattr__(self, name, value):
        self[name] = value


def _eval_num_expr(val, context=None, default=0.0):
    """Evaluate a numerical, mathematical, or ternary expression against the execution context."""
    if val is None or val == "":
        return default
    if isinstance(val, (int, float)):
        return float(val)
    val_str = str(val).strip()
    if not val_str:
        return default

    m_comma = re.match(r"^([+-]?\d+),(\d+)$", val_str)
    if m_comma:
        try:
            return float(f"{m_comma.group(1)}.{m_comma.group(2)}")
        except Exception:
            pass

    m_hex = re.match(r"^&[hH]([0-9a-fA-F]+)&?$", val_str)
    if m_hex:
        try:
            return float(int(m_hex.group(1), 16))
        except Exception:
            pass

    try:
        return float(val_str)
    except (ValueError, TypeError):
        pass

    if isinstance(context, dict):
        if val_str in context:
            cv = context[val_str]
            if isinstance(cv, (int, float)):
                return float(cv)
        elif "." in val_str:
            from domain.string_evaluator import _FAST_ATTR_MISSING, _fast_resolve_one_hop_attr

            fast_v = _fast_resolve_one_hop_attr(val_str, context)
            if fast_v is not _FAST_ATTR_MISSING and isinstance(fast_v, (int, float)):
                return float(fast_v)
        u = context.get("active_unit")
        if u is not None and hasattr(u, val_str):
            uv = getattr(u, val_str)
            if isinstance(uv, (int, float)):
                return float(uv)

    try:
        from domain.string_evaluator import _prepare_eval_locals, _transform_outside_quotes

        frame_dur = context.get("frame_dur", context.get("fd", 41.708)) if isinstance(context, dict) else 41.708
        ratio = context.get("ratio", context.get("module", 1.0)) if isinstance(context, dict) else 1.0

        def _preproc_seg(seg):
            if "~=" in seg:
                seg = seg.replace("~=", "!=")
            if "&" in seg:
                seg = re.sub(r"&[hH]([0-9a-fA-F]+)&?", r"0x\1", seg)
            if "f" in seg:
                seg = re.sub(r"(?<![a-zA-Z0-9_#&.%])([+-]?\d+(?:\.\d+)?)\s*f\b", rf"(\1 * {frame_dur})", seg)
            if "r" in seg:
                seg = re.sub(r"(?<![a-zA-Z0-9_#&.%])([+-]?\d+(?:\.\d+)?)\s*r\b", rf"(\1 * {ratio})", seg)
            if "li" in seg or "lo" in seg or "m1" in seg or "m2" in seg or "l1" in seg or "l2" in seg:
                seg = re.sub(r"(?<![a-zA-Z0-9_])([+-]?\d+(?:\.\d+)?)\s*(li|lo|m1|m2|l1|l2)\b", r"\1 * \2", seg)
            return seg

        clean_expr = _transform_outside_quotes(val_str, _preproc_seg)

        if clean_expr in _EVAL_EXPR_CACHE:
            code_obj = _EVAL_EXPR_CACHE[clean_expr]
            _EVAL_EXPR_CACHE.move_to_end(clean_expr)
        else:
            code_obj = compile(clean_expr, "<eval_expr>", "eval")
            if len(_EVAL_EXPR_CACHE) >= _MAX_EVAL_EXPR_CACHE:
                _EVAL_EXPR_CACHE.popitem(last=False)
            _EVAL_EXPR_CACHE[clean_expr] = code_obj

        eval_globals = _get_static_eval_globals()
        eval_locals = _prepare_eval_locals(context)
        res = eval(code_obj, eval_globals, eval_locals)
        return float(res) if res is not None else float(default)
    except Exception:
        return default


_NUMBER_NODE_PARTS_CACHE: OrderedDict[str, tuple[str, ...]] = OrderedDict()
_MAX_NUMBER_NODE_PARTS_CACHE = 1024


def _get_number_node_parts(val_raw: str) -> tuple[str, ...]:
    """Split and cache comma-separated expressions for Basics/Number."""
    cached = _NUMBER_NODE_PARTS_CACHE.get(val_raw)
    if cached is not None:
        _NUMBER_NODE_PARTS_CACHE.move_to_end(val_raw)
        return cached

    val_clean = val_raw.replace("\r\n", "").replace("\r", "").replace("\n", "")
    if not val_clean.strip():
        result: tuple[str, ...] = ()
    else:
        from domain.string_evaluator import _split_top_level_commas

        parts = [p.strip() for p in _split_top_level_commas(val_clean) if p.strip()]
        result = tuple(parts) if parts else (val_clean,)

    if len(_NUMBER_NODE_PARTS_CACHE) >= _MAX_NUMBER_NODE_PARTS_CACHE:
        _NUMBER_NODE_PARTS_CACHE.popitem(last=False)
    _NUMBER_NODE_PARTS_CACHE[val_raw] = result
    return result


def _eval_number_node_value(props: Dict[str, Any], context: Optional[Dict[str, Any]]) -> str:
    """Evaluate a Basics/Number node value with cached comma partitioning."""
    raw_prop = _get_prop_value(props, "value", "0")
    val_raw = raw_prop if isinstance(raw_prop, str) else str(raw_prop)
    parts = _get_number_node_parts(val_raw)
    if not parts:
        return "0"

    if len(parts) > 1:
        eval_parts = []
        append = eval_parts.append
        for p in parts:
            res = _eval_num_expr(p, context, default=0.0)
            if isinstance(res, (int, float)):
                append(str(int(res)) if float(res).is_integer() else f"{res:.4f}".rstrip("0").rstrip("."))
            else:
                append(str(res))
        return ", ".join(eval_parts)

    res = _eval_num_expr(parts[0], context, default=0.0)
    if isinstance(res, (int, float)):
        if float(res).is_integer():
            return str(int(res))
        return f"{res:.4f}".rstrip("0").rstrip(".")
    return str(res)
