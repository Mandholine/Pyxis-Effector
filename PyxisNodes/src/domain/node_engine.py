# Pyxis Effector - Plugin for Aegisub
# Copyright (C) 2026 @mandholine, @effector2, @pholguinc
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation version 3.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.
# For any question you can visit: https://discord.gg/fsxRESeQZN


import atexit
import math
import os
import re
import sys
import time
import threading
import multiprocessing
import concurrent .futures
from collections import OrderedDict
from typing import Any, Dict, Optional, List, Tuple 
from domain.utils import format_time, quantize_ass_ms 
from domain.decorators import NODE_REGISTRY ,PYXIS_DB 
from domain import nodes_library 
from domain.models import PyxisLine ,PyxisUnit 


from domain.engine.ass_tags import (
    _AN_RE,
    _MOVE_RE,
    _POS_RE,
    _TAG_BLOCK_RE,
    _final_text_has_content,
    _format_tagged_item,
    _has_visible_content,
    _is_empty_value,
    _split_tokens_respecting_delimiters,
    _to_int_or_default,
    extract_dialogue_ass_text,
    get_dialogue_item_style,
    has_empty_ass_text,
    is_comment_dialogue_item,
    is_dialogue_item_selected,
    is_vetoed_dialogue_item,
    merge_ass_tags,
    normalize_apply_to,
    resolve_first_style_in_order,
    resolve_target_dialogue_indices,
)
from domain.engine.context import (
    _DEFVARS_PARSED_CACHE,
    _DEFVARS_RESERVED_SYSTEM_VARS,
    _EVAL_EXPR_CACHE,
    _MAX_DEFVARS_PARSED_CACHE,
    _MAX_EVAL_EXPR_CACHE,
    _MAX_NUMBER_NODE_PARTS_CACHE,
    _NUMBER_NODE_PARTS_CACHE,
    AttrDict,
    FxContext,
    ShapePresetsNamespace,
    _apply_fx_setting,
    _apply_set_vars_to_context_helper,
    _clean_key,
    _eval_num_expr,
    _eval_number_node_value,
    _eval_sys_var,
    _get_number_node_parts,
    _get_parsed_defvars_statements,
    _get_prop_value,
    _get_static_eval_globals,
    _is_reserved_defvars_target,
    clear_eval_expr_cache,
)
from domain.engine.handlers import default_node_registry, evaluate_registered_custom_node
from domain.source_metadata import (
    DEFAULT_FRAME_DUR_MS,
    DEFAULT_RES_X,
    DEFAULT_RES_Y,
    DEFAULT_VIDEO_X_CORRECT_FACTOR,
    SourceMetadata,
)

_PROFILER_ENABLED =False 
_GLOBAL_ACTIVE_EXECUTOR =None 
_WORKER_LINE_COUNTER =None 
_WORKER_CANCEL_FLAG =None 
_PERSISTENT_POOL =None 
_PERSISTENT_POOL_WORKERS =0 
_PERSISTENT_POOL_COUNTER =None 
_PERSISTENT_POOL_CANCEL =None 
_PERSISTENT_POOL_LOCK =threading .RLock ()


_SUBLOOP_VOLATILE_VARS = frozenset({
    "s_i", "s_n", "s_max", "s_x", "s_y", "slice_i", "slice_n", "slice_max", "col", "row",
    "d_i", "d_n", "d_max", "d_x", "d_y", "divide_i", "divide_n", "divide_max",
    "b_i", "b_n", "b_max", "ring_i", "ring_n", "ring_max",
    "a_i", "a_n", "a_max", "a_x", "a_y", "array_i", "array_n", "array_max",
    "m_i", "m_n", "m_max", "multi_i", "multi_n", "multi_max",
    "p_i", "p_n", "p_max", "p_x", "p_y", "particle_i", "particle_n", "particle_max",
    "tp_i", "tp_n", "tp_max", "tp_x", "tp_y", "text_p_i", "text_p_n", "text_p_max",
    "ip_i", "ip_n", "ip_max", "ip_x", "ip_y", "total_pixels",
    "c_i", "c_n", "c_max", "clip_i", "clip_n", "clip_max", "c_col", "c_row",
    "an_i", "an_n", "an_max",
    "bu_i", "bu_n", "max_bu",
    "mt_i", "mt_n",
    "mtg_i", "mtg_n",
    "sh_i", "sh_n",
    "fx", "fx_i", "fx_n", "fx_st", "fx_et", "fx_dur", "fx_pos_x", "fx_pos_y",
    "x", "y", "pos_x", "pos_y", "org_x", "org_y", "return_raw",
    "recall", "remember", "random", "randint", "uniform", "choice",
})
_UNSCOPED_RND_CALL_RE = re.compile(r"(?<![.\w])R(?:s|c|cs|d|ds|m|ms|r|step|2d|bool|color|col|e|fake)?\s*\(")
_IDENT_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_DEFVARS_SUBLOOP_SENSITIVE_CACHE: Dict[Tuple[str, bool], bool] = {}


def _is_defvars_subloop_sensitive(vars_str, parent_has_j=True):
    """Return True if a Define Vars block may produce different values across sub-loop iterations."""
    cache_key = (vars_str, bool(parent_has_j))
    cached = _DEFVARS_SUBLOOP_SENSITIVE_CACHE.get(cache_key)
    if cached is not None:
        return cached

    sensitive = False
    parsed_stmts = _get_parsed_defvars_statements(vars_str if isinstance(vars_str, str) else str(vars_str))
    for is_assign, _key, _targets, val_expr, _val_expr_safe in parsed_stmts:
        if not is_assign:
            sensitive = True
            break
        if _UNSCOPED_RND_CALL_RE.search(val_expr):
            sensitive = True
            break
        tokens = set(_IDENT_TOKEN_RE.findall(val_expr))
        if tokens & _SUBLOOP_VOLATILE_VARS:
            sensitive = True
            break
        if not parent_has_j and ("j" in tokens or "maxj" in tokens):
            sensitive = True
            break

    if len(_DEFVARS_SUBLOOP_SENSITIVE_CACHE) >= 512:
        _DEFVARS_SUBLOOP_SENSITIVE_CACHE.clear()
    _DEFVARS_SUBLOOP_SENSITIVE_CACHE[cache_key] = sensitive
    return sensitive


_LINE_INVARIANT_ROOTS = frozenset({
    "l", "line", "styleref",
    "True", "False", "None",
    "int", "float", "str", "abs", "min", "max", "round", "len", "bool", "math",
})
_RANDOM_OR_STATEFUL_TOKENS = frozenset({
    "R", "Rs", "Rc", "Rcs", "Rd", "Rds", "Rm", "Rms", "Rr", "Rstep",
    "R2d", "Rbool", "Rcolor", "Rcol", "Re", "Rfake", "by",
    "remember", "recall", "audio_rms", "audio_peak", "audio_band", "audio_fft",
})
_UNIT_AND_LOOP_TOKENS = frozenset({
    "syl", "char", "word", "fx", "ink",
    "j", "maxj", "i", "n", "st", "et", "dur", "duration", "start_time", "end_time",
    "s_i", "s_n", "s_max", "s_x", "s_y", "slice_i", "slice_n", "slice_max",
    "a_i", "a_n", "a_max", "a_x", "a_y", "array_i", "array_n", "array_max",
    "p_i", "p_n", "p_max", "p_x", "p_y", "tp_i", "tp_n", "tp_max", "tp_x", "tp_y",
    "ip_i", "ip_n", "ip_max", "ip_x", "ip_y",
    "d_i", "d_n", "d_max", "d_x", "d_y", "divide_i", "divide_n", "divide_max",
    "b_i", "b_n", "b_max", "ring_i", "ring_n", "ring_max",
    "m_i", "m_n", "m_max", "multi_i", "multi_n", "multi_max",
    "c_i", "c_n", "c_max", "clip_i", "clip_n", "clip_max", "c_col", "c_row",
    "an_i", "an_n", "an_max", "bu_i", "bu_n", "max_bu",
    "is_first", "is_last", "has_prev", "has_next", "prev", "next",
})
_EXPR_AST_ROOTS_CACHE = OrderedDict()
_MAX_EXPR_AST_ROOTS_CACHE = 512


def _extract_expr_ast_roots(expr_str):
    """Parse an expression with Python AST and return its top-level loaded root names.

    Args:
        expr_str: Expression or condition string to inspect.

    Returns:
        tuple[bool, frozenset[str], str]: ``(parse_ok, root_names, error_reason)``.
    """
    raw = str(expr_str or "").strip()
    if not raw:
        return True, frozenset(), ""
    cached = _EXPR_AST_ROOTS_CACHE.get(raw)
    if cached is not None:
        _EXPR_AST_ROOTS_CACHE.move_to_end(raw)
        return cached

    norm = raw.replace("~=", "!=")
    import ast
    try:
        tree = ast.parse(norm, mode="eval")
    except SyntaxError as exc:
        res = (False, frozenset(), f"AST parse error ({exc.msg})")
    except Exception as exc:
        res = (False, frozenset(), f"AST inspection error ({exc})")
    else:
        roots = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                roots.add(node.id)
        res = (True, frozenset(roots), "")

    if len(_EXPR_AST_ROOTS_CACHE) >= _MAX_EXPR_AST_ROOTS_CACHE:
        _EXPR_AST_ROOTS_CACHE.popitem(last=False)
    _EXPR_AST_ROOTS_CACHE[raw] = res
    return res


def _is_expr_line_invariant(expr_str, subtitle_line_vars=None):
    """Check conservatively whether an expression depends solely on line-level properties.

    Args:
        expr_str: Expression or condition string to inspect.
        subtitle_line_vars: Optional set of valid subtitle identifier literals (styles/actors/effects).

    Returns:
        tuple[bool, str]: ``(is_line_invariant, reason_if_false)``.
    """
    raw = str(expr_str or "").strip()
    if not raw:
        return True, ""
    if _UNSCOPED_RND_CALL_RE.search(raw):
        return False, "contains unscoped random call"
    ok, roots, err = _extract_expr_ast_roots(raw)
    if not ok:
        return False, err
    if roots & _RANDOM_OR_STATEFUL_TOKENS:
        return False, "contains random or stateful identifier"
    if roots & _UNIT_AND_LOOP_TOKENS:
        return False, "depends on unit or loop-scoped variable"
    allowed = _LINE_INVARIANT_ROOTS | (subtitle_line_vars if subtitle_line_vars else frozenset())
    unknown = roots - allowed
    if unknown:
        return False, f"references unresolved identifier(s): {', '.join(sorted(unknown))}"
    return True, ""


def _is_expr_invariant_to_vars(expr_str, forbidden_vars):
    """Check conservatively whether an expression is independent of a set of loop/user variables.

    Args:
        expr_str: Expression string to inspect.
        forbidden_vars: Set of variable names bound by intervening loop steps.

    Returns:
        tuple[bool, str]: ``(is_invariant, reason_if_false)``.
    """
    raw = str(expr_str or "").strip()
    if not raw:
        return True, ""
    if _UNSCOPED_RND_CALL_RE.search(raw):
        return False, "contains unscoped random call"
    ok, roots, err = _extract_expr_ast_roots(raw)
    if not ok:
        return False, err
    if roots & _RANDOM_OR_STATEFUL_TOKENS:
        return False, "contains random or stateful identifier"
    if forbidden_vars and (roots & forbidden_vars):
        return False, f"depends on inner loop variable(s): {', '.join(sorted(roots & forbidden_vars))}"
    return True, ""


_INLINE_VAR_SKIP_PROPS = frozenset({
    "mode", "sub_mode", "axis", "anchor", "order", "out_mode",
    "join_mode", "cap_mode", "invert", "loop_mode", "apply_to",
    "iterator", "blank_mode", "separator", "expression", "x_expr",
    "y_expr", "condition", "variables", "code", "script", "var_name",
    "lenguaje", "language", "shape_layout", "shape_split_mode",
    "preset", "format", "formats", "category", "operation",
})


def _resolve_inline_input_value(raw_val, context, prop_name=""):
    """Resolve user-defined variables and isolated '(expr)' references in disconnected inline inputs."""
    if raw_val is None:
        return ""
    s_raw = str(raw_val)
    s_val = s_raw.strip()
    if not s_val or not isinstance(context, dict):
        return s_raw

    if prop_name:
        clean_prop = _clean_key(prop_name)
        if clean_prop in _INLINE_VAR_SKIP_PROPS:
            return s_raw

    user_vars = context.get("_user_defined_vars")
    if isinstance(user_vars, (set, frozenset)) and s_val in user_vars and s_val in context:
        resolved = context[s_val]
        if resolved is not None and not callable(resolved):
            res_str = str(resolved)
            if res_str.strip().lower().startswith("shape."):
                from domain.nodes.shape_nodes import resolve_shape_value
                return resolve_shape_value(res_str, context)
            return res_str

    if "(" in s_val:
        from domain.string_evaluator import _evaluate_single_ternary_expr
        n = len(s_raw)
        i = 0
        in_quote = None
        out_parts = []
        changed = False
        while i < n:
            ch = s_raw[i]
            if in_quote:
                if ch == "\\" and i + 1 < n:
                    out_parts.append(s_raw[i:i + 2])
                    i += 2
                    continue
                if ch == in_quote:
                    in_quote = None
                out_parts.append(ch)
                i += 1
                continue
            if ch in ('"', "'"):
                in_quote = ch
                out_parts.append(ch)
                i += 1
                continue
            if ch == "(" and (i == 0 or not (s_raw[i - 1].isalnum() or s_raw[i - 1] in ("_", "\\"))):
                depth = 1
                j = i + 1
                in_q = None
                while j < n:
                    cj = s_raw[j]
                    if in_q:
                        if cj == "\\" and j + 1 < n:
                            j += 2
                            continue
                        if cj == in_q:
                            in_q = None
                    elif cj in ('"', "'"):
                        in_q = cj
                    elif cj == "(":
                        depth += 1
                    elif cj == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
                if j < n and depth == 0:
                    inner = s_raw[i + 1:j].strip()
                    if inner:
                        eval_out = _evaluate_single_ternary_expr(inner, context)
                        if eval_out is not None:
                            out_parts.append(eval_out)
                            i = j + 1
                            changed = True
                            continue
            out_parts.append(ch)
            i += 1
        if changed:
            s_raw = "".join(out_parts)
            s_val = s_raw.strip()

    if s_val.lower().startswith("shape."):
        from domain.nodes.shape_nodes import resolve_shape_value
        return resolve_shape_value(s_val, context)

    return s_raw


def _is_spawn_platform ()->bool :
    """Return True when the active multiprocessing backend starts workers via 'spawn'."""
    try :
        method =multiprocessing .get_start_method (allow_none =True )
        if method :
            return method =="spawn"
    except Exception :
        pass 
    return os .name =="nt"or sys .platform =="darwin"


def _worker_init (line_counter ,cancel_flag ):
    """Initialise global telemetry synchronization and cancellation flags in multiprocessing workers.

    Args:
        line_counter: Shared multiprocessing Value or integer tracking completed lines.
        cancel_flag: Shared multiprocessing Value or Event indicating execution cancellation.
    """
    global _WORKER_LINE_COUNTER ,_WORKER_CANCEL_FLAG 
    _WORKER_LINE_COUNTER =line_counter 
    _WORKER_CANCEL_FLAG =cancel_flag 


def _get_default_worker_count() -> int:
    """Return optimal worker count reserving one logical core for the UI/OS compositor."""
    cores = os.cpu_count() or 1
    if cores <= 1:
        return 1
    return max(1, cores - 1)


def is_persistent_pool_warm(min_workers: int = 2) -> bool:
    """Return True when the persistent ProcessPoolExecutor is alive and ready."""
    with _PERSISTENT_POOL_LOCK:
        if _PERSISTENT_POOL is None:
            return False
        if bool(getattr(_PERSISTENT_POOL, "_broken", False)):
            return False
        return (
            _PERSISTENT_POOL_WORKERS >= min_workers
            and _PERSISTENT_POOL_COUNTER is not None
            and _PERSISTENT_POOL_CANCEL is not None
        )


def _worker_noop() -> bool:
    """Lightweight worker probe used to pre-warm spawn child processes."""
    return True


def prewarm_persistent_pool(max_workers: Optional[int] = None) -> bool:
    """Pre-warm the persistent ProcessPoolExecutor in background to eliminate first-run spawn latency."""
    target_workers = int(max_workers) if max_workers is not None else _get_default_worker_count()
    if target_workers <= 1:
        return False
    try:
        pool, _, _ = _get_or_create_persistent_pool(target_workers)
        futures = [pool.submit(_worker_noop) for _ in range(target_workers)]
        for fut in futures:
            fut.result(timeout=15.0)
        return True
    except Exception:
        return False


def _get_or_create_persistent_pool (max_workers :int ):
    """Return a warm persistent ProcessPoolExecutor and reset shared synchronization values."""
    global _PERSISTENT_POOL ,_PERSISTENT_POOL_WORKERS ,_PERSISTENT_POOL_COUNTER ,_PERSISTENT_POOL_CANCEL 
    with _PERSISTENT_POOL_LOCK :
        pool_broken =bool (getattr (_PERSISTENT_POOL ,"_broken",False ))if _PERSISTENT_POOL is not None else False 
        if (
            _PERSISTENT_POOL is not None 
            and not pool_broken 
            and _PERSISTENT_POOL_WORKERS >=max_workers 
            and _PERSISTENT_POOL_COUNTER is not None 
            and _PERSISTENT_POOL_CANCEL is not None 
        ):
            _PERSISTENT_POOL_COUNTER .value =0 
            _PERSISTENT_POOL_CANCEL .value =False 
            return _PERSISTENT_POOL ,_PERSISTENT_POOL_COUNTER ,_PERSISTENT_POOL_CANCEL 

        if _PERSISTENT_POOL is not None :
            try :
                _PERSISTENT_POOL .shutdown (wait =False ,cancel_futures =True )
            except Exception :
                pass 
            _PERSISTENT_POOL =None 
            _PERSISTENT_POOL_WORKERS =0 

        _PERSISTENT_POOL_COUNTER =multiprocessing .Value ('i',0 )
        _PERSISTENT_POOL_CANCEL =multiprocessing .Value ('b',False )
        _PERSISTENT_POOL =concurrent .futures .ProcessPoolExecutor (
            max_workers =max_workers ,
            initializer =_worker_init ,
            initargs =(_PERSISTENT_POOL_COUNTER ,_PERSISTENT_POOL_CANCEL ),
        )
        _PERSISTENT_POOL_WORKERS =max_workers 
        return _PERSISTENT_POOL ,_PERSISTENT_POOL_COUNTER ,_PERSISTENT_POOL_CANCEL 


def abort_global_multiprocessing ():
    """Cancel pending generation futures and terminate active and persistent process pools.

    Invoked upon user cancellation, fatal runtime exceptions, or process shutdown to prevent
    orphaned child worker processes from consuming CPU resources.
    """
    global _GLOBAL_ACTIVE_EXECUTOR ,_PERSISTENT_POOL ,_PERSISTENT_POOL_WORKERS ,_PERSISTENT_POOL_COUNTER ,_PERSISTENT_POOL_CANCEL 
    with _PERSISTENT_POOL_LOCK :
        seen_ids =set ()
        for pool in (_GLOBAL_ACTIVE_EXECUTOR ,_PERSISTENT_POOL ):
            if pool is None or id (pool )in seen_ids :
                continue 
            seen_ids .add (id (pool ))
            try :
                procs =getattr (pool ,"_processes",None )
                if isinstance (procs ,dict ):
                    for proc in list (procs .values ()):
                        try :
                            if proc is not None and proc .is_alive ():
                                proc .terminate ()
                        except Exception :
                            pass 
                pool .shutdown (wait =False ,cancel_futures =True )
            except Exception :
                pass 
        _GLOBAL_ACTIVE_EXECUTOR =None 
        _PERSISTENT_POOL =None 
        _PERSISTENT_POOL_WORKERS =0 
        _PERSISTENT_POOL_COUNTER =None 
        _PERSISTENT_POOL_CANCEL =None 


atexit .register (abort_global_multiprocessing )


