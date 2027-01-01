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

"""Cross-platform font discovery, multi-candidate FontIdentity indexing, and collision detection.

Layer 4A (Infrastructure) module that discovers font faces across platform directories
and Fontconfig, indexes all candidates per family/style without silently overwriting
collisions, and resolves deterministic FontIdentity matches.
"""

from __future__ import annotations

import json
import multiprocessing
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from typing import Dict, List, Optional, Set, Tuple

from infrastructure.font_identity import (
    FontIdentity,
    clear_identity_cache,
    extract_font_header_identity,
    extract_font_identity,
    get_ttc_face_count,
)
from infrastructure.paths import get_user_data_dir

_RESOLVE_CACHE: Dict[Tuple[str, bool, bool], FontIdentity] = {}
_FAMILY_INDEX: Dict[str, Dict[Tuple[bool, bool], List[FontIdentity]]] = {}
_LOGGED_COLLISIONS: Set[Tuple[str, Tuple[str, ...]]] = set()
_INDEX_BUILT: bool = False
_INDEX_EXTRA_DIRS: Tuple[str, ...] = ()
_LOCK = threading.Lock()

_FONT_EXTENSIONS = (".ttf", ".otf", ".ttc", ".otc", ".dfont")
_CACHE_SCHEMA_VERSION = 4
_FC_BIN_RESOLVED: bool = False
_FC_BIN_PATH: Optional[str] = None

def _build_origin_priority() -> Dict[str, int]:
    """Builds origin priority table giving rank 0 to the active platform's native libass backend."""
    if sys.platform == "win32":
        return {
            "gdi": 0,
            "fontconfig": 1,
            "coretext": 1,
            "registry": 2,
            "filesystem": 3,
            "user_cache": 4,
        }
    if sys.platform == "darwin":
        return {
            "coretext": 0,
            "fontconfig": 1,
            "gdi": 1,
            "registry": 2,
            "filesystem": 3,
            "user_cache": 4,
        }
    return {
        "fontconfig": 0,
        "coretext": 1,
        "gdi": 1,
        "registry": 2,
        "filesystem": 3,
        "user_cache": 4,
    }


_ORIGIN_PRIORITY = _build_origin_priority()


def font_search_dirs() -> List[str]:
    """Returns standard system font directories for the active platform, plus user font dirs."""
    dirs: List[str] = []
    home = os.path.expanduser("~")

    if sys.platform == "darwin":
        candidates = [
            "/System/Library/Fonts",
            "/System/Library/Fonts/Supplemental",
            "/Library/Fonts",
            os.path.join(home, "Library", "Fonts"),
        ]
    elif sys.platform == "win32":
        windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or ""
        localapp = os.environ.get("LOCALAPPDATA", "")
        candidates = [
            os.path.join(windir, "Fonts") if windir else "",
            os.path.join(localapp, "Microsoft", "Windows", "Fonts") if localapp else "",
        ]
    else:
        xdg_data = os.environ.get("XDG_DATA_HOME", os.path.join(home, ".local", "share"))
        candidates = [
            "/usr/share/fonts",
            "/usr/local/share/fonts",
            os.path.join(xdg_data, "fonts"),
            os.path.join(home, ".fonts"),
        ]

    pyxis_fonts = os.path.join(get_user_data_dir(), "fonts")
    candidates.append(pyxis_fonts)

    for c in candidates:
        if c and os.path.isdir(c) and c not in dirs:
            dirs.append(c)

    return dirs


def _classify_source_origin(full_path: str) -> str:
    """Classifies whether a font path belongs to Pyxis user cache or system/filesystem."""
    try:
        user_fonts_dir = os.path.normcase(os.path.abspath(os.path.join(get_user_data_dir(), "fonts")))
        norm_path = os.path.normcase(os.path.abspath(full_path))
        if norm_path == user_fonts_dir or norm_path.startswith(user_fonts_dir + os.sep):
            return "user_cache"
    except Exception:
        pass
    return "filesystem"


