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

"""Temporal manipulation, synchronisation, delays, and time conversion nodes.

This module provides the core temporal architecture of Pyxis Effector, enabling
precise keyframe scheduling, phase intervals, inter-line synchronization gaps,
rhythmic lead-in/lead-out offsets, and frame-rate conversions for ASS subtitle pipelines.
"""

import math
import re
from domain.decorators import pyxis_node, NODE_REGISTRY
from domain.utils import parse_time, format_time

def _num(val, default=0.0):
    """Safely coerces an arbitrary input into a float scalar.

    Args:
        val (Any): Input value to convert.
        default (float): Fallback value if conversion fails. Defaults to 0.0.

    Returns:
        float: Parsed floating-point representation.
    """
    try: return float(val)
    except: return default


def _eval_val(val, context, default=0.0):
    """Evaluates an expression or numeric value within the active DAG execution context.

    Resolves mathematical expressions or variable references using the engine's
    AST evaluator, falling back to direct scalar parsing or default value.

    Args:
        val (Any): Expression string or numeric value to evaluate.
        context (dict): Active DAG execution context.
        default (float): Fallback value on evaluation error or empty input.

    Returns:
        float: Evaluated numeric result.
    """
    if val is None or val == "":
        return default
    if isinstance(val, (int, float)):
        return float(val)
    val_str = str(val).strip()
    if not val_str:
        return default
    try:
        from domain.node_engine import _eval_num_expr
        return float(_eval_num_expr(val_str, context, default=default))
    except Exception:
        pass
    try:
        return float(val_str)
    except (ValueError, TypeError):
        return default


def _get_base_time(context, is_end_time=False, base=None):
    """Calculates the reference base timestamp for phase and lead delay offsets.

    Args:
        context (dict): Active DAG execution context.
        is_end_time (bool): Whether the base represents an ending boundary. Defaults to False.
        base (Any, optional): Explicit base override expression or scalar.

    Returns:
        float: Resolved base timestamp in milliseconds.
    """
    if base is not None and str(base).strip() != "":
        try: return float(_eval_val(base, context, 0.0))
        except: pass
    return 0.0


SYNC_MODE_MAP = {
    1: "order", "1": "order", "order": "order",
    2: "style", "2": "style", "style": "style",
    3: "actor", "3": "actor", "actor": "actor",
    4: "effect", "4": "effect", "effect": "effect",
    5: "layer", "5": "layer", "layer": "layer",
}


def calculate_sync_gap(context=None, direction="next", mode="order", max_gap=None):
    """Calculates the temporal gap (in milliseconds) between the active dialogue line and an adjacent line.

    Scans the dialogue sequence forwards or backwards according to matching criteria
    (visual order, identical style, actor, effect, or layer) and computes the temporal
    distance between boundaries.

    Args:
        context (dict, optional): Active DAG execution context containing line lists and state.
        direction (str | int, optional): Scan direction ('next', 'prev', 1, -1). Defaults to 'next'.
        mode (str | int, optional): Matching filter mode ('order', 'style', 'actor', 'effect', 'layer'). Defaults to 'order'.
        max_gap (float | str, optional): Maximum ceiling cap in milliseconds. Defaults to 2000.0 or context['maxgap'].

    Returns:
        float: Temporal gap in milliseconds. Returns raw negative value if lines overlap,
               or min(gap, max_gap) if lines do not overlap. Returns max_gap if no adjacent line exists.
    """
    if not isinstance(context, dict):
        context = {}

    if max_gap is None or max_gap == "":
        max_gap = context.get("maxgap", context.get("max_gap", 2000.0))
    try:
        max_gap_val = float(max_gap)
    except (ValueError, TypeError):
        max_gap_val = 2000.0

    dir_str = "next"
    if direction is not None:
        if hasattr(direction, "direction"):
            d_lower = str(getattr(direction, "direction")).strip().lower()
            if "prev" in d_lower or d_lower in ("p", "-1"):
                dir_str = "prev"
            else:
                dir_str = "next"
        elif isinstance(direction, str):
            d_lower = direction.strip().lower()
            if d_lower in ("prev", "p", "-1", "previous"):
                dir_str = "prev"
            elif d_lower in ("next", "n", "1"):
                dir_str = "next"
        elif isinstance(direction, (int, float)):
            if direction < 0:
                dir_str = "prev"
            else:
                dir_str = "next"
        elif direction is context.get("prev") or (hasattr(context.get("active_unit"), "prev") and direction is getattr(context.get("active_unit"), "prev")):
            dir_str = "prev"
        elif direction is context.get("next") or (hasattr(context.get("active_unit"), "next") and direction is getattr(context.get("active_unit"), "next")):
            dir_str = "next"

    if mode is None or mode == "":
        mode = "order"
    if isinstance(mode, (int, float)):
        mode_val = int(mode)
    else:
        m_str = str(mode).strip().lower()
        if m_str.isdigit():
            mode_val = int(m_str)
        else:
            mode_val = m_str

    canonical_mode = SYNC_MODE_MAP.get(mode_val, "order")

    line = context.get('line') or context.get('active_line')
    if not line and context.get('active_unit'):
        line = getattr(context['active_unit'], 'line', None)
    if not line:
        print(f"[Pyxis Synced Warning] calculate_sync_gap: No active line found in context. Using fallback max_gap = {max_gap_val} ms.", flush=True)
        return max_gap_val

    lines_list = context.get('all_lines') or context.get('target_lines') or context.get('selected_lines') or []
    valid_lines = [l for l in lines_list if not getattr(l, 'is_comment', False)]
    if not valid_lines:
        print(f"[Pyxis Synced Warning] calculate_sync_gap: No valid dialogue lines in context. Using fallback max_gap = {max_gap_val} ms.", flush=True)
        return max_gap_val

    curr_idx = -1
    for idx, l in enumerate(valid_lines):
        if l is line:
            curr_idx = idx
            break
    if curr_idx == -1:
        for idx, l in enumerate(valid_lines):
            if hasattr(line, 'i') and hasattr(l, 'i') and l.i == line.i:
                curr_idx = idx
                break
    if curr_idx == -1:
        for idx, l in enumerate(valid_lines):
            if getattr(l, 'start_time', None) == getattr(line, 'start_time', None) and getattr(l, 'end_time', None) == getattr(line, 'end_time', None) and getattr(l, 'text', None) == getattr(line, 'text', None):
                curr_idx = idx
                break

    if curr_idx == -1:
        line_desc = getattr(line, 'text', getattr(line, 'raw_text', str(line)))
        print(f"[Pyxis Synced Warning] calculate_sync_gap: Line '{line_desc}' could not be indexed in {len(valid_lines)} valid lines. Using fallback max_gap = {max_gap_val} ms.", flush=True)
        return max_gap_val

    target_line = None
    if dir_str == "next":
        remaining = valid_lines[curr_idx + 1:]
        if canonical_mode == "style":
            cur_style = getattr(line, 'style_name', getattr(line, 'style', ''))
            target_line = next((l for l in remaining if getattr(l, 'style_name', getattr(l, 'style', '')) == cur_style), None)
        elif canonical_mode == "actor":
            cur_actor = getattr(line, 'actor', '')
            target_line = next((l for l in remaining if getattr(l, 'actor', '') == cur_actor), None)
        elif canonical_mode == "layer":
            cur_layer = getattr(line, 'layer', 0)
            target_line = next((l for l in remaining if getattr(l, 'layer', 0) == cur_layer), None)
        elif canonical_mode == "effect":
            cur_effect = getattr(line, 'effect', '')
            target_line = next((l for l in remaining if getattr(l, 'effect', '') == cur_effect), None)
        else:  # "order"
            if curr_idx + 1 < len(valid_lines):
                target_line = valid_lines[curr_idx + 1]
    else:  # "prev"
        preceding = list(reversed(valid_lines[:curr_idx]))
        if canonical_mode == "style":
            cur_style = getattr(line, 'style_name', getattr(line, 'style', ''))
            target_line = next((l for l in preceding if getattr(l, 'style_name', getattr(l, 'style', '')) == cur_style), None)
        elif canonical_mode == "actor":
            cur_actor = getattr(line, 'actor', '')
            target_line = next((l for l in preceding if getattr(l, 'actor', '') == cur_actor), None)
        elif canonical_mode == "layer":
            cur_layer = getattr(line, 'layer', 0)
            target_line = next((l for l in preceding if getattr(l, 'layer', 0) == cur_layer), None)
        elif canonical_mode == "effect":
            cur_effect = getattr(line, 'effect', '')
            target_line = next((l for l in preceding if getattr(l, 'effect', '') == cur_effect), None)
        else:  # "order"
            if curr_idx - 1 >= 0:
                target_line = valid_lines[curr_idx - 1]

    if not target_line:
        return max_gap_val

    curr_start = float(getattr(line, 'start_time', getattr(line, 'start', 0)))
    curr_end = float(getattr(line, 'end_time', getattr(line, 'end', 0)))
    target_start = float(getattr(target_line, 'start_time', getattr(target_line, 'start', 0)))
    target_end = float(getattr(target_line, 'end_time', getattr(target_line, 'end', 0)))

    if dir_str == "next":
        raw_gap = target_start - curr_end
    else:
        raw_gap = curr_start - target_end

    raw_gap = round(raw_gap, 3)
    if raw_gap < 0:
        return raw_gap
    return min(raw_gap, max_gap_val)


