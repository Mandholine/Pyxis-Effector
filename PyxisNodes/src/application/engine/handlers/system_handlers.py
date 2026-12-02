# -*- coding: utf-8 -*-
"""Data node evaluation handlers for System/* nodes."""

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

def eval_script_code(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    script = props.get("script", "")
    language = props.get("language", "Python")
    inputs_list = node.get("inputs", [])
    inputs_map = {}
    for idx in range(1, 17):
        inputs_map[f"in{idx}"] = ""
        inputs_map[f"in_{idx}"] = ""

    data_port_idx = 1
    for i, input_obj in enumerate(inputs_list):
        input_name = input_obj.get("name", "")
        if input_name in ["Loop In", "Loop / Domain", "Loop", "loop"]:
            continue
        val = self.get_input_value(node, i, context)
        if val == "":
            val = str(_get_prop_value(props, input_name, "")).strip()
        if input_name:
            inputs_map[input_name] = val
            inputs_map[input_name.lower()] = val
        inputs_map[f"in{data_port_idx}"] = val
        inputs_map[f"in_{data_port_idx}"] = val
        data_port_idx += 1

    from nodes.code_nodes import code_script_master
    main_res = code_script_master(context, script=script, language=language, **inputs_map)

    return main_res


def eval_benchmark_math(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        inputs = node.get('inputs', [])
        val_in = ""
        iter_raw = ""
        if inputs and len(inputs) == 1:
            iter_raw = self.get_input_value(node, 0, context)
        else:
            val_in = self.get_input_value(node, 0, context)
            iter_raw = self.get_input_value(node, 1, context)

        if val_in == "": val_in = str(_get_prop_value(props, "val_in", _get_prop_value(props, "value", "")))
        if iter_raw == "": iter_raw = _get_prop_value(props, "iterations", "10000")
        iterations = max(1, int(_eval_num_expr(iter_raw, context, 10000.0)))

        complexity = str(_get_prop_value(props, "complexity", "Heavy Math (Trig + Sqrt)"))

        import math ,time 
        t0 =time .perf_counter ()
        acc =1.0 

        if "Prime"in complexity :
            count =0 
            for n in range (2 ,iterations +500 ):
                is_prime =True 
                for i in range (2 ,int (math .isqrt (n ))+1 ):
                    if n %i ==0 :
                        is_prime =False 
                        break 
                if is_prime :count +=1 
            acc =count 
        elif "Matrix"in complexity :
            dim =25 
            A =[[(i +j *0.1 )for j in range (dim )]for i in range (dim )]
            B =[[(i *0.2 -j )for j in range (dim )]for i in range (dim )]
            for _ in range (max (1 ,iterations //200 )):
                C =[[sum (A [i ][k ]*B [k ][j ]for k in range (dim ))for j in range (dim )]for i in range (dim )]
                acc +=C [0 ][0 ]
        else :
            for i in range (1 ,iterations +1 ):
                acc +=math .sin (i )*math .cos (i )+math .sqrt (i )

        elapsed_ms =(time .perf_counter ()-t0 )*1000.0 

        if output_slot_index ==1 :return f"{elapsed_ms :.2f}"
        return str (val_in )if val_in !=""else f"[Bench: {elapsed_ms :.2f}ms]"
    except Exception as e :
        return f"[Err Bench: {e }]"
    return ""


def register_handlers(registry):
    registry.register(eval_script_code, types=['System/Script Code', 'Script Code'], names=[], suffixes=[])
    registry.register(eval_benchmark_math, types=['System/Benchmark Math', 'Benchmark Math'], names=[], suffixes=[])
