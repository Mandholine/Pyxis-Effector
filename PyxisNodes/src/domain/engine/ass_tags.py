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


_PIVOT_RECT_MARKER_RE = re.compile(
    r"\\p1\}m\s+0\s+0\s+m\s+100\s+100\s*\{\\p0\\r"
)
_PIVOT_BLOCK_RE = re.compile(
    r"(?P<head>.*?)"
    r"\\p1\}m\s+0\s+0\s+m\s+100\s+100\s*\{\\p0"
    r"(?P<post>\\r(?:(?!\\p1\}m\s+0\s+0\s+m\s+100\s+100|\{\\r).)*)",
    re.DOTALL,
)
_LINE_LEVEL_TAG_PREFIXES = (
    "\\pos",
    "\\move",
    "\\org",
    "\\iclip",
    "\\clip",
    "\\fade",
    "\\fad",
    "\\q",
)


def _tokenize_ass_tags(raw_str: str) -> List[str]:
    """Split a raw ASS override tag string into atomic tags, keeping nested parentheses intact."""
    s = re.sub(r"[\{\}]", "", str(raw_str or "")).strip()
    if not s:
        return []
    tokens: List[str] = []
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
            tok = s[start:i].strip()
            if tok:
                tokens.append(tok)
        else:
            i += 1
    return tokens


def _is_line_level_ass_tag(tok: str) -> bool:
    """Return True if an atomic ASS tag belongs before a Move by Tags pivot rectangle."""
    if not tok:
        return False
    low = tok.lower()
    if low.startswith(_LINE_LEVEL_TAG_PREFIXES):
        return True
    if low.startswith("\\an"):
        return True
    if low.startswith("\\a") and not low.startswith("\\alpha") and not re.match(r"^\\[1-4]a", low):
        return True
    return False


def _fmt_pivot_coord(val: float) -> str:
    """Format a coordinate float cleanly without trailing zeroes."""
    fv = float(val)
    if abs(fv) < 1e-6:
        fv = 0.0
    if fv % 1 == 0:
        return f"{int(fv)}"
    return f"{fv:.2f}".rstrip("0").rstrip(".")


def _parse_single_pivot_head(head_str: str) -> Dict[str, Any]:
    """Extract line tags, initial (fscx, fscy), pivot \\t transforms, and visual tags from a pivot head."""
    line_tags: List[str] = []
    visual_tags: List[str] = []
    init_x = 0.0
    init_y = 0.0
    has_init_x = False
    has_init_y = False
    pivot_segs: List[Tuple[float, float, float, float, float]] = []
    visual_t: List[str] = []

    for tok in _tokenize_ass_tags(head_str):
        if _is_line_level_ass_tag(tok):
            line_tags.append(tok)
        elif re.match(r"^\\fscx([+-]?\d+(?:\.\d+)?)$", tok):
            init_x = float(tok[5:])
            has_init_x = True
        elif re.match(r"^\\fscy([+-]?\d+(?:\.\d+)?)$", tok):
            init_y = float(tok[5:])
            has_init_y = True
        elif tok.startswith("\\t(") and ("\\fscx" in tok or "\\fscy" in tok):
            m = re.match(
                r"^\\t\(\s*([+-]?\d+(?:\.\d+)?)\s*,\s*([+-]?\d+(?:\.\d+)?)\s*,"
                r"(?:\s*([+-]?\d+(?:\.\d+)?)\s*,)?(.*)\)$",
                tok,
            )
            if m:
                st_f = float(m.group(1))
                et_f = float(m.group(2))
                acc_f = float(m.group(3)) if m.group(3) is not None else 1.0
                body = m.group(4)
                mx = re.search(r"\\fscx([+-]?\d+(?:\.\d+)?)", body)
                my = re.search(r"\\fscy([+-]?\d+(?:\.\d+)?)", body)
                if mx or my:
                    px = float(mx.group(1)) if mx else (pivot_segs[-1][3] if pivot_segs else init_x)
                    py = float(my.group(1)) if my else (pivot_segs[-1][4] if pivot_segs else init_y)
                    pivot_segs.append((st_f, et_f, acc_f, px, py))
                    continue
            visual_t.append(tok)
        elif tok.startswith("\\t("):
            visual_t.append(tok)
        else:
            visual_tags.append(tok)

    if not has_init_x and pivot_segs:
        init_x = pivot_segs[0][3]
    if not has_init_y and pivot_segs:
        init_y = pivot_segs[0][4]

    return {
        "line_tags": line_tags,
        "visual_tags": visual_tags,
        "visual_t": visual_t,
        "init_x": init_x,
        "init_y": init_y,
        "segs": pivot_segs,
    }