class PyxisSyncHelper:
    """Hybrid callable and namespace dispatcher object for Inter-Line Synchronisation (sync).

    Supports both function invocation syntax:
        `sync(direction='next', mode='order', max_gap=2000)`
    and attribute access syntax:
        `sync.next`, `sync.prev_style`, `sync.actor`, etc.
    Additionally acts as a float-compatible scalar in arithmetic expressions.

    Attributes:
        _context (dict): Active DAG execution context.
    """

    def __init__(self, context=None):
        """Initialises the synchronisation helper with the active DAG context.

        Args:
            context (dict, optional): Active DAG execution context.
        """
        self._context = context if isinstance(context, dict) else {}

    def __call__(self, direction="next", mode="order", max_gap=None):
        """Executes explicit gap calculation with the provided parameters.

        Args:
            direction (str | int): Scan direction ('next', 'prev'). Defaults to 'next'.
            mode (str | int): Filter mode ('order', 'style', 'actor', etc.). Defaults to 'order'.
            max_gap (float, optional): Maximum ceiling cap in milliseconds.

        Returns:
            float: Evaluated temporal gap in milliseconds.
        """
        return calculate_sync_gap(self._context, direction=direction, mode=mode, max_gap=max_gap)

    def _eval_named(self, attr_name):
        """Parses compound attribute names into canonical direction and filter mode.

        Args:
            attr_name (str): Compound name (e.g. 'prev_actor', 'style', 'next').

        Returns:
            float: Evaluated synchronisation gap.
        """
        name = str(attr_name).strip().lower()
        dir_val = "next"
        mode_val = "order"

        if "prev" in name or name == "p":
            dir_val = "prev"
        elif "next" in name or name == "n":
            dir_val = "next"

        for m in ("style", "actor", "effect", "layer", "order"):
            if m in name:
                mode_val = m
                break

        return calculate_sync_gap(self._context, direction=dir_val, mode=mode_val, max_gap=None)

    def __getattr__(self, name):
        """Resolves dynamic attribute access to sync gaps.

        Args:
            name (str): Attribute name representing direction and mode.

        Returns:
            float: Calculated synchronisation gap.

        Raises:
            AttributeError: If name starts with an underscore.
        """
        if name.startswith("_"):
            raise AttributeError(name)
        return self._eval_named(name)

    def _get_default_val(self):
        """Retrieves default sync value ('next' under visual order).

        Returns:
            float: Default synchronisation gap.
        """
        return self._eval_named("next")

    def __float__(self):
        return float(self._get_default_val())

    def __int__(self):
        return int(self._get_default_val())

    def __add__(self, other):
        return float(self._get_default_val()) + float(other)

    def __radd__(self, other):
        return float(other) + float(self._get_default_val())

    def __sub__(self, other):
        return float(self._get_default_val()) - float(other)

    def __rsub__(self, other):
        return float(other) - float(self._get_default_val())

    def __mul__(self, other):
        return float(self._get_default_val()) * float(other)

    def __rmul__(self, other):
        return float(other) * float(self._get_default_val())

    def __truediv__(self, other):
        return float(self._get_default_val()) / float(other)

    def __rtruediv__(self, other):
        return float(other) / float(self._get_default_val())

    def __neg__(self):
        return -float(self._get_default_val())

    def __pos__(self):
        return float(self._get_default_val())

    def __abs__(self):
        return abs(float(self._get_default_val()))

    def __round__(self, n=None):
        return round(float(self._get_default_val()), n)

    def __repr__(self):
        return str(self._get_default_val())

    def __str__(self):
        return str(self._get_default_val())


def _get_active_unit_indices(context):
    """Detects active unit index (i) and total count (n) from the execution context.

    Inspects active syllable, character, or word units, falling back to top-level
    iterators in the context dictionary.

    Args:
        context (dict): DAG execution context.

    Returns:
        tuple[float, float]: Ordered pair (i, n) representing current index and count.
    """
    if not isinstance(context, dict):
        return 1.0, 1.0
    unit = context.get('active_unit') or context.get('unit')
    if unit is not None:
        i = getattr(unit, 'i', None)
        if i is None or i == 0:
            i = getattr(unit, 'ci', context.get('i', context.get('fx_i', 1)))
        n = getattr(unit, 'n', None)
        if n is None or n == 0:
            n = getattr(unit, 'cn', context.get('n', context.get('fx_n', 1)))
        return float(i if i is not None else 1), float(n if n is not None else 1)
    i = context.get('i', context.get('fx_i', context.get('ci', 1)))
    n = context.get('n', context.get('fx_n', context.get('cn', 1)))
    return float(i if i is not None else 1), float(n if n is not None else 1)


@pyxis_node("Time", "Lead In", ["Delay (ms)"])
def time_lead_in(*args, **kwargs):
    """Calculates lead-in phase start delay offset for entry animations.

    Evaluates the stagger time offset for incoming units:
        base + delay * (i - 1) - 200.0 ms.

    Args:
        *args: Positional arguments (context, delay, base).
        **kwargs: Keyword arguments containing 'delay_ms', 'delay', 'base', 'context'.

    Returns:
        float: Calculated timestamp in milliseconds.
    """
    if len(args) > 0 and isinstance(args[0], dict):
        context = args[0]
        delay = args[1] if len(args) > 1 else kwargs.get("delay_ms", kwargs.get("delay", kwargs.get("retraso", 40)))
        base = args[2] if len(args) > 2 else kwargs.get("base", None)
    else:
        context = kwargs.get("context", {})
        delay = args[0] if len(args) > 0 else kwargs.get("delay_ms", kwargs.get("delay", kwargs.get("retraso", 40)))
        base = args[1] if len(args) > 1 else kwargs.get("base", None)

    delay_val = _eval_val(delay, context, 40.0)
    i, _ = _get_active_unit_indices(context)
    base_val = _get_base_time(context, is_end_time=False, base=base)
    return round(base_val + delay_val * (i - 1.0) - 200.0, 3)


@pyxis_node("Time", "Lead Out", ["Delay (ms)"])
def time_lead_out(*args, **kwargs):
    """Calculates lead-out phase start delay offset for exit animations.

    Evaluates the stagger time offset for outgoing units:
        base + delay * (i - n - 1) + 200.0 ms.

    Args:
        *args: Positional arguments (context, delay, base).
        **kwargs: Keyword arguments containing 'delay_ms', 'delay', 'base', 'context'.

    Returns:
        float: Calculated timestamp in milliseconds.
    """
    if len(args) > 0 and isinstance(args[0], dict):
        context = args[0]
        delay = args[1] if len(args) > 1 else kwargs.get("delay_ms", kwargs.get("delay", kwargs.get("retraso", 40)))
        base = args[2] if len(args) > 2 else kwargs.get("base", None)
    else:
        context = kwargs.get("context", {})
        delay = args[0] if len(args) > 0 else kwargs.get("delay_ms", kwargs.get("delay", kwargs.get("retraso", 40)))
        base = args[1] if len(args) > 1 else kwargs.get("base", None)

    delay_val = _eval_val(delay, context, 40.0)
    i, n = _get_active_unit_indices(context)
    base_val = _get_base_time(context, is_end_time=True, base=base)
    return round(base_val + delay_val * (i - n - 1.0) + 200.0, 3)


@pyxis_node("Time", "Middle 1", ["Delay (ms)"])
def time_middle_1(*args, **kwargs):
    """Calculates symmetrical temporal stagger expanding outward from the centre.

    Evaluates time offsets for phonetic units split into left and right halves:
        - If i <= (n + 1) / 2: offset = delay * (i - 1) - 200.0 ms
        - Otherwise: offset = delay * (n - i + 0.5) - 200.0 ms

    Args:
        *args: Positional arguments (context, delay, base).
        **kwargs: Keyword arguments containing 'delay_ms', 'delay', 'base', 'context'.

    Returns:
        float: Calculated timestamp in milliseconds.
    """
    if len(args) > 0 and isinstance(args[0], dict):
        context = args[0]
        delay = args[1] if len(args) > 1 else kwargs.get("delay_ms", kwargs.get("delay", kwargs.get("retraso", 30)))
        base = args[2] if len(args) > 2 else kwargs.get("base", None)
    else:
        context = kwargs.get("context", {})
        delay = args[0] if len(args) > 0 else kwargs.get("delay_ms", kwargs.get("delay", kwargs.get("retraso", 30)))
        base = args[1] if len(args) > 1 else kwargs.get("base", None)

    delay_val = _eval_val(delay, context, 30.0)
    i, n = _get_active_unit_indices(context)
    base_val = _get_base_time(context, is_end_time=False, base=base)
    if i <= (n + 1.0) / 2.0:
        offset = delay_val * (i - 1.0) - 200.0
    else:
        offset = delay_val * (n - i + 0.5) - 200.0
    return round(base_val + offset, 3)


@pyxis_node("Time", "Middle 2", ["Delay (ms)"])
def time_middle_2(*args, **kwargs):
    """Calculates symmetrical temporal stagger contracting inward toward the centre.

    Evaluates time offsets for exit animations converging on the typographic centre:
        - If i >= (n + 1) / 2: offset = delay * (i - n - 1) - 200.0 ms
        - Otherwise: offset = delay * (-i + 0.5) - 200.0 ms

    Args:
        *args: Positional arguments (context, delay, base).
        **kwargs: Keyword arguments containing 'delay_ms', 'delay', 'base', 'context'.

    Returns:
        float: Calculated timestamp in milliseconds.
    """
    if len(args) > 0 and isinstance(args[0], dict):
        context = args[0]
        delay = args[1] if len(args) > 1 else kwargs.get("delay_ms", kwargs.get("delay", kwargs.get("retraso", 30)))
        base = args[2] if len(args) > 2 else kwargs.get("base", None)
    else:
        context = kwargs.get("context", {})
        delay = args[0] if len(args) > 0 else kwargs.get("delay_ms", kwargs.get("delay", kwargs.get("retraso", 30)))
        base = args[1] if len(args) > 1 else kwargs.get("base", None)

    delay_val = _eval_val(delay, context, 30.0)
    i, n = _get_active_unit_indices(context)
    base_val = _get_base_time(context, is_end_time=True, base=base)
    if i >= (n + 1.0) / 2.0:
        offset = delay_val * (i - n - 1.0) - 200.0
    else:
        offset = delay_val * (-i + 0.5) - 200.0
    return round(base_val + offset, 3)


