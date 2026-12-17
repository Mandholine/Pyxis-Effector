"""Desktop OS file dialog implementations conforming to IDialogProvider."""

import re
from typing import Any, Callable, List, Optional, Sequence, Tuple


def _parse_tk_filetypes(file_types: Optional[Sequence[str]]) -> List[Tuple[str, str]]:
    """Convert PyWebView-style file filter strings ('Label (*.ext;*.ext2)') into Tkinter pairs."""
    if not file_types:
        return [("All Files", "*.*")]
    parsed: List[Tuple[str, str]] = []
    for item in file_types:
        text = str(item or "").strip()
        match = re.match(r"^(.*?)\s*\(([^)]+)\)\s*$", text)
        if match:
            label = match.group(1).strip() or "Files"
            patterns = match.group(2).replace(";", " ").strip() or "*.*"
            parsed.append((label, patterns))
        elif text:
            parsed.append((text, "*.*"))
    return parsed or [("All Files", "*.*")]


def _default_window_provider() -> Any:
    import webview

    if getattr(webview, "windows", None):
        return webview.windows[0]
    return None


class PyWebViewDialogProvider:
    """IDialogProvider backed by PyWebView's native create_file_dialog."""

    def __init__(self, window_provider: Optional[Callable[[], Any]] = None) -> None:
        self._window_provider = window_provider or _default_window_provider

    @staticmethod
    def _normalize_result(result: Any) -> Optional[str]:
        if not result:
            return None
        if isinstance(result, (list, tuple)):
            return str(result[0]) if result else None
        return str(result)

    def _get_dialog_flags(self) -> Tuple[Any, Any]:
        import webview

        file_dialog_enum = getattr(webview, "FileDialog", None)
        open_flag = file_dialog_enum.OPEN if file_dialog_enum is not None else getattr(webview, "OPEN_DIALOG", 10)
        save_flag = file_dialog_enum.SAVE if file_dialog_enum is not None else getattr(webview, "SAVE_DIALOG", 30)
        return open_flag, save_flag

    def open_file(
        self,
        title: str = "",
        file_types: Optional[Sequence[str]] = None,
        initial_dir: Optional[str] = None,
    ) -> Optional[str]:
        """Prompt the user to pick an existing file using PyWebView."""
        window = self._window_provider()
        if window is None:
            raise RuntimeError("No PyWebView window available")
        open_flag, _ = self._get_dialog_flags()
        kwargs: dict[str, Any] = {"allow_multiple": False}
        if file_types:
            kwargs["file_types"] = tuple(file_types)
        if initial_dir:
            kwargs["directory"] = initial_dir
        result = window.create_file_dialog(open_flag, **kwargs)
        return self._normalize_result(result)

    def save_file(
        self,
        title: str = "",
        default_filename: str = "",
        file_types: Optional[Sequence[str]] = None,
        initial_dir: Optional[str] = None,
    ) -> Optional[str]:
        """Prompt the user to select a destination path using PyWebView."""
        window = self._window_provider()
        if window is None:
            raise RuntimeError("No PyWebView window available")
        _, save_flag = self._get_dialog_flags()
        kwargs: dict[str, Any] = {}
        if default_filename:
            kwargs["save_filename"] = default_filename
        if file_types:
            kwargs["file_types"] = tuple(file_types)
        if initial_dir:
            kwargs["directory"] = initial_dir
        result = window.create_file_dialog(save_flag, **kwargs)
        return self._normalize_result(result)


class TkinterDialogProvider:
    """IDialogProvider fallback backed by tkinter.filedialog."""

    def open_file(
        self,
        title: str = "",
        file_types: Optional[Sequence[str]] = None,
        initial_dir: Optional[str] = None,
    ) -> Optional[str]:
        """Prompt the user to pick an existing file using Tkinter."""
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass
        try:
            kwargs: dict[str, Any] = {"filetypes": _parse_tk_filetypes(file_types)}
            if title:
                kwargs["title"] = title
            if initial_dir:
                kwargs["initialdir"] = initial_dir
            selected = filedialog.askopenfilename(**kwargs)
            return str(selected) if selected else None
        finally:
            try:
                root.destroy()
            except Exception:
                pass

    def save_file(
        self,
        title: str = "",
        default_filename: str = "",
        file_types: Optional[Sequence[str]] = None,
        initial_dir: Optional[str] = None,
    ) -> Optional[str]:
        """Prompt the user to select a save path using Tkinter."""
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass
        try:
            tk_types = _parse_tk_filetypes(file_types)
            default_ext = ""
            if default_filename and "." in default_filename:
                default_ext = "." + default_filename.rsplit(".", 1)[1]
            kwargs: dict[str, Any] = {"filetypes": tk_types}
            if title:
                kwargs["title"] = title
            if default_filename:
                kwargs["initialfile"] = default_filename
            if default_ext:
                kwargs["defaultextension"] = default_ext
            if initial_dir:
                kwargs["initialdir"] = initial_dir
            selected = filedialog.asksaveasfilename(**kwargs)
            return str(selected) if selected else None
        finally:
            try:
                root.destroy()
            except Exception:
                pass


class CompositeDialogProvider:
    """Tries primary PyWebView dialog provider and falls back to Tkinter on unavailability."""

    def __init__(
        self,
        primary: Optional[PyWebViewDialogProvider] = None,
        fallback: Optional[TkinterDialogProvider] = None,
    ) -> None:
        self._primary = primary if primary is not None else PyWebViewDialogProvider()
        self._fallback = fallback if fallback is not None else TkinterDialogProvider()

    def open_file(
        self,
        title: str = "",
        file_types: Optional[Sequence[str]] = None,
        initial_dir: Optional[str] = None,
    ) -> Optional[str]:
        """Open file picker via primary provider, falling back to secondary when unavailable."""
        try:
            return self._primary.open_file(title=title, file_types=file_types, initial_dir=initial_dir)
        except Exception:
            try:
                return self._fallback.open_file(title=title, file_types=file_types, initial_dir=initial_dir)
            except Exception:
                return None

    def save_file(
        self,
        title: str = "",
        default_filename: str = "",
        file_types: Optional[Sequence[str]] = None,
        initial_dir: Optional[str] = None,
    ) -> Optional[str]:
        """Save file picker via primary provider, falling back to secondary when unavailable."""
        try:
            return self._primary.save_file(
                title=title,
                default_filename=default_filename,
                file_types=file_types,
                initial_dir=initial_dir,
            )
        except Exception:
            try:
                return self._fallback.save_file(
                    title=title,
                    default_filename=default_filename,
                    file_types=file_types,
                    initial_dir=initial_dir,
                )
            except Exception:
                return None