def _split_post_pivot_tags(post_str: str) -> Tuple[List[str], List[str]]:
    """Split post-pivot tags (after \\p0\\r) into static tags and \\t(...) transforms."""
    s = str(post_str or "").strip()
    if s.startswith("\\r"):
        s = s[2:]
    static_tags: List[str] = []
    trans_tags: List[str] = []
    for tok in _tokenize_ass_tags(s):
        if tok == "\\r":
            continue
        if tok.startswith("\\t("):
            trans_tags.append(tok)
        else:
            static_tags.append(tok)
    return static_tags, trans_tags


def merge_move_tag_wrappers(raw_tags: str, context: Optional[Dict[str, Any]] = None) -> str:
    """Collapse two or more contiguous Move by Tags pivot blocks into a single pivot rectangle.

    Reconstructs signed coordinates per block using recorded `_move_tag_biases`, computes
    a common global negative bias, re-bases all initial and animated `\\fscx`/`\\fscy` values,
    inserts a minimum 1 ms handoff transition when consecutive blocks start at different
    offsets (never emitting a 0 ms `\\t(t,t,...)`), merges static post-pivot tags via
    `merge_override_tags`, and preserves external `{\\r}` barriers from `Basics/Builder`.
    """
    text = str(raw_tags or "")
    if text.count("m 0 0 m 100 100") < 2:
        return text

    # Do not merge across explicit external {\r} barriers emitted by Basics/Builder.
    if re.search(r"\{\\r\}", text):
        parts = re.split(r"(\{\\r\})", text)
        return "".join(
            merge_move_tag_wrappers(p, context=context) if (p != "{\\r}" and p.count("m 0 0 m 100 100") >= 2) else p
            for p in parts
        )

    # Split strictly on each pivot rectangle marker to isolate head/post boundaries cleanly.
    pivot_split_re = re.compile(r"\\p1\}m\s+0\s+0\s+m\s+100\s+100\s*\{\\p0")
    segments = pivot_split_re.split(text)
    if len(segments) < 3:
        return text

    recorded_biases = []
    if isinstance(context, dict):
        raw_bl = context.get("_move_tag_biases")
        if isinstance(raw_bl, list):
            recorded_biases = list(raw_bl)

    num_blocks = len(segments) - 1
    heads: List[str] = [segments[0]]
    posts: List[str] = []
    for k in range(1, num_blocks):
        mid = segments[k]
        # Each subsequent Move by Tags block starts with \an7\q2.
        next_head_m = re.search(r"\\an7\\q2", mid)
        if next_head_m:
            posts.append(mid[:next_head_m.start()])
            heads.append(mid[next_head_m.start():])
        else:
            # Fallback: split before the last \fscx...\fscy sequence if \an7\q2 is absent.
            fsc_m = re.search(r"\\fscx[+-]?\d", mid)
            if fsc_m:
                posts.append(mid[:fsc_m.start()])
                heads.append(mid[fsc_m.start():])
            else:
                posts.append(mid)
                heads.append("")
    posts.append(segments[-1])

    parsed_blocks: List[Dict[str, Any]] = []
    for idx in range(num_blocks):
        bx, by = (0.0, 0.0)
        if idx < len(recorded_biases):
            pair = recorded_biases[idx]
            if isinstance(pair, (list, tuple)) and len(pair) == 2:
                bx, by = float(pair[0]), float(pair[1])

        head_info = _parse_single_pivot_head(heads[idx])
        post_static, post_t = _split_post_pivot_tags(posts[idx])

        raw_init_x = head_info["init_x"] + bx
        raw_init_y = head_info["init_y"] + by
        raw_segs = [
            (st, et, acc, px + bx, py + by)
            for (st, et, acc, px, py) in head_info["segs"]
        ]
        parsed_blocks.append({
            "line_tags": head_info["line_tags"],
            "visual_tags": head_info["visual_tags"] + post_static,
            "visual_t": head_info["visual_t"] + post_t,
            "init_x": raw_init_x,
            "init_y": raw_init_y,
            "segs": raw_segs,
        })

    trailing_line: List[str] = []
    trailing_static: List[str] = []
    trailing_t: List[str] = []

    # Compute common global negative bias across all blocks.
    min_x = parsed_blocks[0]["init_x"]
    min_y = parsed_blocks[0]["init_y"]
    for blk in parsed_blocks:
        min_x = min(min_x, blk["init_x"])
        min_y = min(min_y, blk["init_y"])
        for _, _, _, px, py in blk["segs"]:
            min_x = min(min_x, px)
            min_y = min(min_y, py)

    global_bias_x = min(0.0, min_x)
    raw_global_bias_y = min(0.0, min_y)
    y_floor = float(context.get("_move_tag_y_floor", 0.0)) if isinstance(context, dict) else 0.0
    y_descent = float(context.get("_move_tag_y_descent", 0.0)) if isinstance(context, dict) else 0.0
    scale_global_bias_y = raw_global_bias_y - y_floor
    pos_global_bias_y = raw_global_bias_y - y_descent

    # Build unified sequence preserving MTG1 initial offset and inserting >=1 ms handoffs.
    init_x = parsed_blocks[0]["init_x"]
    init_y = parsed_blocks[0]["init_y"]
    prev_end_x = init_x
    prev_end_y = init_y
    prev_end_t = 0.0
    combined_segs: List[Tuple[float, float, float, float, float]] = []

    for b_idx, blk in enumerate(parsed_blocks):
        blk_segs = blk["segs"]
        if b_idx > 0:
            blk_start_x = blk["init_x"]
            blk_start_y = blk["init_y"]
            if abs(blk_start_x - prev_end_x) > 1e-4 or abs(blk_start_y - prev_end_y) > 1e-4:
                handoff_st = prev_end_t
                if blk_segs and blk_segs[0][0] > handoff_st:
                    handoff_et = max(handoff_st + 1.0, blk_segs[0][0])
                    if blk_segs[0][0] < handoff_et:
                        s0 = blk_segs[0]
                        trimmed_st = min(s0[1], handoff_et)
                        blk_segs = [(trimmed_st, max(trimmed_st, s0[1]), s0[2], s0[3], s0[4])] + blk_segs[1:]
                else:
                    handoff_et = handoff_st + 1.0
                    if blk_segs and blk_segs[0][0] < handoff_et:
                        s0 = blk_segs[0]
                        trimmed_st = min(s0[1], handoff_et)
                        blk_segs = [(trimmed_st, max(trimmed_st, s0[1]), s0[2], s0[3], s0[4])] + blk_segs[1:]
                combined_segs.append((handoff_st, handoff_et, 1.0, blk_start_x, blk_start_y))
                prev_end_x, prev_end_y = blk_start_x, blk_start_y
                prev_end_t = handoff_et

        for st, et, acc, px, py in blk_segs:
            combined_segs.append((st, et, acc, px, py))
            prev_end_x, prev_end_y = px, py
            prev_end_t = et

    # Deduplicate line tags (keeping \an7\q2 priority) and merge post-pivot static tags.
    merged_line_list: List[str] = []
    for blk in parsed_blocks:
        merged_line_list.extend(blk["line_tags"])
    merged_line_list.extend(trailing_line)
    seen_line_keys: Dict[str, str] = {}
    for tok in merged_line_list:
        if tok.startswith("\\pos") or tok.startswith("\\move"):
            k = "pos_move"
        elif tok.startswith("\\an"):
            k = "an"
        elif tok.startswith("\\q"):
            k = "q"
        elif tok.startswith("\\org"):
            k = "org"
        elif tok.startswith("\\iclip"):
            k = "iclip"
        elif tok.startswith("\\clip"):
            k = "clip"
        elif tok.startswith("\\fad"):
            k = "fad"
        else:
            k = tok
        seen_line_keys[k] = tok
    if "an" not in seen_line_keys:
        seen_line_keys["an"] = "\\an7"
    if "q" not in seen_line_keys:
        seen_line_keys["q"] = "\\q2"

    merged_static = ""
    merged_t_all: List[str] = []
    for blk in parsed_blocks:
        if blk["visual_tags"]:
            cur_str = "".join(blk["visual_tags"])
            merged_static = merge_override_tags(merged_static, cur_str) if merged_static else cur_str
        merged_t_all.extend(blk["visual_t"])
    if trailing_static:
        tr_str = "".join(trailing_static)
        merged_static = merge_override_tags(merged_static, tr_str) if merged_static else tr_str
    merged_t_all.extend(trailing_t)

    if isinstance(context, dict):
        context["_move_tag_bias"] = (global_bias_x, pos_global_bias_y)
        context["_move_tag_pivot"] = True
        context["_move_tag_biases"] = [(global_bias_x, scale_global_bias_y)]

    out_parts = list(seen_line_keys.values())
    out_parts.append(f"\\fscx{max(0.0, init_x - global_bias_x):.2f}\\fscy{max(0.0, init_y - scale_global_bias_y):.2f}")
    for st, et, acc, px, py in combined_segs:
        st_i = int(round(st))
        et_i = int(round(et))
        acc_str = f"{acc:.2f}," if abs(acc - 1.0) > 0.05 else ""
        out_parts.append(
            f"\\t({st_i},{et_i},{acc_str}\\fscx{max(0.0, px - global_bias_x):.2f}\\fscy{max(0.0, py - scale_global_bias_y):.2f})"
        )

    return "".join(out_parts) + "\\p1}m 0 0 m 100 100 {\\p0\\r" + merged_static + "".join(merged_t_all)