def _fc_match(font_name: str, bold: bool = False, italic: bool = False) -> Optional[Dict[str, object]]:
    """Queries Fontconfig via `fc-match` returning file path, face index, PostScript name, and full name."""
    global _FC_BIN_RESOLVED, _FC_BIN_PATH
    if not _FC_BIN_RESOLVED:
        _FC_BIN_PATH = shutil.which("fc-match")
        _FC_BIN_RESOLVED = True
    fc_bin = _FC_BIN_PATH
    if not fc_bin:
        return None

    pattern = font_name
    modifiers = []
    if bold:
        modifiers.append("weight=bold")
    if italic:
        modifiers.append("slant=italic")
    if modifiers:
        pattern = f"{font_name}:{':'.join(modifiers)}"

    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if os.name == "nt" else 0
        res = subprocess.run(
            [fc_bin, "-f", "%{file}\\t%{index}\\t%{postscriptname}\\t%{fullname}\\n", pattern],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=2.0,
            creationflags=creationflags,
        )
        if res.returncode == 0:
            raw_line = res.stdout.strip().split("\n")[0].strip()
            if not raw_line:
                return None
            parts = raw_line.split("\t")
            out_path = parts[0].strip()
            if not out_path or not os.path.isfile(out_path):
                return None
            face_index = 0
            if len(parts) > 1 and parts[1].strip():
                try:
                    face_index = max(0, int(parts[1].strip()))
                except ValueError:
                    face_index = 0
            postscript_name = parts[2].strip() if len(parts) > 2 else ""
            full_name = parts[3].strip() if len(parts) > 3 else ""
            return {
                "file_path": out_path,
                "face_index": face_index,
                "postscript_name": postscript_name,
                "full_name": full_name,
            }
    except Exception:
        pass

    return None


def _coretext_match(font_name: str, bold: bool = False, italic: bool = False) -> Optional[Dict[str, object]]:
    """Queries macOS CoreText for the physical font file and PostScript name matching libass."""
    if sys.platform != "darwin":
        return None
    try:
        from infrastructure._coretext_resolver import resolve_coretext_font

        res = resolve_coretext_font(font_name, bold=bold, italic=italic)
        if not res:
            return None
        file_path, ps_name = res
        if not file_path or not os.path.isfile(file_path):
            return None

        face_index = 0
        ext = os.path.splitext(file_path)[1].lower()
        if ext in (".ttc", ".otc") and ps_name:
            try:
                with open(file_path, "rb") as fh:
                    header_bytes = fh.read(256)
                face_count = get_ttc_face_count(header_bytes)
            except OSError:
                face_count = 1
            ps_lower = ps_name.strip().lower()
            for idx in range(max(1, face_count)):
                hdr = extract_font_header_identity(file_path, face_index=idx, source_origin="coretext")
                if hdr is not None and hdr.postscript_name.strip().lower() == ps_lower:
                    face_index = idx
                    break

        return {
            "file_path": file_path,
            "face_index": face_index,
            "postscript_name": ps_name,
            "full_name": "",
        }
    except Exception:
        return None


def _get_disk_cache_path() -> str:
    """Returns the canonical filesystem path for the persistent font index cache."""
    return os.path.join(get_user_data_dir(), "font_index_cache.json")


def _get_dir_mtimes(dirs: List[str]) -> Dict[str, int]:
    """Captures nanosecond modification timestamps for active font directories."""
    mtimes: Dict[str, int] = {}
    for d in dirs:
        try:
            mtimes[d] = int(os.stat(d).st_mtime_ns)
        except OSError:
            mtimes[d] = 0
    return mtimes


def _append_family_candidate(
    index: Dict[str, Dict[Tuple[bool, bool], List[FontIdentity]]],
    fam_key: str,
    style_key: Tuple[bool, bool],
    identity: FontIdentity,
) -> None:
    """Appends a FontIdentity candidate to the multi-candidate family index without overwriting collisions."""
    if not fam_key:
        return
    styles = index.setdefault(fam_key, {})
    bucket = styles.setdefault(style_key, [])
    for existing in bucket:
        same_path = os.path.normcase(existing.file_path) == os.path.normcase(identity.file_path)
        if same_path and existing.face_index == identity.face_index:
            return
        if existing.font_id and identity.font_id and existing.font_id == identity.font_id and same_path:
            return
    bucket.append(identity)