@pyxis_node("Time", "Loop 1", ["Delay (ms)"])
def time_loop_1(*args, **kwargs):
    """Calculates temporal stagger tied to the local loop iterator j (or fx_i).

    Supports progression modes ('leadin', 'leadout', 'middle1', 'middle2')
    evaluated against the active local loop bounds j and maxj.

    Args:
        *args: Positional arguments (context, delay, mode, base).
        **kwargs: Keyword arguments containing 'delay_ms', 'mode', 'base', 'context'.

    Returns:
        float: Calculated timestamp in milliseconds.
    """
    if len(args) > 0 and isinstance(args[0], dict):
        context = args[0]
        delay = args[1] if len(args) > 1 else kwargs.get("delay_ms", kwargs.get("delay", kwargs.get("retraso", 30)))
        mode = args[2] if len(args) > 2 else kwargs.get("mode", kwargs.get("modo", "leadin"))
        base = args[3] if len(args) > 3 else kwargs.get("base", None)
    else:
        context = kwargs.get("context", {})
        delay = args[0] if len(args) > 0 else kwargs.get("delay_ms", kwargs.get("delay", kwargs.get("retraso", 30)))
        mode = args[1] if len(args) > 1 else kwargs.get("mode", kwargs.get("modo", "leadin"))
        base = args[2] if len(args) > 2 else kwargs.get("base", None)

    delay_val = _eval_val(delay, context, 30.0)
    mode_str = str(mode).strip().lower()
    j = float(context.get('fx_i', context.get('j', 1))) if isinstance(context, dict) else 1.0
    maxj = float(context.get('maxj', context.get('fx_n', 1))) if isinstance(context, dict) else 1.0
    is_end = mode_str in ["leadout", "lo"]
    base_val = _get_base_time(context, is_end_time=is_end, base=base)

    if mode_str in ["leadin", "li"]:
        offset = delay_val * (j - 1.0) - 200.0
    elif mode_str in ["leadout", "lo"]:
        offset = delay_val * (j - maxj - 1.0) + 200.0
    elif mode_str in ["middle1", "middle", "mid1"]:
        if j <= (maxj + 1.0) / 2.0:
            offset = delay_val * (j - 1.0) - 200.0
        else:
            offset = delay_val * (maxj - j + 0.5) - 200.0
    elif mode_str in ["middle2", "mid2"]:
        if j >= (maxj + 1.0) / 2.0:
            offset = delay_val * (j - maxj - 1.0) - 200.0
        else:
            offset = delay_val * (-j + 0.5) - 200.0
    else:
        offset = delay_val

    return round(base_val + offset, 3)


@pyxis_node("Time", "Loop 2", ["Delay (ms)"])
def time_loop_2(*args, **kwargs):
    """Calculates temporal stagger tied to the global loop iterator J.

    Supports progression modes ('leadin', 'leadout', 'middle1', 'middle2')
    evaluated against the global loop bounds J and maxJ.

    Args:
        *args: Positional arguments (context, delay, mode, base).
        **kwargs: Keyword arguments containing 'delay_ms', 'mode', 'base', 'context'.

    Returns:
        float: Calculated timestamp in milliseconds.
    """
    if len(args) > 0 and isinstance(args[0], dict):
        context = args[0]
        delay = args[1] if len(args) > 1 else kwargs.get("delay_ms", kwargs.get("delay", kwargs.get("retraso", 30)))
        mode = args[2] if len(args) > 2 else kwargs.get("mode", kwargs.get("modo", "leadin"))
        base = args[3] if len(args) > 3 else kwargs.get("base", None)
    else:
        context = kwargs.get("context", {})
        delay = args[0] if len(args) > 0 else kwargs.get("delay_ms", kwargs.get("delay", kwargs.get("retraso", 30)))
        mode = args[1] if len(args) > 1 else kwargs.get("mode", kwargs.get("modo", "leadin"))
        base = args[2] if len(args) > 2 else kwargs.get("base", None)

    delay_val = _eval_val(delay, context, 30.0)
    mode_str = str(mode).strip().lower()
    J = float(context.get('J', 1)) if isinstance(context, dict) else 1.0
    maxJ = float(context.get('maxJ', context.get('max_J', 1))) if isinstance(context, dict) else 1.0
    is_end = mode_str in ["leadout", "lo"]
    base_val = _get_base_time(context, is_end_time=is_end, base=base)

    if mode_str in ["leadin", "li"]:
        offset = delay_val * (J - 1.0) - 200.0
    elif mode_str in ["leadout", "lo"]:
        offset = delay_val * (J - maxJ - 1.0) + 200.0
    elif mode_str in ["middle1", "middle", "mid1"]:
        if J <= (maxJ + 1.0) / 2.0:
            offset = delay_val * (J - 1.0) - 200.0
        else:
            offset = delay_val * (maxJ - J + 0.5) - 200.0
    elif mode_str in ["middle2", "mid2"]:
        if J >= (maxJ + 1.0) / 2.0:
            offset = delay_val * (J - maxJ - 1.0) - 200.0
        else:
            offset = delay_val * (-J + 0.5) - 200.0
    else:
        offset = delay_val

    return round(base_val + offset, 3)


@pyxis_node("Time", "Ipol", ["Duration (ms)", "Points / Values", "Acceleration"])
def time_ipol(*args, **kwargs):
    """Computes non-linear segmented time intervals for multi-point transitions.

    Subdivides a given duration into discrete sequential time brackets according to
    the power acceleration law: $t_{next} = \\text{dur} \\cdot (u^{\\text{accel}})$.

    Args:
        *args: Positional arguments (context, dur, points, accel).
        **kwargs: Keyword arguments containing 'dur_ms', 'points', 'accel', 'context'.

    Returns:
        str: Comma-separated list of formatted intervals (e.g. '[0.0, 300.0], [300.0, 1000.0]').
    """
    if len(args) > 0 and (isinstance(args[0], dict) or args[0] is None):
        context = args[0] or {}
        dur = args[1] if len(args) > 1 else kwargs.get("dur_ms", kwargs.get("dur", kwargs.get("duration", None)))
        points = args[2] if len(args) > 2 else kwargs.get("points", "0, 100")
        accel = args[3] if len(args) > 3 else kwargs.get("accel", kwargs.get("acceleration", 1.0))
    else:
        context = kwargs.get("context", {})
        dur = args[0] if len(args) > 0 else kwargs.get("dur_ms", kwargs.get("dur", kwargs.get("duration", None)))
        points = args[1] if len(args) > 1 else kwargs.get("points", "0, 100")
        accel = args[2] if len(args) > 2 else kwargs.get("accel", kwargs.get("acceleration", 1.0))

    unit = context.get('active_unit') if isinstance(context, dict) else None
    default_dur = getattr(unit, 'duration', getattr(unit, 'dur', 1000)) if unit else 1000
    if dur is None or str(dur).strip() == "":
        dur = default_dur
    d_val = max(1.0, _eval_val(dur, context, default_dur))
    a_val = max(0.01, _eval_val(accel, context, 1.0))
    
    pts_str = str(points).strip()
    try:
        raw_vals = [float(_eval_val(x.strip(), context, 0.0)) for x in pts_str.split(',') if x.strip()]
    except Exception:
        raw_vals = [0.0, 100.0]
    if len(raw_vals) < 2:
        raw_vals = [0.0, 100.0]

    n_segments = len(raw_vals) - 1
    t0 = 0.0
    segments = []
    for k in range(1, n_segments + 1):
        u = k / float(n_segments)
        t_next = d_val * (u ** a_val)
        segments.append(f"[{round(t0, 1)}, {round(t_next, 1)}]")
        t0 = t_next
    return ", ".join(segments)


@pyxis_node("Time", "Offset", ["Base (ms)"])
def time_offset(*args, **kwargs):
    """Applies a linear millisecond offset to a base timestamp.

    Args:
        *args: Positional arguments (context, base, offset).
        **kwargs: Keyword arguments containing 'time_in', 'base', 'offset_ms', 'offset'.

    Returns:
        int: Offset integer timestamp in milliseconds.
    """
    if len(args) > 0 and (isinstance(args[0], dict) or args[0] is None):
        context = args[0] or {}
        base = args[1] if len(args) > 1 else kwargs.get("time_in", kwargs.get("base", kwargs.get("time", 0)))
        offset = args[2] if len(args) > 2 else kwargs.get("offset_ms", kwargs.get("offset", 0))
    else:
        context = kwargs.get("context", {})
        base = args[0] if len(args) > 0 else kwargs.get("time_in", kwargs.get("base", kwargs.get("time", 0)))
        offset = args[1] if len(args) > 1 else kwargs.get("offset_ms", kwargs.get("offset", 0))

    if base is None or str(base).strip() == "":
        unit = context.get('active_unit') if isinstance(context, dict) else None
        line = context.get('active_line') if isinstance(context, dict) else (context.get('line') if isinstance(context, dict) else None)
        if unit and getattr(unit, 'start_time', None) is not None:
            base = unit.start_time
        elif line and getattr(line, 'start_time', None) is not None:
            base = line.start_time
        else:
            base = 0.0

    base_val = _eval_val(base, context, 0.0)
    offset_val = _eval_val(offset, context, 0.0)
    return int(round(base_val + offset_val))