def reorder_move_tag_pivot_tags(tags_str: str) -> str:
    """Reorder override tags around a single Move by Tags pivot rectangle.

    Places all line-level tags (`\\pos`, `\\move`, `\\an`, `\\org`, `\\clip`, `\\iclip`,
    `\\fad`, `\\fade`, `\\q`) before the pivot rectangle and all visual/object tags
    (including tags connected before Move by Tags in `Concatenate` and piece 0 styles
    from `Basics/Builder`) strictly after `{\\p0\\r...}` so the pivot reset never
    wipes them.
    """
    text = str(tags_str or "")
    if "m 0 0 m 100 100" not in text:
        return text

    pivot_split_re = re.compile(r"\\p1\}m\s+0\s+0\s+m\s+100\s+100\s*\{\\p0")
    m = pivot_split_re.search(text)
    if not m:
        return text

    head_str = text[:m.start()]
    after_str = text[m.end():]

    pre_line: List[str] = []
    moved_visual: List[str] = []
    pivot_init: List[str] = []
    pivot_t: List[str] = []

    for tok in _tokenize_ass_tags(head_str):
        if _is_line_level_ass_tag(tok):
            pre_line.append(tok)
        elif re.match(r"^\\fsc[xy][+-]?\d", tok):
            pivot_init.append(tok)
        elif tok.startswith("\\t(") and ("\\fscx" in tok or "\\fscy" in tok):
            pivot_t.append(tok)
        else:
            moved_visual.append(tok)

    after_s = str(after_str or "").strip()
    if after_s.startswith("\\r"):
        after_s = after_s[2:]
    after_static: List[str] = []
    after_t: List[str] = []
    for tok in _tokenize_ass_tags(after_s):
        if tok == "\\r":
            continue
        if _is_line_level_ass_tag(tok):
            pre_line.append(tok)
        elif tok.startswith("\\t("):
            after_t.append(tok)
        else:
            after_static.append(tok)

    # Deduplicate line tags keeping the last occurrence per key (highest priority).
    line_map: Dict[str, str] = {}
    for tok in pre_line:
        if tok.startswith("\\pos") or tok.startswith("\\move"):
            k = "pos_move"
        elif tok.startswith("\\an"):
            k = "an"
        elif tok.startswith("\\q"):
            k = "q"
        elif tok.startswith("\\org"):
            k = "org"
        elif tok.startswith("\\iclip"):
            k = "iclip"
        elif tok.startswith("\\clip"):
            k = "clip"
        elif tok.startswith("\\fad"):
            k = "fad"
        else:
            k = tok
        line_map[k] = tok

    post_static_all = moved_visual + after_static
    post_t_all = after_t

    return (
        "".join(line_map.values())
        + "".join(pivot_init)
        + "".join(pivot_t)
        + "\\p1}m 0 0 m 100 100 {\\p0\\r"
        + "".join(post_static_all)
        + "".join(post_t_all)
    )