class GraphEngine:
    """Core execution engine for compiling and rendering directed acyclic node graphs (DAG).

    Coordinates graph traversal, node evaluation, unit data binding, loop chains,
    telemetry profiling, and ASS dialogue line generation across subtitle units.
    """
    def __init__ (
        self ,
        graph_data =None ,
        rx =DEFAULT_RES_X ,
        ry =DEFAULT_RES_Y ,
        fd =DEFAULT_FRAME_DUR_MS ,
        default_audio_source ="",
        video_x_correct_factor =DEFAULT_VIDEO_X_CORRECT_FACTOR ,
        source_metadata =None ,
    ):
        """Initialise the GraphEngine with graph topology, project dimensions, and audio settings.

        Args:
            graph_data: Dictionary containing 'nodes' and 'links' defining the canvas graph.
            rx: Horizontal video resolution in pixels (e.g. 1280 or 1920).
            ry: Vertical video resolution in pixels (e.g. 720 or 1080).
            fd: Frame duration in milliseconds (default 41.708 ms for 23.976 fps).
            default_audio_source: Path to audio file or media track used by audio nodes.
            video_x_correct_factor: Anamorphic horizontal aspect ratio correction factor (default 1.0).
            source_metadata: Optional immutable SourceMetadata snapshot (SSOT for video/audio truth).
        """
        if graph_data is None :
            graph_data ={"nodes":[],"links":[]}
        self .raw_graph =graph_data 
        self .nodes ={n ['id']:n for n in graph_data .get ('nodes',[])}
        self .links =graph_data .get ('links',[])
        self .links_by_id = {l[0]: l for l in self.links if isinstance(l, (list, tuple)) and len(l) >= 2}
        self ._leaf_side_effect_nodes = []
        for n_id, n in self.nodes.items():
            if isinstance(n, dict):
                props = n.get('properties')
                if isinstance(props, dict) and '_clean_props' not in props:
                    props['_clean_props'] = {_clean_key(k): v for k, v in props.items()}
                inputs_list = n.get('inputs', [])
                if isinstance(inputs_list, list):
                    clean_inputs = {}
                    for i, inp_obj in enumerate(inputs_list):
                        if isinstance(inp_obj, dict):
                            inp_name = inp_obj.get("name", "")
                            if inp_name:
                                clean_inputs[_clean_key(inp_name)] = (i, inp_obj)
                            inp_prop = inp_obj.get("property", "")
                            if inp_prop:
                                clean_inputs[_clean_key(inp_prop)] = (i, inp_obj)
                    n['_clean_inputs_map'] = clean_inputs
                n_type = str(n.get('type', ''))
                if n_type in ("Variables/Memory", "Memory"):
                    self._leaf_side_effect_nodes.append((n_id, n, n_type))
        self .all_generated_lines =[]
        if isinstance(source_metadata, SourceMetadata):
            self.source_metadata = source_metadata
        else:
            self.source_metadata = SourceMetadata.from_dict(
                {
                    "res_x": rx,
                    "res_y": ry,
                    "frame_dur": fd,
                    "video_x_correct_factor": video_x_correct_factor,
                    "default_audio_source": default_audio_source,
                },
                source_kind="generation",
            )
        self.rx = self.source_metadata.res_x
        self.ry = self.source_metadata.res_y
        self.fd = self.source_metadata.frame_dur_ms
        self.video_x_correct_factor = self.source_metadata.video_x_correct_factor
        self.default_audio_source = (
            default_audio_source
            or self.source_metadata.real_audio_file
            or self.source_metadata.real_video_file
            or (self.source_metadata.audio_file if not self.source_metadata.is_dummy_audio else "")
            or (self.source_metadata.video_file if not self.source_metadata.is_dummy_video else "")
        )
        self .is_cancelled =False 
        self ._cancel_check_counter =0 
        self .memory ={}
        self ._once_cache ={}
        self ._has_audio_nodes =any (
        'audio'in str (n .get ('type','')).lower ()or 
        'waveform'in str (n .get ('type','')).lower ()or 
        'modulador'in str (n .get ('type','')).lower ()
        for n in self .nodes .values ()
        )

    def remember (self ,key ,val ):
        """Store an arbitrary value in the persistent graph execution memory.

        Args:
            key: Unique key identifier.
            val: Value to store.

        Returns:
            The stored value.
        """
        self .memory [str (key )]=val 
        return val 

    def recall (self ,key ,default =""):
        """Retrieve a stored value from the persistent graph execution memory.

        Args:
            key: Unique key identifier to look up.
            default: Fallback value returned if the key is not found.

        Returns:
            Retrieved value or `default`.
        """
        return self .memory .get (str (key ),default )

    def _get_node_input_or_prop (self, node, props, port_name_or_aliases, context, default_val=""):
        """Resolves port or property values in O(1) time using pre-indexed port maps.

        Args:
            node: Node dictionary in the graph.
            props: Property dictionary of the node.
            port_name_or_aliases: Port name or sequence of alias names to query.
            context: Active execution dictionary.
            default_val: Fallback value returned if no input or property defines a value.

        Returns:
            Resolved string or object value.
        """
        if isinstance(port_name_or_aliases, str):
            aliases = [port_name_or_aliases]
        else:
            aliases = list(port_name_or_aliases)

        clean_inputs = node.get('_clean_inputs_map')
        if clean_inputs is None:
            clean_inputs = {}
            for i, inp_obj in enumerate(node.get("inputs", [])):
                if isinstance(inp_obj, dict):
                    inp_name = inp_obj.get("name", "")
                    if inp_name:
                        clean_inputs[_clean_key(inp_name)] = (i, inp_obj)
                    inp_prop = inp_obj.get("property", "")
                    if inp_prop:
                        clean_inputs[_clean_key(inp_prop)] = (i, inp_obj)
            node['_clean_inputs_map'] = clean_inputs

        for alias in aliases:
            clean_alias = _clean_key(alias)
            if clean_alias in clean_inputs:
                i, inp_obj = clean_inputs[clean_alias]
                val = self.get_input_value(node, i, context)
                if val != "":
                    return val
                if "value" in inp_obj and inp_obj["value"] is not None and str(inp_obj["value"]).strip() != "":
                    return _resolve_inline_input_value(inp_obj["value"], context, prop_name=clean_alias)
                widget_obj = inp_obj.get("widget", {})
                if isinstance(widget_obj, dict) and "value" in widget_obj and widget_obj["value"] is not None and str(widget_obj["value"]).strip() != "":
                    return _resolve_inline_input_value(widget_obj["value"], context, prop_name=clean_alias)

        for alias in aliases:
            clean_alias = _clean_key(alias)
            prop_val = _get_prop_value(props, clean_alias, "")
            if prop_val != "":
                return _resolve_inline_input_value(prop_val, context, prop_name=clean_alias)

        return str(default_val)

    def is_port_connected (self ,target_node ,input_index ):
        """Check whether a specific input port on a target node has an active incoming link.

        Args:
            target_node: Dictionary representing the node in the canvas graph.
            input_index: Zero-based integer index of the input port.

        Returns:
            `True` if connected via a cable link; otherwise `False`.
        """
        inputs =target_node .get ('inputs',[])
        if len (inputs )<=input_index :return False 
        inp =inputs [input_index ]
        if not inp or not isinstance (inp ,dict ):return False 
        return bool (inp .get ('link')is not None or (isinstance (inp .get ('links'),list )and len (inp .get ('links'))>0 ))

    def get_input_value (self ,target_node ,input_index ,context ):
        """Retrieve the evaluated value for an input port, checking links or inline properties.

        If the port is connected via a cable link, evaluates the upstream node; if disconnected,
        falls back to inline property values or default widget text, resolving preset shapes
        via `resolve_shape_value`.

        Args:
            target_node: Target node dictionary being evaluated.
            input_index: Zero-based integer index of the input port.
            context: Active execution dictionary containing line and particle state.

        Returns:
            Evaluated string or vector shape representation.
        """
        if not self .is_port_connected (target_node ,input_index ):
            inputs =target_node .get ('inputs',[])
            if input_index <len (inputs ):
                inp =inputs [input_index ]
                if inp and isinstance (inp ,dict ):
                    p_name =inp .get ('property')or inp .get ('name')
                    props =target_node .get ('properties',{})
                    if p_name :
                        val =_get_prop_value (props ,p_name ,default ="")
                        if val !="":
                            return _resolve_inline_input_value(val, context, prop_name=p_name)
                    if inp .get ('name'):
                        val =_get_prop_value (props ,inp .get ('name'),default ="")
                        if val !="":
                            return _resolve_inline_input_value(val, context, prop_name=inp.get('name'))
                    if 'value'in inp and inp ['value']is not None and str (inp ['value']).strip ()!="":
                        return _resolve_inline_input_value(str(inp['value']).strip(), context, prop_name=p_name or "") 
            return ""
        inputs =target_node .get ('inputs',[])
        if input_index <len (inputs ):
            inp =inputs [input_index ]
            if not inp or not isinstance (inp ,dict ):
                return ""
            link_ids =[]
            if isinstance (inp .get ('links'),list )and len (inp ['links'])>0 :
                link_ids =inp ['links']
            elif inp .get ('link')is not None :
                link_ids =[inp ['link']]

            results =[]
            for l_id in link_ids :
                link = self.links_by_id.get(l_id)
                if link :
                    val =self .evaluate_data_node (link [1 ],context ,output_slot_index =link [2 ])
                    if val is not None and str (val )!="":
                        results .append (str (val ))
            if len (results )>1 :
                return "".join (results )
            elif len (results )==1 :
                return results [0 ]
        return ""

    def get_named_input_or_prop(self, node, prop_name, default_slot_idx=None, default_val="", context=None):
        """Resolve an input value by property name, connection status, slot index, or inline property.

        Searches node inputs for matching names or bound properties. If connected, evaluates
        the upstream link; otherwise falls back to inline properties or default values.

        Args:
            node: Target node dictionary.
            prop_name: Name of the property or port to search.
            default_slot_idx: Optional fallback input slot index.
            default_val: Default value returned if the property cannot be found.
            context: Optional active execution dictionary.

        Returns:
            Resolved parameter value.
        """
        inputs = node.get('inputs', [])
        props = node.get('properties', {})
        p_clean = prop_name.lower().replace(":", "").replace(" ", "_").strip()

        for idx, inp in enumerate(inputs):
            if inp and isinstance(inp, dict):
                p_cand = (inp.get('property') or inp.get('name') or '').lower().replace(":", "").replace(" ", "_").strip()
                if p_cand == p_clean or p_cand == prop_name.lower():
                    if self.is_port_connected(node, idx):
                        val = self.get_input_value(node, idx, context)
                        if val != "" and val is not None:
                            return val
                    return _get_prop_value(props, prop_name, default_val)

        if default_slot_idx is not None and default_slot_idx < len(inputs):
            if self.is_port_connected(node, default_slot_idx):
                val = self.get_input_value(node, default_slot_idx, context)
                if val != "" and val is not None:
                    return val

        return _get_prop_value(props, prop_name, default_val)

    def bind_active_unit (self ,context ,unit ,is_noblank =True ,output_node =None ):
        """Bind the active subtitle unit to the execution context, computing spatial and temporal metrics.

        Calculates spatial coordinates (`x`, `y`, `left`, `center`, `right`, `top`, `middle`, `bottom`),
        dimensions (`width`, `height`), absolute and relative timeline markers (`st`, `et`, `dur`, `ini`),
        inter-unit adyacencies (`prev`, `next`, `is_first`, `is_last`), origin alignment according
        to `output_node`, and initialises proxy helpers (`ink`, `fx`).

        Args:
            context: Execution dictionary to populate and synchronise.
            unit: Active `PyxisUnit` or `PyxisLine` instance to bind.
            is_noblank: When `True`, assigns non-blank indices (`ci`, `cn`) to iteration counters.
            output_node: Optional reference to the terminal `System/Output` node for origin alignment.

        Returns:
            Mutated and synchronised context dictionary.
        """
        context ['active_unit']=unit 
        context ['source']=self .source_metadata 
        context ['default_audio_source']=self .default_audio_source 
        context ['video_x_correct_factor'] = getattr(self, 'video_x_correct_factor', context.get('video_x_correct_factor', 1.0))
        if unit :
            if not context .get ('syl'):
                context ['syl']=getattr (unit ,'syl',unit )
            if not context .get ('char')and hasattr (unit ,'char'):
                context ['char']=getattr (unit ,'char',None )
            if not context .get ('word')and hasattr (unit ,'word'):
                context ['word']=getattr (unit ,'word',None )

            if is_noblank :
                ci_val =int (getattr (unit ,'ci',getattr (unit ,'i',1 )))
                cn_val =int (getattr (unit ,'cn',getattr (unit ,'n',1 )))
                unit .i =ci_val 
                unit .n =cn_val 
                context ['i']=ci_val 
                context ['n']=cn_val 
                context ['fx_i']=ci_val 
                context ['fx_n']=cn_val 
            else :
                i_val =int (getattr (unit ,'i',1 ))
                n_val =int (getattr (unit ,'n',1 ))
                context ['i']=i_val 
                context ['n']=n_val 
                context ['fx_i']=i_val 
                context ['fx_n']=n_val 

            def _safe_float_val (v ,default =0.0 ):
                if v is None :
                    return float (default )
                try :
                    return float (v )
                except Exception :
                    return float (default )

            u_center =_safe_float_val (getattr (unit ,'center',0.0 ),0.0 )
            u_middle =_safe_float_val (getattr (unit ,'middle',0.0 ),0.0 )
            u_left =_safe_float_val (getattr (unit ,'left',u_center ),u_center )
            u_right =_safe_float_val (getattr (unit ,'right',u_center ),u_center )
            u_top =_safe_float_val (getattr (unit ,'top',u_middle ),u_middle )
            u_bottom =_safe_float_val (getattr (unit ,'bottom',u_middle ),u_middle )
            u_width =_safe_float_val (getattr (unit ,'width',max (0.0 ,u_right -u_left )),max (0.0 ,u_right -u_left ))
            u_height =_safe_float_val (getattr (unit ,'height',max (0.0 ,u_bottom -u_top )),max (0.0 ,u_bottom -u_top ))
            u_x =_safe_float_val (getattr (unit ,'x',u_center ),u_center )
            u_y =_safe_float_val (getattr (unit ,'y',u_middle ),u_middle )

            if output_node is None :
                output_node =context .get ('output_node')
                if output_node is None and hasattr (self ,'get_output_nodes'):
                    outs =self .get_output_nodes ()
                    if outs :
                        output_node =outs [0 ]

            origin_align =5 
            if output_node and isinstance (output_node ,dict ):
                props =output_node .get ('properties',{})
                try :
                    origin_align =int (props .get ('origin_align',5 ))
                    if origin_align <1 or origin_align >9 :
                        origin_align =5 
                except Exception :
                    origin_align =5 
            elif isinstance (context ,dict )and 'origin_align'in context :
                try :
                    origin_align =int (context .get ('origin_align',5 ))
                    if origin_align <1 or origin_align >9 :
                        origin_align =5 
                except Exception :
                    origin_align =5 

            context ['origin_align']=origin_align 
            if not context .get ('align_overridden'):
                context ['fx_align']=5 
                context ['align']=5 

            if origin_align in (7 ,4 ,1 ):
                final_x =u_left 
            elif origin_align in (9 ,6 ,3 ):
                final_x =u_right 
            else :
                final_x =u_center if u_center !=0.0 else u_x 

            if origin_align in (7 ,8 ,9 ):
                final_y =u_top 
            elif origin_align in (1 ,2 ,3 ):
                final_y =u_bottom 
            else :
                final_y =u_middle if u_middle !=0.0 else u_y 

            if not context .get ('pos_overridden'):
                context ['fx_pos_x']=round (final_x ,3 )
                context ['fx_pos_y']=round (final_y ,3 )
                context ['x']=final_x 
                context ['y']=final_y 
            context ['_base_unit_x']=float (final_x )
            context ['_base_unit_y']=float (final_y )

            context ['val_left']=round (u_left ,3 )
            context ['val_center']=round (u_center ,3 )
            context ['val_right']=round (u_right ,3 )
            context ['val_top']=round (u_top ,3 )
            context ['val_middle']=round (u_middle ,3 )
            context ['val_bottom']=round (u_bottom ,3 )
            context ['val_width']=round (u_width ,3 )
            context ['val_height']=round (u_height ,3 )
            context ['val_x']=round (final_x ,3 )
            context ['val_y']=round (final_y ,3 )

        line_obj = context.get('line')
        line_st = float(getattr(line_obj, 'start_time', 0.0)) if line_obj else 0.0
        line_et = float(getattr(line_obj, 'end_time', 0.0)) if line_obj else 0.0
        line_dur = max(0.0, line_et - line_st)
        context['line_start_time'] = line_st
        context['line_end_time'] = line_et
        context['line_dur'] = line_dur

        is_line_unit = (unit is line_obj) or (unit is None) or hasattr(unit, 'style_name')
        syl_obj = context.get('syl')
        char_obj = context.get('char')
        word_obj = context.get('word')

        if is_line_unit:
            unit_abs_st = line_st
            unit_abs_et = line_et
            unit_dur = line_dur
            unit_rel_st = line_st
            unit_rel_et = line_et
        elif char_obj and (unit is char_obj):
            syl_parent = getattr(char_obj, 'syl', None)
            s_st = float(getattr(syl_parent, 'start_time', 0.0)) if (syl_parent and hasattr(syl_parent, 'start_time')) else 0.0
            c_st = float(getattr(char_obj, 'start_time', 0.0))
            c_dur = float(getattr(char_obj, 'dur', getattr(char_obj, 'duration', 0.0)))
            c_et = float(getattr(char_obj, 'end_time', c_st + c_dur))
            unit_abs_st = line_st + s_st + c_st
            unit_abs_et = line_st + s_st + c_et
            unit_dur = c_dur
            unit_rel_st = c_st
            unit_rel_et = c_et
        elif word_obj and (unit is word_obj):
            w_st = float(getattr(word_obj, 'start_time', 0.0))
            w_dur = float(getattr(word_obj, 'dur', getattr(word_obj, 'duration', 0.0)))
            w_et = float(getattr(word_obj, 'end_time', w_st + w_dur))
            unit_abs_st = line_st + w_st
            unit_abs_et = line_st + w_et
            unit_dur = w_dur
            unit_rel_st = w_st
            unit_rel_et = w_et
        else:
            s_st = float(getattr(unit, 'start_time', 0.0)) if unit else 0.0
            s_dur = float(getattr(unit, 'dur', getattr(unit, 'duration', 0.0))) if unit else 0.0
            s_et = float(getattr(unit, 'end_time', s_st + s_dur)) if unit else 0.0
            unit_abs_st = line_st + s_st
            unit_abs_et = line_st + s_et
            unit_dur = s_dur
            unit_rel_st = s_st
            unit_rel_et = s_et

        context['unit_abs_start_time'] = unit_abs_st
        context['unit_abs_end_time'] = unit_abs_et
        eff_st = float(context.get('defvars_st', unit_abs_st)) if context.get('st_overridden') else unit_abs_st
        eff_et = float(context.get('defvars_et', unit_abs_et)) if context.get('et_overridden') else unit_abs_et
        eff_dur = max(0.0, eff_et - eff_st) if (context.get('st_overridden') or context.get('et_overridden')) else unit_dur
        context['fx_start_time'] = eff_st
        context['fx_end_time'] = eff_et
        context['fx_dur'] = eff_dur

        ini = line_st - eff_st
        context['ini'] = ini

        if isinstance(syl_obj, PyxisUnit):
            s_st = float(getattr(syl_obj, 'start_time', 0.0))
            s_dur = float(getattr(syl_obj, 'dur', getattr(syl_obj, 'duration', 0.0)))
            syl_obj.syl_start = round(ini + s_st, 3)
            syl_obj.syl_end = round(syl_obj.syl_start + s_dur, 3)
            syl_obj.syl_mid = round(syl_obj.syl_start + s_dur / 2.0, 3)
        elif not is_line_unit and isinstance(unit, PyxisUnit):
            s_st = float(getattr(unit, 'start_time', 0.0))
            s_dur = float(getattr(unit, 'dur', getattr(unit, 'duration', 0.0)))
            unit.syl_start = round(ini + s_st, 3)
            unit.syl_end = round(unit.syl_start + s_dur, 3)
            unit.syl_mid = round(unit.syl_start + s_dur / 2.0, 3)

        if isinstance(char_obj, PyxisUnit):
            syl_parent = getattr(char_obj, 'syl', None)
            s_st = float(getattr(syl_parent, 'start_time', 0.0)) if isinstance(syl_parent, PyxisUnit) else 0.0
            s_dur = float(getattr(syl_parent, 'dur', getattr(syl_parent, 'duration', 0.0))) if isinstance(syl_parent, PyxisUnit) else 0.0
            c_st = float(getattr(char_obj, 'start_time', 0.0))
            c_dur = float(getattr(char_obj, 'dur', getattr(char_obj, 'duration', 0.0)))
            char_obj.syl_start = round(ini + s_st, 3)
            char_obj.syl_end = round(char_obj.syl_start + s_dur, 3)
            char_obj.syl_mid = round(char_obj.syl_start + s_dur / 2.0, 3)
            char_obj.char_start = round(ini + s_st + c_st, 3)
            char_obj.char_end = round(char_obj.char_start + c_dur, 3)
            char_obj.char_mid = round(char_obj.char_start + c_dur / 2.0, 3)

        if isinstance(word_obj, PyxisUnit):
            w_st = float(getattr(word_obj, 'start_time', 0.0))
            w_dur = float(getattr(word_obj, 'dur', getattr(word_obj, 'duration', 0.0)))
            word_obj.word_start = round(ini + w_st, 3)
            word_obj.word_end = round(word_obj.word_start + w_dur, 3)
            word_obj.word_mid = round(word_obj.word_start + w_dur / 2.0, 3)

        context ['start_time']=eff_st 
        context ['end_time']=eff_et 
        context ['st']=eff_st 
        context ['et']=eff_et 
        context ['dur']=eff_dur 
        context ['duration']=eff_dur 
        context ['val_start']=unit_rel_st 
        context ['val_end']=unit_rel_et 
        context ['val_dur']=unit_dur 
        context ['val_mid']=round (unit_rel_st +(unit_dur /2.0 ),3 )
        context ['val_i']=context .get ('i',1 )
        context ['val_n']=context .get ('n',1 )
        prev_obj = getattr(unit, 'prev', None)
        next_obj = getattr(unit, 'next', None)
        context['prev'] = prev_obj
        context['next'] = next_obj
        i_curr = int(context.get('i', getattr(unit, 'i', 1)))
        n_curr = int(context.get('n', getattr(unit, 'n', 1)))
        context['is_first'] = (i_curr == 1) or (prev_obj is None)
        context['is_last'] = (i_curr == n_curr) or (next_obj is None)
        context['has_prev'] = (prev_obj is not None)
        context['has_next'] = (next_obj is not None)
        context ['syl_start_time']=float (getattr (getattr (unit ,'syl',unit ),'start_time',unit_rel_st ))
        context ['syl_end_time']=float (getattr (getattr (unit ,'syl',unit ),'end_time',unit_rel_et ))
        if not context .get ('align_overridden'):
            context ['fx_align']=5 
            context ['align']=5 
        if not context .get ('layer_overridden'):
            base_layer = int(getattr(line_obj, 'layer', 0)) if line_obj else 0
            context ['layer']=base_layer 
            context ['fx_layer']=base_layer 
        if 'line'in context and context ['line']:
            context ['l']=context ['line']
        from domain.models import InkNamespace
        context ['ink'] = InkNamespace(context)
        context ['fx']=FxContext (context )
        context ['engine']=self 
        context ['remember']=self .remember 
        context ['recall']=self .recall 
        self ._update_module_context (context )
        return context 

    def _update_module_context (self ,context ):
        """Calculate and update the normalised progress ratio (`module` and `m`) for sub-loops.

        Computes ratio in the range [0.0, 1.0] from iteration index `j` and total `maxj`.

        Args:
            context: Active execution dictionary containing `j` and `maxj`.

        Returns:
            Updated context dictionary with `module` and `m` keys.
        """
        j =float (context .get ('j',context .get ('fx_i',1 )))
        maxj =float (context .get ('maxj',context .get ('fx_n',1 )))

        module =round ((j -1.0 )/(maxj -1.0 ),4 )if maxj >1 else 0.0 
        context ['module']=module 
        context ['m']=module 
        return context 

    def _sync_output_timing_context(self, context, active_unit, st_num, et_num, line_st=None):
        """Synchronizes quantized effect timing aliases and unit-relative markers in context."""
        if context is None:
            return
        if line_st is None:
            line_obj = context.get('line') or getattr(active_unit, 'line', None)
            line_st = float(getattr(line_obj, 'start_time', 0.0)) if line_obj else 0.0

        st_f = float(st_num)
        et_f = float(et_num)
        eff_dur = max(0.0, et_f - st_f)

        context['fx_start_time'] = st_f
        context['fx_st'] = st_f
        context['effect_st'] = st_f
        context['start_time'] = st_f
        context['st'] = st_f
        context['val_start'] = st_f
        context['fx_end_time'] = et_f
        context['fx_et'] = et_f
        context['effect_et'] = et_f
        context['end_time'] = et_f
        context['et'] = et_f
        context['val_end'] = et_f
        context['fx_dur'] = eff_dur
        context['effect_dur'] = eff_dur
        context['dur'] = eff_dur
        context['duration'] = eff_dur
        context['val_dur'] = eff_dur
        if "fx" not in context or not isinstance(context["fx"], FxContext) or context["fx"]._ctx is not context:
            context["fx"] = FxContext(context)

        ini = line_st - st_f
        context['ini'] = ini

        syl_obj = context.get('syl')
        char_obj = context.get('char')
        word_obj = context.get('word')
        if isinstance(syl_obj, PyxisUnit):
            s_st = float(getattr(syl_obj, 'start_time', 0.0))
            s_dur = float(getattr(syl_obj, 'dur', getattr(syl_obj, 'duration', 0.0)))
            syl_obj.syl_start = round(ini + s_st, 3)
            syl_obj.syl_end = round(syl_obj.syl_start + s_dur, 3)
            syl_obj.syl_mid = round(syl_obj.syl_start + s_dur / 2.0, 3)
        elif isinstance(active_unit, PyxisUnit) and not hasattr(active_unit, 'style_name'):
            s_st = float(getattr(active_unit, 'start_time', 0.0))
            s_dur = float(getattr(active_unit, 'dur', getattr(active_unit, 'duration', 0.0)))
            active_unit.syl_start = round(ini + s_st, 3)
            active_unit.syl_end = round(active_unit.syl_start + s_dur, 3)
            active_unit.syl_mid = round(active_unit.syl_start + s_dur / 2.0, 3)
        if isinstance(char_obj, PyxisUnit):
            syl_parent = getattr(char_obj, 'syl', None)
            s_st = float(getattr(syl_parent, 'start_time', 0.0)) if isinstance(syl_parent, PyxisUnit) else 0.0
            s_dur = float(getattr(syl_parent, 'dur', getattr(syl_parent, 'duration', 0.0))) if isinstance(syl_parent, PyxisUnit) else 0.0
            c_st = float(getattr(char_obj, 'start_time', 0.0))
            c_dur = float(getattr(char_obj, 'dur', getattr(char_obj, 'duration', 0.0)))
            char_obj.syl_start = round(ini + s_st, 3)
            char_obj.syl_end = round(char_obj.syl_start + s_dur, 3)
            char_obj.syl_mid = round(char_obj.syl_start + s_dur / 2.0, 3)
            char_obj.char_start = round(ini + s_st + c_st, 3)
            char_obj.char_end = round(char_obj.char_start + c_dur, 3)
            char_obj.char_mid = round(char_obj.char_start + c_dur / 2.0, 3)
        if isinstance(word_obj, PyxisUnit):
            w_st = float(getattr(word_obj, 'start_time', 0.0))
            w_dur = float(getattr(word_obj, 'dur', getattr(word_obj, 'duration', 0.0)))
            word_obj.word_start = round(ini + w_st, 3)
            word_obj.word_end = round(word_obj.word_start + w_dur, 3)
            word_obj.word_mid = round(word_obj.word_start + w_dur / 2.0, 3)

    def _apply_defaults (self ,active_unit ,layer_raw ,st_raw ,et_raw ,tags_raw ,return_raw ,context =None ):
        """Apply final default values, positioning, and formatting rules to generated ASS line components.

        Resolves timing markers, layer, and alignment following the canonical 4-level precedence hierarchy
        (Level 1: Original Line/Unit < Level 2: Define Vars < Level 3: Return / Output ports < Level 4: Tags),
        validates shape outputs (injecting `\\p1` and neutral scale `\\fscx100\\fscy100`), synthesises `\\pos`
        and `\\org` coordinates according to canonical precedence rules, merges leading tags with port tags,
        and ensures valid ASS override block structure.

        Args:
            active_unit: Subtitle unit being rendered.
            layer_raw: Raw layer parameter or expression.
            st_raw: Raw start time parameter or expression.
            et_raw: Raw end time parameter or expression.
            tags_raw: Accumulated ASS tags string.
            return_raw: Text or vector shape drawing string.
            context: Active execution dictionary.

        Returns:
            Tuple of `(layer, start_time, end_time, merged_tags, final_text_or_drawing)`.
        """
        line_obj = context.get('line') if context else getattr(active_unit, 'line', None)
        line_st = float(getattr(line_obj, 'start_time', 0.0)) if line_obj else 0.0
        base_st = context.get('unit_abs_start_time', line_st + getattr(active_unit, 'start_time', 0)) if context else (line_st + getattr(active_unit, 'start_time', 0))
        base_et = context.get('unit_abs_end_time', line_st + getattr(active_unit, 'end_time', 0)) if context else (line_st + getattr(active_unit, 'end_time', 0))
        base_layer = 0

        default_layer = context.get('defvars_layer', base_layer) if (context and context.get('layer_overridden')) else base_layer
        default_st = context.get('defvars_st', base_st) if (context and context.get('st_overridden')) else base_st
        default_et = context.get('defvars_et', base_et) if (context and context.get('et_overridden')) else base_et

        layer = _to_int_or_default(layer_raw, default_layer, context=context)
        if context and (context.get('in_fbf_loop') or context.get('in_anim_loop') or context.get('anim_step_ms')) and 'st' in context:
            st = quantize_ass_ms(_to_int_or_default(context['st'], default_st, context=context))
        else:
            st = quantize_ass_ms(_to_int_or_default(st_raw, default_st, context=context))

        if context and (context.get('in_fbf_loop') or context.get('in_anim_loop') or context.get('anim_step_ms')) and 'et' in context:
            et = quantize_ass_ms(_to_int_or_default(context['et'], default_et, context=context))
        else:
            et = quantize_ass_ms(_to_int_or_default(et_raw, default_et, context=context))

        self._sync_output_timing_context(context, active_unit, st, et, line_st=line_st)

        tags_raw = "" if _is_empty_value(tags_raw) else str(tags_raw).strip()
        if tags_raw.startswith("{") and tags_raw.endswith("}") and tags_raw.find("}") == len(tags_raw) - 1:
            tags_raw = tags_raw[1:-1].strip()
        if tags_raw:
            try:
                from domain.string_evaluator import eval_string_template
                tags_raw = eval_string_template(tags_raw, context)
            except Exception:
                pass
            if tags_raw.startswith("{") and tags_raw.endswith("}") and tags_raw.find("}") == len(tags_raw) - 1:
                tags_raw = tags_raw[1:-1].strip()
        return_connected = bool(context and context.get('_return_port_connected'))
        return_node_is_shape = bool(context and context.get('_return_node_is_shape'))
        if not return_connected:
            return_raw = getattr(active_unit, 'text_stripped', '') if _is_empty_value(return_raw) else str(return_raw).strip()
        else:
            return_raw = "" if _is_empty_value(return_raw) else str(return_raw).strip()

        if return_raw and return_raw.startswith("[") and return_raw.endswith("]"):
            try:
                import json
                parsed_json = json.loads(return_raw)
                if isinstance(parsed_json, list):
                    return_raw = "".join(str(p) for p in parsed_json)
            except Exception:
                pass

        if return_raw and isinstance(return_raw, str) and return_raw.count("m 0 0 m 0 100") > 2:
            from domain.nodes.text_nodes import merge_move_text_wrappers
            return_raw = merge_move_text_wrappers(return_raw, context=context)

        leading_tags_list = []
        while return_raw and str(return_raw).lstrip().startswith("{"):
            ret_s = str(return_raw).lstrip()
            close_brace = ret_s.find("}")
            if close_brace == -1:
                break
            leading_tags_list.append(ret_s[1:close_brace])
            return_raw = ret_s[close_brace + 1:]

        while return_raw and (str(return_raw).lstrip().startswith(r"\clip") or str(return_raw).lstrip().startswith(r"\iclip")):
            m_clip = re.match(r'^\s*(\\i?clip\([^)]*\))\s*', str(return_raw))
            if m_clip:
                leading_tags_list.append(m_clip.group(1))
                return_raw = str(return_raw)[m_clip.end():]
            else:
                break

        if leading_tags_list:
            combined_leading = "".join(leading_tags_list)
            tags_raw = merge_ass_tags(return_tags_str=combined_leading, port_tags_str=tags_raw, context=context)

        if not return_connected and not return_raw and active_unit:
            return_raw = getattr(active_unit, 'text_stripped', getattr(active_unit, 'text', ''))

        mt_text_mode = bool(context and context.get("_move_text_wrapped") and not context.get("_move_text_is_shape"))
        tags_for_p_check = re.sub(r"\\p1\}m\s+0\s+0\s+m\s+100\s+100\s*\{\\p0", "", tags_raw) if "m 0 0 m 100 100" in tags_raw else tags_raw
        is_shape_output = False if mt_text_mode else bool(
            (return_raw and (str(return_raw).lstrip().startswith(('m ', 'c ', 'l ', 'b ', 's ', 'p ')) or re.search(r'\bm\s+-?\d+', str(return_raw))))
            or (return_node_is_shape and return_connected)
            or bool(re.search(r'\\p[1-9]', tags_for_p_check))
        )

        if is_shape_output:
            tail_str = tags_raw[:-1] if tags_raw.endswith('}') else tags_raw
            last_block = tail_str.rsplit('{', 1)[-1] if '{' in tail_str else tail_str
            p_matches = re.findall(r'\\p(\d+)', last_block)
            if not (p_matches and int(p_matches[-1]) > 0):
                tags_raw += r"\p1"

            # Canonical 4-level hierarchy for shape scaling:
            # [Level 1]: If not a shape -> inherits from style (nothing injected).
            # [Level 2]: ASS style (\fscx and \fscy from Style.ScaleX / Style.ScaleY).
            # [Level 3]: Neutral default for shapes (\fscx100\fscy100) to neutralise style scaling.
            # [Level 4]: Explicit tag provided by user in Tags/Return (highest priority, not overwritten).
            if not re.search(r'\\fscx', tags_raw):
                tags_raw = r"\fscx100" + tags_raw
            if not re.search(r'\\fscy', tags_raw):
                tags_raw = r"\fscy100" + tags_raw

        ctx = context if isinstance(context, dict) else {}
        origin_align = 5
        try:
            origin_align = int(ctx.get('origin_align', 5))
            if origin_align < 1 or origin_align > 9:
                origin_align = 5
        except Exception:
            origin_align = 5

        # Canonical 4-level precedence for \an alignment:
        # [Level 1]: Default ASS alignment (5).
        # [Level 2]: Define Vars override (align / fx.align / an).
        # [Level 3]: Return override (context['fx_align'] / context['align'] or leading {\an<N>} in Return).
        # [Level 4]: Explicit \an<N> tag in Output.Tags (merged above via merge_ass_tags, highest priority).
        if not _AN_RE.search(tags_raw):
            eff_align = 5
            try:
                raw_align = ctx.get('fx_align', ctx.get('align', ctx.get('defvars_align', 5))) if ctx.get('align_overridden') else ctx.get('fx_align', ctx.get('align', 5))
                eff_align = int(round(float(raw_align)))
                if eff_align < 1 or eff_align > 9:
                    eff_align = 5
            except Exception:
                eff_align = 5
            tags_raw = f"\\an{eff_align}" + tags_raw

        tags_raw = re.sub(r'\\{2,}', r'\\', tags_raw)

        u_left = float(ctx.get('val_left', getattr(active_unit, 'left', getattr(active_unit, 'center', 0.0)) if active_unit else 0.0))
        u_center = float(ctx.get('val_center', getattr(active_unit, 'center', 0.0) if active_unit else 0.0))
        u_right = float(ctx.get('val_right', getattr(active_unit, 'right', getattr(active_unit, 'center', 0.0)) if active_unit else 0.0))
        u_top = float(ctx.get('val_top', getattr(active_unit, 'top', getattr(active_unit, 'middle', 0.0)) if active_unit else 0.0))
        u_middle = float(ctx.get('val_middle', getattr(active_unit, 'middle', 0.0) if active_unit else 0.0))
        u_bottom = float(ctx.get('val_bottom', getattr(active_unit, 'bottom', getattr(active_unit, 'middle', 0.0)) if active_unit else 0.0))

        if origin_align in (7, 4, 1):
            default_orig_x = u_left
        elif origin_align in (9, 6, 3):
            default_orig_x = u_right
        else:
            default_orig_x = u_center

        if origin_align in (7, 8, 9):
            default_orig_y = u_top
        elif origin_align in (1, 2, 3):
            default_orig_y = u_bottom
        else:
            default_orig_y = u_middle

        def _fmt_coord(v):
            try:
                fv = float(v)
                return f"{fv:.2f}".rstrip('0').rstrip('.') if (fv % 1 != 0) else f"{int(fv)}"
            except Exception:
                return str(v)

        preserve_tags = ctx.get('preserve_tags', True) if ctx else True

        # Canonical precedence rule for \pos / \move:
        # 1. If tags_raw already contains \pos or \move, it strictly prevails (original line pos/move is ignored).
        # 2. Else if Return/context brings pos_overridden, inject Return position.
        # 3. Else if the original line had \move, synthesize relative \move for the active unit.
        # 4. Else, synthesize relative \pos for the active unit (default_orig_x, default_orig_y).
        if not re.search(r'\\pos\([^)]*\)', tags_raw) and not re.search(r'\\move\([^)]*\)', tags_raw):
            if ctx.get('pos_overridden'):
                pos_x = ctx.get('pos_x', ctx.get('x', default_orig_x))
                pos_y = ctx.get('pos_y', ctx.get('y', default_orig_y))
                tags_raw += f"\\pos({_fmt_coord(pos_x)},{_fmt_coord(pos_y)})"
            elif line_obj and getattr(line_obj, 'has_move', False):
                if preserve_tags:
                    from domain.ass_kinetics import remap_unit_move
                    l_x = float(getattr(line_obj, 'x', getattr(line_obj, 'center', default_orig_x)))
                    l_y = float(getattr(line_obj, 'y', getattr(line_obj, 'middle', default_orig_y)))
                    l_st = float(getattr(line_obj, 'start_time', 0.0))
                    l_et = float(getattr(line_obj, 'end_time', 0.0))
                    mv_x1 = getattr(line_obj, 'move_x1', l_x)
                    mv_y1 = getattr(line_obj, 'move_y1', l_y)
                    mv_x2 = getattr(line_obj, 'move_x2', l_x)
                    mv_y2 = getattr(line_obj, 'move_y2', l_y)
                    mv_t1 = getattr(line_obj, 'move_t1', None)
                    mv_t2 = getattr(line_obj, 'move_t2', None)
                    applied, move_or_pos_tag = remap_unit_move(
                        mv_x1, mv_y1, mv_x2, mv_y2, mv_t1, mv_t2,
                        orig_st=l_st, orig_et=l_et, fx_st=st, fx_et=et,
                        default_orig_x=default_orig_x, default_orig_y=default_orig_y,
                        line_x=l_x, line_y=l_y
                    )
                    tags_raw += move_or_pos_tag
                else:
                    l_x = float(getattr(line_obj, 'x', getattr(line_obj, 'center', default_orig_x)))
                    l_y = float(getattr(line_obj, 'y', getattr(line_obj, 'middle', default_orig_y)))
                    delta_x = default_orig_x - l_x
                    delta_y = default_orig_y - l_y
                    u_x1 = float(getattr(line_obj, 'move_x1', l_x)) + delta_x
                    u_y1 = float(getattr(line_obj, 'move_y1', l_y)) + delta_y
                    u_x2 = float(getattr(line_obj, 'move_x2', l_x)) + delta_x
                    u_y2 = float(getattr(line_obj, 'move_y2', l_y)) + delta_y
                    t1 = getattr(line_obj, 'move_t1', None)
                    t2 = getattr(line_obj, 'move_t2', None)
                    if t1 is not None and t2 is not None:
                        tags_raw += f"\\move({_fmt_coord(u_x1)},{_fmt_coord(u_y1)},{_fmt_coord(u_x2)},{_fmt_coord(u_y2)},{t1},{t2})"
                    else:
                        tags_raw += f"\\move({_fmt_coord(u_x1)},{_fmt_coord(u_y1)},{_fmt_coord(u_x2)},{_fmt_coord(u_y2)})"
            else:
                pos_x = default_orig_x
                pos_y = default_orig_y
                tags_raw += f"\\pos({_fmt_coord(pos_x)},{_fmt_coord(pos_y)})"

        # Canonical precedence rule for \org:
        # 1. If tags_raw already contains \org, it strictly prevails (original line org is ignored).
        # 2. Else if Return/context brings has_org == True, inject Return \org.
        # 3. Else if the original line had \org, synthesize relative \org for the active unit (Option A: relative offset).
        # 4. Else, do not inject any \org.
        if not re.search(r'\\org\([^)]*\)', tags_raw):
            if ctx.get('has_org'):
                org_x = ctx.get('org_x', ctx.get('x', default_orig_x))
                org_y = ctx.get('org_y', ctx.get('y', default_orig_y))
                tags_raw += f"\\org({_fmt_coord(org_x)},{_fmt_coord(org_y)})"
            elif line_obj and getattr(line_obj, 'has_org', False):
                l_x = float(getattr(line_obj, 'x', getattr(line_obj, 'center', default_orig_x)))
                l_y = float(getattr(line_obj, 'y', getattr(line_obj, 'middle', default_orig_y)))
                l_org_x = float(getattr(line_obj, 'org_x', l_x))
                l_org_y = float(getattr(line_obj, 'org_y', l_y))
                delta_ox = l_org_x - l_x
                delta_oy = l_org_y - l_y
                u_org_x = default_orig_x + delta_ox
                u_org_y = default_orig_y + delta_oy
                tags_raw += f"\\org({_fmt_coord(u_org_x)},{_fmt_coord(u_org_y)})"

        if preserve_tags and active_unit:
            from domain.ass_kinetics import resolve_preserved_tags
            is_shape_ret = False if (ctx.get('_move_text_wrapped') and not ctx.get('_move_text_is_shape')) else bool(ctx.get('_return_node_is_shape') or (return_raw and str(return_raw).startswith(('m ', 'c ', 'l ', 'b ', 's ', 'p '))))
            l_st = float(getattr(line_obj, 'start_time', 0.0)) if line_obj else 0.0
            l_et = float(getattr(line_obj, 'end_time', 0.0)) if line_obj else 0.0
            preserved_str = resolve_preserved_tags(
                active_unit, orig_st=l_st, orig_et=l_et, fx_st=st, fx_et=et, is_shape_output=is_shape_ret
            )
            if preserved_str:
                tags_raw = merge_ass_tags(return_tags_str="", port_tags_str=f"{preserved_str}{tags_raw}", context=ctx)
            else:
                tags_raw = merge_ass_tags(return_tags_str="", port_tags_str=tags_raw, context=ctx)
        else:
            tags_raw = merge_ass_tags(return_tags_str="", port_tags_str=tags_raw, context=ctx)

        if tags_raw and (ctx.get("_move_tag_pivot") or "m 0 0 m 100 100" in tags_raw):
            from domain.engine.ass_tags import (
                apply_move_tag_bias_to_pos_move,
                merge_move_tag_wrappers,
                reorder_move_tag_pivot_tags,
            )
            # Capture the user's intended alignment before Move by Tags' forced \an7 overwrites it.
            # Strip one \an7 token (even if merge_ass_tags separated \an7 and \q2).
            tags_no_pivot_an = re.sub(r"\\an7(?![0-9])", "", tags_raw, count=1)
            explicit_an = re.findall(r"\\an([1-9])", tags_no_pivot_an)
            if explicit_an:
                intended_align = int(explicit_an[-1])
            else:
                try:
                    raw_int_an = (
                        ctx.get("fx_align", ctx.get("align", ctx.get("defvars_align", origin_align)))
                        if ctx.get("align_overridden")
                        else ctx.get("fx_align", ctx.get("align", origin_align))
                    )
                    intended_align = int(round(float(raw_int_an)))
                    if intended_align < 1 or intended_align > 9:
                        intended_align = origin_align
                except Exception:
                    intended_align = origin_align

            align_dx = 0.0
            if intended_align in (8, 5, 2):
                align_dx = u_left - u_center
            elif intended_align in (9, 6, 3):
                align_dx = u_left - u_right

            align_dy = 0.0
            if intended_align in (4, 5, 6):
                align_dy = u_top - u_middle
            elif intended_align in (1, 2, 3):
                align_dy = u_top - u_bottom

            if tags_raw.count("m 0 0 m 100 100") >= 2:
                tags_raw = merge_move_tag_wrappers(tags_raw, context=ctx)
            tags_raw = reorder_move_tag_pivot_tags(tags_raw)
            bias = ctx.get("_move_tag_bias")
            bx = float(bias[0]) if isinstance(bias, (list, tuple)) and len(bias) == 2 else 0.0
            by = float(bias[1]) if isinstance(bias, (list, tuple)) and len(bias) == 2 else 0.0
            tags_raw = apply_move_tag_bias_to_pos_move(tags_raw, bx + align_dx, by + align_dy)

        if tags_raw and tags_raw.count(r"\1a&HFF&\3a&HFF&\ko0") >= 2:
            from domain.engine.ass_tags import merge_shadtrick_blocks
            tags_raw = merge_shadtrick_blocks(tags_raw, context=ctx)

        return layer, st, et, tags_raw, return_raw 

    def trace_loop_chain (self ,output_node ):
        """Trace the loop execution pipeline upstream from the terminal output node.

        Walks backwards along cable connections from `output_node` to identify the loop hierarchy:
        `Loops/Main Loop` (base unit: syl, char, word, line), `Loops/MaxLoop` (sub-loops and fbf),
        `Variables/Define Vars`, and `System/Script Code`.

        Args:
            output_node: Terminal `System/Output` node dictionary.

        Returns:
            Ordered list of loop stage dictionaries from outer root to inner terminal.
        """
        chain =[]
        current_node =output_node 
        input_port_index =0 
        visited =set ()

        while current_node and current_node ['id']not in visited :
            visited .add (current_node ['id'])
            if not self .is_port_connected (current_node ,input_port_index ):
                found_idx =None 
                for idx ,inp in enumerate (current_node .get ('inputs',[])):
                    if self .is_port_connected (current_node ,idx ):
                        found_idx =idx 
                        break 
                if found_idx is not None :
                    input_port_index =found_idx 
                else :
                    break 

            inputs =current_node .get ('inputs',[])
            if input_port_index >=len (inputs ):
                break 
            link_id =inputs [input_port_index ].get ('link')
            link =next ((l for l in self .links if l [0 ]==link_id ),None )
            if not link :
                break 

            origin_node =self .nodes .get (link [1 ])
            if not origin_node :
                break 
            node_type =origin_node .get ('type','')
            props =origin_node .get ('properties',{})

            if node_type in ["Loops/Main Loop","Main Loop"]:
                chain.append({
                    'type': 'base',
                    'val': props.get('iterator', props.get('base_unit', 'syl')),
                    'noblank': props.get('blank_mode', props.get('noblank', '')),
                    'preserve_tags': props.get('preserve_tags', True)
                })
                break 
            elif node_type in ["Loops/MaxLoop","MaxLoop"]:
                chain .append ({
                'type':'maxloop',
                'node':origin_node ,
                'mode':props .get ('mode','normal'),
                'val':props .get ('iterations','1'),
                'step_ms':props .get ('step_ms','41.7'),
                'start_time':props .get ('start_time',''),
                'end_time':props .get ('end_time',''),
                'var_name':props .get ('var_name','j')
                })
                current_node =origin_node 
                input_port_index =0 
            elif node_type in ["Variables/Define Vars","Define Vars"]:
                chain .append ({'type':'set_vars','val':props .get ('variables',''),'node':origin_node,'id':origin_node .get ('id',0)})
                current_node =origin_node 
                input_port_index =0 
            elif node_type in ["System/Script Code","Script Code"]:
                chain .append ({'type':'code_script','node':origin_node })
                current_node =origin_node 
                input_port_index =0 
            else :
                current_node =origin_node 
                input_port_index =0 

        res_chain =list (reversed (chain ))
        has_base =any (c .get ('type')=='base'for c in res_chain )
        if not has_base :
            res_chain .insert (0 ,{'type':'base','val':'syl'})

        return res_chain 

    def _apply_set_vars_to_context(self, vars_str, context, active_unit=None, node_id=None):
        """Execute multi-line variable definitions and assign results into the context dictionary."""
        if node_id and isinstance(context, dict):
            had_prev = "_active_node_id" in context
            prev_node_id = context.get("_active_node_id")
            context["_active_node_id"] = node_id
            try:
                return _apply_set_vars_to_context_helper(vars_str, context, active_unit)
            finally:
                if had_prev:
                    context["_active_node_id"] = prev_node_id
                else:
                    context.pop("_active_node_id", None)
        return _apply_set_vars_to_context_helper(vars_str, context, active_unit)

    def _reapply_active_set_vars(self, context, active_unit=None, subloop_only=False, parent_has_j=True):
        """Re-apply active Define Vars blocks stored as ``(node_id, vars_str)`` tuples."""
        if not isinstance(context, dict):
            return
        active_vars = context.get("_active_set_vars")
        if not active_vars:
            return
        for defvars_node_id, v_str in active_vars:
            if subloop_only and not _is_defvars_subloop_sensitive(v_str, parent_has_j=parent_has_j):
                continue
            self._apply_set_vars_to_context(v_str, context, active_unit, node_id=defvars_node_id)

    def evaluate_data_node (self ,node_id ,context ,output_slot_index =0 ):
        """Evaluate a data node with optional performance profiling telemetry.

        Args:
            node_id: Unique integer identifier of the node in the canvas graph.
            context: Active execution dictionary.
            output_slot_index: Zero-based integer index of the output slot to extract.

        Returns:
            Evaluated data result (scalar, string, list, or shape).
        """
        is_dict_ctx = isinstance(context, dict)
        had_prev = is_dict_ctx and ("_active_node_id" in context)
        prev_node_id = context.get("_active_node_id") if had_prev else None
        if is_dict_ctx:
            context["_active_node_id"] = node_id
        try:
            if _PROFILER_ENABLED:
                _t0 = time.perf_counter()
                res = self._evaluate_data_node_body(node_id, context, output_slot_index)
                _dur = time.perf_counter() - _t0
                try:
                    from infrastructure.pyxis_profiler import PyxisProfiler
                    prof = PyxisProfiler.get_active()
                    if prof:
                        prof.record_node_eval(node_id, self.nodes[node_id].get('type', ''), _dur)
                except Exception:
                    pass
                return res
            return self._evaluate_data_node_body(node_id, context, output_slot_index)
        finally:
            if is_dict_ctx:
                if had_prev:
                    context["_active_node_id"] = prev_node_id
                else:
                    context.pop("_active_node_id", None)

    def _evaluate_data_node_body(self, node_id, context, output_slot_index=0):
        """Dispatch canonical data node evaluation via Strategy/Registry lookup."""
        node = self.nodes[node_id]
        node_type = node["type"]
        props = node.get("properties", {})
        if "/" in node_type:
            category, name = node_type.rsplit("/", 1)
        else:
            category, name = "", node_type

        handler = default_node_registry.resolve(node_type)
        if handler is not None:
            return handler(self, node_id, node, props, context, output_slot_index)

        if node_type in NODE_REGISTRY:
            return evaluate_registered_custom_node(
                self, node_type, category, name, node, props, context, output_slot_index
            )

        return ""

    def _update_progress(self, progress_tracker, progress_callback):
        """Calculates real-time ASS generation progress and notifies the UI callback.

        Telemetry and Throttling Strategy:
            - If audio processing nodes are detected, reserves 0-25% for audio analysis
              and scales per-unit line generation across 25-89%. Otherwise, generation
              spans 5-89%.
            - Reserves the 89-100% bracket for subsequent libass preview rendering and
              IPC payload serialization.
            - Employs dual time/delta throttling: updates are throttled to a minimum of
              20 ms intervals or a 1% progress delta (or every 25 generated lines) to
              avoid saturating the PyWebView/IPC socket channel.
            - Computes real-time throughput metrics (lines generated per second).

        Args:
            progress_tracker: Mutable dictionary tracking current unit index, total units,
                start timestamp, and last reported percentage/time.
            progress_callback: Callable accepting a telemetry payload dictionary.
        """
        if not progress_tracker or not callable(progress_callback):
            return
        progress_tracker['current'] += 1
        curr = progress_tracker['current']
        total = max(1, progress_tracker.get('total', 1))
        est_lines = int(progress_tracker.get('estimated_lines', 0) or 0)

        has_audio = getattr(self, '_has_audio_nodes', False)
        base_min_pct = 25 if has_audio else 5
        current_lines = len(self.all_generated_lines)
        if est_lines > total:
            pct = min(89, base_min_pct + int((current_lines / est_lines) * (89 - base_min_pct)))
        else:
            pct = min(89, base_min_pct + int((curr / total) * (89 - base_min_pct)))

        now = time.time()
        last_pct = progress_tracker.get('last_pct', 0)
        last_time = progress_tracker.get('last_time', 0.0)
        t_start = progress_tracker.get('start_time')
        if not t_start:
            progress_tracker['start_time'] = now
            t_start = now
        if (pct > last_pct and (now - last_time >= 0.02 or pct - last_pct >= 1)) or (now - last_time >= 0.05) or (current_lines > 0 and current_lines % 25 == 0) or total <= 30:
            progress_tracker['last_pct'] = pct
            progress_tracker['last_time'] = now
            elapsed = max(0.001, now - t_start)
            speed = int(current_lines / elapsed) if elapsed > 0.05 else 0
            progress_callback({
                "percent": max(base_min_pct, pct),
                "lines_generated": current_lines,
                "total_units": total,
                "current_unit": curr,
                "speed": speed,
                "phase": f"Generating... {current_lines:,} lines ({speed} l/s)" if speed > 0 else f"Generating... {current_lines:,} lines"
            })

    # -------------------------------------------------------------------------
    # Canonical Sub-Loop Generator Specifications
    # -------------------------------------------------------------------------
    # Maps registered generator node types (canonical and legacy aliases) to their
    # respective iteration variables ('i'), maximum/count variables ('n'), and
    # probe count keys ('count_keys') queried during probe execution.
    # -------------------------------------------------------------------------
    _SUBLOOP_GENERATOR_SPECS = {
        "Shape/Slicer":             {"i": ("s_i", "slice_i"),          "n": ("s_n", "s_max", "slice_n", "slice_max"),                  "count_keys": ("slicer_loop_count", "s_n")},
        "Slicer":                   {"i": ("s_i", "slice_i"),          "n": ("s_n", "s_max", "slice_n", "slice_max"),                  "count_keys": ("slicer_loop_count", "s_n")},
        "Shape/Union & Divide":     {"i": ("d_i", "divide_i"),         "n": ("d_n", "d_max", "divide_n", "divide_max"),                "count_keys": ("divide_loop_count", "d_n")},
        "Union & Divide":           {"i": ("d_i", "divide_i"),         "n": ("d_n", "d_max", "divide_n", "divide_max"),                "count_keys": ("divide_loop_count", "d_n")},
        "Shape/Concentric Borders": {"i": ("b_i", "ring_i"),           "n": ("b_n", "b_max", "ring_n", "ring_max"),                    "count_keys": ("cb_loop_count", "b_n")},
        "Concentric Borders":       {"i": ("b_i", "ring_i"),           "n": ("b_n", "b_max", "ring_n", "ring_max"),                    "count_keys": ("cb_loop_count", "b_n")},
        "Shape/Array":              {"i": ("a_i", "array_i"),          "n": ("a_n", "a_max", "array_n", "array_max"),                  "count_keys": ("sa_loop_count", "a_n")},
        "Array":                    {"i": ("a_i", "array_i"),          "n": ("a_n", "a_max", "array_n", "array_max"),                  "count_keys": ("sa_loop_count", "a_n")},
        "Shape/Multi":              {"i": ("m_i", "multi_i"),          "n": ("m_n", "m_max", "multi_n", "multi_max"),                  "count_keys": ("multi_loop_count", "m_n")},
        "Multi":                    {"i": ("m_i", "multi_i"),          "n": ("m_n", "m_max", "multi_n", "multi_max"),                  "count_keys": ("multi_loop_count", "m_n")},
        "Functions/Particles":      {"i": ("p_i", "particle_i", "tp_i", "text_p_i"), "n": ("p_n", "p_max", "particle_n", "particle_max", "tp_n", "tp_max", "text_p_n", "text_p_max"), "count_keys": ("tp_loop_count", "p_n")},
        "Particles":                {"i": ("p_i", "particle_i", "tp_i", "text_p_i"), "n": ("p_n", "p_max", "particle_n", "particle_max", "tp_n", "tp_max", "text_p_n", "text_p_max"), "count_keys": ("tp_loop_count", "p_n")},
        "Functions/IMG to pixels":  {"i": ("ip_i",),                   "n": ("ip_n", "ip_max", "total_pixels"),                        "count_keys": ("img_loop_count", "ip_n", "total_pixels")},
        "Functions/IMG to Pixels":  {"i": ("ip_i",),                   "n": ("ip_n", "ip_max", "total_pixels"),                        "count_keys": ("img_loop_count", "ip_n", "total_pixels")},
        "IMG to pixels":            {"i": ("ip_i",),                   "n": ("ip_n", "ip_max", "total_pixels"),                        "count_keys": ("img_loop_count", "ip_n", "total_pixels")},
        "IMG to Pixels":            {"i": ("ip_i",),                   "n": ("ip_n", "ip_max", "total_pixels"),                        "count_keys": ("img_loop_count", "ip_n", "total_pixels")},
        "Functions/Clip Gradient":  {"i": ("c_i", "clip_i"),           "n": ("c_n", "c_max", "clip_n", "clip_max"),                    "count_keys": ("cg_loop_count", "c_n")},
        "Shape/Clip Gradient":      {"i": ("c_i", "clip_i"),           "n": ("c_n", "c_max", "clip_n", "clip_max"),                    "count_keys": ("cg_loop_count", "c_n")},
        "Clip Gradient":            {"i": ("c_i", "clip_i"),           "n": ("c_n", "c_max", "clip_n", "clip_max"),                    "count_keys": ("cg_loop_count", "c_n")},
        "Functions/Animation":      {"i": ("an_i",),                   "n": ("an_n", "an_max"),                                         "count_keys": ("an_loop_count", "an_n")},
        "Animation":                {"i": ("an_i",),                   "n": ("an_n", "an_max"),                                         "count_keys": ("an_loop_count", "an_n")},
    }

    def _trace_generator_pipeline(self, output_node, context=None):
        """Traces connected sub-loop generator nodes in topological post-order.

        Traverses the upstream DAG backwards starting from the Output sink node:
            1. Output.Return (port 5) -> stage='return' (upstream geometry/shape generation)
            2. Output.Tags (port 4)   -> stage='tags'   (styling, transforms and clip generators)
            3. Output.Meta (ports 1..3: Layer, StartTime, EndTime) -> stage='meta'

        Dynamic Conditional Pruning:
            If a runtime `context` is provided, dynamically evaluates condition expressions
            on branching nodes (e.g. Basics/Only, Functions/Conditioner). Dead branches
            are pruned on-the-fly, ensuring dormant sub-loop generators are omitted from
            the recursive execution pipeline to prevent catastrophic performance degradation.

        Args:
            output_node: Dictionary representing the 'Output' sink node.
            context: Optional FxContext dictionary containing resolved unit variables.

        Returns:
            List of tuples: [(node_id, node_obj, node_type, stage), ...] ordered topologically
            from outermost generator (root) to innermost generator (leaf).
        """
        visited = set()
        pipeline = []
        links_by_id = {l[0]: l for l in self.links if isinstance(l, (list, tuple)) and len(l) >= 2}

        from domain.nodes.tag_nodes import eval_condition_bool

        _subloop_var_re = re.compile(
            r'\b(?:p_i|p_n|p_max|p_x|p_y|tp_i|tp_n|tp_max|tp_x|tp_y|'
            r'ip_i|ip_n|ip_max|ip_x|ip_y|s_i|s_n|s_max|s_x|s_y|'
            r'd_i|d_n|d_max|d_x|d_y|a_i|a_n|a_max|a_x|a_y|'
            r'm_i|m_n|m_max|b_i|b_n|b_max|c_i|c_n|c_max|an_i|an_n|an_max|'
            r'bu_i|bu_n|max_bu|particle_i|text_p_i|img_p_i|slice_i|divide_i|array_i|ring_i)\b|'
            r'\bfx\.(?:pos_x|pos_y|x|y)\b'
        )

        def _dfs(node_id, stage, coming_from_slot=None):
            if node_id is None or node_id in visited:
                return
            visited.add(node_id)
            node_obj = self.nodes.get(node_id)
            if not node_obj:
                return

            ntype = str(node_obj.get("type", "")).strip()
            inputs = node_obj.get("inputs", [])
            inputs_to_traverse = []

            # Dynamic conditional pruning for branching selector and conditioner nodes
            if context is not None and ntype == "Basics/Only":
                props = node_obj.get("properties", {})
                cond_raw = _get_prop_value(props, "condition", "True")
                modo = str(_get_prop_value(props, "mode", "select")).lower().strip()
                inputs_len = len(inputs) if isinstance(inputs, list) else 1
                outputs_len = len(node_obj.get("outputs", [])) if isinstance(node_obj.get("outputs"), list) else 1
                is_selector = (modo == "select") or (inputs_len >= 2 and outputs_len <= 1)

                # If condition references per-particle / subloop generator vars, do not
                # prematurely prune upstream generators before entering their subloop.
                if _subloop_var_re.search(str(cond_raw or "")):
                    inputs_to_traverse = inputs
                else:
                    try:
                        is_true = eval_condition_bool(cond_raw, context)
                    except Exception:
                        is_true = True

                    if is_selector:
                        # In selector mode, only traverse the chosen active input branch
                        active_inp_idx = 0 if is_true else 1
                        if active_inp_idx < len(inputs):
                            inputs_to_traverse = [inputs[active_inp_idx]]
                    else:
                        # In split/filter mode, check if the edge originates from the active output slot
                        active_slot = 0 if is_true else 1
                        if coming_from_slot is None or coming_from_slot == active_slot:
                            if len(inputs) > 0:
                                inputs_to_traverse = [inputs[0]]
            elif context is not None and ntype == "Functions/Conditioner":
                props = node_obj.get("properties", {})
                cond_raw = self.get_input_value(node_obj, 0, context)
                if cond_raw == "":
                    cond_raw = _get_prop_value(props, "condition", "True")
                try:
                    is_true = eval_condition_bool(cond_raw, context)
                except Exception:
                    is_true = True
                active_inp_idx = 1 if is_true else 2
                if active_inp_idx < len(inputs):
                    inputs_to_traverse = [inputs[active_inp_idx]]
            else:
                inputs_to_traverse = inputs

            # Recurse through connected input links
            for inp in inputs_to_traverse:
                link_id = inp.get("link") if isinstance(inp, dict) else None
                if link_id is not None:
                    link_obj = links_by_id.get(link_id)
                    if link_obj:
                        _dfs(link_obj[1], stage, coming_from_slot=link_obj[2])

            # Append generator node to pipeline in post-order
            if ntype in self._SUBLOOP_GENERATOR_SPECS:
                pipeline.append((node_id, node_obj, ntype, stage))

        # Trace backwards from Output sink ports: Return (5) first, then Tags (4), then Meta (1..3)
        inputs = output_node.get("inputs", [])
        for port_idx, stage_name in ((5, "return"), (4, "tags"), (2, "meta"), (3, "meta"), (1, "meta")):
            if len(inputs) > port_idx and isinstance(inputs[port_idx], dict):
                lid = inputs[port_idx].get("link")
                if lid is not None:
                    lobj = links_by_id.get(lid)
                    if lobj:
                        _dfs(lobj[1], stage_name, coming_from_slot=lobj[2])

        return pipeline

    def _resolve_return_stage_for_tags(self, context, output_node, active_unit):
        """Evaluates Output.Return (port 5) once for the active geometry leaf.

        Downstream 'tags' stage generators (such as Clip Gradient) require the active
        piece/particle geometry in context['return_raw'] and its anchor coordinates
        in context['pos_x']/['pos_y'] to calculate relative bounding boxes and clip tags.

        Responsibilities:
            1. Applies active user variables ('_active_set_vars') into the context.
            2. Detects if port 5 is connected or using inline text fallback.
            3. Detects if the source is a vector drawing/shape vs standard text.
            4. Caches 'return_raw' and flags '_return_stage_resolved' = True.
            5. Auto-detects explicit '\\an<N>' alignment tags from Output.Tags (port 4)
               to ensure shape anchors match ASS rendering geometry.

        Args:
            context: Mutable execution context dictionary.
            output_node: The 'Output' sink node.
            active_unit: The PyxisUnit currently being processed.
        """
        if context.get("_return_stage_resolved"):
            return
        if not context.get("_set_vars_applied"):
            self._reapply_active_set_vars(context, active_unit)

        is_ret_conn = self.is_port_connected(output_node, 5)
        context["_return_port_connected"] = is_ret_conn
        if is_ret_conn:
            inp_5 = output_node.get("inputs", [])[5] if len(output_node.get("inputs", [])) > 5 else None
            link_id = inp_5.get("link") if isinstance(inp_5, dict) else None
            link_obj = self.links_by_id.get(link_id) if link_id is not None else None
            src_node = self.nodes.get(link_obj[1]) if link_obj else None
            src_type = str(src_node.get("type", "")).lower() if src_node else ""
            context["_return_node_is_shape"] = any(
                kw in src_type for kw in ["shape", "stroke", "walker", "slicer", "border", "drawing", "particle", "pixel", "curva", "bezier", "animation"]
            )
            retorno_leaf = self.get_input_value(output_node, 5, context)
        else:
            context["_return_node_is_shape"] = False
            inline_ret = self.get_input_value(output_node, 5, context)
            retorno_leaf = inline_ret if not _is_empty_value(inline_ret) else getattr(active_unit, "text_stripped", "")

        context["return_raw"] = retorno_leaf
        context["_return_stage_resolved"] = True

        if "an" not in context:
            an_probe_ctx = context.copy()
            an_probe_ctx["fx"] = FxContext(an_probe_ctx)
            tags_probe = self.get_input_value(output_node, 4, an_probe_ctx)
            if tags_probe:
                m_an = re.findall(r"\\an([1-9])", str(tags_probe))
                if m_an:
                    context["an"] = int(m_an[-1])


    def _log_early_abort_conservative(self, output_id, node_id, node_type, reason):
        """Emit a deduplicated console diagnostic when early-abort resolves conservatively.

        Args:
            output_id: ID of the target System/Output node.
            node_id: ID of the intervening node that caused uncertainty.
            node_type: Canonical type name of the intervening node.
            reason: Short English technical explanation of why early-abort could not prove emptiness/zero.
        """
        if not hasattr(self, "_early_abort_logged") or self._early_abort_logged is None:
            self._early_abort_logged = set()
        key = (output_id, node_id, reason)
        if key in self._early_abort_logged:
            return
        self._early_abort_logged.add(key)
        print(f"[Pyxis EarlyAbort] Conservative fallback on Output #{output_id}: node #{node_id} ({node_type}) - {reason}")

    def _eval_maxloop_count_if_invariant(self, ml_item, context, output_id, line_only=False, forbidden_vars=None):
        """Evaluate a MaxLoop node's iteration count if it is provably invariant to inner loops.

        Args:
            ml_item: Loop chain dictionary with ``type == 'maxloop'``.
            context: Current execution context dictionary.
            output_id: Target System/Output node ID for diagnostic logging.
            line_only: When True, only line-level expressions may be evaluated.
            forbidden_vars: Optional set of variable names not yet bound in ``context``.

        Returns:
            Optional[int]: Non-negative iteration count if provably invariant, or ``None`` if uncertain.
        """
        modo = str(ml_item.get("modo", ml_item.get("mode", "Normal"))).strip().lower()
        is_fbf = ("fbf" in modo) or ("frame" in modo)
        ml_node = ml_item.get("node")
        ml_id = ml_node.get("id", ml_item.get("id", 0)) if isinstance(ml_node, dict) else ml_item.get("id", 0)
        subtitle_vars = context.get("_subtitle_line_vars") if isinstance(context, dict) else None

        if is_fbf:
            if line_only:
                line_obj = context.get("line") if isinstance(context, dict) else None
                if line_obj is None:
                    return None
                if isinstance(ml_node, dict) and (self.is_port_connected(ml_node, 1) or self.is_port_connected(ml_node, 2)):
                    self._log_early_abort_conservative(output_id, ml_id, "Loops/MaxLoop", "FBF start/end ports wired dynamically in line preflight")
                    return None
                raw_st = str(ml_item.get("start_time") or "").strip()
                raw_et = str(ml_item.get("end_time") or "").strip()
                if raw_st.lower() in ("start_time", "st", "") and raw_et.lower() in ("end_time", "et", ""):
                    dur = float(getattr(line_obj, "end_time", 0.0)) - float(getattr(line_obj, "start_time", 0.0))
                    return 0 if dur <= 0 else None
            return None

        raw_val = ml_item.get("val")
        if isinstance(ml_node, dict) and self.is_port_connected(ml_node, 1):
            inputs = ml_node.get("inputs", [])
            lid = inputs[1].get("link") if len(inputs) > 1 and isinstance(inputs[1], dict) else None
            lobj = self.links_by_id.get(lid) if lid is not None else None
            src_node = self.nodes.get(lobj[1]) if lobj else None
            if not src_node:
                return 0
            src_id = src_node.get("id", 0)
            src_type = str(src_node.get("type", "")).strip()
            src_props = src_node.get("properties", {}) or {}
            if src_type in ("Basics/Number", "Basics/String"):
                raw_val = src_props.get("value", "")
                if _is_empty_value(raw_val) or not str(raw_val).strip():
                    return 0
            elif src_type == "Basics/Only":
                cond_raw = _get_prop_value(src_props, "condition", "True")
                ok_inv, reason = _is_expr_line_invariant(cond_raw, subtitle_vars) if line_only else _is_expr_invariant_to_vars(cond_raw, forbidden_vars)
                if not ok_inv:
                    if not line_only or "AST" in reason or "unresolved" in reason:
                        self._log_early_abort_conservative(output_id, src_id, src_type, f"MaxLoop condition uncertain ({reason})")
                    return None
                try:
                    from domain.nodes.tag_nodes import eval_condition_bool
                    is_true = eval_condition_bool(cond_raw, context)
                except Exception as exc:
                    self._log_early_abort_conservative(output_id, src_id, src_type, f"MaxLoop condition evaluation failed ({exc})")
                    return None
                src_inputs = src_node.get("inputs", [])
                active_idx = 0 if is_true else 1
                branch_lid = src_inputs[active_idx].get("link") if active_idx < len(src_inputs) and isinstance(src_inputs[active_idx], dict) else None
                if branch_lid is None:
                    return 0
                branch_lobj = self.links_by_id.get(branch_lid)
                branch_node = self.nodes.get(branch_lobj[1]) if branch_lobj else None
                if not branch_node:
                    return 0
                b_type = str(branch_node.get("type", "")).strip()
                if b_type in ("Basics/Number", "Basics/String"):
                    raw_val = (branch_node.get("properties", {}) or {}).get("value", "")
                    if _is_empty_value(raw_val) or not str(raw_val).strip():
                        return 0
                else:
                    self._log_early_abort_conservative(output_id, branch_node.get("id", 0), b_type, "unsupported node feeding MaxLoop via Only")
                    return None
            else:
                self._log_early_abort_conservative(output_id, src_id, src_type, "unsupported node wired to MaxLoop iterations")
                return None

        raw_str = str(raw_val if raw_val is not None else "").strip()
        if not raw_str:
            return None
        ok_inv, reason = _is_expr_line_invariant(raw_str, subtitle_vars) if line_only else _is_expr_invariant_to_vars(raw_str, forbidden_vars)
        if not ok_inv:
            if not line_only or "AST" in reason:
                self._log_early_abort_conservative(output_id, ml_id, "Loops/MaxLoop", f"iterations expression uncertain ({reason})")
            return None
        try:
            return int(float(_eval_num_expr(raw_str, context, 1)))
        except Exception as exc:
            self._log_early_abort_conservative(output_id, ml_id, "Loops/MaxLoop", f"iterations evaluation failed ({exc})")
            return None

    def _is_return_known_empty(self, output_node, context, line_only=False, active_unit=None):
        """Determine conservatively whether Output.Return (port 5) is guaranteed to resolve empty/whitespace.

        Inspects Output.Return through conditional selector nodes (``Basics/Only``,
        ``Functions/Conditioner``) and static literal nodes (``Basics/String``, ``Basics/Number``).
        Logs a deduplicated conservative fallback notice when an unknown/uncertain node or
        evaluation error prevents static resolution.

        Args:
            output_node: Target ``System/Output`` node dictionary.
            context: Active execution context dictionary.
            line_only: When True, only evaluates line-invariant conditions.
            active_unit: Optional active PyxisUnit when ``line_only=False``.

        Returns:
            bool: ``True`` only when Output.Return is proven empty/whitespace; ``False`` otherwise.
        """
        out_id = output_node.get("id", 0)
        from domain.nodes.tag_nodes import eval_condition_bool
        subtitle_vars = context.get("_subtitle_line_vars") if isinstance(context, dict) else None
        is_ret_conn = self.is_port_connected(output_node, 5)

        if not is_ret_conn:
            if line_only:
                return False
            inline_ret = self.get_input_value(output_node, 5, context)
            if not _is_empty_value(inline_ret):
                return not str(inline_ret).strip()
            unit_txt = getattr(active_unit, "text_stripped", "") if active_unit is not None else ""
            return not str(unit_txt or "").strip()

        inputs = output_node.get("inputs", [])
        inp_5 = inputs[5] if len(inputs) > 5 and isinstance(inputs[5], dict) else None
        lid = inp_5.get("link") if inp_5 else None
        lobj = self.links_by_id.get(lid) if lid is not None else None
        if not lobj:
            return True

        visited = set()

        def _check_node(node_id, coming_from_slot=None):
            if node_id in visited:
                return False
            visited.add(node_id)
            node_obj = self.nodes.get(node_id)
            if not node_obj:
                return True
            ntype = str(node_obj.get("type", "")).strip()
            props = node_obj.get("properties", {}) or {}
            n_inputs = node_obj.get("inputs", [])

            if ntype == "Basics/Only":
                cond_raw = _get_prop_value(props, "condition", "True")
                # Defer subloop-dependent conditions until inside the upstream generator.
                if re.search(
                    r'\b(?:p_i|p_n|p_max|p_x|p_y|tp_i|tp_n|tp_max|tp_x|tp_y|'
                    r'ip_i|ip_n|ip_max|ip_x|ip_y|s_i|s_n|s_max|s_x|s_y|'
                    r'd_i|d_n|d_max|d_x|d_y|a_i|a_n|a_max|a_x|a_y|'
                    r'm_i|m_n|m_max|b_i|b_n|b_max|c_i|c_n|c_max|an_i|an_n|an_max|'
                    r'bu_i|bu_n|max_bu|particle_i|text_p_i|img_p_i|slice_i|divide_i|array_i|ring_i)\b|'
                    r'\bfx\.(?:pos_x|pos_y|x|y)\b',
                    str(cond_raw or ""),
                ):
                    return False
                if line_only:
                    ok_inv, reason = _is_expr_line_invariant(cond_raw, subtitle_vars)
                    if not ok_inv:
                        if "AST" in reason:
                            self._log_early_abort_conservative(out_id, node_id, ntype, f"Return condition uncertain ({reason})")
                        return False
                try:
                    is_true = eval_condition_bool(cond_raw, context)
                except Exception as exc:
                    self._log_early_abort_conservative(out_id, node_id, ntype, f"Return condition evaluation failed ({exc})")
                    return False

                mode = str(_get_prop_value(props, "mode", "select")).lower().strip()
                outputs_len = len(node_obj.get("outputs", [])) if isinstance(node_obj.get("outputs"), list) else 1
                is_selector = (mode == "select") or (len(n_inputs) >= 2 and outputs_len <= 1)
                if is_selector:
                    active_idx = 0 if is_true else 1
                    b_lid = n_inputs[active_idx].get("link") if active_idx < len(n_inputs) and isinstance(n_inputs[active_idx], dict) else None
                    if b_lid is None:
                        return True
                    b_lobj = self.links_by_id.get(b_lid)
                    return _check_node(b_lobj[1], coming_from_slot=b_lobj[2]) if b_lobj else True
                else:
                    active_slot = 0 if is_true else 1
                    if coming_from_slot is not None and coming_from_slot != active_slot:
                        return True
                    b_lid = n_inputs[0].get("link") if len(n_inputs) > 0 and isinstance(n_inputs[0], dict) else None
                    if b_lid is None:
                        return True
                    b_lobj = self.links_by_id.get(b_lid)
                    return _check_node(b_lobj[1], coming_from_slot=b_lobj[2]) if b_lobj else True

            if ntype == "Functions/Conditioner":
                if self.is_port_connected(node_obj, 0):
                    if line_only:
                        c_lid = n_inputs[0].get("link") if len(n_inputs) > 0 and isinstance(n_inputs[0], dict) else None
                        c_lobj = self.links_by_id.get(c_lid) if c_lid is not None else None
                        c_node = self.nodes.get(c_lobj[1]) if c_lobj else None
                        c_id = c_node.get("id", node_id) if c_node else node_id
                        c_type = str(c_node.get("type", ntype)) if c_node else ntype
                        self._log_early_abort_conservative(out_id, c_id, c_type, "Conditioner condition port wired dynamically in line preflight")
                        return False
                    cond_raw = self.get_input_value(node_obj, 0, context)
                else:
                    cond_raw = _get_prop_value(props, "condition", "True")
                    if line_only:
                        ok_inv, reason = _is_expr_line_invariant(cond_raw, subtitle_vars)
                        if not ok_inv:
                            if "AST" in reason:
                                self._log_early_abort_conservative(out_id, node_id, ntype, f"Conditioner condition uncertain ({reason})")
                            return False
                try:
                    is_true = eval_condition_bool(cond_raw, context)
                except Exception as exc:
                    self._log_early_abort_conservative(out_id, node_id, ntype, f"Conditioner evaluation failed ({exc})")
                    return False
                active_idx = 1 if is_true else 2
                prop_key = "if_true" if is_true else "if_false"
                b_lid = n_inputs[active_idx].get("link") if active_idx < len(n_inputs) and isinstance(n_inputs[active_idx], dict) else None
                if b_lid is not None:
                    b_lobj = self.links_by_id.get(b_lid)
                    return _check_node(b_lobj[1], coming_from_slot=b_lobj[2]) if b_lobj else True
                inline_branch = props.get(prop_key, "")
                return _is_empty_value(inline_branch) or not str(inline_branch).strip()

            if ntype in ("Basics/String", "Basics/Number"):
                raw_val = props.get("value", "")
                return _is_empty_value(raw_val) or not str(raw_val).strip()

            if ntype in ("System/Script Code", "Basics/Once"):
                self._log_early_abort_conservative(out_id, node_id, ntype, "dynamic/stateful node in Return path requires full evaluation")
                return False

            if any(ntype.startswith(pfx) for pfx in ("Shape/", "Functions/", "Basics/", "Variables/", "Time/", "Audio/")):
                return False

            self._log_early_abort_conservative(out_id, node_id, ntype, "unrecognized node type in Return path")
            return False

        return _check_node(lobj[1], coming_from_slot=lobj[2])

    def _should_abort_line_preflight(self, out_node, loop_chain, line_ctx):
        """Return True if an entire line can be safely aborted for ``out_node`` before entering loops.

        Aborts when:
            1. Any line-invariant ``MaxLoop`` in ``loop_chain`` (top-level or nested) evaluates to ``<= 0``.
            2. ``Output.Return`` is proven empty/whitespace at line level (e.g. ``Only`` in ``False``).

        Args:
            out_node: Target ``System/Output`` node dictionary.
            loop_chain: Loop chain list returned by ``trace_loop_chain(out_node)``.
            line_ctx: Minimal line-level context dictionary.

        Returns:
            bool: ``True`` if the line should be skipped completely, ``False`` otherwise.
        """
        out_id = out_node.get("id", 0)
        for item in loop_chain:
            if item.get("type") == "maxloop":
                cnt = self._eval_maxloop_count_if_invariant(item, line_ctx, out_id, line_only=True)
                if cnt is not None and cnt <= 0:
                    return True
        if self._is_return_known_empty(out_node, line_ctx, line_only=True):
            return True
        return False

    def _has_zero_maxloop_ahead(self, rest_chain, context, output_id):
        """Check whether any upcoming nested MaxLoop in ``rest_chain`` is already guaranteed to run 0 times.

        Tracks variables introduced by intervening loop steps so only MaxLoops independent
        of unbound inner variables are evaluated early.

        Args:
            rest_chain: Remaining loop chain steps below the current step.
            context: Active execution context dictionary.
            output_id: Target ``System/Output`` node ID for conservative fallback logging.

        Returns:
            bool: ``True`` if an upcoming nested MaxLoop is provably ``<= 0``, ``False`` otherwise.
        """
        forbidden = set()
        for item in rest_chain:
            itype = item.get("type")
            if itype == "maxloop":
                cnt = self._eval_maxloop_count_if_invariant(
                    item, context, output_id, line_only=False, forbidden_vars=forbidden
                )
                if cnt is not None and cnt <= 0:
                    return True
                vname = str(item.get("var_name") or "j").strip() or "j"
                forbidden.update({vname, vname + "_max", "j", "maxj", "fx_i", "fx_n"})
                modo = str(item.get("modo", item.get("mode", "Normal"))).strip().lower()
                if "fbf" in modo or "frame" in modo:
                    forbidden.update({"st", "et", "start_time", "end_time", "frame_dur", "fd", "fx_start_time", "fx_end_time", "fx_dur"})
            elif itype == "base":
                forbidden.update({"syl", "char", "word", "i", "n", "is_first", "is_last", "has_prev", "has_next"})
            elif itype == "set_vars":
                vars_str = str(item.get("val") or "")
                parsed_stmts = _get_parsed_defvars_statements(vars_str)
                for is_assign, _k, targets, _val_e, _val_s in parsed_stmts:
                    if is_assign and targets:
                        forbidden.update(targets)
                    else:
                        return False
            elif itype == "code_script":
                node_obj = item.get("node") or {}
                if any(r.get("type") == "maxloop" for r in rest_chain[rest_chain.index(item) + 1:]):
                    self._log_early_abort_conservative(
                        output_id, node_obj.get("id", 0), str(node_obj.get("type", "System/Script Code")),
                        "Script Code precedes nested MaxLoop; deferring loop-count evaluation"
                    )
                return False
        return False


    def _execute_subloops_recursive(
        self, pipeline, idx, context, output_node, active_unit,
        layer_in, st_in, et_in, check_cancel, progress_tracker, progress_callback
    ):
        """Recursively executes topologically ordered sub-loop generators and multiplies unit emissions.

        Recursive Execution Architecture:
            - Traverses the generator pipeline established by `_trace_generator_pipeline`.
            - Base Case: When `idx >= len(pipeline)`, invokes `_emit_output_leaf` to assemble
              and append the concrete ASS dialogue line for the current multi-dimensional iteration.
            - Pre-Resolution: Ensures the 'return' stage geometry is pre-evaluated via
              `_resolve_return_stage_for_tags` before evaluating any downstream 'tags' generators.
            - Explicit Variable Protection: Skips automatic sub-looping if iterator variables
              are already bound explicitly by user loop nodes (`_explicit_loop_vars`).
            - Probe Execution: Performs a test evaluation with iterator=1 to query the total
              iteration count (`count_keys`) from the generator's probe context.
            - Iteration Ingestion: Spawns recursive sub-branches from 1 to `gen_n`:
                * Binds iterator (`spec['i']`) and boundary (`spec['n']`) variables.
                * Special animation sequencer handling: dynamically computes frame timing windows
                  (`st`, `et`, `frame_dur`, `fd`) when `anim_step_ms` is active.
                * Binds universal loop variables (`j`, `maxj`, `fx_i`, `fx_n`) and refreshes `FxContext`.
                * Applies runtime user variable assignments (`_apply_set_vars_to_context`).

        Args:
            pipeline: List of tuples `[(node_id, node_obj, node_type, stage), ...]` from `_trace_generator_pipeline`.
            idx: Current recursion depth index into `pipeline`.
            context: Execution context dictionary containing state and active unit references.
            output_node: The 'Output' sink node dictionary.
            active_unit: The PyxisUnit currently being processed.
            layer_in: Default fallback ASS layer integer.
            st_in: Default fallback start time (ms).
            et_in: Default fallback end time (ms).
            check_cancel: Optional callable returning True if processing should be cancelled.
            progress_tracker: Dictionary tracking unit progress and batch counters.
            progress_callback: Optional callable for telemetry progress dispatch.
        """
        if self.is_cancelled:
            return
        if idx >= len(pipeline):
            self._emit_output_leaf(
                context, output_node, active_unit, layer_in, st_in, et_in,
                check_cancel, progress_tracker, progress_callback
            )
            return

        gen_id, gen_node, gen_type, stage = pipeline[idx]
        spec = self._SUBLOOP_GENERATOR_SPECS[gen_type]

        # Ensure return stage geometry is pre-evaluated for downstream tags generators
        if stage != "return" and not context.get("_return_stage_resolved"):
            self._resolve_return_stage_for_tags(context, output_node, active_unit)

        # Skip sub-looping if iterator variables are bound explicitly by external loop nodes
        explicit_vars = context.get("_explicit_loop_vars") or set()
        if any(ik in explicit_vars for ik in spec["i"]):
            self._execute_subloops_recursive(
                pipeline, idx + 1, context, output_node, active_unit,
                layer_in, st_in, et_in, check_cancel, progress_tracker, progress_callback
            )
            return

        # If an animation timeline is already actively looping in context, parallel Animation nodes
        # execute in lockstep across the same frames (an_i) rather than nesting multiplicatively.
        if gen_type in ("Functions/Animation", "Animation") and context.get("_active_animation_loop"):
            self._execute_subloops_recursive(
                pipeline, idx + 1, context, output_node, active_unit,
                layer_in, st_in, et_in, check_cancel, progress_tracker, progress_callback
            )
            return

        # Execute probe pass to ascertain dynamic iteration count (gen_n)
        probe_ctx = context.copy()
        probe_ctx[f"_gen_idx_{gen_id}"] = 1
        for ik in spec["i"]:
            probe_ctx[ik] = 1
        probe_ctx["fx"] = FxContext(probe_ctx)

        self.evaluate_data_node(gen_id, probe_ctx, 0)

        gen_n = 1
        for ck in spec["count_keys"]:
            val_c = probe_ctx.get(ck)
            if val_c is not None:
                try:
                    gen_n = int(val_c)
                    break
                except Exception:
                    pass
        gen_n = max(1, gen_n)
        anim_step = probe_ctx.get("anim_step_ms") if gen_type in ("Functions/Animation", "Animation") else None

        # Iterate across the sub-loop range and branch recursively
        for gen_j in range(1, gen_n + 1):
            if self.is_cancelled:
                break
            iter_ctx = context.copy()
            if gen_type in ("Functions/Animation", "Animation"):
                iter_ctx["_active_animation_loop"] = True
            iter_ctx[f"_gen_idx_{gen_id}"] = gen_j
            for ik in spec["i"]:
                iter_ctx[ik] = gen_j
            for nk in spec["n"]:
                iter_ctx[nk] = gen_n

            # Frame-by-frame animation sequencer timing calculations
            if gen_type in ("Functions/Animation", "Animation"):
                num_f = max(1, int(probe_ctx.get("an_n", gen_n)))
                cur_f = ((gen_j - 1) % num_f) + 1
                iter_ctx["an_i"] = cur_f
                iter_ctx["an_n"] = num_f
                iter_ctx["an_max"] = num_f
                if anim_step:
                    base_st = float(probe_ctx.get("anim_base_st", context.get("start_time", getattr(active_unit, "start_time", 0.0))))
                    frame_st = base_st + (gen_j - 1) * anim_step
                    frame_et = frame_st + anim_step
                    iter_ctx["st"] = frame_st
                    iter_ctx["et"] = frame_et
                    iter_ctx["start_time"] = frame_st
                    iter_ctx["end_time"] = frame_et
                    iter_ctx["frame_start_time"] = frame_st
                    iter_ctx["frame_end_time"] = frame_et
                    iter_ctx["frame_dur"] = anim_step
                    iter_ctx["fd"] = anim_step
                    iter_ctx["fx_start_time"] = frame_st
                    iter_ctx["fx_end_time"] = frame_et
                    iter_ctx["fx_dur"] = anim_step
                    iter_ctx["anim_step_ms"] = anim_step

            if gen_type not in ("Functions/Animation", "Animation"):
                if "j" not in context:
                    iter_ctx["j"] = gen_j
                    iter_ctx["maxj"] = gen_n
                iter_ctx["fx_i"] = gen_j
                iter_ctx["fx_n"] = gen_n
            iter_ctx["fx"] = FxContext(iter_ctx)

            self._reapply_active_set_vars(
                iter_ctx,
                active_unit,
                subloop_only=True,
                parent_has_j=("j" in context),
            )
            iter_ctx["_set_vars_applied"] = True

            self._execute_subloops_recursive(
                pipeline, idx + 1, iter_ctx, output_node, active_unit,
                layer_in, st_in, et_in, check_cancel, progress_tracker, progress_callback
            )

    def _emit_output_leaf(
        self, context, output_node, active_unit, layer_in, st_in, et_in,
        check_cancel, progress_tracker, progress_callback
    ):
        """Terminal leaf emitter: evaluates Output ports, resolves tags/templates, and records the ASS line.

        Processing Pipeline:
            1. Variable Refresh & Side-Effect Evaluation:
               - Re-evaluates active user variables (`_active_set_vars`).
               - Executes persistent side-effect nodes: `Variables/Memory` (in 'remember' mode).
            2. Timing & Layer Resolution:
               - Evaluates Layer (port 1), StartTime (port 2), and EndTime (port 3).
               - Prioritises frame-by-frame timing when in animation/fbf loops (`anim_step_ms`).
               - Synchronises timing aliases (`fx_start_time`, `fx_end_time`, `fx_dur`, `st`, `et`, `dur`, `ini`).
               - Adjusts syllabic, character, and word relative boundaries (`syl_start`, `syl_end`,
                 `char_start`, `word_start`) relative to line start and timing offset `ini`.
            3. Return Stage (Geometry / Text) Resolution:
               - Evaluates Return (port 5), distinguishing vector shapes from plain dialogue text.
               - Discards empty or whitespace-only lines.
            4. Tags & Queues Evaluation:
               - Auto-detects explicit `\\an<N>` alignment tags in `Output.Tags` if absent from context.
               - Evaluates Tags (port 4) and merges script/loop tags (`merge_ass_tags`).
               - Resolves Queue ID (port 6 / properties) and Queue Order (port 7 / properties).
               - Applies defaults via `_apply_defaults(...)` and validates non-empty visual content.
            5. String Template Evaluation & Line Assembly:
               - Resolves macro expressions and dark tags in tags via `eval_string_template`.
               - Evaluates inline ASS tag blocks or isolated ternaries in return text.
               - Constructs complete ASS text: `{evaluated_tags}{evaluated_ret}`.
            6. Emission, IPC Batching & Telemetry:
               - Appends assembled dictionary to `self.all_generated_lines`.
               - Increments local batch counter; updates `shared_line_counter` atomically every 25 lines
                 and triggers `_update_progress`.
               - Checks cancellation flags periodically (every 10 lines).

        Args:
            context: Mutable execution context dictionary.
            output_node: The 'Output' sink node.
            active_unit: The PyxisUnit currently being processed.
            layer_in: Default fallback ASS layer integer.
            st_in: Default fallback start time (ms).
            et_in: Default fallback end time (ms).
            check_cancel: Optional callable returning True if processing should be cancelled.
            progress_tracker: Dictionary tracking unit progress and batch counters.
            progress_callback: Optional callable for telemetry progress dispatch.
        """
        props = output_node.get("properties", {})

        if not context.get("_set_vars_applied"):
            self._reapply_active_set_vars(context, active_unit)

        # Execute persistent memory side-effect nodes per leaf
        for n_id, n_obj, node_type in self._leaf_side_effect_nodes:
            if node_type in ["Variables/Memory", "Memory"]:
                mode = str(n_obj.get("properties", {}).get("mode", "")).strip().lower()
                if "remember" in mode:
                    self.evaluate_data_node(n_id, context)

        # 1. Resolve Layer, Start Time, and End Time within active leaf context
        # Hierarchy: Level 1 (Original Line/Unit) < Level 2 (Define Vars) < Level 3 (Return / Output ports) < Level 4 (Tags)
        line_obj = context.get('line') if context else getattr(active_unit, 'line', None)
        line_st = float(getattr(line_obj, 'start_time', 0.0)) if line_obj else 0.0
        base_st = context.get('unit_abs_start_time', line_st + getattr(active_unit, 'start_time', 0)) if context else (line_st + getattr(active_unit, 'start_time', 0))
        base_et = context.get('unit_abs_end_time', line_st + getattr(active_unit, 'end_time', 0)) if context else (line_st + getattr(active_unit, 'end_time', 0))
        base_layer = 0

        default_layer = context.get('defvars_layer', base_layer) if (context and context.get('layer_overridden')) else base_layer
        default_st = context.get('defvars_st', base_st) if (context and context.get('st_overridden')) else base_st
        default_et = context.get('defvars_et', base_et) if (context and context.get('et_overridden')) else base_et

        layer_val = self.get_input_value(output_node, 1, context)
        if _is_empty_value(layer_val):
            layer_val = layer_in if not _is_empty_value(layer_in) else default_layer

        st_val = self.get_input_value(output_node, 2, context)
        if _is_empty_value(st_val):
            st_val = st_in

        if context and (context.get('in_fbf_loop') or context.get('in_anim_loop') or context.get('anim_step_ms')) and 'st' in context:
            st_num = quantize_ass_ms(_to_int_or_default(context['st'], default_st, context=context))
        else:
            st_num = quantize_ass_ms(_to_int_or_default(st_val, default_st, context=context))

        # Populate fx_start_time / st before evaluating End Time so expressions like fx.start_time + N see the active unit's snapped start
        st_f = float(st_num)
        context['fx_start_time'] = st_f
        context['fx_st'] = st_f
        context['effect_st'] = st_f
        context['start_time'] = st_f
        context['st'] = st_f
        context['val_start'] = st_f
        if "fx" not in context or not isinstance(context["fx"], FxContext) or context["fx"]._ctx is not context:
            context["fx"] = FxContext(context)

        et_val = self.get_input_value(output_node, 3, context)
        if _is_empty_value(et_val):
            et_val = et_in

        if context and (context.get('in_fbf_loop') or context.get('in_anim_loop') or context.get('anim_step_ms')) and 'et' in context:
            et_num = quantize_ass_ms(_to_int_or_default(context['et'], default_et, context=context))
        else:
            et_num = quantize_ass_ms(_to_int_or_default(et_val, default_et, context=context))

        self._sync_output_timing_context(context, active_unit, st_num, et_num, line_st=line_st)

        from domain.ass_kinetics import set_active_fx_window, reset_active_fx_window
        _fx_tok = set_active_fx_window(st_num, et_num)
        try:
            # 2. Evaluate Return Stage (Geometry / Vector Shapes / Plain Text)
            pre_ret_st = float(context.get('st', st_num))
            pre_ret_et = float(context.get('et', et_num))
            pre_ret_layer = context.get('fx_layer', context.get('layer', default_layer))

            if isinstance(context, dict):
                context.pop("_move_text_wrapped", None)
                context.pop("_move_text_is_shape", None)
                context.pop("_move_tag_bias", None)
                context.pop("_move_tag_pivot", None)
                context.pop("_move_tag_biases", None)
                context.pop("_move_tag_y_floor", None)
                context.pop("_move_tag_y_descent", None)
                context.pop("_shadtrick_min_shads", None)
            is_ret_conn = self.is_port_connected(output_node, 5)
            context["_return_port_connected"] = is_ret_conn
            context["_builder_consumed_output_tags"] = False
            context["_builder_output_tags_eval"] = lambda _loop_ctx, _out=output_node: self._eval_output_tags_raw(_out, _loop_ctx)
            if is_ret_conn:
                inp_5 = output_node.get("inputs", [])[5] if len(output_node.get("inputs", [])) > 5 else None
                link_id = inp_5.get("link") if isinstance(inp_5, dict) else None
                link_obj = self.links_by_id.get(link_id) if link_id else None
                src_node = self.nodes.get(link_obj[1]) if link_obj else None
                src_type = str(src_node.get("type", "")).lower() if src_node else ""
                context["_return_node_is_shape"] = any(
                    kw in src_type for kw in ["shape", "stroke", "walker", "slicer", "border", "drawing", "particle", "pixel", "curva", "bezier", "animation"]
                )
                return_str = self.get_input_value(output_node, 5, context)
            else:
                context["_return_node_is_shape"] = False
                inline_ret = self.get_input_value(output_node, 5, context)
                return_str = inline_ret if not _is_empty_value(inline_ret) else getattr(active_unit, "text_stripped", "")

            if _is_empty_value(return_str) or not str(return_str).strip():
                return

            context["return_raw"] = return_str

            # If the Return stage mutated timing or layer in context (Level 3 precedence) and the explicit
            # Output port was left empty, promote the Return-mutated value over Define Vars (Level 2).
            post_ret_st = float(context.get('st', st_num))
            post_ret_et = float(context.get('et', et_num))
            post_ret_layer = context.get('fx_layer', context.get('layer', pre_ret_layer))
            timing_updated = False
            if _is_empty_value(self.get_input_value(output_node, 2, context)) and post_ret_st != pre_ret_st:
                st_num = quantize_ass_ms(_to_int_or_default(post_ret_st, default_st, context=context))
                timing_updated = True
            if _is_empty_value(self.get_input_value(output_node, 3, context)) and post_ret_et != pre_ret_et:
                et_num = quantize_ass_ms(_to_int_or_default(post_ret_et, default_et, context=context))
                timing_updated = True
            if timing_updated:
                self._sync_output_timing_context(context, active_unit, st_num, et_num, line_st=line_st)
                reset_active_fx_window(_fx_tok)
                _fx_tok = set_active_fx_window(st_num, et_num)
            if _is_empty_value(self.get_input_value(output_node, 1, context)) and post_ret_layer != pre_ret_layer:
                layer_val = post_ret_layer

            # 3. Evaluate Tags, Queues, and Defaults
            if context.get("_builder_consumed_output_tags"):
                tags_str = ""
            else:
                tags_str = self._eval_output_tags_raw(output_node, context)
                if "an" not in context and tags_str:
                    m_an = re.findall(r"\\an([1-9])", str(tags_str))
                    if m_an:
                        context["an"] = int(m_an[-1])

            queue_id = self.get_input_value(output_node, 6, context)
            if _is_empty_value(queue_id):
                for k in ["queue_id", "actor", "Queue ID", "Queue_ID", "queue"]:
                    if k in props and not _is_empty_value(props[k]):
                        queue_id = str(props[k]).strip()
                        break

            queue_order = self.get_input_value(output_node, 7, context)
            if _is_empty_value(queue_order):
                for k in ["queue_order", "order", "Queue Order", "Queue_Order"]:
                    if k in props and not _is_empty_value(props[k]):
                        queue_order = props[k]
                        break

            layer, st, et, tags_str, return_str = self._apply_defaults(
                active_unit, layer_val, st_num, et_num, tags_str, return_str, context=context
            )

            if _is_empty_value(return_str) or not str(return_str).strip():
                return

            if not _final_text_has_content(return_str) and not (
                context.get("_return_node_is_shape") or r"\p1" in str(tags_str or "") or str(return_str).startswith(("m ", "c ", "l ", "b ", "s ", "p "))
            ):
                return

            queue_id = queue_id.strip() if queue_id else "default"
            queue_order = _to_int_or_default(queue_order, 0, context=context)

            pyxis_line = context["line"]
            line_idx = getattr(pyxis_line, "i", 0) if pyxis_line else 0
            from domain.string_evaluator import eval_string_template, evaluate_ass_line_tag_blocks
            tags_clean = str(tags_str or "").strip()
            if tags_clean.startswith("{") and tags_clean.endswith("}"):
                tags_clean = tags_clean[1:-1].strip()
            evaluated_tags = eval_string_template(tags_clean, context) if tags_clean else ""

            ret_clean = str(return_str or "")
            mt_text_ret = bool(context.get("_move_text_wrapped") and not context.get("_move_text_is_shape"))
            eval_tags_for_p = evaluated_tags or tags_clean
            if "m 0 0 m 100 100" in eval_tags_for_p:
                eval_tags_for_p = re.sub(r"\\p1\}m\s+0\s+0\s+m\s+100\s+100\s*\{\\p0", "", eval_tags_for_p)
            is_shape_return = False if mt_text_ret else (context.get("_return_node_is_shape") or (r"\p1" in eval_tags_for_p) or ret_clean.startswith(("m ", "c ", "l ", "b ", "s ", "p ")))
            if not is_shape_return and ret_clean:
                if "{" in ret_clean:
                    evaluated_ret = evaluate_ass_line_tag_blocks(ret_clean, context)
                elif "(" in ret_clean:
                    from domain.string_evaluator import evaluate_isolated_ternaries
                    evaluated_ret = evaluate_isolated_ternaries(ret_clean, context)
                else:
                    evaluated_ret = ret_clean
            else:
                evaluated_ret = ret_clean

            if evaluated_tags:
                evaluated_text = f"{{{evaluated_tags}}}{evaluated_ret}"
            else:
                evaluated_text = evaluated_ret

            self._emit_seq_counter = getattr(self, "_emit_seq_counter", 0) + 1
            ass_line = {
                "line_idx": line_idx,
                "unit_idx": int(context.get("_unit_sort_idx", 0)),
                "maxloop_idx": int(context.get("_sharded_maxloop_idx", 0)),
                "seq_idx": self._emit_seq_counter,
                "layer": layer,
                "start_time": st,
                "end_time": et,
                "style_name": pyxis_line.style_name,
                "actor": queue_id,
                "margin_l": pyxis_line.margin_l,
                "margin_r": pyxis_line.margin_r,
                "margin_v": pyxis_line.margin_v,
                "effect": "pyxis_fx",
                "text": evaluated_text,
                "queue_id": queue_id,
                "queue_order": queue_order,
            }
            self.all_generated_lines.append(ass_line)

            self._local_line_batch = getattr(self, "_local_line_batch", 0) + 1
            if self._local_line_batch >= 5:
                if getattr(self, "shared_line_counter", None) is not None:
                    try:
                        with self.shared_line_counter.get_lock():
                            self.shared_line_counter.value += self._local_line_batch
                    except Exception:
                        pass
                self._local_line_batch = 0
                if progress_tracker and callable(progress_callback):
                    self._update_progress(progress_tracker, progress_callback)

            if len(self.all_generated_lines) % 10 == 0:
                cancel_signal = False
                if getattr(self, "shared_cancel_flag", None) is not None and getattr(self.shared_cancel_flag, "value", False):
                    cancel_signal = True
                elif callable(check_cancel) and check_cancel():
                    cancel_signal = True
                if cancel_signal:
                    self.is_cancelled = True
        finally:
            if isinstance(context, dict):
                context.pop("_move_tag_bias", None)
                context.pop("_move_tag_pivot", None)
                context.pop("_move_tag_biases", None)
                context.pop("_move_tag_y_floor", None)
                context.pop("_move_tag_y_descent", None)
                context.pop("_shadtrick_min_shads", None)
                context.pop("_builder_output_tags_eval", None)
                context.pop("_builder_consumed_output_tags", None)
            reset_active_fx_window(_fx_tok)

    def _eval_output_tags_raw(self, output_node, eval_ctx):
        """Evaluate Output.Tags (port 4) merged with active loop/script tags."""
        tags_str = self.get_input_value(output_node, 4, eval_ctx)
        loop_tags = str(eval_ctx.get("loop_tags") or eval_ctx.get("script_tags") or "").strip()
        if loop_tags:
            tags_str = merge_ass_tags(tags_str, loop_tags, context=eval_ctx) if tags_str else loop_tags
        return tags_str

    def execute_loops_recursive (self ,chain ,context ,output_node ,active_unit =None ,check_cancel =None ,progress_tracker =None ,progress_callback =None ):
        """Recursively traverses and unrolls user-defined loop chains down to terminal sub-loop emission.

        Loop Hierarchy and Recursive Unrolling:
            - Traverses the outer loop chain established by `trace_loop_chain`:
                1. 'base' units: Iterates through line elements ('line', 'syl', 'word', 'char'),
                   optionally filtering blank units if 'is_noblank' is enabled.
                2. 'maxloop' iterations:
                   - Normal mode: Evaluates loop count expression and iterates 1 to N, binding
                     custom iterator variable (default 'j'), 'fx_i', and 'maxj'.
                   - Frame-by-Frame ('fbf') mode: Computes frame step intervals ('step_ms'),
                     temporal bounds ('st', 'et', 'start_time', 'end_time', 'frame_dur', 'fd'),
                     and sets 'in_fbf_loop' = True.
                3. 'set_vars': Dynamically evaluates and binds user variables via `_apply_set_vars_to_context`.
                4. 'code_script': Executes embedded code nodes, capturing and merging ASS override tags.
            - Base Case (Chain Depleted):
                When `chain` is empty, resolves spatial alignment and coordinate origins ('origin_align',
                'fx_pos_x', 'fx_pos_y', '_base_unit_x', '_base_unit_y'), resolves initial layer/time defaults,
                traces sub-loop generator nodes via `_trace_generator_pipeline`, and initiates recursive
                sub-loop multiplication through `_execute_subloops_recursive`.

        Args:
            chain: List of loop specification dictionaries defining the nested iteration order.
            context: Mutable execution context dictionary.
            output_node: The 'Output' sink node dictionary.
            active_unit: The PyxisUnit or PyxisLine currently bound as the iteration subject.
            check_cancel: Optional callable returning True if processing should abort.
            progress_tracker: Dictionary tracking completed unit counts and timestamps.
            progress_callback: Optional callable for UI progress telemetry dispatch.
        """
        if self .is_cancelled :
            return 
        if getattr (self ,'shared_cancel_flag',None )is not None and getattr (self .shared_cancel_flag ,'value',False ):
            self .is_cancelled =True 
            return 

        if not chain :
            props =output_node .get ('properties',{})
            origin_align =5 
            try :
                origin_align =int (props .get ('origin_align',5 ))
                if origin_align <1 or origin_align >9 :
                    origin_align =5 
            except Exception :
                origin_align =5 
            context ['origin_align']=origin_align 
            if not context .get ('align_overridden'):
                context ['fx_align']=5 
                context ['align']=5 

            u_left =float (context .get ('val_left',getattr (active_unit ,'left',getattr (active_unit ,'center',0.0 ))if active_unit else 0.0 ))
            u_center =float (context .get ('val_center',getattr (active_unit ,'center',0.0 )if active_unit else 0.0 ))
            u_right =float (context .get ('val_right',getattr (active_unit ,'right',getattr (active_unit ,'center',0.0 ))if active_unit else 0.0 ))
            u_top =float (context .get ('val_top',getattr (active_unit ,'top',getattr (active_unit ,'middle',0.0 ))if active_unit else 0.0 ))
            u_middle =float (context .get ('val_middle',getattr (active_unit ,'middle',0.0 )if active_unit else 0.0 ))
            u_bottom =float (context .get ('val_bottom',getattr (active_unit ,'bottom',getattr (active_unit ,'middle',0.0 ))if active_unit else 0.0 ))

            if origin_align in (7 ,4 ,1 ):
                orig_x =u_left 
            elif origin_align in (9 ,6 ,3 ):
                orig_x =u_right 
            else :
                orig_x =u_center 

            if origin_align in (7 ,8 ,9 ):
                orig_y =u_top 
            elif origin_align in (1 ,2 ,3 ):
                orig_y =u_bottom 
            else :
                orig_y =u_middle 

            if not context .get ('pos_overridden'):
                context ['fx_pos_x']=round (orig_x ,3 )
                context ['fx_pos_y']=round (orig_y ,3 )
            context ['_base_unit_x']=float (orig_x )
            context ['_base_unit_y']=float (orig_y )

            if self._is_return_known_empty(output_node, context, line_only=False, active_unit=active_unit):
                return

            layer_in = self.get_input_value(output_node, 1, context)
            st_in = self.get_input_value(output_node, 2, context)

            line_obj = context.get('line') if context else getattr(active_unit, 'line', None)
            line_st = float(getattr(line_obj, 'start_time', 0.0)) if line_obj else 0.0
            base_st = context.get('unit_abs_start_time', line_st + getattr(active_unit, 'start_time', 0)) if context else (line_st + getattr(active_unit, 'start_time', 0))
            base_et = context.get('unit_abs_end_time', line_st + getattr(active_unit, 'end_time', 0)) if context else (line_st + getattr(active_unit, 'end_time', 0))
            default_st = context.get('defvars_st', base_st) if context.get('st_overridden') else base_st
            default_et = context.get('defvars_et', base_et) if context.get('et_overridden') else base_et

            st_interim = _to_int_or_default(st_in, default_st, context=context)
            context["effect_st"] = float(st_interim)
            context["fx_st"] = float(st_interim)
            context["fx_start_time"] = float(st_interim)
            context["start_time"] = float(st_interim)
            context["st"] = float(st_interim)
            context["val_start"] = float(st_interim)
            context["fx"] = FxContext(context)

            et_in = self.get_input_value(output_node, 3, context)
            et_interim = _to_int_or_default(et_in, default_et, context=context)
            eff_dur_interim = max(0.0, float(et_interim) - float(st_interim))
            context["effect_et"] = float(et_interim)
            context["fx_et"] = float(et_interim)
            context["fx_end_time"] = float(et_interim)
            context["end_time"] = float(et_interim)
            context["et"] = float(et_interim)
            context["val_end"] = float(et_interim)
            context["effect_dur"] = eff_dur_interim
            context["fx_dur"] = eff_dur_interim
            context["dur"] = eff_dur_interim
            context["duration"] = eff_dur_interim
            context["val_dur"] = eff_dur_interim

            _, st_tmp, et_tmp, _, _ = self._apply_defaults(
                active_unit, layer_in, st_interim, et_interim, "", "", context=context
            )
            eff_dur = max(1.0, float(et_tmp) - float(st_tmp))
            context["effect_st"] = float(st_tmp)
            context["effect_et"] = float(et_tmp)
            context["effect_dur"] = eff_dur
            context["fx_st"] = float(st_tmp)
            context["fx_et"] = float(et_tmp)
            context["fx_dur"] = eff_dur
            context["fx_start_time"] = float(st_tmp)
            context["fx_end_time"] = float(et_tmp)
            context["fx"] = FxContext(context)

            pipeline = self._trace_generator_pipeline(output_node, context=context)
            self._execute_subloops_recursive(
                pipeline, 0, context, output_node, active_unit,
                layer_in, st_in, et_in, check_cancel, progress_tracker, progress_callback
            )
            return

        current_loop =chain [0 ]
        rest_chain =chain [1 :]

        _nb_str = str(
        current_loop .get ('noblank')or 
        current_loop .get ('properties',{}).get ('noblank')or 
        output_node .get ('properties',{}).get ('noblank','No Blank')
        )
        is_noblank = "Con Blanks" not in _nb_str and "With" not in _nb_str

        if current_loop ['type']=='base':
            base_type ,pyxis_line =current_loop ['val'],context ['line']
            preserve_tags = current_loop.get('preserve_tags', True)
            context['preserve_tags'] = preserve_tags
            unit_shard = getattr(self, "_active_unit_shard", None)
            if isinstance(unit_shard, (tuple, list)) and len(unit_shard) == 2 and unit_shard[1] > 1:
                shard_idx, shard_total = int(unit_shard[0]), int(unit_shard[1])
            else:
                shard_idx, shard_total = 0, 1

            if base_type == "line":
                if shard_total > 1 and shard_idx != 0:
                    return
                from domain.models import CollectionSummaryProxy
                ctx = context.copy()
                ctx['_unit_sort_idx'] = 1
                ctx['syl'] = CollectionSummaryProxy(getattr(pyxis_line, 'syls', []), is_noblank=is_noblank, role='syl')
                ctx['word'] = CollectionSummaryProxy(getattr(pyxis_line, 'words', []), is_noblank=is_noblank, role='word')
                ctx['char'] = CollectionSummaryProxy(getattr(pyxis_line, 'chars', []), is_noblank=is_noblank, role='char')
                self.bind_active_unit(ctx, pyxis_line, is_noblank=is_noblank, output_node=output_node)
                self.execute_loops_recursive(rest_chain, ctx, output_node, pyxis_line, check_cancel, progress_tracker, progress_callback)
                self._update_progress(progress_tracker, progress_callback)
            elif base_type in ("syl", "word", "char"):
                for unit_pos, unit in enumerate(getattr(pyxis_line, base_type + "s", []), 1):
                    if self.is_cancelled:
                        break
                    if is_noblank and (getattr(unit, 'is_blank', False) or not _has_visible_content(unit)):
                        continue
                    if not _has_visible_content(unit):
                        continue
                    if shard_total > 1 and ((unit_pos - 1) % shard_total) != shard_idx:
                        continue
                    ctx = context.copy()
                    ctx['_unit_sort_idx'] = unit_pos
                    ctx['preserve_tags'] = preserve_tags
                    ctx[base_type] = unit
                    if base_type == 'char':
                        if getattr(unit, 'syl', None):
                            ctx['syl'] = unit.syl
                        if getattr(unit, 'word', None):
                            ctx['word'] = unit.word
                        elif getattr(unit, 'syl', None) and getattr(unit.syl, 'word', None):
                            ctx['word'] = unit.syl.word
                    elif base_type == 'syl':
                        from domain.models import CollectionSummaryProxy
                        if getattr(unit, 'word', None):
                            ctx['word'] = unit.word
                        elif getattr(unit, 'chars', None) and len(unit.chars) > 0 and getattr(unit.chars[0], 'word', None):
                            ctx['word'] = unit.chars[0].word
                        ctx['char'] = CollectionSummaryProxy(getattr(unit, 'chars', []), is_noblank=is_noblank, role='char')
                    elif base_type == 'word':
                        from domain.models import CollectionSummaryProxy
                        w_syls = getattr(unit, 'syls', None)
                        if w_syls is None:
                            seen_s = set()
                            w_syls = []
                            for _ch in getattr(unit, 'chars', []) or []:
                                _s = getattr(_ch, 'syl', None)
                                if _s is not None and id(_s) not in seen_s:
                                    seen_s.add(id(_s))
                                    w_syls.append(_s)
                        ctx['syl'] = CollectionSummaryProxy(w_syls, is_noblank=is_noblank, role='syl')
                        ctx['char'] = CollectionSummaryProxy(getattr(unit, 'chars', []), is_noblank=is_noblank, role='char')
                    self.bind_active_unit(ctx, unit, is_noblank=is_noblank, output_node=output_node)
                    self.execute_loops_recursive(rest_chain, ctx, output_node, unit, check_cancel, progress_tracker, progress_callback)
                    self._update_progress(progress_tracker, progress_callback)

        elif current_loop ['type']=='maxloop':
            modo =str (current_loop .get ('modo',current_loop .get ('mode','Normal'))).strip ().lower ()
            var_name =current_loop .get ('var_name','j')

            is_fbf =("fbf"in modo )or ("frame"in modo )

            if is_fbf :
                maxloop_node =current_loop .get ('node')

                step_val =current_loop .get ('step_ms')or current_loop .get ('val')or 41.7 
                try :
                    step_ms =max (1.0 ,float (_eval_num_expr (step_val ,context ,default =41.7 )))
                except Exception :
                    step_ms =41.7 

                default_st = float(context.get('unit_abs_start_time', context.get('fx_start_time', getattr(active_unit, 'start_time', 0.0))))
                default_et = float(context.get('unit_abs_end_time', context.get('fx_end_time', getattr(active_unit, 'end_time', 0.0))))

                raw_st =""
                if maxloop_node :
                    raw_st =self .get_input_value (maxloop_node ,1 ,context )
                if not raw_st :
                    raw_st =str (current_loop .get ('start_time')or '').strip ()

                if raw_st and raw_st .lower ()not in ["start_time","st",""]:
                    try :
                        unit_st =float (_eval_num_expr (raw_st ,context ,default =default_st ))
                    except Exception :
                        unit_st =default_st 
                else :
                    unit_st =default_st 

                raw_et =""
                if maxloop_node :
                    raw_et =self .get_input_value (maxloop_node ,2 ,context )
                if not raw_et :
                    raw_et =str (current_loop .get ('end_time')or '').strip ()

                if raw_et and raw_et .lower ()not in ["end_time","et",""]:
                    try :
                        unit_et =float (_eval_num_expr (raw_et ,context ,default =default_et ))
                    except Exception :
                        unit_et =default_et 
                else :
                    unit_et =default_et 

                unit_dur =unit_et -unit_st 
                if unit_dur <= 0:
                    return
                loop_count =int (math .ceil (unit_dur /step_ms ))
                if loop_count <= 0:
                    return

                ml_shard = getattr(self, "_active_maxloop_shard", None)
                use_ml_shard = (
                    isinstance(ml_shard, (tuple, list))
                    and len(ml_shard) == 2
                    and int(ml_shard[1]) > 1
                    and not context.get("_maxloop_shard_consumed", False)
                )
                ml_shard_idx = int(ml_shard[0]) if use_ml_shard else 0
                ml_shard_total = int(ml_shard[1]) if use_ml_shard else 1

                for i in range (1 ,loop_count +1 ):
                    if use_ml_shard and ((i - 1) % ml_shard_total) != ml_shard_idx:
                        continue
                    if self .is_cancelled :break 
                    ctx =context .copy ()
                    if use_ml_shard:
                        ctx["_maxloop_shard_consumed"] = True
                        ctx["_sharded_maxloop_idx"] = i
                    ctx ['_explicit_loop_vars'] = set(ctx.get('_explicit_loop_vars', ())) | {var_name}
                    ctx [var_name ],ctx [var_name +'_max']=i ,loop_count 
                    ctx ['fx_i'],ctx ['fx_n']=i ,loop_count 
                    if var_name =='j'or 'maxj'not in ctx :
                        ctx ['maxj']=loop_count 
                    if var_name =='j'or 'j'not in ctx :
                        ctx ['j']=i 

                    frame_st =unit_st +(i -1 )*step_ms 
                    frame_et =frame_st +step_ms 

                    ctx ['in_fbf_loop'] = True
                    ctx ['anim_step_ms'] = step_ms
                    ctx ['st']=frame_st 
                    ctx ['et']=frame_et 
                    ctx ['start_time']=frame_st 
                    ctx ['end_time']=frame_et 
                    ctx ['frame_start_time']=frame_st 
                    ctx ['frame_end_time']=frame_et 
                    ctx ['frame_dur']=step_ms 
                    ctx ['fd']=step_ms 
                    ctx ['fx_start_time']=frame_st 
                    ctx ['fx_end_time']=frame_et 
                    ctx ['fx_dur']=step_ms 

                    self .bind_active_unit (ctx ,active_unit ,output_node =output_node )

                    ctx ['in_fbf_loop'] = True
                    ctx ['anim_step_ms'] = step_ms
                    ctx ['start_time']=frame_st 
                    ctx ['end_time']=frame_et 
                    ctx ['st']=frame_st 
                    ctx ['et']=frame_et 
                    ctx ['frame_start_time']=frame_st 
                    ctx ['frame_end_time']=frame_et 
                    ctx ['unit_abs_start_time']=frame_st
                    ctx ['unit_abs_end_time']=frame_et
                    ctx ['fx_start_time']=frame_st 
                    ctx ['fx_end_time']=frame_et 
                    ctx ['fx_dur']=step_ms 

                    self .execute_loops_recursive (rest_chain ,ctx ,output_node ,active_unit ,check_cancel ,progress_tracker ,progress_callback )
            else :
                raw_val = current_loop.get('val')
                maxloop_node = current_loop.get('node')
                if maxloop_node:
                    is_iter_wired = self.is_port_connected(maxloop_node, 1)
                    conn_val = self.get_input_value(maxloop_node, 1, context)
                    if is_iter_wired:
                        if conn_val is None or str(conn_val).strip() == "":
                            return
                        raw_val = conn_val
                    elif conn_val is not None and str(conn_val).strip() != "":
                        raw_val = conn_val
                try :
                    loop_count =int (float (_eval_num_expr (raw_val ,context ,1 )))
                except Exception :
                    loop_count =1 
                if loop_count <= 0:
                    return
                if rest_chain and self._has_zero_maxloop_ahead(rest_chain, context, output_node.get("id", 0)):
                    return
                ml_shard = getattr(self, "_active_maxloop_shard", None)
                use_ml_shard = (
                    isinstance(ml_shard, (tuple, list))
                    and len(ml_shard) == 2
                    and int(ml_shard[1]) > 1
                    and not context.get("_maxloop_shard_consumed", False)
                )
                ml_shard_idx = int(ml_shard[0]) if use_ml_shard else 0
                ml_shard_total = int(ml_shard[1]) if use_ml_shard else 1

                for i in range (1 ,loop_count +1 ):
                    if use_ml_shard and ((i - 1) % ml_shard_total) != ml_shard_idx:
                        continue
                    if self .is_cancelled :break 
                    ctx =context .copy ()
                    if use_ml_shard:
                        ctx["_maxloop_shard_consumed"] = True
                        ctx["_sharded_maxloop_idx"] = i
                    ctx ['_explicit_loop_vars'] = set(ctx.get('_explicit_loop_vars', ())) | {var_name}
                    ctx [var_name ],ctx [var_name +'_max']=i ,loop_count 
                    ctx ['fx_i'],ctx ['fx_n']=i ,loop_count 
                    if var_name =='j'or 'maxj'not in ctx :
                        ctx ['maxj']=loop_count 
                    if var_name =='j'or 'j'not in ctx :
                        ctx ['j']=i 
                    self .bind_active_unit (ctx ,active_unit ,output_node =output_node )
                    self .execute_loops_recursive (rest_chain ,ctx ,output_node ,active_unit ,check_cancel ,progress_tracker ,progress_callback )

        elif current_loop ['type']=='set_vars':
            if self .is_cancelled :return 
            ctx =context .copy ()
            node_id_val = current_loop.get('id') or (current_loop.get('node', {}).get('id') if isinstance(current_loop.get('node'), dict) else 0)
            if node_id_val:
                ctx['_active_node_id'] = node_id_val
            vars_str =str (current_loop .get ('val')or '')
            active_vars = list(ctx.get('_active_set_vars', []))
            entry = (node_id_val, vars_str)
            if vars_str and entry not in active_vars:
                active_vars.append(entry)
            ctx['_active_set_vars'] = active_vars
            self._apply_set_vars_to_context(vars_str, ctx, active_unit, node_id=node_id_val)
            if ctx.get('st_overridden') or ctx.get('et_overridden'):
                st_sync = quantize_ass_ms(ctx['defvars_st']) if ctx.get('st_overridden') else float(ctx.get('fx_start_time', ctx.get('unit_abs_start_time', 0.0)))
                et_sync = quantize_ass_ms(ctx['defvars_et']) if ctx.get('et_overridden') else float(ctx.get('fx_end_time', ctx.get('unit_abs_end_time', 0.0)))
                self._sync_output_timing_context(ctx, active_unit, st_sync, et_sync)
            self .execute_loops_recursive (rest_chain ,ctx ,output_node ,active_unit ,check_cancel ,progress_tracker ,progress_callback )

        elif current_loop ['type']=='code_script':
            if self .is_cancelled :return 
            ctx =context .copy ()
            code_node =current_loop .get ('node',{})
            if code_node and 'id'in code_node :
                res =self .evaluate_data_node (code_node ['id'],ctx )
                ctx ['script_result']=res 
                if res and str (res ).strip ()and not str (res ).startswith ("[Err"):
                    res_s = str (res ).strip ()
                    if '\\' in res_s or '{' in res_s :
                        existing_tags =str (ctx .get ('loop_tags')or ctx .get ('tags')or '')
                        ctx ['loop_tags']=merge_ass_tags (existing_tags ,res_s )
                        ctx ['tags']=ctx ['loop_tags']
            self .execute_loops_recursive (rest_chain ,ctx ,output_node ,active_unit ,check_cancel ,progress_tracker ,progress_callback )

    def estimate_workload (self ,dialogue_items ,styles ,allow_fallback_select_all =True ,global_selected_styles =None ):
        """Calculates a high-speed mathematical estimation (< 1ms) of total output ASS lines and concurrency.

        Pre-flight Workload Analysis Architecture:
            - Performs a non-evaluating structural sweep over target dialogue lines and output node loop chains.
            - Static Multiplier Caching: Computes and caches unit expansion factors per style and layer
              (`static_mult_cache`) to avoid redundant sub-graph evaluations.
            - Sub-Loop Multiple Evaluation: Simulates generator pipeline expansion (Slicer, Concentric Borders,
              Array, Particles) using test context probes.
            - Concurrency Simulation: Records start and end timestamp events into a chronological sweep-line
              (`concurrency_events`) to calculate peak simultaneous dialogue lines in the video buffer.
            - Memory & File Footprint: Estimates total dialogue line count, expansion ratio, and final file size in KB.
            - Categorises overall algorithmic complexity:
                * 'low'     (< 2,000 lines)   -> #34d399
                * 'normal'  (< 15,000 lines)  -> #60a5fa
                * 'high'    (< 50,000 lines)  -> #fbbf24
                * 'extreme' (>= 50,000 lines) -> #f87171

        Args:
            dialogue_items: List of raw dialogue line dictionaries or PyxisLine instances.
            styles: Dictionary of ASS style definitions.
            allow_fallback_select_all: Whether to process all dialogue lines if no explicit selection exists.
            global_selected_styles: Optional set of style names to filter target lines.

        Returns:
            Dictionary containing metrics:
                - 'estimated_lines': Total projected ASS dialogue lines.
                - 'input_lines': Number of source lines selected for rendering.
                - 'base_units': Total individual syllables, characters, words, or lines processed.
                - 'peak_simultaneous_lines': Maximum overlapping active subtitles in any video frame.
                - 'expansion_ratio': Ratio of generated lines per base input unit.
                - 'estimated_size_kb': Projected subtitle file size in kilobytes.
                - 'complexity': Human-readable complexity tier ('Baja', 'Normal', 'Alta', 'Extrema').
                - 'complexity_key': Standardised programmatic key ('low', 'normal', 'high', 'extreme').
                - 'complexity_color': Hexadecimal colour code for UI progress widgets.
                - 'is_heavy': Boolean flag set True if total lines exceed 30,000.
        """
        from domain.ass_parser import KaraokeProcessor 
        processor =KaraokeProcessor (self .rx ,self .ry ,self .fd ,video_x_correct_factor =getattr (self ,'video_x_correct_factor',1.0 ))

        parsed_lines =[]

        for item in dialogue_items :
            if is_vetoed_dialogue_item(item):
                continue
            if hasattr (item ,'raw_text')and hasattr (item ,'syls'):
                pyxis_line =item 
            else :
                raw_line =item ['raw']if isinstance (item ,dict )else getattr (item ,'raw','')
                metrics =item .get ('metrics')if isinstance (item ,dict )else getattr (item ,'metrics',None )
                style_name =raw_line .split (',')[3 ]if ','in raw_line else ''
                pyxis_line =processor .process_line (raw_line ,styles .get (style_name ,{}),metrics )
                if pyxis_line :
                    pyxis_line .is_selected =is_dialogue_item_selected (item )or getattr (pyxis_line ,'is_selected',False )
            if pyxis_line :
                parsed_lines .append (pyxis_line )

        non_comment_parsed =[l for l in parsed_lines if not is_vetoed_dialogue_item(l)]
        if global_selected_styles is not None :
            selected_styles ={str (s ).strip ()for s in global_selected_styles if str (s ).strip ()}
        else :
            selected_styles =resolve_first_style_in_order (non_comment_parsed ,allow_fallback =allow_fallback_select_all )

        selected_lines_list =[l for l in non_comment_parsed if l .is_selected ]
        if not selected_lines_list and allow_fallback_select_all and non_comment_parsed :
            non_comment_parsed [0 ].is_selected =True 
            selected_lines_list =[non_comment_parsed [0 ]]

        output_nodes =self ._resolve_target_output_nodes ()

        total_estimated_lines =0 
        total_base_units =0 
        active_input_line_ids =set ()
        has_particles =False 
        has_scripts =False 
        has_potrace =False 
        has_audio =False 
        has_fbf =False 
        has_slicer =False 
        concurrency_events =[]

        for n in self .nodes .values ():
            nt =str (n .get ('type',''))
            n_props =n .get ('properties',{})or {}
            if 'Audio'in nt or 'audio'in nt .lower ()or 'Waveform'in nt or 'Modulador'in nt :
                has_audio =True 
            if 'IMG to pixels'in nt or 'Particles'in nt or 'pixels'in nt .lower ():
                has_particles =True 
            if 'Script Code'in nt or 'Code'in nt :
                has_scripts =True 
            if 'IMG to Shape'in nt or 'Potrace'in nt :
                has_potrace =True 
                has_slicer =True 
            if 'Slicer'in nt or 'Mesh'in nt or 'Text to Shape'in nt or 'slicer'in nt .lower ()or 'Clip Gradient'in nt :
                has_slicer =True 
            if ('MaxLoop'in nt or 'Animation'in nt )and 'fbf'in str (n_props .get ('mode','')).lower ():
                has_fbf =True 

        for out_node in output_nodes :
            props =out_node .get ('properties',{})
            apply_to =props .get ('apply_to','Selected Lines')
            loop_chain =self .trace_loop_chain (out_node )
            if not loop_chain :continue 

            base_loop =next ((l for l in loop_chain if l ['type']=='base'),None )
            base_type =base_loop ['val']if base_loop else 'line'
            _nb_str2 = str(
            (base_loop .get ('noblank')if base_loop else '')or 
            (base_loop .get ('properties',{}).get ('noblank')if base_loop else '')or 
            props .get ('noblank','No Blank')
            ).lower()
            is_noblank = "con blanks" not in _nb_str2 and "with" not in _nb_str2

            explicit_loop_vars ={
                str (l .get ('var_name')or 'j').strip ()or 'j'
                for l in loop_chain if l .get ('type')=='maxloop'
            }
            set_vars_list =[
                str (l .get ('val')or '')
                for l in loop_chain if l .get ('type')=='set_vars'and l .get ('val')
            ]
            normal_maxloops =[]
            fbf_maxloops =[]
            auto_slicer_loops =[]
            for loop in loop_chain :
                l_type =loop .get ('type')
                if l_type =='maxloop':
                    modo =str (loop .get ('mode',loop .get ('modo','Normal'))).strip ().lower ()
                    if 'fbf'in modo or 'frame'in modo :
                        has_fbf =True 
                        fbf_maxloops .append (loop )
                    else :
                        normal_maxloops .append (loop )
                elif l_type =='auto_slicer_loop':
                    has_slicer =True 
                    auto_slicer_loops .append (loop )

            all_generators =[]
            try :
                all_generators =self ._trace_generator_pipeline (out_node ,context =None )
            except Exception :
                all_generators =[]

            auto_slicer_mult =1 
            for asl in auto_slicer_loops :
                try :
                    auto_slicer_mult *=max (1 ,int (asl .get ('slices')or 5 ))
                except Exception :
                    auto_slicer_mult *=5 

            def _eval_subloop_mult (iter_ctx ):
                if not all_generators :
                    return 1 
                try :
                    active_pipeline =self ._trace_generator_pipeline (out_node ,context =iter_ctx )
                    if not active_pipeline :
                        return 1 
                    mult_acc = 1 
                    seen_animation_gen = False
                    for gen_id ,_gen_node ,gen_type ,_stage in active_pipeline :
                        spec =self ._SUBLOOP_GENERATOR_SPECS .get (gen_type )
                        if not spec :
                            continue 
                        if any (ik in explicit_loop_vars for ik in spec ["i"]):
                            continue 
                        if gen_type in ("Functions/Animation", "Animation"):
                            if seen_animation_gen:
                                continue
                            seen_animation_gen = True
                        probe_ctx =iter_ctx .copy ()
                        probe_ctx [f"_gen_idx_{gen_id }"]=1 
                        for ik in spec ["i"]:
                            probe_ctx [ik ]=1 
                        probe_ctx ["fx"]=FxContext (probe_ctx )
                        self .evaluate_data_node (gen_id ,probe_ctx ,0 )
                        gen_n =1 
                        for ck in spec ["count_keys"]:
                            val_c =probe_ctx .get (ck )
                            if val_c is not None :
                                try :
                                    gen_n =int (val_c )
                                    break 
                                except Exception :
                                    pass 
                        mult_acc *=max (1 ,gen_n )
                    return max (1 ,mult_acc )
                except Exception :
                    return 1 

            static_mult_cache ={}

            def _get_static_unit_multiplier (pyxis_line ,sample_unit ):
                cache_key =(
                    getattr (pyxis_line ,'style_name',''),
                    getattr (pyxis_line ,'layer',0 ),
                    getattr (pyxis_line ,'actor',''),
                    getattr (pyxis_line ,'effect','')
                )
                if cache_key in static_mult_cache :
                    return static_mult_cache [cache_key ]

                target_u =sample_unit if sample_unit is not None else pyxis_line 
                from domain.models import CollectionSummaryProxy
                base_ctx ={
                    'line':pyxis_line ,
                    'l':pyxis_line ,
                    'style':getattr (pyxis_line ,'style_name',''),
                    'active_unit':target_u ,
                    'syl':target_u ,
                    'char':target_u ,
                    'word':target_u ,
                    '_explicit_loop_vars':explicit_loop_vars ,
                    '_scoped_rnd_cache':{},
                }
                if base_type == 'line':
                    base_ctx['syl'] = CollectionSummaryProxy(getattr(pyxis_line, 'syls', []), is_noblank=is_noblank, role='syl')
                    base_ctx['word'] = CollectionSummaryProxy(getattr(pyxis_line, 'words', []), is_noblank=is_noblank, role='word')
                    base_ctx['char'] = CollectionSummaryProxy(getattr(pyxis_line, 'chars', []), is_noblank=is_noblank, role='char')
                elif base_type == 'word':
                    base_ctx['syl'] = CollectionSummaryProxy(getattr(target_u, 'syls', []), is_noblank=is_noblank, role='syl')
                    base_ctx['char'] = CollectionSummaryProxy(getattr(target_u, 'chars', []), is_noblank=is_noblank, role='char')
                elif base_type == 'syl':
                    base_ctx['char'] = CollectionSummaryProxy(getattr(target_u, 'chars', []), is_noblank=is_noblank, role='char')
                try :
                    self .bind_active_unit (base_ctx ,target_u ,is_noblank =is_noblank ,output_node =out_node )
                except Exception :
                    pass 
                for v_str in set_vars_list :
                    try :
                        self ._apply_set_vars_to_context (v_str ,base_ctx ,target_u )
                    except Exception :
                        pass 

                if not normal_maxloops :
                    res_mult =_eval_subloop_mult (base_ctx )*auto_slicer_mult 
                    static_mult_cache [cache_key ]=res_mult 
                    return res_mult 

                loop_specs =[]
                for ml in normal_maxloops :
                    v_name =str (ml .get ('var_name')or 'j').strip ()or 'j'
                    val_raw =ml .get ('iterations')or ml .get ('count')or ml .get ('val')or 1 
                    ml_node =ml .get ('node')
                    if ml_node :
                        try :
                            conn_val =self .get_input_value (ml_node ,1 ,base_ctx )
                            if conn_val is not None and str (conn_val ).strip ()!="":
                                val_raw =conn_val 
                        except Exception :
                            pass 
                    try :
                        loop_count =max (1 ,int (float (_eval_num_expr (val_raw ,base_ctx ,1 ))))
                    except Exception :
                        loop_count =1 
                    loop_specs .append ((v_name ,loop_count ))

                if not all_generators :
                    total_static =auto_slicer_mult 
                    for _vn ,vc in loop_specs :
                        total_static *=vc 
                    static_mult_cache [cache_key ]=total_static 
                    return total_static 

                def _sum_nested_loops (idx ,curr_ctx ):
                    if idx >=len (loop_specs ):
                        return _eval_subloop_mult (curr_ctx )
                    v_name ,veces =loop_specs [idx ]
                    if veces <=16 :
                        sample_indices =list (range (1 ,veces +1 ))
                        scale_factor =1.0 
                    else :
                        sample_indices =sorted ({1 ,2 ,(veces +1 )//2 ,veces })
                        scale_factor =float (veces )/float (len (sample_indices ))
                    acc =0.0 
                    for i_val in sample_indices :
                        ic =curr_ctx .copy ()
                        ic [v_name ]=i_val 
                        ic [v_name +'_max']=veces 
                        ic ['fx_i']=i_val 
                        ic ['fx_n']=veces 
                        if v_name =='j'or 'maxj'not in ic :
                            ic ['maxj']=veces 
                        if v_name =='j'or 'j'not in ic :
                            ic ['j']=i_val 
                        ic ['fx']=FxContext (ic )
                        for v_str in set_vars_list :
                            try :
                                self ._apply_set_vars_to_context (v_str ,ic ,target_u )
                            except Exception :
                                pass 
                        acc +=_sum_nested_loops (idx +1 ,ic )
                    return max (1 ,int (round (acc *scale_factor )))

                res_mult =_sum_nested_loops (0 ,base_ctx )*auto_slicer_mult 
                static_mult_cache [cache_key ]=res_mult 
                return res_mult 

            norm_apply_to =normalize_apply_to (apply_to )
            for pyxis_line in parsed_lines :
                if is_vetoed_dialogue_item(pyxis_line): continue
                if norm_apply_to =="selected"and not pyxis_line .is_selected :continue 
                if norm_apply_to =="style"and str (getattr (pyxis_line ,'style_name','')or '').strip ()not in selected_styles :continue 

                preflight_ctx = {
                    "line": pyxis_line,
                    "l": pyxis_line,
                    "styleref": getattr(pyxis_line, "styleref", None),
                }
                if self._should_abort_line_preflight(out_node, loop_chain, preflight_ctx):
                    continue

                active_input_line_ids .add (id (pyxis_line ))

                if base_type in ['syl','char','word']:
                    units =getattr (pyxis_line ,base_type +"s",[])
                    if is_noblank :
                        active_units =[u for u in units if not getattr (u ,'is_blank',False )and _has_visible_content (u )]
                    else :
                        active_units =[u for u in units if _has_visible_content (u )]

                    total_base_units +=len (active_units )
                    sample_unit =active_units [0 ]if active_units else None 
                    static_mult =_get_static_unit_multiplier (pyxis_line ,sample_unit )

                    line_st = float(getattr(pyxis_line, 'start_time', 0.0))
                    for unit in active_units :
                        unit_mult =static_mult 
                        sim_mult =static_mult 
                        if base_type == 'char':
                            syl_parent = getattr(unit, 'syl', None)
                            s_st = float(getattr(syl_parent, 'start_time', 0.0)) if (syl_parent and hasattr(syl_parent, 'start_time')) else 0.0
                            c_st = float(getattr(unit, 'start_time', 0.0))
                            c_dur = float(getattr(unit, 'dur', getattr(unit, 'duration', 0.0)))
                            c_et = float(getattr(unit, 'end_time', c_st + c_dur))
                            u_st = line_st + s_st + c_st
                            u_et = line_st + s_st + c_et
                        elif base_type == 'word':
                            w_st = float(getattr(unit, 'start_time', 0.0))
                            w_dur = float(getattr(unit, 'dur', getattr(unit, 'duration', 0.0)))
                            w_et = float(getattr(unit, 'end_time', w_st + w_dur))
                            u_st = line_st + w_st
                            u_et = line_st + w_et
                        else:
                            s_st = float(getattr(unit, 'start_time', 0.0))
                            s_dur = float(getattr(unit, 'dur', getattr(unit, 'duration', 0.0)))
                            s_et = float(getattr(unit, 'end_time', s_st + s_dur))
                            u_st = line_st + s_st
                            u_et = line_st + s_et
                        for loop in fbf_maxloops :
                            step_val =loop .get ('step_ms')or loop .get ('val')or 41.7 
                            try :step_ms =max (1.0 ,float (step_val ))
                            except Exception :step_ms =41.7 
                            u_dur =max (1.0 ,u_et -u_st )
                            unit_mult *=max (1 ,int (math .ceil (u_dur /step_ms )))
                        total_estimated_lines +=unit_mult 
                        if u_et >u_st :
                            concurrency_events .append ((u_st ,1 ,sim_mult ))
                            concurrency_events .append ((u_et ,-1 ,sim_mult ))
                else :
                    total_base_units +=1 
                    static_mult =_get_static_unit_multiplier (pyxis_line ,pyxis_line )
                    unit_mult =static_mult 
                    sim_mult =static_mult 
                    l_st =float (getattr (pyxis_line ,'start_time',0.0 ))
                    l_et =float (getattr (pyxis_line ,'end_time',0.0 ))
                    for loop in fbf_maxloops :
                        step_val =loop .get ('step_ms')or loop .get ('val')or 41.7 
                        try :step_ms =max (1.0 ,float (step_val ))
                        except Exception :step_ms =41.7 
                        l_dur =max (1.0 ,l_et -l_st )
                        unit_mult *=max (1 ,int (math .ceil (l_dur /step_ms )))
                    total_estimated_lines +=unit_mult 
                    if l_et >l_st :
                        concurrency_events .append ((l_st ,1 ,sim_mult ))
                        concurrency_events .append ((l_et ,-1 ,sim_mult ))

        peak_simultaneous_lines =0 
        if concurrency_events :
            concurrency_events .sort (key =lambda x :(x [0 ],x [1 ]))
            cur_sim =0 
            for _t ,ev_dir ,ev_weight in concurrency_events :
                cur_sim +=ev_dir *ev_weight 
                if cur_sim >peak_simultaneous_lines :
                    peak_simultaneous_lines =cur_sim 

        expansion_ratio =round (total_estimated_lines /float (max (1 ,total_base_units )),1 )if total_estimated_lines >0 else 0.0 
        bytes_per_line =220 if (has_potrace or has_slicer )else 145 
        estimated_size_kb =round ((total_estimated_lines *bytes_per_line )/1024.0 ,1 )

        if total_estimated_lines < 15000:
            complexity ="Baja"
            complexity_key ="low"
            complexity_color ="#34d399"
        elif total_estimated_lines < 40000:
            complexity ="Normal"
            complexity_key ="normal"
            complexity_color ="#60a5fa"
        elif total_estimated_lines < 80000:
            complexity ="Alta"
            complexity_key ="high"
            complexity_color ="#fbbf24"
        else :
            complexity ="Extrema"
            complexity_key ="extreme"
            complexity_color ="#f87171"

        return {
        "estimated_lines":total_estimated_lines ,
        "input_lines":len (active_input_line_ids )if active_input_line_ids else len (selected_lines_list ),
        "base_units":total_base_units ,
        "output_nodes_count":len (output_nodes ),
        "peak_simultaneous_lines":peak_simultaneous_lines ,
        "expansion_ratio":expansion_ratio ,
        "estimated_size_kb":estimated_size_kb ,
        "has_particles":has_particles ,
        "has_scripts":has_scripts ,
        "has_audio":has_audio ,
        "has_fbf":has_fbf ,
        "has_slicer":has_slicer ,
        "complexity":complexity ,
        "complexity_key":complexity_key ,
        "complexity_color":complexity_color ,
        "is_heavy":total_estimated_lines >= 60000
        }

    def _is_graph_temporally_cullable(self) -> bool:
        """Determines if the active node graph is safe for viewport temporal culling.

        Disables culling if stateful accumulation nodes (e.g. Variables/Memory,
        Basics/Once, Functions/Sequence) or persistent state functions (remember/recall)
        are detected within the topology.

        Returns:
            bool: True if node execution across lines is strictly stateless and cullable.
        """
        stateful_types = {
            "variables_memory", "basics_once", "functions_sequence"
        }
        for n in self.nodes.values():
            n_type = str(n.get("type", "")).lower().replace(" ", "_").replace("/", "_")
            if any(st in n_type for st in stateful_types):
                return False
            props = n.get("properties", {})
            if isinstance(props, dict):
                script = str(props.get("script", "") or props.get("variables", "") or "")
                if "remember" in script or "recall" in script:
                    return False
        return True

    def _resolve_target_output_nodes (self ):
        """Return Output nodes targeted by ``self.target_output_id`` or all enabled Output nodes."""
        all_output_nodes =[node for node in self .nodes .values ()if 'output'in str (node .get ('type','')).lower ()]
        if not (hasattr (self ,'target_output_id')and self .target_output_id is not None ):
            return [
                node for node in all_output_nodes
                if bool((node.get("properties") or {}).get("enabled", True))
            ]

        if isinstance (self .target_output_id ,(list ,tuple ,set )):
            raw_list =[]
            for item in self .target_output_id :
                if item is not None :
                    for s in str (item ).split (','):
                        s_clean =s .strip ()
                        if s_clean :
                            raw_list .append (s_clean )
            target_ids =set (raw_list )
        else :
            target_ids ={s .strip ()for s in str (self .target_output_id ).split (',')if s .strip ()}

        if not target_ids :
            return []

        if any (x .lower ()in ('all','*','all_outputs')for x in target_ids ):
            return all_output_nodes 

        numeric_targets =set ()
        for t in target_ids :
            try :
                numeric_targets .add (int (t ))
            except (ValueError ,TypeError ):
                pass 

        def _matches_output (n ):
            nid_str =str (n .get ('id',''))
            nid_int =n .get ('id')
            node_title =str (n .get ('title')or '').strip ()
            props =n .get ('properties',{})or {}
            out_id =str (props .get ('output_id')or '').strip ()
            queue_id =str (props .get ('queue_id')or '').strip ()

            if nid_str in target_ids :
                return True 
            if nid_int is not None and nid_int in numeric_targets :
                return True 
            if node_title and node_title in target_ids :
                return True 
            if out_id and (out_id in target_ids or (_to_int_or_default (out_id ,None )in numeric_targets )):
                return True 
            if queue_id and (queue_id in target_ids or (_to_int_or_default (queue_id ,None )in numeric_targets )):
                return True 

            if n in all_output_nodes :
                idx_1based =all_output_nodes .index (n )+1 
                if (str (idx_1based )in target_ids or 
                idx_1based in numeric_targets or 
                f"Output {idx_1based }"in target_ids or 
                f"Output_{idx_1based }"in target_ids or 
                f"Output {idx_1based }".lower ()in (x .lower ()for x in target_ids )or 
                f"Output_{idx_1based }".lower ()in (x .lower ()for x in target_ids )):
                    return True 

            if 'default'in target_ids and (not out_id or out_id =='default'):
                return True 

            return False 

        return [n for n in all_output_nodes if _matches_output (n )]

    def process_single(
        self,
        dialogue_items,
        styles,
        progress_callback=None,
        check_cancel_callback=None,
        allow_fallback_select_all=True,
        global_selected_styles=None,
        chunk_indices=None,
        preview_time_window=None,
        unit_shard=None,
        maxloop_shard=None,
        estimated_lines=0,
    ):
        """Executes the graph evaluation pipeline deterministically in a single process or worker thread.

        Processing Lifecycle:
            1. Cache Management: Flushes particle and shape vector caches unless running a subordinate chunk.
            2. Output Node Resolution: Filters active 'Output' sink nodes matching `self.target_output_id`
               (supports numeric IDs, node titles, property keys, queue identifiers, or fallback 'all').
            3. Queue Ordering: Sorts matched output nodes by 'queue_order' and node ID to ensure deterministic output.
            4. Line Tokenisation & Metrics: Parses dialogue lines through `KaraokeProcessor`, injecting font
               metrics, style references, and syllabic/character structures.
            5. Workload Unit Aggregation: Computes total work units across selected lines and base loops to
               initialise telemetry progress tracking.
            6. Nested Loop Execution: Iterates through target lines and delegates execution to `execute_loops_recursive`.
            7. Atomic Synchronization: Atomically synchronises locally buffered lines into `shared_line_counter`.

        Args:
            dialogue_items: List of raw subtitle dictionaries or pre-processed PyxisLine instances.
            styles: Dictionary mapping ASS style names to style property dictionaries.
            progress_callback: Optional callable receiving real-time progress update payloads.
            check_cancel_callback: Optional callable returning True if processing should abort.
            allow_fallback_select_all: Whether to process all lines if no lines are explicitly selected.
            global_selected_styles: Optional set of style names to restrict execution scope.
            chunk_indices: Optional set of line indices ('i') assigned to this worker chunk.
            preview_time_window: Optional tuple of (start_ms, end_ms) for viewport temporal culling.

        Returns:
            List of generated ASS line dictionaries appended to `self.all_generated_lines`.
        """
        self.all_generated_lines = []
        self.is_cancelled = False
        self._emit_seq_counter = 0
        self._active_unit_shard = unit_shard
        self._active_maxloop_shard = maxloop_shard
        self._early_abort_logged = set()
        from domain.particle_nodes import clear_particle_caches
        from domain.nodes.shape_nodes import clear_all_shape_caches
        if chunk_indices is None and unit_shard is None and maxloop_shard is None:
            clear_particle_caches()
        clear_all_shape_caches()

        output_nodes = self._resolve_target_output_nodes()

        def _get_node_sort_key(node):
            props = node.get('properties', {})
            q_ord = props.get('queue_order')
            if _is_empty_value(q_ord):
                q_ord = None
            return (_to_int_or_default(q_ord, 0), _to_int_or_default(node.get('id', 0), 0))

        output_nodes =sorted (output_nodes ,key =_get_node_sort_key )
        self ._once_cache ={}

        self._early_abort_logged = set()
        from domain.ass_parser import KaraokeProcessor 
        processor =KaraokeProcessor (self .rx ,self .ry ,self .fd ,video_x_correct_factor =getattr (self ,'video_x_correct_factor',1.0 ))

        parsed_lines =[]

        for idx ,item in enumerate (dialogue_items ,1 ):
            if is_vetoed_dialogue_item(item):
                continue
            raw_line =item ['raw']if isinstance (item ,dict )else getattr (item ,'raw','')
            metrics =item .get ('metrics')if isinstance (item ,dict )else getattr (item ,'metrics',None )
            style_name =raw_line .split (',')[3 ]if ','in raw_line else ''
            pyxis_line =processor .process_line (raw_line ,styles .get (style_name ,{}),metrics )
            if pyxis_line :
                if isinstance (item ,dict )and 'i'in item :
                    pyxis_line .i =item ['i']
                elif hasattr (item ,'i')and not isinstance (item ,dict ):
                    pyxis_line .i =item .i 
                else :
                    pyxis_line .i =idx 
                
                pyxis_line .is_selected =is_dialogue_item_selected (item )or getattr (pyxis_line ,'is_selected',False )
                parsed_lines .append (pyxis_line )

        non_comment_parsed =[l for l in parsed_lines if not is_vetoed_dialogue_item(l)]
        if global_selected_styles is not None :
            selected_styles ={str (s ).strip ()for s in global_selected_styles if str (s ).strip ()}
        else :
            selected_styles =resolve_first_style_in_order (non_comment_parsed ,allow_fallback =allow_fallback_select_all )

        selected_lines_list =[l for l in non_comment_parsed if l .is_selected ]
        if not selected_lines_list and allow_fallback_select_all and non_comment_parsed :
            non_comment_parsed [0 ].is_selected =True 
            selected_lines_list =[non_comment_parsed [0 ]]

        subtitle_line_vars = set()
        if styles and isinstance(styles, dict):
            for st_name in styles.keys():
                st_clean = str(st_name).strip()
                if st_clean.isidentifier():
                    subtitle_line_vars.add(st_clean)
        for d_item in dialogue_items:
            raw_val = d_item.get("raw") if isinstance(d_item, dict) else getattr(d_item, "raw", None)
            if isinstance(raw_val, str) and raw_val.startswith(("Dialogue:", "Comment:")):
                p_parts = raw_val.split(":", 1)[1].split(",", 9)
                if len(p_parts) >= 9:
                    for idx_f in (3, 4, 8):
                        f_str = p_parts[idx_f].strip()
                        if f_str.isidentifier():
                            subtitle_line_vars.add(f_str)




        win_min, win_max = None, None
        if preview_time_window is not None:
            try:
                w_start, w_end = float(preview_time_window[0]), float(preview_time_window[1])
                margin = 5000.0  # 5-second temporal boundary safety margin
                win_min = w_start - margin
                win_max = w_end + margin
            except Exception:
                win_min, win_max = None, None

        total_work_units = 0 
        for out_node in output_nodes :
            props =out_node .get ('properties',{})
            norm_apply_to =normalize_apply_to (props .get ('apply_to','Selected Lines'))
            loop_chain =self .trace_loop_chain (out_node )
            if not loop_chain :continue 

            base_loop =next ((l for l in loop_chain if l ['type']=='base'),None )
            base_type =base_loop ['val']if base_loop else 'line'
            _nb_str3 = str(
            (base_loop .get ('noblank')if base_loop else '')or 
            (base_loop .get ('properties',{}).get ('noblank')if base_loop else '')or 
            props .get ('noblank','No Blank')
            )
            is_noblank = "Con Blanks" not in _nb_str3 and "With" not in _nb_str3

            for pyxis_line in parsed_lines :
                if is_vetoed_dialogue_item(pyxis_line): continue
                if chunk_indices is not None and getattr(pyxis_line, 'i', None) not in chunk_indices: continue
                if norm_apply_to =="selected"and not pyxis_line .is_selected :continue 
                if norm_apply_to =="style"and str (getattr (pyxis_line ,'style_name','')or '').strip ()not in selected_styles :continue 
                if win_min is not None and (getattr(pyxis_line, 'end_time', 0.0) < win_min or getattr(pyxis_line, 'start_time', 0.0) > win_max):
                    continue

                if base_type in ['syl','char','word']:
                    units =getattr (pyxis_line ,base_type +"s",[])
                    if is_noblank :
                        cnt =sum (1 for u in units if not getattr (u ,'is_blank',False )and _has_visible_content (u ))
                    else :
                        cnt =sum (1 for u in units if _has_visible_content (u ))
                    total_work_units +=max (1 ,cnt )
                else :
                    total_work_units +=1 

        if total_work_units <1 :
            total_work_units =1 

        progress_tracker = {
            'current': 0,
            'total': total_work_units,
            'estimated_lines': int(estimated_lines or 0),
            'last_pct': 0,
            'last_time': 0.0,
        }

        for out_node in output_nodes :
            if self .is_cancelled :break 
            props =out_node .get ('properties',{})
            norm_apply_to =normalize_apply_to (props .get ('apply_to','Selected Lines'))
            loop_chain =self .trace_loop_chain (out_node )
            if not loop_chain :continue 

            if norm_apply_to =="selected":
                target_lines_list =selected_lines_list 
            elif norm_apply_to =="style":
                target_lines_list =[l for l in non_comment_parsed if str (getattr (l ,'style_name','')or '').strip ()in selected_styles ]
            else :
                target_lines_list =non_comment_parsed 

            for pyxis_line in parsed_lines :
                if self .is_cancelled :break 
                if is_vetoed_dialogue_item(pyxis_line): continue
                if chunk_indices is not None and getattr(pyxis_line, 'i', None) not in chunk_indices: continue
                if norm_apply_to =="selected"and not pyxis_line .is_selected :continue 
                if norm_apply_to =="style"and str (getattr (pyxis_line ,'style_name','')or '').strip ()not in selected_styles :continue 
                if win_min is not None and (getattr(pyxis_line, 'end_time', 0.0) < win_min or getattr(pyxis_line, 'start_time', 0.0) > win_max):
                    continue 
                line_preflight_ctx = {
                    "line": pyxis_line,
                    "l": pyxis_line,
                    "styleref": getattr(pyxis_line, "styleref", None),
                    "_subtitle_line_vars": subtitle_line_vars,
                }
                if self._should_abort_line_preflight(out_node, loop_chain, line_preflight_ctx):
                    continue
                self .execute_loops_recursive (
                loop_chain ,
                {'line':pyxis_line ,'processor':processor ,'source':self.source_metadata ,'all_lines':parsed_lines ,'selected_lines':selected_lines_list ,'target_lines':target_lines_list ,'_scoped_rnd_cache':{}, 'frame_dur': self.fd, 'fd': self.fd, 'video_x_correct_factor': getattr(self, 'video_x_correct_factor', getattr(processor, 'video_x_correct_factor', 1.0)), '_subtitle_line_vars': subtitle_line_vars},
                out_node ,
                None ,
                check_cancel_callback ,
                progress_tracker ,
                progress_callback 
                )


        if getattr (self ,'_local_line_batch',0 )>0 :
            if getattr (self ,'shared_line_counter',None )is not None :
                try :
                    with self .shared_line_counter .get_lock ():
                        self .shared_line_counter .value +=self ._local_line_batch 
                except Exception :
                    pass 
            self ._local_line_batch =0 
        return self .all_generated_lines 

    def process(
        self,
        dialogue_items,
        styles,
        progress_callback=None,
        check_cancel_callback=None,
        use_multiprocessing=True,
        preview_time_window=None
    ):
        """Master orchestrator for evaluating the node graph and compiling final ASS dialogue lines.

        Execution Architecture and Multiprocessing Pipeline:
            1. Particle & Shape Cache Pre-Warming:
               - Flushes stale memory and pre-evaluates particle generator nodes on probe contexts
                 to populate global point and image caches (`cached_particle_data`).
            2. Dialogue Filtering & Style Scoping:
               - Distinguishes dialogue events from comment lines.
               - Determines selection states and scopes active lines based on output node 'apply_to' modes.
            3. Workload Partitioning & Process Pool:
               - When multiprocessing is active (`use_multiprocessing=True`, active lines > 1, CPU cores > 1):
                 * Allocates atomic multiprocessing primitives: `shared_line_counter` and `shared_cancel_flag`.
                 * Partitions active line indices across worker processes using interleaved round-robin slicing
                   (`active_indices[w_idx::max_workers]`) to balance computational complexity evenly across cores.
                 * Spawns a background telemetry monitor thread (`_monitor_progress_loop`) computing real-time
                   throughput (lines/second) and throttling UI updates.
                 * Submits chunk payloads to `concurrent.futures.ProcessPoolExecutor` with `_worker_init`.
                 * Gathers generated line batches as futures complete, recording profiler telemetry if enabled.
               - Automatic Fallback: Catches any multiprocessing initialisation error and falls back seamlessly
                 to single-threaded execution via `process_single`.
            4. Post-Processing Sorting & Queue Assembly:
               - Dispatches 90% progress milestone ("Sorting deterministic layers...").
               - Buckets all generated line records by `queue_id`.
               - Sorts queues by minimum queue order and individual line records by `(queue_order, line_idx)`.
               - Formats and serialises ASS dialogue strings: `Dialogue: Layer,Start,End,Style,Actor,...`.
               - Records processed line indices into `self.used_line_indices`.
               - Dispatches 100% completion telemetry and returns the final line collection.

        Args:
            dialogue_items: List of raw subtitle line dictionaries from Aegisub.
            styles: Dictionary mapping style names to their ASS styling parameters.
            progress_callback: Optional callable for streaming progress payloads to the UI.
            check_cancel_callback: Optional callable returning True when the user requests cancellation.
            use_multiprocessing: Boolean flag to enable or disable parallel ProcessPoolExecutor dispatch.
            preview_time_window: Optional tuple of (start_ms, end_ms) for viewport temporal culling.

        Returns:
            List of formatted ASS dialogue lines ready for injection into Aegisub or preview rendering.
        """
        self.all_generated_lines = []
        self.is_cancelled = False

        is_stateless = self._is_graph_temporally_cullable()
        if preview_time_window is not None and not is_stateless:
            preview_time_window = None

        target_pool_workers = _get_default_worker_count()
        num_items = len(dialogue_items)

        from domain.particle_nodes import _GLOBAL_PARTICLE_PTS_CACHE, _GLOBAL_PARTICLE_IMG_CACHE, clear_particle_caches
        from domain.nodes.shape_nodes import clear_all_shape_caches
        clear_particle_caches()
        clear_all_shape_caches()

        for n_id, n_obj in self.nodes.items():
            n_type = n_obj.get('type', '')
            if n_type in ("Functions/IMG to pixels", "Functions/Particles"):
                try:
                    self.evaluate_data_node(n_id, {'j': 1, 'i': 1})
                except Exception:
                    pass

        cached_particle_data =(_GLOBAL_PARTICLE_PTS_CACHE .copy (),_GLOBAL_PARTICLE_IMG_CACHE .copy ())


        for idx, item in enumerate(dialogue_items, 1):
            if isinstance(item, dict):
                if 'i' not in item:
                    item['i'] = idx
            else:
                if not hasattr(item, 'i'):
                    setattr(item, 'i', idx)

        # Exclude ASS Comments and lines with empty/non-visible Text while preserving 1-based 'i'
        non_comment_items = [item for item in dialogue_items if not is_vetoed_dialogue_item(item)]
        has_any_selection = any(is_dialogue_item_selected(d) for d in non_comment_items)
        allow_fallback_select_all = not has_any_selection

        # Resolve single first selected style in appearance order (or first valid style as fallback)
        global_selected_styles = resolve_first_style_in_order(non_comment_items, allow_fallback=True)

        # Compute exact target line indices across active Output scopes for balanced multiprocessing
        active_outputs = self._resolve_target_output_nodes()
        active_modes = [
            normalize_apply_to((out_n.get('properties') or {}).get('apply_to', 'Selected Lines'))
            for out_n in active_outputs
        ] or ['selected']
        matched_positions, _ = resolve_target_dialogue_indices(
            non_comment_items,
            active_modes,
            allow_fallback=allow_fallback_select_all,
        )
        active_indices = [
            non_comment_items[p].get('i') if isinstance(non_comment_items[p], dict) else getattr(non_comment_items[p], 'i')
            for p in matched_positions
        ]
        num_active = len(active_indices)

        # 4-Level Adaptive Parallel Scheduler:
        #   Level 0 (Direct): Trivial workloads or graphs with mutable cross-unit state (Memory/Once).
        #   Level 1 (Line-sharded): Multiple active lines distributed round-robin (supports preview_time_window).
        #   Level 2 (Unit-sharded): 1 to (W-1) heavy lines sharded across base units (char/syl/word) via unit_shard.
        #   Level 3 (MaxLoop-sharded): 1 to (W-1) heavy lines with Main Loop=line sharded across MaxLoop/FBF iterations.
        is_spawn = _is_spawn_platform()
        pool_warm = is_persistent_pool_warm(min_workers=2)
        est_info = None
        est_lines_for_single = 0
        execution_level = 0
        max_workers = 1

        if use_multiprocessing and target_pool_workers > 1 and num_active >= 1:
            est_info = self.estimate_workload(
                non_comment_items,
                styles,
                allow_fallback_select_all=allow_fallback_select_all,
                global_selected_styles=global_selected_styles,
            )
            est_lines = int(est_info.get("estimated_lines", 0) or 0)
            est_lines_for_single = est_lines
            has_heavy = bool(
                est_info.get("has_particles", False)
                or est_info.get("has_slicer", False)
                or any(
                    str(n.get("type", "")) in ("Shape/Clipper", "Shape/IMG to Shape", "Shape/Union & Divide", "Shape/Stroke", "Functions/IMG to pixels")
                    for n in self.nodes.values()
                )
            )
            min_lines_threshold = 80 if (pool_warm or not is_spawn) else 450
            min_active_threshold = 4 if (pool_warm or not is_spawn) else 10
            worth_parallel = (est_lines >= min_lines_threshold) or has_heavy or (num_active >= min_active_threshold)

            if worth_parallel:
                if num_active >= target_pool_workers:
                    execution_level = 1
                    max_workers = min(target_pool_workers, num_active)
                elif is_stateless:
                    has_sub_unit_loop = any(
                        str(n.get("type", "")) == "Loops/Main Loop"
                        and str((n.get("properties") or {}).get("iterator", "syl")).strip().lower() in ("char", "syl", "word")
                        for n in self.nodes.values()
                    )
                    has_maxloop = any(
                        str(n.get("type", "")) == "Loops/MaxLoop"
                        for n in self.nodes.values()
                    )
                    if has_sub_unit_loop:
                        execution_level = 2
                        max_workers = target_pool_workers
                    elif has_maxloop and est_lines >= 2:
                        execution_level = 3
                        max_workers = min(target_pool_workers, est_lines)
                    elif num_active > 1:
                        execution_level = 1
                        max_workers = min(target_pool_workers, num_active)
                elif num_active > 1:
                    execution_level = 1
                    max_workers = min(target_pool_workers, num_active)

        self._last_execution_level = execution_level

        if execution_level in (1, 2, 3):
            stop_monitor = threading.Event()
            monitor_th = None
            aborted_or_failed = False
            shared_cancel_flag = None
            try:
                font_resolve_seed = {}
                if sys.platform != "win32" and isinstance(styles, dict):
                    try:
                        from infrastructure.font_resolver import resolve_font_file
                        seen_fonts = set()
                        for st_obj in styles.values():
                            if isinstance(st_obj, dict):
                                fn_val = str(st_obj.get("Fontname") or st_obj.get("fontname") or "").strip()
                                b_raw = st_obj.get("Bold") if "Bold" in st_obj else st_obj.get("bold")
                                it_raw = st_obj.get("Italic") if "Italic" in st_obj else st_obj.get("italic")
                                b_flag = str(b_raw).strip().lower() in ("1", "-1", "true") if not isinstance(b_raw, bool) else b_raw
                                it_flag = str(it_raw).strip().lower() in ("1", "-1", "true") if not isinstance(it_raw, bool) else it_raw
                                if fn_val:
                                    seen_fonts.add((fn_val, b_flag, it_flag))
                                    seen_fonts.add((fn_val, False, False))
                        seen_fonts.add(("Arial", False, False))
                        for fn_val, b_flag, it_flag in seen_fonts:
                            resolved_fp = resolve_font_file(fn_val, bold=b_flag, italic=it_flag)
                            if resolved_fp:
                                font_resolve_seed[(fn_val.lower(), b_flag, it_flag)] = resolved_fp
                    except Exception:
                        font_resolve_seed = {}

                pool, shared_line_counter, shared_cancel_flag = _get_or_create_persistent_pool(max_workers)
                self.shared_line_counter = shared_line_counter
                self.shared_cancel_flag = shared_cancel_flag

                target_out = getattr(self, 'target_output_id', None)
                payloads = []
                if execution_level == 1:
                    for w_idx in range(max_workers):
                        chunk_indices = set(active_indices[w_idx::max_workers])
                        if not chunk_indices:
                            continue
                        payloads.append({
                            "graph_data": getattr(self, 'raw_graph', {}),
                            "rx": self.rx,
                            "ry": self.ry,
                            "fd": self.fd,
                            "default_audio_source": self.default_audio_source,
                            "dialogue_items": non_comment_items,
                            "styles": styles,
                            "particle_caches": cached_particle_data,
                            "target_output_id": target_out,
                            "allow_fallback_select_all": allow_fallback_select_all,
                            "global_selected_styles": list(global_selected_styles),
                            "chunk_indices": chunk_indices,
                            "unit_shard": None,
                            "maxloop_shard": None,
                            "preview_time_window": preview_time_window,
                            "video_x_correct_factor": getattr(self, 'video_x_correct_factor', 1.0),
                            "source_metadata": self.source_metadata,
                            "font_resolve_seed": font_resolve_seed,
                        })
                elif execution_level == 2:
                    all_active_set = set(active_indices)
                    for w_idx in range(max_workers):
                        payloads.append({
                            "graph_data": getattr(self, 'raw_graph', {}),
                            "rx": self.rx,
                            "ry": self.ry,
                            "fd": self.fd,
                            "default_audio_source": self.default_audio_source,
                            "dialogue_items": non_comment_items,
                            "styles": styles,
                            "particle_caches": cached_particle_data,
                            "target_output_id": target_out,
                            "allow_fallback_select_all": allow_fallback_select_all,
                            "global_selected_styles": list(global_selected_styles),
                            "chunk_indices": all_active_set,
                            "unit_shard": (w_idx, max_workers),
                            "maxloop_shard": None,
                            "preview_time_window": preview_time_window,
                            "video_x_correct_factor": getattr(self, 'video_x_correct_factor', 1.0),
                            "source_metadata": self.source_metadata,
                            "font_resolve_seed": font_resolve_seed,
                        })
                else:
                    all_active_set = set(active_indices)
                    for w_idx in range(max_workers):
                        payloads.append({
                            "graph_data": getattr(self, 'raw_graph', {}),
                            "rx": self.rx,
                            "ry": self.ry,
                            "fd": self.fd,
                            "default_audio_source": self.default_audio_source,
                            "dialogue_items": non_comment_items,
                            "styles": styles,
                            "particle_caches": cached_particle_data,
                            "target_output_id": target_out,
                            "allow_fallback_select_all": allow_fallback_select_all,
                            "global_selected_styles": list(global_selected_styles),
                            "chunk_indices": all_active_set,
                            "unit_shard": None,
                            "maxloop_shard": (w_idx, max_workers),
                            "preview_time_window": preview_time_window,
                            "video_x_correct_factor": getattr(self, 'video_x_correct_factor', 1.0),
                            "source_metadata": self.source_metadata,
                            "font_resolve_seed": font_resolve_seed,
                        })

                if callable(progress_callback) or callable(check_cancel_callback):
                    if est_info is None:
                        est_info = self.estimate_workload(non_comment_items, styles, allow_fallback_select_all=allow_fallback_select_all, global_selected_styles=global_selected_styles)
                    est_lines = max(10, est_info.get('estimated_lines', 100))

                    has_audio = getattr(self, '_has_audio_nodes', False)
                    base_p = 25 if has_audio else 5
                    if callable(progress_callback):
                        progress_callback({
                            "percent": base_p,
                            "lines_generated": 0,
                            "speed": 0,
                            "phase": "Generating... 0 lines"
                        })

                    t_loop_start = time.perf_counter()

                    def _monitor_progress_loop():
                        last_c = 0
                        while not stop_monitor.is_set():
                            stop_monitor.wait(0.033)
                            if check_cancel_callback and check_cancel_callback():
                                shared_cancel_flag.value = True
                                self.is_cancelled = True
                            if self.is_cancelled:
                                shared_cancel_flag.value = True

                            c_lines = shared_line_counter.value
                            t_now = time.perf_counter()
                            elapsed = max(0.001, t_now - t_loop_start)
                            spd = int(c_lines / elapsed) if elapsed > 0.05 else 0
                            pct = min(89, base_p + int((89 - base_p) * (c_lines / est_lines)))
                            if callable(progress_callback) and c_lines != last_c:
                                last_c = c_lines
                                progress_callback({
                                    "percent": max(base_p, pct),
                                    "lines_generated": c_lines,
                                    "speed": spd,
                                    "phase": f"Generating... {c_lines:,} lines ({spd} l/s)" if spd > 0 else f"Generating... {c_lines:,} lines"
                                })

                    monitor_th =threading .Thread (target =_monitor_progress_loop ,daemon =True )
                    monitor_th .start ()

                completed_chunks =0 
                total_chunks =len (payloads )

                prof =None 
                if _PROFILER_ENABLED :
                    try :
                        from infrastructure.pyxis_profiler import PyxisProfiler 
                        prof =PyxisProfiler .get_active ()
                    except Exception :
                        prof =None 

                global _GLOBAL_ACTIVE_EXECUTOR 
                _GLOBAL_ACTIVE_EXECUTOR =pool 

                future_map = {
                    pool.submit(_process_line_chunk_worker, p): (
                        i + 1,
                        len(p["chunk_indices"]) if p.get("chunk_indices") is not None else len(p["dialogue_items"]),
                        time.perf_counter(),
                    )
                    for i, p in enumerate(payloads)
                }

                for future in concurrent .futures .as_completed (future_map ):
                    if self .is_cancelled or (shared_cancel_flag and shared_cancel_flag .value ):
                        aborted_or_failed =True 
                        break 
                    w_id ,line_cnt ,t_start =future_map [future ]
                    t_end =time .perf_counter ()
                    if prof :
                        prof .record_worker_chunk (w_id ,line_cnt ,t_end -t_start ,t_start ,t_end )
                    try :
                        lines_chunk =future .result ()
                        if lines_chunk :
                            self .all_generated_lines .extend (lines_chunk )
                    except Exception as fe :
                        if not self .is_cancelled :
                            print (f"[Pyxis Worker Exception] {fe }",flush =True )
                    completed_chunks +=1 

            except Exception as mp_err :
                aborted_or_failed =True 
                print (f"[Pyxis Multiprocessing Warning] Falling back to sequential mode: {mp_err }",flush =True )
                self .process_single (
                    dialogue_items ,
                    styles ,
                    progress_callback ,
                    check_cancel_callback ,
                    allow_fallback_select_all =allow_fallback_select_all ,
                    global_selected_styles =global_selected_styles ,
                    preview_time_window =preview_time_window ,
                )
            finally :
                stop_monitor .set ()
                if monitor_th and monitor_th .is_alive ():
                    monitor_th .join (timeout =0.1 )
                if aborted_or_failed or self .is_cancelled or (shared_cancel_flag and shared_cancel_flag .value ):
                    abort_global_multiprocessing ()
                else :
                    _GLOBAL_ACTIVE_EXECUTOR =None 
        else :
            if callable(progress_callback) and est_lines_for_single <= 0:
                try:
                    _est_single = self.estimate_workload(
                        non_comment_items,
                        styles,
                        allow_fallback_select_all=allow_fallback_select_all,
                        global_selected_styles=global_selected_styles,
                    )
                    est_lines_for_single = int(_est_single.get("estimated_lines", 0) or 0)
                except Exception:
                    est_lines_for_single = 0
            self.process_single(
                dialogue_items,
                styles,
                progress_callback,
                check_cancel_callback,
                allow_fallback_select_all=allow_fallback_select_all,
                global_selected_styles=global_selected_styles,
                preview_time_window=preview_time_window,
                estimated_lines=est_lines_for_single,
            )

        total_final_lines =len (self .all_generated_lines )
        if callable (progress_callback ):
            progress_callback ({
            "percent":90 ,
            "lines_generated":total_final_lines ,
            "phase":f"Sorting {total_final_lines } deterministic layers..."
            })

        prof =None 
        if _PROFILER_ENABLED :
            try :
                from infrastructure.pyxis_profiler import PyxisProfiler 
                prof =PyxisProfiler .get_active ()
            except Exception :
                prof =None 

        if prof :
            prof .start_phase ('post_process_sort')


        queues ={}
        for line in self .all_generated_lines :
            qid =line ['queue_id']
            if qid not in queues :queues [qid ]=[]
            queues [qid ].append (line )

        final_lines =[]
        if prof :
            prof .end_phase ('post_process_sort')
            prof .start_phase ('format_ass_lines')

        if callable (progress_callback ):
            progress_callback ({
            "percent":95 ,
            "lines_generated":total_final_lines ,
            "phase":f"Assembling ASS text ({total_final_lines } lines)..."
            })

        def _get_queue_sort_key(qid):
            lines = queues[qid]
            min_order = min((_to_int_or_default(l.get('queue_order', 0), 0) for l in lines), default=0)
            return (min_order, str(qid))

        for qid in sorted(queues.keys(), key=_get_queue_sort_key):
            queue = sorted(
                queues[qid],
                key=lambda x: (
                    _to_int_or_default(x.get('queue_order', 0), 0),
                    _to_int_or_default(x.get('line_idx', 0), 0),
                    _to_int_or_default(x.get('unit_idx', 0), 0),
                    _to_int_or_default(x.get('maxloop_idx', 0), 0),
                    _to_int_or_default(x.get('seq_idx', 0), 0),
                ),
            )
            for line in queue:
                st_val = format_time(int(round(line['start_time'])))
                et_val = format_time(int(round(line['end_time'])))
                ass_line = f"Dialogue: {line['layer']},{st_val},{et_val},{line['style_name']},{line['actor']},{line['margin_l']},{line['margin_r']},{line['margin_v']},{line['effect']},{line['text']}\n"
                final_lines.append(ass_line)

        if prof :
            prof .end_phase ('format_ass_lines')

        if callable (progress_callback ):
            progress_callback ({
            "percent":100 ,
            "lines_generated":len (final_lines ),
            "phase":"Completed. Transferring to Aegisub..."
            })

        self .used_line_indices = {line ['line_idx'] for line in self .all_generated_lines if line .get ('line_idx')}
        return final_lines 


def _process_line_chunk_worker(payload: dict):
    """Module-level entrypoint executed by ProcessPoolExecutor child worker processes.

    Accepts a single canonical dictionary payload containing graph topology, project
    video/frame parameters, dialogue items, styles, cached particle data, line chunk
    indices, optional unit sharding tuple (`unit_shard`), and optional viewport temporal
    culling window (`preview_time_window`).
    """
    try:
        graph_data = payload["graph_data"]
        rx = payload["rx"]
        ry = payload["ry"]
        fd = payload["fd"]
        default_audio_source = payload["default_audio_source"]
        all_dialogue_items = payload["dialogue_items"]
        styles = payload["styles"]
        particle_caches = payload["particle_caches"]
        target_output_id = payload["target_output_id"]
        allow_fallback_select_all = payload["allow_fallback_select_all"]
        global_selected_styles = payload["global_selected_styles"]
        chunk_indices = payload["chunk_indices"]
        unit_shard = payload["unit_shard"]
        maxloop_shard = payload.get("maxloop_shard")
        preview_time_window = payload["preview_time_window"]
        video_x_correct_factor = payload["video_x_correct_factor"]
        source_metadata = payload.get("source_metadata")
        font_resolve_seed = payload["font_resolve_seed"]

        if font_resolve_seed:
            try:
                from infrastructure.font_resolver import seed_resolve_cache
                seed_resolve_cache(font_resolve_seed)
            except Exception:
                pass

        from domain.particle_nodes import _GLOBAL_PARTICLE_PTS_CACHE, _GLOBAL_PARTICLE_IMG_CACHE
        _GLOBAL_PARTICLE_PTS_CACHE.clear()
        _GLOBAL_PARTICLE_IMG_CACHE.clear()
        if particle_caches:
            _GLOBAL_PARTICLE_PTS_CACHE.update(particle_caches[0])
            _GLOBAL_PARTICLE_IMG_CACHE.update(particle_caches[1])

        worker_engine = GraphEngine(
            graph_data,
            rx,
            ry,
            fd,
            default_audio_source=default_audio_source,
            video_x_correct_factor=video_x_correct_factor,
            source_metadata=source_metadata,
        )
        worker_engine.shared_line_counter = _WORKER_LINE_COUNTER
        worker_engine.shared_cancel_flag = _WORKER_CANCEL_FLAG
        if target_output_id is not None:
            worker_engine.target_output_id = target_output_id

        def check_worker_cancelled():
            return bool(_WORKER_CANCEL_FLAG and _WORKER_CANCEL_FLAG.value)

        worker_engine.process_single(
            all_dialogue_items,
            styles,
            check_cancel_callback=check_worker_cancelled,
            allow_fallback_select_all=allow_fallback_select_all,
            global_selected_styles=global_selected_styles,
            chunk_indices=chunk_indices,
            preview_time_window=preview_time_window,
            unit_shard=unit_shard,
            maxloop_shard=maxloop_shard,
        )
        return worker_engine.all_generated_lines
    except Exception:
        import traceback
        print(f"[Pyxis Worker Exception] {traceback.format_exc()}", flush=True)
        return []