@pyxis_node("Time", "Duration", ["Start Time (ms)", "End Time (ms)"])
def time_duration(*args, **kwargs):
    """Calculates the non-negative duration between two timestamps in milliseconds.

    Automatically resolves missing start or end bounds from the active unit or line.

    Args:
        *args: Positional arguments (context, st, et).
        **kwargs: Keyword arguments containing 'time_in', 'time_out', 'start_time', 'end_time'.

    Returns:
        int: Evaluated duration in milliseconds: max(0, et - st).
    """
    if len(args) > 0 and (isinstance(args[0], dict) or args[0] is None):
        context = args[0] or {}
        st = args[1] if len(args) > 1 else kwargs.get("time_in", kwargs.get("start_time", kwargs.get("st", kwargs.get("start", None))))
        et = args[2] if len(args) > 2 else kwargs.get("time_out", kwargs.get("end_time", kwargs.get("et", kwargs.get("end", None))))
    else:
        context = kwargs.get("context", {})
        st = args[0] if len(args) > 0 else kwargs.get("time_in", kwargs.get("start_time", kwargs.get("st", kwargs.get("start", None))))
        et = args[1] if len(args) > 1 else kwargs.get("time_out", kwargs.get("end_time", kwargs.get("et", kwargs.get("end", None))))

    if (st is None or str(st).strip() == "") and (et is None or str(et).strip() == ""):
        unit = context.get('active_unit') if isinstance(context, dict) else (context.get('syl') if isinstance(context, dict) else None)
        if unit and getattr(unit, 'duration', None) is not None:
            return int(unit.duration)
        line = context.get('active_line') if isinstance(context, dict) else (context.get('line') if isinstance(context, dict) else None)
        if line and getattr(line, 'duration', None) is not None:
            return int(line.duration)
    st_val = _eval_val(st, context, 0.0) if st is not None and str(st).strip() != "" else 0.0
    et_val = _eval_val(et, context, 0.0) if et is not None and str(et).strip() != "" else 0.0
    return max(0, int(round(et_val - st_val)))

NODE_REGISTRY["Time/Ipol"] = time_ipol
NODE_REGISTRY["Ipol"] = time_ipol
NODE_REGISTRY["Time/Offset"] = time_offset
NODE_REGISTRY["Offset"] = time_offset
NODE_REGISTRY["Time/Duration"] = time_duration
NODE_REGISTRY["Duration"] = time_duration
NODE_REGISTRY["Time/Duración"] = time_duration
NODE_REGISTRY["Duración"] = time_duration

@pyxis_node("Time", "Parse ASS Time", ["ASS Time"])
def time_parse_ass(*args, **kwargs):
    """Converts a standard ASS timestamp string ('H:MM:SS.cs') into milliseconds.

    Args:
        *args: Positional arguments (context, ass_str).
        **kwargs: Keyword arguments containing 'ass_time', 'ass_str', 'context'.

    Returns:
        int: Timestamp parsed into integer milliseconds.
    """
    if len(args) > 0 and (isinstance(args[0], dict) or args[0] is None):
        context = args[0] or {}
        ass_str = args[1] if len(args) > 1 else kwargs.get("ass_time", kwargs.get("ass_str", ""))
    else:
        context = kwargs.get("context", {})
        ass_str = args[0] if len(args) > 0 else kwargs.get("ass_time", kwargs.get("ass_str", ""))

    from domain.property_schema import resolve_text_ref
    raw = resolve_text_ref(ass_str, context).strip() if ass_str is not None else ""
    if not raw and isinstance(context, dict):
        unit = context.get('active_unit') or context.get('syl')
        line = context.get('active_line') or context.get('line')
        if unit and getattr(unit, 'start_str', None):
            raw = str(unit.start_str)
        elif line:
            raw = str(getattr(line, 'start_str', getattr(line, 'start', '0:00:00.00')))
    return int(parse_time(raw))

@pyxis_node("Time", "Format ASS Time", ["Time (ms)"])
def time_format_ass(*args, **kwargs):
    """Formats an integer or floating-point millisecond timestamp into ASS format ('H:MM:SS.cs').

    Args:
        *args: Positional arguments (context, ms).
        **kwargs: Keyword arguments containing 'time', 'ms', 'context'.

    Returns:
        str: Formatted ASS timestamp string.
    """
    if len(args) > 0 and (isinstance(args[0], dict) or args[0] is None):
        context = args[0] or {}
        ms = args[1] if len(args) > 1 else kwargs.get("time", kwargs.get("ms", None))
    else:
        context = kwargs.get("context", {})
        ms = args[0] if len(args) > 0 else kwargs.get("time", kwargs.get("ms", None))

    if ms is None or str(ms).strip() == "":
        unit = context.get('active_unit') if isinstance(context, dict) else (context.get('syl') if isinstance(context, dict) else None)
        if unit and getattr(unit, 'start_time', None) is not None:
            ms = unit.start_time
        else:
            line = context.get('active_line') if isinstance(context, dict) else (context.get('line') if isinstance(context, dict) else None)
            if line and getattr(line, 'start_time', None) is not None:
                ms = line.start_time
            else:
                ms = 0
    val_num = _eval_val(ms, context, 0.0)
    return format_time(int(round(val_num)))

def _get_line_visual_bounds(line_obj):
    """Obtains the exact visual 2D boundaries (left, right, top, bottom) of a line.

    Extracts true vector glyph ink contours when available, falling back to
    the typographic bounding box calculated from layout metrics.

    Args:
        line_obj (PyxisLine): Dialogue line instance to inspect.

    Returns:
        tuple[float, float, float, float]: Quadruple (left, right, top, bottom) in visual coordinates.
    """
    if not line_obj:
        return 0.0, 0.0, 0.0, 0.0
    try:
        ink_obj = getattr(line_obj, 'ink', None)
        if ink_obj is not None:
            iw = float(getattr(ink_obj, 'width', 0.0))
            ih = float(getattr(ink_obj, 'height', 0.0))
            if iw > 0 or ih > 0:
                ink_l = float(getattr(ink_obj, 'left', getattr(line_obj, 'left', 0.0)))
                ink_r = float(getattr(ink_obj, 'right', getattr(line_obj, 'right', 0.0)))
                ink_t = float(getattr(ink_obj, 'top', getattr(line_obj, 'top', 0.0)))
                ink_b = float(getattr(ink_obj, 'bottom', getattr(line_obj, 'bottom', 0.0)))
                return ink_l, ink_r, ink_t, ink_b
    except Exception:
        pass
    l = float(getattr(line_obj, 'left', getattr(line_obj, 'x', 0.0) - getattr(line_obj, 'width', 0.0) / 2.0))
    r = float(getattr(line_obj, 'right', getattr(line_obj, 'x', 0.0) + getattr(line_obj, 'width', 0.0) / 2.0))
    t = float(getattr(line_obj, 'top', getattr(line_obj, 'y', 0.0) - getattr(line_obj, 'height', 0.0) / 2.0))
    b = float(getattr(line_obj, 'bottom', getattr(line_obj, 'y', 0.0) + getattr(line_obj, 'height', 0.0) / 2.0))
    return l, r, t, b


def _get_effective_avg_char_width(line_obj, next_line_obj=None, context=None, user_avg_w=None):
    """Calculates the true average character width using font engine and measured units.

    Prevents arbitrary typographic assumptions by prioritising:
        1. Direct sampling of measured character widths from line.chars.
        2. Vector ink width divided by non-whitespace character count.
        3. FontEngine measurement of the active style's 'M' glyph width.
        4. Canonical safety fallback of 15.0 px if all previous lookups fail.

    Args:
        line_obj (PyxisLine): Current dialogue line object.
        next_line_obj (PyxisLine, optional): Subsequent adjacent dialogue line object.
        context (dict, optional): Active DAG execution context.
        user_avg_w (float | str, optional): Explicit override width provided by user.

    Returns:
        float: Effective average character width in pixels.
    """
    if user_avg_w is not None and str(user_avg_w).strip() != "":
        try:
            val = float(_eval_val(user_avg_w, context, 0.0))
            if val > 0:
                return val
        except Exception:
            pass

    # 1. Direct sampling of measured character widths from line.chars and next_line.chars
    measured_widths = []
    for l_cand in (line_obj, next_line_obj):
        if l_cand and hasattr(l_cand, 'chars') and l_cand.chars:
            for ch in l_cand.chars:
                w = float(getattr(ch, 'width', 0.0))
                txt = str(getattr(ch, 'text', '')).strip()
                if w > 0 and txt:
                    measured_widths.append(w)
    if measured_widths:
        return max(1.0, sum(measured_widths) / len(measured_widths))

    # 2. Total width (ink preferred over typographic) divided by non-space character count
    total_w = 0.0
    total_chars = 0
    for l_cand in (line_obj, next_line_obj):
        if not l_cand:
            continue
        txt = str(getattr(l_cand, 'text_stripped', getattr(l_cand, 'text', ''))).replace(" ", "")
        if not txt:
            continue
        lw = 0.0
        try:
            ink = getattr(l_cand, 'ink', None)
            if ink and float(getattr(ink, 'width', 0.0)) > 0:
                lw = float(ink.width)
        except Exception:
            pass
        if lw <= 0:
            lw = float(getattr(l_cand, 'width', 0.0))
        if lw > 0:
            total_w += lw
            total_chars += len(txt)

    if total_chars > 0 and total_w > 0:
        return max(1.0, total_w / total_chars)

    # 3. Fallback using FontEngine with the line's active style reference
    try:
        from infrastructure.font_engine import FontEngine
        style = getattr(line_obj, 'styleref', None) or getattr(line_obj, 'style_override', None)
        if style:
            if hasattr(style, '__dict__'):
                s_dict = style.__dict__
            elif isinstance(style, dict):
                s_dict = style
            else:
                s_dict = {
                    "fontname": getattr(style, 'fontname', 'Arial'),
                    "fontsize": getattr(style, 'fontsize', 40.0),
                    "scale_x": getattr(style, 'scale_x', 100.0),
                    "spacing": getattr(style, 'spacing', 0.0),
                }
            ext_w = FontEngine.get_text_extents(s_dict, "M")[0]
            if ext_w > 0:
                return max(1.0, ext_w)
    except Exception:
        pass

    # 4. Canonical safety fallback if no metrics are present
    line_desc = getattr(line_obj, 'text', getattr(line_obj, 'raw_text', str(line_obj)))
    print(f"[Pyxis Synced Warning] Could not calculate typographic metrics for line '{line_desc}'. Using fallback avg_char_width = 15.0 px.", flush=True)
    return 15.0