def apply_move_tag_bias_to_pos_move(tags_str: str, bias_x: float, bias_y: float) -> str:
    """Shift final emitted \\pos(x,y) or \\move(x1,y1,x2,y2[,t1,t2]) by `(bias_x, bias_y)`.

    Never modifies `\\clip`, `\\iclip`, `\\org`, or context variables (`fx.pos_x`/`fx.pos_y`).
    """
    bx = float(bias_x or 0.0)
    by = float(bias_y or 0.0)
    if abs(bx) < 1e-6 and abs(by) < 1e-6:
        return tags_str

    def _shift_pos(match: re.Match) -> str:
        x = float(match.group(1)) + bx
        y = float(match.group(2)) + by
        return f"\\pos({_fmt_pivot_coord(x)},{_fmt_pivot_coord(y)})"

    def _shift_move(match: re.Match) -> str:
        x1 = float(match.group(1)) + bx
        y1 = float(match.group(2)) + by
        x2 = float(match.group(3)) + bx
        y2 = float(match.group(4)) + by
        tail = match.group(5) or ""
        return (
            f"\\move({_fmt_pivot_coord(x1)},{_fmt_pivot_coord(y1)},"
            f"{_fmt_pivot_coord(x2)},{_fmt_pivot_coord(y2)}{tail})"
        )

    out = re.sub(
        r"\\pos\(\s*([+-]?\d+(?:\.\d+)?)\s*,\s*([+-]?\d+(?:\.\d+)?)\s*\)",
        _shift_pos,
        str(tags_str or ""),
    )
    out = re.sub(
        r"\\move\(\s*([+-]?\d+(?:\.\d+)?)\s*,\s*([+-]?\d+(?:\.\d+)?)\s*,"
        r"\s*([+-]?\d+(?:\.\d+)?)\s*,\s*([+-]?\d+(?:\.\d+)?)(\s*,[^)]*)?\)",
        _shift_move,
        out,
    )
    return out


