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
    - node_engine.GraphEngine: Dispatches `Basics/Text`, `Functions/Text on Path`, and `Functions/Move Text`.
    - ass_parser.KaraokeProcessor: Consumes sanitised strings and transliterated mora sequences.
"""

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


def _build_spacer_text(start_x, start_y, segs_x, segs_y, eval_lead, pure_body, is_shape, context):
    """Wrap payload in bilateral `\\fsp` and `\\fscy` inline displacement spacers."""
    from domain.string_evaluator import merge_override_tags

    off_x = 2.0 * float(start_x)
    off_y = 2.0 * float(start_y)
    segs_x_2 = [(st, et, acc, 2.0 * float(px)) for (st, et, acc, px) in segs_x]
    segs_y_2 = [(st, et, acc, 2.0 * float(py)) for (st, et, acc, py) in segs_y]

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
        text_block = f"{{{merged_inner}}}{pure_body}"
    else:
        text_block = f"{{{base_reset}{tail_tag}}}{pure_body}"

    if isinstance(context, dict):
        context["_move_text_wrapped"] = True
        context["_move_text_is_shape"] = bool(is_shape)

    return f"{mov_v1}{mov_h1}{text_block}{mov_h2}{mov_v2}"


def move_text_node(
    context=None,
    mode="linear",
    text=None,
    initial_pos="0, 0",
    timings=None,
    xs=None,
    ys=None,
    shape="",
    step_px=7.5,
    anchor="center",
    dx=10.0,
    dy=10.0,
    dur=50.0,
    seed=0,
    t1=0.0,
    t2=None,
    accel=1.0,
    **kwargs
):
    """
    Translate text or vector shape payloads using inline spacing hacks or shadow offsets.

    Supports four canonical operating modes:
        - `linear`: Expandable multi-phase cartesian keyframes (`initial_pos` plus
          row lists `timings`, `xs`, `ys`) using bilateral `\\fsp` spacers (`.`) and
          vertical `\\fscy` spacers (`\\N` + `m 0 0 m 0 100 {\\p0}`) with zero-crossing splits.
        - `shadtrick`: Expandable multi-phase shadow-channel displacement
          (`\\1a&HFF&\\3a&HFF&\\ko0\\xshad...\\yshad...` + `\\t(...)`) without line breaks.
        - `trajectory`: Continuous arc-length resampling along an ASSdraw `shape`
          (resolving `shape.*` presets and discarding trajectory tags) with `anchor` normalisation.
        - `jitter`: Deterministic stochastic oscillation within `[-dx, dx]` and `[-dy, dy]`
          at `dur` ms intervals using `seed` and `anchor` normalisation.

    ASS override tags supplied inside the primary `text` input are extracted, evaluated,
    and merged directly onto the payload block via `merge_override_tags`.

    Args:
        context (dict | None): Active execution context.
        mode (str): Operating mode (`"linear"`, `"shadtrick"`, `"trajectory"`, `"jitter"`).
        text (str | None): Text or ASSdraw payload (optionally prefixed with `{...}` tags).
        initial_pos (str | list | tuple): Initial `"x, y"` offset for `linear`/`shadtrick`.
        timings (list[str] | None): Per-row `"t1, t2, acc"` timing specs for `linear`/`shadtrick`.
        xs (list[str | float] | None): Per-row X target coordinates for `linear`/`shadtrick`.
        ys (list[str | float] | None): Per-row Y target coordinates for `linear`/`shadtrick`.
        shape (str): ASSdraw path or `shape.*` preset for `trajectory` mode.
        step_px (float | str): Arc-length sampling step in pixels for `trajectory`.
        anchor (str): Spatial anchor normalisation (`"center"`, `"origin"`, `"first_point"`).
        dx (float | str): Horizontal jitter amplitude in pixels for `jitter`.
        dy (float | str): Vertical jitter amplitude in pixels for `jitter`.
        dur (float | str): Step duration in milliseconds for `jitter`.
        seed (int | str): PRNG seed for `jitter`.
        t1 (float | str): Start timestamp in milliseconds for `trajectory`/`jitter`.
        t2 (float | str | None): End timestamp in milliseconds for `trajectory`/`jitter`.
        accel (float | str): Acceleration exponent for `trajectory`/`jitter`.
        **kwargs: Additional keyword arguments.

    Returns:
        str: Composite ASS string encoding the displaced payload.
    """
    import math
    import random
    from domain.nodes.tag_nodes import _get_default_dur, _parse_points_input, _resample_shape_arc_length, _fmt_shad_val
    from domain.string_evaluator import merge_override_tags

    mode_str = str(mode or "linear").strip().lower()
    raw_text = _get_text(context, text)
    eval_lead, pure_body, is_shape = _prepare_move_text_payload(raw_text, context)
    def_dur = _get_default_dur(context)

    if mode_str in ("linear", "shadtrick"):
        is_shad = (mode_str == "shadtrick")
        decimals = 3 if is_shad else 2
        def_coord = 0.001 if is_shad else 0.0
        init_raw = initial_pos if (initial_pos is not None and str(initial_pos).strip() != "") else f"{def_coord}, {def_coord}"
        start_x, start_y = _eval_movetext_pair(
            init_raw, def_coord, def_coord, "movetext:init", context, decimals=decimals
        )

        timings_list = list(timings) if isinstance(timings, (list, tuple)) else ([timings] if timings is not None else [f"0, {def_dur}, 1.0"])
        xs_list = list(xs) if isinstance(xs, (list, tuple)) else ([xs] if xs is not None else [str(def_coord)])
        ys_list = list(ys) if isinstance(ys, (list, tuple)) else ([ys] if ys is not None else [str(def_coord)])
        num_rows = max(len(timings_list), len(xs_list), len(ys_list), 1)

        segs_x = []
        segs_y = []
        shad_rows = []
        prev_t2 = 0.0
        prev_x = start_x
        prev_y = start_y

        for i in range(num_rows):
            t_raw = timings_list[i] if i < len(timings_list) else (timings_list[-1] if timings_list else "")
            x_raw = xs_list[i] if i < len(xs_list) else (xs_list[-1] if xs_list else def_coord)
            y_raw = ys_list[i] if i < len(ys_list) else (ys_list[-1] if ys_list else def_coord)

            st_f, et_f, acc_f = _parse_movetext_timing(t_raw, prev_t2, def_dur, i, context)
            px = _eval_movetext_num(x_raw, def_coord, f"movetext:r{i}:x", context, decimals=decimals)
            py = _eval_movetext_num(y_raw, def_coord, f"movetext:r{i}:y", context, decimals=decimals)
            prev_t2 = et_f

            if is_shad:
                shad_rows.append((st_f, et_f, acc_f, px, py))
            else:
                if abs(px - prev_x) > 1e-5:
                    segs_x.append((st_f, et_f, acc_f, px))
                if abs(py - prev_y) > 1e-5:
                    segs_y.append((st_f, et_f, acc_f, py))
                prev_x = px
                prev_y = py

        if is_shad:
            shad_parts = [
                f"\\1a&HFF&\\3a&HFF&\\ko0\\xshad{_fmt_shad_val(start_x)}\\yshad{_fmt_shad_val(start_y)}"
            ]
            for st_f, et_f, acc_f, px, py in shad_rows:
                acc_str = f"{acc_f:.2f}," if abs(acc_f - 1.0) > 0.05 else ""
                shad_parts.append(
                    f"\\t({int(round(st_f))},{int(round(et_f))},{acc_str}\\xshad{_fmt_shad_val(px)}\\yshad{_fmt_shad_val(py)})"
                )
            shad_body = "".join(shad_parts)
            base_tags = f"{{{eval_lead}}}" if eval_lead else ""
            if is_shape:
                base_tags = merge_override_tags(base_tags, "{\\p1}") if base_tags else "{\\p1}"
            merged = merge_override_tags(base_tags, f"{{{shad_body}}}").strip()
            if isinstance(context, dict):
                context["_move_text_wrapped"] = True
                context["_move_text_is_shape"] = bool(is_shape)
            return f"{merged}{pure_body}"

        return _build_spacer_text(start_x, start_y, segs_x, segs_y, eval_lead, pure_body, is_shape, context)

    # Trajectory and Jitter share global timing and anchor normalisation
    t1_f = _eval_movetext_num(t1, 0.0, "movetext:t1", context)
    t2_f = _eval_movetext_num(t2, def_dur, "movetext:t2", context) if t2 is not None else float(def_dur)
    acc_f = _eval_movetext_num(accel, 1.0, "movetext:accel", context)
    if acc_f <= 0.0:
        acc_f = 1.0

    if mode_str == "trajectory":
        step_f = _eval_movetext_num(step_px, 7.5, "movetext:step_px", context)
        if step_f <= 0.0:
            step_f = 7.5

        shape_raw = str(shape or "").strip()
        if shape_raw:
            try:
                from domain.nodes.shape_nodes import resolve_shape_value, split_shape_and_tags
                resolved_shape = resolve_shape_value(shape_raw, context)
                if isinstance(resolved_shape, list):
                    resolved_shape = resolved_shape[0] if resolved_shape else ""
                _, pure_traj = split_shape_and_tags(resolved_shape or shape_raw)
                shape_str = (pure_traj or resolved_shape or shape_raw).strip()
            except Exception:
                shape_str = shape_raw
        else:
            shape_str = ""
            try:
                from infrastructure.font_vector_engine import FontVectorEngine
                shape_str = FontVectorEngine.from_context(context=context) or ""
            except Exception:
                shape_str = ""
            if not shape_str:
                shape_str = "m 0 0 l 100 0"

        if shape_str.lower().startswith("m ") or re.search(r'\b[mlbc]\s+-?\d', shape_str, re.IGNORECASE):
            pts = _resample_shape_arc_length(shape_str, step_px=step_f)
        else:
            pts = _parse_points_input(shape_str, step_px=step_f, context=context)
        if not pts:
            pts = _resample_shape_arc_length("m 0 0 l 100 0", step_px=step_f)
        pts = _normalize_movetext_points(pts, anchor)

    elif mode_str == "jitter":
        dx_f = _eval_movetext_num(dx, 10.0, "movetext:dx", context)
        dy_f = _eval_movetext_num(dy, 10.0, "movetext:dy", context)
        dur_f = max(10.0, _eval_movetext_num(dur, 50.0, "movetext:dur", context))
        seed_i = int(round(_eval_movetext_num(seed, 0, "movetext:seed", context)))

        tot_time = max(1.0, t2_f - t1_f)
        n_steps = max(1, int(math.ceil(tot_time / dur_f)))
        if seed_i != 0:
            rng = random.Random(seed_i)
        else:
            from domain.nodes.math_nodes import _get_callsite_id
            rng = random.Random(_get_callsite_id(context))

        raw_pts = [(0.0, 0.0)]
        for _ in range(n_steps - 1):
            raw_pts.append((rng.uniform(-dx_f, dx_f), rng.uniform(-dy_f, dy_f)))
        raw_pts.append((0.0, 0.0))

        pts = _parse_points_input(raw_pts, step_px=999999.0, resample=False)
        pts = _normalize_movetext_points(pts, anchor)
    else:
        return raw_text

    start_x = pts[0][0] if pts else 0.0
    start_y = pts[0][1] if pts else 0.0
    segs_x = []
    segs_y = []

    if len(pts) > 1:
        tot_time = max(1.0, t2_f - t1_f)
        has_dist = len(pts[0]) >= 3 and pts[-1][2] > 0.0
        total_dist = max(1e-6, pts[-1][2]) if has_dist else float(len(pts) - 1)
        for i in range(1, len(pts)):
            if has_dist:
                norm_d1 = (pts[i - 1][2] / total_dist) ** acc_f
                norm_d2 = (pts[i][2] / total_dist) ** acc_f
            else:
                norm_d1 = ((i - 1) / (len(pts) - 1)) ** acc_f
                norm_d2 = (i / (len(pts) - 1)) ** acc_f
            st = float(int(round(t1_f + tot_time * norm_d1)))
            et = float(int(round(t1_f + tot_time * norm_d2)))
            segs_x.append((st, et, 1.0, pts[i][0]))
            segs_y.append((st, et, 1.0, pts[i][1]))

    return _build_spacer_text(start_x, start_y, segs_x, segs_y, eval_lead, pure_body, is_shape, context)


@pyxis_node("Functions", "Move Text", [])
def MoveTextNode(context=None, *args, **kwargs):
    """
    Pyxis node entrypoint for Functions/Move Text.

    Displaces text or vector shapes across expandable keyframe steps, vector trajectories,
    jitter intervals, or shadow channels while ingesting ASS override tags directly from `text`.

    Args:
        context (dict | None): Active execution context.
        *args: Variable positional arguments forwarded to `move_text_node`.
        **kwargs: Variable keyword arguments forwarded to `move_text_node`.

    Returns:
        str: Layout-shifted or shadow-shifted ASS composite string.
    """
    return move_text_node(context=context, *args, **kwargs)

NODE_REGISTRY["Functions/Move Text"] = MoveTextNode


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

    # =========================================================================
    # MODE 1: TEXT
    # =========================================================================
    if mode_clean != "shape":
        raw_items = []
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
                s_in = str(items_in)
                if sub_mode_clean == "custom":
                    sep = _resolve_delim(delim)
                    base_list = [tok.strip() for tok in s_in.split(sep) if tok.strip() != ""]
                elif sub_mode_clean == "splitter":
                    base_list = _split_text_by_granularity(s_in, split_by_clean)
                else:
                    base_list = [s_in]

            if sub_mode_clean == "multi":
                for item in base_list:
                    raw_items.extend([item] * rep_val)
            else:
                raw_items = base_list
        else:
            unit = ctx.get("active_unit") or ctx.get("syl") or ctx.get("word") or ctx.get("char") or ctx.get("line")
            line_obj = ctx.get("line") or unit

            if sub_mode_clean == "splitter":
                if source_clean == "line" and line_obj is not None:
                    if split_by_clean == "syl" and hasattr(line_obj, "syls") and line_obj.syls:
                        raw_items = [
                            str(getattr(s, "text_stripped", getattr(s, "text", "")))
                            for s in line_obj.syls
                            if str(getattr(s, "text_stripped", getattr(s, "text", ""))) != ""
                        ]
                    elif split_by_clean == "word" and hasattr(line_obj, "words") and line_obj.words:
                        raw_items = [
                            str(getattr(w, "text_stripped", getattr(w, "text", "")))
                            for w in line_obj.words
                            if str(getattr(w, "text_stripped", getattr(w, "text", ""))) != ""
                        ]
                    elif split_by_clean == "char" and hasattr(line_obj, "chars") and line_obj.chars:
                        raw_items = [
                            str(getattr(c, "text_stripped", getattr(c, "text", "")))
                            for c in line_obj.chars
                            if str(getattr(c, "text_stripped", getattr(c, "text", ""))) != ""
                        ]
                    else:
                        l_txt = str(getattr(line_obj, "text_stripped", getattr(line_obj, "text", "")))
                        raw_items = _split_text_by_granularity(l_txt, split_by_clean)
                elif source_clean == "text_field":
                    eval_txt = eval_string_template(str(custom_text or ""), ctx) if custom_text else ""
                    raw_items = _split_text_by_granularity(eval_txt, split_by_clean)
                else:
                    # 'active_unit'
                    if unit is not None:
                        if split_by_clean == "char" and hasattr(unit, "chars") and unit.chars:
                            raw_items = [
                                str(getattr(c, "text_stripped", getattr(c, "text", "")))
                                for c in unit.chars
                                if str(getattr(c, "text_stripped", getattr(c, "text", ""))) != ""
                            ]
                        elif split_by_clean == "syl" and hasattr(unit, "syls") and unit.syls:
                            raw_items = [
                                str(getattr(s, "text_stripped", getattr(s, "text", "")))
                                for s in unit.syls
                                if str(getattr(s, "text_stripped", getattr(s, "text", ""))) != ""
                            ]
                        elif split_by_clean == "word" and hasattr(unit, "words") and unit.words:
                            raw_items = [
                                str(getattr(w, "text_stripped", getattr(w, "text", "")))
                                for w in unit.words
                                if str(getattr(w, "text_stripped", getattr(w, "text", ""))) != ""
                            ]
                        else:
                            u_txt = str(getattr(unit, "text_stripped", getattr(unit, "text", unit if isinstance(unit, str) else "")))
                            if split_by_clean == "syl":
                                raw_items = [u_txt] if u_txt != "" else []
                            else:
                                raw_items = _split_text_by_granularity(u_txt, split_by_clean)
            elif sub_mode_clean == "multi":
                if custom_text and str(custom_text).strip() != "":
                    base_txt = eval_string_template(str(custom_text), ctx)
                elif unit is not None:
                    base_txt = str(getattr(unit, "text_stripped", getattr(unit, "text", unit if isinstance(unit, str) else "")))
                else:
                    base_txt = ""
                raw_items = [base_txt] * rep_val if base_txt != "" else []
            else:
                # 'custom'
                eval_txt = eval_string_template(str(custom_text or ""), ctx) if custom_text else ""
                sep = _resolve_delim(delim)
                raw_items = [tok.strip() for tok in eval_txt.split(sep) if tok.strip() != ""]

        manifest = [
            {"index": idx + 1, "is_hole": False, "parent_island": idx + 1, "bbox": (0.0, 0.0, 0.0, 0.0), "pos": None}
            for idx in range(len(raw_items))
        ]
        return raw_items, manifest, ""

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