def _load_disk_index_cache(search_dirs: List[str]) -> bool:
    """Hydrates _FAMILY_INDEX from persistent JSON cache (schema v3) without disk I/O or SHA-256 rehashing."""
    cache_path = _get_disk_cache_path()
    if not os.path.isfile(cache_path):
        return False

    try:
        with open(cache_path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
        if not isinstance(payload, dict):
            return False
        if payload.get("schema_version") != _CACHE_SCHEMA_VERSION:
            return False
        if payload.get("dir_mtimes") != _get_dir_mtimes(search_dirs):
            return False

        raw_index = payload.get("family_index")
        if not isinstance(raw_index, dict) or not raw_index:
            return False

        loaded_index: Dict[str, Dict[Tuple[bool, bool], List[FontIdentity]]] = {}
        for fam_key, style_map in raw_index.items():
            if not isinstance(style_map, dict):
                continue
            for style_code, entries in style_map.items():
                if not isinstance(entries, list):
                    continue
                is_bold = style_code in ("10", "11")
                is_italic = style_code in ("01", "11")
                for item in entries:
                    if not isinstance(item, dict):
                        continue
                    fp = item.get("file_path")
                    fid = item.get("font_id")
                    sha = item.get("sha256")
                    if not isinstance(fp, str) or not isinstance(fid, str) or not isinstance(sha, str):
                        continue
                    ident = FontIdentity(
                        font_id=fid,
                        sha256=sha,
                        face_index=int(item.get("face_index", 0) or 0),
                        family_name=str(item.get("family_name", "")),
                        subfamily_name=str(item.get("subfamily_name", "")),
                        postscript_name=str(item.get("postscript_name", "")),
                        unique_id=str(item.get("unique_id", "")),
                        version_str=str(item.get("version_str", "")),
                        sfnt_checksum=int(item.get("sfnt_checksum", 0) or 0),
                        file_path=fp,
                        file_size=int(item.get("file_size", 0) or 0),
                        mtime_ns=int(item.get("mtime_ns", 0) or 0),
                        source_origin=str(item.get("source_origin") or "filesystem"),
                        has_gpos_kern=bool(item.get("has_gpos_kern", False)),
                        has_gsub_liga=bool(item.get("has_gsub_liga", False)),
                        glyph_count=int(item.get("glyph_count", 0) or 0),
                        full_name=str(item.get("full_name", "")),
                        legacy_family_name=str(item.get("legacy_family_name", "")),
                        is_bold=bool(item.get("is_bold", is_bold)),
                        is_italic=bool(item.get("is_italic", is_italic)),
                    )
                    _append_family_candidate(loaded_index, fam_key, (is_bold, is_italic), ident)

        if not loaded_index:
            return False

        _FAMILY_INDEX.clear()
        _FAMILY_INDEX.update(loaded_index)
        return True
    except Exception:
        return False


def _save_disk_index_cache(search_dirs: List[str]) -> None:
    """Atomically persists full multi-candidate FontIdentity _FAMILY_INDEX to disk from the main process only."""
    try:
        if multiprocessing.current_process().name != "MainProcess":
            return
    except Exception:
        return

    cache_path = _get_disk_cache_path()
    cache_dir = os.path.dirname(cache_path)
    tmp_path: Optional[str] = None
    try:
        os.makedirs(cache_dir, exist_ok=True)
        serializable_index: Dict[str, Dict[str, List[Dict[str, object]]]] = {}
        for fam_key, style_map in _FAMILY_INDEX.items():
            encoded_styles: Dict[str, List[Dict[str, object]]] = {}
            for (is_bold, is_italic), candidates in style_map.items():
                code = f"{1 if is_bold else 0}{1 if is_italic else 0}"
                encoded_styles[code] = [
                    {
                        "font_id": c.font_id,
                        "sha256": c.sha256,
                        "face_index": c.face_index,
                        "family_name": c.family_name,
                        "subfamily_name": c.subfamily_name,
                        "postscript_name": c.postscript_name,
                        "unique_id": c.unique_id,
                        "version_str": c.version_str,
                        "sfnt_checksum": c.sfnt_checksum,
                        "file_path": c.file_path,
                        "file_size": c.file_size,
                        "mtime_ns": c.mtime_ns,
                        "source_origin": c.source_origin,
                        "has_gpos_kern": c.has_gpos_kern,
                        "has_gsub_liga": c.has_gsub_liga,
                        "glyph_count": c.glyph_count,
                        "full_name": c.full_name,
                        "legacy_family_name": c.legacy_family_name,
                        "is_bold": c.is_bold,
                        "is_italic": c.is_italic,
                    }
                    for c in candidates
                ]
            if encoded_styles:
                serializable_index[fam_key] = encoded_styles

        payload = {
            "schema_version": _CACHE_SCHEMA_VERSION,
            "dir_mtimes": _get_dir_mtimes(search_dirs),
            "family_index": serializable_index,
        }
        fd, tmp_path = tempfile.mkstemp(prefix="font_cache_", suffix=".tmp", dir=cache_dir)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, separators=(",", ":"))
        os.replace(tmp_path, cache_path)
        tmp_path = None
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def seed_resolve_cache(entries: Optional[Dict[Tuple[str, bool, bool], object]]) -> None:
    """Pre-populates _RESOLVE_CACHE (e.g. in spawned worker processes) to avoid disk/Fontconfig scans."""
    if not entries or not isinstance(entries, dict):
        return
    with _LOCK:
        for k, v in entries.items():
            if not (isinstance(k, tuple) and len(k) == 3):
                continue
            key = (str(k[0]).lower(), bool(k[1]), bool(k[2]))
            if isinstance(v, FontIdentity) and v.file_path and os.path.isfile(v.file_path):
                _RESOLVE_CACHE[key] = v
            elif isinstance(v, str) and os.path.isfile(v):
                ident = extract_font_identity(v, source_origin=_classify_source_origin(v))
                if ident is None:
                    import hashlib
                    try:
                        with open(v, "rb") as fh:
                            raw = fh.read()
                        sha = hashlib.sha256(raw).hexdigest()
                        ident = FontIdentity(
                            font_id=sha[:16],
                            sha256=sha,
                            face_index=0,
                            family_name=str(k[0]),
                            subfamily_name="",
                            postscript_name="",
                            unique_id="",
                            version_str="",
                            sfnt_checksum=0,
                            file_path=os.path.abspath(v),
                            file_size=len(raw),
                            mtime_ns=int(os.stat(v).st_mtime_ns),
                            source_origin=_classify_source_origin(v),
                            has_gpos_kern=False,
                            has_gsub_liga=False,
                            glyph_count=0,
                            is_bold=bool(k[1]),
                            is_italic=bool(k[2]),
                        )
                    except OSError:
                        ident = None
                if ident is not None:
                    _RESOLVE_CACHE[key] = ident