_SHADTRICK_MARKER_STR = r"\1a&HFF&\3a&HFF&\ko0"
_SHADTRICK_MARKER_RE = re.compile(r"\\1a&HFF&\\3a&HFF&\\ko0", re.IGNORECASE)
_SHAD_X_RE = re.compile(r"\\xshad([+-]?\d+(?:\.\d+)?)")
_SHAD_Y_RE = re.compile(r"\\yshad([+-]?\d+(?:\.\d+)?)")
_SHAD_T_RE = re.compile(
    r"^\\t\(\s*([+-]?\d+(?:\.\d+)?)\s*,\s*([+-]?\d+(?:\.\d+)?)\s*,"
    r"(?:\s*([+-]?\d+(?:\.\d+)?)\s*,)?(.*)\)$"
)


def fmt_shad_val(val: float) -> str:
    """Format a shadow offset with up to 3 decimals, trimming trailing zeros."""
    v = round(float(val), 3)
    if abs(v) < 1e-6:
        return "0"
    if v.is_integer():
        return str(int(v))
    return f"{v:.3f}".rstrip("0").rstrip(".")


def clamp_shad_point(x: float, y: float, min_shad: float) -> Tuple[float, float]:
    """Ensure `(x, y)` never collapses simultaneously into `(-min_shad, min_shad)^2`.

    Disabled when `min_shad <= 0`. Preserves coordinate sign (positive when zero).
    """
    fx = float(x)
    fy = float(y)
    ms = float(min_shad or 0.0)
    if ms <= 0.0:
        return fx, fy
    if abs(fx) < ms and abs(fy) < ms:
        if abs(fx) <= abs(fy):
            fx = -ms if fx < 0.0 else ms
        else:
            fy = -ms if fy < 0.0 else ms
    return fx, fy


