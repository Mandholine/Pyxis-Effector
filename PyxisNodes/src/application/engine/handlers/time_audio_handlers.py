# -*- coding: utf-8 -*-
"""Data node evaluation handlers for Time/* and Audio/* nodes."""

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

def eval_retime(self, node_id, node, props, context, output_slot_index=0):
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
            if k not in kwargs:
                kwargs[k] = v

        kwargs["output_slot_index"] = output_slot_index
        from nodes.time_nodes import eval_retime_node
        res = eval_retime_node(context, **kwargs)
        return res
    except Exception as e:
        import traceback
        print(f"[Pyxis Engine Error] Retime node evaluation failed: {e}")
        traceback.print_exc()
        return ""
    return ""


def eval_time_synced(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        line =None 
        if isinstance (context ,dict ):
            line =context .get ('line')or context .get ('active_line')
            if not line and context .get ('active_unit'):
                line =getattr (context ['active_unit'],'line',None )

        inputs_list = node.get('inputs', [])
        def _get_synced_input(prop_key, default_val, port_idx):
            if self.is_port_connected(node, port_idx):
                return self.get_input_value(node, port_idx, context)
            val = _get_prop_value(props, prop_key, "")
            if val != "":
                return str(val)
            return str(default_val)

        p_const_raw = _get_synced_input("progression_const", "0", 0)
        p_const = _eval_num_expr(p_const_raw, context, 0.0)

        fade_raw = _get_synced_input("fade_dur", "300", 1)
        fade_dur = _eval_num_expr(fade_raw, context, 300.0)

        max_add_raw = _get_synced_input("max_added_time", "2000", 2)
        max_add = _eval_num_expr(max_add_raw, context, 2000.0)

        delay_raw = _get_synced_input("delay_ms", "250", 3)
        delay = _eval_num_expr(delay_raw, context, 250.0)

        thresh_raw = _get_synced_input("max_gap_threshold", "3000", 4)
        max_gap = _eval_num_expr(thresh_raw, context, 3000.0)

        mode = str(_get_prop_value(props, "mode", "order")).strip().lower()

        from nodes .time_nodes import time_synchronized_extra_node 
        res_val = time_synchronized_extra_node(
            context,
            progression_const=p_const,
            fade_dur=fade_dur,
            max_added_time=max_add,
            delay_ms=delay,
            max_gap_threshold=max_gap,
            mode=mode,
            output_slot_index=output_slot_index
        )

        return str(round(float(res_val), 2))
    except Exception as e:
        return f"[Err Synced: {e}]"
    return ""


def eval_audio_modulator(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        def get_val (port_name_or_aliases ,default_val =""):
            return self ._get_node_input_or_prop (node ,props ,port_name_or_aliases ,context ,default_val )

        audio_path_raw =get_val (["Audio Path","audio_path"],"")
        tag_raw =get_val (["Tag","tag_name"],"fscy")
        min_raw =get_val (["Min Val","min_val"],"100")
        max_raw =get_val (["Max Val","max_val"],"160")
        gain_raw =get_val (["Gain","gain"],"1.0")
        step_raw =get_val (["Step ms","step_ms"],"41.7")
        smooth_raw =get_val (["Smoothing","smoothing"],"0.2")
        min_hz_raw =get_val (["Min Hz","min_hz"],"20")
        max_hz_raw =get_val (["Max Hz","max_hz"],"250")
        start_time_raw =get_val (["Start Time","start_time"],"")
        end_time_raw =get_val (["End Time","end_time"],"")
        modo_raw =str (_get_prop_value (props ,"mode","rms")).strip ().lower ()

        from nodes .audio_nodes import audio_modulator_master 
        res =audio_modulator_master (
        context =context ,
        audio_path =audio_path_raw ,
        tag_name =tag_raw ,
        min_val =min_raw ,
        max_val =max_raw ,
        gain =gain_raw ,
        step_ms =step_raw ,
        smoothing =smooth_raw ,
        mode =modo_raw ,
        min_hz =min_hz_raw ,
        max_hz =max_hz_raw ,
        start_time =start_time_raw ,
        end_time =end_time_raw ,
        output_slot_index =output_slot_index 
        )
        if output_slot_index ==2 and isinstance (res ,list ):
            return res 
        return str (res )
    except Exception as e :
        return f"[Err Modulator: {e}]"
    return ""


def eval_audio_waveform(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        def get_val (port_name_or_aliases ,default_val =""):
            return self ._get_node_input_or_prop (node ,props ,port_name_or_aliases ,context ,default_val )

        audio_path_raw =get_val (["Audio Path","audio_path"],"")
        ancho_raw =get_val (["Width","width"],"400")
        alto_raw =get_val (["Height","height"],"60")
        muestras_raw =get_val (["Samples","samples"],"32")
        gain_raw =get_val (["Gain","gain"],"1.0")
        grosor_raw =get_val (["Thickness","thickness"],"2")
        escala_raw =get_val (["Scale","scale"],"1.0")
        min_hz_raw =get_val (["Min Hz","min_hz","f_min"],"20")
        max_hz_raw =get_val (["Max Hz","max_hz","f_max"],"16000")
        smoothing_raw =get_val (["Smoothing","smoothing"],"0.2")
        start_time_raw =get_val (["Start Time","start_time","st"],"")
        end_time_raw =get_val (["End Time","end_time","et"],"")
        anchor_raw =get_val (["Anchor","anchor"],"center")
        modo_raw =str (_get_prop_value (props ,"mode",_get_prop_value (props ,"modo","oscilloscope"))).strip ().lower ()

        from nodes .audio_nodes import audio_waveform_master 
        res =audio_waveform_master (
        context =context ,
        audio_path =audio_path_raw ,
        mode =modo_raw ,
        width =ancho_raw ,
        height =alto_raw ,
        samples =muestras_raw ,
        gain =gain_raw ,
        thickness =grosor_raw ,
        min_hz =min_hz_raw ,
        max_hz =max_hz_raw ,
        scale =escala_raw ,
        smoothing =smoothing_raw ,
        start_time =start_time_raw ,
        end_time =end_time_raw ,
        anchor =anchor_raw ,
        output_slot_index =output_slot_index 
        )
        if output_slot_index in (2 ,3 ,4 )and isinstance (res ,list ):
            return res 
        return str (res )
    except Exception as e :
        return f"[Err Waveform: {e}]"
    return ""


def register_handlers(registry):
    registry.register(eval_retime, types=['Retime', 'Time/Retime'], names=['Retime'], suffixes=[])
    registry.register(eval_time_synced, types=['Time/Synced', 'Synced'], names=[], suffixes=[])
    registry.register(eval_audio_modulator, types=['Audio/Modulator', 'Modulator'], names=[], suffixes=[])
    registry.register(eval_audio_waveform, types=['Audio/Waveform', 'Waveform'], names=[], suffixes=[])