@pyxis_node("Time", "Synced", ["Constant", "Fade (ms)", "Max Extra", "Delay Line", "Threshold"])
def time_synchronized_extra_node(context=None, *args, **kwargs):
    """Calculates dynamic inter-line synchronised extra time extension.

    Implements the multi-scenario inter-line synchronisation algorithm:
        - Detached spatial coordinates: extends line until incoming fade-out.
        - Same row horizontal continuation: adds spatial compensation based on physical gap and char width.
        - In-place replacement: coordinates char-staggered crossfade transitions.

    Args:
        context (dict, optional): Active DAG execution context.
        *args: Positional node arguments (progression_const, fade_dur, max_added_time, delay_ms, max_gap_threshold).
        **kwargs: Keyword parameters and output port specification.

    Returns:
        float: Evaluated extra time duration or extended absolute end time.
    """
    if len(args) > 0 and (isinstance(args[0], dict) or args[0] is None) and context is None:
        context = args[0]
        arg_offset = 1
    else:
        arg_offset = 0

    def _get_arg(idx, prop_key, default_val):
        if len(args) > idx and args[idx] is not None and str(args[idx]).strip() != "":
            return args[idx]
        if prop_key in kwargs and kwargs[prop_key] is not None and str(kwargs[prop_key]).strip() != "":
            return kwargs[prop_key]
        return default_val

    progression_const = _get_arg(arg_offset, "progression_const", 0)
    fade_dur = _get_arg(arg_offset + 1, "fade_dur", 300)
    max_added_time = _get_arg(arg_offset + 2, "max_added_time", 2000)
    delay = _get_arg(arg_offset + 3, "delay_ms", 250)
    max_gap_threshold = _get_arg(arg_offset + 4, "max_gap_threshold", 3000)
    avg_char_width = kwargs.get("avg_char_width", None)
    output_slot_index = int(kwargs.get("output_slot_index", 0))

    line = None
    if isinstance(context, dict):
        line = context.get('line') or context.get('active_line')
        if not line and context.get('active_unit'):
            line = getattr(context['active_unit'], 'line', None)
    if not line:
        print("[Pyxis Synced Warning] No active line found in context. Returning 0.0", flush=True)
        return 0.0

    try:
        p_const = max(0.0, float(_eval_val(progression_const, context, 0.0)))
        fade_ms = max(0.0, float(_eval_val(fade_dur, context, 300.0)))
        cap_max = max(0.0, float(_eval_val(max_added_time, context, 2000.0)))
        delay_val = max(0.0, float(_eval_val(delay, context, 250.0)))
        gap_thresh = max(0.0, float(_eval_val(max_gap_threshold, context, 3000.0)))

        text_stripped = str(getattr(line, 'text_stripped', getattr(line, 'text', ''))).replace(" ", "")
        
        active_unit = context.get('active_unit') if isinstance(context, dict) else None
        unit_type = getattr(active_unit, 'unit_type', '') if active_unit else ''
        is_char_loop = (unit_type in ('char', 'character')) or (isinstance(context, dict) and 'char' in context)
        is_syl_loop = not is_char_loop and ((unit_type == 'syl') or (isinstance(context, dict) and 'syl' in context))
        is_word_loop = not is_char_loop and not is_syl_loop and ((unit_type == 'word') or (isinstance(context, dict) and 'word' in context))

        if is_syl_loop:
            syls_list = getattr(line, 'syls', [])
            char_count = len(syls_list) if syls_list else len(text_stripped)
        elif is_word_loop:
            words_list = getattr(line, 'words', [])
            char_count = len(words_list) if words_list else 1
        elif is_char_loop and getattr(line, 'chars', None):
            char_count = len([c for c in line.chars if not str(getattr(c, 'text', '')).isspace()]) or len(line.chars)
        else:
            char_count = len(text_stripped) if text_stripped else 1

        char_count = max(1, char_count)
        p2_current = p_const * (char_count - 1 if char_count > 1 else 0) + delay_val

        mode_raw = kwargs.get("mode", None)
        if mode_raw is None and len(args) > arg_offset + 5 and args[arg_offset + 5] is not None and str(args[arg_offset + 5]).strip() != "":
            mode_raw = args[arg_offset + 5]
        if mode_raw is None:
            mode_raw = "order"
        mode = SYNC_MODE_MAP.get(str(mode_raw).strip().lower(), SYNC_MODE_MAP.get(mode_raw, "order"))

        next_line = None
        if isinstance(context, dict):
            lines_list = context.get('target_lines') or context.get('selected_lines') or context.get('all_lines') or []
            valid_lines = [l for l in lines_list if not getattr(l, 'is_comment', False)]
            if valid_lines:
                curr_idx = -1
                for idx, l in enumerate(valid_lines):
                    if l is line:
                        curr_idx = idx
                        break
                if curr_idx == -1:
                    for idx, l in enumerate(valid_lines):
                        if hasattr(line, 'i') and hasattr(l, 'i') and l.i == line.i:
                            curr_idx = idx
                            break
                if curr_idx != -1:
                    remaining = valid_lines[curr_idx + 1:]
                    if mode == "style":
                        cur_style = getattr(line, 'style_name', getattr(line, 'style', ''))
                        next_line = next((l for l in remaining if getattr(l, 'style_name', getattr(l, 'style', '')) == cur_style), None)
                    elif mode == "actor":
                        cur_actor = getattr(line, 'actor', '')
                        next_line = next((l for l in remaining if getattr(l, 'actor', '') == cur_actor), None)
                    elif mode == "layer":
                        cur_layer = getattr(line, 'layer', 0)
                        next_line = next((l for l in remaining if getattr(l, 'layer', 0) == cur_layer), None)
                    elif mode == "effect":
                        cur_effect = getattr(line, 'effect', '')
                        next_line = next((l for l in remaining if getattr(l, 'effect', '') == cur_effect), None)
                    else: # "order"
                        if curr_idx + 1 < len(valid_lines):
                            next_line = valid_lines[curr_idx + 1]
                else:
                    line_desc = getattr(line, 'text', getattr(line, 'raw_text', str(line)))
                    print(f"[Pyxis Synced Warning] Current line '{line_desc}' (i={getattr(line, 'i', '?')}) could not be indexed in {len(valid_lines)} valid lines.", flush=True)
            if not next_line and context.get('next_line'):
                next_line = context.get('next_line')

        curr_end = float(getattr(line, 'end_time', getattr(line, 'end', 0)))

        if not next_line:
            final_extra = round(min(cap_max, max(0.0, p2_current)), 2)
            if output_slot_index == 1:
                return round(curr_end + final_extra, 2)
            return final_extra

        next_start = float(getattr(next_line, 'start_time', getattr(next_line, 'start', 0)))
        gap_between_lines = next_start - curr_end

        if gap_between_lines < delay_val:
            if output_slot_index == 1:
                return curr_end
            return 0.0

        if gap_between_lines > gap_thresh:
            final_extra = round(min(cap_max, max(0.0, p2_current)), 2)
            print(f"[Pyxis Synced Info] Line gap ({gap_between_lines:.1f} ms) exceeds threshold ({gap_thresh:.1f} ms). Using exit progression P2_current = {final_extra} ms.", flush=True)
            if output_slot_index == 1:
                return round(curr_end + final_extra, 2)
            return final_extra

        next_text = str(getattr(next_line, 'text_stripped', getattr(next_line, 'text', ''))).replace(" ", "")
        if is_syl_loop:
            next_syls = getattr(next_line, 'syls', [])
            next_char_count = len(next_syls) if next_syls else len(next_text)
        elif is_word_loop:
            next_words = getattr(next_line, 'words', [])
            next_char_count = len(next_words) if next_words else 1
        elif is_char_loop and getattr(next_line, 'chars', None):
            next_char_count = len([c for c in next_line.chars if not str(getattr(c, 'text', '')).isspace()]) or len(next_line.chars)
        else:
            next_char_count = len(next_text) if next_text else 1

        next_char_count = max(1, next_char_count)
        p2_next = p_const * (next_char_count - 1 if next_char_count > 1 else 0)
        transition_duration = (p2_current + p2_next) / 2.0

        # Obtain precise character width using font metrics or ink metrics
        avg_w = _get_effective_avg_char_width(line, next_line, context, avg_char_width)

        # Use exact 2D visual contour ink bounds (falling back to typographic box if ink not computed)
        curr_left, curr_right, curr_top, curr_bottom = _get_line_visual_bounds(line)
        next_left, next_right, next_top, next_bottom = _get_line_visual_bounds(next_line)

        curr_h = max(1.0, curr_bottom - curr_top)
        next_h = max(1.0, next_bottom - next_top)
        mean_h = (curr_h + next_h) / 2.0

        # 1. Vertical relationship check (overlap tolerance based on line height)
        v_overlap = min(curr_bottom, next_bottom) - max(curr_top, next_top)
        is_same_row = (v_overlap > -0.25 * mean_h)

        # Check explicit position / alignment coordinates
        align_curr = int(getattr(line, 'align', 2))
        align_next = int(getattr(next_line, 'align', 2))
        pos_curr_defined = bool(getattr(line, 'has_pos', False) or getattr(line, '_pos_x', None) is not None)
        pos_next_defined = bool(getattr(next_line, 'has_pos', False) or getattr(next_line, '_pos_x', None) is not None)

        # Detect if positions or vertical anchors are distinctly detached
        if pos_curr_defined and pos_next_defined:
            curr_py = float(getattr(line, 'pos_y', getattr(line, 'y', 0.0)))
            next_py = float(getattr(next_line, 'pos_y', getattr(next_line, 'y', 0.0)))
            if abs(curr_py - next_py) > 0.5 * mean_h:
                is_same_row = False

        if not is_same_row:
            # Escenario 1: Sin relación espacial (ocupan lugares distintos de pantalla).
            # Se omite la progresión de caracteres (P2 = 0); se extiende la línea hasta el fade-out de entrada.
            ideal_end_time = next_start - fade_ms
        else:
            # Ambas líneas comparten la misma franja vertical.
            # Escenario 3: Continuación horizontal secuencial (misma fila contigua con brecha espacial positiva).
            horizontal_gap = next_left - curr_right
            if horizontal_gap > 0:
                spatial_compensation_time = (horizontal_gap / avg_w) * p_const
                ideal_end_time = next_start + transition_duration + spatial_compensation_time - fade_ms
            else:
                # Escenario 2: Reemplazo / Mismo espacio o anclaje común (ej. ambas \an4, \an6 o centradas).
                # Se activa la progresión por caracteres de transición para coordinar el reemplazo, sin salto espacial falso.
                ideal_end_time = next_start + transition_duration - fade_ms

        extra_time_needed = ideal_end_time - curr_end
        final_extra_time = min(cap_max, max(0.0, extra_time_needed))

        if output_slot_index == 1:
            return round(curr_end + final_extra_time, 2)
        return round(final_extra_time, 2)
    except Exception as e:
        import traceback
        line_desc = getattr(line, 'text', getattr(line, 'raw_text', str(line)))
        print(f"[Pyxis Synced Error] Exception evaluating synchronized extra time for line '{line_desc}': {e}", flush=True)
        traceback.print_exc()
        return 0.0