def protect_shad_segment(
    st_f: float,
    et_f: float,
    acc_f: float,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    min_shad: float,
) -> Tuple[Tuple[float, float], List[Tuple[float, float, float, float, float]]]:
    """Protect a shadow transition `(x0, y0) -> (x1, y1)` against hitting `(0, 0)`.

    When `min_shad > 0` and the segment's closest point to `(0, 0)` is within
    `min_shad`:
      - Axial segments (moving along X with `|y| < min_shad` or along Y with
        `|x| < min_shad`) hold the constant axis at `+/-min_shad` with 0 extra `\\t`.
      - Diagonal crossings split analytically at `t_cross` (preserving `accel`)
        through `(0, +/-min_shad)` or `(+/-min_shad, 0)` (`+1 \\t`).

    Returns `(adjusted_start_xy, list_of_(st, et, acc, px, py))`.
    """
    import math

    ms = float(min_shad or 0.0)
    st = float(st_f)
    et = float(et_f)
    acc = float(acc_f) if acc_f and float(acc_f) > 0.0 else 1.0
    ax0, ay0 = clamp_shad_point(x0, y0, ms)
    ax1, ay1 = clamp_shad_point(x1, y1, ms)
    if ms <= 0.0:
        return (ax0, ay0), [(st, et, acc, ax1, ay1)]

    dx = ax1 - ax0
    dy = ay1 - ay0
    len_sq = dx * dx + dy * dy
    if len_sq < 1e-12:
        return (ax0, ay0), [(st, et, acc, ax1, ay1)]

    u_closest = max(0.0, min(1.0, -(ax0 * dx + ay0 * dy) / len_sq))
    cx = ax0 + u_closest * dx
    cy = ay0 + u_closest * dy
    if math.hypot(cx, cy) >= ms - 1e-9:
        return (ax0, ay0), [(st, et, acc, ax1, ay1)]

    # Axial drift: hold near-zero axis at +/-min_shad without adding extra \t transforms.
    if abs(ax0) < ms and abs(ax1) < ms:
        x_keep = -ms if (ax0 < 0.0 or ax1 < 0.0) else ms
        return (x_keep, ay0), [(st, et, acc, x_keep, ay1)]
    if abs(ay0) < ms and abs(ay1) < ms:
        y_keep = -ms if (ay0 < 0.0 or ay1 < 0.0) else ms
        return (ax0, y_keep), [(st, et, acc, ax1, y_keep)]

    # Diagonal crossing through origin: split at analytical t_cross preserving accel.
    if 0.02 < u_closest < 0.98 and (et - st) >= 2.0:
        t_cross = st + (et - st) * (u_closest ** (1.0 / max(0.01, acc)))
        t_cross = max(st + 1.0, min(et - 1.0, t_cross))
        if abs(dx) >= abs(dy):
            mid_x, mid_y = 0.0, (-ms if cy < 0.0 else ms)
        else:
            mid_x, mid_y = (-ms if cx < 0.0 else ms), 0.0
        return (ax0, ay0), [
            (st, t_cross, acc, mid_x, mid_y),
            (t_cross, et, acc, ax1, ay1),
        ]

    return (ax0, ay0), [(st, et, acc, ax1, ay1)]


