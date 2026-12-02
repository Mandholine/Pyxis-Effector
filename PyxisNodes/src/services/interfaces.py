"""Abstract port interfaces separating application services from OS and UI shells."""

from typing import Any, Optional, Protocol, Sequence, runtime_checkable


@runtime_checkable
class IEventSink(Protocol):
    """Port for pushing backend events toward the active frontend transport."""

    def emit(self, event_name: str, payload: Any = None) -> None:
        """Emit a typed event with an optional JSON-serializable payload."""
        ...


class NullEventSink:
    """Default no-op IEventSink implementation used in headless or test contexts."""

    def emit(self, event_name: str, payload: Any = None) -> None:
        """Discard emitted events without side effects."""
        return None


@runtime_checkable
class IDialogProvider(Protocol):
    """Port for native OS file selection and save dialogs."""

    def open_file(
        self,
        title: str = "",
        file_types: Optional[Sequence[str]] = None,
        initial_dir: Optional[str] = None,
    ) -> Optional[str]:
        """Prompt the user to select an existing file path, or None if cancelled."""
        ...

    def save_file(
        self,
        title: str = "",
        default_filename: str = "",
        file_types: Optional[Sequence[str]] = None,
        initial_dir: Optional[str] = None,
    ) -> Optional[str]:
        """Prompt the user to choose a destination file path, or None if cancelled."""
        ...


@runtime_checkable
class IOsShell(Protocol):
    """Port for OS-level shell actions outside the application data domain."""

    def open_external_url(self, url: str) -> bool:
        """Open a validated external URL in the default system browser."""
        ...

    def hide_window(self) -> None:
        """Hide the application window without terminating a daemon session."""
        ...

    def close_window(self) -> None:
        """Close the application window."""
        ...
