"""Host font discovery and preview font asset mapping service."""

import os
import sys
from typing import Any, Callable, Dict, Optional, Tuple

from infrastructure.paths import get_user_data_dir

try:
    from version import PYXIS_CLIENT_AUTH
except ImportError:
    PYXIS_CLIENT_AUTH = "pyxis-beta-1.1.8-client"


class FontPreviewService:
    """Resolves host font files (Win32 GDI, Registry, cross-platform fallback) for ASS preview."""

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
        self._cached_fonts_map: Dict[str, Dict[str, Dict[str, str]]] = {}

    def invalidate_cache(self, source: Optional[str] = None) -> None:
        """Clear cached font maps globally or for a given source prefix ('base' or 'aegisub')."""
        if source is None:
            self._cached_fonts_map.clear()
            return
        prefix = f"{source}:"
        for key in list(self._cached_fonts_map.keys()):
            if key.startswith(prefix):
                del self._cached_fonts_map[key]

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

    def find_font_file(self, font_name: str) -> Optional[str]:
        """Locate the physical font file path on the host system or extract it into cache."""
        if not font_name:
            print("[Pyxis Font] _find_font_file called with empty name", flush=True)
            return None

        font_name_clean = str(font_name).strip().lower()
        if font_name_clean in self._font_file_cache:
            cached_fp = self._font_file_cache[font_name_clean]
            if cached_fp and os.path.isfile(cached_fp):
                return cached_fp

        res_path = self.resolve_font_file_uncached(font_name, font_name_clean)
        if res_path and os.path.isfile(res_path):
            self._font_file_cache[font_name_clean] = res_path
        return res_path

    def resolve_font_file_uncached(self, font_name: str, font_name_clean: str) -> Optional[str]:
        """Uncached multi-tier font file resolution routine (GDI, Windows Registry, font_resolver)."""
        candidates_from_reg = []
        user_data_dir = self._user_data_dir_provider()

        if sys.platform == "win32":
            gdi_res = self.extract_font_data_from_gdi(font_name)
            if gdi_res:
                raw_bytes, _ = gdi_res
                ext = ".otf" if raw_bytes[:4] == b"OTTO" else ".ttf"
                cache_dir = os.path.join(user_data_dir, "fonts")
                os.makedirs(cache_dir, exist_ok=True)
                cached_file = os.path.join(cache_dir, f"{font_name}{ext}")
                try:
                    with open(cached_file, "wb") as f:
                        f.write(raw_bytes)
                    return cached_file
                except Exception as e:
                    print(f"[Pyxis Font Cache Error] {e}", flush=True)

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
                os.path.join(user_data_dir, "fonts"),
            ]
            for val in candidates_from_reg:
                if os.path.isabs(val) and os.path.exists(val):
                    return val
                for s_dir in win_font_dirs:
                    if s_dir and os.path.isdir(s_dir):
                        p = os.path.join(s_dir, val)
                        if os.path.exists(p):
                            return p

        try:
            from infrastructure.font_resolver import resolve_font_file

            resolved = resolve_font_file(font_name)
            if resolved and os.path.isfile(resolved):
                return resolved
            for fallback_family in ("Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"):
                if fallback_family.lower() != font_name_clean:
                    fb_res = resolve_font_file(fallback_family)
                    if fb_res and os.path.isfile(fb_res):
                        return fb_res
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
    ) -> Tuple[Dict[str, Dict[str, str]], Optional[str]]:
        """Build and cache the font URL map and cache key from a resolved info payload."""
        sub_hash = self._get_source_hash(source)
        cache_key = f"{source}:{sub_hash}"
        if sub_hash and cache_key in self._cached_fonts_map:
            return self._cached_fonts_map[cache_key], cache_key

        font_map: Dict[str, Dict[str, str]] = {}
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
                        entry = {
                            "http_url": http_url,
                            "path": f_path,
                            "mime": mime,
                        }
                        font_map[fn.lower()] = entry
                        font_map[fn] = entry
                        font_map[fn.lower().replace(" ", "")] = entry
                    except Exception as e:
                        print(f"[Pyxis Error indexing font file {f_path}] {e}", flush=True)
        except Exception as e:
            print(f"[Pyxis Error getting preview fonts map] {e}", flush=True)

        if sub_hash and font_map:
            self._cached_fonts_map[cache_key] = font_map
        return font_map, (cache_key if sub_hash else None)

    def get_preview_fonts_map(self, source: str = "base") -> Dict[str, Dict[str, str]]:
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