def _parse_shadtrick_block(block_str: str) -> Dict[str, Any]:
    """Parse one shadtrick segment block following its `\\1a&HFF&\\3a&HFF&\\ko0` marker."""
    init_x = 0.0
    init_y = 0.0
    has_init_x = False
    has_init_y = False
    static_tags: List[str] = []
    shad_segs: List[Tuple[float, float, float, float, float, str]] = []
    other_t: List[str] = []

    for tok in _tokenize_ass_tags(block_str):
        mx0 = _SHAD_X_RE.fullmatch(tok)
        if mx0:
            if not has_init_x:
                init_x = float(mx0.group(1))
                has_init_x = True
            continue
        my0 = _SHAD_Y_RE.fullmatch(tok)
        if my0:
            if not has_init_y:
                init_y = float(my0.group(1))
                has_init_y = True
            continue
        if tok.startswith("\\t(") and ("\\xshad" in tok or "\\yshad" in tok):
            m = _SHAD_T_RE.match(tok)
            if m:
                st_f = float(m.group(1))
                et_f = float(m.group(2))
                acc_f = float(m.group(3)) if m.group(3) is not None else 1.0
                body = m.group(4)
                mx = _SHAD_X_RE.search(body)
                my = _SHAD_Y_RE.search(body)
                if mx or my:
                    prev_x = shad_segs[-1][3] if shad_segs else init_x
                    prev_y = shad_segs[-1][4] if shad_segs else init_y
                    px = float(mx.group(1)) if mx else prev_x
                    py = float(my.group(1)) if my else prev_y
                    extra = _SHAD_Y_RE.sub("", _SHAD_X_RE.sub("", body)).strip()
                    shad_segs.append((st_f, et_f, acc_f, px, py, extra))
                    continue
            other_t.append(tok)
        elif tok.startswith("\\t("):
            other_t.append(tok)
        else:
            static_tags.append(tok)

    if not has_init_x and shad_segs:
        init_x = shad_segs[0][3]
    if not has_init_y and shad_segs:
        init_y = shad_segs[0][4]

    return {
        "static_tags": static_tags,
        "init_x": init_x,
        "init_y": init_y,
        "segs": shad_segs,
        "other_t": other_t,
    }


