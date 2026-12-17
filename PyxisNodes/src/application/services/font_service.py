# -*- coding: utf-8 -*-
"""Preview font resolution and Windows GDI font extraction."""

import os
import sys
import traceback
from paths import get_user_data_dir


class FontServiceMixin:
    """Preview font resolution and Windows GDI font extraction."""

    def _extract_font_data_from_gdi(self, font_name: str):
        """Extracts raw binary font data directly from Windows GDI device context memory.

        Invokes native Win32 GDI calls (CreateFontW, SelectObject, GetTextFaceW, and GetFontData)
        to extract the uncompressed font table stream (.ttf, .otf, or .ttc container) without
        requiring file system access or administrative privileges. Discards system fallback fonts
        (such as System or Arial) if they do not match the requested typeface name.

        Args:
            font_name (str): Family or typeface name requested in the ASS style definition.

        Returns:
            tuple[bytes, str] | None: A tuple comprising (font_bytes, selected_face) upon
            successful extraction, or None if extraction fails or resolves to an unwanted fallback.
        """
        if not font_name:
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
                        print(f"[Pyxis Font GDI] GDI selected fallback '{selected_face}' for '{font_name}' (discarded)", flush=True)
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
                    print(f"[Pyxis Font GDI] SUCCESS! Extracted {read_b} bytes directly from Windows GDI for '{font_name}' (Face: '{selected_face}')", flush=True)
                    return font_bytes, selected_face
            finally:
                user32.ReleaseDC(None, hdc)
        except Exception as e:
            print(f"[Pyxis Font GDI Error] {e}", flush=True)
        return None

    def _find_font_file(self, font_name: str):
        """Locates the physical font file path on the host system or extracts it into cache.

        Executes a multi-tier resolution strategy with in-memory memoisation:
        1. In-memory dictionary cache lookup (`_font_file_cache`).
        2. Direct Windows GDI binary extraction cached into `%APPDATA%/PyxisNodes/fonts/`.
        3. Windows Registry scan across HKCU and HKLM font registries.
        4. Directory scanning across system Fonts, LocalAppData, FontBase, and application dirs.
        5. Direct filename matching and fuzzy case-insensitive directory listing.
        6. Ultimate fallback to standard Arial font if resolution fails.

        Args:
            font_name (str): The font family name to discover on the host machine.

        Returns:
            str | None: Absolute path to the resolved .ttf/.otf/.ttc file, or None if unavailable.
        """
        if not font_name:
            print("[Pyxis Font] _find_font_file called with empty name", flush=True)
            return None

        if not hasattr(self, "_font_file_cache"):
            self._font_file_cache = {}

        font_name_clean = str(font_name).strip().lower()
        if font_name_clean in self._font_file_cache:
            cached_fp = self._font_file_cache[font_name_clean]
            if cached_fp and os.path.isfile(cached_fp):
                return cached_fp

        res_path = self._resolve_font_file_uncached(font_name, font_name_clean)
        if res_path and os.path.isfile(res_path):
            self._font_file_cache[font_name_clean] = res_path
        return res_path

    def _resolve_font_file_uncached(self, font_name: str, font_name_clean: str):
        """Internal uncached resolution routine for host machine font discovery."""
        candidates_from_reg = []
        if sys.platform == "win32":
            gdi_res = self._extract_font_data_from_gdi(font_name)
            if gdi_res:
                raw_bytes, _ = gdi_res
                ext = ".otf" if raw_bytes[:4] == b"OTTO" else ".ttf"
                cache_dir = os.path.join(get_user_data_dir(), "fonts")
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
                            clean_reg = reg_name.split('(')[0].strip().lower()
                            if clean_reg == font_name_clean:
                                candidates_from_reg.insert(0, reg_val)
                            elif font_name_clean in clean_reg:
                                candidates_from_reg.append(reg_val)
                        winreg.CloseKey(key)
                    except Exception:
                        pass
            except Exception:
                pass

            win_font_dirs = [
                os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
                os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Microsoft\Windows\Fonts"),
                os.path.join(get_user_data_dir(), "fonts"),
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
            from font_resolver import resolve_font_file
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

    def _resolve_preview_fonts_from_info(self, info, source="base"):
        """Builds and caches the font URL map and its cache key from a resolved info dict."""
        if not hasattr(self, "_cached_fonts_map"):
            self._cached_fonts_map = {}

        sub_hash = getattr(self, '_aegisub_temp_hash', None) if source == "aegisub" else getattr(self, '_preview_base_hash', None)
        cache_key = f"{source}:{sub_hash}"
        if sub_hash and cache_key in self._cached_fonts_map:
            return self._cached_fonts_map[cache_key], cache_key

        font_map = {}
        try:
            styles = (info or {}).get("styles", {}) or {}
            requested_fonts = set()
            for s in styles.values():
                if isinstance(s, dict):
                    fn = s.get("Fontname") or s.get("fontname")
                    if fn:
                        requested_fonts.add(str(fn).strip())

            primary_fn = str((info or {}).get("font_name") or "Arial").strip()
            if primary_fn:
                requested_fonts.add(primary_fn)
            if not requested_fonts:
                requested_fonts.add("Arial")

            ext_mimes = {
                ".otf": "font/otf",
                ".ttc": "font/collection",
                ".woff": "font/woff",
                ".woff2": "font/woff2",
            }
            for fn in requested_fonts:
                f_path = self._find_font_file(fn)
                if f_path and os.path.exists(f_path):
                    ext = os.path.splitext(f_path)[1].lower()
                    mime = ext_mimes.get(ext, "font/ttf")
                    try:
                        mtime_ms = int(os.path.getmtime(f_path) * 1000)
                        http_url = self._build_media_file_url(f_path, timestamp=mtime_ms)
                        entry = {
                            "http_url": http_url,
                            "path": f_path,
                            "mime": mime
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

    def get_preview_fonts_map(self, source="base"):
        """Compiles lightweight HTTP font asset descriptors for preview subtitles.

        Inspects ASS style definitions and active lines for the chosen source, locates the
        corresponding binary font files, and returns local daemon HTTP streaming URLs for
        asynchronous consumption by the JASSUB WebWorker without Base64 IPC overhead.

        Args:
            source (str): Source context identifier ('base' for preview_base.ass or 'aegisub').

        Returns:
            dict[str, dict[str, str]]: Dictionary mapping font family names (including lowercase
            and whitespace-stripped keys) to metadata dictionaries containing 'http_url',
            'path', and 'mime'.
        """
        sub_hash = getattr(self, '_aegisub_temp_hash', None) if source == "aegisub" else getattr(self, '_preview_base_hash', None)
        cache_key = f"{source}:{sub_hash}"
        if hasattr(self, "_cached_fonts_map") and sub_hash and cache_key in self._cached_fonts_map:
            return self._cached_fonts_map[cache_key]
        try:
            info = self.get_preview_info(source=source)
            font_map, _ = self._resolve_preview_fonts_from_info(info, source=source)
            return font_map
        except Exception as e:
            print(f"[Pyxis Error getting preview fonts map] {e}", flush=True)
        return {}

