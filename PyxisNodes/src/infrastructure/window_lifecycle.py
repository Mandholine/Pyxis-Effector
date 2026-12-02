# -*- coding: utf-8 -*-
"""OS-specific window icon, Windows Job Object, and process cleanup helpers."""

from __future__ import annotations

import os
import sys
from typing import Optional


def apply_pyxis_window_icon(hwnd: Optional[int] = None) -> None:
    """Set high-resolution and low-resolution window icons on Windows."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32

        try:
            from paths import get_web_path

            ico_path = get_web_path("icon.ico")
            png_path = get_web_path("icon.png")
        except Exception:
            script_dir = os.path.dirname(os.path.abspath(__file__))
            ico_path = os.path.join(script_dir, "..", "..", "web", "icon.ico")
            png_path = os.path.join(script_dir, "..", "..", "web", "icon.png")
            if not os.path.exists(ico_path):
                ico_path = os.path.join(script_dir, "..", "web", "icon.ico")
                png_path = os.path.join(script_dir, "..", "web", "icon.png")
            if os.path.exists(png_path):
                try:
                    from PIL import Image

                    im = Image.open(png_path).convert("RGBA")
                    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
                    resized_list = [im.resize(s, Image.Resampling.LANCZOS) for s in sizes]
                    resized_list[0].save(ico_path, format="ICO", sizes=sizes, append_images=resized_list[1:])
                except Exception:
                    pass

        if not os.path.exists(ico_path):
            return

        if not hwnd:
            kernel32 = ctypes.windll.kernel32
            con_hwnd = kernel32.GetConsoleWindow() if hasattr(kernel32, "GetConsoleWindow") else None
            my_pid = os.getpid()
            WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

            def enum_cb(h, _l):
                nonlocal hwnd
                if con_hwnd and h == con_hwnd:
                    return True
                cls_buff = ctypes.create_unicode_buffer(64)
                user32.GetClassNameW(h, cls_buff, 64)
                if cls_buff.value == "ConsoleWindowClass":
                    return True
                lp = ctypes.c_ulong()
                user32.GetWindowThreadProcessId(h, ctypes.byref(lp))
                if lp.value == my_pid:
                    length = user32.GetWindowTextLengthW(h)
                    if length > 0:
                        buff = ctypes.create_unicode_buffer(length + 1)
                        user32.GetWindowTextW(h, buff, length + 1)
                        if "Pyxis Node Engine" in buff.value:
                            hwnd = h
                            return False
                return True

            user32.EnumWindows(WNDENUMPROC(enum_cb), 0)

        if hwnd:
            WM_SETICON = 0x0080
            ICON_SMALL = 0
            ICON_BIG = 1
            LR_LOADFROMFILE = 0x0010
            IMAGE_ICON = 1

            user32.LoadImageW.argtypes = [
                wintypes.HINSTANCE,
                wintypes.LPCWSTR,
                wintypes.UINT,
                ctypes.c_int,
                ctypes.c_int,
                wintypes.UINT,
            ]
            user32.LoadImageW.restype = wintypes.HANDLE

            sm_cx = user32.GetSystemMetrics(49) or 16
            sm_cy = user32.GetSystemMetrics(50) or 16
            big_cx = user32.GetSystemMetrics(11) or 32
            big_cy = user32.GetSystemMetrics(12) or 32

            h_icon_big = user32.LoadImageW(None, ico_path, IMAGE_ICON, big_cx, big_cy, LR_LOADFROMFILE)
            h_icon_small = user32.LoadImageW(None, ico_path, IMAGE_ICON, sm_cx, sm_cy, LR_LOADFROMFILE)

            if h_icon_big:
                user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, h_icon_big)
            if h_icon_small:
                user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, h_icon_small)
    except Exception as e:
        print(f"[Pyxis Apply Icon Error] {e}", flush=True)


def setup_windows_job_object() -> Optional[int]:
    """Bind the Python process to a Windows Job Object with kill-on-close policy."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_uint64),
                ("WriteOperationCount", ctypes.c_uint64),
                ("OtherOperationCount", ctypes.c_uint64),
                ("ReadTransferCount", ctypes.c_uint64),
                ("WriteTransferCount", ctypes.c_uint64),
                ("OtherTransferCount", ctypes.c_uint64),
            ]

        class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
        JobObjectExtendedLimitInformation = 9

        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return None

        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE

        ok = kernel32.SetInformationJobObject(
            job,
            JobObjectExtendedLimitInformation,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if ok:
            h_proc = kernel32.OpenProcess(0x1F0FFF, False, os.getpid())
            if h_proc:
                kernel32.AssignProcessToJobObject(job, h_proc)
                kernel32.CloseHandle(h_proc)
                return job
    except Exception as e:
        print(f"[Pyxis Warning JobObject Setup] {e}", flush=True)
    return None


def cleanup_at_exit() -> None:
    """At-exit handler ensuring all global multiprocessing worker pools are aborted."""
    try:
        from node_engine import abort_global_multiprocessing

        abort_global_multiprocessing()
    except Exception:
        pass
