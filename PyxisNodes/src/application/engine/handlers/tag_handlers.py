# -*- coding: utf-8 -*-
"""Data node evaluation handlers for Tags/* and MultiTag nodes."""

import math
import os
import re
from typing import Any, Dict

from utils import format_time, quantize_ass_ms
from application.engine.ass_tags import (
    _AN_RE,
    _POS_RE,
    _MOVE_RE,
    _TAG_BLOCK_RE,
    _has_visible_content,
    _final_text_has_content,
    _is_empty_value,
    _to_int_or_default,
    _split_tokens_respecting_delimiters,
    _format_tagged_item,
    merge_ass_tags,
)
from application.engine.context import (
    _clean_key,
    _get_prop_value,
    _apply_fx_setting,
    _apply_set_vars_to_context_helper,
    _eval_sys_var,
    _eval_num_expr,
    AttrDict,
    FxContext,
)

def eval_multitag(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    tag_type =str (_get_prop_value (props ,"tag_type",_get_prop_value (props ,"tag","pos"))).strip ()
    from nodes .tag_nodes import tag_master 
    kwargs ={str (k ):v for k ,v in props .items ()}
    kwargs .pop ("tag_type",None )
    inputs_list =node .get ("inputs",[])
    for i ,input_obj in enumerate (inputs_list ):
        input_name =input_obj .get ("name","")
        prop_key =input_obj .get ("property")or input_name 
        val =self .get_input_value (node ,i ,context )
        if val =="":
            prop_val =str (_get_prop_value (props ,prop_key ,_get_prop_value (props ,input_name ,""))).strip ()
            if prop_val ==""and "value"in input_obj and input_obj ["value"]is not None :
                prop_val =str (input_obj ["value"]).strip ()
            if prop_val !="":
                val =prop_val 
        if val !="":
            if input_name :
                kwargs [str (input_name )]=val 
            if prop_key :
                kwargs [str (prop_key )]=val 
            kwargs [str (i )]=val 
            kwargs [f"in_{i }"]=val 
            kwargs [f"in{i +1 }"]=val 
    return tag_master (context ,tag_type =tag_type ,**kwargs )


def eval_tag_manipulator(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try:
        inputs_list = node.get("inputs", [])
        kwargs = {}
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
                    kwargs[str(inp_name)] = val
                if inp_prop:
                    kwargs[str(inp_prop)] = val
                kwargs[str(i)] = val
                kwargs[f"in_{i}"] = val

        for k, v in props.items():
            if k not in kwargs and str(v).strip() != "":
                kwargs[k] = v

        kwargs["output_slot_index"] = output_slot_index
        from nodes.tag_nodes import eval_tag_manipulator_node
        res = eval_tag_manipulator_node(context, **kwargs)
        return res
    except Exception as e:
        import traceback
        print(f"[Pyxis Engine Error] Tag Manipulator evaluation failed: {e}")
        traceback.print_exc()
        return ""
    return ""


def register_handlers(registry):
    registry.register(eval_multitag, types=['MultiTag', 'MultiTag/MultiTag', 'Tags/MultiTag', 'Functions/MultiTag', 'Basics/MultiTag'], names=['MultiTag'], suffixes=[])
    registry.register(eval_tag_manipulator, types=['Tag Manipulator', 'Tags/Tag Manipulator', 'Functions/Tag Manipulator'], names=['Tag Manipulator'], suffixes=[])