def clear_cache() -> None:
    """Clears in-memory font resolution caches, collision logs, and forces index reload on next lookup."""
    global _INDEX_BUILT, _INDEX_EXTRA_DIRS
    with _LOCK:
        _RESOLVE_CACHE.clear()
        _FAMILY_INDEX.clear()
        _LOGGED_COLLISIONS.clear()
        _INDEX_BUILT = False
        _INDEX_EXTRA_DIRS = ()
    clear_identity_cache()


def _index_single_font_file(
    full_path: str,
    target_index: Optional[Dict[str, Dict[Tuple[bool, bool], List[FontIdentity]]]] = None,
    source_origin: Optional[str] = None,
) -> None:
    """Extracts FontIdentity metadata from a single font file (including TTC collections) and indexes all faces."""
    index = _FAMILY_INDEX if target_index is None else target_index
    origin = source_origin or _classify_source_origin(full_path)

    face_count = 1
    ext = os.path.splitext(full_path)[1].lower()
    if ext in (".ttc", ".otc"):
        try:
            with open(full_path, "rb") as fh:
                header_bytes = fh.read(256)
            detected = get_ttc_face_count(header_bytes)
            if detected > 1:
                face_count = detected
        except OSError:
            return

    for face_idx in range(face_count):
        # Fast header-only scan: never read entire font files or compute SHA-256 during directory indexing.
        # Full SHA-256 and GPOS/GSUB flags are hydrated lazily only when a real family collision is detected.
        identity = extract_font_header_identity(full_path, face_index=face_idx, source_origin=origin)
        if identity is None:
            continue

        style_key = (identity.is_bold, identity.is_italic)
        fam_keys: Set[str] = set()
        primary_fam = (identity.legacy_family_name or identity.family_name or "").strip().lower()
        if primary_fam:
            fam_keys.add(primary_fam)
        if not fam_keys:
            stem = os.path.splitext(os.path.basename(full_path))[0].strip().lower()
            if stem:
                fam_keys.add(stem)

        for fk in fam_keys:
            _append_family_candidate(index, fk, style_key, identity)


