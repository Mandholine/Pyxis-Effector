# -*- coding: utf-8 -*-
"""Data node evaluation handlers for Functions/* nodes."""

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

def eval_conditioner(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    cond_raw =self .get_input_value (node ,0 ,context )
    if cond_raw =="":cond_raw =_get_prop_value (props ,"condition",_get_prop_value (props ,"condicion","True"))
    si_verdadero =self .get_input_value (node ,1 ,context )
    if si_verdadero =="":si_verdadero =_get_prop_value (props ,"if_true",_get_prop_value (props ,"si_verdadero",_get_prop_value (props ,"true_val","")))
    si_falso =self .get_input_value (node ,2 ,context )
    if si_falso =="":si_falso =_get_prop_value (props ,"if_false",_get_prop_value (props ,"si_falso",_get_prop_value (props ,"false_val","")))

    from nodes .tag_nodes import node_conditioner 
    return str (node_conditioner (
    context ,
    condicion =cond_raw ,
    condition =cond_raw ,
    si_verdadero =si_verdadero ,
    if_true =si_verdadero ,
    si_falso =si_falso ,
    if_false =si_falso 
    ))


def eval_polar_to_cartesian(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        import math 
        x0_raw =self .get_input_value (node ,0 ,context )
        if x0_raw =="":x0_raw =_get_prop_value (props ,"x","0")
        y0_raw =self .get_input_value (node ,1 ,context )
        if y0_raw =="":y0_raw =_get_prop_value (props ,"y","0")
        ang_raw =self .get_input_value (node ,2 ,context )
        if ang_raw =="":ang_raw =_get_prop_value (props ,"angle","0")
        r_raw =self .get_input_value (node ,3 ,context )
        if r_raw =="":r_raw =_get_prop_value (props ,"radius","0")

        x0 =_eval_num_expr (x0_raw ,context ,0.0 )
        y0 =_eval_num_expr (y0_raw ,context ,0.0 )
        ang =_eval_num_expr (ang_raw ,context ,0.0 )
        r =_eval_num_expr (r_raw ,context ,0.0 )

        rad =math .radians (ang )
        dx =r *math .cos (rad )
        dy =r *math .sin (rad )
        res_x =x0 +dx 
        res_y =y0 +dy 

        fmt_x =int (res_x )if float (res_x ).is_integer ()else round (res_x ,2 )
        fmt_y =int (res_y )if float (res_y ).is_integer ()else round (res_y ,2 )
        fmt_dx =int (dx )if float (dx ).is_integer ()else round (dx ,2 )
        fmt_dy =int (dy )if float (dy ).is_integer ()else round (dy ,2 )

        if output_slot_index ==1 :return str (fmt_x )
        elif output_slot_index ==2 :return str (fmt_y )
        elif output_slot_index ==3 :return str (fmt_dx )
        elif output_slot_index ==4 :return str (fmt_dy )
        else :return f"\\pos({fmt_x },{fmt_y })"
    except Exception as e :
        return f"[Err Polars: {e }]"
    return ""


def eval_bezier_curve(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try:
        import math

        def _get_val(name, default):
            inputs = node.get('inputs', [])
            for idx, inp in enumerate(inputs):
                inp_name = str(inp.get('name', '')).strip().lower()
                inp_prop = str(inp.get('property', '')).strip().lower()
                target_name = name.strip().lower()
                if inp_name == target_name or inp_prop == target_name:
                    v = self.get_input_value(node, idx, context)
                    if v != "":
                        return v
            if name.lower() == "shape":
                for idx, inp in enumerate(inputs):
                    inp_name = str(inp.get('name', '')).strip().lower()
                    if inp_name in ("shape", "path", "forma", "drawing", "forma base", "trazado"):
                        v = self.get_input_value(node, idx, context)
                        if v != "":
                            return v
            v = _get_prop_value(props, name.lower(), _get_prop_value(props, name, default))
            return v if v != "" else default

        def _parse_pt(pt_val, default=(0.0, 0.0)):
            if isinstance(pt_val, (list, tuple)) and len(pt_val) >= 2:
                return float(_eval_num_expr(pt_val[0], context, default[0])), float(_eval_num_expr(pt_val[1], context, default[1]))
            s = str(pt_val).strip()
            depth = 0
            split_idx = -1
            for i, ch in enumerate(s):
                if ch in '([{':
                    depth += 1
                elif ch in ')]}':
                    depth -= 1
                elif ch == ',' and depth == 0:
                    split_idx = i
                    break
            if split_idx != -1:
                part0 = s[:split_idx].strip()
                part1 = s[split_idx + 1:].strip()
                return float(_eval_num_expr(part0, context, default[0])), float(_eval_num_expr(part1, context, default[1]))
            elif ' ' in s and depth == 0:
                parts = s.split(None, 1)
                return float(_eval_num_expr(parts[0], context, default[0])), float(_eval_num_expr(parts[1], context, default[1]))
            try:
                v = float(_eval_num_expr(s, context, default[0]))
                return v, v
            except Exception:
                return default

        def _parse_pts_list(raw_val, default=None):
            if default is None:
                default = [(0.0, 0.0), (50.0, 100.0), (150.0, 100.0), (200.0, 0.0)]
            if isinstance(raw_val, (list, tuple)):
                pts = [_parse_pt(item, (0.0, 0.0)) for item in raw_val]
                return pts if len(pts) > 0 else default
            s = str(raw_val).strip()
            if not s:
                return default
            import re
            tokens = re.findall(r'[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?', s)
            if len(tokens) >= 2:
                pts = []
                for i in range(0, len(tokens) - 1, 2):
                    pts.append((float(tokens[i]), float(tokens[i + 1])))
                return pts if len(pts) > 0 else default
            return default

        def _eval_de_casteljau(pts, t_param):
            if not pts:
                return 0.0, 0.0
            curr = [(float(p[0]), float(p[1])) for p in pts]
            t = float(t_param)
            u = 1.0 - t
            while len(curr) > 1:
                curr = [
                    (curr[i][0] * u + curr[i + 1][0] * t,
                     curr[i][1] * u + curr[i + 1][1] * t)
                    for i in range(len(curr) - 1)
                ]
            return curr[0]

        def _eval_bezier_derivative(pts, t_param):
            if not pts or len(pts) < 2:
                return 1.0, 0.0
            n = len(pts) - 1
            der_pts = [
                (n * (pts[i + 1][0] - pts[i][0]),
                 n * (pts[i + 1][1] - pts[i][1]))
                for i in range(n)
            ]
            return _eval_de_casteljau(der_pts, t_param)

        def _subdivide_bezier(pts, t_param):
            if not pts:
                return [], [], (0.0, 0.0)
            curr = [(float(p[0]), float(p[1])) for p in pts]
            t = float(t_param)
            u = 1.0 - t
            left = [curr[0]]
            right = [curr[-1]]
            while len(curr) > 1:
                curr = [
                    (curr[i][0] * u + curr[i + 1][0] * t,
                     curr[i][1] * u + curr[i + 1][1] * t)
                    for i in range(len(curr) - 1)
                ]
                left.append(curr[0])
                right.append(curr[-1])
            right.reverse()
            return left, right, curr[0]

        def _eval_bezier_arc_length(pts, t_param=1.0, n_intervals=16):
            t = max(0.0, min(1.0, float(t_param)))
            if t <= 1e-12:
                return 0.0
            m = max(4, n_intervals * 2)
            h = t / float(m)
            def _speed(s):
                dx, dy = _eval_bezier_derivative(pts, s)
                return math.hypot(dx, dy)
            total = _speed(0.0) + _speed(t)
            for i in range(1, m):
                coeff = 4.0 if i % 2 == 1 else 2.0
                total += coeff * _speed(i * h)
            return (h / 3.0) * total

        def _bezier_length_to_t(pts, target_len, total_len=None, tol=1e-5, max_iter=24):
            if total_len is None:
                total_len = _eval_bezier_arc_length(pts, 1.0)
            if total_len <= 1e-9 or target_len <= 0.0:
                return 0.0
            if target_len >= total_len:
                return 1.0
            low, high = 0.0, 1.0
            cur_t = target_len / total_len
            for _ in range(max_iter):
                cur_len = _eval_bezier_arc_length(pts, cur_t)
                err = cur_len - target_len
                if abs(err) < tol:
                    break
                if err < 0:
                    low = cur_t
                else:
                    high = cur_t
                cur_t = 0.5 * (low + high)
            return max(0.0, min(1.0, cur_t))

        def _bezier_pts_to_assdraw(pts):
            if not pts:
                return ""
            if len(pts) == 2:
                return f"m {round(pts[0][0], 2)} {round(pts[0][1], 2)} l {round(pts[1][0], 2)} {round(pts[1][1], 2)}"
            elif len(pts) == 3:
                x0, y0 = pts[0]
                x1, y1 = pts[1]
                x2, y2 = pts[2]
                cp1_x = x0 + (2.0 / 3.0) * (x1 - x0)
                cp1_y = y0 + (2.0 / 3.0) * (y1 - y0)
                cp2_x = x2 + (2.0 / 3.0) * (x1 - x2)
                cp2_y = y2 + (2.0 / 3.0) * (y1 - y2)
                return f"m {round(x0, 2)} {round(y0, 2)} b {round(cp1_x, 2)} {round(cp1_y, 2)} {round(cp2_x, 2)} {round(cp2_y, 2)} {round(x2, 2)} {round(y2, 2)}"
            elif len(pts) == 4:
                return f"m {round(pts[0][0], 2)} {round(pts[0][1], 2)} b {round(pts[1][0], 2)} {round(pts[1][1], 2)} {round(pts[2][0], 2)} {round(pts[2][1], 2)} {round(pts[3][0], 2)} {round(pts[3][1], 2)}"
            else:
                out = [f"m {round(pts[0][0], 2)} {round(pts[0][1], 2)}"]
                steps = max(16, (len(pts) - 1) * 8)
                for s_idx in range(1, steps + 1):
                    st = s_idx / float(steps)
                    sx, sy = _eval_de_casteljau(pts, st)
                    out.append(f"l {round(sx, 2)} {round(sy, 2)}")
                return " ".join(out)

        def _generate_bezier_trajectory(loops=8, dmin=50.0, dmax=120.0, seed=None, origin=(0.0, 0.0), traj_mode="Free Wander"):
            import random
            rng = random.Random(seed) if seed is not None else random
            ox, oy = float(origin[0]), float(origin[1])
            dmin = abs(float(dmin))
            dmax = abs(float(dmax))
            if dmin > dmax:
                dmin, dmax = dmax, dmin
            loops = max(1, int(loops))
            mode_str = str(traj_mode).strip().lower()

            if "closed" in mode_str or "orbit" in mode_str:
                # Closed periodic loop around origin
                n_pts = max(3, loops)
                angles = [2.0 * math.pi * k / n_pts + rng.uniform(-0.3 / n_pts, 0.3 / n_pts) for k in range(n_pts)]
                radii = [rng.uniform(dmin, dmax) for _ in range(n_pts)]
                pts = [(ox + r * math.cos(a), oy + r * math.sin(a)) for a, r in zip(angles, radii)]

                out_parts = [f"m {round(pts[0][0], 2)} {round(pts[0][1], 2)} b"]
                for k in range(n_pts):
                    p_prev = pts[(k - 1) % n_pts]
                    p_curr = pts[k]
                    p_next = pts[(k + 1) % n_pts]
                    p_next2 = pts[(k + 2) % n_pts]

                    t1x = (p_next[0] - p_prev[0]) / 6.0
                    t1y = (p_next[1] - p_prev[1]) / 6.0
                    t2x = (p_next2[0] - p_curr[0]) / 6.0
                    t2y = (p_next2[1] - p_curr[1]) / 6.0

                    cp1 = (round(p_curr[0] + t1x, 2), round(p_curr[1] + t1y, 2))
                    cp2 = (round(p_next[0] - t2x, 2), round(p_next[1] - t2y, 2))
                    end_pt = (round(p_next[0], 2), round(p_next[1], 2))
                    out_parts.append(f"{cp1[0]} {cp1[1]} {cp2[0]} {cp2[1]} {end_pt[0]} {end_pt[1]}")
                return " ".join(out_parts)

            elif "bound" in mode_str or "acotad" in mode_str:
                # Bounded wander around origin
                curr_x, curr_y = ox, oy
                out_parts = [f"m {round(ox, 2)} {round(oy, 2)} b"]
                target_pts = [(ox, oy)]
                for k in range(loops):
                    ang = rng.uniform(0, 2.0 * math.pi)
                    r = rng.uniform(dmin, dmax)
                    target_pts.append((ox + r * math.cos(ang), oy + r * math.sin(ang)))

                for k in range(len(target_pts) - 1):
                    p_prev = target_pts[max(0, k - 1)]
                    p_curr = target_pts[k]
                    p_next = target_pts[k + 1]
                    p_next2 = target_pts[min(len(target_pts) - 1, k + 2)]

                    t1x = (p_next[0] - p_prev[0]) / 4.0
                    t1y = (p_next[1] - p_prev[1]) / 4.0
                    t2x = (p_next2[0] - p_curr[0]) / 4.0
                    t2y = (p_next2[1] - p_curr[1]) / 4.0

                    cp1 = (round(p_curr[0] + t1x, 2), round(p_curr[1] + t1y, 2))
                    cp2 = (round(p_next[0] - t2x, 2), round(p_next[1] - t2y, 2))
                    end_pt = (round(p_next[0], 2), round(p_next[1], 2))
                    out_parts.append(f"{cp1[0]} {cp1[1]} {cp2[0]} {cp2[1]} {end_pt[0]} {end_pt[1]}")
                return " ".join(out_parts)

            else:
                # Free Wander (Cumulative random walk)
                curr_x, curr_y = ox, oy
                out_parts = [f"m {round(ox, 2)} {round(oy, 2)} b"]
                for _ in range(loops):
                    dx1 = rng.uniform(dmin, dmax) * (1 if rng.random() > 0.5 else -1)
                    dy1 = rng.uniform(dmin, dmax) * (1 if rng.random() > 0.5 else -1)
                    dx2 = rng.uniform(dmin, dmax) * (1 if rng.random() > 0.5 else -1)
                    dy2 = rng.uniform(dmin, dmax) * (1 if rng.random() > 0.5 else -1)
                    dx3 = rng.uniform(dmin, dmax) * (1 if rng.random() > 0.5 else -1)
                    dy3 = rng.uniform(dmin, dmax) * (1 if rng.random() > 0.5 else -1)
                    cp1 = (round(curr_x + dx1, 2), round(curr_y + dy1, 2))
                    cp2 = (round(curr_x + dx1 + dx2, 2), round(curr_y + dy1 + dy2, 2))
                    curr_x += dx1 + dx2 + dx3
                    curr_y += dy1 + dy2 + dy3
                    end_pt = (round(curr_x, 2), round(curr_y, 2))
                    out_parts.append(f"{cp1[0]} {cp1[1]} {cp2[0]} {cp2[1]} {end_pt[0]} {end_pt[1]}")
                return " ".join(out_parts)

        def _sample_polyline_arc_length(pts, progress_t):
            if pts is None or len(pts) == 0:
                return 0.0, 0.0, 1.0, 0.0
            if len(pts) == 1:
                return float(pts[0][0]), float(pts[0][1]), 1.0, 0.0
            seg_lens = []
            total_len = 0.0
            for k in range(len(pts) - 1):
                d = math.hypot(pts[k + 1][0] - pts[k][0], pts[k + 1][1] - pts[k][1])
                seg_lens.append(d)
                total_len += d
            if total_len <= 1e-9:
                return float(pts[0][0]), float(pts[0][1]), 1.0, 0.0
            target_d = max(0.0, min(1.0, progress_t)) * total_len
            accum = 0.0
            chosen_idx = len(pts) - 2
            frac = 0.0
            for k, slen in enumerate(seg_lens):
                if accum + slen >= target_d:
                    chosen_idx = k
                    frac = (target_d - accum) / max(1e-9, slen)
                    break
                accum += slen
            p_a = pts[chosen_idx]
            p_b = pts[chosen_idx + 1]
            cur_x = p_a[0] + (p_b[0] - p_a[0]) * frac
            cur_y = p_a[1] + (p_b[1] - p_a[1]) * frac
            der_x = p_b[0] - p_a[0]
            der_y = p_b[1] - p_a[1]
            return cur_x, cur_y, der_x, der_y

        mode = _get_prop_value(props, "mode", _get_prop_value(props, "modo", "Cubic 2D"))
        m_lower = str(mode).strip().lower()
        bx, by, dx, dy = 0.0, 0.0, 1.0, 0.0
        spline_str = ""
        spline_l_str = ""
        spline_r_str = ""

        origin_raw = _get_val("Origin", _get_val("origin", ""))
        ox, oy = _parse_pt(origin_raw, (0.0, 0.0))

        t_raw = _get_val("t", "0.5")
        ft = float(_eval_num_expr(t_raw, context, 0.5))
        ft = max(0.0, min(1.0, ft))

        subdivs_raw = _get_val("Subdivs", "100")
        subdivs = max(0, min(2000, int(float(_eval_num_expr(subdivs_raw, context, 100)))))

        if "quadratic" in m_lower or "cuadratica" in m_lower or "2d quadratic" in m_lower or "quad" in m_lower or "cuad" in m_lower:
            x0, y0 = _parse_pt(_get_val("P0", "0,0"), (0.0, 0.0))
            x1, y1 = _parse_pt(_get_val("P1", "50,100"), (50.0, 100.0))
            x2, y2 = _parse_pt(_get_val("P2", "100,0"), (100.0, 0.0))
            pts = [(x0 + ox, y0 + oy), (x1 + ox, y1 + oy), (x2 + ox, y2 + oy)]
            spline_str = _bezier_pts_to_assdraw(pts)
            bx, by = _eval_de_casteljau(pts, ft)
            dx, dy = _eval_bezier_derivative(pts, ft)

        elif "n-degree" in m_lower or "n-grado" in m_lower or "polinomial" in m_lower or "multi" in m_lower or "grado n" in m_lower:
            raw_pts = _get_val("Points", _get_val("puntos", ""))
            if not raw_pts:
                p0 = _parse_pt(_get_val("P0", "0,0"), (0.0, 0.0))
                p1 = _parse_pt(_get_val("P1", "50,100"), (50.0, 100.0))
                p2 = _parse_pt(_get_val("P2", "150,100"), (150.0, 100.0))
                p3 = _parse_pt(_get_val("P3", "200,0"), (200.0, 0.0))
                pts = [p0, p1, p2, p3]
            else:
                pts = _parse_pts_list(raw_pts)
            if ox != 0.0 or oy != 0.0:
                pts = [(p[0] + ox, p[1] + oy) for p in pts]
            spline_str = _bezier_pts_to_assdraw(pts)
            bx, by = _eval_de_casteljau(pts, ft)
            dx, dy = _eval_bezier_derivative(pts, ft)

        elif "subdivide" in m_lower or "subdivision" in m_lower or "split" in m_lower or "cut" in m_lower:
            p0 = _parse_pt(_get_val("P0", "0,0"), (0.0, 0.0))
            p1 = _parse_pt(_get_val("P1", "50,100"), (50.0, 100.0))
            p2 = _parse_pt(_get_val("P2", "150,100"), (150.0, 100.0))
            p3 = _parse_pt(_get_val("P3", "200,0"), (200.0, 0.0))
            pts = [(p0[0] + ox, p0[1] + oy), (p1[0] + ox, p1[1] + oy), (p2[0] + ox, p2[1] + oy), (p3[0] + ox, p3[1] + oy)]
            left_pts, right_pts, split_pt = _subdivide_bezier(pts, ft)
            spline_str = _bezier_pts_to_assdraw(pts)
            spline_l_str = _bezier_pts_to_assdraw(left_pts)
            spline_r_str = _bezier_pts_to_assdraw(right_pts)
            bx, by = split_pt
            dx, dy = _eval_bezier_derivative(pts, ft)

        elif "trajectory" in m_lower or "trayectoria" in m_lower:
            traj_mode_raw = _get_val("Trajectory Mode", _get_prop_value(props, "traj_mode", _get_prop_value(props, "trajectory_mode", "Free Wander")))
            dist_range_raw = _get_val("Dist Range", _get_val("dist_range", _get_val("Distance", _get_val("P0", "50,120"))))
            seed_raw = _get_val("Seed", _get_val("seed", _get_val("P1", "1")))
            loops_raw = _get_val("Loops", _get_val("loops", _get_val("Subdivs", "8")))
            shape_raw = _get_val("Shape", "").strip()
            raw_pts = _get_val("Points", _get_val("puntos", "")).strip()

            if shape_raw != "":
                if shape_raw.lower().startswith("shape."):
                    from nodes.shape_nodes import resolve_shape_value
                    shape_raw = resolve_shape_value(shape_raw, context)
                shape_str = str(shape_raw).strip()
                eff_subdivs = max(5, subdivs if subdivs >= 2 else 100)
                from clipper_engine import ClipperEngine
                contours = ClipperEngine.parse_assdraw(shape_str, bezier_steps=eff_subdivs) if shape_str else []
                if contours and len(contours) > 0 and len(contours[0]) > 1:
                    pts = [(p[0] + ox, p[1] + oy) for c in contours for p in c]
                    bx, by, dx, dy = _sample_polyline_arc_length(pts, ft)
                    spline_str = shape_str
                else:
                    dmin_val, dmax_val = _parse_pt(dist_range_raw, (50.0, 120.0))
                    seed_val = int(float(_eval_num_expr(seed_raw, context, 1)))
                    loops_val = max(1, min(64, int(float(_eval_num_expr(loops_raw, context, 8)))))
                    spline_str = _generate_bezier_trajectory(loops=loops_val, dmin=abs(dmin_val), dmax=abs(dmax_val), seed=seed_val, origin=(ox, oy), traj_mode=traj_mode_raw)
                    from clipper_engine import ClipperEngine
                    contours = ClipperEngine.parse_assdraw(spline_str, bezier_steps=max(5, subdivs if subdivs >= 2 else 50))
                    pts = [p for c in contours for p in c] if contours else [(ox, oy)]
                    bx, by, dx, dy = _sample_polyline_arc_length(pts, ft)
            elif raw_pts != "":
                pts = _parse_pts_list(raw_pts)
                if ox != 0.0 or oy != 0.0:
                    pts = [(p[0] + ox, p[1] + oy) for p in pts]
                if len(pts) >= 4 and len(pts) % 3 == 1:
                    spline_str = _bezier_pts_to_assdraw(pts)
                else:
                    spline_str = "m " + " ".join(f"{round(p[0],2)} {round(p[1],2)}" for p in pts)
                from clipper_engine import ClipperEngine
                contours = ClipperEngine.parse_assdraw(spline_str, bezier_steps=max(5, subdivs if subdivs >= 2 else 50))
                pts_sampled = [p for c in contours for p in c] if contours else pts
                bx, by, dx, dy = _sample_polyline_arc_length(pts_sampled, ft)
            else:
                dmin_val, dmax_val = _parse_pt(dist_range_raw, (50.0, 120.0))
                seed_val = int(float(_eval_num_expr(seed_raw, context, 1)))
                loops_val = max(1, min(64, int(float(_eval_num_expr(loops_raw, context, 8)))))
                spline_str = _generate_bezier_trajectory(loops=loops_val, dmin=abs(dmin_val), dmax=abs(dmax_val), seed=seed_val, origin=(ox, oy), traj_mode=traj_mode_raw)
                from clipper_engine import ClipperEngine
                contours = ClipperEngine.parse_assdraw(spline_str, bezier_steps=max(5, subdivs if subdivs >= 2 else 50))
                pts = [p for c in contours for p in c] if contours else [(ox, oy)]
                bx, by, dx, dy = _sample_polyline_arc_length(pts, ft)

        elif any(k in m_lower for k in ("shape", "path", "contour", "trazado", "assdraw", "tangent", "normal", "constant", "speed", "velocidad")) or _get_val("Shape", "").strip() != "":
            shape_raw = _get_val("Shape", "")
            if str(shape_raw).strip().lower().startswith("shape."):
                from nodes.shape_nodes import resolve_shape_value
                shape_raw = resolve_shape_value(shape_raw, context)
            shape_str = str(shape_raw).strip()
            eff_subdivs = max(5, subdivs if subdivs >= 2 else 100)
            from clipper_engine import ClipperEngine
            contours = ClipperEngine.parse_assdraw(shape_str, bezier_steps=eff_subdivs) if shape_str else []
            if contours and len(contours) > 0 and len(contours[0]) > 1:
                pts = [(p[0] + ox, p[1] + oy) for c in contours for p in c]
                bx, by, dx, dy = _sample_polyline_arc_length(pts, ft)
                spline_str = shape_str
            else:
                p0 = _parse_pt(_get_val("P0", "0,0"), (0.0, 0.0))
                p1 = _parse_pt(_get_val("P1", "50,100"), (50.0, 100.0))
                p2 = _parse_pt(_get_val("P2", "150,100"), (150.0, 100.0))
                p3 = _parse_pt(_get_val("P3", "200,0"), (200.0, 0.0))
                pts = [(p0[0] + ox, p0[1] + oy), (p1[0] + ox, p1[1] + oy), (p2[0] + ox, p2[1] + oy), (p3[0] + ox, p3[1] + oy)]
                spline_str = _bezier_pts_to_assdraw(pts)
                if "constant" in m_lower or "speed" in m_lower or "velocidad" in m_lower:
                    t_mapped = _bezier_length_to_t(pts, ft * _eval_bezier_arc_length(pts, 1.0))
                    bx, by = _eval_de_casteljau(pts, t_mapped)
                    dx, dy = _eval_bezier_derivative(pts, t_mapped)
                else:
                    bx, by = _eval_de_casteljau(pts, ft)
                    dx, dy = _eval_bezier_derivative(pts, ft)

        else:
            # Cubic 2D (Default)
            p0 = _parse_pt(_get_val("P0", "0,0"), (0.0, 0.0))
            p1 = _parse_pt(_get_val("P1", "50,100"), (50.0, 100.0))
            p2 = _parse_pt(_get_val("P2", "150,100"), (150.0, 100.0))
            p3 = _parse_pt(_get_val("P3", "200,0"), (200.0, 0.0))
            pts = [(p0[0] + ox, p0[1] + oy), (p1[0] + ox, p1[1] + oy), (p2[0] + ox, p2[1] + oy), (p3[0] + ox, p3[1] + oy)]
            spline_str = _bezier_pts_to_assdraw(pts)
            bx, by = _eval_de_casteljau(pts, ft)
            dx, dy = _eval_bezier_derivative(pts, ft)

        speed = math.sqrt(dx * dx + dy * dy)
        tan_rad = math.atan2(dy, dx)
        tan_deg = (math.degrees(tan_rad) + 360.0) % 360.0
        norm_deg = (tan_deg + 90.0) % 360.0

        fbx = round(float(bx), 2)
        fby = round(float(by), 2)
        fmt_x = int(fbx) if fbx.is_integer() else fbx
        fmt_y = int(fby) if fby.is_integer() else fby

        if not spline_l_str:
            spline_l_str = spline_str
        if not spline_r_str:
            spline_r_str = spline_str

        if output_slot_index == 0: return f"\\pos({fmt_x},{fmt_y})"
        elif output_slot_index == 1: return str(fmt_x)
        elif output_slot_index == 2: return str(fmt_y)
        elif output_slot_index == 3: return str(round(tan_deg, 2))
        elif output_slot_index == 4: return str(round(norm_deg, 2))
        elif output_slot_index == 5: return spline_str
        elif output_slot_index == 6: return spline_l_str
        elif output_slot_index == 7: return spline_r_str
        else:
            return f"\\pos({fmt_x},{fmt_y})"
    except Exception as e:
        return f"[Err Bezier Curve: {e}]"
    return ""


def eval_text_to_shape(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        txt =self .get_input_value (node ,0 ,context )
        if txt =="":txt =_get_prop_value (props ,"text","")

        font_name =self .get_input_value (node ,1 ,context )
        if font_name =="":
            font_name =_get_prop_value (props ,"font_name","")

        font_size_raw =self .get_input_value (node ,2 ,context )
        if font_size_raw =="":
            font_size_raw =_get_prop_value (props ,"font_size","")
        font_size =int (_eval_num_expr (font_size_raw ,context ,100.0 ))if font_size_raw !=""else None 

        scale_raw =self .get_input_value (node ,3 ,context )
        if scale_raw =="":scale_raw =_get_prop_value (props ,"scale","")
        if scale_raw =="":scale_raw ="1.0"
        scale =float (_eval_num_expr (scale_raw ,context ,1.0 ))

        bold_raw =_get_prop_value (props ,"bold","")
        bold =str (bold_raw ).lower ()in ["true","1","yes"]if bold_raw !=""else None 
        italic_raw =_get_prop_value (props ,"italic","")
        italic =str (italic_raw ).lower ()in ["true","1","yes"]if italic_raw !=""else None 

        from font_vector_engine import FontVectorEngine 
        from clipper_engine import ClipperEngine 
        shape_str =FontVectorEngine .from_context (
        text =str (txt )if txt else None ,
        context =context ,
        font_name =str (font_name )if font_name else None ,
        font_size =font_size ,
        bold =bold ,
        italic =italic ,
        scale =scale 
        )
        contours =ClipperEngine .parse_assdraw (shape_str )
        _ ,_ ,_ ,_ ,_ ,_ ,w ,h =ClipperEngine .get_bbox (contours )

        if output_slot_index ==1 :return str (round (w ,2 ))
        elif output_slot_index ==2 :return str (round (h ,2 ))
        return shape_str 
    except Exception as e :
        return f"[Err Text to Shape: {e }]"
    return ""


def eval_text_on_path(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        shp_raw =self .get_input_value (node ,0 ,context )
        if shp_raw =="":shp_raw =str (_get_prop_value (props ,"shape","")).strip ()

        offset_raw =self .get_input_value (node ,1 ,context )
        if offset_raw =="":offset_raw =str (_get_prop_value (props ,"offset",_get_prop_value (props ,"desfase","0"))).strip ()

        extra_ang_raw =self .get_input_value (node ,2 ,context )
        if extra_ang_raw =="":extra_ang_raw =str (_get_prop_value (props ,"extra_angle",_get_prop_value (props ,"angulo_extra","0"))).strip ()

        sub_raw =self .get_input_value (node ,3 ,context )
        if sub_raw =="":sub_raw =str (_get_prop_value (props ,"subdivs",_get_prop_value (props ,"subdivisiones","30"))).strip ()

        mode_raw =str (_get_prop_value (props ,"mode","Center")).strip ()

        from nodes .text_nodes import text_on_path_node 
        tag_out ,pos_str ,frz_str ,x_val ,y_val ,total_len =text_on_path_node (
        context ,
        shape =shp_raw ,
        mode =mode_raw ,
        offset =offset_raw ,
        extra_angle =extra_ang_raw ,
        subdivs =sub_raw 
        )

        if output_slot_index ==1 :
            return pos_str 
        elif output_slot_index ==2 :
            return frz_str 
        elif output_slot_index ==3 :
            return str (x_val )
        elif output_slot_index ==4 :
            return str (y_val )
        elif output_slot_index ==5 :
            return str (total_len )
        return tag_out 
    except Exception as e :
        return f"[Err Text on Path: {e }]"
    return ""


def eval_clip_gradient(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        c_idx_cur = context.get(f'_gen_idx_{node_id}') if isinstance(context, dict) else None
        if c_idx_cur is not None:
            context['c_i'] = c_idx_cur
            context['clip_i'] = c_idx_cur

        cols_raw = self.get_input_value(node, 0, context)
        if cols_raw == "": cols_raw = str(_get_prop_value(props, "cols", "5")).strip()

        rows_raw = self.get_input_value(node, 1, context)
        if rows_raw == "": rows_raw = str(_get_prop_value(props, "rows", "1")).strip()

        angle_raw = self.get_input_value(node, 2, context)
        if angle_raw == "": angle_raw = str(_get_prop_value(props, "angle", "0")).strip()

        ov_raw = self.get_input_value(node, 3, context)
        if ov_raw == "": ov_raw = str(_get_prop_value(props, "overlap", "0.5")).strip()

        order_raw = self.get_input_value(node, 4, context)
        if order_raw == "": order_raw = str(_get_prop_value(props, "order", "79")).strip()

        pad_raw = str(_get_prop_value(props, "padding", "0")).strip()
        pad_top_raw = str(_get_prop_value(props, "pad_top", "0")).strip()
        pad_bottom_raw = str(_get_prop_value(props, "pad_bottom", "0")).strip()
        pad_left_raw = str(_get_prop_value(props, "pad_left", "0")).strip()
        pad_right_raw = str(_get_prop_value(props, "pad_right", "0")).strip()

        out_mode_raw = str(_get_prop_value(props, "out_mode", "clip")).strip()

        if isinstance(context, dict) and c_idx_cur is not None:
            context['c_i'] = c_idx_cur
            context['clip_i'] = c_idx_cur

        from nodes .shape_nodes import clip_gradient_node 
        clip_tag, progress_val, idx_clip, total_clips, col_val, row_val = clip_gradient_node(
            context,
            cols=cols_raw,
            rows=rows_raw,
            angle=angle_raw,
            padding=pad_raw,
            pad_top=pad_top_raw,
            pad_bottom=pad_bottom_raw,
            pad_left=pad_left_raw,
            pad_right=pad_right_raw,
            overlap=ov_raw,
            order=order_raw,
            out_mode=out_mode_raw
        )

        if output_slot_index == 1:
            return str(progress_val)
        elif output_slot_index == 2:
            return str(idx_clip)
        elif output_slot_index == 3:
            return str(total_clips)
        elif output_slot_index == 4:
            return str(col_val)
        elif output_slot_index == 5:
            return str(row_val)
        return clip_tag
    except Exception as e :
        return f"[Err Clip Gradient: {e }]"
    return ""


def eval_tag_oscillator(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        def get_val_by_name_or_prop (port_name ,prop_key ,default_val =""):
            return self ._get_node_input_or_prop (node ,props ,[port_name ,prop_key ],context ,default_val )

        st_val =get_val_by_name_or_prop ("Start Time","start_time","")
        et_val =get_val_by_name_or_prop ("End Time","end_time","")
        step_val =get_val_by_name_or_prop ("Step (ms)","step_ms","200.0")
        trans_val =get_val_by_name_or_prop ("Trans (ms)","trans_ms","50.0")
        dc_val =get_val_by_name_or_prop ("Duty Cycle","duty_cycle","")
        tags_val =get_val_by_name_or_prop ("Tags","tags",r"\fscx140\fscy140,\fscx100\fscy100")
        accel_val =get_val_by_name_or_prop ("Accel","accel","1.0")
        dilat_step_val =get_val_by_name_or_prop ("Dilate Step","dilat_step_ms","0.0")
        dilat_trans_val =get_val_by_name_or_prop ("Dilate Trans","dilat_trans_ms","0.0")
        offset_seq_val =get_val_by_name_or_prop ("Seq Offset","offset_seq_ms","0.0")
        rhythm_val =get_val_by_name_or_prop ("Rhythm Pattern","rhythm_pattern","")

        mode_osc =str (_get_prop_value (props ,"mode","wave")).strip ()
        mode_ord =str (_get_prop_value (props ,"order_mode","sequential")).strip ()

        from nodes .tag_nodes import tag_oscillator_node 
        res =tag_oscillator_node (
        context =context ,
        start_time =st_val ,
        end_time =et_val ,
        step_ms =step_val ,
        trans_ms =trans_val ,
        duty_cycle =dc_val ,
        tags =tags_val ,
        accel =accel_val ,
        dilat_step_ms =dilat_step_val ,
        dilat_trans_ms =dilat_trans_val ,
        offset_seq_ms =offset_seq_val ,
        rhythm_pattern =rhythm_val ,
        modo_oscilacion =mode_osc ,
        mode =mode_osc ,
        modo_orden =mode_ord ,
        order_mode =mode_ord ,
        output_slot_index =output_slot_index 
        )
        if output_slot_index in (2 ,3 )and isinstance (res ,list ):
            return res 
        return str (res )
    except Exception as e :
        import traceback 
        print (f"[Err Tag Oscillator]: {e }")
        traceback .print_exc ()
        return f"[Err Tag Oscillator: {e }]"
    return ""


def eval_glitter(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        inputs_list =node .get ("inputs",[])

        st_val =_get_prop_value (props ,"start_time","0")
        et_val =_get_prop_value (props ,"end_time","fx.dur")
        density_val =_get_prop_value (props ,"density","1.0")
        seed_val =_get_prop_value (props ,"seed","0")
        mode_osc =str (_get_prop_value (props ,"mode","flashes")).strip ()

        props_clean =dict (props )
        props_clean .pop ("start_time",None )
        props_clean .pop ("end_time",None )
        props_clean .pop ("density",None )
        props_clean .pop ("densidad",None )
        props_clean .pop ("modo_oscilacion",None )
        props_clean .pop ("seed",None )

        has_named_special =any (k in (inp .get ("name")or "").lower ()for inp in inputs_list for k in ("start","end","dens"))
        num_special =sum (1 for inp in inputs_list if any (k in (inp .get ("name")or "").lower ()for k in ("start","end","dens")))

        for i ,inp_obj in enumerate (inputs_list ):
            inp_name =(inp_obj .get ("name")or "").lower ()
            if "start"in inp_name :
                st_in =self .get_input_value (node ,i ,context )
                if st_in is not None and str (st_in ).strip ()!="":st_val =st_in 
            elif "end"in inp_name :
                et_in =self .get_input_value (node ,i ,context )
                if et_in is not None and str (et_in ).strip ()!="":et_val =et_in 
            elif "dens"in inp_name :
                d_in =self .get_input_value (node ,i ,context )
                if d_in is not None and str (d_in ).strip ()!="":density_val =d_in 
            else :
                row_idx =(i -num_special )if has_named_special and i >=num_special else i 
                row_val =self .get_input_value (node ,i ,context )
                if row_val is not None and str (row_val ).strip ()!="":
                    row_s =str (row_val ).strip ()
                    if row_s .startswith ("\\"):
                        m_tag =re .match (r"^(\\[a-zA-Z0-9_]+)(.*)$",row_s )
                        if m_tag :
                            t_part =m_tag .group (1 )
                            v_part =m_tag .group (2 ).strip ()
                            props_clean [f"tag_{row_idx }"]=t_part 
                            if v_part and (f"min_{row_idx }"not in props_clean or not props_clean [f"min_{row_idx }"]):
                                props_clean [f"min_{row_idx }"]=v_part 
                        else :
                            props_clean [f"tag_{row_idx }"]=row_s 
                    elif ","in row_s :
                        parts =row_s .split (",")
                        props_clean [f"min_{row_idx }"]=parts [0 ].strip ()
                        if len (parts )>1 :
                            props_clean [f"max_{row_idx }"]=parts [1 ].strip ()
                    else :
                        props_clean [f"min_{row_idx }"]=row_s 


        unit =context .get ("active_unit")if isinstance (context ,dict )else None 
        unit_i =getattr (unit ,"i",context .get ("fx_i",context .get ("j",context .get ("i",0 ))))if isinstance (context ,dict )else 0 
        memo_key =f"_glitter_{node .get ('id',0 )}_{unit_i }_{st_val }_{et_val }_{density_val }_{mode_osc }_{seed_val }"
        cached_data =context .get (memo_key )if isinstance (context ,dict )else None 

        if cached_data is None :
            from nodes .tag_nodes import glitter_node 
            cached_data =glitter_node (
            context =context ,
            start_time =st_val ,
            end_time =et_val ,
            density =density_val ,
            modo_oscilacion =mode_osc ,
            seed =seed_val ,
            output_slot_index =-1 ,
            **props_clean 
            )
            if isinstance (context ,dict ):
                context [memo_key ]=cached_data 

        if isinstance (cached_data ,tuple ):
            comb_res ,rows_res =cached_data 
            try :
                slot_idx =int (output_slot_index )if output_slot_index is not None else 0 
            except Exception :
                slot_idx =0 
            if slot_idx ==0 :
                return comb_res 
            else :
                target_r =slot_idx -1 
                if 0 <=target_r <len (rows_res ):
                    return rows_res [target_r ]
                return ""
        return str (cached_data )if cached_data is not None else ""
    except Exception as e :
        import traceback 
        print (f"[Err Glitter]: {e }")
        traceback .print_exc ()
        return f"[Err Glitter: {e }]"
    return ""


def eval_once(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        modo =str (_get_prop_value (props ,"mode","line")).strip ().lower ()
        iter_var =str (_get_prop_value (props ,"iterator","j")).strip ()or "j"


        l =context .get ('line')if isinstance (context ,dict )else None 
        l_id =getattr (l ,'i',getattr (l ,'idx',id (l )if l else 0 ))

        if modo =="global":
            scope_key ="global"
        elif modo =="line":
            scope_key =f"line_{l_id }"
        elif modo =="word":
            w =context .get ('word')if isinstance (context ,dict )else None 
            w_id =getattr (w ,'i',getattr (w ,'idx',id (w )if w else 0 ))
            scope_key =f"line_{l_id }_word_{w_id }"
        elif modo =="syl":
            s =context .get ('syl')if isinstance (context ,dict )else None 
            s_id =getattr (s ,'i',getattr (s ,'idx',id (s )if s else 0 ))
            scope_key =f"line_{l_id }_syl_{s_id }"
        elif modo =="char":
            c =context .get ('char')if isinstance (context ,dict )else None 
            c_id =getattr (c ,'i',getattr (c ,'idx',id (c )if c else 0 ))
            scope_key =f"line_{l_id }_char_{c_id }"
        elif modo =="loop":
            iter_val =context .get (iter_var ,0 )if isinstance (context ,dict )else 0 
            scope_key =f"line_{l_id }_loop_{iter_var }_{iter_val }"
        else :
            scope_key =f"line_{l_id }"

        cache_key =f"_once_{node .get ('id',0 )}_{scope_key }"
        if not hasattr (self ,"_once_cache")or self ._once_cache is None :
            self ._once_cache ={}

        if cache_key in self ._once_cache :
            return self ._once_cache [cache_key ]

        val =self .get_input_value (node ,0 ,context )
        self ._once_cache [cache_key ]=val 
        return val 
    except Exception as e :
        import traceback 
        print (f"[Err Once]: {e }")
        traceback .print_exc ()
        return f"[Err Once: {e }]"
    return ""


def eval_only(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        cond_raw =_get_prop_value (props ,"condition","True")
        modo =str (_get_prop_value (props ,"mode","select")).lower ().strip ()
        try :
            from nodes .tag_nodes import eval_condition_bool 
        except (ImportError ,ModuleNotFoundError ):
            import importlib .util 
            _tn_path =os .path .join (os .path .dirname (os .path .abspath (__file__ )),"nodes","tag_nodes.py")
            if os .path .exists (_tn_path ):
                _spec =importlib .util .spec_from_file_location ("_tag_nodes_engine",_tn_path )
                _mod =importlib .util .module_from_spec (_spec )
                _spec .loader .exec_module (_mod )
                eval_condition_bool =_mod .eval_condition_bool 
            else :
                eval_condition_bool =lambda c ,ctx =None :bool (c )
        is_true =eval_condition_bool (cond_raw ,context )

        inputs_len =len (node .get ("inputs",[]))if isinstance (node .get ("inputs"),list )else 1 
        outputs_len =len (node .get ("outputs",[]))if isinstance (node .get ("outputs"),list )else 1 
        is_selector =(modo in ["select","selector","ternario","ternary"])or (inputs_len >=2 and outputs_len <=1 )

        if is_selector :

            if is_true :
                return self .get_input_value (node ,0 ,context )
            else :
                return self .get_input_value (node ,1 ,context )
        else :

            slot_idx =0 if output_slot_index is None else output_slot_index 
            if slot_idx ==0 :
                return self .get_input_value (node ,0 ,context )if is_true else ""
            elif slot_idx ==1 :
                return self .get_input_value (node ,0 ,context )if not is_true else ""
            return self .get_input_value (node ,0 ,context )if is_true else ""
    except Exception as e :
        import traceback 
        print (f"[Err Only]: {e }")
        traceback .print_exc ()
        return ""
    return ""


def eval_particles(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        if isinstance(context, dict):
            context['pos_overridden'] = False
        shp =self .get_input_value (node ,0 ,context )
        upstream_overridden = bool(context.get('pos_overridden')) if isinstance(context, dict) else False
        upstream_px = float(context.get('pos_x', 0.0)) if isinstance(context, dict) else 0.0
        upstream_py = float(context.get('pos_y', 0.0)) if isinstance(context, dict) else 0.0
        if shp =="":shp =str (_get_prop_value (props ,"shape","")).strip ()

        p_shp =self .get_input_value (node ,1 ,context )
        if p_shp =="":p_shp =str (_get_prop_value (props ,"particle_shape","")).strip ()

        density =self .get_input_value (node ,2 ,context )
        if density =="":density =str (_get_prop_value (props ,"density","5.0")).strip ()

        redraw =self .get_input_value (node ,3 ,context )
        if redraw =="":redraw =str (_get_prop_value (props ,"redraw_dist","0")).strip ()

        seed =self .get_input_value (node ,4 ,context )
        if seed =="":seed =str (_get_prop_value (props ,"seed","0")).strip ()

        scale =self .get_input_value (node ,5 ,context )
        if scale =="":scale =str (_get_prop_value (props ,"scale","1.0")).strip ()

        anchor = self.get_input_value(node, 6, context)
        if anchor == "": anchor = str(_get_prop_value(props, "anchor", "pieces")).strip()

        order = self.get_input_value(node, 7, context)
        if order == "": order = str(_get_prop_value(props, "order", "79")).strip()

        modo = str(_get_prop_value(props, "mode", "outline_v2")).strip()

        close_raw = _get_prop_value(props, "close_path", False)
        if isinstance(close_raw, str):
            close_path = close_raw.strip().lower() in ("true", "1", "yes")
        else:
            close_path = bool(close_raw)

        if isinstance(context, dict):
            context['pos_overridden'] = upstream_overridden
            if upstream_overridden:
                context['pos_x'] = upstream_px
                context['pos_y'] = upstream_py
            if f'_gen_idx_{node_id}' in context:
                p_idx_val = context[f'_gen_idx_{node_id}']
                context['p_i'] = p_idx_val
                context['tp_i'] = p_idx_val
                context['text_p_i'] = p_idx_val
                context['particle_i'] = p_idx_val

        from particle_nodes import particle_text_node 
        abs_x, abs_y, particle_ass_shape, total_pts = particle_text_node(
            context, shape=shp, particle_shape=p_shp, density=density, redraw_dist=redraw, seed=seed, scale=scale, mode=modo, order=order, anchor=anchor, close_path=close_path
        )

        if output_slot_index ==1 :return f"\\pos({abs_x },{abs_y })"
        elif output_slot_index ==2 :return str (abs_x )
        elif output_slot_index ==3 :return str (abs_y )
        elif output_slot_index ==4 :return str (total_pts )

        try:
            from nodes.shape_nodes import split_shape_and_tags, merge_override_tags
            p_tags, _ = split_shape_and_tags(p_shp)
        except Exception:
            p_tags = ""

        pos_override = f"\\pos({abs_x},{abs_y})"
        merged_tags_block = merge_override_tags(p_tags, pos_override)
        return f"{merged_tags_block}{particle_ass_shape}"
    except Exception as e :
        return f"[Err Particles: {e }]"
    return ""


def eval_img_to_pixels(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        if isinstance(context, dict):
            context['pos_overridden'] = False
        img_path =self .get_input_value (node ,0 ,context )
        upstream_overridden = bool(context.get('pos_overridden')) if isinstance(context, dict) else False
        upstream_px = float(context.get('pos_x', 0.0)) if isinstance(context, dict) else 0.0
        upstream_py = float(context.get('pos_y', 0.0)) if isinstance(context, dict) else 0.0
        if img_path =="":img_path =str (_get_prop_value (props ,"image_path","")).strip ()

        p_shp =self .get_input_value (node ,1 ,context )
        if p_shp =="":p_shp =str (_get_prop_value (props ,"particle_shape","")).strip ()

        frame =self .get_input_value (node ,2 ,context )
        if frame =="":frame =str (_get_prop_value (props ,"frame_idx","j")).strip ()

        step =self .get_input_value (node ,3 ,context )
        if step =="":step =str (_get_prop_value (props ,"step","2")).strip ()

        alpha_th =self .get_input_value (node ,4 ,context )
        if alpha_th =="":alpha_th =str (_get_prop_value (props ,"alpha_threshold","128")).strip ()

        scale =self .get_input_value (node ,5 ,context )
        if scale =="":scale =str (_get_prop_value (props ,"scale","1.0")).strip ()

        anchor =self .get_input_value (node ,6 ,context )
        if anchor =="":anchor =str (_get_prop_value (props ,"anchor","center")).strip ()

        order =self .get_input_value (node ,7 ,context )
        if order =="":order =str (_get_prop_value (props ,"order","79")).strip ()

        if isinstance(context, dict):
            context['pos_overridden'] = upstream_overridden
            if upstream_overridden:
                context['pos_x'] = upstream_px
                context['pos_y'] = upstream_py
            if f'_gen_idx_{node_id}' in context:
                ip_idx_val = context[f'_gen_idx_{node_id}']
                context['ip_i'] = ip_idx_val

        from particle_nodes import particle_image_node 
        abs_x ,abs_y ,col_ass ,alpha_ass ,p_shape ,total_px =particle_image_node (
        context ,image_path =img_path ,particle_shape =p_shp ,frame =frame ,step =step ,alpha_threshold =alpha_th ,scale =scale ,anchor =anchor ,order =order 
        )

        if output_slot_index ==1 :return col_ass 
        elif output_slot_index ==2 :return f"\\pos({abs_x },{abs_y })"
        elif output_slot_index ==3 :return str (abs_x )
        elif output_slot_index ==4 :return str (abs_y )
        elif output_slot_index ==5 :return str (total_px )
        elif output_slot_index ==6 :
            return f"{{\\pos({abs_x },{abs_y })\\1c{col_ass }\\1a{alpha_ass }}}{p_shape }"

        return f"{{\\pos({abs_x },{abs_y })\\1c{col_ass }\\1a{alpha_ass }}}{p_shape }"
    except Exception as e :
        return f"[Err Image Particles: {e }]"
    return ""


def eval_color_gradient(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        from nodes .tag_nodes import node_color_gradient 
        prog_raw =self .get_input_value (node ,0 ,context )
        if prog_raw =="":prog_raw =str (_get_prop_value (props ,"prog","char.i / char.n")).strip ()

        colors_raw =self .get_input_value (node ,1 ,context )
        if colors_raw =="":colors_raw =str (_get_prop_value (props ,"colors_str","#95E648,#3E750C,#ED38CA")).strip ()

        total_raw =self .get_input_value (node ,2 ,context )
        if total_raw =="":total_raw =str (_get_prop_value (props ,"total","1")).strip ()

        accel_raw =self .get_input_value (node ,3 ,context )
        if accel_raw =="":accel_raw =str (_get_prop_value (props ,"accel","1.0")).strip ()

        tag_type_raw =str (_get_prop_value (props ,"tag_type","\\1c")).strip ()

        return node_color_gradient (
        context =context ,
        prog =prog_raw ,
        colors_str =colors_raw ,
        total =total_raw ,
        accel =accel_raw ,
        tag_type =tag_type_raw ,
        output_slot_index =output_slot_index 
        )
    except Exception as e :
        return f"[Err Color Gradient: {e }]"
    return ""


def eval_interpolator(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try :
        raw_i =self .get_input_value (node ,0 ,context )
        if raw_i =="":raw_i =_get_prop_value (props ,"iterator","i")
        str_i =str (raw_i ).strip ().lower ()
        if str_i in ["i","iterator"]:
            val_i =float (context .get ("i",context .get ("fx_i",1.0 )))if isinstance (context ,dict )else 1.0 
        elif str_i in ["j","loop"]:
            val_i =float (context .get ("j",context .get ("fx_i",1.0 )))if isinstance (context ,dict )else 1.0 
        else :
            val_i =float (_eval_num_expr (raw_i ,context ,1.0 ))

        raw_n =self .get_input_value (node ,1 ,context )
        if raw_n =="":raw_n =_get_prop_value (props ,"total","N")
        str_n =str (raw_n ).strip ().lower ()
        if str_n in ["n","total","max"]:
            val_n =float (context .get ("n",context .get ("fx_n",context .get ("maxloop",1.0 ))))if isinstance (context ,dict )else 1.0 
        elif str_n in ["maxj","max_j","maxloop"]:
            val_n =float (context .get ("maxj",context .get ("maxloop",1.0 )))if isinstance (context ,dict )else 1.0 
        else :
            val_n =float (_eval_num_expr (raw_n ,context ,1.0 ))

        raw_accel =self .get_input_value (node ,2 ,context )
        if raw_accel =="":raw_accel =_get_prop_value (props ,"accel","1.0")
        accel_val =max (0.001 ,float (_eval_num_expr (raw_accel ,context ,1.0 )))

        raw_v1 = self.get_input_value(node, 3, context)
        if raw_v1 == "":
            raw_v1 = _get_prop_value(props, "v1", "")

        raw_v2 = self.get_input_value(node, 4, context)
        if raw_v2 == "":
            raw_v2 = _get_prop_value(props, "v2", "")

        raw_val_list = []
        if raw_v1 != "":
            raw_val_list.append(raw_v1)
        if raw_v2 != "":
            raw_val_list.append(raw_v2)

        if len(raw_val_list) < 2 and not any(isinstance(v, (list, tuple)) or (isinstance(v, str) and (',' in v or ';' in v)) for v in raw_val_list):
            p_v1 = str(_get_prop_value(props, "v1", "0")).strip()
            p_v2 = str(_get_prop_value(props, "v2", "1")).strip()
            raw_val_list = [p_v1 if p_v1 != "" else "0", p_v2 if p_v2 != "" else "1"]

        val_list =[]
        for item in raw_val_list :
            if isinstance (item ,(list ,tuple )):
                val_list .extend ([str (x ).strip ()for x in item if str (x ).strip ()!=""])
            elif isinstance (item ,str ):
                s_item =item .strip ()
                if s_item .startswith ("[")and s_item .endswith ("]"):
                    try :
                        import json 
                        parsed =json .loads (s_item )
                        if isinstance (parsed ,list ):
                            val_list .extend ([str (x ).strip ()for x in parsed if str (x ).strip ()!=""])
                            continue 
                    except Exception :
                        pass 
                tokens =_split_tokens_respecting_delimiters (s_item )
                if len (tokens )>1 :
                    val_list .extend (tokens )
                elif s_item !="":
                    val_list .append (s_item )
            elif item is not None and str (item ).strip ()!="":
                val_list .append (str (item ).strip ())

        def _interpolate_single (t_norm ):
            t_clamped =max (0.0 ,min (1.0 ,float (t_norm )))
            if not val_list :
                return ""
            if len (val_list )==1 :
                return str (val_list [0 ])

            n_segments =len (val_list )-1 
            scaled_t =t_clamped *n_segments 
            seg_idx =int (scaled_t )
            if seg_idx >=n_segments :
                seg_idx =n_segments -1 
                local_t =1.0 
            else :
                local_t =scaled_t -seg_idx 

            v1 ,v2 =val_list [seg_idx ],val_list [seg_idx +1 ]
            str1 ,str2 =str (v1 ).strip (),str (v2 ).strip ()

            from nodes.shape_nodes import split_shape_and_tags
            t1, clean1 = split_shape_and_tags(str1)
            t2, clean2 = split_shape_and_tags(str2)

            if re .search (r'\bm\s+-?\d+',clean1 )and re .search (r'\bm\s+-?\d+',clean2 ):
                try :
                    from clipper_engine import ClipperEngine 
                    import numpy as np 
                    cnts1 =ClipperEngine .parse_assdraw (clean1 )
                    cnts2 =ClipperEngine .parse_assdraw (clean2 )
                    if cnts1 and cnts2 :
                        all_pts1 =np .vstack (cnts1 )
                        all_pts2 =np .vstack (cnts2 )
                        target_count =max (len (all_pts1 ),len (all_pts2 ),30 )

                        def _resample (pts ,count ):
                            if len (pts )<2 :
                                return np .repeat (pts ,count ,axis =0 )
                            diffs =np .diff (pts ,axis =0 )
                            dists =np .hypot (diffs [:,0 ],diffs [:,1 ])
                            cum =np .insert (np .cumsum (dists ),0 ,0.0 )
                            tot =cum [-1 ]
                            if tot <=1e-6 :
                                return np .repeat (pts [:1 ],count ,axis =0 )
                            sdists =np .linspace (0.0 ,tot ,count )
                            rx =np .interp (sdists ,cum ,pts [:,0 ])
                            ry =np .interp (sdists ,cum ,pts [:,1 ])
                            return np .column_stack ((rx ,ry ))

                        r1 =_resample (all_pts1 ,target_count )
                        r2 =_resample (all_pts2 ,target_count )
                        morphed =(1.0 -local_t )*r1 +local_t *r2 
                        parts =[f"m {round (morphed [0 ,0 ],2 )} {round (morphed [0 ,1 ],2 )}"]
                        for p in morphed [1 :]:
                            parts .append (f"l {round (p [0 ],2 )} {round (p [1 ],2 )}")
                        return " ".join (parts )
                except Exception :
                    pass 


            if str1 .startswith ('\\')or str2 .startswith ('\\')or str1 .startswith ('{')or str2 .startswith ('{'):
                try :
                    from clipper_engine import ClipperEngine 
                    kf1 =ClipperEngine ._parse_tag_keyframe (str1 )
                    kf2 =ClipperEngine ._parse_tag_keyframe (str2 )
                    if kf1 or kf2 :
                        return ClipperEngine ._interpolate_tag_keyframes ([kf1 ,kf2 ],local_t ,is_first_piece =True )
                except Exception :
                    pass 


            if str1 .startswith ("&H")and str1 .endswith ("&")and len (str1 )<=6 and str2 .startswith ("&H")and str2 .endswith ("&")and len (str2 )<=6 :
                try :
                    a1 =int (str1 [2 :-1 ],16 )
                    a2 =int (str2 [2 :-1 ],16 )
                    a =max (0 ,min (255 ,int (round (a1 +(a2 -a1 )*local_t ))))
                    return f"&H{a :02X}&"
                except Exception :
                    pass 


            if (str1 .startswith ("&H")or str1 .startswith ("#"))and (str2 .startswith ("&H")or str2 .startswith ("#")):
                try :
                    from utils import parse_color_to_rgb ,rgb_to_ass_color ,rgb_to_hex_color 
                    r1 ,g1 ,b1 =parse_color_to_rgb (str1 )
                    r2 ,g2 ,b2 =parse_color_to_rgb (str2 )
                    r =int (round (r1 +(r2 -r1 )*local_t ))
                    g =int (round (g1 +(g2 -g1 )*local_t ))
                    b =int (round (b1 +(b2 -b1 )*local_t ))
                    if str1 .startswith ("#"):
                        return rgb_to_hex_color (r ,g ,b )
                    else :
                        return rgb_to_ass_color (r ,g ,b )
                except Exception :
                    pass 


            try :
                def _to_num (val_raw ):
                    try :
                        return float (val_raw )
                    except (ValueError ,TypeError ):
                        pass 
                    res =_eval_num_expr (val_raw ,context ,default =None )
                    if res is not None :
                        try :
                            return float (res )
                        except (ValueError ,TypeError ):
                            pass 
                    return None 

                n1 =_to_num (v1 )
                n2 =_to_num (v2 )
                if n1 is not None and n2 is not None :
                    res =n1 +(n2 -n1 )*local_t 
                    if float (n1 ).is_integer ()and float (n2 ).is_integer ()and float (res ).is_integer ():
                        return str (int (res ))
                    return f"{res :.2f}".rstrip ('0').rstrip ('.')
            except Exception :
                pass 

            return str (v1 if local_t <0.5 else v2 )


        def _apply_easing (raw_progress ):
            t_val =max (0.0 ,min (1.0 ,float (raw_progress )))
            if accel_val !=1.0 and 0.0 <t_val <1.0 :
                if accel_val >1.0 :
                    return t_val **accel_val 
                elif accel_val >0.0 :
                    p =1.0 /accel_val 
                    return 1.0 -((1.0 -t_val )**p )
            return t_val 


        if output_slot_index ==1 :
            n_steps =max (1 ,int (round (val_n )))
            batch_vals =[]
            for k in range (1 ,n_steps +1 ):
                tk =(k -1.0 )/(n_steps -1.0 )if n_steps >1 else 0.0 
                tk_eased =_apply_easing (tk )
                batch_vals .append (_interpolate_single (tk_eased ))
            return ", ".join (batch_vals )


        if 0.0 <=val_i <=1.0 and (raw_n ==""or val_n ==1.0 ):
            t_val =val_i 
        else :
            if val_n >1.0 :
                t_val =(val_i -1.0 )/(val_n -1.0 )
            else :
                t_val =0.0 

        t_eased =_apply_easing (t_val )
        return _interpolate_single (t_eased )
    except Exception as e :
        return f"[Err Interpolator: {e }]"
    return ""


def eval_animation(self, node_id, node, props, context, output_slot_index=0):
    node_type = node['type']
    category, name = node_type.rsplit('/', 1) if '/' in node_type else ('', node_type)
    try:
        an_idx_cur = context.get(f'_gen_idx_{node_id}') if isinstance(context, dict) else None
        if an_idx_cur is not None and isinstance(context, dict):
            context['an_i'] = an_idx_cur

        raw_frames = self.get_input_value(node, 0, context)
        if raw_frames == "":
            raw_frames = _get_prop_value(props, "frames", "")

        raw_step = self.get_input_value(node, 1, context)
        if raw_step == "":
            raw_step = _get_prop_value(props, "step_ms", 41.7)

        raw_st = self.get_input_value(node, 2, context)
        if raw_st == "":
            raw_st = _get_prop_value(props, "start_time", "")

        raw_et = self.get_input_value(node, 3, context)
        if raw_et == "":
            raw_et = _get_prop_value(props, "end_time", "")

        mode_val = _get_prop_value(props, "mode", "fbf")
        alpha_tag_val = self.get_named_input_or_prop(node, "alpha_tag", default_slot_idx=5, default_val=r"\alpha", context=context)
        order_val = _get_prop_value(props, "order", "sequential")
        anchor_val = self.get_named_input_or_prop(node, "anchor", default_slot_idx=4, default_val="relative", context=context)
        base_val = self.get_named_input_or_prop(node, "base", default_slot_idx=6, default_val="0", context=context)

        if isinstance(context, dict) and an_idx_cur is not None:
            context['an_i'] = an_idx_cur

        from nodes.tag_nodes import node_animation
        return node_animation(
            context=context,
            frames=raw_frames,
            step_ms=raw_step,
            start_time=raw_st,
            end_time=raw_et,
            mode=mode_val,
            alpha_tag=alpha_tag_val,
            order=order_val,
            output_slot_index=output_slot_index,
            anchor=anchor_val,
            base=base_val
        )
    except Exception as e:
        import traceback
        print(f"[Pyxis Node Error] Exception in 'Animation': {e}")
        traceback.print_exc()
        return f"[Err Animation: {e}]"
    return ""


def register_handlers(registry):
    registry.register(eval_conditioner, types=['Functions/Conditioner', 'Conditioner'], names=[], suffixes=[])
    registry.register(eval_polar_to_cartesian, types=['Functions/Polar to Cartesian', 'Polar to Cartesian'], names=[], suffixes=[])
    registry.register(eval_bezier_curve, types=['Functions/Bezier Curve', 'Bezier Curve'], names=[], suffixes=[])
    registry.register(eval_text_to_shape, types=['Functions/Text to Shape', 'Text to Shape'], names=[], suffixes=[])
    registry.register(eval_text_on_path, types=['Functions/Text on Path', 'Text on Path', 'Text/Text on Path'], names=[], suffixes=[])
    registry.register(eval_clip_gradient, types=['Functions/Clip Gradient', 'Shape/Clip Gradient', 'Clip Gradient'], names=[], suffixes=[])
    registry.register(eval_tag_oscillator, types=['Functions/Tag Oscillator', 'Tag Oscillator'], names=[], suffixes=[])
    registry.register(eval_glitter, types=['Functions/Glitter', 'Glitter'], names=[], suffixes=[])
    registry.register(eval_once, types=['Functions/Once', 'Once', 'Basics/Once'], names=['Once'], suffixes=[])
    registry.register(eval_only, types=['Functions/Only', 'Only', 'Basics/Only'], names=['Only'], suffixes=[])
    registry.register(eval_particles, types=['Functions/Particles', 'Particles'], names=[], suffixes=[])
    registry.register(eval_img_to_pixels, types=['Functions/IMG to pixels', 'Functions/IMG to Pixels', 'IMG to pixels', 'IMG to Pixels'], names=[], suffixes=[])
    registry.register(eval_color_gradient, types=['Functions/Color Gradient', 'Color Gradient'], names=[], suffixes=[])
    registry.register(eval_interpolator, types=['Functions/Interpolator', 'Interpolator'], names=[], suffixes=[])
    registry.register(eval_animation, types=['Functions/Animation', 'Animation'], names=[], suffixes=[])
