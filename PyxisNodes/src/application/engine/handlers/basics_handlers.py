# -*- coding: utf-8 -*-
"""Data node evaluation handlers for Basics/* nodes."""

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

def eval_multi_random(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    modo =str (_get_prop_value (props ,"mode","R")).strip ()

    inputs_list =node .get ("inputs",[])
    connected_vals ={}
    for i ,input_obj in enumerate (inputs_list ):
        input_name =input_obj .get ("name","")
        val =self .get_input_value (node ,i ,context )
        if val !="":
            connected_vals [input_name ]=val 
            connected_vals [i ]=val 

    def get_rnd_param (name ,prop_key ,pos_idx ,default ):
        if name in connected_vals :
            return connected_vals [name ]
        if prop_key in connected_vals :
            return connected_vals [prop_key ]
        if pos_idx >=0 and pos_idx in connected_vals :
            return connected_vals [pos_idx ]
        return _get_prop_value (props ,prop_key ,_get_prop_value (props ,name ,default ))

    min_val =get_rnd_param ("Min","min",0 if modo not in ("Re",)else -1 ,"0")
    max_val =get_rnd_param ("Max","max",1 if modo not in ("Re","Rbool")else -1 ,"100")
    step =get_rnd_param ("Step","step",2 if modo not in ("Re","Rfake","Rcolor","Rbool")else -1 ,"1")
    options =get_rnd_param ("Options","options",0 if modo =="Re"else -1 ,"")
    counter =get_rnd_param ("Counter","counter",2 if modo =="Rfake"else -1 ,"")
    seed = get_rnd_param("Seed", "seed", -1, "")
    iterator_val = get_rnd_param("Iterator", "iterator", 4 if len(inputs_list) > 4 else -1, _get_prop_value(props, "by", ""))
    total_raw = get_rnd_param("Total (N)", "total", 3 if len(inputs_list) > 3 else -1, "1")

    from nodes .math_nodes import math_random_master 
    if output_slot_index == 1:
        n_val = max(1, int(round(float(_eval_num_expr(total_raw, context, 1)))))
        res_list = []
        for k in range(1, n_val + 1):
            step_counter = counter if (counter and str(counter).strip() != "") else str(k)
            res_list.append(str(math_random_master(context, mode=modo, min_val=min_val, max_val=max_val, step=step, options=options, counter=step_counter, seed=seed, iterator=iterator_val)))
        return ", ".join(res_list)

    return str(math_random_master(context, mode=modo, min_val=min_val, max_val=max_val, step=step, options=options, counter=counter, seed=seed, iterator=iterator_val))


def eval_basics_math(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try:
        inputs_list = node.get("inputs", [])
        kwargs = {}
        for i, inp_obj in enumerate(inputs_list):
            inp_prop = inp_obj.get("property") or inp_obj.get("name", "")
            val = self.get_input_value(node, i, context)
            if val == "":
                prop_val = _get_prop_value(props, inp_prop, "")
                if prop_val is None or str(prop_val).strip() == "":
                    if "value" in inp_obj and inp_obj["value"] is not None:
                        prop_val = inp_obj["value"]
                val = prop_val
            if inp_prop and val is not None and str(val).strip() != "":
                kwargs[str(inp_prop)] = val

        for k, v in props.items():
            if k not in kwargs:
                kwargs[k] = v

        from nodes.math_nodes import eval_math_node
        res = eval_math_node(context, node_id=node_id, **kwargs)
        if isinstance(res, tuple):
            idx = output_slot_index if 0 <= output_slot_index < len(res) else 0
            res = res[idx]
        if isinstance(res, bool):
            return "True" if res else "False"
        if isinstance(res, (int, float)):
            if abs(float(res)) < 1e-12:
                return "0"
            if float(res).is_integer():
                return str(int(round(res)))
            return f"{res:.6f}".rstrip("0").rstrip(".")
        return str(res)
    except Exception as e:
        import traceback
        print(f"[Pyxis Engine Error] Math node evaluation failed: {e}")
        traceback.print_exc()
        return "0"
    return ""


def eval_basics_text(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        inputs_list =node .get ("inputs",[])
        kwargs ={}
        for i ,inp_obj in enumerate (inputs_list ):
            inp_name =inp_obj .get ("name","")
            inp_prop =inp_obj .get ("property")or inp_name 
            val =self .get_input_value (node ,i ,context )
            if val =="":
                prop_val =str (_get_prop_value (props ,inp_prop ,_get_prop_value (props ,inp_name ,""))).strip ()
                if prop_val ==""and "value"in inp_obj and inp_obj ["value"]is not None :
                    prop_val =str (inp_obj ["value"]).strip ()
                val =prop_val 
            if val !="":
                if inp_name :
                    kwargs [str (inp_name )]=val 
                if inp_prop :
                    kwargs [str (inp_prop )]=val 

        for k ,v in props .items ():
            if k not in kwargs :
                kwargs [k ]=v 

        from nodes .text_nodes import eval_text_node 
        return str (eval_text_node (context ,**kwargs ))
    except Exception as e :
        import traceback 
        print (f"[Pyxis Engine Error] Text node evaluation failed: {e }")
        traceback .print_exc ()
        return ""
    return ""


def eval_basics_number(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    val_raw = str(_get_prop_value(props, "value", "0"))
    val_clean = val_raw.replace("\r\n", "").replace("\r", "").replace("\n", "")
    if not val_clean.strip():
        return "0"
    from string_evaluator import _split_top_level_commas
    parts = [p.strip() for p in _split_top_level_commas(val_clean) if p.strip()]
    if len(parts) > 1:
        eval_parts = []
        for p in parts:
            res = _eval_num_expr(p, context, default=0.0)
            if isinstance(res, (int, float)):
                eval_parts.append(str(int(res)) if float(res).is_integer() else f"{res:.4f}".rstrip('0').rstrip('.'))
            else:
                eval_parts.append(str(res))
        return ", ".join(eval_parts)
    else:
        res = _eval_num_expr(parts[0] if parts else val_clean, context, default=0.0)
        if isinstance(res, (int, float)):
            if float(res).is_integer():
                return str(int(res))
            return f"{res:.4f}".rstrip('0').rstrip('.')
        return str(res)
    return ""


def eval_basics_string(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    from string_evaluator import eval_string_template
    val_raw = str(_get_prop_value(props, "value", ""))
    val_clean = val_raw.replace("\r\n", "").replace("\r", "").replace("\n", "")
    return eval_string_template(val_clean, context)


def eval_dynamic_format(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        fmt =str (_get_prop_value (props ,"format",_get_prop_value (props ,"Formato","%s")))
        inputs_list =node .get ('inputs',[])
        inputs_count =len (inputs_list )

        values =[]
        for i in range (inputs_count ):
            val =self .get_input_value (node ,i ,context )
            if val is None or str (val )=="":
                prop_name =f"In{i +1 }"
                val =props .get (prop_name ,props .get (f"in{i +1 }",props .get (f"Entrada {i +1 }","")))
            values .append (str (val )if val is not None else "")

        if not values and "%"not in fmt :
            return fmt 

        def _format_entry (fmt_pattern ,arg_values ):
            specifiers =re .findall (r'%[0-9.-]*[sdfixX]',fmt_pattern )
            if specifiers :
                converted_values =[]
                for j ,spec in enumerate (specifiers ):
                    val_str =arg_values [j ]if j <len (arg_values )else ""
                    if spec .endswith (('d','i','x','X')):
                        try :
                            converted_values .append (int (float (_eval_num_expr (val_str ,context ,0 ))))
                        except Exception :
                            converted_values .append (0 )
                    elif spec .endswith ('f'):
                        try :
                            converted_values .append (float (_eval_num_expr (val_str ,context ,0.0 )))
                        except Exception :
                            converted_values .append (0.0 )
                    else :
                        converted_values .append (str (val_str ))

                while len (converted_values )<len (specifiers ):
                    converted_values .append ("")

                try :
                    return fmt_pattern %tuple (converted_values [:len (specifiers )])
                except Exception :
                    pass 


            res =fmt_pattern 
            for val in arg_values :
                if "%s"in res :
                    res =res .replace ("%s",str (val ),1 )
                else :
                    break 
            return res 


        val_lists =[]
        has_list =False 
        max_len =1 
        for v in values :
            s_v =str (v )
            if ","in s_v :
                parts =[p .strip ()for p in s_v .split (",")if p .strip ()]
                if len (parts )>1 :
                    has_list =True 
                    max_len =max (max_len ,len (parts ))
                    val_lists .append (parts )
                    continue 
            val_lists .append ([s_v ])

        if has_list :
            batch_res =[]
            for k in range (max_len ):
                k_args =[vlist [k %len (vlist )]if vlist else ""for vlist in val_lists ]
                batch_res .append (_format_entry (fmt ,k_args ))
            return ", ".join (batch_res )

        return _format_entry (fmt ,values )
    except Exception as e :
        return f"[Err Format: {e }]"
    return ""


def eval_color_picker(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        from utils import parse_color_to_rgb ,rgb_to_ass_color ,rgb_to_hex_color 
        colors =props .get ("colors")
        if not isinstance (colors ,list )or len (colors )==0 :
            colors =[]
            idx =0 
            while f"color_{idx }"in props :
                colors .append (props [f"color_{idx }"])
                idx +=1 
            if not colors :
                colors =[props .get ("color","#FFFFFF")]

        formats =props .get ("formats")
        if not isinstance (formats ,list )or len (formats )==0 :
            formats =[]
            idx =0 
            while f"format_{idx }"in props :
                formats .append (props [f"format_{idx }"])
                idx +=1 
            if not formats :
                formats =["ASS"]*len (colors )

        def _format_color (i ):
            c_hex =str (colors [i ]if i <len (colors )else "#FFFFFF").strip ()
            r ,g ,b =parse_color_to_rgb (c_hex )
            fmt =str (formats [i ]if i <len (formats )else "ASS").upper ()
            if fmt in ["HEX","HTML","#"]:
                return rgb_to_hex_color (r ,g ,b )
            else :
                return rgb_to_ass_color (r ,g ,b )


        try:
            slot_idx = int(output_slot_index) if output_slot_index is not None else 0
        except (ValueError, TypeError):
            slot_idx = 0

        if slot_idx == 0:
            palette = [_format_color(i) for i in range(len(colors))]
            return ", ".join(palette)
        else:
            swatch_idx = min(len(colors) - 1, max(0, slot_idx - 1))
            return _format_color(swatch_idx)
    except Exception as e :
        import traceback 
        print (f"[Pyxis Engine Error] Color Picker evaluation failed: {e }")
        traceback .print_exc ()
        return "&HFFFFFF&"
    return ""


def eval_concatenate(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    inputs_count = len(node.get('inputs', []))
    mode = str(_get_prop_value(props, "mode", "basic")).strip().lower()

    if mode in ("zip",):
        input_lists =[]
        for i in range (inputs_count ):
            inp_def =node .get ('inputs',[])[i ]if i <len (node .get ('inputs',[]))else {}
            has_link =inp_def .get ('link')is not None 

            wire_val =self .get_input_value (node ,i ,context )if has_link else None 
            box_prop =props .get (f"In{i +1 }",props .get (f"in{i +1 }",""))
            box_tag =str (box_prop ).strip ()if box_prop is not None else ""

            if has_link and wire_val is not None and str (wire_val ).strip ()!="":
                if isinstance (wire_val ,(list ,tuple )):
                    raw_items =[x for x in wire_val if x is not None and str (x ).strip ()!=""]
                else :
                    raw_items =_split_tokens_respecting_delimiters (str (wire_val ))

                if box_tag !="":
                    items =[_format_tagged_item (box_tag ,x )for x in raw_items ]
                else :
                    items =[str (x ).strip ()for x in raw_items if str (x ).strip ()!=""]
                input_lists .append (items )
            else :
                if box_tag !="":
                    raw_items =_split_tokens_respecting_delimiters (box_tag )
                    input_lists .append ([str (x ).strip ()for x in raw_items if str (x ).strip ()!=""])
                else :
                    input_lists .append ([])

        active_lists =[l for l in input_lists if len (l )>0 ]
        if not active_lists :
            return ""

        multi_lens =[len (l )for l in active_lists if len (l )>1 ]
        num_kfs =min (multi_lens )if multi_lens else 1 

        keyframes =[]
        for k in range (num_kfs ):
            kf_parts =[]
            for l in active_lists :
                item =l [k ]if len (l )>1 else l [0 ]
                if item :
                    kf_parts .append (item )
            keyframes .append ("".join (kf_parts ))

        return ", ".join (keyframes )

    else :
        static_an_match = None
        for j in range(inputs_count):
            box_prop = props.get(f"In{j + 1}", props.get(f"in{j + 1}", ""))
            if box_prop:
                m_box = re.findall(r'\\an([1-9])', str(box_prop))
                if m_box:
                    static_an_match = int(m_box[-1])
        if static_an_match is not None and isinstance(context, dict):
            context['_active_an'] = static_an_match

        values =[]
        for i in range (inputs_count ):
            val =self .get_input_value (node ,i ,context )
            if val =="":
                val =props .get (f"In{i +1 }",props .get (f"in{i +1 }",""))
            if val !="":
                values .append (str (val ))
        sep = str(_get_prop_value(props, "separator", "nil")).strip().lower()
        if sep in ("nil","","none"):
            sep_char =""
        elif sep in ("space","espacio"," "):
            sep_char =" "
        elif sep in ("comma","coma",","):
            sep_char =","
        elif sep in ("semicolon","punto_coma","punto y coma",";"):
            sep_char =";"
        elif sep in ("newline","salto","\\n","\n","enter"):
            sep_char ="\n"
        else :
            sep_char =sep 
        return sep_char .join (values )
    return ""


def eval_builder(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try:
        from nodes.text_nodes import builder_extract_items
        from clipper_engine import ClipperEngine
        from string_evaluator import eval_string_template, tokenize_ass_tags
        from nodes.math_nodes import PyxisByDispatcher

        mode_val = str(_get_prop_value(props, "mode", "text")).strip().lower()
        sub_mode_val = str(_get_prop_value(props, "sub_mode", "splitter")).strip().lower()
        split_by_val = str(_get_prop_value(props, "split_by", "syl")).strip().lower()
        source_val = str(_get_prop_value(props, "source", "active_unit")).strip().lower()
        repeat_val = str(_get_prop_value(props, "repeat", "2")).strip()
        custom_text_val = str(_get_prop_value(props, "custom_text", ""))
        delim_val = str(_get_prop_value(props, "delim", ","))
        shape_layout_val = str(_get_prop_value(props, "shape_layout", "auto")).strip().lower()
        shape_split_val = str(_get_prop_value(props, "shape_split_mode", "subpaths")).strip().lower()

        # inject_r boolean resolution
        inject_r_raw = _get_prop_value(props, "inject_r", True)
        if isinstance(inject_r_raw, str):
            inject_r = inject_r_raw.strip().lower() in ("true", "1", "yes", "on")
        else:
            inject_r = bool(inject_r_raw)

        # Identify 'Tags' port vs item data ports (In1, In2, Items, etc.)
        inputs_list = node.get("inputs", [])
        tags_port_idx = None
        item_ports = []

        if inputs_list:
            for p_idx, inp in enumerate(inputs_list):
                p_name = str(inp.get("name", "")).strip().lower()
                p_prop = str(inp.get("property", "")).strip().lower()
                if p_name == "tags" or p_prop == "tags":
                    tags_port_idx = p_idx
                elif p_name in ("repeat", "repeticiones", "text", "custom_text") or p_prop in ("repeat", "custom_text"):
                    continue
                else:
                    item_ports.append((p_idx, inp))
        else:
            tags_port_idx = 0

        # Collect values from connected item ports or inline properties
        collected_items = []
        for p_idx, inp in item_ports:
            val = None
            if self.is_port_connected(node, p_idx):
                val = self.get_input_value(node, p_idx, context)
            if val is None or val == "":
                p_name = inp.get("property") or inp.get("name")
                val = _get_prop_value(props, p_name, "")
            if val is not None and (not isinstance(val, str) or val != ""):
                collected_items.append(val)

        if not collected_items:
            # Fallback to legacy single "Items" / "items" inline property
            inline_items = _get_prop_value(props, "Items", _get_prop_value(props, "items", ""))
            if inline_items != "":
                collected_items.append(inline_items)

        items_in_param = collected_items if collected_items else None

        items_list, manifest, first_prefix = builder_extract_items(
            context=context,
            items_in=items_in_param,
            mode=mode_val,
            sub_mode=sub_mode_val,
            split_by=split_by_val,
            source=source_val,
            repeat=repeat_val,
            custom_text=custom_text_val,
            delim=delim_val,
            shape_layout=shape_layout_val,
            shape_split_mode=shape_split_val,
        )

        if isinstance(context, dict):
            context["_builder_manifest"] = {
                "total_pieces": len(items_list),
                "pieces": manifest,
            }

        if output_slot_index == 1:
            return items_list

        if not items_list:
            return ""

        bu_n = len(items_list)
        if isinstance(context, dict) and not isinstance(context.get("_scoped_rnd_cache"), dict):
            context["_scoped_rnd_cache"] = {}

        # Pre-pass: Evaluate Tags per block and collect all upstream and block tags
        block0_pos = None
        parsed_blocks_data = []

        for idx, item_val in enumerate(items_list):
            bu_i = idx + 1
            loop_context = context.copy() if isinstance(context, dict) else {}
            loop_context["bu_i"] = bu_i
            loop_context["bu_n"] = bu_n
            loop_context["max_bu"] = bu_n
            loop_context["fx_i"] = bu_i
            loop_context["fx_n"] = bu_n
            loop_context["fx"] = FxContext(loop_context)
            loop_context["by"] = PyxisByDispatcher(loop_context)

            # Re-apply active user variables from Define Vars now that bu_i, bu_n and max_bu are bound
            active_vars = loop_context.get("_active_set_vars", [])
            for v_str in active_vars:
                self._apply_set_vars_to_context(
                    v_str, loop_context, loop_context.get("active_unit") or loop_context.get("line")
                )

            # 1. Tags evaluated from Builder's 'Tags' input
            raw_tags_k = ""
            if tags_port_idx is not None and self.is_port_connected(node, tags_port_idx):
                raw_tags_k = self.get_input_value(node, tags_port_idx, loop_context)
            if not raw_tags_k:
                raw_tags_k = _get_prop_value(props, "Tags", _get_prop_value(props, "tags", ""))

            if isinstance(raw_tags_k, (list, tuple)):
                raw_tags_k = raw_tags_k[min(idx, len(raw_tags_k) - 1)] if raw_tags_k else ""

            eval_tags_k = eval_string_template(str(raw_tags_k), loop_context) if raw_tags_k else ""
            eval_tags_k = str(eval_tags_k or "").strip()

            # 2. Upstream tags inherited from the item itself (e.g. Animation, Slicer)
            m_entry = manifest[idx] if idx < len(manifest) else {}
            upstream_tags = str(m_entry.get("tags") or "").strip()
            if not upstream_tags and idx == 0 and first_prefix:
                upstream_tags = str(first_prefix).strip()

            # Strip curly braces from both tag sources and tokenize independently
            clean_upstream = re.sub(r"[{}]+", "", upstream_tags).strip() if upstream_tags else ""
            clean_eval_tags = re.sub(r"[{}]+", "", eval_tags_k).strip() if eval_tags_k else ""

            upstream_tokens = tokenize_ass_tags(clean_upstream) if clean_upstream else []
            block_tokens = tokenize_ass_tags(clean_eval_tags) if clean_eval_tags else []

            # Evaluate which tokens to keep and which to discard:
            # - Discard structural drawing/reset tags (\r, \p) as Builder manages them
            # - Merge positional/alignment tags by collision_key (block_tokens override upstream_tokens)
            # - Collect cumulative transform tags (\t)
            # - Merge style tags by collision_key (block_tokens override upstream_tokens, preserving non-colliding upstream tags)
            pos_map = {}
            style_map = {}
            transform_tokens = []

            for tok in upstream_tokens:
                if tok.collision_key in ("pos_move", "pos", "move", "an", "org") or tok.name in ("pos", "move", "an", "a", "org"):
                    pos_map[tok.collision_key] = tok
                elif tok.is_transform:
                    transform_tokens.append(tok)
                elif tok.name not in ("r", "p"):
                    style_map[tok.collision_key] = tok

            for tok in block_tokens:
                if tok.collision_key in ("pos_move", "pos", "move", "an", "org") or tok.name in ("pos", "move", "an", "a", "org"):
                    pos_map[tok.collision_key] = tok
                elif tok.is_transform:
                    transform_tokens.append(tok)
                elif tok.name not in ("r", "p"):
                    style_map[tok.collision_key] = tok

            pos_tokens = list(pos_map.values())
            style_tokens = list(style_map.values())

            # Positional coordination
            if idx == 0:
                for ptok in pos_tokens:
                    m_p = re.search(r"\\pos\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)", ptok.raw)
                    if m_p:
                        block0_pos = (float(m_p.group(1)), float(m_p.group(2)))
                        break
                if block0_pos is None and isinstance(context, dict):
                    u_ref = context.get("active_unit") or context.get("syl") or context.get("line")
                    if u_ref is not None:
                        block0_pos = (
                            float(context.get("pos_x", getattr(u_ref, "x", getattr(u_ref, "center", 0.0)))),
                            float(context.get("pos_y", getattr(u_ref, "y", getattr(u_ref, "middle", 0.0)))),
                        )
            else:
                for ptok in pos_tokens:
                    m_p = re.search(r"\\pos\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)", ptok.raw)
                    if m_p and mode_val == "shape" and block0_pos is not None:
                        cur_px = float(m_p.group(1))
                        cur_py = float(m_p.group(2))
                        dx_p = cur_px - block0_pos[0]
                        dy_p = cur_py - block0_pos[1]
                        if abs(dx_p) > 1e-4 or abs(dy_p) > 1e-4:
                            item_val = ClipperEngine.transform_shape(
                                item_val, mode="Offset", offset_x=dx_p, offset_y=dy_p
                            )

            parsed_blocks_data.append({
                "item_val": item_val,
                "pos_tokens": pos_tokens,
                "transform_tokens": transform_tokens,
                "style_tokens": style_tokens,
            })

        # Deduplicate transforms across all blocks
        all_transforms = []
        seen_transforms = set()
        for b_data in parsed_blocks_data:
            for t_tok in b_data["transform_tokens"]:
                norm_t = t_tok.raw.strip().replace(" ", "")
                if norm_t not in seen_transforms:
                    seen_transforms.add(norm_t)
                    all_transforms.append(t_tok.raw.strip())

        # Build final dialogue stream
        blocks = []
        active_style_state = {}
        for idx, b_data in enumerate(parsed_blocks_data):
            item_val = b_data["item_val"]
            style_str = "".join(tok.raw.strip() for tok in b_data["style_tokens"])
            trans_str = "".join(tok.raw.strip() for tok in b_data["transform_tokens"])

            if idx == 0:
                for tok in b_data["style_tokens"]:
                    active_style_state[tok.collision_key] = tok.raw.strip()
                pos_str = "".join(tok.raw.strip() for tok in b_data["pos_tokens"])
                if inject_r:
                    head_trans = trans_str if trans_str else "".join(all_transforms)
                    if mode_val == "shape":
                        p1_str = "" if re.search(r"\\p[1-9]", style_str + pos_str) else r"\p1"
                        fscx_str = "" if re.search(r"\\fscx", style_str) else r"\fscx100"
                        fscy_str = "" if re.search(r"\\fscy", style_str) else r"\fscy100"
                        head_tags = f"{p1_str}{fscx_str}{fscy_str}{pos_str}{style_str}{head_trans}"
                    else:
                        head_tags = f"{pos_str}{style_str}{head_trans}"
                    blocks.append(f"{{{head_tags}}}{item_val}" if head_tags else f"{item_val}")
                else:
                    # inject_r == False: all deduplicated transforms go strictly into header after static styles
                    all_trans_str = "".join(all_transforms)
                    if mode_val == "shape":
                        p1_str = "" if re.search(r"\\p[1-9]", style_str + pos_str) else r"\p1"
                        fscx_str = "" if re.search(r"\\fscx", style_str) else r"\fscx100"
                        fscy_str = "" if re.search(r"\\fscy", style_str) else r"\fscy100"
                        head_tags = f"{p1_str}{fscx_str}{fscy_str}{pos_str}{style_str}{all_trans_str}"
                    else:
                        head_tags = f"{pos_str}{style_str}{all_trans_str}"
                    blocks.append(f"{{{head_tags}}}{item_val}" if head_tags else f"{item_val}")
            else:
                # Subsequent blocks (idx >= 1)
                if inject_r:
                    # Re-inject \r, \p1\fscx\fscy, global animation transforms, plus piece specific styles
                    blk_trans = trans_str if trans_str else "".join(all_transforms)
                    if mode_val == "shape":
                        p1_str = "" if re.search(r"\\p[1-9]", style_str) else r"\p1"
                        fscx_str = "" if re.search(r"\\fscx", style_str) else r"\fscx100"
                        fscy_str = "" if re.search(r"\\fscy", style_str) else r"\fscy100"
                        blk_tags = f"\\r{p1_str}{fscx_str}{fscy_str}{style_str}{blk_trans}"
                    else:
                        blk_tags = f"\\r{style_str}{blk_trans}"
                    blocks.append(f"{{{blk_tags}}}{item_val}")
                else:
                    # inject_r == False: continuous stream, no \r, no transforms; emit only changed static style overrides
                    delta_tokens = []
                    for tok in b_data["style_tokens"]:
                        raw_t = tok.raw.strip()
                        if active_style_state.get(tok.collision_key) != raw_t:
                            delta_tokens.append(raw_t)
                            active_style_state[tok.collision_key] = raw_t
                    delta_style_str = "".join(delta_tokens)
                    if delta_style_str:
                        blocks.append(f"{{{delta_style_str}}}{item_val}")
                    else:
                        blocks.append(f"{item_val}")

        return "".join(blocks)
    except Exception as e:
        import traceback
        print(f"[Pyxis Engine Error] Builder evaluation failed: {e}")
        traceback.print_exc()
        return ""
        traceback.print_exc()
        return ""
    return ""


def register_handlers(registry):
    registry.register(eval_multi_random, types=['Basics/MultiRandom', 'MultiRandom', 'Math/MultiRandom'], names=['MultiRandom'], suffixes=[])
    registry.register(eval_basics_math, types=['Basics/Math'], names=[], suffixes=[])
    registry.register(eval_basics_text, types=['Basics/Text', 'Text'], names=['Text'], suffixes=[])
    registry.register(eval_basics_number, types=['Basics/Number', 'Number'], names=['Number'], suffixes=[])
    registry.register(eval_basics_string, types=['Basics/String', 'String'], names=['String'], suffixes=[])
    registry.register(eval_dynamic_format, types=['Basics/Dynamic Format', 'Dynamic Format', 'String/Dynamic Format'], names=['Dynamic Format'], suffixes=[])
    registry.register(eval_color_picker, types=['Basics/Color Picker', 'Color Picker'], names=['Color Picker'], suffixes=[])
    registry.register(eval_concatenate, types=['Basics/Concatenate', 'Concatenate', 'Functions/Concatenate', 'Text/Concatenate'], names=['Concatenate'], suffixes=[])
    registry.register(eval_builder, types=['Basics/Builder', 'Builder'], names=['Builder'], suffixes=[])
