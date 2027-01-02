"""Windows-only Win32, WinForms, Job Object, and WebView2 zoom hooks."""

import os
import sys
from typing import Any, Callable, Dict, Optional

from services.config_service import _UI_ZOOM_DEFAULT


def apply_app_user_model_id(app_id: str) -> bool:
    """Register the explicit Windows AppUserModelID for taskbar grouping."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        return True
    except Exception:
        return False


def disable_windows_power_throttling() -> bool:
    """Opt out of Windows Power Throttling (EcoQoS) and ensure NORMAL_PRIORITY_CLASS."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        h_proc = kernel32.GetCurrentProcess()

        normal_priority_class = 0x00000020
        try:
            kernel32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
            kernel32.SetPriorityClass.restype = wintypes.BOOL
            kernel32.SetPriorityClass(h_proc, normal_priority_class)
        except Exception:
            pass

        if not hasattr(kernel32, "SetProcessInformation"):
            return True

        class PROCESS_POWER_THROTTLING_STATE(ctypes.Structure):
            _fields_ = [
                ("Version", wintypes.DWORD),
                ("ControlMask", wintypes.DWORD),
                ("StateMask", wintypes.DWORD),
            ]

        process_power_throttling = 4
        current_version = 1
        execution_speed = 0x1
        ignore_timer_resolution = 0x4

        kernel32.SetProcessInformation.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        kernel32.SetProcessInformation.restype = wintypes.BOOL

        # Prefer disabling both execution-speed throttling and timer-resolution throttling (Win11+).
        # Fall back to execution-speed only on older Windows 10 builds that reject 0x4.
        for control_mask in (execution_speed | ignore_timer_resolution, execution_speed):
            state = PROCESS_POWER_THROTTLING_STATE(
                Version=current_version,
                ControlMask=control_mask,
                StateMask=0,
            )
            if kernel32.SetProcessInformation(
                h_proc,
                process_power_throttling,
                ctypes.byref(state),
                ctypes.sizeof(state),
            ):
                return True
        return False
    except Exception:
        return False


def suppress_multiprocessing_spawn_cursor() -> bool:
    """Suppress Windows IDC_APPSTARTING cursor when multiprocessing spawns pythonw.exe workers."""
    if sys.platform != "win32":
        return False
    try:
        import subprocess
        import multiprocessing.popen_spawn_win32 as popen_win32

        real_winapi = getattr(popen_win32, "_winapi", None)
        if real_winapi is None or getattr(real_winapi, "_pyxis_no_feedback_proxy", False):
            return True

        startf_forceofffeedback = 0x00000080

        class _NoFeedbackWinApiProxy:
            _pyxis_no_feedback_proxy = True

            def __getattr__(self, name: str) -> Any:
                return getattr(real_winapi, name)

            def CreateProcess(
                self,
                application_name: Any,
                command_line: Any,
                proc_attrs: Any,
                thread_attrs: Any,
                inherit_handles: Any,
                creation_flags: Any,
                env_mapping: Any,
                current_directory: Any,
                startup_info: Any,
            ) -> Any:
                if startup_info is None:
                    startup_info = subprocess.STARTUPINFO(dwFlags=startf_forceofffeedback)
                elif hasattr(startup_info, "dwFlags"):
                    startup_info.dwFlags = int(startup_info.dwFlags or 0) | startf_forceofffeedback
                return real_winapi.CreateProcess(
                    application_name,
                    command_line,
                    proc_attrs,
                    thread_attrs,
                    inherit_handles,
                    creation_flags,
                    env_mapping,
                    current_directory,
                    startup_info,
                )

        popen_win32._winapi = _NoFeedbackWinApiProxy()
        return True
    except Exception:
        return False


def _resolve_icon_paths(script_dir: Optional[str] = None) -> tuple[str, str]:
    try:
        from infrastructure.paths import get_ui_path

        return get_ui_path("icon.ico"), get_ui_path("icon.png")
    except Exception:
        base_dir = script_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        ico_path = os.path.join(base_dir, "..", "ui", "icon.ico")
        png_path = os.path.join(base_dir, "..", "ui", "icon.png")
        if not os.path.exists(ico_path):
            ico_path = os.path.join(base_dir, "ui", "icon.ico")
            png_path = os.path.join(base_dir, "ui", "icon.png")
        return ico_path, png_path


