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

"""
Module: text_nodes.py
Architectural Role: String Manipulation, Typographic Transliteration, and Kinematic Layout Engine.

This module provides comprehensive string processing and kinetic text positioning capabilities:
    - String Transformation Utilities: Stripping ASS tags, whitespace normalisation,
      case transforms (upper/lower), substring extraction, and regex/literal replacements.
    - Japanese Syllabic Transliteration (`text_transliterate_kana`): Two-way conversion
      between Romaji, Hiragana, and Katakana, handling digraphs, trigraphs, and geminate consonants (sokuon).
    - Romaji-to-Karaoke Segmentation (`text_romaji_to_karaoke`): Tokenises Latin-script lyrics into
      phonetic mora/syllables and calculates centisecond durations (`\\k`, `\\kf`, `\\ko`, `\\K`) from context.
    - Unified Text Dispatcher (`eval_text_node`): Canonical execution handler for the `Basics/Text` node.
    - Vector Font Rasterisation Bridge (`text_to_shape_node`): Converts strings into ASSdraw vector outlines via `FontVectorEngine`.
    - Text on Path Engine (`text_on_path_core`, `text_on_path_node`): Computes arc lengths along ASSdraw
      splines (lines and cubic Béziers), evaluating exact spatial coordinates and tangential angles (`\\frz`).
    - Kinetic Layout Relocation (`move_text_node`, `MoveTextNode`): Displaces text elements without altering
      global origin coordinates, utilising character spacing (`\\fsp`) and vertical spacer shapes (`\\fscy`),
      with automatic zero-crossing transition partitioning.

Upstream Dependencies:
    - decorators.py: `@pyxis_node` decorator for node registration.
    - node_engine.py: `NODE_REGISTRY`, `_eval_num_expr` for dynamic expression evaluation.
    - font_engine.py: `FontEngine.get_text_extents` for font metrics calculation.
    - font_vector_engine.py: `FontVectorEngine` for vectorising font glyphs to ASSdraw paths.
    - nodes.shape_nodes.py: Spline and curve utilities (`parse_assdraw_segments`, arc length, Bézier evaluations).
    - nodes.tag_nodes.py: Cleaning and numeric formatting helpers (`_clean_num`, `_get_default_dur`, etc.).

Downstream Callers:
    - node_engine.GraphEngine: Dispatches `Basics/Text`, `Functions/Text on Path`, and `Functions/Move by Return`.
    - ass_parser.KaraokeProcessor: Consumes sanitised strings and transliterated mora sequences.
"""

import math
import re
from domain.decorators import pyxis_node
from domain.node_engine import NODE_REGISTRY

_TAG_RE = re.compile(r'\{.*?\}')

def _get_text(context, text):
    """
    Extract explicitly supplied text or resolve fallback string from the active context.

    Inspects unit-level candidates (`active_unit`, `syl`, `char`, `word`) followed by
    line-level candidates (`active_line`, `line`), preferring `text_stripped` over raw `text`.

    Args:
        context (dict | Any): Execution context dictionary containing active AST/ASS structures.
        text (Any): Explicit text passed to the node.

    Returns:
        str: Resolved string content, or empty string if no valid text is found.
    """
    if text is not None and str(text) != "":
        return str(text)
    if isinstance(context, dict):
        unit = context.get('active_unit') or context.get('syl') or context.get('char') or context.get('word')
        if unit:
            t = getattr(unit, 'text_stripped', getattr(unit, 'text', ''))
            if t: return str(t)
        line = context.get('active_line') or context.get('line')
        if line:
            t = getattr(line, 'text_stripped', getattr(line, 'text', ''))
            if t: return str(t)
    return ""


def text_strip_tags(context, text=""):
    """
    Strip all ASS override formatting tags and normalise whitespace.

    Removes curly bracket blocks (`{...}`) and converts ASS hard line breaks
    (`\\N`, `\\n`) and hard spaces (`\\h`) into standard whitespace before trimming.

    Args:
        context (dict | Any): Execution context for fallback text retrieval.
        text (str): Input text containing potential ASS tags.

    Returns:
        str: Sanitised plain-text string.
    """
    raw = _get_text(context, text)
    clean = _TAG_RE.sub("", raw)
    clean = clean.replace(r"\N", " ").replace(r"\n", " ").replace(r"\h", " ")
    return clean.strip()


def text_upper(context, text=""):
    """
    Convert resolved text to uppercase characters.

    Args:
        context (dict | Any): Execution context for fallback text retrieval.
        text (str): Input text to transform.

    Returns:
        str: Uppercase string representation.
    """
    return _get_text(context, text).upper()


def text_lower(context, text=""):
    """
    Convert resolved text to lowercase characters.

    Args:
        context (dict | Any): Execution context for fallback text retrieval.
        text (str): Input text to transform.

    Returns:
        str: Lowercase string representation.
    """
    return _get_text(context, text).lower()


def text_replace(context, text="", search="", replace=""):
    """
    Perform literal substring replacement across resolved text.

    Args:
        context (dict | Any): Execution context for fallback text retrieval.
        text (str): Source text.
        search (str): Substring target to locate.
        replace (str): Replacement string.

    Returns:
        str: Transformed string with occurrences replaced.
    """
    raw = _get_text(context, text)
    return raw.replace(str(search), str(replace))


def text_substring(context, text="", start=0, length=10):
    """
    Extract a contiguous slice from resolved text using dynamic numeric expressions.

    Evaluates `start` and `length` expressions via `_eval_num_expr` against the
    active context to support variable-driven slicing.

    Args:
        context (dict | Any): Execution context for variable evaluation.
        text (str): Source text to slice.
        start (int | str): Zero-based start index or formula.
        length (int | str): Substring character length or formula.

    Returns:
        str: Sliced substring, or full string on evaluation failure.
    """
    st = _get_text(context, text)
    try:
        from domain.node_engine import _eval_num_expr
        s = int(_eval_num_expr(start, context, 0.0)) if str(start).strip() != "" else 0
        l = int(_eval_num_expr(length, context, float(len(st)))) if str(length).strip() != "" else len(st)
        return st[s:s+l]
    except Exception:
        return st


def text_len(context, text=""):
    """
    Calculate the character length of the resolved text.

    Args:
        context (dict | Any): Execution context for fallback text retrieval.
        text (str): Input text.

    Returns:
        int: Number of unicode code points in the string.
    """
    return len(_get_text(context, text))


def text_contains(context, text="", search=""):
    """
    Check if a search substring is present within the resolved text.

    Args:
        context (dict | Any): Execution context for fallback text retrieval.
        text (str): Text to inspect.
        search (str): Substring to query.

    Returns:
        int: `1` if substring is contained, `0` otherwise.
    """
    raw = _get_text(context, text)
    return 1 if str(search) in raw else 0


_KANA_TABLE = [
    ("kya", "きゃ", "キャ"), ("kyu", "きゅ", "キュ"), ("kyo", "きょ", "キョ"),
    ("sha", "しゃ", "シャ"), ("shu", "しゅ", "シュ"), ("sho", "しょ", "ショ"),
    ("cha", "ちゃ", "チャ"), ("chu", "ちゅ", "チュ"), ("cho", "ちょ", "チョ"),
    ("nya", "にゃ", "ニャ"), ("nyu", "にゅ", "ニュ"), ("nyo", "にょ", "ニョ"),
    ("hya", "ひゃ", "ヒャ"), ("hyu", "ひゅ", "ヒュ"), ("hyo", "ひょ", "ヒョ"),
    ("mya", "みゃ", "ミャ"), ("myu", "みゅ", "ミュ"), ("myo", "みょ", "ミョ"),
    ("rya", "りゃ", "リャ"), ("ryu", "りゅ", "リュ"), ("ryo", "りょ", "リョ"),
    ("gya", "ぎゃ", "ギャ"), ("gyu", "ぎゅ", "ギュ"), ("gyo", "ぎょ", "ギョ"),
    ("ja", "じゃ", "ジャ"),   ("ju", "じゅ", "ジュ"),   ("jo", "じょ", "ジョ"),
    ("bya", "びゃ", "ビャ"), ("byu", "びゅ", "ビュ"), ("byo", "びょ", "ビョ"),
    ("pya", "ぴゃ", "ピャ"), ("pyu", "ぴゅ", "ピュ"), ("pyo", "ぴょ", "ピョ"),
    ("a", "あ", "ア"),   ("i", "い", "イ"),   ("u", "う", "ウ"),   ("e", "え", "エ"),   ("o", "お", "オ"),
    ("ka", "か", "カ"),  ("ki", "き", "キ"),  ("ku", "く", "ク"),  ("ke", "け", "ケ"),  ("ko", "こ", "コ"),
    ("sa", "さ", "サ"),  ("shi", "し", "シ"), ("su", "す", "ス"),  ("se", "せ", "セ"),  ("so", "そ", "ソ"),
    ("ta", "た", "タ"),  ("chi", "ち", "チ"), ("tsu", "つ", "ツ"), ("te", "て", "テ"),  ("to", "to", "ト"),
    ("na", "な", "ナ"),  ("ni", "に", "ニ"),  ("nu", "ぬ", "ヌ"),  ("ne", "ね", "ネ"),  ("no", "の", "ノ"),
    ("ha", "は", "ハ"),  ("hi", "ひ", "ヒ"),  ("fu", "ふ", "フ"),  ("he", "へ", "ヘ"),  ("ho", "ほ", "ホ"),
    ("ma", "ま", "マ"),  ("mi", "み", "ミ"),  ("mu", "む", "ム"),  ("me", "め", "メ"),  ("mo", "も", "モ"),
    ("ya", "や", "ヤ"),  ("yu", "ゆ", "ユ"),  ("yo", "よ", "ヨ"),
    ("ra", "ら", "ラ"),  ("ri", "り", "リ"),  ("ru", "る", "ル"),  ("re", "れ", "レ"),  ("ro", "ろ", "ロ"),
    ("wa", "わ", "ワ"),  ("wi", "ゐ", "ヰ"),  ("we", "ゑ", "ヱ"),  ("wo", "を", "ヲ"),
    ("n", "ん", "ン"),
    ("ga", "が", "ガ"),  ("gi", "ぎ", "ギ"),  ("gu", "ぐ", "グ"),  ("ge", "げ", "ゲ"),  ("go", "ご", "ゴ"),
    ("za", "ざ", "ザ"),  ("ji", "じ", "ジ"),  ("zu", "ず", "ズ"),  ("ze", "ぜ", "ゼ"),  ("zo", "ぞ", "ゾ"),
    ("da", "だ", "ダ"),  ("di", "ぢ", "ヂ"),  ("du", "づ", "ヅ"),  ("de", "で", "デ"),  ("do", "ど", "ド"),
    ("ba", "ば", "バ"),  ("bi", "び", "ビ"),  ("bu", "ぶ", "ブ"),  ("be", "べ", "ベ"),  ("bo", "ぼ", "ボ"),
    ("pa", "ぱ", "パ"),  ("pi", "ぴ", "ピ"),  ("pu", "ぷ", "プ"),  ("pe", "ぺ", "ペ"),  ("po", "ぽ", "ポ")
]

_SOKUON_LETTERS = set("bcdfghjklmpqrstvwxyz")


def text_transliterate_kana(context, text="", mode="Romaji to Hiragana"):
    """
    Transliterate Japanese text across Romaji, Hiragana, and Katakana scripts.

    Supported transformation modes:
        - "Romaji to Hiragana": Converts Latin alphabet to Hiragana, handling sokuon gemination (`っ`).
        - "Romaji to Katakana": Converts Latin alphabet to Katakana, handling sokuon gemination (`ッ`).
        - "Hiragana to Katakana": Direct phoneme mapping from Hiragana to Katakana.
        - "Katakana to Hiragana": Direct phoneme mapping from Katakana to Hiragana.
        - "Kana to Romaji": Converts either syllabary into Hepburn Romaji representation.

    Args:
        context (dict | Any): Execution context for fallback text retrieval.
        text (str): Japanese or Romaji input text.
        mode (str): Transliteration direction mode string.

    Returns:
        str: Converted syllabic string.
    """
    txt = _get_text(context, text)
    if not txt:
        return ""
    
    m = str(mode).strip().lower().replace(" a ", " to ")
    
    if "hiragana to katakana" in m or ("hira" in m and "kata" in m and m.index("hira") < m.index("kata")):
        res = txt
        for _, h, k in _KANA_TABLE:
            res = res.replace(h, k)
        res = res.replace("っ", "ッ")
        return res

    elif "katakana to hiragana" in m or ("kata" in m and "hira" in m and m.index("kata") < m.index("hira")):
        res = txt
        for _, h, k in _KANA_TABLE:
            res = res.replace(k, h)
        res = res.replace("ッ", "っ")
        return res

    elif ("kana to romaji" in m or "hiragana to romaji" in m or "katakana to romaji" in m or
          ("romaji" in m and ("kana" in m or "hira" in m or "kata" in m) and m.index("romaji") > min([m.index(x) for x in ["kana", "hira", "kata"] if x in m]))):
        res = txt
        res = res.replace("っ", "t").replace("ッ", "t")
        for r, h, k in sorted(_KANA_TABLE, key=lambda x: len(x[1]), reverse=True):
            res = res.replace(h, r).replace(k, r)
        return res

    elif "katakana" in m or "kata" in m:
        res = txt.lower()
        for c in _SOKUON_LETTERS:
            res = res.replace(c + c, "ッ" + c)
        for r, _, k in sorted(_KANA_TABLE, key=lambda x: len(x[0]), reverse=True):
            res = res.replace(r, k)
        return res

    else:
        res = txt.lower()
        for c in _SOKUON_LETTERS:
            res = res.replace(c + c, "っ" + c)
        for r, h, _ in sorted(_KANA_TABLE, key=lambda x: len(x[0]), reverse=True):
            res = res.replace(r, h)
        return res