@pyxis_node("Time", "Time to Frame", ["Time (ms)", "Frame Dur (ms)"])
def time_to_frame_node(*args, **kwargs):
    """Converts a millisecond timestamp or duration into an integer frame count or timeline frame index.

    Rounding Modes ('mode'):
        - 'Ceil': Rounds upward, ideal for frame duration quantities (ceil(time / frame_dur)).
        - 'Floor': Rounds downward, ideal for 0-based frame indices along the timeline (floor(time / frame_dur)).
        - 'Round': Rounds to the nearest discrete video frame (round(time / frame_dur)).

    Source Channels ('source'):
        - 'Custom': Explicit user value from socket or widget.
        - 'Start': Active unit or line start timestamp.
        - 'End': Active unit or line end timestamp.
        - 'Dur': Active unit or line duration.

    Args:
        *args: Positional arguments (context, time_val, frame_dur).
        **kwargs: Keyword arguments containing 'time_val', 'time', 'frame_dur', 'mode', 'source', 'context'.

    Returns:
        int: Discrete frame number or frame duration count.
    """
    if len(args) > 0 and isinstance(args[0], dict):
        context = args[0]
        time_val = args[1] if len(args) > 1 else kwargs.get("time_val", kwargs.get("time", 0))
        frame_dur = args[2] if len(args) > 2 else kwargs.get("frame_dur", None)
    else:
        context = kwargs.get("context", {})
        time_val = args[0] if len(args) > 0 else kwargs.get("time_val", kwargs.get("time", 0))
        frame_dur = args[1] if len(args) > 1 else kwargs.get("frame_dur", None)

    if time_val == "" or time_val is None:
        time_val = kwargs.get("time_val", kwargs.get("time", 0))
    if frame_dur == "" or frame_dur is None:
        frame_dur = kwargs.get("frame_dur", None)

    mode = str(kwargs.get("mode", "Ceil")).strip().lower()
    source = str(kwargs.get("source", "Custom")).strip().lower()

    unit = context.get('active_unit') if isinstance(context, dict) else None
    line = context.get('active_line') or (context.get('line') if isinstance(context, dict) else None)

    resolved_time = None
    if source in ("start", "start time", "inicio", "st"):
        if unit and getattr(unit, 'start_time', None) is not None:
            resolved_time = float(unit.start_time)
        elif line and getattr(line, 'start_time', None) is not None:
            resolved_time = float(line.start_time)
    elif source in ("end", "end time", "fin", "et"):
        if unit and getattr(unit, 'end_time', None) is not None:
            resolved_time = float(unit.end_time)
        elif line and getattr(line, 'end_time', None) is not None:
            resolved_time = float(line.end_time)
    elif source in ("dur", "duration", "duración"):
        if unit and getattr(unit, 'duration', getattr(unit, 'dur', None)) is not None:
            resolved_time = float(getattr(unit, 'duration', getattr(unit, 'dur', 0)))
        elif line and getattr(line, 'duration', None) is not None:
            resolved_time = float(line.duration)

    if resolved_time is None:
        raw_val = time_val if (time_val is not None and str(time_val).strip() != "") else kwargs.get("time", 0)
        raw_str = str(raw_val).strip()
        if ":" in raw_str and "." in raw_str:
            resolved_time = float(parse_time(raw_str))
        else:
            resolved_time = float(_eval_val(raw_val, context, 0.0))

    from domain.source_metadata import DEFAULT_FRAME_DUR_MS, get_active_step_dur_ms

    raw_fd = frame_dur if (frame_dur is not None and str(frame_dur).strip() != "") else kwargs.get("frame_dur", None)
    if raw_fd is not None and str(raw_fd).strip() != "":
        fd = float(_eval_val(raw_fd, context, DEFAULT_FRAME_DUR_MS))
    else:
        fd = get_active_step_dur_ms(context)

    fd = max(0.001, fd)

    if "floor" in mode or "pos" in mode or "suelo" in mode:
        return int(math.floor(resolved_time / fd))
    elif "round" in mode or "cercano" in mode or "redondeo" in mode:
        return int(round(resolved_time / fd))
    else:
        return int(math.ceil(resolved_time / fd))


@pyxis_node("Time", "Frame to Time", ["Frames (f)", "Frame Dur (ms)"])
def frame_to_time_node(*args, **kwargs):
    """Converts a frame count into milliseconds, ASS timestamp string, or seconds.

    Output Formats ('format'):
        - 'MS': Numeric milliseconds (e.g. 2502.48).
        - 'HMS': Formatted ASS timestamp string 'H:MM:SS.cs' (e.g. 0:00:02.50).
        - 'SEC': Floating-point seconds (e.g. 2.502).

    Source Channels ('source'):
        - 'Custom': User-provided frame quantity from socket or widget.
        - 'j': Active local loop iteration counter context['j'].
        - 'J': Active global loop iteration counter context['J'].
        - 'i': Active phonetic unit index unit.i.
        - 'iter': Named iterator variable from context.

    Args:
        *args: Positional arguments (context, frames, frame_dur).
        **kwargs: Keyword arguments containing 'frames', 'frame_dur', 'format', 'source', 'context'.

    Returns:
        float | str: Evaluated timestamp as a numeric scalar or formatted ASS string.
    """
    if len(args) > 0 and isinstance(args[0], dict):
        context = args[0]
        frames = args[1] if len(args) > 1 else kwargs.get("frames", 1)
        frame_dur = args[2] if len(args) > 2 else kwargs.get("frame_dur", None)
    else:
        context = kwargs.get("context", {})
        frames = args[0] if len(args) > 0 else kwargs.get("frames", 1)
        frame_dur = args[1] if len(args) > 1 else kwargs.get("frame_dur", None)

    if frames == "" or frames is None:
        frames = kwargs.get("frames", 1)
    if frame_dur == "" or frame_dur is None:
        frame_dur = kwargs.get("frame_dur", None)

    format_mode = str(kwargs.get("format", "MS")).strip().lower()
    output_slot_index = kwargs.get("output_slot_index", 0)
    raw_source = str(kwargs.get("source", "Custom")).strip()
    source_lower = raw_source.lower()

    unit = context.get('active_unit') if isinstance(context, dict) else None

    resolved_frames = None
    if source_lower in ("iter", "iterator", "loop"):
        iter_key = str(kwargs.get("iter_name", "")).strip()
        if not iter_key:
            iter_key = "j"
        if isinstance(context, dict) and iter_key in context:
            resolved_frames = float(_num(context[iter_key], 1.0))
        else:
            resolved_frames = float(_eval_val(iter_key, context, 1.0))
    elif raw_source == "J" or "(J)" in raw_source:
        resolved_frames = float(context.get('J', 1)) if isinstance(context, dict) else 1.0
    elif raw_source == "j" or "(j)" in raw_source or source_lower in ("j", "loop (j)"):
        resolved_frames = float(context.get('j', context.get('fx_i', 1))) if isinstance(context, dict) else 1.0
    elif source_lower in ("i", "index"):
        resolved_frames = float(getattr(unit, 'i', context.get('i', 1))) if unit else float(context.get('i', 1) if isinstance(context, dict) else 1.0)

    if resolved_frames is None:
        raw_val = frames if (frames is not None and str(frames).strip() != "") else kwargs.get("frames", 1)
        resolved_frames = float(_eval_val(raw_val, context, 1.0))

    from domain.source_metadata import DEFAULT_FRAME_DUR_MS, get_active_step_dur_ms

    raw_fd = frame_dur if (frame_dur is not None and str(frame_dur).strip() != "") else kwargs.get("frame_dur", None)
    if raw_fd is not None and str(raw_fd).strip() != "":
        fd = float(_eval_val(raw_fd, context, DEFAULT_FRAME_DUR_MS))
    else:
        fd = get_active_step_dur_ms(context)

    fd = max(0.001, fd)
    ms = resolved_frames * fd

    if output_slot_index == 1:
        return format_time(int(round(ms)))

    if "hms" in format_mode or "ass" in format_mode or "timestamp" in format_mode:
        return format_time(int(round(ms)))
    elif "ms" in format_mode or "mili" in format_mode:
        return round(ms, 2)
    elif "sec" in format_mode or "seg" in format_mode or format_mode == "s":
        return round(ms / 1000.0, 3)
    else:
        return round(ms, 2)