def apply_pyxis_window_icon(hwnd: Optional[int] = None, script_dir: Optional[str] = None) -> bool:
    """Set big and small Win32 WM_SETICON window icons on Windows."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        ico_path, png_path = _resolve_icon_paths(script_dir=script_dir)
        if not os.path.exists(ico_path) and os.path.exists(png_path):
            try:
                from PIL import Image

                im = Image.open(png_path).convert("RGBA")
                sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
                resized_list = [im.resize(s, Image.Resampling.LANCZOS) for s in sizes]
                resized_list[0].save(ico_path, format="ICO", sizes=sizes, append_images=resized_list[1:])
            except Exception:
                pass

        if not os.path.exists(ico_path):
            return False

        if not hwnd:
            kernel32 = ctypes.windll.kernel32
            con_hwnd = kernel32.GetConsoleWindow() if hasattr(kernel32, "GetConsoleWindow") else None
            my_pid = os.getpid()
            wndenumproc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

            def _enum_cb(h: int, _lparam: int) -> bool:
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

            user32.EnumWindows(wndenumproc(_enum_cb), 0)

        if hwnd:
            wm_seticon = 0x0080
            icon_small = 0
            icon_big = 1
            lr_loadfromfile = 0x0010
            image_icon = 1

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

            h_icon_big = user32.LoadImageW(None, ico_path, image_icon, big_cx, big_cy, lr_loadfromfile)
            h_icon_small = user32.LoadImageW(None, ico_path, image_icon, sm_cx, sm_cy, lr_loadfromfile)

            if h_icon_big:
                prev_big = user32.SendMessageW(hwnd, wm_seticon, icon_big, h_icon_big)
                if prev_big and prev_big != h_icon_big:
                    user32.DestroyIcon(prev_big)
            if h_icon_small:
                prev_small = user32.SendMessageW(hwnd, wm_seticon, icon_small, h_icon_small)
                if prev_small and prev_small != h_icon_small:
                    user32.DestroyIcon(prev_small)
            return True
    except Exception as e:
        print(f"[Pyxis Apply Icon Error] {e}", flush=True)
    return False


def set_winforms_window_icon(window: Any, script_dir: Optional[str] = None) -> bool:
    """Assign the application System.Drawing.Icon directly on the WinForms Form handle."""
    if sys.platform != "win32" or window is None:
        return False
    try:
        ico_path, _ = _resolve_icon_paths(script_dir=script_dir)
        if os.path.exists(ico_path) and hasattr(window, "native") and window.native:
            import importlib

            clr = importlib.import_module("clr")
            clr.AddReference("System.Drawing")
            sys_drawing = importlib.import_module("System.Drawing")
            window.native.Icon = getattr(sys_drawing, "Icon")(ico_path)
            return True
    except Exception:
        pass
    return False


def setup_windows_job_object() -> Optional[int]:
    """Bind the process to a Windows Job Object with kill-on-close semantics."""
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

        job_object_limit_kill_on_job_close = 0x2000
        job_object_limit_breakaway_ok = 0x0800  # lets the update helper outlive the app
        job_object_extended_limit_information = 9

        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return None

        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = job_object_limit_kill_on_job_close | job_object_limit_breakaway_ok

        ok = kernel32.SetInformationJobObject(
            job,
            job_object_extended_limit_information,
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


def get_win32_window_state(window: Any) -> Optional[Dict[str, Any]]:
    """Query Win32 window bounds and maximized flag for persistence on close."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        con_hwnd = kernel32.GetConsoleWindow() if hasattr(kernel32, "GetConsoleWindow") else None
        my_pid = os.getpid()
        found_hwnd = None
        wndenumproc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        win_title = getattr(window, "title", None)

        def _enum_cb(h: int, _lparam: int) -> bool:
            nonlocal found_hwnd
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
                    if (
                        buff.value == win_title
                        or (win_title and str(win_title) in buff.value)
                        or "Pyxis Node Engine" in buff.value
                    ):
                        found_hwnd = h
                        return False
            return True

        user32.EnumWindows(wndenumproc(_enum_cb), 0)
        if not found_hwnd and win_title:
            found_hwnd = user32.FindWindowW(None, str(win_title))

        if found_hwnd:
            is_maximized = bool(user32.IsZoomed(found_hwnd))
            rect = wintypes.RECT()
            user32.GetWindowRect(found_hwnd, ctypes.byref(rect))
            return {
                "maximized": is_maximized,
                "width": rect.right - rect.left,
                "height": rect.bottom - rect.top,
                "x": rect.left,
                "y": rect.top,
            }
    except Exception as e:
        print(f"[Pyxis Window State Save Error] {e}", flush=True)
    return None


