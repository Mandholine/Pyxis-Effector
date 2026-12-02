# -*- coding: utf-8 -*-
"""Category node evaluation handlers wired into the default NodeHandlerRegistry."""

from decorators import NODE_REGISTRY, PYXIS_DB
from application.engine.context import _get_prop_value
from application.engine.registry import default_node_registry
from application.engine.handlers import (
    basics_handlers,
    function_handlers,
    shape_handlers,
    system_handlers,
    tag_handlers,
    time_audio_handlers,
    variable_loop_handlers,
)


def register_all_handlers(registry=default_node_registry):
    """Register all built-in node evaluation handlers into ``registry``."""
    basics_handlers.register_handlers(registry)
    tag_handlers.register_handlers(registry)
    time_audio_handlers.register_handlers(registry)
    shape_handlers.register_handlers(registry)
    function_handlers.register_handlers(registry)
    variable_loop_handlers.register_handlers(registry)
    system_handlers.register_handlers(registry)
    return registry


def evaluate_registered_custom_node(self, node_type, category, name, node, props, context, output_slot_index=0):
    """Universal fallback dispatcher for custom nodes registered in ``NODE_REGISTRY``."""
    func =NODE_REGISTRY [node_type ]
    expected_inputs =PYXIS_DB .get (category ,{}).get (name ,[])
    args =[]
    dynamic_kwargs ={}
    if expected_inputs:
        for i ,input_name in enumerate (expected_inputs ):
            val =self .get_input_value (node ,i ,context )
            if val =="":
                val_str =str (_get_prop_value (props ,input_name ,"")).strip ()
                if val_str in context :val =str (context [val_str ])
                else :
                    try :
                        if '.'in val_str :
                            obj_name ,attr =val_str .split ('.')
                            if obj_name in context and hasattr (context [obj_name ],attr ):val =str (getattr (context [obj_name ],attr ))
                            else :val =val_str 
                        else :val =val_str 
                    except Exception :val =val_str 
            args .append (val )
    else:
        inputs_list = node.get("inputs", [])
        for i, inp_obj in enumerate(inputs_list):
            inp_name = inp_obj.get("name", "")
            inp_prop = inp_obj.get("property") or inp_name
            val = self.get_input_value(node, i, context)
            if val == "":
                prop_val = str(_get_prop_value(props, inp_prop, _get_prop_value(props, inp_name, ""))).strip()
                if prop_val == "" and "value" in inp_obj and inp_obj["value"] is not None:
                    prop_val = str(inp_obj["value"]).strip()
                val = prop_val
            if val != "":
                if inp_name:
                    dynamic_kwargs[str(inp_name)] = val
                if inp_prop:
                    dynamic_kwargs[str(inp_prop)] = val

    try :
        import inspect 
        sig =inspect .signature (func )
        kwargs =dict(dynamic_kwargs)
        param_names = list(sig.parameters.keys())
        bound_positional = set(param_names[:len(args) + 1])
        if "output_slot_index" in sig.parameters or any (p .kind ==inspect .Parameter .VAR_KEYWORD for p in sig .parameters .values ()):
            kwargs ["output_slot_index"]=output_slot_index 
        for k ,v in props .items ():
            if k not in kwargs and k not in bound_positional:
                kwargs [k ]=v 
        return str (func (context ,*args ,**kwargs ))
    except Exception as e :
        import traceback 
        print (f"[Pyxis Node Error] Exception in '{node_type }': {e }")
        traceback .print_exc ()
        return f"[Err {name }]"


    return ""


register_all_handlers(default_node_registry)