def _build_family_index(extra_dirs: Optional[List[str]] = None, force_rebuild: bool = False) -> None:
    """Builds a multi-candidate in-memory index mapping normalised family names and styles to FontIdentity lists."""
    global _INDEX_BUILT, _INDEX_EXTRA_DIRS
    norm_extra = tuple(sorted({os.path.abspath(ed) for ed in (extra_dirs or []) if ed and os.path.isdir(ed)}))
    if _INDEX_BUILT and not force_rebuild and norm_extra == _INDEX_EXTRA_DIRS:
        return

    base_dirs = font_search_dirs()
    if not force_rebuild and not norm_extra and _load_disk_index_cache(base_dirs):
        _INDEX_BUILT = True
        _INDEX_EXTRA_DIRS = ()
        return

    search_dirs = list(base_dirs)
    for ed in norm_extra:
        if ed not in search_dirs:
            search_dirs.append(ed)

    _FAMILY_INDEX.clear()
    for base_dir in search_dirs:
        try:
            for root, dirnames, files in os.walk(base_dir):
                # Skip internal GDI content-addressed cache folder so it never pollutes the family index
                dirnames[:] = [d for d in dirnames if d.lower() != "by_hash"]
                for f in files:
                    ext = os.path.splitext(f)[1].lower()
                    if ext not in _FONT_EXTENSIONS:
                        continue
                    full_path = os.path.join(root, f)
                    _index_single_font_file(full_path)
        except Exception:
            continue

    _INDEX_BUILT = True
    _INDEX_EXTRA_DIRS = norm_extra
    if not norm_extra:
        _save_disk_index_cache(base_dirs)


def _lookup_family_candidates_in_index(
    index: Dict[str, Dict[Tuple[bool, bool], List[FontIdentity]]],
    font_name: str,
    bold: bool = False,
    italic: bool = False,
) -> List[FontIdentity]:
    """Queries a multi-candidate family index and returns all matching FontIdentity records."""
    fam_key = font_name.strip().lower()
    styles = index.get(fam_key)
    if not styles:
        clean_key = fam_key.replace(" ", "").replace("-", "")
        for k, s in index.items():
            if k.replace(" ", "").replace("-", "") == clean_key:
                styles = s
                break

    if not styles:
        return []

    if (bold, italic) in styles:
        return list(styles[(bold, italic)])
    if bold and not italic and (True, False) in styles:
        return list(styles[(True, False)])
    if (False, False) in styles:
        return list(styles[(False, False)])

    merged: List[FontIdentity] = []
    for bucket in styles.values():
        merged.extend(bucket)
    return merged


def _search_extra_dirs_candidates(
    font_name: str,
    bold: bool = False,
    italic: bool = False,
    extra_dirs: Optional[List[str]] = None,
) -> List[FontIdentity]:
    """Scans extra directories directly and returns matching FontIdentity candidates."""
    if not extra_dirs:
        return []
    temp_index: Dict[str, Dict[Tuple[bool, bool], List[FontIdentity]]] = {}
    for ed in extra_dirs:
        if not ed or not os.path.isdir(ed):
            continue
        try:
            for root, _, files in os.walk(ed):
                for f in files:
                    ext = os.path.splitext(f)[1].lower()
                    if ext not in _FONT_EXTENSIONS:
                        continue
                    _index_single_font_file(os.path.join(root, f), target_index=temp_index, source_origin="filesystem")
        except Exception:
            continue
    return _lookup_family_candidates_in_index(temp_index, font_name, bold=bold, italic=italic)


