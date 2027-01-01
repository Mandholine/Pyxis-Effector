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

"""Content-addressed font identity and lightweight SFNT metadata parser.

Layer 4A (Infrastructure) pure-stdlib module that extracts canonical binary identity
and OpenType feature presence (GPOS kern, GSUB liga/dlig) from TrueType (.ttf),
OpenType (.otf), and font collection (.ttc/.otc) files or raw GDI byte buffers.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
import struct
import threading
from typing import Dict, Optional, Set, Tuple

_VALID_SFNT_VERSIONS = (b"\x00\x01\x00\x00", b"OTTO", b"true", b"typ1")
_TARGET_NAME_IDS = (1, 2, 3, 4, 5, 6, 16, 17)
_MAX_CACHE_ENTRIES = 4096

_IDENTITY_CACHE: Dict[Tuple[str, int, int, int, str], "FontIdentity"] = {}
_HEADER_CACHE: Dict[Tuple[str, int, int, int, str], "FontIdentity"] = {}
_CACHE_LOCK = threading.Lock()


@dataclass(frozen=True)
class FontIdentity:
    """Immutable binary identity for a physical font face.

    Attributes:
        font_id: Primary key (first 16 hex chars of SHA-256 over canonical bytes or face slice).
        sha256: Full SHA-256 hex digest of the physical font bytes.
        face_index: Zero-based face index inside TTC/OTC collections (0 for TTF/OTF).
        family_name: SFNT name ID 16 (typographic family) or ID 1 (legacy family).
        subfamily_name: SFNT name ID 17 (typographic subfamily) or ID 2 (legacy subfamily).
        postscript_name: SFNT name ID 6 (e.g. 'Joan-Regular' vs 'Joan').
        unique_id: SFNT name ID 3 (unique font identifier).
        version_str: SFNT name ID 5 (version string).
        sfnt_checksum: Header checkSumAdjustment from head table offset 8.
        file_path: Canonical normalized path on disk (empty for purely in-memory buffers).
        file_size: Size in bytes of the font file or buffer.
        mtime_ns: Last modification timestamp in nanoseconds (0 for in-memory buffers).
        source_origin: Resolution origin ('gdi' | 'registry' | 'fontconfig' | 'filesystem' | 'user_cache').
        has_gpos_kern: True if GPOS FeatureList contains the 'kern' feature.
        has_gsub_liga: True if GSUB FeatureList contains 'liga' or 'dlig'.
        glyph_count: Number of glyphs declared in maxp.numGlyphs.
        full_name: SFNT name ID 4 (full font name).
        legacy_family_name: SFNT name ID 1 (GDI/Win32 family name).
        is_bold: True if font style metadata indicates bold weight.
        is_italic: True if font style metadata indicates italic/oblique slant.
    """

    font_id: str
    sha256: str
    face_index: int
    family_name: str
    subfamily_name: str
    postscript_name: str
    unique_id: str
    version_str: str
    sfnt_checksum: int
    file_path: str
    file_size: int
    mtime_ns: int
    source_origin: str
    has_gpos_kern: bool
    has_gsub_liga: bool
    glyph_count: int
    full_name: str = ""
    legacy_family_name: str = ""
    is_bold: bool = False
    is_italic: bool = False

    def to_diagnostic_dict(self) -> Dict[str, object]:
        """Returns a JSON-serializable summary dictionary for diagnostics and UI collision reports."""
        return {
            "font_id": self.font_id,
            "sha256": self.sha256,
            "face_index": self.face_index,
            "family_name": self.family_name,
            "subfamily_name": self.subfamily_name,
            "postscript_name": self.postscript_name,
            "full_name": self.full_name,
            "unique_id": self.unique_id,
            "version_str": self.version_str,
            "sfnt_checksum": self.sfnt_checksum,
            "file_path": self.file_path,
            "file_size": self.file_size,
            "source_origin": self.source_origin,
            "has_gpos_kern": self.has_gpos_kern,
            "has_gsub_liga": self.has_gsub_liga,
            "glyph_count": self.glyph_count,
            "is_bold": self.is_bold,
            "is_italic": self.is_italic,
        }


def clear_identity_cache() -> None:
    """Clears the in-memory FontIdentity and lightweight header metadata caches."""
    with _CACHE_LOCK:
        _IDENTITY_CACHE.clear()
        _HEADER_CACHE.clear()


def get_ttc_face_count(raw_bytes: bytes) -> int:
    """Returns the number of font faces contained in a byte buffer (1 for TTF/OTF, N for TTC/OTC)."""
    if not raw_bytes or len(raw_bytes) < 12:
        return 0
    if raw_bytes[:4] == b"ttcf":
        num_fonts = struct.unpack_from(">I", raw_bytes, 8)[0]
        if num_fonts <= 0 or len(raw_bytes) < 12 + num_fonts * 4:
            return 0
        return int(num_fonts)
    if raw_bytes[:4] in _VALID_SFNT_VERSIONS:
        return 1
    return 0


def _locate_sfnt_tables(data: bytes, face_index: int = 0) -> Optional[Dict[bytes, Tuple[int, int]]]:
    """Parses the SFNT (or TTC/OTC) offset table and returns {tag: (offset, length)}."""
    total_len = len(data)
    if total_len < 12:
        return None

    table_base = 0
    if data[:4] == b"ttcf":
        num_fonts = struct.unpack_from(">I", data, 8)[0]
        if num_fonts <= 0 or face_index < 0 or face_index >= num_fonts:
            return None
        if 12 + (face_index + 1) * 4 > total_len:
            return None
        table_base = struct.unpack_from(">I", data, 12 + face_index * 4)[0]

    if table_base + 12 > total_len:
        return None

    sfnt_ver = data[table_base:table_base + 4]
    if sfnt_ver not in _VALID_SFNT_VERSIONS:
        return None

    num_tables = struct.unpack_from(">H", data, table_base + 4)[0]
    dir_start = table_base + 12
    if num_tables <= 0 or dir_start + num_tables * 16 > total_len:
        return None

    tables: Dict[bytes, Tuple[int, int]] = {}
    for i in range(num_tables):
        rec_off = dir_start + i * 16
        tag = data[rec_off:rec_off + 4]
        tbl_off, tbl_len = struct.unpack_from(">II", data, rec_off + 8)
        if tbl_off + tbl_len <= total_len:
            tables[tag] = (tbl_off, tbl_len)
    return tables


def _decode_name_record(raw: bytes, platform_id: int, encoding_id: int) -> str:
    """Decodes an SFNT name string record into a clean Python str."""
    if not raw:
        return ""
    try:
        if platform_id == 3 and encoding_id in (0, 1, 10):
            text = raw.decode("utf-16-be", errors="ignore")
        elif platform_id == 0:
            text = raw.decode("utf-16-be", errors="ignore")
        elif platform_id == 1 and encoding_id == 0:
            text = raw.decode("mac_roman", errors="ignore")
        else:
            text = raw.decode("latin-1", errors="ignore")
    except Exception:
        text = raw.decode("latin-1", errors="ignore")
    return text.replace("\x00", "").strip()


def _parse_name_table(data: bytes, tbl_off: int, tbl_len: int) -> Dict[int, str]:
    """Extracts prioritized target nameID strings from the SFNT 'name' table."""
    if tbl_len < 6 or tbl_off + tbl_len > len(data):
        return {}

    _, count, string_offset = struct.unpack_from(">HHH", data, tbl_off)
    storage_start = tbl_off + string_offset
    records_start = tbl_off + 6
    if records_start + count * 12 > tbl_off + tbl_len:
        count = max(0, (tbl_len - 6) // 12)

    best_names: Dict[int, Tuple[int, str]] = {}
    for i in range(count):
        rec_off = records_start + i * 12
        plat_id, enc_id, lang_id, name_id, str_len, str_off = struct.unpack_from(">HHHHHH", data, rec_off)
        if name_id not in _TARGET_NAME_IDS or str_len <= 0:
            continue

        # Assign decoding quality priority: Windows English > Windows Unicode > Unicode > Mac Roman
        if plat_id == 3 and enc_id in (1, 10) and lang_id == 0x0409:
            prio = 4
        elif plat_id == 3 and enc_id in (1, 10):
            prio = 3
        elif plat_id == 0:
            prio = 2
        elif plat_id == 1 and enc_id == 0 and lang_id == 0:
            prio = 1
        elif plat_id == 1 and enc_id == 0:
            prio = 0
        else:
            continue

        prev = best_names.get(name_id)
        if prev is not None and prev[0] >= prio:
            continue

        abs_start = storage_start + str_off
        abs_end = abs_start + str_len
        if abs_start < tbl_off or abs_end > tbl_off + tbl_len:
            continue

        decoded = _decode_name_record(data[abs_start:abs_end], plat_id, enc_id)
        if decoded:
            best_names[name_id] = (prio, decoded)

    return {nid: val for nid, (_, val) in best_names.items()}


def _parse_ot_feature_tags(data: bytes, tbl_off: int, tbl_len: int) -> Set[bytes]:
    """Reads the FeatureList tags from an OpenType GPOS or GSUB table."""
    tags: Set[bytes] = set()
    if tbl_len < 10 or tbl_off + tbl_len > len(data):
        return tags

    feature_list_offset = struct.unpack_from(">H", data, tbl_off + 6)[0]
    if feature_list_offset == 0 or feature_list_offset + 2 > tbl_len:
        return tags

    fl_abs = tbl_off + feature_list_offset
    feature_count = struct.unpack_from(">H", data, fl_abs)[0]
    records_abs = fl_abs + 2
    max_records = max(0, (tbl_off + tbl_len - records_abs) // 6)
    count = min(feature_count, max_records)

    for i in range(count):
        rec_off = records_abs + i * 6
        tags.add(data[rec_off:rec_off + 4])
    return tags


def extract_font_identity_from_bytes(
    raw_bytes: bytes,
    virtual_path: str = "",
    face_index: int = 0,
    source_origin: str = "gdi",
    mtime_ns: int = 0,
) -> Optional[FontIdentity]:
    """Extracts a canonical FontIdentity from raw SFNT/TTC font bytes.

    Args:
        raw_bytes: Raw binary contents of a font file or GDI GetFontData buffer.
        virtual_path: Optional filesystem path associated with these bytes.
        face_index: Zero-based face index for TTC/OTC collections.
        source_origin: Origin tag ('gdi', 'registry', 'fontconfig', 'filesystem', 'user_cache').
        mtime_ns: Optional file modification timestamp in nanoseconds.

    Returns:
        Populated FontIdentity, or None if the bytes are not a valid SFNT/TTC face.
    """
    if not raw_bytes or len(raw_bytes) < 12:
        return None

    tables = _locate_sfnt_tables(raw_bytes, face_index=face_index)
    if not tables:
        return None

    sha256_hex = hashlib.sha256(raw_bytes).hexdigest()
    if face_index == 0:
        font_id = sha256_hex[:16]
    else:
        font_id = hashlib.sha256(f"{sha256_hex}:{face_index}".encode("ascii")).hexdigest()[:16]

    sfnt_checksum = 0
    mac_style = 0
    head_info = tables.get(b"head")
    if head_info and head_info[1] >= 46:
        sfnt_checksum = int(struct.unpack_from(">I", raw_bytes, head_info[0] + 8)[0])
        mac_style = int(struct.unpack_from(">H", raw_bytes, head_info[0] + 44)[0])

    glyph_count = 0
    maxp_info = tables.get(b"maxp")
    if maxp_info and maxp_info[1] >= 6:
        glyph_count = int(struct.unpack_from(">H", raw_bytes, maxp_info[0] + 4)[0])

    is_bold = bool(mac_style & 0x01)
    is_italic = bool(mac_style & 0x02)

    os2_info = tables.get(b"OS/2")
    if os2_info and os2_info[1] >= 64:
        weight_class = int(struct.unpack_from(">H", raw_bytes, os2_info[0] + 4)[0])
        fs_selection = int(struct.unpack_from(">H", raw_bytes, os2_info[0] + 62)[0])
        if (fs_selection & 0x20) or weight_class >= 600:
            is_bold = True
        if fs_selection & 0x01:
            is_italic = True

    names: Dict[int, str] = {}
    name_info = tables.get(b"name")
    if name_info:
        names = _parse_name_table(raw_bytes, name_info[0], name_info[1])

    legacy_family = names.get(1, "")
    family_name = names.get(16) or legacy_family
    subfamily_name = names.get(17) or names.get(2, "")
    postscript_name = names.get(6, "")
    unique_id = names.get(3, "")
    full_name = names.get(4, "")
    version_str = names.get(5, "")

    sub_lower = subfamily_name.lower()
    if "bold" in sub_lower:
        is_bold = True
    if "italic" in sub_lower or "oblique" in sub_lower:
        is_italic = True

    gpos_info = tables.get(b"GPOS")
    gpos_tags = _parse_ot_feature_tags(raw_bytes, gpos_info[0], gpos_info[1]) if gpos_info else set()
    has_gpos_kern = b"kern" in gpos_tags

    gsub_info = tables.get(b"GSUB")
    gsub_tags = _parse_ot_feature_tags(raw_bytes, gsub_info[0], gsub_info[1]) if gsub_info else set()
    has_gsub_liga = (b"liga" in gsub_tags) or (b"dlig" in gsub_tags)

    norm_path = os.path.abspath(virtual_path) if virtual_path else ""

    return FontIdentity(
        font_id=font_id,
        sha256=sha256_hex,
        face_index=int(face_index),
        family_name=family_name,
        subfamily_name=subfamily_name,
        postscript_name=postscript_name,
        unique_id=unique_id,
        version_str=version_str,
        sfnt_checksum=sfnt_checksum,
        file_path=norm_path,
        file_size=len(raw_bytes),
        mtime_ns=int(mtime_ns),
        source_origin=str(source_origin or "filesystem"),
        has_gpos_kern=has_gpos_kern,
        has_gsub_liga=has_gsub_liga,
        glyph_count=glyph_count,
        full_name=full_name,
        legacy_family_name=legacy_family,
        is_bold=is_bold,
        is_italic=is_italic,
    )


def extract_font_identity(
    font_path: str,
    face_index: int = 0,
    source_origin: str = "filesystem",
) -> Optional[FontIdentity]:
    """Extracts and caches a canonical FontIdentity from a physical font file on disk.

    Uses a thread-safe cache keyed by (norm_path, face_index, file_size, mtime_ns, source_origin)
    for O(1) lookups without redundant disk reads or SHA-256 rehashing.

    Args:
        font_path: Path to a .ttf, .otf, .ttc, or .otc file.
        face_index: Zero-based face index inside TTC/OTC collections.
        source_origin: Resolution origin label.

    Returns:
        Populated FontIdentity, or None if the file does not exist or cannot be parsed.
    """
    if not font_path or not os.path.isfile(font_path):
        return None

    norm_path = os.path.abspath(font_path)
    try:
        st = os.stat(norm_path)
        file_size = int(st.st_size)
        mtime_ns = int(st.st_mtime_ns)
    except OSError:
        return None

    origin_str = str(source_origin or "filesystem")
    cache_key = (norm_path, int(face_index), file_size, mtime_ns, origin_str)
    with _CACHE_LOCK:
        cached = _IDENTITY_CACHE.get(cache_key)
        if cached is not None:
            return cached

    try:
        with open(norm_path, "rb") as fh:
            raw_bytes = fh.read()
    except OSError:
        return None

    identity = extract_font_identity_from_bytes(
        raw_bytes,
        virtual_path=norm_path,
        face_index=face_index,
        source_origin=origin_str,
        mtime_ns=mtime_ns,
    )
    if identity is None:
        return None

    with _CACHE_LOCK:
        if len(_IDENTITY_CACHE) >= _MAX_CACHE_ENTRIES:
            _IDENTITY_CACHE.clear()
        _IDENTITY_CACHE[cache_key] = identity
    return identity


def extract_font_header_identity(
    font_path: str,
    face_index: int = 0,
    source_origin: str = "filesystem",
) -> Optional[FontIdentity]:
    """Reads only SFNT metadata tables (head, maxp, OS/2, name) via file seeks without SHA-256 hashing.

    Designed for fast family indexing across large system font directories: it skips glyf/CFF/GPOS/GSUB
    payloads and avoids reading multi-megabyte font files into memory. Leaves ``font_id`` and ``sha256``
    empty until a real family collision triggers on-demand ``extract_font_identity()``.
    """
    if not font_path or not os.path.isfile(font_path):
        return None

    norm_path = os.path.abspath(font_path)
    try:
        st = os.stat(norm_path)
        file_size = int(st.st_size)
        mtime_ns = int(st.st_mtime_ns)
    except OSError:
        return None

    origin_str = str(source_origin or "filesystem")
    cache_key = (norm_path, int(face_index), file_size, mtime_ns, origin_str)
    with _CACHE_LOCK:
        cached = _HEADER_CACHE.get(cache_key)
        if cached is not None:
            return cached

    wanted = {b"head", b"maxp", b"OS/2", b"name"}
    try:
        with open(norm_path, "rb") as fh:
            prefix = fh.read(12)
            if len(prefix) < 12:
                return None

            table_base = 0
            if prefix[:4] == b"ttcf":
                num_fonts = struct.unpack_from(">I", prefix, 8)[0]
                if num_fonts <= 0 or face_index < 0 or face_index >= num_fonts:
                    return None
                fh.seek(12 + face_index * 4)
                off_bytes = fh.read(4)
                if len(off_bytes) < 4:
                    return None
                table_base = struct.unpack_from(">I", off_bytes, 0)[0]
                fh.seek(table_base)
                sfnt_header = fh.read(12)
            else:
                sfnt_header = prefix

            if len(sfnt_header) < 12 or sfnt_header[:4] not in _VALID_SFNT_VERSIONS:
                return None

            num_tables = struct.unpack_from(">H", sfnt_header, 4)[0]
            if num_tables <= 0 or num_tables > 256:
                return None

            dir_bytes = fh.read(num_tables * 16)
            if len(dir_bytes) < num_tables * 16:
                return None

            tables: Dict[bytes, Tuple[int, int]] = {}
            for i in range(num_tables):
                rec_off = i * 16
                tag = dir_bytes[rec_off:rec_off + 4]
                if tag in wanted:
                    tbl_off, tbl_len = struct.unpack_from(">II", dir_bytes, rec_off + 8)
                    if tbl_off + tbl_len <= file_size:
                        tables[tag] = (tbl_off, tbl_len)

            def _read_slice(tag: bytes, max_bytes: Optional[int] = None) -> bytes:
                info = tables.get(tag)
                if not info:
                    return b""
                off, length = info
                read_len = min(length, max_bytes) if max_bytes is not None else length
                if read_len <= 0:
                    return b""
                fh.seek(off)
                return fh.read(read_len)

            head_bytes = _read_slice(b"head", max_bytes=46)
            maxp_bytes = _read_slice(b"maxp", max_bytes=6)
            os2_bytes = _read_slice(b"OS/2", max_bytes=64)
            name_bytes = _read_slice(b"name")
    except OSError:
        return None

    sfnt_checksum = 0
    mac_style = 0
    if len(head_bytes) >= 46:
        sfnt_checksum = int(struct.unpack_from(">I", head_bytes, 8)[0])
        mac_style = int(struct.unpack_from(">H", head_bytes, 44)[0])

    glyph_count = int(struct.unpack_from(">H", maxp_bytes, 4)[0]) if len(maxp_bytes) >= 6 else 0

    is_bold = bool(mac_style & 0x01)
    is_italic = bool(mac_style & 0x02)
    if len(os2_bytes) >= 64:
        weight_class = int(struct.unpack_from(">H", os2_bytes, 4)[0])
        fs_selection = int(struct.unpack_from(">H", os2_bytes, 62)[0])
        if (fs_selection & 0x20) or weight_class >= 600:
            is_bold = True
        if fs_selection & 0x01:
            is_italic = True

    names = _parse_name_table(name_bytes, 0, len(name_bytes)) if name_bytes else {}
    legacy_family = names.get(1, "")
    family_name = names.get(16) or legacy_family
    subfamily_name = names.get(17) or names.get(2, "")
    postscript_name = names.get(6, "")
    unique_id = names.get(3, "")
    full_name = names.get(4, "")
    version_str = names.get(5, "")

    sub_lower = subfamily_name.lower()
    if "bold" in sub_lower:
        is_bold = True
    if "italic" in sub_lower or "oblique" in sub_lower:
        is_italic = True

    identity = FontIdentity(
        font_id="",
        sha256="",
        face_index=int(face_index),
        family_name=family_name,
        subfamily_name=subfamily_name,
        postscript_name=postscript_name,
        unique_id=unique_id,
        version_str=version_str,
        sfnt_checksum=sfnt_checksum,
        file_path=norm_path,
        file_size=file_size,
        mtime_ns=mtime_ns,
        source_origin=origin_str,
        has_gpos_kern=False,
        has_gsub_liga=False,
        glyph_count=glyph_count,
        full_name=full_name,
        legacy_family_name=legacy_family,
        is_bold=is_bold,
        is_italic=is_italic,
    )

    with _CACHE_LOCK:
        if len(_HEADER_CACHE) >= _MAX_CACHE_ENTRIES:
            _HEADER_CACHE.clear()
        _HEADER_CACHE[cache_key] = identity
    return identity
