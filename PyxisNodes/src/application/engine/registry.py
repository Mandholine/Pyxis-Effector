# -*- coding: utf-8 -*-
"""Strategy/Registry dispatcher for GraphEngine data node evaluation.

Replaces the legacy 4,600-line ``if/elif`` chain in ``GraphEngine._evaluate_data_node_body``
with O(1) registry lookup by canonical node type, short node name, or suffix matcher.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple


NodeEvalHandler = Callable[[Any, Any, Dict[str, Any], Dict[str, Any], Dict[str, Any], int], Any]


class NodeHandlerRegistry:
    """Registry mapping node types/aliases to focused evaluation handler callables."""

    def __init__(self) -> None:
        self._by_type: Dict[str, NodeEvalHandler] = {}
        self._by_name: Dict[str, NodeEvalHandler] = {}
        self._by_suffix: List[Tuple[str, NodeEvalHandler]] = []

    def register(
        self,
        handler: NodeEvalHandler,
        *,
        types: Iterable[str] = (),
        names: Iterable[str] = (),
        suffixes: Iterable[str] = (),
    ) -> NodeEvalHandler:
        """Register a handler for one or more exact types, short names, or type suffixes."""
        for node_type in types:
            self._by_type[node_type] = handler
        for short_name in names:
            self._by_name[short_name] = handler
        for suffix in suffixes:
            self._by_suffix.append((suffix, handler))
        return handler

    def resolve(self, node_type: str, short_name: str = "") -> Optional[NodeEvalHandler]:
        """Resolve the handler for a given ``node_type`` and optional ``short_name``."""
        handler = self._by_type.get(node_type)
        if handler is not None:
            return handler
        if short_name:
            handler = self._by_name.get(short_name)
            if handler is not None:
                return handler
        if isinstance(node_type, str):
            for suffix, suffix_handler in self._by_suffix:
                if node_type.endswith(suffix):
                    return suffix_handler
        return None

    @property
    def registered_types(self) -> List[str]:
        """Return a sorted list of all explicitly registered node type identifiers."""
        return sorted(self._by_type.keys())

    @property
    def registered_names(self) -> List[str]:
        """Return a sorted list of all explicitly registered short node names."""
        return sorted(self._by_name.keys())


default_node_registry = NodeHandlerRegistry()