def _hydrate_candidate_identity(cand: FontIdentity) -> FontIdentity:
    """Computes full SHA-256 font_id and GPOS/GSUB flags lazily for a candidate involved in a collision."""
    if cand.font_id and cand.sha256:
        return cand
    if not cand.file_path or not os.path.isfile(cand.file_path):
        return cand
    hydrated = extract_font_identity(cand.file_path, face_index=cand.face_index, source_origin=cand.source_origin)
    return hydrated if hydrated is not None else cand


def _deduplicate_candidates_by_path(candidates: List[FontIdentity]) -> List[FontIdentity]:
    """Deduplicates candidates by (normalized_file_path, face_index), keeping the highest-priority origin."""
    best_by_key: Dict[Tuple[str, int], FontIdentity] = {}
    for cand in candidates:
        if cand.file_path and not os.path.isfile(cand.file_path):
            continue
        key = (os.path.normcase(cand.file_path), int(cand.face_index))
        prev = best_by_key.get(key)
        if prev is None or _ORIGIN_PRIORITY.get(cand.source_origin, 99) < _ORIGIN_PRIORITY.get(prev.source_origin, 99):
            best_by_key[key] = cand
    return list(best_by_key.values())


def _deduplicate_candidates(candidates: List[FontIdentity]) -> List[FontIdentity]:
    """Deduplicates hashed candidates by (font_id, normalized_file_path), keeping the highest-priority origin."""
    best_by_key: Dict[Tuple[str, str], FontIdentity] = {}
    for cand in candidates:
        if cand.file_path and not os.path.isfile(cand.file_path):
            continue
        key = (cand.font_id, os.path.normcase(cand.file_path))
        prev = best_by_key.get(key)
        if prev is None or _ORIGIN_PRIORITY.get(cand.source_origin, 99) < _ORIGIN_PRIORITY.get(prev.source_origin, 99):
            best_by_key[key] = cand
    return list(best_by_key.values())


def _explain_resolution_reason(
    winner: FontIdentity,
    runner_up: Optional[FontIdentity],
    font_name: str,
    bold: bool,
    italic: bool,
) -> str:
    """Returns a concise description of which deterministic ranking rule selected winner over runner_up."""
    if runner_up is None:
        return "single remaining candidate"
    w_key = _rank_candidate(winner, font_name, bold, italic)
    r_key = _rank_candidate(runner_up, font_name, bold, italic)
    if w_key[2] < r_key[2]:
        return f"source origin priority ({winner.source_origin} over {runner_up.source_origin})"
    if w_key[3] < r_key[3]:
        return "exact family name match"
    if w_key[4] < r_key[4]:
        return f"exact style match (bold={bool(bold)}, italic={bool(italic)})"
    if w_key[5] < r_key[5]:
        return "exact PostScript/full name match"
    if w_key[6] < r_key[6]:
        return "deterministic alphabetical file path order"
    return "deterministic font_id tie-breaker"


def _log_font_collision(
    font_name: str,
    candidates: List[FontIdentity],
    winner: Optional[FontIdentity] = None,
    bold: bool = False,
    italic: bool = False,
) -> None:
    """Emits a structured diagnostic log once per distinct collision set, including how it was resolved."""
    distinct_by_id: Dict[str, FontIdentity] = {}
    for c in candidates:
        if c.font_id not in distinct_by_id:
            distinct_by_id[c.font_id] = c
    if len(distinct_by_id) < 2:
        return

    sig = (font_name.strip().lower(), tuple(sorted(distinct_by_id.keys())))
    if sig in _LOGGED_COLLISIONS:
        return
    _LOGGED_COLLISIONS.add(sig)

    details = "; ".join(
        f"font_id={c.font_id} ps='{c.postscript_name}' unique='{c.unique_id}' "
        f"size={c.file_size}B gpos_kern={c.has_gpos_kern} gsub_liga={c.has_gsub_liga} "
        f"origin={c.source_origin} path='{c.file_path}'"
        for c in sorted(distinct_by_id.values(), key=lambda x: (x.source_origin, x.file_path.lower()))
    )
    print(f"[Pyxis Font Collision] Multiple distinct fonts match '{font_name}': {details}", flush=True)

    ranked = sorted(distinct_by_id.values(), key=lambda c: _rank_candidate(c, font_name, bold, italic))
    chosen = winner if winner is not None else ranked[0]
    runner_up = next((c for c in ranked if c.font_id != chosen.font_id), None)
    reason = _explain_resolution_reason(chosen, runner_up, font_name, bold, italic)
    print(
        f"[Pyxis Font Collision Resolved] '{font_name}' -> selected "
        f"font_id={chosen.font_id} ps='{chosen.postscript_name}' origin={chosen.source_origin} "
        f"path='{chosen.file_path}' (reason: {reason})",
        flush=True,
    )


