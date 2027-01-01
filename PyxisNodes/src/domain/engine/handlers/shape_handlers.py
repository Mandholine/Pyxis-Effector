# -*- coding: utf-8 -*-
"""Data node evaluation handlers for all 13 canonical Shape/* nodes."""

from __future__ import annotations

import json

from domain.engine.context import _eval_num_expr, _get_prop_value
from domain.engine.registry import NodeHandlerRegistry, collect_node_kwargs


def eval_shape_library(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Shape/Library`` preset vector shape emission."""
    try:
        kwargs = collect_node_kwargs(self, node, props, context)
        for k, v in props.items():
            if k not in kwargs:
                kwargs[k] = v

        from domain.nodes.shape_nodes import eval_shapes_lib_node

        return str(eval_shapes_lib_node(context, **kwargs))
    except Exception as e:
        import traceback

        print(f"[Pyxis Engine Error] Shapes Lib node evaluation failed: {e}")
        traceback.print_exc()
        return ""


def eval_slicer(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Shape/Slicer`` procedural vector mesh tessellation."""
    try:
        modo = props.get("mode", "grid")
        norm_engine_mode = str(modo).strip().lower()

        def get_val(port_name_or_aliases, default_val=""):
            return self._get_node_input_or_prop(node, props, port_name_or_aliases, context, default_val)

        if isinstance(context, dict):
            context["pos_overridden"] = False
        shp = get_val(["Shape", "shape", "drawing"], props.get("shape", ""))
        upstream_overridden = bool(context.get("pos_overridden")) if isinstance(context, dict) else False
        upstream_px = float(context.get("pos_x", 0.0)) if isinstance(context, dict) else 0.0
        upstream_py = float(context.get("pos_y", 0.0)) if isinstance(context, dict) else 0.0
        from domain.nodes.shape_nodes import merge_override_tags, resolve_shape_value, split_shape_and_tags

        shp = resolve_shape_value(shp, context)
        if not shp:
            shp = "m 0 0 l 100 0 l 100 100 l 0 100"

        source_tags, clean_shape = split_shape_and_tags(shp)
        if not clean_shape:
            clean_shape = "m 0 0 l 100 0 l 100 100 l 0 100"

        def safe_float(v, default=0.0):
            if v is None or str(v).strip() == "":
                return default
            try:
                return float(v)
            except Exception:
                pass
            return float(_eval_num_expr(v, context, default=default))

        def safe_int(v, default=1):
            if v is None or str(v).strip() == "":
                return default
            try:
                return int(float(v))
            except Exception:
                pass
            return int(round(float(_eval_num_expr(v, context, default=float(default)))))

        cols = safe_int(get_val(["Cols", "cols", "Rings", "rings", "Num Rings", "num_rings"], "2"), 2)
        rows = safe_int(get_val(["Rows", "rows", "Rays", "rays", "Num Rays", "num_rays"], "2"), 2)
        size_x = safe_float(
            get_val(
                [
                    "Radius",
                    "radius",
                    "Min Size",
                    "min_size",
                    "Grid Size",
                    "grid_size",
                    "Piece Size",
                    "piece_size",
                    "Cell Size",
                    "cell_size",
                    "Min Width",
                    "min_width",
                    "Width",
                    "width",
                    "Length",
                    "length",
                    "Ring Width",
                    "ring_width",
                    "Step Angle",
                    "step_angle",
                    "Size X",
                    "size_x",
                ],
                20.0,
            ),
            20.0,
        )
        size_y = safe_float(
            get_val(
                [
                    "Max Width",
                    "max_width",
                    "Row Height",
                    "row_height",
                    "Height",
                    "height",
                    "Thickness",
                    "thickness",
                    "Amplitude",
                    "amplitude",
                    "Trace Width",
                    "trace_width",
                    "Shape Size",
                    "shape_size",
                    "Size Y",
                    "size_y",
                ],
                20.0,
            ),
            20.0,
        )
        scale_x = safe_float(get_val(["Scale X", "scale_x", "Scale", "scale"], "1.0"), 1.0)
        scale_y = safe_float(get_val(["Scale Y", "scale_y"], "1.0"), 1.0)
        off_x = safe_float(get_val(["Center X", "center_x", "centerx", "cx", "Off X", "off_x", "offset_x"], "0"), 0.0)
        off_y = safe_float(get_val(["Center Y", "center_y", "centery", "cy", "Off Y", "off_y", "offset_y"], "0"), 0.0)
        angle = safe_float(get_val(["Angle", "angle", "Step Angle", "step_angle", "step_deg", "step"], "0"), 0.0)
        overlap = safe_float(get_val(["Bleed", "overlap", "ov"], "0"), 0.0)

        stagger_raw = get_val(["Stagger", "stagger"], "")
        accel_x_default = "2.0" if str(stagger_raw).lower() in ("true", "1", "yes") else "1.0"

        accel_x = safe_float(
            get_val(
                [
                    "Stop Prob",
                    "stop_prob",
                    "Chaos",
                    "chaos",
                    "Via Prob",
                    "via_prob",
                    "Accel X",
                    "accel_x",
                    "Accel",
                    "accel",
                    "Jitter",
                    "jitter",
                ],
                accel_x_default,
            ),
            float(accel_x_default),
        )
        accel_y = safe_float(get_val(["Accel Y", "accel_y", "Accel", "accel"], "1.0"), 1.0)
        pattern_shape = get_val(["Pattern Shape", "pattern_shape", "Shape String", "shape_string"], "")
        text_scale = safe_float(get_val(["Text Scale", "text_scale"], "1.0"), 1.0)
        pre_offset = safe_float(get_val(["Pre-Offset", "pre_offset", "preoffset", "Pre Offset", "pre-offset"], "0"), 0.0)
        order = str(get_val(["Order", "order"], "79") or "79").strip()

        unit = context.get("active_unit") if isinstance(context, dict) else None
        from domain.nodes.shape_nodes import resolve_unit_origin

        parent_x, parent_y = resolve_unit_origin(
            context,
            upstream_overridden=upstream_overridden,
            upstream_px=upstream_px,
            upstream_py=upstream_py,
        )

        from domain.clipper_engine import ClipperEngine

        slicer_node_id = node.get("id", 0)
        slicer_sig = (
            slicer_node_id,
            str(clean_shape),
            norm_engine_mode,
            cols,
            rows,
            size_x,
            size_y,
            scale_x,
            scale_y,
            off_x,
            off_y,
            angle,
            overlap,
            accel_x,
            accel_y,
            order,
            text_scale,
            pre_offset,
            pattern_shape,
        )

        if unit is not None:
            if not hasattr(unit, "_slicer_cache") or not isinstance(unit._slicer_cache, dict):
                unit._slicer_cache = {}
            unit_cache = unit._slicer_cache
        elif isinstance(context.get("_global_slicer_cache"), dict):
            unit_cache = context["_global_slicer_cache"]
        else:
            if not isinstance(context.get("_slicer_pieces"), dict):
                context["_slicer_pieces"] = {}
            unit_cache = context["_slicer_pieces"]

        if slicer_sig in unit_cache:
            pieces = unit_cache[slicer_sig]
        else:
            pieces = ClipperEngine.slice_grid(
                clean_shape,
                cols=cols,
                rows=rows,
                size_x=size_x,
                size_y=size_y,
                scale_x=scale_x,
                scale_y=scale_y,
                offset_x=off_x,
                offset_y=off_y,
                angle=angle,
                overlap=overlap,
                accel=accel_x,
                accel_x=accel_x,
                accel_y=accel_y,
                order=order,
                text_scale=text_scale,
                pre_offset=pre_offset,
                engine_mode=norm_engine_mode,
                pattern_shape=pattern_shape,
            )
            if not pieces:
                pieces = [{"code": clean_shape, "cx": 0, "cy": 0, "col": 1, "row": 1}]
            unit_cache[slicer_sig] = pieces

        if not isinstance(context.get("_slicer_pieces"), dict):
            context["_slicer_pieces"] = {}
        context["_slicer_pieces"][slicer_node_id] = pieces

        total_pieces = len(pieces)

        anchor_mode = get_val(["Anchor", "anchor"], props.get("anchor", "pieces")).lower()
        loop_mode = get_val(["Loop Mode", "loop_mode"], props.get("loop_mode", "Loops")).lower()
        out_mode = get_val(["Output Type", "out_mode", "output_type"], props.get("out_mode", "Shape")).lower()

        is_shape_mode = "shape" in loop_mode and "loop" not in loop_mode

        s_val = int(
            context.get(
                f"_gen_idx_{slicer_node_id}",
                context.get("s_i", context.get("slice_i", context.get("j", context.get("J", 1)))),
            )
        )

        if is_shape_mode:
            context["s_i"] = 1
            context["s_n"] = 1
            context["s_max"] = 1
            context["slice_i"] = 1
            context["slice_n"] = 1
            context["slice_max"] = 1
            context["slicer_loop_count"] = 1
            context["maxloop"] = 1
        else:
            context["s_i"] = s_val
            context["s_n"] = total_pieces
            context["s_max"] = total_pieces
            context["slice_i"] = s_val
            context["slice_n"] = total_pieces
            context["slice_max"] = total_pieces
            context["slicer_loop_count"] = total_pieces
            context["maxloop"] = total_pieces

        is_clip_out = "iclip" in out_mode or "clip" in out_mode
        eff_anchor_mode = "absolute" if is_clip_out else anchor_mode
        if is_shape_mode:
            from domain.nodes.shape_nodes import resolve_piece_anchor

            piece_drawings = []
            anc_ctx = None if is_clip_out else context
            for p_item in pieces:
                c_val = str(p_item.get("code", ""))
                p_cx, p_cy = float(p_item.get("cx", 0)), float(p_item.get("cy", 0))
                anc_res = resolve_piece_anchor(
                    c_val,
                    piece_cx=p_cx,
                    piece_cy=p_cy,
                    parent_x=parent_x,
                    parent_y=parent_y,
                    anchor=eff_anchor_mode,
                    context=anc_ctx,
                )
                piece_drawings.append(anc_res["formatted_code"])

            combined_code = " ".join(piece_drawings)
            if is_clip_out:
                final_res = ClipperEngine.format_clip_tag(
                    combined_code, is_iclip=("iclip" in out_mode), braces=False
                )
            else:
                final_res = f"{source_tags}{combined_code}" if source_tags else combined_code

            if output_slot_index == 1:
                return str(parent_x)
            if output_slot_index == 2:
                return str(parent_y)
            if output_slot_index in (3, 4):
                return "1"
            return str(final_res)

        piece_idx = max(0, min(s_val - 1, total_pieces - 1))
        piece = pieces[piece_idx]
        cx, cy = float(piece.get("cx", 0)), float(piece.get("cy", 0))

        abs_x = parent_x + cx
        abs_y = parent_y + cy
        code_val = str(piece.get("code", ""))

        from domain.nodes.shape_nodes import resolve_piece_anchor

        if isinstance(context, dict):
            context["pos_overridden"] = upstream_overridden
            if upstream_overridden:
                context["pos_x"] = upstream_px
                context["pos_y"] = upstream_py
        anc_res = resolve_piece_anchor(
            code_val,
            piece_cx=cx,
            piece_cy=cy,
            parent_x=parent_x,
            parent_y=parent_y,
            anchor=eff_anchor_mode,
            context=(None if is_clip_out else context),
        )
        formatted_code = anc_res["formatted_code"]
        if source_tags and not is_clip_out:
            anc_tags, pure_code = split_shape_and_tags(formatted_code)
            final_tags = merge_override_tags(source_tags, anc_tags)
            formatted_code = f"{final_tags}{pure_code}"
        if isinstance(context, dict):
            context["col"] = piece.get("col", 1)
            context["row"] = piece.get("row", 1)
            context["s_x"] = float(abs_x)
            context["s_y"] = float(abs_y)
            if not is_clip_out and anc_res["pos_overridden"]:
                context["x"] = abs_x
                context["y"] = abs_y
                context["fx_pos_x"] = abs_x
                context["fx_pos_y"] = abs_y

        if is_clip_out:
            final_res = ClipperEngine.format_clip_tag(
                formatted_code, is_iclip=("iclip" in out_mode), braces=False
            )
        else:
            final_res = formatted_code

        if output_slot_index == 1:
            return str(abs_x)
        if output_slot_index == 2:
            return str(abs_y)
        if output_slot_index == 3:
            return str(piece.get("col", 1))
        if output_slot_index == 4:
            return str(piece.get("row", 1))
        return str(final_res)
    except Exception as e:
        import traceback

        traceback.print_exc()
        return f"[Err Slicer: {e}]"


def eval_manipulator(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Shape/Manipulator`` affine, morphological, and 3D transforms."""
    try:
        modo = str(props.get("mode", "scale")).strip()
        shp_val = self.get_input_value(node, 0, context)
        if shp_val == "":
            shp_val = str(_get_prop_value(props, "shape", "")).strip()
        from domain.nodes.shape_nodes import resolve_shape_value, shape_manipulator

        shp_val = resolve_shape_value(shp_val, context)
        if not shp_val:
            unit = (
                context.get("active_unit")
                if isinstance(context, dict)
                else (context.get("syl") if isinstance(context, dict) else None)
            )
            line = (
                context.get("active_line")
                if isinstance(context, dict)
                else (context.get("line") if isinstance(context, dict) else None)
            )
            shp_val = getattr(unit, "text_stripped", getattr(unit, "text", "")) or getattr(
                line, "text_stripped", getattr(line, "text", "")
            )

        modo_clean = modo.lower()
        if "border" in modo_clean:
            t_val = _eval_num_expr(
                self.get_input_value(node, 1, context)
                if self.is_port_connected(node, 1)
                else _get_prop_value(props, "t", "1.0"),
                context,
                1.0,
            )
            offset_border = _eval_num_expr(
                self.get_input_value(node, 2, context)
                if self.is_port_connected(node, 2)
                else _get_prop_value(props, "offset_border", "2.0"),
                context,
                2.0,
            )
            anchor = str(
                (self.get_input_value(node, 3, context) if self.is_port_connected(node, 3) else "")
                or _get_prop_value(props, "anchor", "center")
            ).strip()
            return shape_manipulator(
                context, drawing=shp_val, offset_border=offset_border, mode=anchor, op_mode="Borders", t=t_val
            )
        if "deform" in modo_clean:
            t_val = _eval_num_expr(self.get_input_value(node, 1, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
            offset_x = _eval_num_expr(
                self.get_input_value(node, 2, context) or _get_prop_value(props, "offset_x", "0"), context, 0.0
            )
            offset_y = _eval_num_expr(
                self.get_input_value(node, 3, context) or _get_prop_value(props, "offset_y", "0"), context, 0.0
            )
            factor = _eval_num_expr(
                self.get_input_value(node, 4, context) or _get_prop_value(props, "factor", "100"), context, 100.0
            )
            anchor = str(_get_prop_value(props, "anchor", "center")).strip()
            return shape_manipulator(
                context,
                drawing=shp_val,
                scale_x=factor / 100.0,
                scale_y=factor / 100.0,
                offset_x=offset_x,
                offset_y=offset_y,
                mode=anchor,
                op_mode="Deform",
                t=t_val,
            )
        if "position" in modo_clean or "pos" in modo_clean:
            t_val = _eval_num_expr(self.get_input_value(node, 1, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
            offset_x = _eval_num_expr(
                self.get_input_value(node, 2, context) or _get_prop_value(props, "offset_x", "0"), context, 0.0
            )
            offset_y = _eval_num_expr(
                self.get_input_value(node, 3, context) or _get_prop_value(props, "offset_y", "0"), context, 0.0
            )
            anchor = str(self.get_input_value(node, 4, context) or _get_prop_value(props, "anchor", "center")).strip()
            return shape_manipulator(
                context, drawing=shp_val, offset_x=offset_x, offset_y=offset_y, mode=anchor, op_mode="Position", t=t_val
            )
        if "redraw" in modo_clean:
            t_val = _eval_num_expr(self.get_input_value(node, 1, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
            density = _eval_num_expr(
                self.get_input_value(node, 2, context)
                or _get_prop_value(props, "density", _get_prop_value(props, "factor", "2.0")),
                context,
                2.0,
            )
            anchor = str(self.get_input_value(node, 3, context) or _get_prop_value(props, "anchor", "center")).strip()
            return shape_manipulator(context, drawing=shp_val, mode=anchor, op_mode="Redraw", density=density, t=t_val)
        if "matrix" in modo_clean:
            t_val = _eval_num_expr(self.get_input_value(node, 1, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
            scale_x = _eval_num_expr(
                self.get_input_value(node, 2, context) or _get_prop_value(props, "scale_x", "100"), context, 100.0
            )
            scale_y = _eval_num_expr(
                self.get_input_value(node, 3, context) or _get_prop_value(props, "scale_y", "100"), context, 100.0
            )
            skew_x = _eval_num_expr(
                self.get_input_value(node, 4, context) or _get_prop_value(props, "skew_x", "0"), context, 0.0
            )
            skew_y = _eval_num_expr(
                self.get_input_value(node, 5, context) or _get_prop_value(props, "skew_y", "0"), context, 0.0
            )
            angle_x = _eval_num_expr(
                self.get_input_value(node, 6, context) or _get_prop_value(props, "angle_x", "0"), context, 0.0
            )
            angle_y = _eval_num_expr(
                self.get_input_value(node, 7, context) or _get_prop_value(props, "angle_y", "0"), context, 0.0
            )
            angle_z = _eval_num_expr(
                self.get_input_value(node, 8, context)
                or _get_prop_value(props, "angle_z", _get_prop_value(props, "angle", "0")),
                context,
                0.0,
            )
            offset_x = _eval_num_expr(
                self.get_input_value(node, 9, context) or _get_prop_value(props, "offset_x", "0"), context, 0.0
            )
            offset_y = _eval_num_expr(
                self.get_input_value(node, 10, context) or _get_prop_value(props, "offset_y", "0"), context, 0.0
            )
            offset_border = _eval_num_expr(
                self.get_input_value(node, 11, context)
                or _get_prop_value(props, "offset_border", _get_prop_value(props, "delta", "0")),
                context,
                0.0,
            )
            axis = str(self.get_input_value(node, 12, context) or _get_prop_value(props, "axis", "none")).strip()
            density = _eval_num_expr(
                self.get_input_value(node, 13, context) or _get_prop_value(props, "density", "0"), context, 0.0
            )
            anchor = str(self.get_input_value(node, 14, context) or _get_prop_value(props, "anchor", "center")).strip()
            return shape_manipulator(
                context,
                drawing=shp_val,
                mode=anchor,
                op_mode="matrix",
                scale_x=scale_x,
                scale_y=scale_y,
                skew_x=skew_x,
                skew_y=skew_y,
                angle_x=angle_x,
                angle_y=angle_y,
                angle_z=angle_z,
                offset_x=offset_x,
                offset_y=offset_y,
                offset_border=offset_border,
                axis=axis,
                density=density,
                t=t_val,
            )
        if "3d" in modo_clean or "rotate" in modo_clean or "rot" in modo_clean:
            t_val = _eval_num_expr(self.get_input_value(node, 1, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
            angle_x = _eval_num_expr(
                self.get_input_value(node, 2, context) or _get_prop_value(props, "angle_x", "0"), context, 0.0
            )
            angle_y = _eval_num_expr(
                self.get_input_value(node, 3, context) or _get_prop_value(props, "angle_y", "0"), context, 0.0
            )
            angle_z = _eval_num_expr(
                self.get_input_value(node, 4, context)
                or _get_prop_value(props, "angle_z", _get_prop_value(props, "angle", "0")),
                context,
                0.0,
            )
            anchor = str(self.get_input_value(node, 5, context) or _get_prop_value(props, "anchor", "center")).strip()
            return shape_manipulator(
                context,
                drawing=shp_val,
                mode=anchor,
                op_mode="3D Rotate",
                angle_x=angle_x,
                angle_y=angle_y,
                angle_z=angle_z,
                t=t_val,
            )
        if "reflect" in modo_clean or "mirror" in modo_clean:
            t_val = _eval_num_expr(self.get_input_value(node, 1, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
            axis = str(self.get_input_value(node, 2, context) or _get_prop_value(props, "axis", "y")).strip()
            offset_x = _eval_num_expr(
                self.get_input_value(node, 3, context) or _get_prop_value(props, "offset_x", "0"), context, 0.0
            )
            offset_y = _eval_num_expr(
                self.get_input_value(node, 4, context) or _get_prop_value(props, "offset_y", "0"), context, 0.0
            )
            anchor = str(self.get_input_value(node, 5, context) or _get_prop_value(props, "anchor", "center")).strip()
            return shape_manipulator(
                context,
                drawing=shp_val,
                mode=anchor,
                op_mode="Reflect",
                axis=axis,
                offset_x=offset_x,
                offset_y=offset_y,
                t=t_val,
            )

        t_val = _eval_num_expr(self.get_input_value(node, 1, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
        scale_x = _eval_num_expr(
            self.get_input_value(node, 2, context) or _get_prop_value(props, "scale_x", "100"), context, 100.0
        )
        scale_y = _eval_num_expr(
            self.get_input_value(node, 3, context) or _get_prop_value(props, "scale_y", "100"), context, 100.0
        )
        anchor = str(self.get_input_value(node, 4, context) or _get_prop_value(props, "anchor", "center")).strip()
        return shape_manipulator(
            context,
            drawing=shp_val,
            scale_x=scale_x / 100.0,
            scale_y=scale_y / 100.0,
            mode=anchor,
            op_mode="Scale",
            t=t_val,
        )
    except Exception as e:
        return f"[Err Manipulator: {e}]"


def eval_filter(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Shape/Filter`` vertex expressions, grouping, and noise."""
    try:
        modo = str(props.get("mode", "vertices")).strip()
        shp_val = self.get_input_value(node, 0, context)
        if shp_val == "":
            shp_val = str(_get_prop_value(props, "shape", "")).strip()
        from domain.nodes.shape_nodes import resolve_shape_value, shape_filter

        shp_val = resolve_shape_value(shp_val, context)
        if not shp_val:
            unit = (
                context.get("active_unit")
                if isinstance(context, dict)
                else (context.get("syl") if isinstance(context, dict) else None)
            )
            line = (
                context.get("active_line")
                if isinstance(context, dict)
                else (context.get("line") if isinstance(context, dict) else None)
            )
            shp_val = getattr(unit, "text_stripped", getattr(unit, "text", "")) or getattr(
                line, "text_stripped", getattr(line, "text", "")
            )

        modo_clean = modo.lower()
        if "vert" in modo_clean or "expr" in modo_clean:
            expr_x = self.get_input_value(node, 1, context)
            if expr_x is None or str(expr_x).strip() == "":
                expr_x = _get_prop_value(props, "expr_x", "x")
            expr_y = self.get_input_value(node, 2, context)
            if expr_y is None or str(expr_y).strip() == "":
                expr_y = _get_prop_value(props, "expr_y", "y")
            t_val = _eval_num_expr(self.get_input_value(node, 3, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
            subdivs = _eval_num_expr(
                self.get_input_value(node, 4, context) or _get_prop_value(props, "subdivs", "0"), context, 0.0
            )
            return shape_filter(
                context, drawing=shp_val, mode="Vertices", expr_x=expr_x, expr_y=expr_y, t=t_val, subdivs=subdivs
            )
        if "group" in modo_clean:
            t_val = _eval_num_expr(self.get_input_value(node, 1, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
            rot_step = _eval_num_expr(
                self.get_input_value(node, 2, context) or _get_prop_value(props, "rot_step", "0"), context, 0.0
            )
            scale_step = _eval_num_expr(
                self.get_input_value(node, 3, context) or _get_prop_value(props, "scale_step", "100"), context, 100.0
            )
            offset_x = _eval_num_expr(
                self.get_input_value(node, 4, context) or _get_prop_value(props, "offset_x", "0"), context, 0.0
            )
            offset_y = _eval_num_expr(
                self.get_input_value(node, 5, context) or _get_prop_value(props, "offset_y", "0"), context, 0.0
            )
            anchor = str(self.get_input_value(node, 6, context) or _get_prop_value(props, "anchor", "center")).strip()
            return shape_filter(
                context,
                drawing=shp_val,
                mode="Group",
                t=t_val,
                rot_step=rot_step,
                scale_step=scale_step,
                offset_x=offset_x,
                offset_y=offset_y,
                anchor=anchor,
            )
        if "noise" in modo_clean or "rand" in modo_clean:
            radius_x = _eval_num_expr(
                self.get_input_value(node, 1, context) or _get_prop_value(props, "radius_x", "5.0"), context, 5.0
            )
            radius_y = _eval_num_expr(
                self.get_input_value(node, 2, context) or _get_prop_value(props, "radius_y", "5.0"), context, 5.0
            )
            subdivs = _eval_num_expr(
                self.get_input_value(node, 3, context) or _get_prop_value(props, "subdivs", "2.0"), context, 2.0
            )
            seed = _eval_num_expr(
                self.get_input_value(node, 4, context) or _get_prop_value(props, "seed", "0"), context, 0
            )
            return shape_filter(
                context, drawing=shp_val, mode="Noise", radius_x=radius_x, radius_y=radius_y, subdivs=subdivs, seed=seed
            )

        props_copy = dict(props)
        props_copy.pop("mode", None)
        props_copy.pop("shape", None)
        return shape_filter(context, drawing=shp_val, mode=modo, **props_copy)
    except Exception as e:
        return f"[Err Filter: {e}]"


def eval_transform(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Shape/Transform`` non-linear geometric deformations."""
    try:
        modo = str(props.get("mode", "inflate")).strip()
        shp_val = self.get_input_value(node, 0, context)
        if shp_val == "":
            shp_val = str(_get_prop_value(props, "shape", "")).strip()
        from domain.nodes.shape_nodes import resolve_shape_value, shape_transform

        shp_val = resolve_shape_value(shp_val, context)
        if not shp_val:
            unit = (
                context.get("active_unit")
                if isinstance(context, dict)
                else (context.get("syl") if isinstance(context, dict) else None)
            )
            line = (
                context.get("active_line")
                if isinstance(context, dict)
                else (context.get("line") if isinstance(context, dict) else None)
            )
            shp_val = getattr(unit, "text_stripped", getattr(unit, "text", "")) or getattr(
                line, "text_stripped", getattr(line, "text", "")
            )

        modo_clean = modo.lower()
        known_anchors = {
            "center",
            "origin",
            "zero",
            "pos",
            "topleft",
            "bottomleft",
            "topright",
            "bottomright",
            "relative",
            "absolute",
        }
        if "skew" in modo_clean:
            in_t = self.get_input_value(node, 1, context)
            if in_t is None or in_t == "":
                in_t = _get_prop_value(props, "t", "1.0")
            t_val = _eval_num_expr(in_t, context, 1.0)

            in_ax = self.get_input_value(node, 2, context)
            if in_ax is None or in_ax == "":
                in_ax = _get_prop_value(props, "angle_x", _get_prop_value(props, "angle", "0"))
            angle_x = _eval_num_expr(in_ax, context, 0.0)

            in_ay = self.get_input_value(node, 3, context)
            if in_ay is None or in_ay == "":
                in_ay = _get_prop_value(props, "angle_y", "0")
            angle_y = _eval_num_expr(in_ay, context, 0.0)

            in_anc = self.get_input_value(node, 4, context)
            if in_anc is None or in_anc == "":
                in_anc = _get_prop_value(props, "anchor", "center")
            anchor_val = str(in_anc).strip()
            return shape_transform(
                context, drawing=shp_val, mode="Skew", t=t_val, angle_x=angle_x, angle_y=angle_y, anchor=anchor_val
            )
        if "round" in modo_clean:
            in_t = self.get_input_value(node, 1, context)
            if in_t is None or in_t == "":
                in_t = _get_prop_value(props, "t", "1.0")
            t_val = _eval_num_expr(in_t, context, 1.0)

            in_rad = self.get_input_value(node, 2, context)
            if in_rad is None or in_rad == "":
                in_rad = _get_prop_value(props, "radius", "10.0")
            radius_val = _eval_num_expr(in_rad, context, 10.0)

            in_anc = self.get_input_value(node, 3, context)
            if in_anc is None or in_anc == "":
                in_anc = _get_prop_value(props, "anchor", "center")
            anchor_val = str(in_anc).strip()
            corner_mode = str(_get_prop_value(props, "corner_mode", "Round")).strip()
            return shape_transform(
                context,
                drawing=shp_val,
                mode="Round Corners",
                t=t_val,
                radius=radius_val,
                corner_mode=corner_mode,
                anchor=anchor_val,
            )
        if "flexor" in modo_clean:
            in_t = self.get_input_value(node, 1, context)
            if in_t is None or in_t == "":
                in_t = _get_prop_value(props, "t", _get_prop_value(props, "bend_t", "1.0"))
            bend_t = _eval_num_expr(in_t, context, 1.0)

            curve_in = self.get_input_value(node, 2, context)
            if curve_in is None or curve_in == "":
                curve_in = str(_get_prop_value(props, "curve", "30")).strip()

            in_anc = self.get_input_value(node, 3, context)
            if in_anc is None or in_anc == "":
                in_anc = _get_prop_value(props, "anchor", "center")
            anchor_val = str(in_anc).strip()
            axis_val = str(_get_prop_value(props, "axis", "x")).strip()
            return shape_transform(
                context,
                drawing=shp_val,
                mode="Flexor",
                curve=curve_in,
                t=bend_t,
                bend_t=bend_t,
                axis=axis_val,
                anchor=anchor_val,
            )
        if modo_clean in ("distort3",) or "distort2" in modo_clean or "distort 2" in modo_clean or "distort_2" in modo_clean or "distort" in modo_clean or "morph" in modo_clean:
            # Map wired inputs by canonical property name so dynamic rows never shift slots.
            prop_slot_map = {}
            for s_idx, inp_def in enumerate(node.get("inputs", []) or []):
                if isinstance(inp_def, dict):
                    p_key = inp_def.get("property")
                    if p_key:
                        prop_slot_map[str(p_key)] = s_idx

            def _read_distort_input(prop_name, fallback_slot, default_val):
                slot_idx = prop_slot_map.get(prop_name, fallback_slot if not prop_slot_map else None)
                val = self.get_input_value(node, slot_idx, context) if slot_idx is not None else None
                if val is None or str(val).strip() == "":
                    val = _get_prop_value(props, prop_name, default_val)
                return val

            if modo_clean == "distort3":
                tgt_val = resolve_shape_value(_read_distort_input("target_shape", 1, ""), context)
                t_val = _eval_num_expr(_read_distort_input("t", 2, "1.0"), context, 1.0)
                cut_mode_val = str(_read_distort_input("cut_mode", 3, "voronoi_seeded")).strip() or "voronoi_seeded"
                split_side_val = str(_read_distort_input("split_side", 4, "auto")).strip() or "auto"
                interp_mode_val = str(_read_distort_input("interp_mode", 5, "linear")).strip() or "linear"
                energy_val = _eval_num_expr(_read_distort_input("energy", 6, "0.35"), context, 0.35)
                step_val = _eval_num_expr(_read_distort_input("step_px", 7, "0"), context, 0.0)
                anchor_val = str(_read_distort_input("anchor", 8, "center")).strip() or "center"

                raw_csx = _read_distort_input("cut_size_x", None, "")
                raw_csy = _read_distort_input("cut_size_y", None, "")
                csx_val = _eval_num_expr(raw_csx, context, 0.0) if str(raw_csx).strip() != "" else 0.0
                csy_val = _eval_num_expr(raw_csy, context, 0.0) if str(raw_csy).strip() != "" else 0.0

                raw_pat = _read_distort_input("cut_pattern_shape", 9, "")
                pat_val = resolve_shape_value(raw_pat, context) if str(raw_pat or "").strip() else ""

                return shape_transform(
                    context,
                    drawing=shp_val,
                    mode="distort3",
                    target_shape=tgt_val,
                    t=t_val,
                    cut_mode=cut_mode_val,
                    split_side=split_side_val,
                    interp_mode=interp_mode_val,
                    cut_size_x=csx_val,
                    cut_size_y=csy_val,
                    cut_pattern_shape=pat_val,
                    step_px=step_val,
                    energy=energy_val,
                    anchor=anchor_val,
                )

            if "distort2" in modo_clean or "distort 2" in modo_clean or "distort_2" in modo_clean:
                mid_val = resolve_shape_value(_read_distort_input("mid_shape", 1, ""), context)
                tgt_val = resolve_shape_value(_read_distort_input("target_shape", 2, ""), context)
                t_val = _eval_num_expr(_read_distort_input("t", 3, "1.0"), context, 1.0)
                interp_mode_val = str(_read_distort_input("interp_mode", 4, "linear")).strip() or "linear"
                energy_val = _eval_num_expr(_read_distort_input("energy", 5, "0.35"), context, 0.35)
                step_val = _eval_num_expr(_read_distort_input("step_px", 6, "0"), context, 0.0)
                anchor_val = str(_read_distort_input("anchor", 7, "center")).strip() or "center"

                return shape_transform(
                    context,
                    drawing=shp_val,
                    mode="Distort2",
                    mid_shape=mid_val,
                    target_shape=tgt_val,
                    t=t_val,
                    interp_mode=interp_mode_val,
                    step_px=step_val,
                    energy=energy_val,
                    anchor=anchor_val,
                )

            tgt_val = resolve_shape_value(_read_distort_input("target_shape", 1, ""), context)
            t_val = _eval_num_expr(_read_distort_input("t", 2, "1.0"), context, 1.0)
            interp_mode_val = str(_read_distort_input("interp_mode", 3, "linear")).strip() or "linear"
            energy_val = _eval_num_expr(_read_distort_input("energy", 4, "0.35"), context, 0.35)
            step_val = _eval_num_expr(_read_distort_input("step_px", 5, "0"), context, 0.0)
            anchor_val = str(_read_distort_input("anchor", 6, "center")).strip() or "center"

            return shape_transform(
                context,
                drawing=shp_val,
                mode="Distort",
                target_shape=tgt_val,
                t=t_val,
                interp_mode=interp_mode_val,
                step_px=step_val,
                energy=energy_val,
                anchor=anchor_val,
            )

        in_t = self.get_input_value(node, 1, context)
        if in_t is None or in_t == "":
            in_t = _get_prop_value(props, "t", "1.0")
        t_val = _eval_num_expr(in_t, context, 1.0)

        in_r = self.get_input_value(node, 2, context)
        if in_r is None or in_r == "":
            in_r = _get_prop_value(props, "ratio", "1.0")
        ratio_val = _eval_num_expr(in_r, context, 1.0)

        in_anc = self.get_input_value(node, 3, context)
        if in_anc is None or in_anc == "":
            in_anc = _get_prop_value(props, "anchor", "center")
        anchor_val = str(in_anc).strip()
        inf_mode = str(_get_prop_value(props, "inflate_mode", "Circle")).strip()
        return shape_transform(
            context, drawing=shp_val, mode="Inflate", t=t_val, ratio=ratio_val, inflate_mode=inf_mode, anchor=anchor_val
        )
    except Exception as e:
        return f"[Err Transform: {e}]"


def eval_multi(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Shape/Multi`` composite geometric patterns and mosaics."""
    try:
        m_idx_cur = context.get(f"_gen_idx_{node_id}") if isinstance(context, dict) else None
        if m_idx_cur is not None:
            context["m_i"] = m_idx_cur
            context["multi_i"] = m_idx_cur
        upstream_overridden = False
        upstream_px = float(context.get("pos_x", 0.0)) if isinstance(context, dict) else 0.0
        upstream_py = float(context.get("pos_y", 0.0)) if isinstance(context, dict) else 0.0

        modo = str(_get_prop_value(props, "mode", "concentric_squares")).strip()
        from domain.nodes.shape_nodes import resolve_shape_value, shape_multi

        modo_clean = modo.lower()
        out_mode_val = str(_get_prop_value(props, "out_mode", "shape")).strip()
        loop_mode_val = str(_get_prop_value(props, "loop_mode", "shape")).strip()

        order_val = str(_get_prop_value(props, "order", "normal")).strip()
        for idx, inp in enumerate(node.get("inputs", [])):
            if str(inp.get("name", "")).strip().lower() in ("order", "numpad order"):
                val = self.get_input_value(node, idx, context)
                if val is not None and str(val).strip() != "":
                    order_val = str(val).strip()
                break

        tags_raw = None
        tags_from_wire = False
        for idx, inp in enumerate(node.get("inputs", [])):
            if str(inp.get("name", "")).strip().lower() in ("tags", "tag"):
                tags_raw = self.get_input_value(node, idx, context)
                tags_from_wire = (tags_raw is not None and str(tags_raw).strip() != "")
                break
        if tags_raw is None or str(tags_raw).strip() == "":
            tags_raw = str(_get_prop_value(props, "tags", _get_prop_value(props, "tag", ""))).strip()
        if tags_raw and not tags_from_wire:
            from domain.property_schema import resolve_property_value
            tags_raw = str(resolve_property_value("Shape/Multi", "tags", tags_raw, context, node_id=node_id))

        def _prep_multi_ctx():
            if isinstance(context, dict):
                context["pos_overridden"] = upstream_overridden
                if upstream_overridden:
                    context["pos_x"] = upstream_px
                    context["pos_y"] = upstream_py
                if m_idx_cur is not None:
                    context["m_i"] = m_idx_cur
                    context["multi_i"] = m_idx_cur

        if "square" in modo_clean or "multi1" in modo_clean:
            size_val = _eval_num_expr(
                self.get_input_value(node, 0, context) or _get_prop_value(props, "size", "100.0"), context, 100.0
            )
            px_val = self.get_input_value(node, 1, context)
            if px_val is None or str(px_val).strip() == "":
                px_val = _get_prop_value(props, "px", "4")
            sep_val = _eval_num_expr(
                self.get_input_value(node, 2, context) or _get_prop_value(props, "separation", "0.0"), context, 0.0
            )
            t_val = _eval_num_expr(self.get_input_value(node, 3, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
            anc_val = self.get_input_value(node, 4, context)
            if anc_val is None or str(anc_val).strip() == "":
                anc_val = _get_prop_value(props, "anchor", "center")
            _prep_multi_ctx()
            res = shape_multi(
                context,
                mode="Concentric Squares",
                size=size_val,
                px=px_val,
                separation=sep_val,
                t=t_val,
                anchor=anc_val,
                order=order_val,
                tags=tags_raw,
                out_mode=out_mode_val,
                loop_mode=loop_mode_val,
            )
        elif "diagonal" in modo_clean or "stripe" in modo_clean or "multi2" in modo_clean:
            w_val = _eval_num_expr(
                self.get_input_value(node, 0, context) or _get_prop_value(props, "width", "70.0"), context, 70.0
            )
            h_val = _eval_num_expr(
                self.get_input_value(node, 1, context) or _get_prop_value(props, "height", "50.0"), context, 50.0
            )
            px_val = self.get_input_value(node, 2, context)
            if px_val is None or str(px_val).strip() == "":
                px_val = _get_prop_value(props, "px", "6")
            sep_val = _eval_num_expr(
                self.get_input_value(node, 3, context) or _get_prop_value(props, "separation", "0.0"), context, 0.0
            )
            t_val = _eval_num_expr(self.get_input_value(node, 4, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
            anc_val = self.get_input_value(node, 5, context)
            if anc_val is None or str(anc_val).strip() == "":
                anc_val = _get_prop_value(props, "anchor", "center")
            _prep_multi_ctx()
            res = shape_multi(
                context,
                mode="Diagonal Stripes",
                width=w_val,
                height=h_val,
                px=px_val,
                separation=sep_val,
                t=t_val,
                anchor=anc_val,
                order=order_val,
                tags=tags_raw,
                out_mode=out_mode_val,
                loop_mode=loop_mode_val,
            )
        elif "ring" in modo_clean or "multi3" in modo_clean:
            if isinstance(context, dict):
                context["pos_overridden"] = False
            shp_val = self.get_input_value(node, 0, context)
            upstream_overridden = bool(context.get("pos_overridden")) if isinstance(context, dict) else False
            upstream_px = float(context.get("pos_x", 0.0)) if isinstance(context, dict) else 0.0
            upstream_py = float(context.get("pos_y", 0.0)) if isinstance(context, dict) else 0.0
            if not shp_val or str(shp_val).strip() == "":
                shp_val = str(_get_prop_value(props, "shape", "")).strip()
            shp_val = resolve_shape_value(shp_val, context)
            size_val = _eval_num_expr(
                self.get_input_value(node, 1, context) or _get_prop_value(props, "size", "100.0"), context, 100.0
            )
            bord_val = self.get_input_value(node, 2, context)
            if bord_val is None or str(bord_val).strip() == "":
                bord_val = _get_prop_value(props, "bord", "4")
            sep_val = _eval_num_expr(
                self.get_input_value(node, 3, context) or _get_prop_value(props, "separation", "0.0"), context, 0.0
            )
            t_val = _eval_num_expr(self.get_input_value(node, 4, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
            anc_val = self.get_input_value(node, 5, context)
            if anc_val is None or str(anc_val).strip() == "":
                anc_val = _get_prop_value(props, "anchor", "center")
            _prep_multi_ctx()
            res = shape_multi(
                context,
                drawing=shp_val,
                mode="Concentric Rings",
                size=size_val,
                bord=bord_val,
                separation=sep_val,
                t=t_val,
                anchor=anc_val,
                order=order_val,
                tags=tags_raw,
                out_mode=out_mode_val,
                loop_mode=loop_mode_val,
            )
        elif "multi-shape" in modo_clean or "multishape" in modo_clean or "multi5" in modo_clean:
            if isinstance(context, dict):
                context["pos_overridden"] = False
            shp_val = self.get_input_value(node, 0, context)
            upstream_overridden = bool(context.get("pos_overridden")) if isinstance(context, dict) else False
            upstream_px = float(context.get("pos_x", 0.0)) if isinstance(context, dict) else 0.0
            upstream_py = float(context.get("pos_y", 0.0)) if isinstance(context, dict) else 0.0
            if not shp_val or str(shp_val).strip() == "":
                shp_val = str(_get_prop_value(props, "shape", "")).strip()
            w_val = _eval_num_expr(
                self.get_input_value(node, 1, context) or _get_prop_value(props, "width", "60.0"), context, 60.0
            )
            h_val = _eval_num_expr(
                self.get_input_value(node, 2, context) or _get_prop_value(props, "height", "50.0"), context, 50.0
            )
            dx_val = _eval_num_expr(
                self.get_input_value(node, 3, context) or _get_prop_value(props, "dx", "0.0"), context, 0.0
            )
            dy_val = _eval_num_expr(
                self.get_input_value(node, 4, context) or _get_prop_value(props, "dy", "0.0"), context, 0.0
            )
            t_val = _eval_num_expr(self.get_input_value(node, 5, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
            anc_val = self.get_input_value(node, 6, context)
            if anc_val is None or str(anc_val).strip() == "":
                anc_val = _get_prop_value(props, "anchor", "center")
            _prep_multi_ctx()
            res = shape_multi(
                context,
                drawing=shp_val,
                mode="Multi-Shape Mosaic",
                width=w_val,
                height=h_val,
                dx=dx_val,
                dy=dy_val,
                t=t_val,
                anchor=anc_val,
                order=order_val,
                tags=tags_raw,
                out_mode=out_mode_val,
                loop_mode=loop_mode_val,
            )
        elif "polygon" in modo_clean or "mosaic" in modo_clean or "multi4" in modo_clean:
            size_val = _eval_num_expr(
                self.get_input_value(node, 0, context) or _get_prop_value(props, "size", "64.0"), context, 64.0
            )
            sides_val = int(
                _eval_num_expr(self.get_input_value(node, 1, context) or _get_prop_value(props, "sides", "6"), context, 6)
            )
            rings_val = int(
                _eval_num_expr(self.get_input_value(node, 2, context) or _get_prop_value(props, "rings", "1"), context, 1)
            )
            n_val = int(
                _eval_num_expr(
                    self.get_input_value(node, 3, context) or _get_prop_value(props, "n_layers", "25"), context, 25
                )
            )
            sep_val = _eval_num_expr(
                self.get_input_value(node, 4, context) or _get_prop_value(props, "separation", "0.0"), context, 0.0
            )
            t_val = _eval_num_expr(self.get_input_value(node, 5, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
            anc_val = self.get_input_value(node, 6, context)
            if anc_val is None or str(anc_val).strip() == "":
                anc_val = _get_prop_value(props, "anchor", "center")
            _prep_multi_ctx()
            res = shape_multi(
                context,
                mode="Polygonal Mosaic",
                size=size_val,
                sides=sides_val,
                rings=rings_val,
                n_layers=n_val,
                separation=sep_val,
                t=t_val,
                anchor=anc_val,
                order=order_val,
                tags=tags_raw,
                out_mode=out_mode_val,
                loop_mode=loop_mode_val,
            )
        elif "segment" in modo_clean or "border" in modo_clean or "multi6" in modo_clean:
            num_inputs = len(node.get("inputs", []))
            first_inp_name = str(node.get("inputs", [])[0].get("name", "")).strip().lower() if num_inputs > 0 else ""
            if num_inputs >= 8 or first_inp_name in ("shape", "base shape", "base_shape"):
                if isinstance(context, dict):
                    context["pos_overridden"] = False
                shp_val = self.get_input_value(node, 0, context)
                upstream_overridden = bool(context.get("pos_overridden")) if isinstance(context, dict) else False
                upstream_px = float(context.get("pos_x", 0.0)) if isinstance(context, dict) else 0.0
                upstream_py = float(context.get("pos_y", 0.0)) if isinstance(context, dict) else 0.0
                if not shp_val or str(shp_val).strip() == "":
                    shp_val = str(_get_prop_value(props, "shape", "")).strip()
                w_val = _eval_num_expr(
                    self.get_input_value(node, 1, context) or _get_prop_value(props, "width", "104.0"), context, 104.0
                )
                h_val = _eval_num_expr(
                    self.get_input_value(node, 2, context) or _get_prop_value(props, "height", "104.0"), context, 104.0
                )
                bord_val = _eval_num_expr(
                    self.get_input_value(node, 3, context) or _get_prop_value(props, "bord", "4.0"), context, 4.0
                )
                space_val = _eval_num_expr(
                    self.get_input_value(node, 4, context)
                    or _get_prop_value(props, "separation", _get_prop_value(props, "space", "0.0")),
                    context,
                    0.0,
                )
                len_val = _eval_num_expr(
                    self.get_input_value(node, 5, context) or _get_prop_value(props, "length", "20.0"), context, 20.0
                )
                t_val = _eval_num_expr(
                    self.get_input_value(node, 6, context) or _get_prop_value(props, "t", "1.0"), context, 1.0
                )
                anc_val = self.get_input_value(node, 7, context)
                if anc_val is None or str(anc_val).strip() == "":
                    anc_val = _get_prop_value(props, "anchor", "center")
            else:
                shp_val = str(_get_prop_value(props, "shape", "")).strip()
                w_val = _eval_num_expr(
                    self.get_input_value(node, 0, context) or _get_prop_value(props, "width", "104.0"), context, 104.0
                )
                h_val = _eval_num_expr(
                    self.get_input_value(node, 1, context) or _get_prop_value(props, "height", "104.0"), context, 104.0
                )
                bord_val = _eval_num_expr(
                    self.get_input_value(node, 2, context) or _get_prop_value(props, "bord", "4.0"), context, 4.0
                )
                space_val = _eval_num_expr(
                    self.get_input_value(node, 3, context)
                    or _get_prop_value(props, "separation", _get_prop_value(props, "space", "0.0")),
                    context,
                    0.0,
                )
                len_val = _eval_num_expr(
                    self.get_input_value(node, 4, context) or _get_prop_value(props, "length", "20.0"), context, 20.0
                )
                t_val = _eval_num_expr(
                    self.get_input_value(node, 5, context) or _get_prop_value(props, "t", "1.0"), context, 1.0
                )
                anc_val = self.get_input_value(node, 6, context)
                if anc_val is None or str(anc_val).strip() == "":
                    anc_val = _get_prop_value(props, "anchor", "center")
            _prep_multi_ctx()
            res = shape_multi(
                context,
                drawing=shp_val,
                mode="Segmented Border",
                width=w_val,
                height=h_val,
                bord=bord_val,
                space=space_val,
                length=len_val,
                separation=space_val,
                t=t_val,
                anchor=anc_val,
                order=order_val,
                tags=tags_raw,
                out_mode=out_mode_val,
                loop_mode=loop_mode_val,
            )
        elif "rosette" in modo_clean or "radial" in modo_clean or "multi7" in modo_clean:
            parts_val = int(
                _eval_num_expr(self.get_input_value(node, 0, context) or _get_prop_value(props, "parts", "12"), context, 12)
            )
            r_out_val = _eval_num_expr(
                self.get_input_value(node, 1, context) or _get_prop_value(props, "r_out", "50.0"), context, 50.0
            )
            r_in_val = _eval_num_expr(
                self.get_input_value(node, 2, context) or _get_prop_value(props, "r_in", "0.0"), context, 0.0
            )
            sep_val = _eval_num_expr(
                self.get_input_value(node, 3, context) or _get_prop_value(props, "separation", "0.0"), context, 0.0
            )
            t_val = _eval_num_expr(self.get_input_value(node, 4, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
            anc_val = self.get_input_value(node, 5, context)
            if anc_val is None or str(anc_val).strip() == "":
                anc_val = _get_prop_value(props, "anchor", "center")
            _prep_multi_ctx()
            res = shape_multi(
                context,
                mode="Radial Rosette",
                parts=parts_val,
                r_out=r_out_val,
                r_in=r_in_val,
                separation=sep_val,
                t=t_val,
                anchor=anc_val,
                order=order_val,
                tags=tags_raw,
                out_mode=out_mode_val,
                loop_mode=loop_mode_val,
            )
        elif "tunnel" in modo_clean or "cascade" in modo_clean or "multi8" in modo_clean:
            if isinstance(context, dict):
                context["pos_overridden"] = False
            shp_val = self.get_input_value(node, 0, context)
            upstream_overridden = bool(context.get("pos_overridden")) if isinstance(context, dict) else False
            upstream_px = float(context.get("pos_x", 0.0)) if isinstance(context, dict) else 0.0
            upstream_py = float(context.get("pos_y", 0.0)) if isinstance(context, dict) else 0.0
            if not shp_val or str(shp_val).strip() == "":
                shp_val = str(_get_prop_value(props, "shape", "")).strip()
            shp_val = resolve_shape_value(shp_val, context)
            s1_val = _eval_num_expr(
                self.get_input_value(node, 1, context) or _get_prop_value(props, "size1", "100.0"), context, 100.0
            )
            s2_val = _eval_num_expr(
                self.get_input_value(node, 2, context) or _get_prop_value(props, "size2", "10.0"), context, 10.0
            )
            loop_val = int(
                _eval_num_expr(self.get_input_value(node, 3, context) or _get_prop_value(props, "loop", "8"), context, 8)
            )
            sep_val = _eval_num_expr(
                self.get_input_value(node, 4, context) or _get_prop_value(props, "separation", "0.0"), context, 0.0
            )

            num_inputs = len(node.get("inputs", []))
            inp_5_name = str(node.get("inputs", [])[5].get("name", "")).lower() if num_inputs > 5 else ""
            if num_inputs >= 8 or inp_5_name.startswith("dir") or inp_5_name.startswith("ang"):
                ang_val = self.get_input_value(node, 5, context)
                if ang_val is None or str(ang_val).strip() == "":
                    ang_val = _get_prop_value(props, "angle", _get_prop_value(props, "direction", "0.0"))
                t_val = _eval_num_expr(
                    self.get_input_value(node, 6, context) or _get_prop_value(props, "t", "1.0"), context, 1.0
                )
                anc_val = self.get_input_value(node, 7, context)
                if anc_val is None or str(anc_val).strip() == "":
                    anc_val = _get_prop_value(props, "anchor", "center")
            else:
                ang_val = _get_prop_value(props, "angle", _get_prop_value(props, "direction", "0.0"))
                t_val = _eval_num_expr(
                    self.get_input_value(node, 5, context) or _get_prop_value(props, "t", "1.0"), context, 1.0
                )
                anc_val = self.get_input_value(node, 6, context)
                if anc_val is None or str(anc_val).strip() == "":
                    anc_val = _get_prop_value(props, "anchor", "center")

            _prep_multi_ctx()
            res = shape_multi(
                context,
                drawing=shp_val,
                mode="Tunnel / Cascade",
                size1=s1_val,
                size2=s2_val,
                loop=loop_val,
                separation=sep_val,
                angle=ang_val,
                t=t_val,
                anchor=anc_val,
                order=order_val,
                tags=tags_raw,
                out_mode=out_mode_val,
                loop_mode=loop_mode_val,
            )
        elif "banner" in modo_clean:
            w_val = _eval_num_expr(
                self.get_input_value(node, 0, context) or _get_prop_value(props, "width", "200.0"), context, 200.0
            )
            h_val = _eval_num_expr(
                self.get_input_value(node, 1, context) or _get_prop_value(props, "height", "50.0"), context, 50.0
            )
            tip_val = self.get_input_value(node, 2, context)
            if tip_val is None or str(tip_val).strip() == "":
                tip_val = _get_prop_value(props, "tip_style", _get_prop_value(props, "style", "Arrow"))
            fold_val = _eval_num_expr(
                self.get_input_value(node, 3, context)
                or _get_prop_value(props, "fold_w", _get_prop_value(props, "fold_width", "0.0")),
                context,
                0.0,
            )
            bord_val = _eval_num_expr(
                self.get_input_value(node, 4, context) or _get_prop_value(props, "bord", "0.0"), context, 0.0
            )
            t_val = _eval_num_expr(self.get_input_value(node, 5, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
            anc_val = self.get_input_value(node, 6, context)
            if anc_val is None or str(anc_val).strip() == "":
                anc_val = _get_prop_value(props, "anchor", "center")
            _prep_multi_ctx()
            res = shape_multi(
                context,
                mode="Banner",
                width=w_val,
                height=h_val,
                tip_style=tip_val,
                fold_w=fold_val,
                bord=bord_val,
                t=t_val,
                anchor=anc_val,
                tags=tags_raw,
                out_mode=out_mode_val,
                loop_mode=loop_mode_val,
            )
        elif "gear" in modo_clean:
            teeth_val = int(
                _eval_num_expr(
                    self.get_input_value(node, 0, context)
                    or _get_prop_value(props, "parts", _get_prop_value(props, "teeth", "8")),
                    context,
                    8,
                )
            )
            ro_val = _eval_num_expr(
                self.get_input_value(node, 1, context)
                or _get_prop_value(props, "r_out", _get_prop_value(props, "radius", "60.0")),
                context,
                60.0,
            )
            ri_val = _eval_num_expr(
                self.get_input_value(node, 2, context)
                or _get_prop_value(props, "r_in", _get_prop_value(props, "root_radius", "45.0")),
                context,
                45.0,
            )
            rh_val = _eval_num_expr(
                self.get_input_value(node, 3, context)
                or _get_prop_value(props, "r_hole", _get_prop_value(props, "hole_radius", "15.0")),
                context,
                15.0,
            )
            slant_val = _eval_num_expr(
                self.get_input_value(node, 4, context)
                or _get_prop_value(props, "slant", _get_prop_value(props, "tooth_slant", "0.35")),
                context,
                0.35,
            )
            t_val = _eval_num_expr(self.get_input_value(node, 5, context) or _get_prop_value(props, "t", "1.0"), context, 1.0)
            anc_val = self.get_input_value(node, 6, context)
            if anc_val is None or str(anc_val).strip() == "":
                anc_val = _get_prop_value(props, "anchor", "center")
            _prep_multi_ctx()
            res = shape_multi(
                context,
                mode="Gear",
                parts=teeth_val,
                r_out=ro_val,
                r_in=ri_val,
                r_hole=rh_val,
                slant=slant_val,
                t=t_val,
                anchor=anc_val,
                tags=tags_raw,
                out_mode=out_mode_val,
                loop_mode=loop_mode_val,
            )
        else:
            _prep_multi_ctx()
            res = shape_multi(context, mode=modo, tags=tags_raw, out_mode=out_mode_val, loop_mode=loop_mode_val)

        if isinstance(res, (tuple, list)):
            if output_slot_index < len(res):
                return str(res[output_slot_index])
            return str(res[0])
        return str(res)
    except Exception as e:
        return f"[Err Multi: {e}]"


def eval_img_to_shape(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Shape/IMG to Shape`` raster-to-vector tracing."""
    try:
        img_path = self.get_input_value(node, 0, context)
        if not img_path or str(img_path).strip() == "":
            img_path = str(_get_prop_value(props, "image_path", "")).strip()

        frame_raw = self.get_input_value(node, 1, context)
        if not frame_raw or str(frame_raw).strip() == "":
            frame_raw = _get_prop_value(props, "frame_idx", "1")

        from infrastructure.img_tracer_engine import _is_animated_gif

        if _is_animated_gif(img_path) and str(frame_raw).strip() in ("1", ""):
            frame_raw = "ish_i"

        if isinstance(context, dict) and "ish_i" not in context:
            context["ish_i"] = int(context.get("j", 1))

        frame_index = int(_eval_num_expr(frame_raw, context, 1.0))
        if isinstance(context, dict):
            context["ish_i"] = frame_index

        def _num_port(slot_idx, prop_key, default_str, default_float, as_int=False):
            raw = self.get_input_value(node, slot_idx, context)
            if not raw or str(raw).strip() == "":
                raw = _get_prop_value(props, prop_key, default_str)
            val = _eval_num_expr(raw, context, default_float)
            return int(val) if as_int else float(val)

        threshold = _num_port(2, "threshold", "128", 128.0, as_int=True)
        tolerance = _num_port(3, "tolerance", "1.0", 1.0)
        alphamax = _num_port(4, "alphamax", "1.0", 1.0)
        opttoler = _num_port(5, "opttoler", "0.2", 0.2)
        out_scale = _num_port(6, "out_scale", "1.0", 1.0)
        if out_scale <= 0:
            out_scale = 1.0
        out_w = _num_port(7, "out_w", "0.0", 0.0)
        out_h = _num_port(8, "out_h", "0.0", 0.0)
        offset_x = _num_port(9, "offset_x", "0.0", 0.0)
        offset_y = _num_port(10, "offset_y", "0.0", 0.0)
        img_scale = _num_port(11, "img_scale", "1.0", 1.0)

        bin_mode = self.get_input_value(node, 12, context)
        if not bin_mode or str(bin_mode).strip() == "":
            bin_mode = str(_get_prop_value(props, "bin_mode", "Luminance")).strip()

        mode = str(_get_prop_value(props, "mode", "potrace")).strip()
        anchor = str(_get_prop_value(props, "anchor", "center")).strip().lower()
        if anchor == "absolute":
            unit = (
                (
                    context.get("syl")
                    or context.get("char")
                    or context.get("word")
                    or context.get("line")
                    or context.get("active_unit")
                )
                if isinstance(context, dict)
                else None
            )
            pos_x = (
                float(
                    context.get(
                        "fx_pos_x",
                        getattr(unit, "x", getattr(unit, "center", getattr(context.get("line", None), "x", 0.0))),
                    )
                )
                if isinstance(context, dict)
                else 0.0
            )
            pos_y = (
                float(
                    context.get(
                        "fx_pos_y",
                        getattr(unit, "y", getattr(unit, "middle", getattr(context.get("line", None), "y", 0.0))),
                    )
                )
                if isinstance(context, dict)
                else 0.0
            )
            offset_x += pos_x
            offset_y += pos_y

        invert = str(_get_prop_value(props, "invert", "normal")).strip().lower() in ("inverted", "invert")
        use_inverted_img = str(_get_prop_value(props, "invert_img", "normal")).strip().lower() in ("inverted", "invert")

        from infrastructure.img_tracer_engine import trace_image

        traced = trace_image(
            image_path=img_path,
            mode=mode,
            threshold=threshold,
            invert=invert,
            tolerance=tolerance,
            out_scale=out_scale,
            out_w=out_w,
            out_h=out_h,
            anchor=anchor,
            offset_x=offset_x,
            offset_y=offset_y,
            img_scale=img_scale,
            bin_mode=bin_mode,
            alphamax=alphamax,
            opttoler=opttoler,
            frame_index=frame_index,
            invert_img=use_inverted_img,
        )

        tot_fr = traced.get("total_frames", 1)
        if isinstance(context, dict):
            context["ish_n"] = tot_fr
            context["ish_max"] = tot_fr
            context["total_frames"] = tot_fr

        if output_slot_index == 1:
            return str(traced.get("width", 0.0))
        if output_slot_index == 2:
            return str(traced.get("height", 0.0))
        if output_slot_index == 3:
            return str(traced.get("points", 0))
        if output_slot_index == 4:
            return str(traced.get("shapes_array", ""))
        if output_slot_index == 5:
            return str(tot_fr)
        return traced.get("shape", "")
    except Exception as e:
        return f"[Err IMG to Shape: {e}]"


def eval_concentric_borders(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Shape/Concentric Borders`` nested offset contour generation."""
    try:
        if isinstance(context, dict):
            context["pos_overridden"] = False
        shp_raw = self.get_input_value(node, 0, context)
        upstream_overridden = bool(context.get("pos_overridden")) if isinstance(context, dict) else False
        upstream_px = float(context.get("pos_x", 0.0)) if isinstance(context, dict) else 0.0
        upstream_py = float(context.get("pos_y", 0.0)) if isinstance(context, dict) else 0.0
        if shp_raw == "":
            shp_raw = str(_get_prop_value(props, "shape", "")).strip()

        mode_raw = self.get_input_value(node, 1, context)
        if mode_raw == "":
            mode_raw = str(_get_prop_value(props, "mode", "hollow")).strip()

        loops_raw = self.get_input_value(node, 2, context)
        if loops_raw == "":
            loops_raw = str(_get_prop_value(props, "loop_count", _get_prop_value(props, "max_rings", "5"))).strip()

        sep_raw = self.get_input_value(node, 3, context)
        if sep_raw == "":
            sep_raw = str(_get_prop_value(props, "separation", "5")).strip()

        ov_raw = self.get_input_value(node, 4, context)
        if ov_raw == "":
            ov_raw = str(_get_prop_value(props, "overlap", "0.5")).strip()

        anchor_raw = self.get_input_value(node, 5, context)
        if anchor_raw == "":
            anchor_raw = str(_get_prop_value(props, "anchor", "relative")).strip()

        out_mode_raw = str(_get_prop_value(props, "out_mode", "shape")).strip()

        if isinstance(context, dict):
            context["pos_overridden"] = upstream_overridden
            if upstream_overridden:
                context["pos_x"] = upstream_px
                context["pos_y"] = upstream_py
            if f"_gen_idx_{node_id}" in context:
                context["b_i"] = context[f"_gen_idx_{node_id}"]
                context["ring_i"] = context[f"_gen_idx_{node_id}"]

        from domain.nodes.shape_nodes import shape_concentric_borders_node

        ring_shp, pos_str, idx_ring, total_rings = shape_concentric_borders_node(
            context,
            shape=shp_raw,
            separation=sep_raw,
            overlap=ov_raw,
            mode=mode_raw,
            loop_count=loops_raw,
            out_mode=out_mode_raw,
            anchor=anchor_raw,
        )

        if output_slot_index == 1:
            from domain.nodes.shape_nodes import resolve_unit_origin

            parent_x, parent_y = resolve_unit_origin(
                context,
                upstream_overridden=upstream_overridden,
                upstream_px=upstream_px,
                upstream_py=upstream_py,
            )
            return f"\\pos({round(parent_x, 2)},{round(parent_y, 2)})" if (parent_x != 0 or parent_y != 0) else pos_str
        if output_slot_index == 2:
            return str(idx_ring)
        if output_slot_index == 3:
            return str(total_rings)
        return ring_shp
    except Exception as e:
        return f"[Err Concentric Borders: {e}]"


def eval_walker(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Shape/Walker`` parametric arc-length path trimming."""
    try:
        shp_raw = self.get_input_value(node, 0, context)
        if shp_raw == "":
            shp_raw = str(_get_prop_value(props, "shape", "")).strip()

        prog_raw = self.get_input_value(node, 1, context)
        if prog_raw == "":
            prog_raw = str(_get_prop_value(props, "progress", "1.0")).strip()

        start_raw = self.get_input_value(node, 2, context)
        if start_raw == "":
            start_raw = str(_get_prop_value(props, "start_t", "0.0")).strip()

        sub_raw = self.get_input_value(node, 3, context)
        if sub_raw == "":
            sub_raw = str(_get_prop_value(props, "subdivs", "30")).strip()

        mode_raw = str(_get_prop_value(props, "mode", "global")).strip()
        inv_raw = str(_get_prop_value(props, "invert", "normal")).strip()
        close_raw = _get_prop_value(props, "close_path", False)

        from domain.nodes.shape_nodes import shape_walker_node

        cut_shp, pos_str, angle_deg, cut_len, tip_x, tip_y = shape_walker_node(
            context,
            shape=shp_raw,
            progress=prog_raw,
            start_t=start_raw,
            mode=mode_raw,
            invert=inv_raw,
            subdivs=sub_raw,
            close_path=close_raw,
        )

        if output_slot_index == 1:
            return pos_str
        if output_slot_index == 2:
            frz_val = f"{angle_deg:.2f}".rstrip("0").rstrip(".")
            if not frz_val or frz_val == "-0" or frz_val.endswith("."):
                frz_val = "0"
            return f"\\frz{frz_val}"
        if output_slot_index == 3:
            return str(cut_len)
        if output_slot_index == 4:
            return str(tip_x)
        if output_slot_index == 5:
            return str(tip_y)
        return cut_shp
    except Exception as e:
        return f"[Err Walker: {e}]"


def eval_stroke(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Shape/Stroke`` outline thickening and cap/join geometry."""
    try:
        is_connected = self.is_port_connected(node, 0)
        shp_raw = self.get_input_value(node, 0, context)
        if not is_connected and shp_raw == "":
            shp_raw = str(_get_prop_value(props, "shape", "")).strip()

        w_raw = self.get_input_value(node, 1, context)
        if w_raw == "":
            w_raw = str(_get_prop_value(props, "width", "4.0")).strip()

        cap_raw = self.get_input_value(node, 2, context)
        if cap_raw == "":
            cap_raw = str(_get_prop_value(props, "cap_mode", _get_prop_value(props, "cap", "bezier"))).strip()

        join_raw = str(_get_prop_value(props, "join_mode", _get_prop_value(props, "join", "round"))).strip()
        miter_raw = str(_get_prop_value(props, "miter_limit", "2.0")).strip()

        if output_slot_index == 1:
            return str(w_raw)

        if is_connected and not shp_raw:
            return ""

        from domain.nodes.shape_nodes import shape_stroke_node

        return shape_stroke_node(
            context,
            shape=shp_raw,
            width=w_raw,
            cap_mode=cap_raw,
            join_mode=join_raw,
            miter_limit=miter_raw,
        )
    except Exception as e:
        return f"[Err Stroke: {e}]"


def eval_clipper(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Shape/Clipper`` boolean CSG, offset, and Minkowski operations."""
    try:
        raw_mode = self.get_named_input_or_prop(node, "mode", default_slot_idx=2, default_val="difference", context=context)
        mode_clean = str(raw_mode).strip().lower()

        raw_a = self.get_named_input_or_prop(node, "shape_a", default_slot_idx=0, default_val="", context=context)
        if not raw_a or str(raw_a).strip() == "":
            unit = (
                context.get("active_unit")
                if isinstance(context, dict)
                else (context.get("syl") if isinstance(context, dict) else None)
            )
            line = (
                context.get("active_line")
                if isinstance(context, dict)
                else (context.get("line") if isinstance(context, dict) else None)
            )
            if unit:
                raw_a = getattr(unit, "text_stripped", getattr(unit, "text", ""))
            elif line:
                raw_a = getattr(line, "text_stripped", getattr(line, "text", ""))

        raw_b = self.get_named_input_or_prop(node, "shape_b", default_slot_idx=1, default_val="", context=context)
        raw_delta = self.get_named_input_or_prop(node, "delta", default_slot_idx=3, default_val="0.0", context=context)
        raw_subj_fill = self.get_named_input_or_prop(node, "subj_fill", default_slot_idx=4, default_val="evenodd", context=context)
        raw_clip_fill = self.get_named_input_or_prop(node, "clip_fill", default_slot_idx=5, default_val="evenodd", context=context)
        raw_join = self.get_named_input_or_prop(node, "join_type", default_slot_idx=6, default_val="round", context=context)
        raw_end = self.get_named_input_or_prop(node, "end_type", default_slot_idx=7, default_val="closed_polygon", context=context)
        raw_miter = self.get_named_input_or_prop(node, "miter_limit", default_slot_idx=8, default_val="2.0", context=context)
        raw_post_offset = self.get_named_input_or_prop(node, "post_offset", default_slot_idx=9, default_val="", context=context)
        raw_clean = self.get_named_input_or_prop(node, "clean_dist", default_slot_idx=10, default_val="0.0", context=context)
        raw_anchor = self.get_named_input_or_prop(node, "anchor", default_slot_idx=11, default_val="center", context=context)

        out_mode_raw = self.get_named_input_or_prop(node, "out_mode", default_val="shape", context=context)
        strictly_simple_raw = self.get_named_input_or_prop(node, "strictly_simple", default_val="0", context=context)
        reverse_subj_raw = self.get_named_input_or_prop(node, "reverse_subj", default_val="0", context=context)
        reverse_clip_raw = self.get_named_input_or_prop(node, "reverse_clip", default_val="0", context=context)
        arc_tolerance_raw = _get_prop_value(props, "arc_tolerance", "0.25")
        scale_raw = _get_prop_value(props, "scale", "10000.0")

        from domain.nodes.shape_nodes import shape_clipper_node

        common_kwargs = dict(
            shape_a=raw_a,
            shape_b=raw_b,
            mode=mode_clean,
            delta=raw_delta,
            subj_fill=raw_subj_fill,
            clip_fill=raw_clip_fill,
            join_type=raw_join,
            end_type=raw_end,
            miter_limit=raw_miter,
            post_offset=raw_post_offset,
            arc_tolerance=arc_tolerance_raw,
            clean_dist=raw_clean,
            strictly_simple=strictly_simple_raw,
            reverse_subj=reverse_subj_raw,
            reverse_clip=reverse_clip_raw,
            anchor=raw_anchor,
            out_mode=out_mode_raw,
            scale=scale_raw,
        )
        if output_slot_index == 1:
            return shape_clipper_node(context, return_list=True, **common_kwargs)
        if output_slot_index == 2:
            return shape_clipper_node(context, return_bbox=True, **common_kwargs)
        return shape_clipper_node(context, **common_kwargs)
    except Exception as e:
        import traceback

        print(f"[Pyxis Node Error] Exception in 'Clipper': {e}")
        traceback.print_exc()
        return f"[Err Clipper: {e}]"


def eval_union_divide(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Shape/Union & Divide`` topological island/subpath splitting and union."""
    try:
        mode_raw = str(_get_prop_value(props, "mode", "divide")).strip()
        fill_type_raw = str(_get_prop_value(props, "fill_type", _get_prop_value(props, "fill_rule", "evenodd"))).strip()
        clean_raw = str(_get_prop_value(props, "clean_self_intersect", "1")).strip()
        tags_raw = str(props.get("tags", "")).strip()
        tagmode_raw = str(props.get("tagmode", "ipol")).strip()
        order_raw = str(props.get("order", "79")).strip()

        is_conn_0 = self.is_port_connected(node, 0)
        if isinstance(context, dict):
            context["pos_overridden"] = False
        shp_raw = self.get_input_value(node, 0, context)
        upstream_overridden = bool(context.get("pos_overridden")) if isinstance(context, dict) else False
        upstream_px = float(context.get("pos_x", 0.0)) if isinstance(context, dict) else 0.0
        upstream_py = float(context.get("pos_y", 0.0)) if isinstance(context, dict) else 0.0
        if not is_conn_0 and (shp_raw == "" or shp_raw is None):
            shp_raw = str(_get_prop_value(props, "shape", _get_prop_value(props, "shape_in", ""))).strip()
        if not shp_raw or str(shp_raw).strip() == "":
            unit = (
                context.get("active_unit")
                if isinstance(context, dict)
                else (context.get("syl") if isinstance(context, dict) else None)
            )
            line = (
                context.get("active_line")
                if isinstance(context, dict)
                else (context.get("line") if isinstance(context, dict) else None)
            )
            if unit:
                shp_raw = getattr(unit, "text_stripped", getattr(unit, "text", ""))
            elif line:
                shp_raw = getattr(line, "text_stripped", getattr(line, "text", ""))

        mode_clean = mode_raw.lower()
        is_union = "union" in mode_clean
        is_subpaths = "subpath" in mode_clean or "sub-path" in mode_clean
        is_single_out = is_union

        _SHAPE_ANCHORS = ("center", "origin", "relative", "absolute")
        _PIECE_ANCHORS = ("pieces", "relative", "relative2", "parent_org", "pos", "absolute")
        anchor_raw = "center" if is_union else "pieces"
        anchor_clean = anchor_raw
        shp_b_raw = ""
        if is_union:
            is_conn_1 = self.is_port_connected(node, 1)
            shp_b_raw = self.get_input_value(node, 1, context)
            if not is_conn_1 and shp_b_raw == "":
                shp_b_raw = str(_get_prop_value(props, "shape_b", "")).strip()
            p2_val = self.get_input_value(node, 2, context)
            if p2_val != "":
                fill_type_raw = str(p2_val).strip()
            p3_val = self.get_input_value(node, 3, context)
            if p3_val != "":
                clean_raw = str(p3_val).strip()
            p4_val = self.get_input_value(node, 4, context)
            if p4_val != "":
                anchor_raw = str(p4_val).strip()
            else:
                anchor_raw = str(_get_prop_value(props, "anchor", "center")).strip()
            anchor_clean = anchor_raw.lower() if anchor_raw.lower() in _SHAPE_ANCHORS else "center"
        elif is_subpaths:
            p1_val = self.get_input_value(node, 1, context)
            anchor_raw = str(p1_val).strip() if p1_val != "" else str(_get_prop_value(props, "anchor", "pieces")).strip()
            p2_val = self.get_input_value(node, 2, context)
            order_raw = str(p2_val).strip() if p2_val != "" else str(_get_prop_value(props, "order", "79")).strip()
            anchor_clean = anchor_raw.lower() if anchor_raw.lower() in _PIECE_ANCHORS else "pieces"
        else:
            p1_val = self.get_input_value(node, 1, context)
            if p1_val != "":
                fill_type_raw = str(p1_val).strip()
            p2_val = self.get_input_value(node, 2, context)
            if p2_val != "":
                clean_raw = str(p2_val).strip()
            p3_val = self.get_input_value(node, 3, context)
            anchor_raw = str(p3_val).strip() if p3_val != "" else str(_get_prop_value(props, "anchor", "pieces")).strip()
            p4_val = self.get_input_value(node, 4, context)
            order_raw = str(p4_val).strip() if p4_val != "" else str(_get_prop_value(props, "order", "79")).strip()
            anchor_clean = anchor_raw.lower() if anchor_raw.lower() in _PIECE_ANCHORS else "pieces"

        d_val = (
            int(float(context.get(f"_gen_idx_{node_id}", context.get("d_i", context.get("fx_i", 1)))))
            if isinstance(context, dict)
            else 1
        )

        from domain.clipper_engine import ClipperEngine
        from domain.nodes.shape_nodes import (
            get_drawing_bbox,
            resolve_shape_value,
            resolve_unit_origin,
            shape_union_divide_node,
            split_shape_and_tags,
        )

        parent_x, parent_y = resolve_unit_origin(
            context,
            upstream_overridden=upstream_overridden,
            upstream_px=upstream_px,
            upstream_py=upstream_py,
        )
        abs_pos_tag = (round(parent_x, 4), round(parent_y, 4)) if anchor_clean == "absolute" else None
        memo_key = (
            f"_sud_eval_{node_id}_{hash(str(shp_raw))}_{hash(str(shp_b_raw))}_"
            f"{hash(str(order_raw))}_{mode_clean}_{anchor_clean}_{fill_type_raw}_{clean_raw}_{abs_pos_tag}"
        )
        cached_res = context.get(memo_key) if isinstance(context, dict) else None

        if cached_res is None:
            pieces = shape_union_divide_node(
                context=context,
                drawing=shp_raw,
                shape_b=shp_b_raw,
                mode=mode_raw,
                anchor=anchor_clean,
                fill_type=fill_type_raw,
                clean_self_intersect=clean_raw,
                index_d=d_val,
                order=order_raw,
                return_all_pieces=True,
            )
            all_pieces = pieces if isinstance(pieces, list) else ([pieces] if pieces else [])

            geom_shp = resolve_shape_value(shp_raw, context)
            if isinstance(geom_shp, list):
                geom_shp = [split_shape_and_tags(s)[1] for s in geom_shp]
            elif geom_shp:
                geom_shp = split_shape_and_tags(geom_shp)[1]

            geom_shp_b = resolve_shape_value(shp_b_raw, context) if shp_b_raw else ""
            if isinstance(geom_shp_b, list):
                geom_shp_b = [split_shape_and_tags(s)[1] for s in geom_shp_b]
            elif geom_shp_b:
                geom_shp_b = split_shape_and_tags(geom_shp_b)[1]

            bbox_str = ""
            shapes_for_bbox = []
            if isinstance(geom_shp, list):
                shapes_for_bbox.extend(geom_shp)
            elif geom_shp:
                shapes_for_bbox.append(geom_shp)

            if is_union:
                if isinstance(geom_shp_b, list):
                    shapes_for_bbox.extend(geom_shp_b)
                elif geom_shp_b:
                    shapes_for_bbox.append(geom_shp_b)

            if shapes_for_bbox:
                g_bbox = get_drawing_bbox(shapes_for_bbox)
                if g_bbox:
                    w = max(0.001, g_bbox[2] - g_bbox[0])
                    h = max(0.001, g_bbox[3] - g_bbox[1])
                    cx = g_bbox[0] + w * 0.5
                    cy = g_bbox[1] + h * 0.5
                    bbox_str = f"{g_bbox[0]},{g_bbox[1]},{g_bbox[2]},{g_bbox[3]},{cx},{cy},{w},{h}"

            piece_offsets = []
            if not is_union and shapes_for_bbox:
                clean_bool = clean_raw.lower() not in ("0", "false", "no", "")
                raw_islands = (
                    ClipperEngine.decompose_shape_subpaths(geom_shp, bbox_mode="marco", order=order_raw)
                    if is_subpaths
                    else ClipperEngine.decompose_shape_islands(
                        geom_shp,
                        fill_rule=fill_type_raw,
                        bbox_mode="marco",
                        clean_self_intersect=clean_bool,
                        order=order_raw,
                    )
                )
                for p_raw in raw_islands:
                    p_bx = get_drawing_bbox(p_raw)
                    if p_bx:
                        p_mid_x = (p_bx[0] + p_bx[2]) * 0.5
                        p_mid_y = (p_bx[1] + p_bx[3]) * 0.5
                        piece_offsets.append((p_mid_x, p_mid_y))
                    else:
                        piece_offsets.append((0.0, 0.0))

            cached_res = (all_pieces, bbox_str, piece_offsets)
            if isinstance(context, dict):
                context[memo_key] = cached_res

        all_pieces, bbox_str, piece_offsets = cached_res
        total_count = len(all_pieces)

        if isinstance(context, dict):
            eff_total = 1 if is_single_out else total_count
            context["d_i"] = 1 if is_single_out else d_val
            context["d_n"] = eff_total
            context["d_max"] = eff_total
            context["divide_loop_count"] = eff_total
            if not is_single_out:
                context["maxloop"] = total_count

        if output_slot_index == 1:
            return json.dumps(all_pieces, ensure_ascii=False)
        if output_slot_index == 2:
            return bbox_str

        if not all_pieces:
            return ""
        if is_union:
            if isinstance(context, dict):
                context["d_x"] = float(round(parent_x, 3))
                context["d_y"] = float(round(parent_y, 3))
                context["pos_overridden"] = False
                if anchor_clean == "relative":
                    context["has_org"] = True
                    if not context.get("org_overridden"):
                        context["org_x"] = round(parent_x, 3)
                        context["org_y"] = round(parent_y, 3)
                        context["fx_org_x"] = round(parent_x, 3)
                        context["fx_org_y"] = round(parent_y, 3)
                else:
                    context["has_org"] = False
            return all_pieces[0]
        target_idx = max(1, min(total_count, d_val)) - 1

        if isinstance(context, dict):
            if target_idx < len(piece_offsets):
                off_x, off_y = piece_offsets[target_idx]
                abs_x = parent_x + off_x
                abs_y = parent_y + off_y
            else:
                abs_x, abs_y = parent_x, parent_y

            context["d_x"] = float(round(abs_x, 3))
            context["d_y"] = float(round(abs_y, 3))

            if anchor_clean == "pieces":
                r_x, r_y = round(abs_x, 3), round(abs_y, 3)
                context["x"] = r_x
                context["y"] = r_y
                context["fx_pos_x"] = r_x
                context["fx_pos_y"] = r_y
                context["pos_x"] = r_x
                context["pos_y"] = r_y
                context["pos_overridden"] = True
                context["has_org"] = True
                if not context.get("org_overridden"):
                    context["org_x"] = r_x
                    context["org_y"] = r_y
                    context["fx_org_x"] = r_x
                    context["fx_org_y"] = r_y
            elif anchor_clean == "parent_org":
                r_x, r_y = round(abs_x, 3), round(abs_y, 3)
                rp_x, rp_y = round(parent_x, 3), round(parent_y, 3)
                context["x"] = r_x
                context["y"] = r_y
                context["fx_pos_x"] = r_x
                context["fx_pos_y"] = r_y
                context["pos_x"] = r_x
                context["pos_y"] = r_y
                context["pos_overridden"] = True
                context["has_org"] = True
                if not context.get("org_overridden"):
                    context["org_x"] = rp_x
                    context["org_y"] = rp_y
                    context["fx_org_x"] = rp_x
                    context["fx_org_y"] = rp_y
            elif anchor_clean == "pos":
                r_x, r_y = round(abs_x, 3), round(abs_y, 3)
                context["x"] = r_x
                context["y"] = r_y
                context["fx_pos_x"] = r_x
                context["fx_pos_y"] = r_y
                context["pos_x"] = r_x
                context["pos_y"] = r_y
                context["pos_overridden"] = True
                context["has_org"] = False
            elif anchor_clean == "relative":
                rp_x, rp_y = round(parent_x, 3), round(parent_y, 3)
                context["pos_x"] = rp_x
                context["pos_y"] = rp_y
                context["pos_overridden"] = False
                context["has_org"] = True
                if not context.get("org_overridden"):
                    context["org_x"] = rp_x
                    context["org_y"] = rp_y
                    context["fx_org_x"] = rp_x
                    context["fx_org_y"] = rp_y
            else:
                rp_x, rp_y = round(parent_x, 3), round(parent_y, 3)
                context["pos_x"] = rp_x
                context["pos_y"] = rp_y
                context["pos_overridden"] = False
                context["has_org"] = False

        return all_pieces[target_idx]
    except Exception as e:
        import traceback

        print(f"[Pyxis Node Error] Exception in 'Union & Divide': {e}")
        traceback.print_exc()
        return f"[Err Union & Divide: {e}]"


def eval_array(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Shape/Array`` spatial replication across 6 constellation modes."""
    try:
        a_idx_cur = context.get(f"_gen_idx_{node_id}", context.get("a_i", 1)) if isinstance(context, dict) else 1
        if isinstance(context, dict) and f"_gen_idx_{node_id}" in context:
            context["a_i"] = a_idx_cur
            context["array_i"] = a_idx_cur
        memo_key = (
            f"_sa_eval_{node_id}_{a_idx_cur}_"
            f"{context.get('pos_x', 0) if isinstance(context, dict) else 0}_"
            f"{context.get('pos_y', 0) if isinstance(context, dict) else 0}"
        )
        cached_entry = context.get(memo_key) if isinstance(context, dict) else None

        if cached_entry is None:
            modo_raw = str(props.get("mode", "grid")).strip()
            out_mode_raw = str(props.get("out_mode", "loops")).strip()
            mode_norm = modo_raw.lower()

            if isinstance(context, dict):
                context["pos_overridden"] = False
            particle_raw = self.get_input_value(node, 0, context)
            upstream_overridden = bool(context.get("pos_overridden")) if isinstance(context, dict) else False
            upstream_px = float(context.get("pos_x", 0.0)) if isinstance(context, dict) else 0.0
            upstream_py = float(context.get("pos_y", 0.0)) if isinstance(context, dict) else 0.0
            if particle_raw == "":
                particle_raw = str(props.get("particle", "")).strip()

            formation_raw = str(props.get("formation", "")).strip()
            cols_raw = str(props.get("cols", "5")).strip()
            rows_raw = str(props.get("rows", "3")).strip()
            sp_x_raw = str(props.get("spacing_x", "0")).strip()
            sp_y_raw = str(props.get("spacing_y", "0")).strip()
            sp_raw = str(props.get("explosion", props.get("spacing", "0"))).strip()
            rings_raw = str(props.get("rings", "3")).strip()
            c_per_ring_raw = str(props.get("count_per_ring", "")).strip()
            rad_raw = str(props.get("radius", "50")).strip()
            dr_raw = str(props.get("radius_step", "30")).strip()
            rot_step_raw = str(props.get("rotate_step", "0")).strip()
            count_raw = str(props.get("count", "20")).strip()
            turns_raw = str(props.get("turns", "2.0")).strip()
            max_rad_raw = str(props.get("max_radius", "100")).strip()
            a_step_raw = str(props.get("angle_step", "0")).strip()
            w_area_raw = str(props.get("area_width", "150")).strip()
            h_area_raw = str(props.get("area_height", "100")).strip()
            seed_raw = str(props.get("seed", "1")).strip()
            sc_raw = str(props.get("scale", "1.0")).strip()
            anchor_raw = str(props.get("anchor", "pieces")).strip()
            order_raw = str(props.get("order", "79")).strip()
            w_target_raw = str(props.get("width", "0")).strip()
            h_target_raw = str(props.get("height", "0")).strip()

            t_raw = str(props.get("t", props.get("progress", props.get("factor_t", "1.0")))).strip()
            num_inputs = len(node.get("inputs", []))

            if "form" in mode_norm:
                in_f = self.get_input_value(node, 1, context)
                if in_f != "":
                    formation_raw = in_f
                in_sp = self.get_input_value(node, 2, context)
                if in_sp != "":
                    sp_raw = in_sp
                in_sc = self.get_input_value(node, 3, context)
                if in_sc != "":
                    sc_raw = in_sc
                if num_inputs >= 7:
                    in_t = self.get_input_value(node, 4, context)
                    if in_t != "":
                        t_raw = in_t
                    in_anc = self.get_input_value(node, 5, context)
                    if in_anc != "":
                        anchor_raw = in_anc
                    in_ord = self.get_input_value(node, 6, context)
                    if in_ord != "":
                        order_raw = in_ord
                else:
                    in_anc = self.get_input_value(node, 4, context)
                    if in_anc != "":
                        anchor_raw = in_anc
                    in_ord = self.get_input_value(node, 5, context)
                    if in_ord != "":
                        order_raw = in_ord
            elif "ring" in mode_norm:
                in_rng = self.get_input_value(node, 1, context)
                if in_rng != "":
                    rings_raw = in_rng
                in_cr = self.get_input_value(node, 2, context)
                if in_cr != "":
                    c_per_ring_raw = in_cr
                in_rad = self.get_input_value(node, 3, context)
                if in_rad != "":
                    rad_raw = in_rad
                in_dr = self.get_input_value(node, 4, context)
                if in_dr != "":
                    dr_raw = in_dr
                in_rot = self.get_input_value(node, 5, context)
                if in_rot != "":
                    rot_step_raw = in_rot
                in_sc = self.get_input_value(node, 6, context)
                if in_sc != "":
                    sc_raw = in_sc
                if num_inputs >= 10:
                    in_t = self.get_input_value(node, 7, context)
                    if in_t != "":
                        t_raw = in_t
                    in_anc = self.get_input_value(node, 8, context)
                    if in_anc != "":
                        anchor_raw = in_anc
                    in_ord = self.get_input_value(node, 9, context)
                    if in_ord != "":
                        order_raw = in_ord
                else:
                    in_anc = self.get_input_value(node, 7, context)
                    if in_anc != "":
                        anchor_raw = in_anc
                    in_ord = self.get_input_value(node, 8, context)
                    if in_ord != "":
                        order_raw = in_ord
            elif "spiral" in mode_norm:
                in_cnt = self.get_input_value(node, 1, context)
                if in_cnt != "":
                    count_raw = in_cnt
                in_tr = self.get_input_value(node, 2, context)
                if in_tr != "":
                    turns_raw = in_tr
                in_mr = self.get_input_value(node, 3, context)
                if in_mr != "":
                    max_rad_raw = in_mr
                in_as = self.get_input_value(node, 4, context)
                if in_as != "":
                    a_step_raw = in_as
                in_sc = self.get_input_value(node, 5, context)
                if in_sc != "":
                    sc_raw = in_sc
                if num_inputs >= 9:
                    in_t = self.get_input_value(node, 6, context)
                    if in_t != "":
                        t_raw = in_t
                    in_anc = self.get_input_value(node, 7, context)
                    if in_anc != "":
                        anchor_raw = in_anc
                    in_ord = self.get_input_value(node, 8, context)
                    if in_ord != "":
                        order_raw = in_ord
                else:
                    in_anc = self.get_input_value(node, 6, context)
                    if in_anc != "":
                        anchor_raw = in_anc
                    in_ord = self.get_input_value(node, 7, context)
                    if in_ord != "":
                        order_raw = in_ord
            elif "scatter" in mode_norm:
                in_cnt = self.get_input_value(node, 1, context)
                if in_cnt != "":
                    count_raw = in_cnt
                in_w = self.get_input_value(node, 2, context)
                if in_w != "":
                    w_area_raw = in_w
                in_h = self.get_input_value(node, 3, context)
                if in_h != "":
                    h_area_raw = in_h
                in_sd = self.get_input_value(node, 4, context)
                if in_sd != "":
                    seed_raw = in_sd
                in_sc = self.get_input_value(node, 5, context)
                if in_sc != "":
                    sc_raw = in_sc
                if num_inputs >= 9:
                    in_t = self.get_input_value(node, 6, context)
                    if in_t != "":
                        t_raw = in_t
                    in_anc = self.get_input_value(node, 7, context)
                    if in_anc != "":
                        anchor_raw = in_anc
                    in_ord = self.get_input_value(node, 8, context)
                    if in_ord != "":
                        order_raw = in_ord
                else:
                    in_anc = self.get_input_value(node, 6, context)
                    if in_anc != "":
                        anchor_raw = in_anc
                    in_ord = self.get_input_value(node, 7, context)
                    if in_ord != "":
                        order_raw = in_ord
            elif "hex" in mode_norm:
                in_c = self.get_input_value(node, 1, context)
                if in_c != "":
                    cols_raw = in_c
                in_r = self.get_input_value(node, 2, context)
                if in_r != "":
                    rows_raw = in_r
                in_sp = self.get_input_value(node, 3, context)
                if in_sp != "":
                    sp_raw = in_sp
                in_sc = self.get_input_value(node, 4, context)
                if in_sc != "":
                    sc_raw = in_sc
                if num_inputs >= 8:
                    in_t = self.get_input_value(node, 5, context)
                    if in_t != "":
                        t_raw = in_t
                    in_anc = self.get_input_value(node, 6, context)
                    if in_anc != "":
                        anchor_raw = in_anc
                    in_ord = self.get_input_value(node, 7, context)
                    if in_ord != "":
                        order_raw = in_ord
                else:
                    in_anc = self.get_input_value(node, 5, context)
                    if in_anc != "":
                        anchor_raw = in_anc
                    in_ord = self.get_input_value(node, 6, context)
                    if in_ord != "":
                        order_raw = in_ord
            else:
                in_c = self.get_input_value(node, 1, context)
                if in_c != "":
                    cols_raw = in_c
                in_r = self.get_input_value(node, 2, context)
                if in_r != "":
                    rows_raw = in_r
                in_sx = self.get_input_value(node, 3, context)
                if in_sx != "":
                    sp_x_raw = in_sx
                in_sy = self.get_input_value(node, 4, context)
                if in_sy != "":
                    sp_y_raw = in_sy
                in_sc = self.get_input_value(node, 5, context)
                if in_sc != "":
                    sc_raw = in_sc
                if num_inputs >= 9:
                    in_t = self.get_input_value(node, 6, context)
                    if in_t != "":
                        t_raw = in_t
                    in_anc = self.get_input_value(node, 7, context)
                    if in_anc != "":
                        anchor_raw = in_anc
                    in_ord = self.get_input_value(node, 8, context)
                    if in_ord != "":
                        order_raw = in_ord
                else:
                    in_anc = self.get_input_value(node, 6, context)
                    if in_anc != "":
                        anchor_raw = in_anc
                    in_ord = self.get_input_value(node, 7, context)
                    if in_ord != "":
                        order_raw = in_ord

            t_val = _eval_num_expr(t_raw, context, default=1.0)

            tags_raw = None
            for idx, inp in enumerate(node.get("inputs", [])):
                if str(inp.get("name", "")).strip().lower() in ("tags", "tag"):
                    tags_raw = self.get_input_value(node, idx, context)
                    break
            if tags_raw is None or str(tags_raw).strip() == "":
                tags_raw = str(_get_prop_value(props, "tags", _get_prop_value(props, "tag", ""))).strip()

            from domain.nodes.shape_nodes import shape_array_node

            if isinstance(context, dict):
                context["pos_overridden"] = upstream_overridden
                if upstream_overridden:
                    context["pos_x"] = upstream_px
                    context["pos_y"] = upstream_py
                if f"_gen_idx_{node_id}" in context:
                    context["a_i"] = a_idx_cur
                    context["array_i"] = a_idx_cur
            cached_res = shape_array_node(
                context=context,
                particle=particle_raw,
                formation=formation_raw,
                width=w_target_raw,
                height=h_target_raw,
                scale=sc_raw,
                t=t_val,
                anchor=anchor_raw,
                order=order_raw,
                mode=modo_raw,
                out_mode=out_mode_raw,
                cols=cols_raw,
                rows=rows_raw,
                spacing_x=sp_x_raw,
                spacing_y=sp_y_raw,
                spacing=sp_raw,
                explosion=sp_raw,
                rings=rings_raw,
                count_per_ring=c_per_ring_raw,
                radius=rad_raw,
                radius_step=dr_raw,
                rotate_step=rot_step_raw,
                count=count_raw,
                turns=turns_raw,
                max_radius=max_rad_raw,
                angle_step=a_step_raw,
                area_width=w_area_raw,
                area_height=h_area_raw,
                seed=seed_raw,
                tags=tags_raw,
            )
            if isinstance(context, dict):
                ctx_meta = {
                    "pos_overridden": context.get("pos_overridden", False),
                    "pos_x": context.get("pos_x"),
                    "pos_y": context.get("pos_y"),
                    "has_org": context.get("has_org", False),
                    "org_x": context.get("org_x"),
                    "org_y": context.get("org_y"),
                    "sa_loop_count": context.get("sa_loop_count", 1),
                    "a_n": context.get("a_n", 1),
                }
                context[memo_key] = (cached_res, ctx_meta)
        else:
            cached_res, ctx_meta = cached_entry
            if isinstance(context, dict) and isinstance(ctx_meta, dict):
                context["pos_overridden"] = ctx_meta.get("pos_overridden", False)
                if ctx_meta.get("pos_x") is not None:
                    context["pos_x"] = ctx_meta["pos_x"]
                    context["x"] = ctx_meta["pos_x"]
                    context["fx_pos_x"] = ctx_meta["pos_x"]
                if ctx_meta.get("pos_y") is not None:
                    context["pos_y"] = ctx_meta["pos_y"]
                    context["y"] = ctx_meta["pos_y"]
                    context["fx_pos_y"] = ctx_meta["pos_y"]
                context["has_org"] = ctx_meta.get("has_org", False)
                if ctx_meta.get("org_x") is not None:
                    context["org_x"] = ctx_meta["org_x"]
                if ctx_meta.get("org_y") is not None:
                    context["org_y"] = ctx_meta["org_y"]
                context["sa_loop_count"] = ctx_meta.get("sa_loop_count", 1)
                context["a_n"] = ctx_meta.get("a_n", 1)
                context["a_max"] = ctx_meta.get("a_n", 1)
                context["array_n"] = ctx_meta.get("a_n", 1)
                context["array_max"] = ctx_meta.get("a_n", 1)

        res_shp, res_pos, res_x, res_y, res_ang, res_ai, res_an, res_col, res_row = cached_res

        if output_slot_index == 1:
            return res_pos
        if output_slot_index == 2:
            return str(res_x)
        if output_slot_index == 3:
            return str(res_y)
        if output_slot_index == 4:
            frz_val = f"{res_ang:.2f}".rstrip("0").rstrip(".")
            if not frz_val or frz_val == "-0" or frz_val.endswith("."):
                frz_val = "0"
            return f"\\frz{frz_val}"
        if output_slot_index == 5:
            return str(res_ai)
        if output_slot_index == 6:
            return str(res_an)
        if output_slot_index == 7:
            return str(res_col)
        if output_slot_index == 8:
            return str(res_row)
        return res_shp
    except Exception as e:
        import traceback

        traceback.print_exc()
        return f"[Err Array: {e}]"


def eval_reveal(self, node_id, node, props, context, output_slot_index=0):
    """Evaluate ``Shape/Reveal`` stateless progressive reveal masks and active edges."""
    try:
        raw_shape = self.get_named_input_or_prop(node, "shape", default_slot_idx=0, default_val="", context=context)
        raw_progress = self.get_named_input_or_prop(node, "progress", default_val="1.0", context=context)
        raw_mode = self.get_named_input_or_prop(node, "mode", default_val="wipe", context=context)
        raw_angle = self.get_named_input_or_prop(node, "angle", default_val="0", context=context)
        raw_edge_style = self.get_named_input_or_prop(node, "edge_style", default_val="clean", context=context)
        raw_amplitude = self.get_named_input_or_prop(node, "amplitude", default_val="12", context=context)
        raw_frequency = self.get_named_input_or_prop(node, "frequency", default_val="0.08", context=context)
        raw_subdivs = self.get_named_input_or_prop(node, "subdivs", default_val="0", context=context)
        raw_seed = self.get_named_input_or_prop(node, "seed", default_val="1", context=context)
        raw_order = self.get_named_input_or_prop(node, "order", default_val="normal", context=context)
        raw_anchor = self.get_named_input_or_prop(node, "anchor", default_val="center", context=context)
        raw_out_mode = self.get_named_input_or_prop(node, "out_mode", default_val="clip", context=context)
        raw_action = self.get_named_input_or_prop(node, "action", default_val="draw", context=context)
        raw_path_mode = self.get_named_input_or_prop(node, "path_mode", default_val="onepath", context=context)
        raw_subpath_offset = self.get_named_input_or_prop(node, "subpath_offset", default_val="0", context=context)
        raw_guide_path = self.get_named_input_or_prop(node, "guide_path", default_val="", context=context)
        raw_iris_shape = self.get_named_input_or_prop(node, "iris_shape", default_val="", context=context)
        raw_slats = self.get_named_input_or_prop(node, "slats", default_val="6", context=context)
        raw_stagger = self.get_named_input_or_prop(node, "stagger", default_val="0.35", context=context)
        raw_drops = self.get_named_input_or_prop(node, "drops", default_val="8", context=context)
        raw_cols = self.get_named_input_or_prop(node, "cols", default_val="12", context=context)
        raw_rows = self.get_named_input_or_prop(node, "rows", default_val="8", context=context)
        raw_bias = self.get_named_input_or_prop(node, "bias", default_val="0.4", context=context)
        raw_dot_shape = self.get_named_input_or_prop(node, "dot_shape", default_val="circle", context=context)
        raw_cells = self.get_named_input_or_prop(node, "cells", default_val="24", context=context)
        raw_brush_width = self.get_named_input_or_prop(node, "brush_width", default_val="24", context=context)
        raw_island_mode = self.get_named_input_or_prop(node, "island_mode", default_val="step", context=context)

        outputs_meta = node.get("outputs") if isinstance(node, dict) else None
        need_mask = bool(
            output_slot_index == 1
            or (outputs_meta and len(outputs_meta) > 1 and outputs_meta[1].get("links"))
        )
        need_edge = bool(
            output_slot_index == 2
            or (outputs_meta and len(outputs_meta) > 2 and outputs_meta[2].get("links"))
        )

        # Per-node last-frame cache so multi-slot outputs (e.g. Output + Edge Path) evaluate once
        from domain.nodes.shape_nodes import resolve_unit_origin, shape_reveal_node

        pos_x, pos_y = resolve_unit_origin(context)
        eval_key = (
            node_id, str(raw_shape), str(raw_progress), str(raw_mode), str(raw_angle),
            str(raw_edge_style), str(raw_amplitude), str(raw_frequency), str(raw_subdivs),
            str(raw_seed), str(raw_order), str(raw_anchor), str(raw_out_mode), str(raw_action),
            str(raw_path_mode), str(raw_subpath_offset),
            str(raw_guide_path), str(raw_iris_shape), str(raw_slats), str(raw_stagger),
            str(raw_drops), str(raw_cols), str(raw_rows), str(raw_bias), str(raw_dot_shape),
            str(raw_cells), str(raw_brush_width), str(raw_island_mode),
            round(pos_x, 3), round(pos_y, 3), need_mask, need_edge,
        )
        last_cache = getattr(self, "_reveal_last_cache", None)
        if last_cache is not None and last_cache[0] == eval_key:
            res_out, res_mask, res_edge = last_cache[1]
        else:
            res_out, res_mask, res_edge = shape_reveal_node(
                context=context,
                shape=raw_shape,
                progress=raw_progress,
                mode=raw_mode,
                angle=raw_angle,
                edge_style=raw_edge_style,
                amplitude=raw_amplitude,
                frequency=raw_frequency,
                subdivs=raw_subdivs,
                seed=raw_seed,
                order=raw_order,
                anchor=raw_anchor,
                out_mode=raw_out_mode,
                action=raw_action,
                path_mode=raw_path_mode,
                subpath_offset=raw_subpath_offset,
                guide_path=raw_guide_path,
                iris_shape=raw_iris_shape,
                slats=raw_slats,
                stagger=raw_stagger,
                drops=raw_drops,
                cols=raw_cols,
                rows=raw_rows,
                bias=raw_bias,
                dot_shape=raw_dot_shape,
                cells=raw_cells,
                brush_width=raw_brush_width,
                island_mode=raw_island_mode,
                need_mask=need_mask,
                need_edge=need_edge,
            )
            self._reveal_last_cache = (eval_key, (res_out, res_mask, res_edge))

        if output_slot_index == 1:
            return res_mask
        if output_slot_index == 2:
            return res_edge
        return res_out
    except Exception as e:
        return f"[Err Reveal: {e}]"


def register_handlers(registry: NodeHandlerRegistry) -> None:
    """Register all 14 canonical ``Shape/*`` evaluation handlers."""
    registry.register("Shape/Library", eval_shape_library)
    registry.register("Shape/IMG to Shape", eval_img_to_shape)
    registry.register("Shape/Array", eval_array)
    registry.register("Shape/Slicer", eval_slicer)
    registry.register("Shape/Stroke", eval_stroke)
    registry.register("Shape/Walker", eval_walker)
    registry.register("Shape/Manipulator", eval_manipulator)
    registry.register("Shape/Transform", eval_transform)
    registry.register("Shape/Filter", eval_filter)
    registry.register("Shape/Clipper", eval_clipper)
    registry.register("Shape/Union & Divide", eval_union_divide)
    registry.register("Shape/Multi", eval_multi)
    registry.register("Shape/Concentric Borders", eval_concentric_borders)
    registry.register("Shape/Reveal", eval_reveal)
