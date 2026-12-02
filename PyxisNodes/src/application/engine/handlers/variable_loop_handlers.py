# -*- coding: utf-8 -*-
"""Data node evaluation handlers for Variables/* and Loops/* nodes."""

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

def eval_loops_module(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    in_i =self .get_input_value (node ,0 ,context )
    in_n =self .get_input_value (node ,1 ,context )
    in_m =self .get_input_value (node ,2 ,context )

    raw_i =in_i if (in_i is not None and str (in_i ).strip ()!="")else _get_prop_value (props ,"iter","i")
    raw_n =in_n if (in_n is not None and str (in_n ).strip ()!="")else _get_prop_value (props ,"total","N")
    raw_m =in_m if (in_m is not None and str (in_m ).strip ()!="")else _get_prop_value (props ,"sub_m","0")

    val_i =float (_eval_num_expr (raw_i ,context ,1.0 ))
    val_n =float (_eval_num_expr (raw_n ,context ,1.0 ))
    val_m =float (_eval_num_expr (raw_m ,context ,0.0 ))

    denom =val_n +val_m -1.0 
    res =(val_i -1.0 +val_m )/denom if (denom !=0 and val_n >1.0 )else val_m 
    res_rounded =round (res ,4 )
    if res_rounded ==int (res_rounded ):
        return str (int (res_rounded ))
    return f"{res_rounded :.4f}".rstrip ('0').rstrip ('.')


def eval_sys_var(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    v_name =str (_get_prop_value (props ,"var_name","syl.text")).strip ()
    clean_v =v_name .lower ().replace ("fx.","")

    if clean_v in ["module","m"]:
        mod_val =round (float (context .get ("module",0.0 )),4 )
        if mod_val ==int (mod_val ):
            return str (int (mod_val ))
        return f"{mod_val :.4f}".rstrip ('0').rstrip ('.')

    return str (_eval_sys_var (v_name ,context ))


def eval_get_var(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    v_name = str(props.get("var_name", "")).strip()
    if not v_name:
        return ""
    if v_name in context:
        return context[v_name]
    return _eval_sys_var(v_name, context)


def eval_define_vars(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    input_val = self.get_input_value(node, 0, context)
    vars_str = str(_get_prop_value(props, "variables", "")).strip()
    if vars_str:
        self._apply_set_vars_to_context(vars_str, context, context.get("active_unit"))
    return str(input_val) if input_val is not None else ""


def eval_memory(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    mode =str (props .get ("mode","remember")).strip ().lower ()
    key_val =self .get_input_value (node ,0 ,context )
    if key_val =="":key_val =str (props .get ("key","ref")).strip ()

    input_val =self .get_input_value (node ,1 ,context )
    if input_val =="":input_val =str (props .get ("value",props .get ("default",""))).strip ()

    if "remember" in mode or mode == "save":
        return str (self .remember (key_val ,input_val ))
    else :
        return str (self .recall (key_val ,input_val ))
    return ""


def eval_main_loop(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    unit =context .get ('active_unit')
    if output_slot_index ==1 :
        return str (getattr (unit ,'i',1 )if unit else 1 )
    elif output_slot_index ==2 :
        return str (getattr (unit ,'n',1 )if unit else 1 )
    return ""


def eval_max_loop(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    props =node .get ("properties",{})
    var_name =str (props .get ("var_name","j")).strip ()or "j"
    if output_slot_index ==1 :
        return str (context .get (var_name ,context .get ('j',context .get ('fx_i',1 ))))
    elif output_slot_index ==2 :
        return str (context .get (var_name +'_max',context .get ('maxj',context .get ('fx_n',1 ))))
    return ""


def register_handlers(registry):
    registry.register(eval_loops_module, types=['Loops/Module', 'Module'], names=[], suffixes=[])
    registry.register(eval_sys_var, types=['Variables/Sys Var', 'Sys Var'], names=[], suffixes=[])
    registry.register(eval_get_var, types=['Variables/Get Var', 'Get Var'], names=[], suffixes=[])
    registry.register(eval_define_vars, types=['Variables/Define Vars', 'Define Vars'], names=['Define Vars'], suffixes=[])
    registry.register(eval_memory, types=['Variables/Memory', 'Memory'], names=[], suffixes=[])
    registry.register(eval_main_loop, types=['Loops/Main Loop', 'Main Loop'], names=[], suffixes=['/Main Loop'])
    registry.register(eval_max_loop, types=['Loops/MaxLoop', 'MaxLoop'], names=[], suffixes=['/MaxLoop'])
