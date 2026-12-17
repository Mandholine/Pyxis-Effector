# -*- coding: utf-8 -*-
"""Category node evaluation handlers wired into ``default_node_registry``."""

from __future__ import annotations

import inspect

from domain.decorators import NODE_REGISTRY, PYXIS_DB
from domain.engine.context import _get_prop_value
from domain.engine.handlers import (
    basics_handlers,
    function_handlers,
    shape_handlers,
    system_handlers,
    time_audio_handlers,
    variable_loop_handlers,
)
from domain.engine.registry import NodeHandlerRegistry, collect_node_kwargs, default_node_registry


def register_all_handlers(registry: NodeHandlerRegistry = default_node_registry) -> NodeHandlerRegistry:
    """Register all canonical built-in node evaluation handlers into ``registry``."""
    basics_handlers.register_handlers(registry)
    shape_handlers.register_handlers(registry)
    time_audio_handlers.register_handlers(registry)
    function_handlers.register_handlers(registry)
    variable_loop_handlers.register_handlers(registry)
    system_handlers.register_handlers(registry)
    return registry


def evaluate_registered_custom_node(self, node_type, category, name, node, props, context, output_slot_index=0):
    """Universal dispatcher for nodes registered via ``@pyxis_node`` in ``NODE_REGISTRY``."""
    func = NODE_REGISTRY[node_type]
    expected_inputs = PYXIS_DB.get(category, {}).get(name, [])
    args = []
    dynamic_kwargs = {}
    if expected_inputs:
        for i, input_name in enumerate(expected_inputs):
            val = self.get_input_value(node, i, context)
            if val == "":
                val_str = str(_get_prop_value(props, input_name, "")).strip()
                if val_str in context:
                    val = str(context[val_str])
                else:
                    try:
                        if "." in val_str:
                            obj_name, attr = val_str.split(".")
                            if obj_name in context and hasattr(context[obj_name], attr):
                                val = str(getattr(context[obj_name], attr))
                            else:
                                val = val_str
                        else:
                            val = val_str
                    except Exception:
                        val = val_str
            args.append(val)
    else:
        dynamic_kwargs = collect_node_kwargs(self, node, props, context)

    try:
        sig = inspect.signature(func)
        kwargs = dict(dynamic_kwargs)
        param_names = list(sig.parameters.keys())
        bound_positional = set(param_names[: len(args) + 1])
        if "output_slot_index" in sig.parameters or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
        ):
            kwargs["output_slot_index"] = output_slot_index
        for k, v in props.items():
            if k not in kwargs and k not in bound_positional:
                kwargs[k] = v
        return str(func(context, *args, **kwargs))
    except Exception as e:
        import traceback

        print(f"[Pyxis Node Error] Exception in '{node_type}': {e}")
        traceback.print_exc()
        return f"[Err {name}]"


register_all_handlers(default_node_registry)