def _rank_candidate(
    cand: FontIdentity,
    font_name: str,
    bold: bool,
    italic: bool,
    preferred_font_id: Optional[str] = None,
    preferred_postscript: Optional[str] = None,
) -> Tuple[int, int, int, int, int, int, str, str]:
    """Computes a deterministic sort key (lower is better) for tie-breaking among FontIdentity candidates.

    Priority order:
        1. Exact preferred_font_id match.
        2. Exact preferred_postscript (or full_name) match.
        3. Real system/fontconfig/registry/filesystem origin before user_cache.
        4. Exact family_name + (bold, italic) match over partial/fallback matches.
        5. Exact PostScript or full_name match against query (matches libass DirectWrite behaviour).
        6. Deterministic path and font_id order.
    """
    pref_id_miss = 0 if (preferred_font_id and cand.font_id == preferred_font_id) else 1

    pref_ps_miss = 1
    if preferred_postscript:
        pref_ps_lower = preferred_postscript.strip().lower()
        if cand.postscript_name.strip().lower() == pref_ps_lower or cand.full_name.strip().lower() == pref_ps_lower:
            pref_ps_miss = 0

    origin_rank = _ORIGIN_PRIORITY.get(cand.source_origin, 99)

    q_lower = font_name.strip().lower()
    exact_fam_miss = 0 if (
        cand.family_name.strip().lower() == q_lower or cand.legacy_family_name.strip().lower() == q_lower
    ) else 1
    exact_style_miss = 0 if (cand.is_bold == bool(bold) and cand.is_italic == bool(italic)) else 1
    exact_ps_or_full_miss = 0 if (
        cand.postscript_name.strip().lower() == q_lower or cand.full_name.strip().lower() == q_lower
    ) else 1

    return (
        pref_id_miss,
        pref_ps_miss,
        origin_rank,
        exact_fam_miss,
        exact_style_miss,
        exact_ps_or_full_miss,
        cand.file_path.lower(),
        cand.font_id,
    )


def resolve_font_candidates(
    font_name: str,
    bold: bool = False,
    italic: bool = False,
    extra_dirs: Optional[List[str]] = None,
    include_system_dirs: bool = True,
) -> List[FontIdentity]:
    """Resolves all matching FontIdentity candidates for (font_name, bold, italic).

    Never silently discards collisions when multiple distinct files share the same family name.
    """
    if not font_name or not str(font_name).strip():
        return []

    font_str = str(font_name).strip()

    if os.path.isfile(font_str):
        ident = extract_font_identity(font_str, source_origin=_classify_source_origin(font_str))
        return [ident] if ident is not None else []

    candidates: List[FontIdentity] = []
    with _LOCK:
        if include_system_dirs:
            ct_res = _coretext_match(font_str, bold=bold, italic=italic) if sys.platform == "darwin" else None
            if ct_res and os.path.isfile(str(ct_res["file_path"])):
                ct_ident = extract_font_identity(
                    str(ct_res["file_path"]),
                    face_index=int(ct_res.get("face_index", 0) or 0),
                    source_origin="coretext",
                )
                if ct_ident is not None:
                    candidates.append(ct_ident)

            fc_res = _fc_match(font_str, bold=bold, italic=italic)
            if fc_res and os.path.isfile(str(fc_res["file_path"])):
                fc_ident = extract_font_identity(
                    str(fc_res["file_path"]),
                    face_index=int(fc_res.get("face_index", 0) or 0),
                    source_origin="fontconfig",
                )
                if fc_ident is not None:
                    candidates.append(fc_ident)

            if not _INDEX_BUILT:
                _build_family_index()

            idx_cands = _lookup_family_candidates_in_index(_FAMILY_INDEX, font_str, bold=bold, italic=italic)
            if idx_cands and any(c.file_path and not os.path.isfile(c.file_path) for c in idx_cands):
                _build_family_index(force_rebuild=True)
                idx_cands = _lookup_family_candidates_in_index(_FAMILY_INDEX, font_str, bold=bold, italic=italic)
            candidates.extend(idx_cands)

        if extra_dirs:
            candidates.extend(_search_extra_dirs_candidates(font_str, bold=bold, italic=italic, extra_dirs=extra_dirs))

        path_deduped = _deduplicate_candidates_by_path(candidates)
        if not path_deduped:
            return []

        # Lazy on-demand hashing: only read full bytes & SHA-256 when >= 2 real files collide under the same family.
        real_path_cands = [c for c in path_deduped if c.source_origin != "user_cache"]
        if len(real_path_cands) >= 2:
            hydrated_all = [_hydrate_candidate_identity(c) for c in path_deduped]
            deduped = _deduplicate_candidates(hydrated_all)
        else:
            deduped = path_deduped

        deduped.sort(key=lambda c: _rank_candidate(c, font_str, bold, italic))
        if len(real_path_cands) >= 2:
            _log_font_collision(font_str, deduped, winner=deduped[0] if deduped else None, bold=bold, italic=italic)
        return deduped


