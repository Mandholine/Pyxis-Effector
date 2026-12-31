# -*- coding: utf-8 -*-
"""Data node evaluation handlers for canonical Variables/* and Loops/* nodes."""

from __future__ import annotations

from domain.engine.context import _eval_num_expr, _eval_sys_var, _get_prop_value
from domain.engine.registry import NodeHandlerRegistry


def eval_module(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Loops/Module`` normalised iteration ratio."""
    in_i = self.get_input_value(node, 0, context)
    in_n = self.get_input_value(node, 1, context)
    in_m = self.get_input_value(node, 2, context)

    raw_i = in_i if (in_i is not None and str(in_i).strip() != "") else _get_prop_value(props, "iter", "i")
    raw_n = in_n if (in_n is not None and str(in_n).strip() != "") else _get_prop_value(props, "total", "N")
    raw_m = in_m if (in_m is not None and str(in_m).strip() != "") else _get_prop_value(props, "sub_m", "0")

    val_i = float(_eval_num_expr(raw_i, context, 1.0))
    val_n = float(_eval_num_expr(raw_n, context, 1.0))
    val_m = float(_eval_num_expr(raw_m, context, 0.0))

    denom = val_n + val_m - 1.0
    res = (val_i - 1.0 + val_m) / denom if (denom != 0 and val_n > 1.0) else val_m
    res_rounded = round(res, 4)
    if res_rounded == int(res_rounded):
        return str(int(res_rounded))
    return f"{res_rounded:.4f}".rstrip("0").rstrip(".")


def eval_sys_var(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Variables/Sys Var`` contextual variable extraction."""
    v_name = str(_get_prop_value(props, "var_name", "syl.text")).strip()
    clean_v = v_name.lower().replace("fx.", "")

    if clean_v in ("module", "m"):
        mod_val = round(float(context.get("module", 0.0)), 4)
        if mod_val == int(mod_val):
            return str(int(mod_val))
        return f"{mod_val:.4f}".rstrip("0").rstrip(".")

    return str(_eval_sys_var(v_name, context))


def eval_get_var(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Variables/Get Var`` user or system variable lookup."""
    v_name = str(props.get("var_name", "")).strip()
    if not v_name:
        return ""
    if v_name in context:
        return context[v_name]
    return _eval_sys_var(v_name, context)


def eval_define_vars(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Variables/Define Vars`` variable injection and typed pass-through."""
    input_val = self.get_input_value(node, 0, context)
    vars_str = str(_get_prop_value(props, "variables", "")).strip()
    if vars_str:
        if isinstance(context, dict):
            active_vars = list(context.get("_active_set_vars", []))
            entry = (node_id, vars_str)
            if entry not in active_vars:
                active_vars.append(entry)
                context["_active_set_vars"] = active_vars
        self._apply_set_vars_to_context(vars_str, context, context.get("active_unit"), node_id=node_id)
    return input_val if input_val is not None else ""


def eval_memory(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Variables/Memory`` persistent key-value store."""
    from domain.property_schema import resolve_port_or_prop, resolve_text_ref

    mode = str(props.get("mode", "remember")).strip().lower()
    key_val = str(resolve_port_or_prop(self, node, 0, "key", context, default="ref")).strip() or "ref"

    def _resolve_mem_val(prop_name):
        if self.is_port_connected(node, 1):
            return self.get_input_value(node, 1, context)
        raw = props.get(prop_name, "")
        if raw is None or str(raw).strip() == "":
            return ""
        raw_s = str(raw)
        if "\\" in raw_s:
            return resolve_port_or_prop(self, node, 1, prop_name, context, default="", force_mode="B")
        return resolve_text_ref(raw_s, context)

    if "remember" in mode or mode == "save":
        input_val = _resolve_mem_val("value")
        return str(self.remember(key_val, input_val))
    default_val = _resolve_mem_val("default")
    return str(self.recall(key_val, default_val))


def eval_main_loop(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Loops/Main Loop`` active unit index and total count outputs."""
    unit = context.get("active_unit")
    if output_slot_index == 1:
        return str(getattr(unit, "i", 1) if unit else 1)
    if output_slot_index == 2:
        return str(getattr(unit, "n", 1) if unit else 1)
    return ""


def eval_maxloop(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Loops/MaxLoop`` sub-loop counter and total count outputs."""
    props = node.get("properties", {})
    var_name = str(props.get("var_name", "j")).strip() or "j"
    if output_slot_index == 1:
        return str(context.get(var_name, context.get("j", context.get("fx_i", 1))))
    if output_slot_index == 2:
        return str(context.get(var_name + "_max", context.get("maxj", context.get("fx_n", 1))))
    return ""


def register_handlers(registry: NodeHandlerRegistry) -> None:
    """Register canonical ``Variables/*`` and ``Loops/*`` evaluation handlers."""
    registry.register("Loops/Module", eval_module)
    registry.register("Loops/Main Loop", eval_main_loop)
    registry.register("Loops/MaxLoop", eval_maxloop)
    registry.register("Variables/Sys Var", eval_sys_var)
    registry.register("Variables/Get Var", eval_get_var)
    registry.register("Variables/Define Vars", eval_define_vars)
    registry.register("Variables/Memory", eval_memory)