# ==============================================================================
# Retime (Phonetic Re-timing & \t Mapping)
# ==============================================================================

def _format_clean_scalar(val):
    """Formats a numeric scalar cleanly without trailing decimal zeros.

    Args:
        val (int | float | str): Input numeric value.

    Returns:
        str: Clean string representation (e.g. '100' instead of '100.0').
    """
    try:
        f = float(val)
        if f.is_integer():
            return str(int(f))
        return f"{round(f, 2):.2f}".rstrip('0').rstrip('.')
    except:
        return str(val)

def _resolve_unit_and_line_times(context):
    """Extracts phonetic timestamps globally (video timeline) and locally (relative to eff_line_st).

    Resolves start, end, and duration boundaries across dialogue lines, active effects,
    syllables, words, and individual characters to construct a unified temporal reference dictionary.

    Args:
        context (dict): DAG execution context containing active units, lines, and effect overrides.

    Returns:
        dict[str, float]: Dictionary containing resolved local and global boundary timestamps.
    """
    unit = context.get('active_unit') if isinstance(context, dict) else None
    line = context.get('active_line') or (context.get('line') if isinstance(context, dict) else None)
    if not line and unit and getattr(unit, 'line', None):
        line = getattr(unit, 'line')

    line_st = float(getattr(line, 'start_time', 0.0)) if line else 0.0
    line_et = float(getattr(line, 'end_time', 0.0)) if line else 0.0
    line_dur = float(getattr(line, 'duration', max(0.0, line_et - line_st))) if line else 0.0

    eff_line_st = line_st
    eff_line_et = line_et
    eff_line_dur = line_dur

    if isinstance(context, dict):
        for k in ('fx_st', 'effect_st', 'fx_start_time'):
            if k in context and context[k] is not None:
                eff_line_st = float(context[k])
                break
        for k in ('fx_et', 'effect_et', 'fx_end_time'):
            if k in context and context[k] is not None:
                eff_line_et = float(context[k])
                break
        for k in ('fx_dur', 'effect_dur', 'dur', 'duration'):
            if k in context and context[k] is not None:
                eff_line_dur = float(context[k])
                break

    if eff_line_dur <= 0.0:
        eff_line_dur = max(0.0, eff_line_et - eff_line_st) if (eff_line_et > eff_line_st) else line_dur
    if eff_line_dur <= 0.0:
        eff_line_dur = 1000.0

    if line_dur <= 0.0:
        line_dur = eff_line_dur

    # Syllable timestamps
    syl = context.get('syl') if isinstance(context, dict) else None
    if not syl and unit:
        if getattr(unit, 'unit_type', None) == 'char':
            syl = getattr(unit, 'syl', None)
        elif getattr(unit, 'unit_type', None) != 'word':
            syl = unit

    raw_syl_st = float(getattr(syl, 'start_time', 0.0)) if syl else 0.0
    raw_syl_et = float(getattr(syl, 'end_time', 0.0)) if syl else 0.0
    syl_dur = float(getattr(syl, 'duration', getattr(syl, 'dur', 0.0))) if syl else line_dur
    if syl_dur <= 0.0 and raw_syl_et > raw_syl_st:
        syl_dur = raw_syl_et - raw_syl_st

    syl_st_rel = raw_syl_st
    syl_st_global = line_st + syl_st_rel
    syl_et_rel = syl_st_rel + syl_dur
    syl_et_global = syl_st_global + syl_dur
    syl_st_local = (line_st - eff_line_st) + syl_st_rel
    syl_et_local = syl_st_local + syl_dur

    # Character timestamps
    char = context.get('char') if isinstance(context, dict) else None
    if not char and unit and getattr(unit, 'unit_type', None) in ('char', 'character'):
        char = unit

    if char:
        raw_char_st = float(getattr(char, 'start_time', 0.0))
        raw_char_et = float(getattr(char, 'end_time', 0.0))
        char_dur = float(getattr(char, 'duration', getattr(char, 'dur', 0.0)))
        if char_dur <= 0.0 and raw_char_et > raw_char_st:
            char_dur = raw_char_et - raw_char_st
        char_st_global = syl_st_global + raw_char_st
        char_st_local = syl_st_local + raw_char_st
        char_et_global = char_st_global + char_dur
        char_et_local = char_st_local + char_dur
    else:
        char_st_global = syl_st_global
        char_et_global = syl_et_global
        char_st_local = syl_st_local
        char_et_local = syl_et_local

    # Word timestamps
    word = context.get('word') if isinstance(context, dict) else None
    if not word and unit and getattr(unit, 'unit_type', None) in ('word',):
        word = unit

    if word:
        raw_word_st = float(getattr(word, 'start_time', 0.0))
        raw_word_et = float(getattr(word, 'end_time', 0.0))
        word_dur = float(getattr(word, 'duration', getattr(word, 'dur', 0.0)))
        if word_dur <= 0.0 and raw_word_et > raw_word_st:
            word_dur = raw_word_et - raw_word_st
        word_st_global = line_st + raw_word_st
        word_st_local = (line_st - eff_line_st) + raw_word_st
        word_et_global = word_st_global + word_dur
        word_et_local = word_st_local + word_dur
    else:
        word_st_global = syl_st_global
        word_et_global = syl_et_global
        word_st_local = syl_st_local
        word_et_local = syl_et_local

    return {
        'line_st': line_st,
        'line_et': line_et,
        'line_dur': line_dur,
        'eff_line_st': eff_line_st,
        'eff_line_et': eff_line_et,
        'eff_line_dur': eff_line_dur,
        'syl_st_global': syl_st_global, 'syl_et_global': syl_et_global,
        'syl_st_local': syl_st_local, 'syl_et_local': syl_et_local,
        'syl_dur': syl_dur,
        'word_st_global': word_st_global, 'word_et_global': word_et_global,
        'word_st_local': word_st_local, 'word_et_local': word_et_local,
        'char_st_global': char_st_global, 'char_et_global': char_et_global,
        'char_st_local': char_st_local, 'char_et_local': char_et_local,
    }


