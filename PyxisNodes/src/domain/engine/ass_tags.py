# -*- coding: utf-8 -*-
"""Pure ASS tag manipulation, dialogue filtering, and formatting utilities."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

_AN_RE = re.compile(r"\\an(?:\d*|(?=[\\\}\s]|$))")
_POS_RE = re.compile(r"\\pos\(")
_MOVE_RE = re.compile(r"\\move\(")
_TAG_BLOCK_RE = re.compile(r"\{.*?\}")


def _has_visible_content(unit) -> bool:
    """Determine whether an active subtitle unit contains non-whitespace text."""
    return bool(str(getattr(unit, "text_stripped", "")).strip())


def _final_text_has_content(rendered: str) -> bool:
    """Determine whether rendered ASS text has visible characters after stripping tag blocks and breaks."""
    stripped = _TAG_BLOCK_RE.sub("", str(rendered))
    stripped = stripped.replace(r"\N", " ").replace(r"\n", " ").replace(r"\h", " ")
    return stripped.strip() != ""


def _is_empty_value(value) -> bool:
    """Check if a value is None or an empty/whitespace string."""
    return value is None or str(value).strip() == ""


def _to_int_or_default(value, default, context=None):
    """Safely convert a value or expression to an integer, falling back to an evaluated default."""
    if _is_empty_value(value):
        if isinstance(default, (int, float)):
            return int(round(default))
        if context is not None and isinstance(default, str) and default.strip():
            try:
                from domain.engine.context import _eval_num_expr

                res_def = _eval_num_expr(default, context, default=0.0)
                return int(round(float(res_def)))
            except Exception:
                pass
        try:
            return int(round(float(default)))
        except (TypeError, ValueError):
            return 0

    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        pass
    if context is not None:
        try:
            from domain.engine.context import _eval_num_expr

            res = _eval_num_expr(value, context, default=default)
            return int(round(float(res)))
        except Exception:
            pass
    try:
        return int(round(float(default)))
    except (TypeError, ValueError):
        return 0


def normalize_apply_to(value: Any) -> str:
    """Normalize an Output node's ``apply_to`` mode into canonical form.

    Returns one of ``'all'``, ``'style'``, or ``'selected'``. Empty or
    unrecognized values safely default to ``'selected'``.
    """
    raw = str(value if value is not None else "").strip().lower()
    if raw in ("all", "all lines"):
        return "all"
    if raw in ("style", "style lines"):
        return "style"
    return "selected"


def is_comment_dialogue_item(item: Any) -> bool:
    """Return True if a raw dialogue dict or PyxisLine represents an ASS Comment."""
    if getattr(item, "is_comment", False):
        return True
    raw_line = item.get("raw", "") if isinstance(item, dict) else getattr(item, "raw", "")
    raw_str = str(raw_line or "").lstrip()
    return raw_str.startswith("Comment:") or raw_str.startswith("Comment :")


def extract_dialogue_ass_text(item: Any) -> Optional[str]:
    """Extract raw ASS Text content from a dialogue dict or PyxisLine, or None if absent."""
    if isinstance(item, dict):
        if "raw_text" in item and item["raw_text"] is not None:
            return str(item["raw_text"])
        if "raw" in item and item["raw"] is not None:
            raw_str = str(item["raw"])
            if "," in raw_str:
                parts = raw_str.split(",", 9)
                if len(parts) >= 10:
                    return parts[9]
        if "text" in item and item["text"] is not None:
            return str(item["text"])
        if "text_stripped" in item and item["text_stripped"] is not None:
            return str(item["text_stripped"])
        return None

    raw_text = getattr(item, "raw_text", None)
    if raw_text is not None:
        return str(raw_text)
    raw_line = getattr(item, "raw", None)
    if raw_line is not None:
        raw_str = str(raw_line)
        if "," in raw_str:
            parts = raw_str.split(",", 9)
            if len(parts) >= 10:
                return parts[9]
    text_stripped = getattr(item, "text_stripped", None)
    if text_stripped is not None:
        return str(text_stripped)
    text_val = getattr(item, "text", None)
    if text_val is not None:
        return str(text_val)
    return None


def has_empty_ass_text(item: Any) -> bool:
    """Return True if a dialogue item has a Text field with no visible content."""
    ass_text = extract_dialogue_ass_text(item)
    if ass_text is None:
        return False
    return ass_text.strip() == "" or not _final_text_has_content(ass_text)


def is_vetoed_dialogue_item(item: Any) -> bool:
    """Return True if a dialogue item is excluded (ASS Comment or empty/invisible Text)."""
    return is_comment_dialogue_item(item) or has_empty_ass_text(item)


def is_dialogue_item_selected(item: Any) -> bool:
    """Extract the boolean selection state from a raw dialogue dict or PyxisLine."""
    if isinstance(item, dict):
        if item.get("is_selected"):
            return True
        metrics = item.get("metrics")
        if isinstance(metrics, dict) and metrics.get("sel"):
            return True
        return False
    return bool(getattr(item, "is_selected", False))


def get_dialogue_item_style(item: Any) -> str:
    """Extract the trimmed ASS style name from a raw dialogue dict or PyxisLine."""
    if isinstance(item, dict):
        st_dict = item.get("style_name")
        if st_dict is not None:
            return str(st_dict).strip()
    else:
        style = getattr(item, "style_name", None)
        if style is not None:
            return str(style).strip()
    raw_line = item.get("raw", "") if isinstance(item, dict) else getattr(item, "raw", "")
    raw_str = str(raw_line or "")
    if "," in raw_str:
        parts = raw_str.split(",")
        if len(parts) > 3:
            return parts[3].strip()
    return ""


def resolve_first_style_in_order(items: List[Any], allow_fallback: bool = True) -> set:
    """Return a single-element set with the first active style in appearance order.

    Scans non-vetoed items in file order and picks the style of the first
    selected item. When no non-vetoed items are selected and ``allow_fallback``
    is True, falls back to the style of the first non-vetoed item.
    """
    first_valid_style = ""
    for item in items:
        if is_vetoed_dialogue_item(item):
            continue
        style_name = get_dialogue_item_style(item)
        if not first_valid_style and style_name:
            first_valid_style = style_name
        if is_dialogue_item_selected(item) and style_name:
            return {style_name}
    if allow_fallback and first_valid_style:
        return {first_valid_style}
    return set()


def resolve_target_dialogue_indices(
    items: List[Any],
    apply_to_modes: List[str],
    allow_fallback: bool = True,
) -> Tuple[List[int], set]:
    """Compute the union of 0-based indices targeted by Output ``apply_to`` modes.

    Returns ``(ordered_matching_indices, resolved_style_set)`` over non-vetoed
    items in appearance order. When ``allow_fallback`` is True and no non-vetoed
    item is selected, ``'selected'`` targets only the first non-vetoed item and
    ``'style'`` targets all non-vetoed items matching that first item's style.
    """
    modes = {normalize_apply_to(m) for m in (apply_to_modes or ["selected"])}
    if not modes:
        modes = {"selected"}

    valid_entries = []
    has_selected = False
    for idx, item in enumerate(items):
        if is_vetoed_dialogue_item(item):
            continue
        is_sel = is_dialogue_item_selected(item)
        if is_sel:
            has_selected = True
        valid_entries.append((idx, item, is_sel, get_dialogue_item_style(item)))

    if not valid_entries:
        return [], set()

    style_set = resolve_first_style_in_order(items, allow_fallback=allow_fallback) if "style" in modes else set()

    matched_indices = []
    for pos, (orig_idx, _item, is_sel, st_name) in enumerate(valid_entries):
        include = False
        if "all" in modes:
            include = True
        elif "style" in modes and st_name and st_name in style_set:
            include = True
        if not include and "selected" in modes:
            if is_sel or (not has_selected and allow_fallback and pos == 0):
                include = True
        if include:
            matched_indices.append(orig_idx)

    return matched_indices, style_set


def merge_ass_tags(return_tags_str: str, port_tags_str: str, context: Optional[Dict[str, Any]] = None) -> str:
    r"""Cleanly merge and deduplicate ASS override tags from node Return and Tags input port.

    Tags supplied via the Tags port take strict precedence over Return tags in the event of collisions.
    Supports complex tag sequences containing drawing closures and openings (e.g. \p1}m 0 0 ... {\p0\r).
    """
    if not return_tags_str and not port_tags_str:
        return ""

    def _extract_head_and_tail(s_raw):
        s = str(s_raw or "").strip()
        if not s:
            return "", ""
        # Split only on an unmatched '}' (drawing closure like '\p1}m 0 0...'),
        # preserving embedded '{...}' override blocks as part of the tag head.
        brace_depth = 0
        for idx, ch in enumerate(s):
            if ch == "{":
                brace_depth += 1
            elif ch == "}":
                if brace_depth > 0:
                    brace_depth -= 1
                else:
                    return s[:idx].strip(), s[idx:]
        if s.startswith("{") and s.endswith("}"):
            blocks = re.findall(r"\{([^}]*)\}", s)
            if blocks:
                clean_tags = "".join(b.strip() for b in blocks if b.strip())
                return clean_tags, ""
            return s.lstrip("{").rstrip("}").strip(), ""
        return s, ""

    clean_port_tags, port_tail = _extract_head_and_tail(port_tags_str)
    clean_return_tags, return_tail = _extract_head_and_tail(return_tags_str)

    try:
        from domain.string_evaluator import eval_string_template

        if clean_port_tags:
            clean_port_tags = eval_string_template(clean_port_tags, context)
        if clean_return_tags:
            clean_return_tags = eval_string_template(clean_return_tags, context)
    except Exception:
        pass

    def _parse_tag_dict(s_raw, prefix=""):
        if not s_raw:
            return {}
        s = re.sub(r"[\{\}]", "", str(s_raw)).strip()
        if not s:
            return {}
        matches = []
        i = 0
        n = len(s)
        while i < n:
            if s[i] == "\\":
                start = i
                i += 1
                while i < n and (s[i].isalnum() or s[i] == "&"):
                    i += 1
                if i < n and s[i] == "(":
                    depth = 1
                    i += 1
                    while i < n and depth > 0:
                        if s[i] == "(":
                            depth += 1
                        elif s[i] == ")":
                            depth -= 1
                        i += 1
                else:
                    while i < n and s[i] != "\\":
                        i += 1
                matches.append(s[start:i].strip())
            else:
                i += 1
        t_dict = {}
        t_cnt = 0
        for m_str in matches:
            if not m_str:
                continue
            if m_str.startswith("\\pos") or m_str.startswith("\\move"):
                k = "pos_move"
            elif m_str.startswith("\\org"):
                k = "org"
            elif m_str.startswith("\\iclip"):
                k = "iclip"
            elif m_str.startswith("\\clip"):
                k = "clip"
            elif m_str.startswith("\\fad") or m_str.startswith("\\fade"):
                k = "fad"
            elif m_str.startswith("\\t"):
                k = f"{prefix}t_{t_cnt}"
                t_cnt += 1
            elif m_str.startswith("\\an") or (
                m_str.startswith("\\a")
                and not m_str.startswith("\\alpha")
                and not re.match(r"^\\[1-4]a", m_str)
            ):
                k = "an"
            elif m_str.startswith("\\1c") or m_str.startswith("\\c"):
                k = "1c"
            elif m_str.startswith("\\2c"):
                k = "2c"
            elif m_str.startswith("\\3c"):
                k = "3c"
            elif m_str.startswith("\\4c"):
                k = "4c"
            elif m_str.startswith("\\1a"):
                k = "1a"
            elif m_str.startswith("\\2a"):
                k = "2a"
            elif m_str.startswith("\\3a"):
                k = "3a"
            elif m_str.startswith("\\4a"):
                k = "4a"
            elif m_str.startswith("\\alpha"):
                k = "alpha"
            elif m_str.startswith("\\fscx"):
                k = "fscx"
            elif m_str.startswith("\\fscy"):
                k = "fscy"
            elif m_str.startswith("\\frz") or (
                m_str.startswith("\\fr") and not m_str.startswith("\\frx") and not m_str.startswith("\\fry")
            ):
                k = "frz"
            elif m_str.startswith("\\frx"):
                k = "frx"
            elif m_str.startswith("\\fry"):
                k = "fry"
            elif m_str.startswith("\\fax"):
                k = "fax"
            elif m_str.startswith("\\fay"):
                k = "fay"
            elif m_str.startswith("\\xbord"):
                k = "xbord"
            elif m_str.startswith("\\ybord"):
                k = "ybord"
            elif m_str.startswith("\\bord"):
                k = "bord"
            elif m_str.startswith("\\xshad"):
                k = "xshad"
            elif m_str.startswith("\\yshad"):
                k = "yshad"
            elif m_str.startswith("\\shad"):
                k = "shad"
            elif m_str.startswith("\\blur"):
                k = "blur"
            elif m_str.startswith("\\be"):
                k = "be"
            elif m_str.startswith("\\pbo"):
                k = "pbo"
            elif re.match(r"^\\p(?![a-zA-Z])", m_str):
                k = "p"
            elif re.match(r"^\\q(?![a-zA-Z])", m_str):
                k = "q"
            elif m_str.startswith("\\fn"):
                k = "fn"
            elif m_str.startswith("\\fs") and not m_str.startswith("\\fsc") and not m_str.startswith("\\fsp"):
                k = "fs"
            elif m_str.startswith("\\fsp"):
                k = "fsp"
            elif re.match(r"^\\b(?![a-zA-Z])", m_str):
                k = "b"
            elif re.match(r"^\\i(?![a-zA-Z])", m_str):
                k = "i"
            elif re.match(r"^\\u(?![a-zA-Z])", m_str):
                k = "u"
            elif re.match(r"^\\s(?![a-zA-Z])", m_str):
                k = "s"
            elif m_str.startswith("\\r"):
                k = "r"
            else:
                k = f"{prefix}tag_{t_cnt}_{m_str}"
                t_cnt += 1
            t_dict[k] = m_str
        return t_dict

    ret_dict = _parse_tag_dict(clean_return_tags, prefix="ret_")
    port_dict = _parse_tag_dict(clean_port_tags, prefix="port_")

    if "move" in port_dict and "pos" in ret_dict:
        del ret_dict["pos"]
    if "pos" in port_dict and "move" in ret_dict:
        del ret_dict["move"]
    if "iclip" in port_dict and "clip" in ret_dict:
        del ret_dict["clip"]
    if "clip" in port_dict and "iclip" in ret_dict:
        del ret_dict["iclip"]

    ret_dict.update(port_dict)

    sorted_keys = sorted(
        ret_dict.keys(),
        key=lambda k: (
            0
            if k == "an"
            else 1
            if k in ("pos", "move", "pos_move")
            else 2
            if k == "org"
            else 3
            if k in ("1c", "2c", "3c", "4c", "alpha", "1a", "2a", "3a", "4a")
            else 8
            if k.startswith(("t_", "ret_t_", "port_t_"))
            else 9
            if k == "p"
            else 5
        ),
    )

    merged_head = "".join(ret_dict[k] for k in sorted_keys)
    tail = port_tail or return_tail
    return merged_head + tail


def _split_tokens_respecting_delimiters(s: str) -> list:
    """Split a delimiter-separated string (commas, semicolons, newlines) respecting nested parentheses () and braces {}."""
    if not s:
        return []
    s = str(s).strip()
    tokens = []
    curr = []
    paren_depth = 0
    brace_depth = 0
    for ch in s:
        if ch == "(":
            paren_depth += 1
            curr.append(ch)
        elif ch == ")":
            paren_depth = max(0, paren_depth - 1)
            curr.append(ch)
        elif ch == "{":
            brace_depth += 1
            curr.append(ch)
        elif ch == "}":
            brace_depth = max(0, brace_depth - 1)
            curr.append(ch)
        elif ch in (",", ";", "\n") and paren_depth == 0 and brace_depth == 0:
            token = "".join(curr).strip()
            if token:
                tokens.append(token)
            curr = []
        else:
            curr.append(ch)
    if curr:
        token = "".join(curr).strip()
        if token:
            tokens.append(token)
    return tokens


def _format_tagged_item(tag_prefix: str, val) -> str:
    """Apply an ASS tag prefix to a value, formatting colours, alphas, coordinate tuples, and scalars appropriately."""
    if val is None:
        return ""

    clean_prefix = str(tag_prefix).strip()
    if clean_prefix and not clean_prefix.startswith("\\") and not clean_prefix.startswith("{"):
        if not (clean_prefix.startswith("&H") or clean_prefix.startswith("&h") or clean_prefix.startswith("#")):
            clean_prefix = "\\" + clean_prefix

    s_val = str(val).strip()
    if not clean_prefix:
        return s_val
    if not s_val:
        return clean_prefix

    if s_val.startswith(clean_prefix):
        return s_val

    lower_pref = clean_prefix.lower()

    if lower_pref in ("\\1c", "\\2c", "\\3c", "\\4c", "\\c"):
        if s_val.startswith("\\"):
            return s_val
        if s_val.startswith("&H") or s_val.startswith("&h"):
            ass_col = s_val if s_val.endswith("&") else f"{s_val}&"
        elif s_val.startswith("#") or (
            len(s_val) in (6, 8) and all(c in "0123456789abcdefABCDEF" for c in s_val)
        ):
            try:
                from domain.utils import parse_color_to_rgb, rgb_to_ass_color

                r, g, b = parse_color_to_rgb(s_val)
                ass_col = rgb_to_ass_color(r, g, b)
            except Exception:
                ass_col = s_val
        else:
            ass_col = s_val
        return f"{clean_prefix}{ass_col}"

    if lower_pref in ("\\1a", "\\2a", "\\3a", "\\4a", "\\alpha"):
        if s_val.startswith("\\"):
            return s_val
        if (s_val.startswith("&H") or s_val.startswith("&h")) and s_val.endswith("&"):
            ass_alpha = s_val
        else:
            try:
                clean_a = s_val.replace("&H", "").replace("&h", "").replace("&", "").replace("#", "").strip()
                if len(clean_a) <= 2 and all(c in "0123456789abcdefABCDEF" for c in clean_a):
                    iv = int(clean_a, 16)
                else:
                    iv = int(float(s_val))
                iv = max(0, min(255, iv))
                ass_alpha = f"&H{iv:02X}&"
            except Exception:
                ass_alpha = s_val
        return f"{clean_prefix}{ass_alpha}"

    if lower_pref in ("\\pos", "\\org", "\\move", "\\clip", "\\iclip"):
        if s_val.startswith("\\"):
            return s_val
        if s_val.startswith("(") and s_val.endswith(")"):
            return f"{clean_prefix}{s_val}"
        return f"{clean_prefix}({s_val})"

    if isinstance(val, float) and val.is_integer():
        s_val = str(int(val))

    return f"{clean_prefix}{s_val}"
