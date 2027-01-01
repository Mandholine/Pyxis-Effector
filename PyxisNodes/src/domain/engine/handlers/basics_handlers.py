# -*- coding: utf-8 -*-
"""Data node evaluation handlers for canonical Basics/* nodes."""

from __future__ import annotations

import re

from domain.engine.ass_tags import _format_tagged_item, _split_tokens_respecting_delimiters
from domain.engine.context import FxContext, _eval_num_expr, _eval_number_node_value, _get_prop_value
from domain.engine.registry import NodeHandlerRegistry, collect_node_kwargs


def eval_number(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Basics/Number`` scalar or comma-separated expression list."""
    return _eval_number_node_value(props, context)


def eval_string(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Basics/String`` inline template without physical newlines."""
    from domain.property_schema import resolve_property_value

    val_raw = _get_prop_value(props, "value", "")
    return resolve_property_value("Basics/String", "value", val_raw, context, node_id=node_id, force_mode="B")


def eval_text(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Basics/Text`` string transformation operations."""
    try:
        kwargs = collect_node_kwargs(self, node, props, context)
        for k, v in props.items():
            if k not in kwargs:
                kwargs[k] = v

        from domain.nodes.text_nodes import eval_text_node

        return str(eval_text_node(context, **kwargs))
    except Exception as e:
        import traceback

        print(f"[Pyxis Engine Error] Text node evaluation failed: {e}")
        traceback.print_exc()
        return ""


def eval_color_picker(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Basics/Color Picker`` swatch palette in ASS or Hex format."""
    try:
        from domain.utils import parse_color_to_rgb, rgb_to_ass_color, rgb_to_hex_color

        colors = props.get("colors")
        if not isinstance(colors, list) or len(colors) == 0:
            colors = []
            idx = 0
            while f"color_{idx}" in props:
                colors.append(props[f"color_{idx}"])
                idx += 1
            if not colors:
                colors = [props.get("color", "#FFFFFF")]

        formats = props.get("formats")
        if not isinstance(formats, list) or len(formats) == 0:
            formats = []
            idx = 0
            while f"format_{idx}" in props:
                formats.append(props[f"format_{idx}"])
                idx += 1
            if not formats:
                formats = ["ASS"] * len(colors)

        def _format_color(i):
            from domain.property_schema import resolve_color_value
            c_raw = colors[i] if i < len(colors) else "#FFFFFF"
            c_ass = resolve_color_value(c_raw, context, default="#FFFFFF")
            r, g, b = parse_color_to_rgb(c_ass)
            fmt = str(formats[i] if i < len(formats) else "ASS").upper()
            if fmt in ("HEX", "HTML", "#"):
                return rgb_to_hex_color(r, g, b)
            return rgb_to_ass_color(r, g, b)

        try:
            slot_idx = int(output_slot_index) if output_slot_index is not None else 0
        except (ValueError, TypeError):
            slot_idx = 0

        if slot_idx == 0:
            palette = [_format_color(i) for i in range(len(colors))]
            return ", ".join(palette)
        swatch_idx = min(len(colors) - 1, max(0, slot_idx - 1))
        return _format_color(swatch_idx)
    except Exception as e:
        import traceback

        print(f"[Pyxis Engine Error] Color Picker evaluation failed: {e}")
        traceback.print_exc()
        return "&HFFFFFF&"


def eval_math(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Basics/Math`` operations across its 6 canonical categories."""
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

        from domain.nodes.math_nodes import eval_math_node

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


def eval_multirandom(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Basics/MultiRandom`` stochastic scalar or batch outputs."""
    mode = str(_get_prop_value(props, "mode", "R")).strip()

    inputs_list = node.get("inputs", [])
    connected_vals = {}
    for i, input_obj in enumerate(inputs_list):
        input_name = input_obj.get("name", "")
        val = self.get_input_value(node, i, context)
        if val != "":
            connected_vals[input_name] = val
            connected_vals[i] = val

    def get_rnd_param(name, prop_key, pos_idx, default):
        if name in connected_vals:
            return connected_vals[name]
        if prop_key in connected_vals:
            return connected_vals[prop_key]
        if pos_idx >= 0 and pos_idx in connected_vals:
            return connected_vals[pos_idx]
        return _get_prop_value(props, prop_key, _get_prop_value(props, name, default))

    min_val = get_rnd_param("Min", "min", 0 if mode not in ("Re",) else -1, "0")
    max_val = get_rnd_param("Max", "max", 1 if mode not in ("Re", "Rbool") else -1, "100")
    step = get_rnd_param("Step", "step", 2 if mode not in ("Re", "Rfake", "Rcolor", "Rbool") else -1, "1")
    options = get_rnd_param("Options", "options", 0 if mode == "Re" else -1, "")
    counter = get_rnd_param("Counter", "counter", 2 if mode == "Rfake" else -1, "")
    seed = get_rnd_param("Seed", "seed", -1, "")
    iterator_val = get_rnd_param("Iterator", "iterator", 4 if len(inputs_list) > 4 else -1, _get_prop_value(props, "by", ""))
    total_raw = get_rnd_param("Total (N)", "total", 3 if len(inputs_list) > 3 else -1, "1")

    from domain.nodes.math_nodes import math_random_master

    if output_slot_index == 1:
        n_val = max(1, int(round(float(_eval_num_expr(total_raw, context, 1)))))
        res_list = []
        for k in range(1, n_val + 1):
            step_counter = counter if (counter and str(counter).strip() != "") else str(k)
            res_list.append(
                str(
                    math_random_master(
                        context,
                        mode=mode,
                        min_val=min_val,
                        max_val=max_val,
                        step=step,
                        options=options,
                        counter=step_counter,
                        seed=seed,
                        iterator=iterator_val,
                    )
                )
            )
        return ", ".join(res_list)

    return str(
        math_random_master(
            context,
            mode=mode,
            min_val=min_val,
            max_val=max_val,
            step=step,
            options=options,
            counter=counter,
            seed=seed,
            iterator=iterator_val,
        )
    )


def eval_concatenate(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Basics/Concatenate`` in basic separator or zip keyframe mode."""
    from domain.property_schema import resolve_port_or_prop, resolve_property_value

    inputs_count = len(node.get("inputs", []))
    mode = str(_get_prop_value(props, "mode", "basic")).strip().lower()

    if mode == "zip":
        input_lists = []
        for i in range(inputs_count):
            inp_def = node.get("inputs", [])[i] if i < len(node.get("inputs", [])) else {}
            has_link = inp_def.get("link") is not None

            wire_val = self.get_input_value(node, i, context) if has_link else None
            prop_key = f"In{i + 1}"
            box_prop = props.get(prop_key, "")
            box_tag = (
                str(resolve_property_value("Basics/Concatenate", prop_key, box_prop, context, node_id=node_id)).strip()
                if box_prop
                else ""
            )

            if has_link and wire_val is not None and str(wire_val).strip() != "":
                if isinstance(wire_val, (list, tuple)):
                    raw_items = [x for x in wire_val if x is not None and str(x).strip() != ""]
                else:
                    raw_items = _split_tokens_respecting_delimiters(str(wire_val))

                if box_tag != "":
                    items = [_format_tagged_item(box_tag, x) for x in raw_items]
                else:
                    items = [str(x).strip() for x in raw_items if str(x).strip() != ""]
                input_lists.append(items)
            else:
                if box_tag != "":
                    raw_items = _split_tokens_respecting_delimiters(box_tag)
                    input_lists.append([str(x).strip() for x in raw_items if str(x).strip() != ""])
                else:
                    input_lists.append([])

        active_lists = [lst for lst in input_lists if len(lst) > 0]
        if not active_lists:
            return ""

        multi_lens = [len(lst) for lst in active_lists if len(lst) > 1]
        num_kfs = min(multi_lens) if multi_lens else 1

        keyframes = []
        for k in range(num_kfs):
            kf_parts = []
            for lst in active_lists:
                item = lst[k] if len(lst) > 1 else lst[0]
                if item:
                    kf_parts.append(item)
            keyframes.append("".join(kf_parts))

        return ", ".join(keyframes)

    static_an_match = None
    for j in range(inputs_count):
        box_prop = props.get(f"In{j + 1}", "")
        if box_prop:
            m_box = re.findall(r"\\an([1-9])", str(box_prop))
            if m_box:
                static_an_match = int(m_box[-1])
    if static_an_match is not None and isinstance(context, dict):
        context["_active_an"] = static_an_match

    values = []
    for i in range(inputs_count):
        val = resolve_port_or_prop(self, node, i, f"In{i + 1}", context, default="")
        if val != "":
            values.append(str(val))
    sep = str(_get_prop_value(props, "separator", "nil")).strip().lower()
    sep_map = {
        "nil": "",
        "space": " ",
        "comma": ",",
        "semicolon": ";",
        "newline": "\n",
    }
    sep_char = sep_map.get(sep, "")
    return sep_char.join(values)


def eval_dynamic_format(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Basics/Dynamic Format`` printf-style formatting over scalar or batch inputs."""
    try:
        from domain.property_schema import resolve_port_or_prop

        fmt = str(_get_prop_value(props, "format", "%s"))
        inputs_list = node.get("inputs", [])
        inputs_count = len(inputs_list)

        values = []
        for i in range(inputs_count):
            val = resolve_port_or_prop(self, node, i, f"In{i + 1}", context, default="")
            values.append(str(val) if val is not None else "")

        if not values and "%" not in fmt:
            return fmt

        def _format_entry(fmt_pattern, arg_values):
            specifiers = re.findall(r"%[0-9.-]*[sdfixX]", fmt_pattern)
            if specifiers:
                converted_values = []
                for j, spec in enumerate(specifiers):
                    val_str = arg_values[j] if j < len(arg_values) else ""
                    if spec.endswith(("d", "i", "x", "X")):
                        try:
                            converted_values.append(int(float(_eval_num_expr(val_str, context, 0))))
                        except Exception:
                            converted_values.append(0)
                    elif spec.endswith("f"):
                        try:
                            converted_values.append(float(_eval_num_expr(val_str, context, 0.0)))
                        except Exception:
                            converted_values.append(0.0)
                    else:
                        converted_values.append(str(val_str))

                while len(converted_values) < len(specifiers):
                    converted_values.append("")

                try:
                    return fmt_pattern % tuple(converted_values[: len(specifiers)])
                except Exception:
                    pass

            res = fmt_pattern
            for val in arg_values:
                if "%s" in res:
                    res = res.replace("%s", str(val), 1)
                else:
                    break
            return res

        val_lists = []
        has_list = False
        max_len = 1
        for v in values:
            s_v = str(v)
            if "," in s_v:
                parts = [p.strip() for p in s_v.split(",") if p.strip()]
                if len(parts) > 1:
                    has_list = True
                    max_len = max(max_len, len(parts))
                    val_lists.append(parts)
                    continue
            val_lists.append([s_v])

        if has_list:
            batch_res = []
            for k in range(max_len):
                k_args = [vlist[k % len(vlist)] if vlist else "" for vlist in val_lists]
                batch_res.append(_format_entry(fmt, k_args))
            return ", ".join(batch_res)

        return _format_entry(fmt, values)
    except Exception as e:
        return f"[Err Format: {e}]"


def eval_multitag(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Basics/MultiTag`` ASS tag and Dark Tag generation."""
    tag_type = str(_get_prop_value(props, "tag_type", _get_prop_value(props, "tag", "pos"))).strip()
    from domain.nodes.tag_nodes import tag_master

    kwargs = {str(k): v for k, v in props.items()}
    kwargs.pop("tag_type", None)
    kwargs.update(
        collect_node_kwargs(
            self,
            node,
            props,
            context,
            include_index_keys=True,
            include_in1_keys=True,
        )
    )
    return tag_master(context, tag_type=tag_type, **kwargs)


def eval_only(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Basics/Only`` conditional selector or pass-through gate."""
    try:
        cond_raw = _get_prop_value(props, "condition", "True")
        mode = str(_get_prop_value(props, "mode", "select")).lower().strip()
        from domain.nodes.tag_nodes import eval_condition_bool

        inputs = node.get("inputs", []) if isinstance(node.get("inputs"), list) else []
        inputs_len = len(inputs) if inputs else 1
        outputs_len = len(node.get("outputs", [])) if isinstance(node.get("outputs"), list) else 1
        is_selector = (mode == "select") or (inputs_len >= 2 and outputs_len <= 1)

        # When filtering a subloop generator's own coordinates (e.g. Particles -> Only),
        # evaluate the generator on port 0 first so fx.pos_x/fx.pos_y belong to the current item.
        prefetched_true = None
        has_prefetched = False
        if inputs and isinstance(inputs[0], dict) and inputs[0].get("link") is not None:
            cond_s = str(cond_raw or "")
            if any(tok in cond_s for tok in ("fx.pos_x", "fx.pos_y", "fx.x", "fx.y", "p_x", "p_y", "tp_x", "tp_y", "ip_x", "ip_y", "s_x", "s_y", "d_x", "d_y", "a_x", "a_y")):
                lobj = self.links_by_id.get(inputs[0]["link"]) if hasattr(self, "links_by_id") else None
                src_node = self.nodes.get(lobj[1]) if lobj and hasattr(self, "nodes") else None
                src_type = str(src_node.get("type", "")).strip() if isinstance(src_node, dict) else ""
                if src_type in getattr(self, "_SUBLOOP_GENERATOR_SPECS", ()):
                    prefetched_true = self.get_input_value(node, 0, context)
                    has_prefetched = True

        is_true = eval_condition_bool(cond_raw, context)

        if is_selector:
            if is_true:
                return prefetched_true if has_prefetched else self.get_input_value(node, 0, context)
            return self.get_input_value(node, 1, context)

        slot_idx = 0 if output_slot_index is None else output_slot_index
        if slot_idx == 0:
            if is_true:
                return prefetched_true if has_prefetched else self.get_input_value(node, 0, context)
            return ""
        if slot_idx == 1:
            if not is_true:
                return prefetched_true if has_prefetched else self.get_input_value(node, 0, context)
            return ""
        if is_true:
            return prefetched_true if has_prefetched else self.get_input_value(node, 0, context)
        return ""
    except Exception as e:
        import traceback

        print(f"[Err Only]: {e}")
        traceback.print_exc()
        return ""


def eval_once(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Basics/Once`` memoised first-iteration evaluation gate."""
    try:
        mode = str(_get_prop_value(props, "mode", "line")).strip().lower()
        iter_var = str(_get_prop_value(props, "iterator", "j")).strip() or "j"

        line_obj = context.get("line") if isinstance(context, dict) else None
        l_id = getattr(line_obj, "i", getattr(line_obj, "idx", id(line_obj) if line_obj else 0))

        if mode == "global":
            scope_key = "global"
        elif mode == "line":
            scope_key = f"line_{l_id}"
        elif mode == "word":
            w = context.get("word") if isinstance(context, dict) else None
            w_id = getattr(w, "i", getattr(w, "idx", id(w) if w else 0))
            scope_key = f"line_{l_id}_word_{w_id}"
        elif mode == "syl":
            s = context.get("syl") if isinstance(context, dict) else None
            s_id = getattr(s, "i", getattr(s, "idx", id(s) if s else 0))
            scope_key = f"line_{l_id}_syl_{s_id}"
        elif mode == "char":
            c = context.get("char") if isinstance(context, dict) else None
            c_id = getattr(c, "i", getattr(c, "idx", id(c) if c else 0))
            scope_key = f"line_{l_id}_char_{c_id}"
        elif mode == "loop":
            iter_val = context.get(iter_var, 0) if isinstance(context, dict) else 0
            scope_key = f"line_{l_id}_loop_{iter_var}_{iter_val}"
        else:
            scope_key = f"line_{l_id}"

        cache_key = f"_once_{node.get('id', 0)}_{scope_key}"
        if not hasattr(self, "_once_cache") or self._once_cache is None:
            self._once_cache = {}

        if cache_key in self._once_cache:
            return self._once_cache[cache_key]

        val = self.get_input_value(node, 0, context)
        self._once_cache[cache_key] = val
        return val
    except Exception as e:
        import traceback

        print(f"[Err Once]: {e}")
        traceback.print_exc()
        return f"[Err Once: {e}]"


def _split_move_tag_pivot_block(raw_tags, context=None):
    """Separate a Move by Tags pivot rectangle from trailing visual/animation tags.

    Returns a tuple ``(pivot_head, visual_tail)`` where ``pivot_head`` spans from
    the leading line-level tags through ``{\\p0\\r`` (preserving braces intact), and
    ``visual_tail`` holds only visual/transform tags with braces stripped.
    """
    text = str(raw_tags or "").strip()
    if not text:
        return "", ""
    if "m 0 0 m 100 100" not in text:
        return "", re.sub(r"[{}]+", "", text).strip()

    from domain.engine.ass_tags import merge_move_tag_wrappers, reorder_move_tag_pivot_tags

    normalized = merge_move_tag_wrappers(text, context=context) if text.count("m 0 0 m 100 100") >= 2 else text
    normalized = reorder_move_tag_pivot_tags(normalized)
    pivot_re = re.compile(r"\\p1\}m\s+0\s+0\s+m\s+100\s+100\s*\{\\p0(?:\\r)?")
    m = pivot_re.search(normalized)
    if not m:
        return "", re.sub(r"[{}]+", "", normalized).strip()

    pivot_head = normalized[: m.end()].lstrip("{")
    visual_tail = re.sub(r"[{}]+", "", normalized[m.end() :]).strip()
    return pivot_head, visual_tail


def eval_builder(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Basics/Builder`` monoline text and vector shape assembler."""
    try:
        from domain.clipper_engine import ClipperEngine
        from domain.nodes.math_nodes import PyxisByDispatcher
        from domain.nodes.text_nodes import builder_extract_items
        from domain.string_evaluator import eval_string_template, tokenize_ass_tags

        # Capture deferred Output.Tags evaluator only for the Return port (slot 0)
        output_tags_eval = None
        if output_slot_index == 0 and isinstance(context, dict):
            candidate_eval = context.get("_builder_output_tags_eval")
            if callable(candidate_eval):
                output_tags_eval = candidate_eval

        mode_val = str(_get_prop_value(props, "mode", "text")).strip().lower()
        sub_mode_val = str(_get_prop_value(props, "sub_mode", "splitter")).strip().lower()
        split_by_val = str(_get_prop_value(props, "split_by", "syl")).strip().lower()
        source_val = str(_get_prop_value(props, "source", "active_unit")).strip().lower()
        repeat_val = str(_get_prop_value(props, "repeat", "2")).strip()
        custom_text_val = str(_get_prop_value(props, "custom_text", ""))
        delim_val = str(_get_prop_value(props, "delim", ","))
        shape_layout_val = str(_get_prop_value(props, "shape_layout", "auto")).strip().lower()
        shape_split_val = str(_get_prop_value(props, "shape_split_mode", "subpaths")).strip().lower()

        inject_r_raw = _get_prop_value(props, "inject_r", True)
        if isinstance(inject_r_raw, str):
            inject_r = inject_r_raw.strip().lower() in ("true", "1", "yes", "on")
        else:
            inject_r = bool(inject_r_raw)

        inputs_list = node.get("inputs", [])
        tags_port_idx = None
        item_ports = []

        if inputs_list:
            for p_idx, inp in enumerate(inputs_list):
                p_name = str(inp.get("name", "")).strip().lower()
                p_prop = str(inp.get("property", "")).strip().lower()
                if p_name == "tags" or p_prop == "tags":
                    tags_port_idx = p_idx
                elif p_name in ("repeat", "text", "custom_text") or p_prop in ("repeat", "custom_text"):
                    continue
                else:
                    item_ports.append((p_idx, inp))
        else:
            tags_port_idx = 0

        # Hide _builder_output_tags_eval while evaluating upstream ports so nested
        # Builder nodes never hijack the terminal Output.Tags port.
        saved_eval = None
        if isinstance(context, dict) and "_builder_output_tags_eval" in context:
            saved_eval = context.pop("_builder_output_tags_eval")
        try:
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
        finally:
            if saved_eval is not None and isinstance(context, dict):
                context["_builder_output_tags_eval"] = saved_eval

        if not collected_items:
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

        line_level_names = ("pos", "move", "an", "a", "org", "q", "fad", "fade", "clip", "iclip")
        line_level_keys = ("pos_move", "pos", "move", "an", "org", "q", "fad", "clip")

        def _is_line_tok(tok):
            return tok.collision_key in line_level_keys or tok.name in line_level_names

        block0_pos = None
        block0_pivot_head = ""
        parsed_blocks_data = []

        for idx, item_val in enumerate(items_list):
            bu_i = idx + 1
            loop_context = context.copy() if isinstance(context, dict) else {}
            loop_context.pop("_builder_output_tags_eval", None)
            loop_context["bu_i"] = bu_i
            loop_context["bu_n"] = bu_n
            loop_context["max_bu"] = bu_n
            loop_context["fx_i"] = bu_i
            loop_context["fx_n"] = bu_n
            loop_context["fx"] = FxContext(loop_context)
            loop_context["by"] = PyxisByDispatcher(loop_context)

            self._reapply_active_set_vars(
                loop_context, loop_context.get("active_unit") or loop_context.get("line")
            )

            raw_tags_k = ""
            if tags_port_idx is not None and self.is_port_connected(node, tags_port_idx):
                raw_tags_k = self.get_input_value(node, tags_port_idx, loop_context)
            if not raw_tags_k:
                raw_tags_k = _get_prop_value(props, "Tags", _get_prop_value(props, "tags", ""))

            if isinstance(raw_tags_k, (list, tuple)):
                raw_tags_k = raw_tags_k[min(idx, len(raw_tags_k) - 1)] if raw_tags_k else ""

            eval_tags_k = eval_string_template(str(raw_tags_k), loop_context) if raw_tags_k else ""
            eval_tags_k = str(eval_tags_k or "").strip()

            # Deferred Output.Tags evaluation per block (Level 4 canonical precedence:
            # Output.Tags > Builder.Tags > In1..InN).
            eval_out_tags_k = ""
            if callable(output_tags_eval):
                raw_out_tags_k = output_tags_eval(loop_context)
                if isinstance(raw_out_tags_k, (list, tuple)):
                    raw_out_tags_k = raw_out_tags_k[min(idx, len(raw_out_tags_k) - 1)] if raw_out_tags_k else ""
                eval_out_tags_k = eval_string_template(str(raw_out_tags_k), loop_context) if raw_out_tags_k else ""
                eval_out_tags_k = str(eval_out_tags_k or "").strip()
                if isinstance(context, dict):
                    context["_builder_consumed_output_tags"] = True
                    if idx == 0:
                        for flag_k in ("_move_tag_pivot", "_move_tag_bias", "_move_tag_biases", "_shadtrick_min_shads"):
                            if flag_k in loop_context:
                                context[flag_k] = loop_context[flag_k]
            elif idx == 0 and isinstance(context, dict):
                for flag_k in ("_move_tag_pivot", "_move_tag_bias", "_move_tag_biases", "_shadtrick_min_shads"):
                    if flag_k in loop_context:
                        context[flag_k] = loop_context[flag_k]

            m_entry = manifest[idx] if idx < len(manifest) else {}
            upstream_tags = str(m_entry.get("tags") or "").strip()
            if not upstream_tags and idx == 0 and first_prefix:
                upstream_tags = str(first_prefix).strip()

            # Separate Move by Tags pivot rectangle (allowed only once in block 0)
            up_pivot, clean_upstream = _split_move_tag_pivot_block(upstream_tags, context=loop_context)
            blk_pivot, clean_eval_tags = _split_move_tag_pivot_block(eval_tags_k, context=loop_context)
            out_pivot, clean_out_tags = _split_move_tag_pivot_block(eval_out_tags_k, context=loop_context)

            if idx == 0 and not block0_pivot_head:
                # Output.Tags pivot takes precedence over Builder.Tags and upstream pivots
                block0_pivot_head = out_pivot or blk_pivot or up_pivot

            upstream_tokens = tokenize_ass_tags(clean_upstream) if clean_upstream else []
            block_tokens = tokenize_ass_tags(clean_eval_tags) if clean_eval_tags else []
            output_tokens = tokenize_ass_tags(clean_out_tags) if clean_out_tags else []

            pos_map = {}
            style_map = {}
            transform_tokens = []

            # Canonical precedence: upstream (In1..InN) < Builder.Tags < Output.Tags
            for token_layer in (upstream_tokens, block_tokens, output_tokens):
                for tok in token_layer:
                    if _is_line_tok(tok):
                        pos_map[tok.collision_key] = tok
                    elif tok.is_transform:
                        transform_tokens.append(tok)
                    elif tok.name not in ("r", "p"):
                        style_map[tok.collision_key] = tok

            pos_tokens = list(pos_map.values())
            style_tokens = list(style_map.values())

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

            parsed_blocks_data.append(
                {
                    "item_val": item_val,
                    "pos_tokens": pos_tokens,
                    "transform_tokens": transform_tokens,
                    "style_tokens": style_tokens,
                }
            )

        all_transforms = []
        seen_transforms = set()
        for b_data in parsed_blocks_data:
            for t_tok in b_data["transform_tokens"]:
                norm_t = t_tok.raw.strip().replace(" ", "")
                if norm_t not in seen_transforms:
                    seen_transforms.add(norm_t)
                    all_transforms.append(t_tok.raw.strip())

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
                        head_tags = f"{block0_pivot_head}{p1_str}{fscx_str}{fscy_str}{'' if block0_pivot_head else pos_str}{style_str}{head_trans}"
                    else:
                        head_tags = f"{block0_pivot_head}{'' if block0_pivot_head else pos_str}{style_str}{head_trans}"
                    blocks.append(f"{{{head_tags}}}{item_val}" if head_tags else f"{item_val}")
                else:
                    all_trans_str = "".join(all_transforms)
                    if mode_val == "shape":
                        p1_str = "" if re.search(r"\\p[1-9]", style_str + pos_str) else r"\p1"
                        fscx_str = "" if re.search(r"\\fscx", style_str) else r"\fscx100"
                        fscy_str = "" if re.search(r"\\fscy", style_str) else r"\fscy100"
                        head_tags = f"{block0_pivot_head}{p1_str}{fscx_str}{fscy_str}{'' if block0_pivot_head else pos_str}{style_str}{all_trans_str}"
                    else:
                        head_tags = f"{block0_pivot_head}{'' if block0_pivot_head else pos_str}{style_str}{all_trans_str}"
                    blocks.append(f"{{{head_tags}}}{item_val}" if head_tags else f"{item_val}")
            else:
                if inject_r:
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


def register_handlers(registry: NodeHandlerRegistry) -> None:
    """Register all canonical ``Basics/*`` evaluation handlers."""
    registry.register("Basics/Number", eval_number)
    registry.register("Basics/String", eval_string)
    registry.register("Basics/Text", eval_text)
    registry.register("Basics/Color Picker", eval_color_picker)
    registry.register("Basics/Math", eval_math)
    registry.register("Basics/MultiRandom", eval_multirandom)
    registry.register("Basics/Concatenate", eval_concatenate)
    registry.register("Basics/Dynamic Format", eval_dynamic_format)
    registry.register("Basics/MultiTag", eval_multitag)
    registry.register("Basics/Only", eval_only)
    registry.register("Basics/Once", eval_once)
    registry.register("Basics/Builder", eval_builder)
