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

"""Optional macOS CoreText font resolution helper aligned with libass's native backend.

Layer 4A (Infrastructure) module isolated to darwin hosts. Resolves the physical font file
and PostScript name selected by CoreText for a given (family_name, bold, italic) query.
"""

from __future__ import annotations

import ctypes
import os
import sys
from typing import Optional, Tuple

_kCFStringEncodingUTF8 = 0x08000100
_kCFURLPOSIXPathStyle = 0
_kCTFontTraitBold = 1 << 1
_kCTFontTraitItalic = 1 << 0
_kCFNumberFloat64Type = 13


def _cfstr(cf: ctypes.CDLL, text: str) -> ctypes.c_void_p:
    return cf.CFStringCreateWithCString(None, text.encode("utf-8"), _kCFStringEncodingUTF8)


def _cfstr_to_py(cf: ctypes.CDLL, cf_str: ctypes.c_void_p) -> str:
    if not cf_str:
        return ""
    length = cf.CFStringGetLength(cf_str)
    buf_size = cf.CFStringGetMaximumSizeForEncoding(length, _kCFStringEncodingUTF8) + 1
    buf = ctypes.create_string_buffer(buf_size)
    if cf.CFStringGetCString(cf_str, buf, buf_size, _kCFStringEncodingUTF8):
        return buf.value.decode("utf-8", errors="ignore")
    return ""


def _load_frameworks() -> Optional[Tuple[ctypes.CDLL, ctypes.CDLL]]:
    if sys.platform != "darwin":
        return None
    try:
        ct = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreText.framework/CoreText")
        cf = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    except OSError:
        return None

    cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
    cf.CFStringCreateWithCString.restype = ctypes.c_void_p
    cf.CFStringGetLength.argtypes = [ctypes.c_void_p]
    cf.CFStringGetLength.restype = ctypes.c_long
    cf.CFStringGetMaximumSizeForEncoding.argtypes = [ctypes.c_long, ctypes.c_uint32]
    cf.CFStringGetMaximumSizeForEncoding.restype = ctypes.c_long
    cf.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
    cf.CFStringGetCString.restype = ctypes.c_bool
    cf.CFURLCopyFileSystemPath.argtypes = [ctypes.c_void_p, ctypes.c_long]
    cf.CFURLCopyFileSystemPath.restype = ctypes.c_void_p
    cf.CFRelease.argtypes = [ctypes.c_void_p]
    cf.CFRelease.restype = None

    ct.CTFontDescriptorCreateWithNameAndSize.argtypes = [ctypes.c_void_p, ctypes.c_double]
    ct.CTFontDescriptorCreateWithNameAndSize.restype = ctypes.c_void_p
    ct.CTFontCreateWithFontDescriptor.argtypes = [ctypes.c_void_p, ctypes.c_double, ctypes.c_void_p]
    ct.CTFontCreateWithFontDescriptor.restype = ctypes.c_void_p
    ct.CTFontCreateCopyWithSymbolicTraits.argtypes = [
        ctypes.c_void_p,
        ctypes.c_double,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
    ]
    ct.CTFontCreateCopyWithSymbolicTraits.restype = ctypes.c_void_p
    ct.CTFontCopyAttribute.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    ct.CTFontCopyAttribute.restype = ctypes.c_void_p

    return ct, cf


def resolve_coretext_font(
    font_name: str,
    bold: bool = False,
    italic: bool = False,
) -> Optional[Tuple[str, str]]:
    """Queries macOS CoreText for the physical font file path and PostScript name.

    Returns:
        Tuple of (file_path, postscript_name) when resolved on macOS, or None otherwise.
    """
    if sys.platform != "darwin" or not font_name:
        return None

    loaded = _load_frameworks()
    if loaded is None:
        return None
    ct, cf = loaded

    cf_name = None
    desc = None
    base_font = None
    styled_font = None
    url_ref = None
    path_ref = None
    ps_ref = None
    try:
        cf_name = _cfstr(cf, str(font_name))
        if not cf_name:
            return None
        desc = ct.CTFontDescriptorCreateWithNameAndSize(cf_name, 0.0)
        if not desc:
            return None
        base_font = ct.CTFontCreateWithFontDescriptor(desc, 0.0, None)
        if not base_font:
            return None

        desired_traits = 0
        if bold:
            desired_traits |= _kCTFontTraitBold
        if italic:
            desired_traits |= _kCTFontTraitItalic

        active_font = base_font
        if desired_traits:
            styled_font = ct.CTFontCreateCopyWithSymbolicTraits(
                base_font, 0.0, None, desired_traits, desired_traits
            )
            if styled_font:
                active_font = styled_font

        url_attr = ctypes.c_void_p.in_dll(ct, "kCTFontURLAttribute")
        ps_attr = ctypes.c_void_p.in_dll(ct, "kCTFontPostScriptNameAttribute")

        url_ref = ct.CTFontCopyAttribute(active_font, url_attr)
        file_path = ""
        if url_ref:
            path_ref = cf.CFURLCopyFileSystemPath(url_ref, _kCFURLPOSIXPathStyle)
            if path_ref:
                file_path = _cfstr_to_py(cf, path_ref)

        ps_ref = ct.CTFontCopyAttribute(active_font, ps_attr)
        ps_name = _cfstr_to_py(cf, ps_ref) if ps_ref else ""

        if file_path and os.path.isfile(file_path):
            return file_path, ps_name
        return None
    except Exception:
        return None
    finally:
        for ref in (ps_ref, path_ref, url_ref, styled_font, base_font, desc, cf_name):
            if ref:
                try:
                    cf.CFRelease(ref)
                except Exception:
                    pass