def _resolve_phase_interval(phase_name, times_dict, custom_st=0.0, custom_et=0.0, off_in=0.0, off_out=0.0, is_global=False):
    """Resolves the final interval [T1, T2] according to the specified phonetic retime mode.

    Args:
        phase_name (str): Name of the phase mode (e.g. 'syl', 'char', 'word', 'line', 'leadin', 'leadout', 'abs', 'pct').
        times_dict (dict): Reference timestamps dictionary resolved by _resolve_unit_and_line_times.
        custom_st (float, optional): Custom start timestamp for 'custom' mode.
        custom_et (float, optional): Custom end timestamp for 'custom' mode.
        off_in (float, optional): Start offset in milliseconds.
        off_out (float, optional): End offset in milliseconds.
        is_global (bool, optional): If True, returns absolute video timeline timestamps (for Start/End Time ports);
                                    if False, returns line-relative timestamps (for ASS \\t(...) tags).

    Returns:
        tuple[float, float]: Ordered pair (T1, T2) in milliseconds.
    """
    p = str(phase_name or "syl").strip().lower().replace("_", "").replace(" ", "").replace("-", "")
    line_st = times_dict['line_st']
    line_et = times_dict['line_et']
    eff_line_st = times_dict['eff_line_st']
    eff_line_dur = times_dict['eff_line_dur']
    syl_dur = times_dict['syl_dur']

    if is_global:
        st_base = times_dict['syl_st_global']
        et_base = times_dict['syl_et_global']
        l_st = line_st
        l_et = line_et

        if p in ("syl", "sylactive", "syllable", "silaba", "sílaba"):
            return round(st_base + off_in, 2), round(et_base + off_out, 2)
        elif p in ("char", "charactive", "character", "caracter", "carácter"):
            return round(times_dict['char_st_global'] + off_in, 2), round(times_dict['char_et_global'] + off_out, 2)
        elif p in ("word", "wordactive", "palabra"):
            return round(times_dict['word_st_global'] + off_in, 2), round(times_dict['word_et_global'] + off_out, 2)
        elif p in ("active",):
            return round(st_base + off_in, 2), round(et_base + off_out, 2)
        elif p in ("presyl",):
            return round(st_base + off_in, 2), round(st_base + off_out, 2)
        elif p in ("postsyl",):
            return round(et_base + off_in, 2), round(et_base + off_out, 2)
        elif p in ("line", "linea", "línea"):
            return round(l_st + off_in, 2), round(l_et + off_out, 2)
        elif p in ("preline",):
            return round(l_st + off_in, 2), round(l_st + off_out, 2)
        elif p in ("postline",):
            return round(l_et + off_in, 2), round(l_et + off_out, 2)
        elif p in ("start2syl", "starttosyl", "leadin"):
            return round(l_st + off_in, 2), round(st_base + off_out, 2)
        elif p in ("syl2end", "syltoend", "leadout"):
            return round(et_base + off_in, 2), round(l_et + off_out, 2)
        elif p in ("set", "abs", "absolute", "absoluto"):
            return round(off_in, 2), round(off_out, 2)
        elif p in ("sylpct", "pct", "porcentaje"):
            return round(st_base + (off_in * syl_dur / 100.0), 2), round(st_base + (off_out * syl_dur / 100.0), 2)
        elif p in ("custom", "personalizado"):
            return round(float(custom_st) + off_in, 2), round(float(custom_et) + off_out, 2)
        else:
            return round(st_base + off_in, 2), round(et_base + off_out, 2)
    else:
        st_base = times_dict['syl_st_local']
        et_base = times_dict['syl_et_local']
        orig_st_rel = line_st - eff_line_st
        orig_et_rel = line_et - eff_line_st

        if p in ("syl", "sylactive", "syllable", "silaba", "sílaba"):
            return round(st_base + off_in, 2), round(et_base + off_out, 2)
        elif p in ("char", "charactive", "character", "caracter", "carácter"):
            return round(times_dict['char_st_local'] + off_in, 2), round(times_dict['char_et_local'] + off_out, 2)
        elif p in ("word", "wordactive", "palabra"):
            return round(times_dict['word_st_local'] + off_in, 2), round(times_dict['word_et_local'] + off_out, 2)
        elif p in ("active",):
            return round(st_base + off_in, 2), round(et_base + off_out, 2)
        elif p in ("presyl",):
            return round(st_base + off_in, 2), round(st_base + off_out, 2)
        elif p in ("postsyl",):
            return round(et_base + off_in, 2), round(et_base + off_out, 2)
        elif p in ("line", "linea", "línea"):
            return round(0.0 + off_in, 2), round(eff_line_dur + off_out, 2)
        elif p in ("preline",):
            return round(orig_st_rel + off_in, 2), round(orig_st_rel + off_out, 2)
        elif p in ("postline",):
            return round(orig_et_rel + off_in, 2), round(orig_et_rel + off_out, 2)
        elif p in ("start2syl", "starttosyl", "leadin"):
            return round(orig_st_rel + off_in, 2), round(st_base + off_out, 2)
        elif p in ("syl2end", "syltoend", "leadout"):
            return round(et_base + off_in, 2), round(orig_et_rel + off_out, 2)
        elif p in ("set", "abs", "absolute", "absoluto"):
            return round(off_in, 2), round(off_out, 2)
        elif p in ("sylpct", "pct", "porcentaje"):
            return round(st_base + (off_in * syl_dur / 100.0), 2), round(st_base + (off_out * syl_dur / 100.0), 2)
        elif p in ("custom", "personalizado"):
            return round(float(custom_st) + off_in, 2), round(float(custom_et) + off_out, 2)
        else:
            return round(st_base + off_in, 2), round(et_base + off_out, 2)


def eval_retime_node(context=None, *args, **kwargs):
    """Evaluates the Retime node, rescaling timestamps and \\t(...) blocks according to selected mode.

    Maps animation blocks and start/end line times to phonetic phases (syllable, character,
    word, line, lead-in, lead-out) with optional acceleration curve and millisecond offsets.

    Args:
        context (dict, optional): DAG execution context containing unit and line metadata.
        *args: Positional node arguments.
        **kwargs: Keyword arguments containing 'tags', 'phase', 'offset_in', 'offset_out', 'accel', etc.

    Returns:
        str | float: Formatted ASS tag string (slot 0) or numeric timestamp/duration (slots 1, 2, 3).
    """
    if len(args) > 0 and isinstance(args[0], dict) and context is None:
        context = args[0]

    raw_tags = str(kwargs.get("tags", kwargs.get("in_0", kwargs.get("in", kwargs.get("Tags or \\t", kwargs.get("tags or \\t", kwargs.get(r"\t In", kwargs.get(r"\t in", kwargs.get("t_in", kwargs.get("tags_in", "")))))))))).strip()
    if not raw_tags and len(args) > 0:
        if isinstance(args[0], str):
            raw_tags = args[0].strip()
        elif len(args) > 1 and isinstance(args[1], str):
            raw_tags = args[1].strip()
    raw_phase = str(kwargs.get("phase", kwargs.get("fase", kwargs.get("mode", "syl")))).strip()
    raw_off_in = kwargs.get("offset_in", kwargs.get("off_in", kwargs.get("in_1", 0.0)))
    raw_off_out = kwargs.get("offset_out", kwargs.get("off_out", kwargs.get("in_2", 0.0)))
    raw_accel = kwargs.get("accel", kwargs.get("acceleration", kwargs.get("in_3", 1.0)))
    custom_st = kwargs.get("custom_start", 0.0)
    custom_et = kwargs.get("custom_end", 0.0)
    output_slot_index = int(kwargs.get("output_slot_index", 0))

    off_in = float(_eval_val(raw_off_in, context, 0.0))
    off_out = float(_eval_val(raw_off_out, context, 0.0))
    accel = float(_eval_val(raw_accel, context, 1.0))

    times_dict = _resolve_unit_and_line_times(context or {})

    # Slots 1 & 2 (Start Time & End Time): return global times for Output ASS headers
    if output_slot_index in (1, 2, 3):
        global_t1, global_t2 = _resolve_phase_interval(raw_phase, times_dict, custom_st=custom_st, custom_et=custom_et, off_in=off_in, off_out=off_out, is_global=True)
        if output_slot_index == 1:
            return global_t1
        elif output_slot_index == 2:
            return global_t2
        elif output_slot_index == 3:
            return round(max(0.0, global_t2 - global_t1), 2)

    # Slot 0 (\t Out): always operates in the local space of the dialogue line
    local_t1, local_t2 = _resolve_phase_interval(raw_phase, times_dict, custom_st=custom_st, custom_et=custom_et, off_in=off_in, off_out=off_out, is_global=False)

    if not raw_tags:
        return ""

    # Re-timing of \t(...) blocks
    t_regex = re.compile(r'\\t\(\s*(?:(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*,)?\s*(?:(-?\d+(?:\.\d+)?)\s*,)?\s*([^\)]*)\)')

    def _retime_t_match(m):
        orig_t1 = m.group(1)
        orig_t2 = m.group(2)
        orig_accel = m.group(3)
        inner_tags = (m.group(4) or "").strip()

        # If user specified accel in kwargs != 1.0, it takes priority; otherwise preserves orig_accel
        used_accel = accel if abs(accel - 1.0) > 1e-4 else (float(orig_accel) if orig_accel else 1.0)
        accel_str = f"{_format_clean_scalar(used_accel)}," if abs(used_accel - 1.0) > 1e-4 else ""

        if orig_t1 is not None and orig_t2 is not None:
            # Shift relative times to the local_t1 window
            mapped_t1 = round(local_t1 + float(orig_t1), 2)
            mapped_t2 = round(local_t1 + float(orig_t2), 2)
            t1_str = _format_clean_scalar(mapped_t1)
            t2_str = _format_clean_scalar(mapped_t2)
            return f"\\t({t1_str},{t2_str},{accel_str}{inner_tags})"
        else:
            # \t sin tiempos especificados: asigna la ventana completa de la fase
            t1_str = _format_clean_scalar(local_t1)
            t2_str = _format_clean_scalar(local_t2)
            return f"\\t({t1_str},{t2_str},{accel_str}{inner_tags})"

    if r"\t(" in raw_tags:
        retimed_tags = t_regex.sub(_retime_t_match, raw_tags)
        return retimed_tags
    else:
        # Cadena de tags planos: envuelve en \t(...)
        accel_str = f"{_format_clean_scalar(accel)}," if abs(accel - 1.0) > 1e-4 else ""
        t1_str = _format_clean_scalar(local_t1)
        t2_str = _format_clean_scalar(local_t2)
        return f"\\t({t1_str},{t2_str},{accel_str}{raw_tags})"


@pyxis_node("Time", "Retime", ["Tags or \\t", "Offset In (ms)", "Offset Out (ms)", "Accel"])
def RetimeNode(context=None, *args, **kwargs):
    """DAG wrapper node for Retime functionality."""
    return eval_retime_node(context=context, *args, **kwargs)

NODE_REGISTRY["Time/Parse ASS Time"] = time_parse_ass
NODE_REGISTRY["Parse ASS Time"] = time_parse_ass
NODE_REGISTRY["Time/Format ASS Time"] = time_format_ass
NODE_REGISTRY["Format ASS Time"] = time_format_ass
NODE_REGISTRY["Time/Time to Frame"] = time_to_frame_node
NODE_REGISTRY["Time to Frame"] = time_to_frame_node
NODE_REGISTRY["Time/Frame to Time"] = frame_to_time_node
NODE_REGISTRY["Frame to Time"] = frame_to_time_node
NODE_REGISTRY["Time/Retime"] = RetimeNode
NODE_REGISTRY["Retime"] = RetimeNode
NODE_REGISTRY["Time/Lead In"] = time_lead_in
NODE_REGISTRY["Lead In"] = time_lead_in
NODE_REGISTRY["Time/Lead Out"] = time_lead_out
NODE_REGISTRY["Lead Out"] = time_lead_out
NODE_REGISTRY["Time/Synced"] = time_synchronized_extra_node
NODE_REGISTRY["Synced"] = time_synchronized_extra_node