class Win32ZoomGuard:
    """Manages WebView2 zoom persistence and blocks involuntary pinch/Ctrl zoom changes on Windows."""

    def __init__(self, zoom_provider: Optional[Callable[[], float]] = None) -> None:
        self._zoom_provider = zoom_provider or (lambda: _UI_ZOOM_DEFAULT)
        self.suppress_zoom_events: bool = False
        self.zoom_guard_attached: bool = False

    def _current_target_zoom(self) -> float:
        try:
            return float(self._zoom_provider())
        except Exception:
            return _UI_ZOOM_DEFAULT

    def run_on_winforms_ui(self, window: Any, fn: Callable[[], Any]) -> bool:
        """Execute a callable safely on the WinForms STA UI thread when running on Windows."""
        if sys.platform != "win32" or window is None:
            return False
        form = getattr(window, "native", None)
        if not form:
            return False
        try:
            if getattr(form, "IsDisposed", False):
                return False
            if getattr(form, "InvokeRequired", False):
                import clr  # noqa: F401
                import System

                form.Invoke(System.Action(fn))
            else:
                fn()
            return True
        except Exception as e:
            print(f"[Pyxis UI Invoke Warning] {e}", flush=True)
            return False

    def configure_webview2_zoom_controller(
        self,
        wv: Any,
        form: Any = None,
        notify_bounds: bool = False,
        target_zoom: Optional[float] = None,
    ) -> bool:
        """Disable WebView2 built-in zoom gestures and autofill, and synchronize ZoomFactor."""
        core = getattr(wv, "CoreWebView2", None)
        if core is None:
            return False
        try:
            settings = getattr(core, "Settings", None)
            if settings is not None:
                if hasattr(settings, "IsZoomControlEnabled"):
                    settings.IsZoomControlEnabled = False
                if hasattr(settings, "IsPinchZoomEnabled"):
                    settings.IsPinchZoomEnabled = False
                if hasattr(settings, "IsGeneralAutofillEnabled"):
                    settings.IsGeneralAutofillEnabled = False
                if hasattr(settings, "IsPasswordAutosaveEnabled"):
                    settings.IsPasswordAutosaveEnabled = False
        except Exception as e:
            print(f"[Pyxis WebView2 Settings Warning] {e}", flush=True)

        zoom_val = float(target_zoom) if target_zoom is not None else self._current_target_zoom()
        prev_suppress = self.suppress_zoom_events
        self.suppress_zoom_events = True
        try:
            if abs(float(wv.ZoomFactor) - zoom_val) > 1e-4:
                wv.ZoomFactor = zoom_val
            if notify_bounds:
                if form is not None and hasattr(form, "PerformLayout"):
                    form.PerformLayout()
                if hasattr(wv, "PerformLayout"):
                    wv.PerformLayout()
                if hasattr(wv, "Invalidate"):
                    wv.Invalidate()
        except Exception as e:
            print(f"[Pyxis WebView2 ZoomFactor Warning] {e}", flush=True)
        finally:
            self.suppress_zoom_events = prev_suppress
        return True

    def attach(self, window: Any) -> bool:
        """Attach WebView2 zoom event handlers and enforce initial zoom factor."""
        if sys.platform != "win32" or window is None:
            return False

        def _attach() -> None:
            form = getattr(window, "native", None)
            browser = getattr(form, "browser", None) if form else None
            wv = getattr(browser, "webview", None) if browser else None
            if wv is None:
                return

            if not self.zoom_guard_attached:

                def _on_init_completed(_sender: Any, args: Any) -> None:
                    try:
                        if getattr(args, "IsSuccess", True):
                            self.configure_webview2_zoom_controller(wv, form=form, notify_bounds=False)
                    except Exception:
                        pass

                def _on_zoom_factor_changed(_sender: Any, _args: Any) -> None:
                    if self.suppress_zoom_events:
                        return
                    target_zoom = self._current_target_zoom()
                    try:
                        current_zf = float(wv.ZoomFactor)
                    except Exception:
                        return
                    if abs(current_zf - target_zoom) > 1e-4:
                        self.suppress_zoom_events = True
                        try:
                            wv.ZoomFactor = target_zoom
                        except Exception:
                            pass
                        finally:
                            self.suppress_zoom_events = False

                try:
                    wv.CoreWebView2InitializationCompleted += _on_init_completed
                    wv.ZoomFactorChanged += _on_zoom_factor_changed
                    self.zoom_guard_attached = True
                except Exception as e:
                    print(f"[Pyxis WebView2 Zoom Guard Warning] {e}", flush=True)

            self.configure_webview2_zoom_controller(wv, form=form, notify_bounds=False)

        return self.run_on_winforms_ui(window, _attach)

    def apply_zoom(self, window: Any, target_zoom: float, notify_bounds: bool = False) -> bool:
        """Apply UI zoom directly on WebView2 on Windows or via JS evaluation elsewhere."""
        if sys.platform == "win32":
            applied = {"ok": False}

            def _apply_win() -> None:
                form = getattr(window, "native", None) if window else None
                browser = getattr(form, "browser", None) if form else None
                wv = getattr(browser, "webview", None) if browser else None
                if wv is None:
                    return
                applied["ok"] = self.configure_webview2_zoom_controller(
                    wv,
                    form=form,
                    notify_bounds=notify_bounds,
                    target_zoom=target_zoom,
                )

            self.run_on_winforms_ui(window, _apply_win)
            return applied["ok"]

        if window and hasattr(window, "evaluate_js"):
            try:
                window.evaluate_js(
                    f"if (window.__pyxis_apply_ui_zoom) window.__pyxis_apply_ui_zoom({float(target_zoom)});"
                )
                return True
            except Exception:
                return False
        return False