def merge_shadtrick_blocks(
    raw_tags: str,
    context: Optional[Dict[str, Any]] = None,
    default_min_shad: float = 0.01,
) -> str:
    """Merge two or more contiguous Move by Shadtrick blocks into one prefix and sequence.

    Preserves a single `\\1a&HFF&\\3a&HFF&\\ko0` prefix and the initial `\\xshad`/`\\yshad`
    offset of the first block, applies `min_shad` anti-flicker protection across inter-node
    handoff transitions using `max(min_shad_1, min_shad_2)` when active, guarantees a
    minimum 1 ms handoff (never emitting `\\t(t,t,...)`), merges static base tags via
    `merge_override_tags`, and never merges across external `{\\r}` barriers from Builder.
    """
    text = str(raw_tags or "")
    if len(_SHADTRICK_MARKER_RE.findall(text)) < 2:
        return text

    # Never merge across explicit external {\r} barriers emitted by Basics/Builder.
    if re.search(r"\{\\r\}", text):
        parts = re.split(r"(\{\\r\})", text)
        return "".join(
            merge_shadtrick_blocks(p, context=context, default_min_shad=default_min_shad)
            if (p != "{\\r}" and len(_SHADTRICK_MARKER_RE.findall(p)) >= 2)
            else p
            for p in parts
        )

    split_parts = _SHADTRICK_MARKER_RE.split(text)
    if len(split_parts) < 3:
        return text

    leading_prefix = split_parts[0]
    parsed_blocks = [_parse_shadtrick_block(chunk) for chunk in split_parts[1:]]

    recorded_ms = []
    if isinstance(context, dict):
        raw_ms = context.get("_shadtrick_min_shads")
        if isinstance(raw_ms, list):
            for v in raw_ms:
                try:
                    recorded_ms.append(max(0.0, float(v)))
                except (TypeError, ValueError):
                    pass

    eff_min_shad = max(recorded_ms) if recorded_ms else max(0.0, float(default_min_shad or 0.0))

    init_x = parsed_blocks[0]["init_x"]
    init_y = parsed_blocks[0]["init_y"]
    prev_end_x = init_x
    prev_end_y = init_y
    prev_end_t = 0.0
    combined_segs: List[Tuple[float, float, float, float, float, str]] = []

    for b_idx, blk in enumerate(parsed_blocks):
        blk_segs = list(blk["segs"])
        if b_idx > 0:
            blk_start_x = blk["init_x"]
            blk_start_y = blk["init_y"]
            if abs(blk_start_x - prev_end_x) > 1e-4 or abs(blk_start_y - prev_end_y) > 1e-4:
                handoff_st = prev_end_t
                if blk_segs and blk_segs[0][0] > handoff_st:
                    handoff_et = max(handoff_st + 1.0, blk_segs[0][0])
                else:
                    handoff_et = handoff_st + 1.0
                    if blk_segs and blk_segs[0][0] < handoff_et:
                        s0 = blk_segs[0]
                        trimmed_st = min(s0[1], handoff_et)
                        blk_segs[0] = (trimmed_st, max(trimmed_st, s0[1]), s0[2], s0[3], s0[4], s0[5])

                adj_start, protected = protect_shad_segment(
                    handoff_st, handoff_et, 1.0,
                    prev_end_x, prev_end_y, blk_start_x, blk_start_y,
                    eff_min_shad,
                )
                if len(protected) == 1 and (handoff_et - handoff_st) < 2.0 and eff_min_shad > 0.0:
                    _, split_prot = protect_shad_segment(
                        handoff_st, handoff_st + 2.0, 1.0,
                        prev_end_x, prev_end_y, blk_start_x, blk_start_y,
                        eff_min_shad,
                    )
                    if len(split_prot) == 2:
                        handoff_et = handoff_st + 2.0
                        if blk_segs and blk_segs[0][0] < handoff_et:
                            s0 = blk_segs[0]
                            trimmed_st = min(s0[1], handoff_et)
                            blk_segs[0] = (trimmed_st, max(trimmed_st, s0[1]), s0[2], s0[3], s0[4], s0[5])
                        protected = split_prot
                if b_idx == 1 and not combined_segs:
                    init_x, init_y = adj_start
                for (pst, pet, pacc, ppx, ppy) in protected:
                    combined_segs.append((pst, pet, pacc, ppx, ppy, ""))
                    prev_end_x, prev_end_y = ppx, ppy
                    prev_end_t = pet

        for (st, et, acc, px, py, extra) in blk_segs:
            combined_segs.append((st, et, acc, px, py, extra))
            prev_end_x, prev_end_y = px, py
            prev_end_t = et

    merged_static = leading_prefix
    merged_other_t: List[str] = []
    for blk in parsed_blocks:
        if blk["static_tags"]:
            cur_str = "".join(blk["static_tags"])
            merged_static = merge_override_tags(merged_static, cur_str) if merged_static else cur_str
        merged_other_t.extend(blk["other_t"])

    # Keep the single canonical shadtrick prefix at the front unless user explicitly overrode \1a/\3a/\ko.
    prefix_tokens = _SHADTRICK_MARKER_STR
    if merged_static:
        if re.search(r"\\1a(?![0-9])", merged_static):
            prefix_tokens = prefix_tokens.replace(r"\1a&HFF&", "")
        if re.search(r"\\3a(?![0-9])", merged_static):
            prefix_tokens = prefix_tokens.replace(r"\3a&HFF&", "")
        if re.search(r"\\ko\d+", merged_static):
            prefix_tokens = prefix_tokens.replace(r"\ko0", "")

    out_parts: List[str] = []
    if prefix_tokens:
        out_parts.append(prefix_tokens)
    if merged_static:
        out_parts.append(merged_static)
    out_parts.append(f"\\xshad{fmt_shad_val(init_x)}\\yshad{fmt_shad_val(init_y)}")

    for (st, et, acc, px, py, extra) in combined_segs:
        st_i = int(round(st))
        et_i = int(round(et))
        acc_str = f"{acc:.2f}," if abs(acc - 1.0) > 0.05 else ""
        out_parts.append(
            f"\\t({st_i},{et_i},{acc_str}\\xshad{fmt_shad_val(px)}\\yshad{fmt_shad_val(py)}{extra})"
        )
    out_parts.extend(merged_other_t)

    if isinstance(context, dict):
        context["_shadtrick_min_shads"] = [eff_min_shad]

    return "".join(out_parts)