_ROMAJI_SYLLABLES = [
    # Trigraphs
    "kya", "kyu", "kyo", "sha", "shu", "sho", "cha", "chu", "cho",
    "nya", "nyu", "nyo", "hya", "hyu", "hyo", "mya", "myu", "myo",
    "rya", "ryu", "ryo", "gya", "gyu", "gyo", "bya", "byu", "byo",
    "pya", "pyu", "pyo", "tsu", "chi", "shi", "dza", "dzu", "dze", "dzo",
    "jya", "jyu", "jyo",
    # Digraphs
    "ka", "ki", "ku", "ke", "ko", "sa", "su", "se", "so", "ta", "te", "to",
    "na", "ni", "nu", "ne", "no", "ha", "hi", "fu", "he", "ho", "ma", "mi",
    "mu", "me", "mo", "ya", "yu", "yo", "ra", "ri", "ru", "re", "ro", "wa",
    "wi", "we", "wo", "ga", "gi", "gu", "ge", "go", "za", "ji", "zu", "ze",
    "zo", "ja", "ju", "jo", "da", "di", "du", "de", "do", "ba", "bi", "bu",
    "be", "bo", "pa", "pi", "pu", "pe", "po", "fa", "fi", "fe", "fo", "ti", "tu",
    "va", "vi", "vu", "ve", "vo",
    # Monographs
    "a", "i", "u", "e", "o", "n",
    "b", "c", "d", "k", "p", "r", "s", "t", "z", "f", "g", "h", "j", "m", "v", "w", "y"
]
_ROMAJI_SORTED = sorted(_ROMAJI_SYLLABLES, key=len, reverse=True)


def _tokenize_romaji_word(word):
    """
    Tokenise an individual Romaji word into phonetic mora syllables.

    Matches longest prefix against sorted trigraphs, digraphs, and monographs
    according to standard Hepburn phonetic tables.

    Args:
        word (str): Single alphabetic word to split.

    Returns:
        list[str]: Sequence of constituent mora strings.
    """
    syllables = []
    i = 0
    w_lower = word.lower()
    n = len(word)
    while i < n:
        matched = False
        for syl in _ROMAJI_SORTED:
            if w_lower.startswith(syl, i):
                syllables.append(word[i:i+len(syl)])
                i += len(syl)
                matched = True
                break
        if not matched:
            syllables.append(word[i])
            i += 1
    return syllables