def resolve_font_identity(
    font_name: str,
    bold: bool = False,
    italic: bool = False,
    extra_dirs: Optional[List[str]] = None,
    preferred_font_id: Optional[str] = None,
    preferred_postscript: Optional[str] = None,
    include_system_dirs: bool = True,
) -> Optional[FontIdentity]:
    """Resolves the canonical winning FontIdentity for (font_name, bold, italic) using deterministic tie-breaking."""
    if not font_name or not str(font_name).strip():
        return None

    font_str = str(font_name).strip()
    use_cache = (
        include_system_dirs
        and not extra_dirs
        and not preferred_font_id
        and not preferred_postscript
        and not os.path.isfile(font_str)
    )
    cache_key = (font_str.lower(), bool(bold), bool(italic))

    if use_cache:
        with _LOCK:
            cached = _RESOLVE_CACHE.get(cache_key)
            if cached is not None and cached.file_path and os.path.isfile(cached.file_path):
                return cached

    candidates = resolve_font_candidates(
        font_str,
        bold=bold,
        italic=italic,
        extra_dirs=extra_dirs,
        include_system_dirs=include_system_dirs,
    )
    if not candidates:
        return None

    ranked = sorted(
        candidates,
        key=lambda c: _rank_candidate(
            c,
            font_str,
            bold,
            italic,
            preferred_font_id=preferred_font_id,
            preferred_postscript=preferred_postscript,
        ),
    )
    winner = ranked[0]

    if use_cache:
        with _LOCK:
            _RESOLVE_CACHE[cache_key] = winner
    return winner


def resolve_font_file(
    font_name: str,
    bold: bool = False,
    italic: bool = False,
    extra_dirs: Optional[List[str]] = None,
) -> Optional[str]:
    """Resolves the canonical local filesystem path of a font by family name and style."""
    ident = resolve_font_identity(font_name, bold=bold, italic=italic, extra_dirs=extra_dirs)
    return ident.file_path if ident is not None else None


def resolve_family_collision(
    font_name: str,
    bold: bool = False,
    italic: bool = False,
) -> Tuple[bool, Optional[FontIdentity]]:
    """Checks whether multiple distinct physical fonts collide under (font_name, bold, italic).

    Returns:
        Tuple of (has_collision, winning_identity), where has_collision is True only when
        >= 2 distinct font_id candidates exist outside user_cache.
    """
    candidates = resolve_font_candidates(font_name, bold=bold, italic=italic)
    real_cands = [c for c in candidates if c.source_origin != "user_cache"]
    if len(real_cands) < 2:
        return False, (real_cands[0] if real_cands else (candidates[0] if candidates else None))
    distinct_ids = {c.font_id for c in real_cands if c.font_id}
    if len(distinct_ids) < 2:
        return False, (real_cands[0] if real_cands else (candidates[0] if candidates else None))
    winner = resolve_font_identity(font_name, bold=bold, italic=italic)
    return True, winner
