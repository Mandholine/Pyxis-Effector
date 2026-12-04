# -*- coding: utf-8 -*-
"""Strict canonical Strategy/Registry dispatcher and shared input helpers for GraphEngine.

Replaces the monolithic ``if/elif`` chain in ``GraphEngine._evaluate_data_node_body``
with O(1) dictionary lookup keyed exclusively by canonical ``<Category>/<Node Name>``
identifiers (no short-name, suffix, or legacy category aliases).
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Optional

from domain.engine.context import _get_prop_value

NodeEvalHandler = Callable[[Any, Any, Dict[str, Any], Dict[str, Any], Dict[str, Any], int], Any]


class NodeHandlerRegistry:
    """Registry mapping canonical ``<Category>/<Node Name>`` types to evaluation handlers."""

    def __init__(self) -> None:
        self._by_type: Dict[str, NodeEvalHandler] = {}

    def register(self, node_type: str, handler: NodeEvalHandler) -> NodeEvalHandler:
        """Register a handler for an exact canonical ``<Category>/<Node Name>`` identifier."""
        if not node_type or "/" not in node_type:
            raise ValueError(f"Canonical node_type '<Category>/<Node Name>' required, got: {node_type!r}")
        if node_type in self._by_type:
            raise ValueError(f"Duplicate handler registration for canonical node_type: {node_type!r}")
        self._by_type[node_type] = handler
        return handler

    def register_many(self, node_types: Iterable[str], handler: NodeEvalHandler) -> NodeEvalHandler:
        """Register the same handler for an explicit list of canonical node types."""
        for node_type in node_types:
            self.register(node_type, handler)
        return handler

    def resolve(self, node_type: str) -> Optional[NodeEvalHandler]:
        """Resolve the handler for an exact canonical ``node_type``."""
        if not isinstance(node_type, str):
            return None
        return self._by_type.get(node_type)

    @property
    def registered_types(self) -> List[str]:
        """Return a sorted list of all registered canonical node type identifiers."""
        return sorted(self._by_type.keys())


def collect_node_kwargs(
    engine: Any,
    node: Dict[str, Any],
    props: Dict[str, Any],
    context: Dict[str, Any],
    *,
    include_index_keys: bool = False,
    include_in1_keys: bool = False,
    skip_empty: bool = True,
) -> Dict[str, Any]:
    """Collect resolved input slot values with property and inline-value fallbacks.

    Unifies the input/property resolution pattern shared across node handlers and
    custom registered nodes without introducing legacy alias tables.
    """
    kwargs: Dict[str, Any] = {}
    inputs_list = node.get("inputs", []) or []
    for i, inp_obj in enumerate(inputs_list):
        inp_name = inp_obj.get("name", "")
        inp_prop = inp_obj.get("property") or inp_name
        val = engine.get_input_value(node, i, context)
        if val == "":
            prop_val = str(_get_prop_value(props, inp_prop, _get_prop_value(props, inp_name, ""))).strip()
            if prop_val == "" and "value" in inp_obj and inp_obj["value"] is not None:
                prop_val = str(inp_obj["value"]).strip()
            val = prop_val
        if not skip_empty or val != "":
            if inp_name:
                kwargs[str(inp_name)] = val
            if inp_prop:
                kwargs[str(inp_prop)] = val
            if include_index_keys:
                kwargs[str(i)] = val
                kwargs[f"in_{i}"] = val
            if include_in1_keys:
                kwargs[f"in{i + 1}"] = val
    return kwargs


default_node_registry = NodeHandlerRegistry()
