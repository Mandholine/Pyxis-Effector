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

"""In-app updater for the compiled release (check, download, verify, stage, swap).

Only the standard library is imported: a copy of this file is also the detached
helper that swaps the folders once the application has exited.
"""

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from urllib.parse import urlparse

RELEASE_REPO = "Mandholine/Pyxis-Effector"  # fixed: the environment cannot redirect updates
USER_AGENT = "PyxisEffector-Updater"
PLATFORMS = ("win64", "linux64", "linux-arm64", "macos-arm64", "macos-x64")
NODES = "PyxisNodes"
LUA = "Pyxis_engine.lua"
WORK = ".pyxis_update"
LOCK = WORK + ".lock"
VERIFIED = "verified"
_VERSION_RE = re.compile(r"v?(\d+(?:\.\d+)*)")


def parse_version(text):
    match = _VERSION_RE.fullmatch(str(text or "").strip())
    if not match:
        return None
    parts = [int(p) for p in match.group(1).split(".")]
    while parts and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def is_newer(latest, current):
    a, b = parse_version(latest), parse_version(current)
    return a is not None and b is not None and a > b


def check_url(url):
    """Allow only HTTPS requests to GitHub hosts."""
    parsed = urlparse(str(url))
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not (
        host in ("github.com", "api.github.com") or host.endswith(".githubusercontent.com")
    ):
        raise ValueError(f"Refusing to download from a non-GitHub HTTPS address: {url}")
    return url


class _GitHubRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open_url(url, timeout=30):
    request = urllib.request.Request(check_url(url), headers={"User-Agent": USER_AGENT})
    return urllib.request.build_opener(_GitHubRedirects).open(request, timeout=timeout)


def extract_release(zip_path, dest):
    """Extract a release zip into ``dest``, restoring permissions and symlinks.

    Every entry must live under PyxisNodes/ and no path or symlink may leave it.
    """
    with zipfile.ZipFile(zip_path) as archive:
        files, links = [], []
        for info in archive.infolist():
            parts = info.filename.rstrip("/").split("/")
            if (
                "\\" in info.filename
                or ":" in info.filename
                or parts[0] != NODES
                or any(p in ("", ".", "..") for p in parts)
            ):
                raise ValueError(f"Unsafe path in archive: {info.filename!r}")
            mode = info.external_attr >> 16 if info.create_system == 3 else 0
            (links if stat.S_ISLNK(mode) else files).append((info, parts, mode))

        link_names = {"/".join(parts).casefold() for _, parts, _ in links}
        for info, parts, _ in files + links:
            if any("/".join(parts[:i]).casefold() in link_names for i in range(1, len(parts))):
                raise ValueError(f"Archive entry goes through a symlink: {info.filename!r}")

        for info, parts, mode in files:
            target = os.path.join(dest, *parts)
            if info.is_dir():
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with archive.open(info) as src, open(target, "xb") as out:
                shutil.copyfileobj(src, out)
            if mode and os.name != "nt":
                os.chmod(target, (mode & 0o777) | 0o600)

        # Links go last, so no file can ever be written through one.
        for info, parts, _ in links:
            target = os.path.join(dest, *parts)
            link_to = archive.read(info).decode("utf-8")
            if os.path.isabs(link_to) or "\\" in link_to or ":" in link_to:
                raise ValueError(f"Unsafe symlink in archive: {info.filename!r}")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            os.symlink(link_to, target)

    root = os.path.realpath(os.path.join(dest, NODES))
    for info, parts, _ in links:
        if not (os.path.realpath(os.path.join(dest, *parts)) + os.sep).startswith(root + os.sep):
            raise ValueError(f"Symlink escapes the application folder: {info.filename!r}")


