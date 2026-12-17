"""On-demand external media tools (FFmpeg) availability and download service."""

from typing import Any, Dict, Optional


class MediaToolsService:
    """Service wrapping FFmpeg availability checks and asynchronous downloads."""

    def __init__(self, downloader: Optional[Any] = None) -> None:
        """Initialize the media tools service with an optional downloader module override."""
        self._downloader = downloader

    def _get_downloader(self) -> Any:
        """Return the injected or imported ffmpeg_downloader module."""
        if self._downloader is not None:
            return self._downloader
        from infrastructure import ffmpeg_downloader
        return ffmpeg_downloader

    def check_ffmpeg_status(self) -> Dict[str, Any]:
        """Check whether FFmpeg is available on the local machine."""
        try:
            return self._get_downloader().check_ffmpeg_availability()
        except Exception as exc:
            return {"available": False, "error": str(exc)}

    def start_ffmpeg_download(self) -> Dict[str, Any]:
        """Trigger asynchronous download and SHA-256 verification of native FFmpeg."""
        try:
            self._get_downloader().start_download()
            return {"success": True}
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def get_ffmpeg_download_progress(self) -> Dict[str, Any]:
        """Retrieve real-time download and extraction progress for FFmpeg."""
        try:
            return self._get_downloader().get_download_state()
        except Exception as exc:
            return {"status": "error", "error": str(exc), "progress": 0}
