"""Host font discovery and content-addressed preview font asset mapping service."""

import hashlib
import os
import sys
from typing import Any, Callable, Dict, List, Optional, Tuple

from infrastructure.font_identity import (
    FontIdentity,
    extract_font_identity,
    extract_font_identity_from_bytes,
)
from infrastructure.paths import get_user_data_dir

try:
    from version import PYXIS_CLIENT_AUTH
except ImportError:
    PYXIS_CLIENT_AUTH = "pyxis-beta-1.1.8-client"


class FontPreviewService:
    """Resolves host font files (Win32 GDI, Registry, cross-platform fallback) for ASS preview.

    Uses content-addressed caching under ``<user_data_dir>/fonts/by_hash/<font_id><ext>``
    to prevent name-based collisions and tracks multi-candidate family ambiguities.
    """

    _EXT_MIMES = {
        ".otf": "font/otf",
        ".ttc": "font/collection",
        ".woff": "font/woff",
        ".woff2": "font/woff2",
    }

    def __init__(
        self,
        user_data_dir_provider: Callable[[], str] = get_user_data_dir,
        media_url_builder: Optional[Callable[[str, Optional[int]], str]] = None,
        preview_info_provider: Optional[Callable[[str], Dict[str, Any]]] = None,
        aegisub_hash_provider: Optional[Callable[[], Optional[str]]] = None,
        preview_base_hash_provider: Optional[Callable[[], Optional[str]]] = None,
    ) -> None:
        self._user_data_dir_provider = user_data_dir_provider
        self._media_url_builder = media_url_builder
        self._preview_info_provider = preview_info_provider
        self._aegisub_hash_provider = aegisub_hash_provider
        self._preview_base_hash_provider = preview_base_hash_provider
        self._font_file_cache: Dict[str, str] = {}
        self._font_identity_cache: Dict[str, FontIdentity] = {}
        self._font_collisions: Dict[str, List[Dict[str, Any]]] = {}
        self._cached_fonts_map: Dict[str, Dict[str, Dict[str, Any]]] = {}

    def invalidate_cache(self, source: Optional[str] = None) -> None:
        """Clear cached font maps and resolved font identities globally or for a given source prefix."""
        self._font_file_cache.clear()
        self._font_identity_cache.clear()
        self._font_collisions.clear()
        if source is None:
            self._cached_fonts_map.clear()
            return
        prefix = f"{source}:"
        for key in list(self._cached_fonts_map.keys()):
            if key.startswith(prefix):
                del self._cached_fonts_map[key]

    def get_font_identity(self, font_name: str) -> Optional[FontIdentity]:
        """Returns the last resolved FontIdentity for font_name, if available."""
        if not font_name:
            return None
        return self._font_identity_cache.get(str(font_name).strip().lower())

    def get_font_collisions(self, font_names: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        """Returns structured collision reports for resolved fonts that have >= 2 distinct font_id candidates."""
        results: List[Dict[str, Any]] = []
        seen_families = set()
        keys = [str(n).strip().lower() for n in font_names] if font_names is not None else list(self._font_collisions.keys())
        for k in keys:
            if not k or k in seen_families:
                continue
            candidates = self._font_collisions.get(k)
            if not candidates or len(candidates) < 2:
                continue
            seen_families.add(k)
            selected = self._font_identity_cache.get(k)
            results.append(
                {
                    "family_name": selected.family_name if (selected and selected.family_name) else k,
                    "query_name": k,
                    "selected_font_id": selected.font_id if selected else "",
                    "selected_postscript": selected.postscript_name if selected else "",
                    "selected_path": selected.file_path if selected else "",
                    "candidates": list(candidates),
                }
            )
        return results

    def extract_font_data_from_gdi(self, font_name: str) -> Optional[Tuple[bytes, str]]:
        """Extract raw binary font table data directly from a Windows GDI device context."""
        if not font_name or sys.platform != "win32":
            return None
        try:
            import ctypes

            gdi32 = ctypes.WinDLL("gdi32")
            user32 = ctypes.WinDLL("user32")
            hdc = user32.GetDC(None)
            if not hdc:
                return None
            try:
                hfont = gdi32.CreateFontW(50, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 4, 0, str(font_name))
                if not hfont:
                    return None
                old = gdi32.SelectObject(hdc, hfont)

                face_buf = (ctypes.c_wchar * 256)()
                gdi32.GetTextFaceW(hdc, 256, face_buf)
                selected_face = face_buf.value

                clean_req = str(font_name).lower().replace(" ", "").replace("-", "").replace("_", "")
                clean_sel = str(selected_face).lower().replace(" ", "").replace("-", "").replace("_", "")
                if clean_req not in clean_sel and clean_sel not in clean_req:
                    if clean_sel in ["mssansserif", "system", "arial"] and clean_req != "arial":
                        gdi32.SelectObject(hdc, old)
                        gdi32.DeleteObject(hfont)
                        print(
                            f"[Pyxis Font GDI] GDI selected fallback '{selected_face}' for '{font_name}' (discarded)",
                            flush=True,
                        )
                        return None

                size = gdi32.GetFontData(hdc, 0, 0, None, 0)
                if size == 0xFFFFFFFF or size <= 0:
                    gdi32.SelectObject(hdc, old)
                    gdi32.DeleteObject(hfont)
                    return None

                buf = (ctypes.c_char * size)()
                read_b = gdi32.GetFontData(hdc, 0, 0, buf, size)
                gdi32.SelectObject(hdc, old)
                gdi32.DeleteObject(hfont)

                if read_b > 0:
                    font_bytes = bytes(buf[:read_b])
                    print(
                        f"[Pyxis Font GDI] SUCCESS! Extracted {read_b} bytes directly from Windows GDI for '{font_name}' (Face: '{selected_face}')",
                        flush=True,
                    )
                    return font_bytes, selected_face
            finally:
                user32.ReleaseDC(None, hdc)
        except Exception as e:
            print(f"[Pyxis Font GDI Error] {e}", flush=True)
        return None

    def _record_collisions(self, font_name_clean: str, active_identity: Optional[FontIdentity], disk_candidates: List[FontIdentity]) -> None:
        """Records distinct font_id candidates when multiple fonts collide under the same family name."""
        by_id: Dict[str, FontIdentity] = {}
        if active_identity is not None:
            by_id[active_identity.font_id] = active_identity
        for cand in disk_candidates:
            if cand.font_id not in by_id:
                by_id[cand.font_id] = cand
            elif by_id[cand.font_id].source_origin in ("gdi", "user_cache") and cand.source_origin not in ("gdi", "user_cache"):
                # Prefer physical disk path metadata when sha256 matches GDI bytes
                by_id[cand.font_id] = cand

        if len(by_id) >= 2:
            self._font_collisions[font_name_clean] = [
                c.to_diagnostic_dict()
                for c in sorted(by_id.values(), key=lambda x: (x.source_origin, x.file_path.lower()))
            ]
        else:
            self._font_collisions.pop(font_name_clean, None)

    def _write_content_addressed_font(self, raw_bytes: bytes, user_data_dir: str) -> Tuple[Optional[str], Optional[FontIdentity]]:
        """Writes raw font bytes to <user_data_dir>/fonts/by_hash/<font_id><ext> without name collisions."""
        ext = ".otf" if raw_bytes[:4] == b"OTTO" else ".ttf"
        ident = extract_font_identity_from_bytes(raw_bytes, source_origin="gdi")
        font_id = ident.font_id if ident is not None else hashlib.sha256(raw_bytes).hexdigest()[:16]

        cache_dir = os.path.join(user_data_dir, "fonts", "by_hash")
        os.makedirs(cache_dir, exist_ok=True)
        cached_file = os.path.join(cache_dir, f"{font_id}{ext}")

        try:
            if not (os.path.isfile(cached_file) and os.path.getsize(cached_file) == len(raw_bytes)):
                with open(cached_file, "wb") as f:
                    f.write(raw_bytes)
            if ident is not None:
                ident = extract_font_identity(cached_file, face_index=ident.face_index, source_origin="gdi") or ident
            return cached_file, ident
        except Exception as e:
            print(f"[Pyxis Font Cache Error] {e}", flush=True)
            return None, ident

    def find_font_file(self, font_name: str) -> Optional[str]:
        """Locate the physical font file path on the host system or extract it into content-addressed cache."""
        if not font_name:
            print("[Pyxis Font] _find_font_file called with empty name", flush=True)
            return None

        font_name_clean = str(font_name).strip().lower()
        res_path = self.resolve_font_file_uncached(font_name, font_name_clean)
        if res_path and os.path.isfile(res_path):
            self._font_file_cache[font_name_clean] = res_path
            return res_path

        cached_fp = self._font_file_cache.get(font_name_clean)
        if cached_fp and os.path.isfile(cached_fp):
            return cached_fp
        return None

    def resolve_font_file_uncached(self, font_name: str, font_name_clean: str) -> Optional[str]:
        """Uncached multi-tier font file resolution routine (GDI content-addressed, Registry, font_resolver)."""
        candidates_from_reg: List[str] = []
        user_data_dir = self._user_data_dir_provider()

        disk_candidates: List[FontIdentity] = []
        try:
            from infrastructure.font_resolver import resolve_font_candidates, resolve_font_identity

            disk_candidates = resolve_font_candidates(font_name)
        except Exception:
            disk_candidates = []
            resolve_font_identity = None  # type: ignore[assignment]

        # When multiple distinct physical fonts collide under the same family name (e.g. Joan.otf vs Joan-Regular.ttf),
        # prefer the libass/DirectWrite-aligned physical candidate over Windows GDI CreateFontW (which cannot disambiguate).
        real_disk = [c for c in disk_candidates if c.source_origin != "user_cache" and c.file_path and os.path.isfile(c.file_path)]
        if len({c.font_id for c in real_disk}) >= 2 and resolve_font_identity is not None:
            winner = resolve_font_identity(font_name)
            if winner is not None and winner.file_path and os.path.isfile(winner.file_path):
                self._font_identity_cache[font_name_clean] = winner
                self._record_collisions(font_name_clean, winner, disk_candidates)
                return winner.file_path

        if sys.platform == "win32":
            gdi_res = self.extract_font_data_from_gdi(font_name)
            if gdi_res:
                raw_bytes, _ = gdi_res
                cached_file, gdi_ident = self._write_content_addressed_font(raw_bytes, user_data_dir)
                if cached_file and os.path.isfile(cached_file):
                    if gdi_ident is not None:
                        # Match GDI bytes against disk candidates by exact SHA-256 to identify physical source
                        matched_disk = next((c for c in disk_candidates if c.sha256 == gdi_ident.sha256), None)
                        active_ident = matched_disk if matched_disk is not None else gdi_ident
                        self._font_identity_cache[font_name_clean] = active_ident
                        self._record_collisions(font_name_clean, active_ident, disk_candidates)
                    return cached_file

            try:
                import winreg

                for _, root in [("HKCU", winreg.HKEY_CURRENT_USER), ("HKLM", winreg.HKEY_LOCAL_MACHINE)]:
                    try:
                        key = winreg.OpenKey(root, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts")
                        for i in range(winreg.QueryInfoKey(key)[1]):
                            reg_name, reg_val, _ = winreg.EnumValue(key, i)
                            clean_reg = reg_name.split("(")[0].strip().lower()
                            if clean_reg == font_name_clean:
                                candidates_from_reg.insert(0, reg_val)
                            elif font_name_clean in clean_reg:
                                candidates_from_reg.append(reg_val)
                        winreg.CloseKey(key)
                    except Exception:
                        pass
            except Exception:
                pass

            win_dir = (
                os.environ.get("WINDIR")
                or os.environ.get("SYSTEMROOT")
                or (os.environ.get("SystemDrive", "") + os.sep + "Windows" if os.environ.get("SystemDrive") else "")
            )
            local_app_data = os.environ.get("LOCALAPPDATA", "")
            win_font_dirs = [
                os.path.join(win_dir, "Fonts") if win_dir else "",
                os.path.join(local_app_data, "Microsoft", "Windows", "Fonts") if local_app_data else "",
            ]
            for val in candidates_from_reg:
                resolved_reg_path = None
                if os.path.isabs(val) and os.path.exists(val):
                    resolved_reg_path = val
                else:
                    for s_dir in win_font_dirs:
                        if s_dir and os.path.isdir(s_dir):
                            p = os.path.join(s_dir, val)
                            if os.path.exists(p):
                                resolved_reg_path = p
                                break
                if resolved_reg_path:
                    reg_ident = extract_font_identity(resolved_reg_path, source_origin="registry")
                    if reg_ident is not None:
                        self._font_identity_cache[font_name_clean] = reg_ident
                        self._record_collisions(font_name_clean, reg_ident, disk_candidates)
                    return resolved_reg_path

        try:
            from infrastructure.font_resolver import resolve_font_identity

            ident = resolve_font_identity(font_name)
            if ident is not None and ident.file_path and os.path.isfile(ident.file_path):
                self._font_identity_cache[font_name_clean] = ident
                self._record_collisions(font_name_clean, ident, disk_candidates)
                return ident.file_path
            for fallback_family in ("Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"):
                if fallback_family.lower() != font_name_clean:
                    fb_ident = resolve_font_identity(fallback_family)
                    if fb_ident is not None and fb_ident.file_path and os.path.isfile(fb_ident.file_path):
                        self._font_identity_cache[font_name_clean] = fb_ident
                        return fb_ident.file_path
        except Exception as e:
            print(f"[Pyxis Font] font_resolver exception: {e}", flush=True)

        return None

    def _get_source_hash(self, source: str) -> Optional[str]:
        if source == "aegisub":
            return self._aegisub_hash_provider() if self._aegisub_hash_provider else None
        return self._preview_base_hash_provider() if self._preview_base_hash_provider else None

    def _build_url(self, file_path: str, timestamp: Optional[int] = None) -> str:
        if self._media_url_builder is not None:
            return self._media_url_builder(file_path, timestamp)
        from urllib.parse import quote

        url = f"http://127.0.0.1:28723/media_file?path={quote(os.path.abspath(file_path))}&auth={quote(PYXIS_CLIENT_AUTH)}"
        if timestamp is not None:
            url += f"&t={int(timestamp)}"
        return url

    def resolve_preview_fonts_from_info(
        self,
        info: Optional[Dict[str, Any]],
        source: str = "base",
    ) -> Tuple[Dict[str, Dict[str, Any]], Optional[str]]:
        """Build and cache the font URL map and cache key from a resolved info payload."""
        sub_hash = self._get_source_hash(source)
        cache_key = f"{source}:{sub_hash}"
        if sub_hash and cache_key in self._cached_fonts_map:
            return self._cached_fonts_map[cache_key], cache_key

        font_map: Dict[str, Dict[str, Any]] = {}
        try:
            styles = (info or {}).get("styles", {}) or {}
            requested_fonts = set()
            for style in styles.values():
                if isinstance(style, dict):
                    fn = style.get("Fontname") or style.get("fontname")
                    if fn:
                        requested_fonts.add(str(fn).strip())

            primary_fn = str((info or {}).get("font_name") or "Arial").strip()
            if primary_fn:
                requested_fonts.add(primary_fn)
            if not requested_fonts:
                requested_fonts.add("Arial")

            for fn in requested_fonts:
                f_path = self.find_font_file(fn)
                if f_path and os.path.exists(f_path):
                    ext = os.path.splitext(f_path)[1].lower()
                    mime = self._EXT_MIMES.get(ext, "font/ttf")
                    try:
                        mtime_ms = int(os.path.getmtime(f_path) * 1000)
                        http_url = self._build_url(f_path, mtime_ms)
                        fn_lower = fn.lower()
                        ident = self._font_identity_cache.get(fn_lower) or extract_font_identity(f_path)
                        entry: Dict[str, Any] = {
                            "http_url": http_url,
                            "path": f_path,
                            "mime": mime,
                        }
                        if ident is not None:
                            entry["font_id"] = ident.font_id
                            entry["postscript_name"] = ident.postscript_name
                            entry["unique_id"] = ident.unique_id
                        collisions = self._font_collisions.get(fn_lower)
                        if collisions and len(collisions) >= 2:
                            entry["collision_candidates"] = list(collisions)

                        font_map[fn_lower] = entry
                        font_map[fn] = entry
                        font_map[fn_lower.replace(" ", "")] = entry
                    except Exception as e:
                        print(f"[Pyxis Error indexing font file {f_path}] {e}", flush=True)
        except Exception as e:
            print(f"[Pyxis Error getting preview fonts map] {e}", flush=True)

        if sub_hash and font_map:
            self._cached_fonts_map[cache_key] = font_map
        return font_map, (cache_key if sub_hash else None)

    def get_preview_fonts_map(self, source: str = "base") -> Dict[str, Dict[str, Any]]:
        """Compile lightweight HTTP font asset descriptors for preview subtitles."""
        sub_hash = self._get_source_hash(source)
        cache_key = f"{source}:{sub_hash}"
        if sub_hash and cache_key in self._cached_fonts_map:
            return self._cached_fonts_map[cache_key]
        if self._preview_info_provider is None:
            return {}
        try:
            info = self._preview_info_provider(source)
            font_map, _ = self.resolve_preview_fonts_from_info(info, source=source)
            return font_map
        except Exception as e:
            print(f"[Pyxis Error getting preview fonts map] {e}", flush=True)
        return {}