def text_romaji_to_karaoke(context=None, text="", kmode="k", duration=None, **kwargs):
    """
    Convert Romaji lyric strings into timed ASS karaoke tag sequences.

    Tokenises Latin text into phonetic syllables and calculates individual
    centisecond durations from explicit parameter, `active_unit.duration`, or `active_line.duration`.

    Args:
        context (dict | None): Active execution context.
        text (str): Romaji lyric string to segment.
        kmode (str): Karaoke tag flavour (`"k"`, `"kf"`, `"ko"`, `"K"`).
        duration (float | str | None): Optional total duration override in centiseconds.
        **kwargs: Supplementary parameters.

    Returns:
        str: Segmented karaoke text with inline tags (e.g. `{\\k15}ko{\\k20}no`).
    """
    raw_text = _get_text(context, text)
    if not raw_text:
        return ""
    
    clean_text = _TAG_RE.sub("", raw_text).strip()
    if not clean_text:
        return ""

    clean_kmode = str(kmode or "k").lstrip("\\").strip()
    if clean_kmode not in ("k", "kf", "ko", "K"):
        clean_kmode = "k"

    tokens = re.split(r'(\s+|[^\w\s]+)', clean_text)
    parsed_tokens = []
    total_syllables = 0
    for tok in tokens:
        if not tok:
            continue
        if re.match(r'^\s+$', tok) or re.match(r'^[^\w\s]+$', tok):
            parsed_tokens.append({"type": "separator", "text": tok})
        else:
            syls = _tokenize_romaji_word(tok)
            parsed_tokens.append({"type": "word", "syllables": syls})
            total_syllables += len(syls)

    if total_syllables == 0:
        return clean_text

    dur_cs = None
    if duration is not None and str(duration).strip() != "":
        try:
            from domain.node_engine import _eval_num_expr
            dur_val = float(_eval_num_expr(duration, context, 0.0))
            if dur_val > 0:
                dur_cs = dur_val
        except Exception:
            pass

    if dur_cs is None and isinstance(context, dict):
        unit = context.get('active_unit') or context.get('syl') or context.get('char') or context.get('word')
        u_dur = getattr(unit, 'duration', None)
        if u_dur is not None and u_dur > 0:
            dur_cs = u_dur / 10.0
        else:
            line = context.get('active_line') or context.get('line')
            l_dur = getattr(line, 'duration', None)
            if l_dur is not None and l_dur > 0:
                dur_cs = l_dur / 10.0

    if dur_cs is None or dur_cs <= 0:
        durations = [10] * total_syllables
    else:
        dur_int = max(1, int(round(dur_cs)))
        base = max(1, dur_int // total_syllables)
        rem = dur_int % total_syllables
        durations = [base + (1 if i < rem else 0) for i in range(total_syllables)]

    res = []
    syl_idx = 0
    for item in parsed_tokens:
        if item["type"] == "separator":
            res.append(item["text"])
        else:
            for syl in item["syllables"]:
                d = durations[syl_idx]
                res.append(f"{{\\{clean_kmode}{d}}}{syl}")
                syl_idx += 1

    return "".join(res)


def eval_text_node(context=None, **kwargs):
    """
    Unified canonical execution dispatcher for the `Basics/Text` node.

    Dispatches string operations based on the `operation` property:
        - `striptags`: Strips ASS tags and normalises line breaks.
        - `uppercase` / `lowercase`: Case transformations.
        - `cleanspaces`: Collapses consecutive whitespace.
        - `replace`: String search and substitution.
        - `substring`: Dynamic character slicing.
        - `length`: String character count.
        - `contains`: Boolean substring query (`"1"` or `"0"`).
        - `transliteratekana`: Romaji/Kana conversion.
        - `romajitokaraoke`: Automatic phonetic karaoke segmentation.

    Args:
        context (dict | None): Active execution context.
        **kwargs: Node parameters and inline properties.

    Returns:
        str: Processed text output string.
    """
    operation = str(kwargs.get("operation", kwargs.get("mode", "strip_tags"))).strip()
    ctx = context or {}

    def get_str(key, default=""):
        val = kwargs.get(key)
        if val is None:
            val = kwargs.get(key.lower())
        if val is None or str(val) == "":
            return default
        return str(val)

    text_input = kwargs.get("Text", kwargs.get("text", kwargs.get("texto", kwargs.get("value"))))
    raw_text = _get_text(ctx, text_input)

    op_clean = operation.lower().replace(" ", "").replace("_", "")

    if op_clean in ("striptags", "strip"):
        clean = _TAG_RE.sub("", raw_text)
        clean = clean.replace(r"\N", " ").replace(r"\n", " ").replace(r"\h", " ")
        return clean.strip()

    elif op_clean in ("uppercase", "upper"):
        return raw_text.upper()

    elif op_clean in ("lowercase", "lower"):
        return raw_text.lower()

    elif op_clean in ("cleanspaces", "spaces"):
        clean = re.sub(r'[ \t]+', ' ', raw_text)
        return clean.strip()

    elif op_clean in ("replace",):
        search = get_str("Search", get_str("search", ""))
        replace = get_str("Replace With", get_str("Replace", get_str("replace", "")))
        return raw_text.replace(search, replace)

    elif op_clean in ("substring", "sub"):
        try:
            from domain.node_engine import _eval_num_expr
            st_val = kwargs.get("Start", kwargs.get("start", 0))
            len_val = kwargs.get("Length", kwargs.get("length", len(raw_text)))
            s = int(_eval_num_expr(st_val, ctx, 0.0)) if str(st_val).strip() != "" else 0
            l = int(_eval_num_expr(len_val, ctx, float(len(raw_text)))) if str(len_val).strip() != "" else len(raw_text)
            return raw_text[s:s+l]
        except Exception:
            return raw_text

    elif op_clean in ("length", "len"):
        return str(len(raw_text))

    elif op_clean in ("contains", "contain"):
        search = get_str("Search", get_str("search", ""))
        return "1" if search in raw_text else "0"

    elif op_clean in ("kana", "transliteratekana"):
        mode = get_str("Kana Mode", get_str("kana_mode", get_str("Mode", get_str("mode", "Romaji to Hiragana"))))
        return text_transliterate_kana(ctx, text=raw_text, mode=mode)

    elif op_clean in ("romajitokaraoke", "tokara", "karaoke"):
        kmode = get_str("K Mode", get_str("k_mode", get_str("kmode", "k")))
        dur_val = kwargs.get("Duration (cs)", kwargs.get("duration", kwargs.get("Duration", None)))
        return text_romaji_to_karaoke(ctx, text=raw_text, kmode=kmode, duration=dur_val)

    else:
        return raw_text



def text_to_shape_node(context, text="", font_name=None, font_size=None, bold=None, italic=None, scale=1.0):
    """
    Rasterise typographic characters into continuous ASSdraw vector outlines.

    Delegates font glyph geometry generation to `FontVectorEngine.from_context`.

    Args:
        context (dict | Any): Execution context providing font style references.
        text (str): String or character to vectorise.
        font_name (str | None): Font family override.
        font_size (float | None): Typographic font size in points.
        bold (bool | None): Bold style toggle override.
        italic (bool | None): Italic style toggle override.
        scale (float): Geometric scale factor multiplier.

    Returns:
        str: ASSdraw drawing commands representing glyph outlines (e.g. `m ... b ...`).
    """
    from infrastructure.font_vector_engine import FontVectorEngine
    return FontVectorEngine.from_context(
        text=text,
        context=context,
        font_name=font_name,
        font_size=font_size,
        bold=bold,
        italic=italic,
        scale=scale
    )


def text_on_path_core(
    shape_str: str,
    context: dict = None,
    mode: str = "Center (Centrado)",
    offset: float = 0.0,
    extra_angle: float = 0.0,
    subdivs: int = 30
):
    """
    Calculate position and tangential rotation angle of an active text unit along an ASSdraw path.

    Traces piecewise linear and cubic Bézier segments in the vector path, computes
    arc-length parameterisation, maps relative character or syllable positions
    according to alignment mode, and extracts tangential slope angle in degrees (`\\frz`).

    Alignment Modes:
        - `Left`: Anchors text starting from path origin plus offset.
        - `Right`: Anchors text ending at path terminus minus offset.
        - `Justified`: Distributes characters evenly along the entire path arc length.
        - `Animated` / `Progress`: Drives path traversal via progress factor (`offset`).
        - `Center`: Centred alignment along the path length.

    Args:
        shape_str (str): ASSdraw drawing commands defining the spline trajectory.
        context (dict | None): Context containing `active_unit`, `line`, and metric bounds.
        mode (str): Path distribution and alignment mode.
        offset (float): Metric pixel offset or normalised traversal progress.
        extra_angle (float): Additional angular rotation offset in degrees.
        subdivs (int): Subdivision count for Bézier arc-length approximation.

    Returns:
        tuple: (tag_out, pos_str, frz_str, cur_x, cur_y, total_len, target_dist)
            - `tag_out` (str): Combined ASS positioning and rotation tags (e.g. `\\pos(x,y)\\frz45`).
            - `pos_str` (str): Standalone `\\pos(x,y)` tag.
            - `frz_str` (str): Standalone `\\frz<deg>` tag.
            - `cur_x` (float): Target X coordinate on the path.
            - `cur_y` (float): Target Y coordinate on the path.
            - `total_len` (float): Total cumulative arc length of the path.
            - `target_dist` (float): Exact linear distance from path start to current unit.
    """
    import math
    from domain.nodes.shape_nodes import (
        parse_assdraw_segments,
        _segment_arc_length,
        _map_dist_to_bezier_u,
        _eval_bezier_tangent,
        _eval_bezier_pt,
        resolve_shape_value,
        split_shape_and_tags
    )

    ctx = context if isinstance(context, dict) else {}
    unit = ctx.get('active_unit') or ctx.get('char') or ctx.get('syl') or ctx.get('word') or ctx.get('line')
    line = ctx.get('active_line') or (getattr(unit, 'line', None) if unit else None) or ctx.get('line')

    shp_val = resolve_shape_value(shape_str, ctx)
    if not shp_val and line:
        raw_t = getattr(line, 'raw_text', getattr(line, 'text', ''))
        clip_m = re.search(r'\\i?clip\(([^)]+)\)', raw_t)
        if clip_m:
            shp_val = clip_m.group(1).strip()

    if not shp_val:
        u_cx = float(getattr(unit, 'center', getattr(unit, 'x', 0.0))) if unit else 0.0
        u_cy = float(getattr(unit, 'middle', getattr(unit, 'y', 0.0))) if unit else 0.0
        pos_s = f"\\pos({u_cx:.2f},{u_cy:.2f})".rstrip('0').rstrip('.')
        return pos_s, pos_s, "\\frz0", round(u_cx, 2), round(u_cy, 2), 0.0, 0.0

    # Extract pure ASSdraw geometry for path segment discretization, discarding curve tags
    _, pure_path = split_shape_and_tags(shp_val)
    contours = parse_assdraw_segments(pure_path or shp_val)
    if not contours:
        u_cx = float(getattr(unit, 'center', getattr(unit, 'x', 0.0))) if unit else 0.0
        u_cy = float(getattr(unit, 'middle', getattr(unit, 'y', 0.0))) if unit else 0.0
        pos_s = f"\\pos({u_cx:.2f},{u_cy:.2f})".rstrip('0').rstrip('.')
        return pos_s, pos_s, "\\frz0", round(u_cx, 2), round(u_cy, 2), 0.0, 0.0

    sub = max(5, int(subdivs))
    contour_data = []
    total_len = 0.0

    for c in contours:
        c_len = 0.0
        seg_info = []
        for s in c.get('segments', []):
            s_len, chord_lens, chord_pts = _segment_arc_length(s, subdivs=sub)
            seg_info.append({
                'seg': s,
                'len': s_len,
                'chord_lens': chord_lens,
                'chord_pts': chord_pts,
                'start_dist': total_len + c_len,
                'end_dist': total_len + c_len + s_len
            })
            c_len += s_len
        contour_data.append(seg_info)
        total_len += c_len

    if total_len <= 1e-9:
        p0 = contours[0].get('start', (0.0, 0.0))
        pos_s = f"\\pos({p0[0]:.2f},{p0[1]:.2f})".rstrip('0').rstrip('.')
        return pos_s, pos_s, "\\frz0", round(p0[0], 2), round(p0[1], 2), 0.0, 0.0

    l_width = float(getattr(line, 'width', getattr(unit, 'width', 0.0))) if line else float(getattr(unit, 'width', 0.0) if unit else 0.0)
    l_left = float(getattr(line, 'left', getattr(unit, 'left', 0.0))) if line else float(getattr(unit, 'left', 0.0) if unit else 0.0)
    u_center = float(getattr(unit, 'center', getattr(unit, 'x', l_left + l_width / 2.0))) if unit else (l_left + l_width / 2.0)
    
    unit_dist_in_line = u_center - l_left if line else (l_width / 2.0)

    mode_clean = str(mode).strip().lower()
    offset_val = float(offset)

    if "left" in mode_clean or "izq" in mode_clean:
        lineoffset = offset_val
    elif "right" in mode_clean or "der" in mode_clean:
        lineoffset = total_len - l_width - offset_val
    elif "justif" in mode_clean:
        if abs(offset_val) > 1e-9:
            lineoffset = (total_len - l_width) * offset_val
        elif unit and hasattr(unit, 'i') and hasattr(unit, 'n'):
            ci = float(getattr(unit, 'i', 1))
            cn = float(getattr(unit, 'n', 1))
            progress_char = (ci - 1.0) / (cn - 1.0) if cn > 1 else 0.5
            lineoffset = (total_len - l_width) * progress_char
        else:
            lineoffset = (total_len - l_width) / 2.0
    elif "anim" in mode_clean or "prog" in mode_clean:
        lineoffset = (total_len - l_width) * (1.0 - offset_val)
    else:
        lineoffset = (total_len - l_width) / 2.0 + offset_val

    target = lineoffset + unit_dist_in_line

    target_clamped = target
    if target_clamped < 0.0:
        target_clamped = 0.0
    elif target_clamped > total_len:
        target_clamped = total_len

    cur_x, cur_y = 0.0, 0.0
    dx, dy = 1.0, 0.0
    found_pt = False

    for c_segs in contour_data:
        for s_info in c_segs:
            s_d0 = s_info['start_dist']
            s_d1 = s_info['end_dist']
            s_len = s_info['len']
            if (s_d0 <= target_clamped <= s_d1) or (target_clamped >= total_len and s_d1 >= total_len - 1e-9):
                local_d = target_clamped - s_d0
                seg = s_info['seg']
                if seg['type'] == 'l':
                    u = local_d / s_len if s_len > 1e-9 else 0.0
                    p0, p1 = seg['p0'], seg['p1']
                    cur_x = p0[0] + u * (p1[0] - p0[0])
                    cur_y = p0[1] + u * (p1[1] - p0[1])
                    dx = p1[0] - p0[0]
                    dy = p1[1] - p0[1]
                else:
                    u = _map_dist_to_bezier_u(local_d, s_info['chord_lens'], sub)
                    p0, p1, p2, p3 = seg['p0'], seg['p1'], seg['p2'], seg['p3']
                    cur_x, cur_y = _eval_bezier_pt(p0, p1, p2, p3, u)
                    dx, dy = _eval_bezier_tangent(p0, p1, p2, p3, u)
                found_pt = True
                break
        if found_pt:
            break

    if not found_pt:
        if contour_data and contour_data[-1]:
            last_s = contour_data[-1][-1]['seg']
            p_end = last_s.get('p1' if last_s['type'] == 'l' else 'p3', (0.0, 0.0))
            cur_x, cur_y = p_end[0], p_end[1]
            if last_s['type'] == 'l':
                dx = last_s['p1'][0] - last_s['p0'][0]
                dy = last_s['p1'][1] - last_s['p0'][1]
            else:
                dx, dy = _eval_bezier_tangent(last_s['p0'], last_s['p1'], last_s['p2'], last_s['p3'], 1.0)
        else:
            cur_x, cur_y = contours[0].get('start', (0.0, 0.0))

    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        dx, dy = 1.0, 0.0

    angle_deg = (math.degrees(math.atan2(dx, dy)) - 90.0) + float(extra_angle)
    while angle_deg > 180.0:
        angle_deg -= 360.0
    while angle_deg <= -180.0:
        angle_deg += 360.0
    angle_deg = round(angle_deg, 2)

    pos_str = f"\\pos({cur_x:.2f},{cur_y:.2f})".rstrip('0').rstrip('.').replace('.\\', '\\')
    if pos_str.endswith('.'):
        pos_str = pos_str[:-1]
    
    frz_val_str = f"{angle_deg:.2f}".rstrip('0').rstrip('.')
    if not frz_val_str or frz_val_str == "-0" or frz_val_str == "0":
        frz_val_str = "0"
    frz_str = f"\\frz{frz_val_str}"

    if angle_deg != 0.0 and frz_val_str != "0":
        tag_out = f"{pos_str}{frz_str}"
    else:
        tag_out = pos_str

    return tag_out, pos_str, frz_str, round(cur_x, 2), round(cur_y, 2), round(total_len, 2), round(target, 2)


def text_on_path_node(
    context=None,
    shape="",
    mode="Center",
    offset=0.0,
    extra_angle=0.0,
    subdivs=30
):
    """
    Controller node for Text on Path (`Functions/Text on Path`).

    Evaluates dynamic numeric expressions in properties, calls `text_on_path_core`,
    and packs results for downstream dataflow connections.

    Args:
        context (dict | None): Active execution context.
        shape (str): ASSdraw spline or shape reference.
        mode (str): Path alignment mode.
        offset (float | str): Offset expression.
        extra_angle (float | str): Angular offset expression.
        subdivs (int | str): Curve subdivision count expression.

    Returns:
        tuple: (tag_out, pos_str, frz_str, x_val, y_val, total_len)
    """
    from domain.node_engine import _eval_num_expr

    ctx = context or {}
    shp_val = str(shape or "").strip()
    mode_str = str(mode or "Center").strip()

    off_val = float(_eval_num_expr(offset, ctx, 0.0))
    extra_ang = float(_eval_num_expr(extra_angle, ctx, 0.0))
    sub_val = int(float(_eval_num_expr(subdivs, ctx, 30.0)))

    tag_out, pos_str, frz_str, x_val, y_val, total_len, target_dist = text_on_path_core(
        shape_str=shp_val,
        context=ctx,
        mode=mode_str,
        offset=off_val,
        extra_angle=extra_ang,
        subdivs=sub_val
    )

    return tag_out, pos_str, frz_str, x_val, y_val, total_len


NODE_REGISTRY["Basics/Text"] = eval_text_node
NODE_REGISTRY["Text"] = eval_text_node
NODE_REGISTRY["Functions/Text on Path"] = text_on_path_node
NODE_REGISTRY["Text on Path"] = text_on_path_node
NODE_REGISTRY["Text/Text on Path"] = text_on_path_node
NODE_REGISTRY["Romaji to Karaoke"] = text_romaji_to_karaoke
NODE_REGISTRY["Functions/Romaji to Karaoke"] = text_romaji_to_karaoke
NODE_REGISTRY["Text/Romaji to Karaoke"] = text_romaji_to_karaoke


def _resolve_context_style(context):
    """
    Extract typographic style attributes from the active context or line reference.

    Inspects `context['style']`, `context['active_style']`, or `line.styleref`
    to resolve font family, size, bold, italic, scaling, spacing, and colours.

    Args:
        context (dict | Any): Active execution context.

    Returns:
        dict: Normalised style dictionary with font metrics.
    """
    if isinstance(context, dict):
        st = context.get('style') or context.get('active_style') or context.get('styleref')
        if isinstance(st, dict):
            return st
        if st is not None:
            d = {}
            for k in ("name", "fontname", "fontsize", "bold", "italic", "underline", "strikeout",
                      "scale_x", "scale_y", "spacing", "angle", "borderstyle", "outline",
                      "shadow", "align", "alignment", "margin_l", "margin_r", "margin_v",
                      "color1", "color2", "color3", "color4"):
                if hasattr(st, k):
                    d[k] = getattr(st, k)
            if d:
                return d
        line = context.get('active_line') or context.get('line')
        if line and hasattr(line, 'styleref'):
            return _resolve_context_style({'style': line.styleref})
    return {"fontname": "Arial", "fontsize": 30.0, "scale_x": 100.0, "scale_y": 100.0, "spacing": 0.0}


def _split_axis_transitions(segments, off_init, tag_name):
    """
    Deconstruct ASS animated transitions crossing zero on a displacement axis.

    VSFilter and libass do not support negative font scale (`\\fscy`) or inverse spacing
    without rendering artifacts. When a transition moves across zero (positive to negative
    or negative to positive), this function splits the interval at the exact analytical
    zero-crossing instant (accounting for acceleration exponent) and generates separate
    positive and negative transition sub-blocks.

    Args:
        segments (list[tuple[float, float, float, float]]): Sequence of `(st, et, accel, target)` tuples.
        off_init (float): Initial axis offset.
        tag_name (str): ASS tag identifier (e.g. `"\\fsp"` or `"\\fscy"`).

    Returns:
        tuple[list[str], list[str]]: (positive_transitions, negative_transitions)
    """
    trans_p = []
    trans_n = []
    prev_v = float(off_init)

    for st, et, accel, v in segments:
        st_f = float(st)
        et_f = float(et)
        acc_f = float(accel) if accel and float(accel) > 0 else 1.0
        acc_str = f"{acc_f:.2f}," if abs(acc_f - 1.0) > 0.05 else ""
        v_f = float(v)

        if prev_v >= 0.0 and v_f >= 0.0:
            trans_p.append(f"\\t({st_f:.2f},{et_f:.2f},{acc_str}{tag_name}{v_f:.2f})")
        elif prev_v <= 0.0 and v_f <= 0.0:
            trans_n.append(f"\\t({st_f:.2f},{et_f:.2f},{acc_str}{tag_name}{abs(v_f):.2f})")
        elif prev_v > 0.0 and v_f < 0.0:
            frac = prev_v / (prev_v - v_f)
            u = frac ** (1.0 / acc_f) if acc_f != 1.0 else frac
            t_split = st_f + (et_f - st_f) * u
            trans_p.append(f"\\t({st_f:.2f},{t_split:.2f},{acc_str}{tag_name}0.00)")
            trans_n.append(f"\\t({t_split:.2f},{et_f:.2f},{acc_str}{tag_name}{abs(v_f):.2f})")
        elif prev_v < 0.0 and v_f > 0.0:
            frac = abs(prev_v) / (v_f - prev_v)
            u = frac ** (1.0 / acc_f) if acc_f != 1.0 else frac
            t_split = st_f + (et_f - st_f) * u
            trans_n.append(f"\\t({st_f:.2f},{t_split:.2f},{acc_str}{tag_name}0.00)")
            trans_p.append(f"\\t({t_split:.2f},{et_f:.2f},{acc_str}{tag_name}{v_f:.2f})")

        prev_v = v_f

    return trans_p, trans_n


def _eval_movetext_num(val, default, label, context, decimals=2):
    """Evaluate a numeric expression with an isolated stochastic callsite label."""
    from domain.nodes.tag_nodes import _clean_num

    has_ctx = isinstance(context, dict)
    prev_label = context.get("_active_callsite_label") if has_ctx else None
    if has_ctx:
        context["_active_callsite_label"] = label
    try:
        res = _clean_num(val, default=default, decimals=decimals, context=context)
        return float(res) if res is not None else float(default)
    finally:
        if has_ctx:
            if prev_label is None:
                context.pop("_active_callsite_label", None)
            else:
                context["_active_callsite_label"] = prev_label


def _eval_movetext_pair(raw_val, default_x, default_y, label_prefix, context, decimals=2):
    """Parse an 'x, y' coordinate pair or sequence and evaluate each component."""
    from domain.string_evaluator import _split_top_level_commas

    if isinstance(raw_val, (list, tuple)):
        parts = [raw_val[0] if len(raw_val) > 0 else default_x, raw_val[1] if len(raw_val) > 1 else default_y]
    else:
        s = str(raw_val if raw_val is not None else "").strip()
        if not s:
            return float(default_x), float(default_y)
        tokens = [tok.strip() for tok in _split_top_level_commas(s) if tok.strip() != ""]
        if len(tokens) == 0:
            return float(default_x), float(default_y)
        if len(tokens) == 1:
            x_val = _eval_movetext_num(tokens[0], default_x, f"{label_prefix}:x", context, decimals=decimals)
            return x_val, float(default_y)
        parts = [tokens[0], tokens[1]]

    x_val = _eval_movetext_num(parts[0], default_x, f"{label_prefix}:x", context, decimals=decimals)
    y_val = _eval_movetext_num(parts[1], default_y, f"{label_prefix}:y", context, decimals=decimals)
    return x_val, y_val


def _parse_movetext_timing(raw_timing, prev_t2, def_dur, row_idx, context):
    """Parse a 't1, t2, acc' timing specification into `(st, et, accel)` floats."""
    from domain.string_evaluator import _split_top_level_commas

    if isinstance(raw_timing, (list, tuple)):
        tokens = [str(x).strip() for x in raw_timing if str(x).strip() != ""]
    else:
        s = str(raw_timing if raw_timing is not None else "").strip()
        tokens = [tok.strip() for tok in _split_top_level_commas(s) if tok.strip() != ""] if s else []

    if not tokens:
        return float(prev_t2), float(def_dur), 1.0
    if len(tokens) == 1:
        et = _eval_movetext_num(tokens[0], def_dur, f"movetext:r{row_idx}:t2", context)
        return float(prev_t2), et, 1.0
    if len(tokens) == 2:
        st = _eval_movetext_num(tokens[0], prev_t2, f"movetext:r{row_idx}:t1", context)
        et = _eval_movetext_num(tokens[1], def_dur, f"movetext:r{row_idx}:t2", context)
        return st, et, 1.0

    st = _eval_movetext_num(tokens[0], prev_t2, f"movetext:r{row_idx}:t1", context)
    et = _eval_movetext_num(tokens[1], def_dur, f"movetext:r{row_idx}:t2", context)
    acc = _eval_movetext_num(tokens[2], 1.0, f"movetext:r{row_idx}:acc", context)
    if acc <= 0.0:
        acc = 1.0
    return st, et, acc


def _normalize_movetext_points(pts, anchor_mode):
    """Normalize sampled 2D trajectory waypoints around the selected anchor."""
    if not pts:
        return []
    mode = str(anchor_mode or "center").strip().lower()
    if mode == "first_point":
        p0_x, p0_y = pts[0][0], pts[0][1]
        return [(p[0] - p0_x, p[1] - p0_y, p[2] if len(p) >= 3 else 0.0) for p in pts]
    if mode == "origin":
        return list(pts)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    bx = (min(xs) + max(xs)) / 2.0
    by = (min(ys) + max(ys)) / 2.0
    return [(p[0] - bx, p[1] - by, p[2] if len(p) >= 3 else 0.0) for p in pts]


def _flatten_shape_anchors_linear(shape_str):
    """Extract ASSDraw anchor points, flattening cubic Bezier segments directly to P4."""
    if not shape_str or not isinstance(shape_str, str):
        return []
    tokens = shape_str.strip().split()
    i = 0
    cmd = "m"
    curr_x, curr_y = 0.0, 0.0
    pts = []
    cum_dist = 0.0
    has_start = False

    while i < len(tokens):
        tok = tokens[i]
        if tok in ("m", "l", "b", "s", "p", "c"):
            cmd = tok
            i += 1
            continue
        if cmd == "m":
            try:
                nx, ny = float(tokens[i]), float(tokens[i + 1])
                if has_start:
                    cum_dist += math.hypot(nx - curr_x, ny - curr_y)
                curr_x, curr_y = nx, ny
                pts.append((curr_x, curr_y, cum_dist))
                has_start = True
                i += 2
            except (ValueError, IndexError):
                i += 1
        elif cmd == "l":
            try:
                nx, ny = float(tokens[i]), float(tokens[i + 1])
                cum_dist += math.hypot(nx - curr_x, ny - curr_y)
                curr_x, curr_y = nx, ny
                if not has_start:
                    pts.append((curr_x, curr_y, 0.0))
                    has_start = True
                else:
                    pts.append((curr_x, curr_y, cum_dist))
                i += 2
            except (ValueError, IndexError):
                i += 1
        elif cmd == "b":
            try:
                # Flatten Bezier curve directly from P1 to P4, ignoring handles P2 and P3.
                nx, ny = float(tokens[i + 4]), float(tokens[i + 5])
                cum_dist += math.hypot(nx - curr_x, ny - curr_y)
                curr_x, curr_y = nx, ny
                if not has_start:
                    pts.append((curr_x, curr_y, 0.0))
                    has_start = True
                else:
                    pts.append((curr_x, curr_y, cum_dist))
                i += 6
            except (ValueError, IndexError):
                i += 1
        else:
            i += 1

    return pts


def _resample_shape_by_points(shape_str, points_count):
    """Sample exactly `points_count` equidistant waypoints along an ASSDraw path."""
    n_pts = int(points_count)
    if not shape_str or not isinstance(shape_str, str) or n_pts < 2:
        return _flatten_shape_anchors_linear(shape_str)

    tokens = shape_str.strip().split()
    i = 0
    cmd = "m"
    curr_x, curr_y = 0.0, 0.0
    segments = []
    while i < len(tokens):
        tok = tokens[i]
        if tok in ("m", "l", "b", "s", "p", "c"):
            cmd = tok
            i += 1
            continue
        if cmd == "m":
            try:
                curr_x, curr_y = float(tokens[i]), float(tokens[i + 1])
                i += 2
            except (ValueError, IndexError):
                i += 1
        elif cmd == "l":
            try:
                nx, ny = float(tokens[i]), float(tokens[i + 1])
                segments.append(("l", curr_x, curr_y, nx, ny))
                curr_x, curr_y = nx, ny
                i += 2
            except (ValueError, IndexError):
                i += 1
        elif cmd == "b":
            try:
                x1, y1 = float(tokens[i]), float(tokens[i + 1])
                x2, y2 = float(tokens[i + 2]), float(tokens[i + 3])
                x3, y3 = float(tokens[i + 4]), float(tokens[i + 5])
                segments.append(("b", curr_x, curr_y, x1, y1, x2, y2, x3, y3))
                curr_x, curr_y = x3, y3
                i += 6
            except (ValueError, IndexError):
                i += 1
        else:
            i += 1

    if not segments:
        return [(curr_x, curr_y, 0.0)]

    dense = [(segments[0][1], segments[0][2], 0.0)]
    cum = 0.0
    for seg in segments:
        if seg[0] == "l":
            _, x0, y0, x1, y1 = seg
            cum += math.hypot(x1 - x0, y1 - y0)
            dense.append((x1, y1, cum))
        else:
            _, x0, y0, x1, y1, x2, y2, x3, y3 = seg
            steps = 48
            px, py = x0, y0
            for s in range(1, steps + 1):
                t = s / float(steps)
                mt = 1.0 - t
                nx = (mt ** 3) * x0 + 3 * (mt ** 2) * t * x1 + 3 * mt * (t ** 2) * x2 + (t ** 3) * x3
                ny = (mt ** 3) * y0 + 3 * (mt ** 2) * t * y1 + 3 * mt * (t ** 2) * y2 + (t ** 3) * y3
                cum += math.hypot(nx - px, ny - py)
                dense.append((nx, ny, cum))
                px, py = nx, ny

    total_len = dense[-1][2]
    if total_len <= 1e-9:
        return [(dense[0][0], dense[0][1], 0.0)] * n_pts

    out = []
    seg_idx = 0
    for k in range(n_pts):
        target_d = total_len * (k / float(n_pts - 1))
        while seg_idx < len(dense) - 2 and dense[seg_idx + 1][2] < target_d:
            seg_idx += 1
        p0 = dense[seg_idx]
        p1 = dense[seg_idx + 1]
        span = p1[2] - p0[2]
        if span <= 1e-9:
            out.append((p0[0], p0[1], target_d))
        else:
            frac = max(0.0, min(1.0, (target_d - p0[2]) / span))
            out.append((p0[0] + (p1[0] - p0[0]) * frac, p0[1] + (p1[1] - p0[1]) * frac, target_d))
    return out


def _apply_traversal_order(pts, order, context):
    """Reorder waypoints according to canonical 1D order plus 'pingpong' and recompute distances."""
    import random

    k = len(pts)
    if k <= 1:
        return list(pts)

    ord_str = str(order or "normal").strip().lower()
    if ord_str == "invert":
        ordered = list(reversed(pts))
    elif ord_str == "5":
        mid = (k - 1) / 2.0
        idxs = sorted(range(k), key=lambda idx: (abs(idx - mid), idx))
        ordered = [pts[i] for i in idxs]
    elif ord_str == "-5":
        mid = (k - 1) / 2.0
        idxs = sorted(range(k), key=lambda idx: (-abs(idx - mid), idx))
        ordered = [pts[i] for i in idxs]
    elif ord_str == "odd_even":
        ordered = [pts[i] for i in range(0, k, 2)] + [pts[i] for i in range(1, k, 2)]
    elif ord_str == "rand":
        from domain.nodes.math_nodes import _get_callsite_id
        rng = random.Random(str(_get_callsite_id({}, context)))
        idxs = list(range(k))
        rng.shuffle(idxs)
        ordered = [pts[i] for i in idxs]
    elif ord_str == "pingpong":
        ordered = list(pts) + list(reversed(pts[1:-1])) + [pts[0]]
    else:
        ordered = list(pts)

    rebuilt = [(ordered[0][0], ordered[0][1], 0.0)]
    cum = 0.0
    for i in range(1, len(ordered)):
        cum += math.hypot(ordered[i][0] - ordered[i - 1][0], ordered[i][1] - ordered[i - 1][1])
        rebuilt.append((ordered[i][0], ordered[i][1], cum))
    return rebuilt


def _parse_movetext_coord_list_to_assdraw(raw_val, context):
    """Parse a coordinate list ('x1, y1, x2, y2', 'x1, y1; x2, y2', or pairs) into ASSDraw."""
    from domain.string_evaluator import _split_top_level_commas

    pairs = []
    if isinstance(raw_val, (list, tuple)):
        if raw_val and isinstance(raw_val[0], (list, tuple)):
            for idx, item in enumerate(raw_val):
                if len(item) >= 2:
                    px = _eval_movetext_num(item[0], 0.0, f"movetext:pt{idx}:x", context)
                    py = _eval_movetext_num(item[1], 0.0, f"movetext:pt{idx}:y", context)
                    pairs.append((px, py))
        else:
            flat = list(raw_val)
            for idx in range(0, len(flat) - 1, 2):
                px = _eval_movetext_num(flat[idx], 0.0, f"movetext:pt{idx // 2}:x", context)
                py = _eval_movetext_num(flat[idx + 1], 0.0, f"movetext:pt{idx // 2}:y", context)
                pairs.append((px, py))
    else:
        s = str(raw_val or "").strip()
        if not s:
            return ""
        if ";" in s:
            for idx, seg in enumerate(s.split(";")):
                seg = seg.strip()
                if not seg:
                    continue
                px, py = _eval_movetext_pair(seg, 0.0, 0.0, f"movetext:pt{idx}", context)
                pairs.append((px, py))
        else:
            tokens = [tok.strip() for tok in _split_top_level_commas(s) if tok.strip() != ""]
            for idx in range(0, len(tokens) - 1, 2):
                px = _eval_movetext_num(tokens[idx], 0.0, f"movetext:pt{idx // 2}:x", context)
                py = _eval_movetext_num(tokens[idx + 1], 0.0, f"movetext:pt{idx // 2}:y", context)
                pairs.append((px, py))

    if not pairs:
        return ""
    parts = [f"m {pairs[0][0]:.4f} {pairs[0][1]:.4f}"]
    for px, py in pairs[1:]:
        parts.append(f"l {px:.4f} {py:.4f}")
    return " ".join(parts)


def _close_assdraw_contours(shape_str):
    """Close unclosed ASSDraw contours by appending a straight segment back to start."""
    if not shape_str or not isinstance(shape_str, str):
        return shape_str or ""
    tokens = shape_str.strip().split()
    if not tokens:
        return ""
    out = []
    i = 0
    cmd = "m"
    start_x, start_y = None, None
    curr_x, curr_y = 0.0, 0.0
    has_seg = False

    def _flush_close():
        nonlocal start_x, start_y, curr_x, curr_y, has_seg
        if has_seg and start_x is not None and start_y is not None:
            if math.hypot(curr_x - start_x, curr_y - start_y) > 1e-4:
                out.extend(["l", f"{start_x:.4f}", f"{start_y:.4f}"])
                curr_x, curr_y = start_x, start_y
        has_seg = False

    while i < len(tokens):
        tok = tokens[i]
        if tok in ("m", "l", "b", "s", "p", "c"):
            if tok == "m":
                _flush_close()
            cmd = tok
            out.append(tok)
            i += 1
            continue
        if cmd == "m":
            try:
                nx, ny = float(tokens[i]), float(tokens[i + 1])
                start_x, start_y = nx, ny
                curr_x, curr_y = nx, ny
                out.extend([tokens[i], tokens[i + 1]])
                i += 2
            except (ValueError, IndexError):
                out.append(tok)
                i += 1
        elif cmd == "l":
            try:
                nx, ny = float(tokens[i]), float(tokens[i + 1])
                curr_x, curr_y = nx, ny
                has_seg = True
                out.extend([tokens[i], tokens[i + 1]])
                i += 2
            except (ValueError, IndexError):
                out.append(tok)
                i += 1
        elif cmd == "b":
            try:
                nx, ny = float(tokens[i + 4]), float(tokens[i + 5])
                curr_x, curr_y = nx, ny
                has_seg = True
                out.extend(tokens[i:i + 6])
                i += 6
            except (ValueError, IndexError):
                out.append(tok)
                i += 1
        else:
            out.append(tok)
            i += 1

    _flush_close()
    return " ".join(out)


def _get_video_frame_dur_ms(context):
    """Return active video frame duration in milliseconds from SourceMetadata SSOT (immune to FBF overrides)."""
    from domain.source_metadata import get_frame_dur_ms

    return get_frame_dur_ms(context)


def _thin_step_points_to_frame_dur(pts, win_span_ms, frame_dur_ms, accel=1.0):
    """Drop intermediate step-mode waypoints whose elapsed duration is shorter than one video frame.

    Preserves the first and last waypoints exactly. Never called for explicit `points` or
    `trajectory` (vertex) modes, nor for analytical zero-crossing splits.
    """
    if not pts or len(pts) <= 2 or win_span_ms <= 0.0 or frame_dur_ms <= 0.0:
        return pts

    total_dist = float(pts[-1][2]) if len(pts[-1]) >= 3 else 0.0
    if total_dist <= 1e-6:
        return pts

    eff_accel = float(accel) if accel and float(accel) > 0.0 else 1.0
    kept = [pts[0]]
    last_t = 0.0
    for i in range(1, len(pts) - 1):
        norm_d = max(0.0, min(1.0, float(pts[i][2]) / total_dist))
        cur_t = win_span_ms * (norm_d ** eff_accel)
        if (cur_t - last_t) >= frame_dur_ms - 1e-6:
            kept.append(pts[i])
            last_t = cur_t

    # Always keep the final endpoint, replacing a stub penultimate stop if shorter than one frame.
    if len(kept) >= 2 and (win_span_ms - last_t) < frame_dur_ms - 1e-6:
        kept[-1] = pts[-1]
    else:
        kept.append(pts[-1])
    return kept


def _resolve_movetext_path_data(path_data, input_interpret, path_sample_mode, sample_value, context, close_path=False):
    """Resolve `path_data` (ASSDraw, shape.* preset, or coordinate list) into sampled waypoints."""
    from domain.nodes.shape_nodes import resolve_shape_value, split_shape_and_tags
    from domain.nodes.tag_nodes import _resample_shape_arc_length

    if path_data is None:
        return []

    raw = path_data
    if isinstance(raw, (list, tuple)):
        assdraw = _parse_movetext_coord_list_to_assdraw(raw, context)
    else:
        raw_str = str(raw).strip()
        if not raw_str:
            return []
        _, stripped_raw_body = split_shape_and_tags(raw_str)
        body_check = (stripped_raw_body or raw_str).strip()
        is_assdraw_cmd = bool(
            body_check.lower().startswith("m ") or re.search(r"\b[mlbc]\s+-?\d", body_check, re.IGNORECASE)
        )
        is_shape_preset = body_check.lower().startswith("shape.")
        is_paren_expr = False
        if body_check.startswith("(") and body_check.endswith(")"):
            _depth = 0
            _wraps_all = True
            for _idx, _ch in enumerate(body_check):
                if _ch == "(":
                    _depth += 1
                elif _ch == ")":
                    _depth -= 1
                    if _depth == 0 and _idx < len(body_check) - 1:
                        _wraps_all = False
                        break
            is_paren_expr = _wraps_all and _depth == 0
        is_coord_list = (
            (not is_assdraw_cmd)
            and (not is_shape_preset)
            and (not is_paren_expr)
            and (";" in body_check or "," in body_check)
        )

        if is_coord_list:
            assdraw = _parse_movetext_coord_list_to_assdraw(body_check, context)
        else:
            try:
                resolved = resolve_shape_value(raw_str, context)
                if isinstance(resolved, list):
                    resolved = resolved[0] if resolved else ""
                _, pure_traj = split_shape_and_tags(resolved or raw_str)
                candidate = (pure_traj or resolved or raw_str).strip()
            except Exception:
                candidate = raw_str

            if candidate.lower().startswith("m ") or re.search(r"\b[mlbc]\s+-?\d", candidate, re.IGNORECASE):
                assdraw = candidate
            else:
                assdraw = _parse_movetext_coord_list_to_assdraw(candidate, context)

    if not assdraw:
        return []

    is_close = close_path is True or str(close_path).strip().lower() in ("true", "1", "yes")
    if is_close:
        assdraw = _close_assdraw_contours(assdraw)

    interp = str(input_interpret or "trajectory").strip().lower()
    sample_mode = str(path_sample_mode or "step").strip().lower()

    if interp == "trajectory":
        return _flatten_shape_anchors_linear(assdraw)

    if sample_mode == "points":
        sv_str = str(sample_value if sample_value is not None else "0").strip()
        if re.match(r"^\d+$", sv_str):
            pts_count = int(sv_str)
            if pts_count >= 2:
                return _resample_shape_by_points(assdraw, pts_count)
        return _flatten_shape_anchors_linear(assdraw)

    step_f = _eval_movetext_num(sample_value, 0.0, "movetext:sample_value", context)
    if step_f <= 0.0:
        return _flatten_shape_anchors_linear(assdraw)
    return _resample_shape_arc_length(assdraw, step_px=max(0.5, step_f))


def _eval_movetext_extra_tags(inline_val, wired_val, row_ctx, label):
    """Evaluate and merge inline and wired extra tags for a Move by Return row (wired takes priority)."""
    from domain.string_evaluator import eval_string_template, merge_override_tags

    has_ctx = isinstance(row_ctx, dict)
    prev_label = row_ctx.get("_active_callsite_label") if has_ctx else None
    if has_ctx:
        row_ctx["_active_callsite_label"] = label
    try:
        inline_eval = ""
        if inline_val is not None and str(inline_val).strip():
            inline_eval = eval_string_template(str(inline_val).strip(), row_ctx)
            inline_eval = re.sub(r"[{}]+", "", inline_eval).strip()
            if inline_eval and not inline_eval.startswith("\\"):
                inline_eval = "\\" + inline_eval

        wired_eval = ""
        if wired_val is not None and str(wired_val).strip():
            wired_eval = eval_string_template(str(wired_val).strip(), row_ctx)
            wired_eval = re.sub(r"[{}]+", "", wired_eval).strip()
            if wired_eval and not wired_eval.startswith("\\"):
                wired_eval = "\\" + wired_eval

        if inline_eval and wired_eval:
            merged = merge_override_tags(f"{{{inline_eval}}}", f"{{{wired_eval}}}").strip()
            return merged[1:-1] if (merged.startswith("{") and merged.endswith("}")) else merged
        return wired_eval or inline_eval
    finally:
        if has_ctx:
            if prev_label is None:
                row_ctx.pop("_active_callsite_label", None)
            else:
                row_ctx["_active_callsite_label"] = prev_label


def _prepare_move_text_payload(raw_text, context):
    """Extract and evaluate leading or inline ASS tags from the primary Text input.

    Returns:
        tuple[str, str, bool]: `(evaluated_lead_tags_body, pure_body, is_shape)`
    """
    from domain.nodes.shape_nodes import split_shape_and_tags
    from domain.string_evaluator import eval_string_template, evaluate_ass_line_tag_blocks

    lead_tags_raw, pure_body = split_shape_and_tags(raw_text)
    stripped_raw = str(raw_text or "").strip()
    stripped_body = str(pure_body or "").strip()

    is_shape = bool(
        stripped_raw.startswith("m ")
        or stripped_raw.startswith(r"{\p1}")
        or stripped_raw.startswith(r"\p1")
        or bool(re.match(r'^m\s+-?\d', stripped_body))
    )

    eval_lead = ""
    if lead_tags_raw:
        lead_inner = re.sub(r"[{}]+", "", str(lead_tags_raw)).strip()
        if lead_inner:
            eval_lead = eval_string_template(lead_inner, context) if context is not None else eval_string_template(lead_inner, {})
            eval_lead = re.sub(r"[{}]+", "", eval_lead).strip()
            if eval_lead and not eval_lead.startswith("\\"):
                eval_lead = "\\" + eval_lead

    if is_shape:
        eval_lead = re.sub(r"\\p[0-9]+", "", eval_lead)
    elif pure_body and "{" in pure_body:
        pure_body = evaluate_ass_line_tag_blocks(pure_body, context)

    return eval_lead, pure_body, is_shape


_MOVE_TEXT_WRAPPER_PATTERN = (
    r"\{\\r\\fscy(?P<y1>-?\d+(?:\.\d+)?)(?P<tp>.*?)\\p1\}m 0 0 m 0 100 \{\\p0\}\\N"
    r"\{\\p0\\r\\alpha&HFF&\\fsp(?P<x1>-?\d+(?:\.\d+)?)(?P<tpx>.*?)\}\."
    r"\{(?P<inner>.*?)\}(?P<body>.*?)"
    r"\{\\p0\\r\\alpha&HFF&\\fsp(?P<x2>-?\d+(?:\.\d+)?)(?P<tnx>.*?)\}\."
    r"\\N\{\\r\\fscy(?P<y2>-?\d+(?:\.\d+)?)(?P<tn>.*?)\\p1\}m 0 0 m 0 100 \{\\p0\}"
)
_MOVE_TEXT_WRAPPER_FULL_RE = re.compile(r"^" + _MOVE_TEXT_WRAPPER_PATTERN + r"$", re.DOTALL)
_MOVE_TEXT_WRAPPER_FIND_RE = re.compile(_MOVE_TEXT_WRAPPER_PATTERN, re.DOTALL)
_MOVE_TEXT_AXIS_T_RE = re.compile(
    r"\\t\(\s*([-+]?\d+(?:\.\d+)?)\s*,\s*([-+]?\d+(?:\.\d+)?)\s*(?:,\s*([-+]?\d+(?:\.\d+)?)\s*)?,\s*\\(fsp|fscy)([-+]?\d+(?:\.\d+)?)\s*\)"
)


def _last_axis_tag_val(init_val, trans_str, tag_name):
    """Return the final scalar value on one spacer side after all `\\t(...)` transitions."""
    last_v = float(init_val)
    short_tag = tag_name.lstrip("\\")
    for m in _MOVE_TEXT_AXIS_T_RE.finditer(trans_str or ""):
        if m.group(4) == short_tag:
            last_v = float(m.group(5))
    return last_v


def _parse_move_text_wrapper(raw_text):
    """Detect and decompose a single canonical Move by Return spacer wrapper.

    Returns:
        dict | None: Extracted spacer offsets, transition streams, final signed
        2x offsets (`end_off_x`, `end_off_y`), inner tags, body payload, and
        `is_shape` flag, or None if `raw_text` is not a single wrapper.
    """
    if not raw_text or not isinstance(raw_text, str):
        return None
    m = _MOVE_TEXT_WRAPPER_FULL_RE.match(raw_text.strip())
    if not m:
        return None
    y1 = float(m.group("y1"))
    tp = m.group("tp") or ""
    x1 = float(m.group("x1"))
    tpx = m.group("tpx") or ""
    inner = m.group("inner") or ""
    body = m.group("body") or ""
    x2 = float(m.group("x2"))
    tnx = m.group("tnx") or ""
    y2 = float(m.group("y2"))
    tn = m.group("tn") or ""

    end_x1 = _last_axis_tag_val(x1, tpx, "\\fsp")
    end_x2 = _last_axis_tag_val(x2, tnx, "\\fsp")
    end_y1 = _last_axis_tag_val(y1, tp, "\\fscy")
    end_y2 = _last_axis_tag_val(y2, tn, "\\fscy")

    return {
        "y1": y1,
        "tp": tp,
        "x1": x1,
        "tpx": tpx,
        "inner": inner,
        "body": body,
        "x2": x2,
        "tnx": tnx,
        "y2": y2,
        "tn": tn,
        "end_off_x": end_x1 - end_x2,
        "end_off_y": end_y1 - end_y2,
        "is_shape": bool(re.search(r"\\p[1-9]\b", inner)),
    }


def _extract_axis_timeline(init_pos_val, trans_pos_str, init_neg_val, trans_neg_str, tag_name):
    """Reconstruct chronological signed 2x segments `(st, et, acc, signed_v)` from a wrapper axis."""
    short_tag = tag_name.lstrip("\\")
    events = []
    for side, trans_str in ((1.0, trans_pos_str), (-1.0, trans_neg_str)):
        for idx, m in enumerate(_MOVE_TEXT_AXIS_T_RE.finditer(trans_str or "")):
            if m.group(4) != short_tag:
                continue
            st = float(m.group(1))
            et = float(m.group(2))
            acc = float(m.group(3)) if m.group(3) is not None else 1.0
            val = float(m.group(5))
            events.append((st, et, acc, side * val, val, idx))

    if not events:
        return []

    events.sort(key=lambda item: (item[0], item[1], item[5]))
    # Collapse synthetic zero-crossing split pairs back into clean target segments:
    # if a transition ends at 0.00 and the next starts at the same timestamp on the opposite side,
    # keep the combined target preserving start/end/accel.
    segs = []
    i = 0
    while i < len(events):
        st, et, acc, signed_v, raw_v, _ = events[i]
        if raw_v == 0.0 and i + 1 < len(events):
            nst, net, nacc, nsigned_v, nraw_v, _ = events[i + 1]
            if abs(nst - et) <= 0.02 and nraw_v > 0.0:
                segs.append((st, net, acc, nsigned_v))
                i += 2
                continue
        segs.append((st, et, acc, signed_v))
        i += 1
    return segs


def _split_inner_static_and_t(inner_str):
    """Split a Move by Return inner tag block into `(static_tags_str, t_blocks_str)`."""
    if not inner_str:
        return "", ""
    static_parts = []
    t_parts = []
    i = 0
    n = len(inner_str)
    while i < n:
        if inner_str.startswith("\\t(", i):
            start = i
            depth = 0
            j = i + 2
            while j < n:
                ch = inner_str[j]
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        j += 1
                        break
                j += 1
            t_parts.append(inner_str[start:j])
            i = j
        else:
            static_parts.append(inner_str[i])
            i += 1
    return "".join(static_parts), "".join(t_parts)


def _format_move_text_wrapper(w):
    """Serialize a parsed/merged Move by Return wrapper dict back into its canonical 5-block ASS string."""
    mov_v1 = f"{{\\r\\fscy{w['y1']:.2f}{w['tp']}\\p1}}m 0 0 m 0 100 {{\\p0}}\\N"
    mov_h1 = f"{{\\p0\\r\\alpha&HFF&\\fsp{w['x1']:.2f}{w['tpx']}}}."
    text_block = f"{{{w['inner']}}}{w['body']}"
    mov_h2 = f"{{\\p0\\r\\alpha&HFF&\\fsp{w['x2']:.2f}{w['tnx']}}}."
    mov_v2 = f"\\N{{\\r\\fscy{w['y2']:.2f}{w['tn']}\\p1}}m 0 0 m 0 100 {{\\p0}}"
    return f"{mov_v1}{mov_h1}{text_block}{mov_h2}{mov_v2}"


def _prepare_chained_axis_segs(segs_2, new_start_off, prev_end_off):
    """Insert a non-zero (1 ms) handoff segment when a chained node starts at a different offset.

    Avoids zero-duration `\\t(t, t, ...)` transitions that can be ignored or cause
    rendering artifacts in libass/VSFilter, and trims the start of the first segment
    when needed so the handoff and first transition do not overlap.
    """
    if not segs_2:
        return []
    out = list(segs_2)
    if abs(new_start_off - prev_end_off) > 1e-5:
        first_st, first_et, first_acc, first_val = out[0]
        handoff_st = float(first_st)
        handoff_et = handoff_st + 1.0
        if float(first_et) - handoff_st > 1.0:
            out[0] = (handoff_et, float(first_et), first_acc, first_val)
        else:
            handoff_st = handoff_st - 1.0
            handoff_et = float(first_st)
        out.insert(0, (handoff_st, handoff_et, 1.0, float(new_start_off)))
    return out


def _merge_two_move_text_wrappers(w1, w2):
    """Merge two canonical Move by Return wrappers into a single outer pivot structure.

    Preserves `w1` initial offsets, resolves zero-crossing transitions from
    `w1`'s final position into `w2`'s timeline, merges static inner tags, and
    appends `w2`'s extra `\\t(...)` blocks without duplicating the text body.
    """
    from domain.string_evaluator import merge_override_tags

    w2_init_x = w2["x1"] - w2["x2"]
    w2_init_y = w2["y1"] - w2["y2"]
    w2_segs_x = _extract_axis_timeline(w2["x1"], w2["tpx"], w2["x2"], w2["tnx"], "\\fsp")
    w2_segs_y = _extract_axis_timeline(w2["y1"], w2["tp"], w2["y2"], w2["tn"], "\\fscy")

    chained_x = _prepare_chained_axis_segs(w2_segs_x, w2_init_x, w1["end_off_x"])
    chained_y = _prepare_chained_axis_segs(w2_segs_y, w2_init_y, w1["end_off_y"])

    add_px, add_nx = _split_axis_transitions(chained_x, w1["end_off_x"], "\\fsp")
    add_p, add_n = _split_axis_transitions(chained_y, w1["end_off_y"], "\\fscy")

    all_tpx = w1["tpx"] + "".join(add_px)
    all_tnx = w1["tnx"] + "".join(add_nx)
    all_tp = w1["tp"] + "".join(add_p)
    all_tn = w1["tn"] + "".join(add_n)

    s1, t1 = _split_inner_static_and_t(w1["inner"])
    s2, t2 = _split_inner_static_and_t(w2["inner"])
    merged_static = merge_override_tags(f"{{{s1}}}", f"{{{s2}}}").strip()
    if merged_static.startswith("{") and merged_static.endswith("}"):
        merged_static = merged_static[1:-1]
    if not merged_static.startswith("\\r"):
        merged_static = "\\r" + merged_static

    body = w1["body"] if w1["body"] else w2["body"]
    is_shape = bool(w1["is_shape"] or w2["is_shape"])

    end_x1 = _last_axis_tag_val(w1["x1"], all_tpx, "\\fsp")
    end_x2 = _last_axis_tag_val(w1["x2"], all_tnx, "\\fsp")
    end_y1 = _last_axis_tag_val(w1["y1"], all_tp, "\\fscy")
    end_y2 = _last_axis_tag_val(w1["y2"], all_tn, "\\fscy")

    return {
        "y1": w1["y1"],
        "tp": all_tp,
        "x1": w1["x1"],
        "tpx": all_tpx,
        "inner": f"{merged_static}{t1}{t2}",
        "body": body,
        "x2": w1["x2"],
        "tnx": all_tnx,
        "y2": w1["y2"],
        "tn": all_tn,
        "end_off_x": end_x1 - end_x2,
        "end_off_y": end_y1 - end_y2,
        "is_shape": is_shape,
    }


def merge_move_text_wrappers(raw_text, context=None):
    """Collapse contiguous Move by Return wrapper sequences into a single outer pivot wrapper.

    Safely handles outputs combined via `Basics/Concatenate`, `Basics/Dynamic Format`,
    `System/Script Code`, or nested `Move by Return` calls. Wrappers separated by non-whitespace
    content (such as `Basics/Builder` `{\\r}` barriers) are intentionally kept separate.
    """
    if not raw_text or not isinstance(raw_text, str):
        return raw_text
    if raw_text.count("m 0 0 m 0 100") <= 2:
        return raw_text

    matches = list(_MOVE_TEXT_WRAPPER_FIND_RE.finditer(raw_text))
    if len(matches) < 2:
        return raw_text

    out_chunks = []
    cursor = 0
    i = 0
    merged_any = False
    last_is_shape = False

    while i < len(matches):
        m_start = matches[i]
        out_chunks.append(raw_text[cursor:m_start.start()])
        acc = _parse_move_text_wrapper(m_start.group(0))
        j = i + 1
        while j < len(matches):
            gap = raw_text[matches[j - 1].end():matches[j].start()]
            # Only merge directly adjacent wrappers (optional whitespace gap only).
            if gap.strip() != "":
                break
            nxt = _parse_move_text_wrapper(matches[j].group(0))
            if acc is not None and nxt is not None:
                acc = _merge_two_move_text_wrappers(acc, nxt)
                merged_any = True
            j += 1
        if acc is not None:
            out_chunks.append(_format_move_text_wrapper(acc))
            last_is_shape = bool(acc["is_shape"])
        else:
            out_chunks.append(raw_text[m_start.start():matches[j - 1].end()])
        cursor = matches[j - 1].end()
        i = j

    out_chunks.append(raw_text[cursor:])
    if merged_any and isinstance(context, dict):
        context["_move_text_wrapped"] = True
        context["_move_text_is_shape"] = last_is_shape
    return "".join(out_chunks)


def _build_spacer_text(start_x, start_y, segs_x, segs_y, eval_lead, pure_body, is_shape, context, extra_trans=None, prev_wrap=None):
    """Wrap payload in bilateral `\\fsp` and `\\fscy` inline displacement spacers.

    When `prev_wrap` is supplied (chained Move by Return nodes), the single outer
    pivot/spacer structure and initial offsets are preserved, zero-crossing
    transitions are computed from `prev_wrap`'s final position, and new
    `\\t(...)` transitions are appended directly into the existing blocks.
    """
    from domain.string_evaluator import merge_override_tags

    off_x = 2.0 * float(start_x)
    off_y = 2.0 * float(start_y)
    segs_x_2 = [(st, et, acc, 2.0 * float(px)) for (st, et, acc, px) in segs_x]
    segs_y_2 = [(st, et, acc, 2.0 * float(py)) for (st, et, acc, py) in segs_y]

    extra_t_chunks = []
    if extra_trans:
        for st_f, et_f, acc_f, tag_body in extra_trans:
            if not tag_body:
                continue
            acc_val = float(acc_f) if acc_f and float(acc_f) > 0 else 1.0
            acc_str = f"{acc_val:.2f}," if abs(acc_val - 1.0) > 0.05 else ""
            extra_t_chunks.append(f"\\t({float(st_f):.2f},{float(et_f):.2f},{acc_str}{tag_body})")
    extra_t_str = "".join(extra_t_chunks)

    if prev_wrap is not None:
        chained_x = _prepare_chained_axis_segs(segs_x_2, off_x, prev_wrap["end_off_x"])
        chained_y = _prepare_chained_axis_segs(segs_y_2, off_y, prev_wrap["end_off_y"])
        transfo_px, transfo_nx = _split_axis_transitions(chained_x, prev_wrap["end_off_x"], "\\fsp")
        transfo_p, transfo_n = _split_axis_transitions(chained_y, prev_wrap["end_off_y"], "\\fscy")

        merged_w = {
            "y1": prev_wrap["y1"],
            "tp": prev_wrap["tp"] + "".join(transfo_p),
            "x1": prev_wrap["x1"],
            "tpx": prev_wrap["tpx"] + "".join(transfo_px),
            "inner": f"{prev_wrap['inner']}{extra_t_str}",
            "body": prev_wrap["body"],
            "x2": prev_wrap["x2"],
            "tnx": prev_wrap["tnx"] + "".join(transfo_nx),
            "y2": prev_wrap["y2"],
            "tn": prev_wrap["tn"] + "".join(transfo_n),
            "is_shape": bool(prev_wrap["is_shape"]),
        }
        if isinstance(context, dict):
            context["_move_text_wrapped"] = True
            context["_move_text_is_shape"] = bool(prev_wrap["is_shape"])
        return _format_move_text_wrapper(merged_w)

    transfo_px, transfo_nx = _split_axis_transitions(segs_x_2, off_x, "\\fsp")
    transfo_p, transfo_n = _split_axis_transitions(segs_y_2, off_y, "\\fscy")

    mov_x1_val = off_x if off_x >= 0.0 else 0.0
    mov_x2_val = -off_x if off_x < 0.0 else 0.0
    mov_y1_val = off_y if off_y >= 0.0 else 0.0
    mov_y2_val = -off_y if off_y < 0.0 else 0.0

    mov_v1 = f"{{\\r\\fscy{mov_y1_val:.2f}{''.join(transfo_p)}\\p1}}m 0 0 m 0 100 {{\\p0}}\\N"
    mov_h1 = f"{{\\p0\\r\\alpha&HFF&\\fsp{mov_x1_val:.2f}{''.join(transfo_px)}}}."
    mov_h2 = f"{{\\p0\\r\\alpha&HFF&\\fsp{mov_x2_val:.2f}{''.join(transfo_nx)}}}."
    mov_v2 = f"\\N{{\\r\\fscy{mov_y2_val:.2f}{''.join(transfo_n)}\\p1}}m 0 0 m 0 100 {{\\p0}}"

    base_reset = "\\r"
    tail_tag = "\\p1" if is_shape else "\\q2"
    if eval_lead:
        merged_block = merge_override_tags(f"{{{eval_lead}}}", f"{{{tail_tag}}}").strip()
        merged_inner = merged_block[1:-1] if (merged_block.startswith("{") and merged_block.endswith("}")) else merged_block
        if not merged_inner.startswith("\\r"):
            merged_inner = f"{base_reset}{merged_inner}"
        text_block = f"{{{merged_inner}{extra_t_str}}}{pure_body}"
    else:
        text_block = f"{{{base_reset}{tail_tag}{extra_t_str}}}{pure_body}"

    if isinstance(context, dict):
        context["_move_text_wrapped"] = True
        context["_move_text_is_shape"] = bool(is_shape)

    return f"{mov_v1}{mov_h1}{text_block}{mov_h2}{mov_v2}"


def move_text_node(
    context=None,
    mode="advanced",
    input_interpret="trajectory",
    path_sample_mode="step",
    order="normal",
    text=None,
    path_data="",
    sample_value="0",
    start_time="0",
    t1_list=None,
    t2_list=None,
    accel_list=None,
    extra_tags_list=None,
    tags_in=None,
    dx=10.0,
    dy=10.0,
    dur=50.0,
    seed=0,
    t1=0.0,
    t2=None,
    accel=1.0,
    extra_tags="",
    close_path=False,
    **kwargs
):
    """
    Translate text or vector shape payloads using bilateral inline spacing spacers.

    Supports three canonical operating modes (without `anchor` or `shadtrick`):
        - `advanced`: Unified path/coordinate trajectory with `input_interpret`
          (`"trajectory"` flattens Bezier curves to P1->P4; `"path"` resamples
          along real arc length by `"step"` px or hardcoded `"points"` count),
          1D traversal `order` (plus `"pingpong"`), expandable `\\t` rows with
          per-row `extra_tags` / wired `tags_in`, and `mt_i` / `mt_n` iterators.
        - `trajectory`: Continuous resampling using shared `path_data` and
          `path_sample_mode` (`"step"` / `"points"`), global `t1`/`t2`/`accel`
          interpolated by cumulative distance, and `mt_i` / `mt_n` iterators.
        - `jitter`: Deterministic stochastic oscillation within `[-dx, dx]` and
          `[-dy, dy]` with per-step `dur` and `accel` evaluated inside the loop,
          optional `extra_tags` / wired `tags_in`, and `mt_i` / `mt_n` iterators.
    """
    import random
    from domain.nodes.tag_nodes import _get_default_dur

    mode_str = str(mode or "advanced").strip().lower()
    raw_text = _get_text(context, text)
    if isinstance(raw_text, str) and raw_text.count("m 0 0 m 0 100") > 2:
        raw_text = merge_move_text_wrappers(raw_text, context=context)
    prev_wrap = _parse_move_text_wrapper(raw_text)
    if prev_wrap is not None:
        eval_lead, pure_body, is_shape = "", prev_wrap["body"], prev_wrap["is_shape"]
    else:
        eval_lead, pure_body, is_shape = _prepare_move_text_payload(raw_text, context)
    def_dur = _get_default_dur(context)
    wired_tags_map = tags_in if isinstance(tags_in, dict) else {}

    if mode_str == "advanced":
        base_t = _eval_movetext_num(start_time, 0.0, "movetext:start_time", context)
        pts = _resolve_movetext_path_data(path_data, input_interpret, path_sample_mode, sample_value, context, close_path=close_path)
        pts = _apply_traversal_order(pts, order, context)
        if len(pts) < 2:
            if eval_lead:
                return f"{{{eval_lead}}}{pure_body}"
            return raw_text

        t1_rows = list(t1_list) if isinstance(t1_list, (list, tuple)) and len(t1_list) > 0 else ["0"]
        t2_rows = list(t2_list) if isinstance(t2_list, (list, tuple)) and len(t2_list) > 0 else ["fx.dur"]
        acc_rows = list(accel_list) if isinstance(accel_list, (list, tuple)) and len(accel_list) > 0 else ["1.0"]
        ext_rows = list(extra_tags_list) if isinstance(extra_tags_list, (list, tuple)) and len(extra_tags_list) > 0 else [""]
        num_rows = max(len(t1_rows), len(t2_rows), len(acc_rows), len(ext_rows), 1)

        if (
            str(input_interpret or "trajectory").strip().lower() == "path"
            and str(path_sample_mode or "step").strip().lower() == "step"
            and num_rows == 1
            and len(pts) > 2
        ):
            t1_tpl = str(t1_rows[0] if len(t1_rows) > 0 else "").strip()
            t2_tpl = str(t2_rows[0] if len(t2_rows) > 0 else "").strip()
            uses_mt_tpl = bool(re.search(r"\bmt_[in]\b", t1_tpl) or re.search(r"\bmt_[in]\b", t2_tpl))
            if not uses_mt_tpl:
                win_s = base_t + (_eval_movetext_num(t1_tpl, 0.0, "movetext:step_win:t1", context) if t1_tpl else 0.0)
                win_e = base_t + (_eval_movetext_num(t2_tpl, def_dur, "movetext:step_win:t2", context) if t2_tpl else def_dur)
                pts = _thin_step_points_to_frame_dur(pts, abs(win_e - win_s), _get_video_frame_dur_ms(context))

        num_segs = len(pts) - 1
        total_dist = max(1e-6, pts[-1][2])
        start_x, start_y = pts[0][0], pts[0][1]
        prev_x, prev_y = start_x, start_y
        segs_x = []
        segs_y = []
        extra_trans = []

        for idx in range(num_segs):
            row_ctx = context.copy() if isinstance(context, dict) else {}
            row_ctx["mt_i"] = idx + 1
            row_ctx["mt_n"] = num_segs

            r = min(idx, num_rows - 1)
            t1_raw = str(t1_rows[r] if r < len(t1_rows) else "").strip()
            t2_raw = str(t2_rows[r] if r < len(t2_rows) else "").strip()
            acc_raw = str(acc_rows[r] if r < len(acc_rows) else "1.0").strip()
            ext_raw = ext_rows[r] if r < len(ext_rows) else ""
            wired_ext = wired_tags_map.get(r, "")

            # Detect whether this template row is static (shared across multiple segments)
            # and therefore defines a total window to split proportionally by arc length.
            is_shared_row = (num_segs > 1 and (num_rows == 1 or idx >= num_rows))
            uses_mt_var = bool(re.search(r"\bmt_[in]\b", t1_raw) or re.search(r"\bmt_[in]\b", t2_raw))

            if t1_raw == "" or t2_raw == "":
                d1 = pts[idx][2] / total_dist
                d2 = pts[idx + 1][2] / total_dist
                st_f = base_t + def_dur * d1
                et_f = base_t + def_dur * d2
            elif is_shared_row and not uses_mt_var:
                win_start = base_t + _eval_movetext_num(t1_raw, 0.0, f"movetext:r{idx}:t1", row_ctx)
                win_end = base_t + _eval_movetext_num(t2_raw, def_dur, f"movetext:r{idx}:t2", row_ctx)
                win_span = win_end - win_start
                st_f = win_start + win_span * (pts[idx][2] / total_dist)
                et_f = win_start + win_span * (pts[idx + 1][2] / total_dist)
            else:
                st_f = base_t + _eval_movetext_num(t1_raw, 0.0, f"movetext:r{idx}:t1", row_ctx)
                et_f = base_t + _eval_movetext_num(t2_raw, def_dur, f"movetext:r{idx}:t2", row_ctx)

            acc_f = max(0.01, _eval_movetext_num(acc_raw or "1.0", 1.0, f"movetext:r{idx}:acc", row_ctx))
            px, py = pts[idx + 1][0], pts[idx + 1][1]

            if abs(px - prev_x) > 1e-5:
                segs_x.append((st_f, et_f, acc_f, px))
            if abs(py - prev_y) > 1e-5:
                segs_y.append((st_f, et_f, acc_f, py))
            prev_x, prev_y = px, py

            merged_extra = _eval_movetext_extra_tags(ext_raw, wired_ext, row_ctx, f"movetext:r{idx}:extra")
            if merged_extra:
                extra_trans.append((st_f, et_f, acc_f, merged_extra))

        return _build_spacer_text(
            start_x, start_y, segs_x, segs_y, eval_lead, pure_body, is_shape, context, extra_trans=extra_trans, prev_wrap=prev_wrap
        )

    if mode_str == "trajectory":
        t1_f = _eval_movetext_num(t1, 0.0, "movetext:t1", context)
        t2_f = _eval_movetext_num(t2, def_dur, "movetext:t2", context) if t2 is not None else float(def_dur)
        acc_f = _eval_movetext_num(accel, 1.0, "movetext:accel", context)
        if acc_f <= 0.0:
            acc_f = 1.0

        traj_source = path_data
        if not traj_source or (isinstance(traj_source, str) and not traj_source.strip()):
            try:
                from infrastructure.font_vector_engine import FontVectorEngine
                traj_source = FontVectorEngine.from_context(context=context) or ""
            except Exception:
                traj_source = ""
            if not traj_source:
                traj_source = "m 0 0 l 100 0"

        pts = _resolve_movetext_path_data(traj_source, "path", path_sample_mode, sample_value, context, close_path=close_path)
        if not pts:
            pts = _resolve_movetext_path_data("m 0 0 l 100 0", "path", "step", "7.5", context)
        if str(path_sample_mode or "step").strip().lower() == "step" and len(pts) > 2:
            pts = _thin_step_points_to_frame_dur(
                pts,
                max(1.0, abs(t2_f - t1_f)),
                _get_video_frame_dur_ms(context),
                accel=acc_f,
            )

        start_x = pts[0][0] if pts else 0.0
        start_y = pts[0][1] if pts else 0.0
        segs_x = []
        segs_y = []
        if len(pts) > 1:
            num_segs = len(pts) - 1
            tot_time = max(1.0, t2_f - t1_f)
            total_dist = max(1e-6, pts[-1][2])
            for i in range(1, len(pts)):
                row_ctx = context.copy() if isinstance(context, dict) else {}
                row_ctx["mt_i"] = i
                row_ctx["mt_n"] = num_segs
                norm_d1 = (pts[i - 1][2] / total_dist) ** acc_f
                norm_d2 = (pts[i][2] / total_dist) ** acc_f
                st = float(int(round(t1_f + tot_time * norm_d1)))
                et = float(int(round(t1_f + tot_time * norm_d2)))
                segs_x.append((st, et, 1.0, pts[i][0]))
                segs_y.append((st, et, 1.0, pts[i][1]))

        return _build_spacer_text(start_x, start_y, segs_x, segs_y, eval_lead, pure_body, is_shape, context, prev_wrap=prev_wrap)

    if mode_str == "jitter":
        t1_f = _eval_movetext_num(t1, 0.0, "movetext:t1", context)
        t2_f = _eval_movetext_num(t2, def_dur, "movetext:t2", context) if t2 is not None else float(def_dur)
        dx_f = _eval_movetext_num(dx, 10.0, "movetext:dx", context)
        dy_f = _eval_movetext_num(dy, 10.0, "movetext:dy", context)
        seed_i = int(round(_eval_movetext_num(seed, 0, "movetext:seed", context)))

        if seed_i != 0:
            rng = random.Random(seed_i)
        else:
            from domain.nodes.math_nodes import _get_callsite_id
            rng = random.Random(str(_get_callsite_id({}, context)))

        # Generate per-step durations dynamically inside the loop until reaching t2.
        steps_meta = []
        cur_t = t1_f
        end_t = max(t1_f + 1.0, t2_f)
        safety_max = 500
        idx = 0
        while cur_t < end_t - 1e-6 and idx < safety_max:
            step_ctx = context.copy() if isinstance(context, dict) else {}
            step_ctx["mt_i"] = idx + 1
            step_ctx["mt_n"] = idx + 1
            step_dur = max(10.0, _eval_movetext_num(dur, 50.0, f"movetext:jitter:dur:{idx}", step_ctx))
            next_t = min(end_t, cur_t + step_dur)
            is_last = next_t >= end_t - 1e-6
            tx = 0.0 if is_last else rng.uniform(-dx_f, dx_f)
            ty = 0.0 if is_last else rng.uniform(-dy_f, dy_f)
            steps_meta.append((cur_t, next_t, tx, ty))
            cur_t = next_t
            idx += 1

        if not steps_meta:
            steps_meta.append((t1_f, end_t, 0.0, 0.0))

        num_segs = len(steps_meta)
        segs_x = []
        segs_y = []
        extra_trans = []
        wired_ext = wired_tags_map.get(0, "")
        for s_idx, (st_f, et_f, tx, ty) in enumerate(steps_meta):
            row_ctx = context.copy() if isinstance(context, dict) else {}
            row_ctx["mt_i"] = s_idx + 1
            row_ctx["mt_n"] = num_segs
            step_acc = max(0.01, _eval_movetext_num(accel, 1.0, f"movetext:jitter:acc:{s_idx}", row_ctx))
            segs_x.append((st_f, et_f, step_acc, tx))
            segs_y.append((st_f, et_f, step_acc, ty))
            merged_extra = _eval_movetext_extra_tags(extra_tags, wired_ext, row_ctx, f"movetext:jitter:extra:{s_idx}")
            if merged_extra:
                extra_trans.append((st_f, et_f, step_acc, merged_extra))

        return _build_spacer_text(
            0.0, 0.0, segs_x, segs_y, eval_lead, pure_body, is_shape, context, extra_trans=extra_trans, prev_wrap=prev_wrap
        )

    return raw_text


@pyxis_node("Functions", "Move by Return", [])
def MoveTextNode(context=None, *args, **kwargs):
    """
    Pyxis node entrypoint for Functions/Move by Return.

    Displaces text or vector shapes across advanced path/coordinate keyframes,
    continuous trajectories, or stochastic jitter intervals while ingesting ASS
    override tags directly from `text`.

    Args:
        context (dict | None): Active execution context.
        *args: Variable positional arguments forwarded to `move_text_node`.
        **kwargs: Variable keyword arguments forwarded to `move_text_node`.

    Returns:
        str: Layout-shifted ASS composite string.
    """
    return move_text_node(context=context, *args, **kwargs)

NODE_REGISTRY["Functions/Move by Return"] = MoveTextNode


def builder_extract_items(
    context=None,
    items_in=None,
    mode="text",
    sub_mode="splitter",
    split_by="syl",
    source="active_unit",
    repeat="2",
    custom_text="",
    delim=",",
    shape_layout="auto",
    shape_split_mode="subpaths",
):
    """
    Extract and prepare the list of items (text segments or vector shape pieces)
    for the Basics/Builder monoline stream assembler.

    Args:
        context (dict | None): Active execution context.
        items_in (Any): Optional wired input from Port 0 (Items).
        mode (str): Primary operating mode ('text' or 'shape').
        sub_mode (str): Secondary operating mode ('splitter', 'multi', 'custom').
        split_by (str): Partition granularity in text splitter mode ('syl', 'char', 'word').
        source (str): Text source when unwired ('active_unit', 'line', 'text_field').
        repeat (str | int): Repetition count expression for multi mode (Tipo A).
        custom_text (str): Template or raw list string for custom mode (Tipo B).
        delim (str): Token separator string for custom mode (Tipo C).
        shape_layout (str): Spatial compensation mode for shapes ('auto', 'embedded_pos', 'advance', 'stack').
        shape_split_mode (str): Topological decomposition mode ('subpaths', 'islands', 'raw_subpaths').

    Returns:
        tuple[list[str], list[dict], str]:
            - List of processed item strings.
            - List of manifest metadata dictionaries per piece.
            - Extracted leading prefix tags from the first shape item (if any).
    """
    ctx = context if isinstance(context, dict) else {}
    from domain.string_evaluator import eval_string_template
    from domain.node_engine import _eval_num_expr
    mode_clean = str(mode or "text").strip().lower()
    sub_mode_clean = str(sub_mode or "splitter").strip().lower()
    split_by_clean = str(split_by or "syl").strip().lower()
    source_clean = str(source or "active_unit").strip().lower()
    layout_clean = str(shape_layout or "auto").strip().lower()
    split_mode_clean = str(shape_split_mode or "subpaths").strip().lower()

    try:
        rep_val = int(round(float(_eval_num_expr(repeat, ctx, 2))))
    except Exception:
        rep_val = 2
    rep_val = max(1, min(rep_val, 2000))

    def _resolve_delim(d_raw):
        d_s = str(d_raw if d_raw is not None else ",")
        if d_s in ("\\n", "newline", "\n"):
            return "\n"
        if d_s == "space":
            return " "
        if d_s in ("", "nil"):
            return ","
        return d_s

    def _split_text_by_granularity(txt_val, gran):
        s_val = str(txt_val or "")
        if not s_val:
            return []
        if gran == "char":
            return [ch for ch in s_val]
        if gran == "word":
            return [w for w in s_val.split(" ") if w != ""]
        # 'syl' fallback on plain string
        if r"\k" in s_val.lower():
            parts = re.split(r"\{[^}]*\\k[fo]?\d+[^}]*\}", s_val, flags=re.IGNORECASE)
            return [p for p in parts if p != ""]
        return [w for w in s_val.split(" ") if w != ""] if " " in s_val else [s_val]

    def _apply_inline_tag_block(active_tags, raw_block):
        """Accumulate an inline ASS override block into active_tags, resetting on \\r."""
        inner = str(raw_block or "")
        if inner.startswith("{") and inner.endswith("}"):
            inner = inner[1:-1]
        inner = inner.strip()
        if not inner:
            return active_tags
        # If an explicit \r reset appears inside the block, discard inherited tags before it
        if re.search(r"\\r(?![a-zA-Z])", inner):
            parts_r = re.split(r"\\r(?![a-zA-Z])", inner)
            active_tags = ""
            inner = parts_r[-1].strip()
            if not inner:
                return ""
        return f"{active_tags}{inner}" if active_tags else inner

    def _extract_leading_tags_single(s_val):
        """Extract contiguous leading {...} ASS override blocks from a single string."""
        s = str(s_val or "")
        active_tags = ""
        while s.startswith("{"):
            end_idx = s.find("}")
            if end_idx == -1:
                break
            active_tags = _apply_inline_tag_block(active_tags, s[: end_idx + 1])
            s = s[end_idx + 1 :]
        return active_tags, s

    def _split_outside_braces(s_val, sep_str):
        """Split a string by sep_str only outside {...} ASS override blocks."""
        s = str(s_val or "")
        if not sep_str:
            return [s]
        out = []
        buf = []
        in_brace = False
        i = 0
        sep_len = len(sep_str)
        while i < len(s):
            ch = s[i]
            if ch == "{":
                in_brace = True
                buf.append(ch)
                i += 1
            elif ch == "}":
                in_brace = False
                buf.append(ch)
                i += 1
            elif not in_brace and s.startswith(sep_str, i):
                out.append("".join(buf))
                buf = []
                i += sep_len
            else:
                buf.append(ch)
                i += 1
        out.append("".join(buf))
        return out

    def _extract_text_entries_with_tags(raw_text, sub_m, gran, d_sep):
        """Extract {'text': str, 'tags': str} entries without breaking {...} blocks.

        Inheritance is scoped to the single input string passed here (callers iterate
        per input item so In1 tags never leak into In2, matching shape mode parity).
        """
        s_val = str(raw_text or "")
        if not s_val:
            return []

        if "{" not in s_val:
            if sub_m == "custom":
                return [{"text": tok.strip(), "tags": ""} for tok in s_val.split(d_sep) if tok.strip() != ""]
            if sub_m == "splitter":
                return [{"text": p, "tags": ""} for p in _split_text_by_granularity(s_val, gran)]
            return [{"text": s_val, "tags": ""}]

        if sub_m == "custom":
            raw_tokens = _split_outside_braces(s_val, d_sep)
            entries = []
            for tok in raw_tokens:
                tok_s = tok.strip()
                if not tok_s:
                    continue
                t_pfx, t_body = _extract_leading_tags_single(tok_s)
                if t_body.strip() != "":
                    entries.append({"text": t_body.strip(), "tags": t_pfx})
            return entries

        if sub_m == "splitter":
            segments = re.split(r"(\{[^}]*\})", s_val)
            active_tags = ""
            entries = []

            if gran == "char":
                for seg in segments:
                    if not seg:
                        continue
                    if seg.startswith("{") and seg.endswith("}"):
                        active_tags = _apply_inline_tag_block(active_tags, seg)
                    else:
                        for ch in seg:
                            entries.append({"text": ch, "tags": active_tags})
                return entries

            if gran == "word":
                cur_word = []
                cur_tags = ""
                has_cur_tags = False
                for seg in segments:
                    if not seg:
                        continue
                    if seg.startswith("{") and seg.endswith("}"):
                        active_tags = _apply_inline_tag_block(active_tags, seg)
                        if not cur_word:
                            cur_tags = active_tags
                            has_cur_tags = True
                    else:
                        parts = seg.split(" ")
                        for p_idx, part in enumerate(parts):
                            if part != "":
                                if not cur_word and not has_cur_tags:
                                    cur_tags = active_tags
                                cur_word.append(part)
                            if p_idx < len(parts) - 1:
                                if cur_word:
                                    entries.append({"text": "".join(cur_word), "tags": cur_tags})
                                    cur_word = []
                                cur_tags = active_tags
                                has_cur_tags = False
                if cur_word:
                    entries.append({"text": "".join(cur_word), "tags": cur_tags})
                return entries

            # 'syl': split on \k/\kf/\ko blocks while preserving non-k tags in the same block
            cur_syl = []
            cur_tags = ""
            has_cur_tags = False
            has_k = bool(re.search(r"\\k[fo]?\d+", s_val, flags=re.IGNORECASE))
            if not has_k:
                t_pfx, t_body = _extract_leading_tags_single(s_val)
                return [{"text": p, "tags": t_pfx} for p in _split_text_by_granularity(t_body, "syl")]

            for seg in segments:
                if not seg:
                    continue
                if seg.startswith("{") and seg.endswith("}"):
                    is_k_blk = bool(re.search(r"\\k[fo]?\d+", seg, flags=re.IGNORECASE))
                    stripped_k = re.sub(r"\\k[fo]?\d+", "", seg, flags=re.IGNORECASE)
                    if is_k_blk and cur_syl:
                        entries.append({"text": "".join(cur_syl), "tags": cur_tags})
                        cur_syl = []
                        has_cur_tags = False
                    active_tags = _apply_inline_tag_block(active_tags, stripped_k)
                    if not cur_syl:
                        cur_tags = active_tags
                        has_cur_tags = True
                else:
                    if not cur_syl and not has_cur_tags:
                        cur_tags = active_tags
                    cur_syl.append(seg)
            if cur_syl:
                entries.append({"text": "".join(cur_syl), "tags": cur_tags})
            return entries

        # 'multi' (single item with optional leading tags; caller repeats it)
        t_pfx, t_body = _extract_leading_tags_single(s_val)
        return [{"text": t_body, "tags": t_pfx}] if t_body != "" else []

    # =========================================================================
    # MODE 1: TEXT
    # =========================================================================
    if mode_clean != "shape":
        text_entries = []
        has_wired = items_in is not None and (
            (isinstance(items_in, (list, tuple)) and len(items_in) > 0)
            or (not isinstance(items_in, (list, tuple)) and str(items_in) != "")
        )

        if has_wired:
            if isinstance(items_in, (list, tuple)):
                base_list = [str(x) for x in items_in if x is not None and str(x) != ""]
            elif isinstance(items_in, str) and items_in.strip().startswith("[") and items_in.strip().endswith("]"):
                try:
                    import json
                    parsed = json.loads(items_in)
                    base_list = [str(x) for x in parsed if x is not None and str(x) != ""] if isinstance(parsed, list) else [items_in]
                except Exception:
                    base_list = [items_in]
            else:
                base_list = [str(items_in)]

            sep = _resolve_delim(delim)
            for src_item in base_list:
                # Extract per input item so upstream tags never leak from In1 into In2
                item_entries = _extract_text_entries_with_tags(src_item, sub_mode_clean, split_by_clean, sep)
                if sub_mode_clean == "multi":
                    for entry in item_entries:
                        text_entries.extend([dict(entry) for _ in range(rep_val)])
                else:
                    text_entries.extend(item_entries)
        else:
            unit = ctx.get("active_unit") or ctx.get("syl") or ctx.get("word") or ctx.get("char") or ctx.get("line")
            line_obj = ctx.get("line") or unit
            sep = _resolve_delim(delim)

            if sub_mode_clean == "splitter":
                if source_clean == "line" and line_obj is not None:
                    if split_by_clean == "syl" and hasattr(line_obj, "syls") and line_obj.syls:
                        text_entries = [
                            {"text": str(getattr(s, "text_stripped", getattr(s, "text", ""))), "tags": ""}
                            for s in line_obj.syls
                            if str(getattr(s, "text_stripped", getattr(s, "text", ""))) != ""
                        ]
                    elif split_by_clean == "word" and hasattr(line_obj, "words") and line_obj.words:
                        text_entries = [
                            {"text": str(getattr(w, "text_stripped", getattr(w, "text", ""))), "tags": ""}
                            for w in line_obj.words
                            if str(getattr(w, "text_stripped", getattr(w, "text", ""))) != ""
                        ]
                    elif split_by_clean == "char" and hasattr(line_obj, "chars") and line_obj.chars:
                        text_entries = [
                            {"text": str(getattr(c, "text_stripped", getattr(c, "text", ""))), "tags": ""}
                            for c in line_obj.chars
                            if str(getattr(c, "text_stripped", getattr(c, "text", ""))) != ""
                        ]
                    else:
                        l_txt = str(getattr(line_obj, "text_stripped", getattr(line_obj, "text", "")))
                        text_entries = _extract_text_entries_with_tags(l_txt, "splitter", split_by_clean, sep)
                elif source_clean == "text_field":
                    eval_txt = eval_string_template(str(custom_text or ""), ctx) if custom_text else ""
                    text_entries = _extract_text_entries_with_tags(eval_txt, "splitter", split_by_clean, sep)
                else:
                    # 'active_unit'
                    if unit is not None:
                        if split_by_clean == "char" and hasattr(unit, "chars") and unit.chars:
                            text_entries = [
                                {"text": str(getattr(c, "text_stripped", getattr(c, "text", ""))), "tags": ""}
                                for c in unit.chars
                                if str(getattr(c, "text_stripped", getattr(c, "text", ""))) != ""
                            ]
                        elif split_by_clean == "syl" and hasattr(unit, "syls") and unit.syls:
                            text_entries = [
                                {"text": str(getattr(s, "text_stripped", getattr(s, "text", ""))), "tags": ""}
                                for s in unit.syls
                                if str(getattr(s, "text_stripped", getattr(s, "text", ""))) != ""
                            ]
                        elif split_by_clean == "word" and hasattr(unit, "words") and unit.words:
                            text_entries = [
                                {"text": str(getattr(w, "text_stripped", getattr(w, "text", ""))), "tags": ""}
                                for w in unit.words
                                if str(getattr(w, "text_stripped", getattr(w, "text", ""))) != ""
                            ]
                        else:
                            u_txt = str(getattr(unit, "text_stripped", getattr(unit, "text", unit if isinstance(unit, str) else "")))
                            if split_by_clean == "syl":
                                text_entries = _extract_text_entries_with_tags(u_txt, "multi", split_by_clean, sep) if u_txt != "" else []
                            else:
                                text_entries = _extract_text_entries_with_tags(u_txt, "splitter", split_by_clean, sep)
            elif sub_mode_clean == "multi":
                if custom_text and str(custom_text).strip() != "":
                    base_txt = eval_string_template(str(custom_text), ctx)
                elif unit is not None:
                    base_txt = str(getattr(unit, "text_stripped", getattr(unit, "text", unit if isinstance(unit, str) else "")))
                else:
                    base_txt = ""
                if base_txt != "":
                    base_entries = _extract_text_entries_with_tags(base_txt, "multi", split_by_clean, sep)
                    for entry in base_entries:
                        text_entries.extend([dict(entry) for _ in range(rep_val)])
            else:
                # 'custom'
                eval_txt = eval_string_template(str(custom_text or ""), ctx) if custom_text else ""
                text_entries = _extract_text_entries_with_tags(eval_txt, "custom", split_by_clean, sep)

        raw_items = [entry["text"] for entry in text_entries]
        first_prefix = next((entry["tags"] for entry in text_entries if entry.get("tags")), "")
        manifest = [
            {
                "index": idx + 1,
                "is_hole": False,
                "parent_island": idx + 1,
                "bbox": (0.0, 0.0, 0.0, 0.0),
                "pos": None,
                "tags": entry.get("tags", ""),
            }
            for idx, entry in enumerate(text_entries)
        ]
        return raw_items, manifest, first_prefix

    # =========================================================================
    # MODE 2: SHAPE
    # =========================================================================
    from domain.nodes.shape_nodes import split_shape_and_tags
    from domain.clipper_engine import ClipperEngine

    source_shapes = []
    if items_in is not None and (
        (isinstance(items_in, (list, tuple)) and len(items_in) > 0)
        or (not isinstance(items_in, (list, tuple)) and str(items_in).strip() != "")
    ):
        if isinstance(items_in, (list, tuple)):
            for x in items_in:
                if isinstance(x, (list, tuple)):
                    source_shapes.extend([str(sub).strip() for sub in x if sub and str(sub).strip()])
                elif x and str(x).strip():
                    source_shapes.append(str(x).strip())
        elif isinstance(items_in, str) and items_in.strip().startswith("[") and items_in.strip().endswith("]"):
            try:
                import json
                parsed = json.loads(items_in)
                if isinstance(parsed, list):
                    source_shapes = [str(x).strip() for x in parsed if x and str(x).strip()]
                else:
                    source_shapes = [items_in.strip()]
            except Exception:
                source_shapes = [items_in.strip()]
        else:
            if sub_mode_clean == "custom" and custom_text and str(items_in).strip() == "":
                sep = _resolve_delim(delim)
                source_shapes = [tok.strip() for tok in str(custom_text).split(sep) if tok.strip()]
            else:
                source_shapes = [str(items_in).strip()]
    elif custom_text and str(custom_text).strip():
        eval_custom = eval_string_template(str(custom_text), ctx)
        if sub_mode_clean == "custom":
            sep = _resolve_delim(delim)
            source_shapes = [tok.strip() for tok in eval_custom.split(sep) if tok.strip()]
        else:
            source_shapes = [eval_custom.strip()]

    if not source_shapes:
        return [], [], ""

    first_prefix = ""
    base_pos = None
    decomposed_pieces = []

    merge_manifest = ctx.get("_merge_manifest") if isinstance(ctx.get("_merge_manifest"), list) else None

    for s_idx, raw_item in enumerate(source_shapes):
        raw_segments = [
            seg.strip()
            for seg in re.split(r"(?=(?:\{[^}]*\}\s*)+m\s+-?\d)", str(raw_item or "").strip())
            if seg and seg.strip()
        ]
        if not raw_segments:
            continue

        inherited_pfx = ""
        for seg_str in raw_segments:
            t_pfx, clean_shp = split_shape_and_tags(seg_str)
            clean_shp = str(clean_shp or "").strip()
            if not clean_shp:
                continue
            t_pfx_clean = re.sub(r"[{}]+", "", str(t_pfx or "")).strip()
            if t_pfx_clean:
                inherited_pfx = t_pfx_clean
            else:
                t_pfx_clean = inherited_pfx
            if not first_prefix and t_pfx_clean:
                first_prefix = t_pfx_clean

            cur_pos = None
            m_pos = re.search(r"\\pos\(\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*\)", t_pfx_clean)
            if m_pos:
                cur_pos = (float(m_pos.group(1)), float(m_pos.group(2)))
                if base_pos is None:
                    base_pos = cur_pos

            # Decompose according to shape_split_mode
            if split_mode_clean == "islands":
                sub_list = ClipperEngine.decompose_shape_islands(clean_shp, bbox_mode="marco", order="raw")
            elif split_mode_clean in ("raw_subpaths", "raw", "naive"):
                sub_list = ClipperEngine.decompose_shape_subpaths(clean_shp, bbox_mode="marco", order="raw")
            else:
                # 'subpaths' (balanced mode with hole retention)
                if len(source_shapes) == 1 and len(raw_segments) == 1 and merge_manifest:
                    sub_list = []
                    for m_entry in merge_manifest:
                        sub_list.extend(ClipperEngine.group_subpaths_by_holes(m_entry, bbox_mode="marco", order="raw"))
                else:
                    sub_list = ClipperEngine.group_subpaths_by_holes(clean_shp, bbox_mode="marco", order="raw")

            if not sub_list:
                sub_list = [clean_shp]

            for piece_str in sub_list:
                p_clean = str(piece_str or "").strip()
                if not p_clean:
                    continue
                decomposed_pieces.append({"shape": p_clean, "pos": cur_pos, "tags": t_pfx_clean, "origin_input": s_idx + 1})

    if not decomposed_pieces:
        return [], [], first_prefix

    if sub_mode_clean == "multi" and rep_val > 1:
        multiplied = []
        for entry in decomposed_pieces:
            for _ in range(rep_val):
                multiplied.append({"shape": entry["shape"], "pos": entry["pos"], "tags": entry.get("tags", ""), "origin_input": entry.get("origin_input", 1)})
        decomposed_pieces = multiplied

    # Compute bounding boxes and apply spatial layout before libass cursor compensation
    prepared_shapes = []
    manifest = []
    for idx, entry in enumerate(decomposed_pieces):
        shp = entry["shape"]
        p_pos = entry["pos"]
        p_tags = entry.get("tags", "")

        if layout_clean in ("auto", "embedded_pos") and p_pos is not None and base_pos is not None:
            dx_pos = p_pos[0] - base_pos[0]
            dy_pos = p_pos[1] - base_pos[1]
            if abs(dx_pos) > 1e-4 or abs(dy_pos) > 1e-4:
                shp = ClipperEngine.transform_shape(shp, mode="Offset", offset_x=dx_pos, offset_y=dy_pos)

        cnt = ClipperEngine.parse_assdraw(shp)
        if cnt:
            min_x, min_y, max_x, max_y, cx, cy, w, h = ClipperEngine.get_bbox(cnt)
        else:
            min_x = min_y = max_x = max_y = cx = cy = w = h = 0.0

        if layout_clean == "stack":
            # Centre each piece around (0, 0)
            if abs(cx) > 1e-4 or abs(cy) > 1e-4:
                shp = ClipperEngine.transform_shape(shp, mode="Offset", offset_x=-cx, offset_y=-cy)
                cnt = ClipperEngine.parse_assdraw(shp)
                if cnt:
                    min_x, min_y, max_x, max_y, cx, cy, w, h = ClipperEngine.get_bbox(cnt)
        elif layout_clean == "advance":
            # Align left boundary to 0 so natural libass advance spaces pieces sequentially
            if abs(min_x) > 1e-4:
                shp = ClipperEngine.transform_shape(shp, mode="Offset", offset_x=-min_x, offset_y=0.0)
                cnt = ClipperEngine.parse_assdraw(shp)
                if cnt:
                    min_x, min_y, max_x, max_y, cx, cy, w, h = ClipperEngine.get_bbox(cnt)

        has_holes = len(re.findall(r"(?:^|\s)m\s+-?\d", shp)) > 1
        prepared_shapes.append({"shape": shp, "bbox": (min_x, min_y, max_x, max_y, cx, cy, w, h), "pos": p_pos, "tags": p_tags})
        manifest.append({
            "index": idx + 1,
            "is_hole": False,
            "has_holes": has_holes,
            "parent_island": idx + 1,
            "bbox": (min_x, min_y, max_x, max_y),
            "width": w,
            "height": h,
            "pos": p_pos,
            "tags": p_tags,
        })

    # Apply canonical libass/VSFilter inline cursor neutralization (except in 'advance' mode)
    final_shapes = []
    if layout_clean == "advance":
        final_shapes = [item["shape"] for item in prepared_shapes]
    else:
        max_h = max((item["bbox"][7] for item in prepared_shapes), default=0.0)
        sum_w = 0.0
        for item in prepared_shapes:
            shp = item["shape"]
            w_i = item["bbox"][6]
            h_i = item["bbox"][7]
            dx = -sum_w
            dy = -(max_h - h_i)
            if abs(dx) > 1e-4 or abs(dy) > 1e-4:
                shp = ClipperEngine.transform_shape(shp, mode="Offset", offset_x=dx, offset_y=dy)
            final_shapes.append(shp)
            sum_w += w_i

    return final_shapes, manifest, first_prefix


@pyxis_node("Basics", "Builder", ["Tags", "In1", "In2"])
def BuilderNode(context=None, *args, **kwargs):
    """
    Pyxis node entrypoint for Basics/Builder.

    Evaluates item lists for monoline stream assembly. Full per-block sub-loop tag
    evaluation is orchestrated by `node_engine.py` during DAG traversal.
    """
    items, manifest, _ = builder_extract_items(context=context, **kwargs)
    if isinstance(context, dict):
        context["_builder_manifest"] = {"total_pieces": len(items), "pieces": manifest}
    return items

NODE_REGISTRY["Basics/Builder"] = BuilderNode
NODE_REGISTRY["Builder"] = BuilderNode