def _retry(func, *args, timeout=60.0):
    """Windows keeps folders locked for a moment after their processes die."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            return func(*args)
        except OSError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.5)


def lock_install(install_dir):
    """Take the cross-process update lock and return its descriptor; OSError if it is taken.

    Closing it releases the lock, and so does the death of its owner: a leftover file never blocks.
    """
    fd = os.open(os.path.join(install_dir, LOCK), os.O_RDWR | os.O_CREAT, 0o644)
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        raise
    return fd


def apply_update(install_dir, timeout=60.0):
    """Swap the staged release in; on any failure the previous install is restored."""
    stage = os.path.join(install_dir, WORK, "stage")
    new_nodes, new_lua = os.path.join(stage, NODES), os.path.join(stage, LUA)
    nodes, lua = os.path.join(install_dir, NODES), os.path.join(install_dir, LUA)
    old = nodes + ".old"
    verified = os.path.isfile(os.path.join(stage, VERIFIED))
    if not (verified and os.path.isdir(new_nodes) and os.path.isfile(new_lua)):
        raise RuntimeError("The prepared update is incomplete.")
    if os.path.exists(old):
        shutil.rmtree(old)
    _retry(os.rename, nodes, old, timeout=timeout)
    try:
        _retry(os.rename, new_nodes, nodes, timeout=timeout)
        _retry(os.replace, new_lua, lua, timeout=timeout)  # atomic: the old script survives a failure
    except BaseException:
        if os.path.isdir(nodes):
            _retry(os.rename, nodes, new_nodes, timeout=timeout)
        _retry(os.rename, old, nodes, timeout=timeout)
        raise


def wait_for_exit(pid, timeout=120.0):
    """Block until ``pid`` ends. Returns False on timeout."""
    if os.name == "nt":  # os.kill(pid, 0) would terminate the process on Windows
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return True
        try:
            return kernel32.WaitForSingleObject(handle, int(timeout * 1000)) == 0
        finally:
            kernel32.CloseHandle(handle)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.2)
    return False


def dies_with_its_job():
    """True if Windows would kill this process when some job handle closes, maybe mid-swap.

    shortcut: only the innermost job can be queried, so a kill-on-close job further out goes
    unseen; Windows offers no call for it.
    """
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):  # JOBOBJECT_BASIC_LIMIT_INFORMATION
        _fields_ = [("times", ctypes.c_int64 * 2), ("LimitFlags", wintypes.DWORD),
                    ("working_set", ctypes.c_size_t * 2), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("classes", wintypes.DWORD * 2)]

    class Extended(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
    kernel32.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                   wintypes.DWORD, ctypes.c_void_p]
    in_job = wintypes.BOOL()
    if not kernel32.IsProcessInJob(kernel32.GetCurrentProcess(), None, ctypes.byref(in_job)):
        return True
    if not in_job:
        return False
    info = Extended()
    if not kernel32.QueryInformationJobObject(None, 9, ctypes.byref(info), ctypes.sizeof(info), None):
        return True
    return bool(info.basic.LimitFlags & 0x2000)  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE


def helper_main(argv):
    install_dir, pid, result_file, version = argv
    if dies_with_its_job():
        return 2
    os.write(1, b"ready\n")  # the application waits for this before it closes
    error = None
    try:
        if not wait_for_exit(int(pid)):
            raise RuntimeError("Pyxis did not close, so nothing was changed.")
        # Held until this process ends; the application that just exited had it.
        _retry(lock_install, install_dir)
        apply_update(install_dir)
    except Exception as exc:
        error = str(exc)
    with open(result_file, "w", encoding="utf-8") as out:
        json.dump({"ok": error is None, "version": version, "error": error}, out)
    return 0 if error is None else 1


class Updater:
    """State of one update, shared by the API threads."""

    def __init__(self, root_dir, current_version, result_file, opener=_open_url):
        self.root_dir = os.path.abspath(root_dir)
        self.install_dir = os.path.dirname(self.root_dir)
        self.work_dir = os.path.join(self.install_dir, WORK)
        self.current = current_version
        self.result_file = result_file
        self._open = opener
        self._lock = threading.Lock()
        self._state = {"phase": "idle", "progress": 0, "error": None}
        self._thread = None
        self._lock_fd = None  # cross-process lock, held from download to exit

    def _acquire(self):
        try:
            self._lock_fd = lock_install(self.install_dir)
        except OSError as exc:
            raise RuntimeError("Another Pyxis window is already updating.") from exc

    def _release(self):
        fd, self._lock_fd = self._lock_fd, None
        if fd is not None:
            os.close(fd)

    def platform(self):
        """Platform of a compiled install, or None (development checkout: updater off)."""
        try:
            with open(os.path.join(self.root_dir, "BUILD_INFO.json"), encoding="utf-8") as f:
                plat = json.load(f).get("platform")
        except (OSError, ValueError, AttributeError):
            return None
        installed = os.path.basename(self.root_dir) == NODES and os.path.isfile(os.path.join(self.install_dir, LUA))
        return plat if installed and plat in PLATFORMS else None

    def status(self):
        with self._lock:
            return dict(self._state)

    def _set(self, phase, progress=0, error=None):
        with self._lock:
            self._state = {"phase": phase, "progress": progress, "error": error}

    def _consume_result(self):
        """Report what the helper did last time and clean up after it."""
        if not os.path.isfile(self.result_file):
            return None
        try:
            fd = lock_install(self.install_dir)
        except OSError:  # someone else is updating: their files stay, report next time
            return None
        try:
            with open(self.result_file, encoding="utf-8") as f:
                result = json.load(f)
            os.remove(self.result_file)
            shutil.rmtree(self.work_dir, ignore_errors=True)
            # The previous version is only dropped once the new one has booted far enough to ask.
            if result.get("ok") and result.get("version") == self.current:
                shutil.rmtree(self.root_dir + ".old", ignore_errors=True)
            return result
        except (OSError, ValueError):
            return None
        finally:
            os.close(fd)

    def _latest_release(self):
        with self._open(f"https://api.github.com/repos/{RELEASE_REPO}/releases/latest", timeout=10) as response:
            release = json.load(response)
        tag = str(release.get("tag_name") or "")
        if parse_version(tag) is None:
            raise ValueError("The latest release has no usable version tag.")
        version = tag.lstrip("v")
        zip_name = f"PyxisEffector-v{version}-{self.platform()}.zip"
        assets = {a.get("name"): a for a in release.get("assets") or []}
        return {
            "version": version,
            "notes_url": f"https://github.com/{RELEASE_REPO}/releases/tag/{tag}",
            "zip_name": zip_name,
            "zip": assets.get(zip_name),
            "sha": assets.get(zip_name + ".sha256"),
            "lua": assets.get(LUA),
        }

    def check(self):
        info = {"enabled": self.platform() is not None, "available": False, "current": self.current,
                "latest": None, "notes_url": None, "last_result": None, "error": None}
        if not info["enabled"]:
            return info
        info["last_result"] = self._consume_result()
        try:
            release = self._latest_release()
        except Exception as exc:
            info["error"] = str(exc)
            return info
        info["latest"] = release["version"]
        info["notes_url"] = release["notes_url"]
        info["available"] = bool(release["zip"] and release["sha"] and release["lua"]) and is_newer(
            release["version"], self.current
        )
        return info

    def _require_writable(self):
        """Fail before touching anything if the install cannot be replaced."""
        if os.path.islink(self.root_dir):
            raise PermissionError("PyxisNodes is a symlink; update it manually.")
        try:
            with tempfile.TemporaryFile(dir=self.install_dir):
                pass
            with open(os.path.join(self.install_dir, LUA), "ab"):
                pass
        except OSError as exc:
            raise PermissionError(f"The installation folder is not writable: {self.install_dir}") from exc

    def start_download(self):
        with self._lock:
            if self._state["phase"] in ("downloading", "extracting", "ready", "installing"):
                return dict(self._state)
            self._state = {"phase": "downloading", "progress": 0, "error": None}
            self._thread = threading.Thread(target=self._prepare, name="pyxis-update", daemon=True)
        self._thread.start()
        return self.status()

    def _download(self, asset, target, progress=False):
        url = asset["browser_download_url"]
        if not url.startswith(f"https://github.com/{RELEASE_REPO}/releases/download/"):
            raise ValueError(f"Unexpected download address: {url}")
        digest, done = hashlib.sha256(), 0
        with self._open(url) as response, open(target, "wb") as out:
            total = int(response.headers.get("Content-Length") or asset.get("size") or 0)
            while True:
                chunk = response.read(262144)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if progress and total:
                    self._set("downloading", min(100, done * 100 // total))
        return digest.hexdigest()

    def _prepare(self):
        try:
            if self.platform() is None:
                raise RuntimeError("Updates are only available in the compiled application.")
            self._require_writable()
            release = self._latest_release()
            version = release["version"]
            if not is_newer(version, self.current):
                raise RuntimeError("There is no newer version.")
            if not (release["zip"] and release["sha"] and release["lua"]):
                raise RuntimeError("The release does not have every file for this platform yet.")
            lua_digest = re.fullmatch(r"sha256:([0-9a-fA-F]{64})", str(release["lua"].get("digest") or ""))
            if not lua_digest:
                raise ValueError(f"GitHub gave no checksum for {LUA}; update aborted.")

            self._acquire()
            shutil.rmtree(self.work_dir, ignore_errors=True)
            stage = os.path.join(self.work_dir, "stage")
            os.makedirs(stage)
            sha_file = os.path.join(self.work_dir, "zip.sha256")
            self._download(release["sha"], sha_file)
            with open(sha_file, encoding="utf-8") as f:
                expected = (f.read().split() or [""])[0].lower()
            zip_path = os.path.join(self.work_dir, "release.zip")
            if self._download(release["zip"], zip_path, progress=True) != expected:
                raise ValueError(f"Checksum mismatch for {release['zip_name']}; update aborted.")
            lua_path = os.path.join(stage, LUA)
            if self._download(release["lua"], lua_path) != lua_digest.group(1).lower():
                raise ValueError(f"Checksum mismatch for {LUA}; update aborted.")

            self._set("extracting", 100)
            extract_release(zip_path, stage)
            os.remove(zip_path)
            self._verify_stage(stage, version)
            with open(os.path.join(stage, VERIFIED), "w", encoding="utf-8") as f:
                f.write(version)
            self._set("ready", 100)
        except Exception as exc:
            if self._lock_fd is not None:  # otherwise the work folder belongs to someone else
                shutil.rmtree(self.work_dir, ignore_errors=True)
                self._release()
            self._set("error", error=str(exc))

    def _verify_stage(self, stage, version):
        """Script and application derive the auth token from their version: both must match."""
        def read(*parts):
            with open(os.path.join(stage, *parts), encoding="utf-8") as f:
                return f.read()

        quoted = re.escape(version)
        if not (
            re.search(rf'^script_version\s*=\s*"{quoted}"', read(LUA), re.M)
            and re.search(rf'^PYXIS_VERSION\s*=\s*"{quoted}"', read(NODES, "src", "version.py"), re.M)
            and json.loads(read(NODES, "BUILD_INFO.json")).get("platform") == self.platform()
            and os.path.isfile(os.path.join(stage, NODES, "main.py"))
        ):
            raise ValueError("The downloaded package does not match the announced version.")

    def _helper_command(self):
        """Copy an interpreter and this file outside the folder that gets renamed."""
        helper = os.path.join(self.work_dir, "helper")
        shutil.rmtree(helper, ignore_errors=True)
        bundled = os.path.join(self.root_dir, "python")
        if os.path.isdir(bundled):
            python_dir = os.path.join(helper, "python")
            shutil.copytree(bundled, python_dir, symlinks=True,
                            ignore=shutil.ignore_patterns("site-packages", "__pycache__"))
            if os.name == "nt":
                python = os.path.join(python_dir, "pythonw.exe")
            else:
                python = os.path.join(python_dir, "bin", "python3")
        elif not os.path.abspath(sys.executable).startswith(self.root_dir + os.sep):
            os.makedirs(helper)
            python = sys.executable
        else:
            raise RuntimeError("No interpreter available to finish the update.")
        script = os.path.join(helper, "apply_update.py")
        shutil.copyfile(os.path.abspath(__file__), script)
        return [python, "-I", "-B", script]

    def install(self, app_pid):
        """Launch the detached helper. The caller must exit the application afterwards."""
        with self._lock:
            if self._state["phase"] != "ready":
                raise RuntimeError("No update is ready to install.")
            self._state = {"phase": "installing", "progress": 100, "error": None}
        try:
            self._require_writable()
            command = self._helper_command() + [
                self.install_dir, str(app_pid), self.result_file, self._staged_version()
            ]
            options = {"cwd": self.install_dir, "stdin": subprocess.DEVNULL,
                       "stdout": subprocess.PIPE, "stderr": subprocess.DEVNULL}
            if os.name == "nt":
                # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_BREAKAWAY_FROM_JOB:
                # without breaking away, the app's kill-on-close job would take the helper with it.
                flags = 0x00000008 | 0x00000200
                try:
                    process = subprocess.Popen(command, creationflags=flags | 0x01000000, **options)
                except PermissionError:
                    # A job that is not ours forbids breaking away; the helper checks if that is safe.
                    process = subprocess.Popen(command, creationflags=flags, **options)
            else:
                process = subprocess.Popen(command, start_new_session=True, **options)
            with process.stdout:
                ready = process.stdout.readline().strip() == b"ready"
            if not ready:
                if process.wait(timeout=30) == 2:
                    raise RuntimeError("Windows would close the updater along with another program, so "
                                       "nothing was changed. Please install the new version manually.")
                raise RuntimeError("The update helper could not start; nothing was changed.")
            return process
        except Exception as exc:
            self._release()
            self._set("error", error=str(exc))
            raise

    def _staged_version(self):
        with open(os.path.join(self.work_dir, "stage", NODES, "src", "version.py"), encoding="utf-8") as f:
            return re.search(r'^PYXIS_VERSION\s*=\s*"([^"]+)"', f.read(), re.M).group(1)


if __name__ == "__main__":
    sys.exit(helper_main(sys.argv[1:]))
