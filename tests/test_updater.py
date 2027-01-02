"""In-app updater: no network, every install is a fake one under tmp_path."""

import hashlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import time
import zipfile

import pytest

from api.flask_app import create_flask_app
from infrastructure import updater
from infrastructure.updater import Updater, extract_release, is_newer

POSIX = pytest.mark.skipif(os.name == "nt", reason="symlinks and POSIX permissions")
REPO = f"https://github.com/{updater.RELEASE_REPO}/releases/download/v2.0.0/"
PLATFORM = "linux64"


def lua(version):
    return f'script_version     = "{version}"\n'


def make_zip(path, entries):
    """entries: name -> (content, unix mode)."""
    with zipfile.ZipFile(path, "w") as archive:
        for name, (content, mode) in entries.items():
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = mode << 16
            archive.writestr(info, content)
    return path


def release_entries(version):
    regular = stat.S_IFREG | 0o644
    return {
        "PyxisNodes/main.py": ("new\n", regular),
        "PyxisNodes/src/version.py": (f'PYXIS_VERSION = "{version}"\n', regular),
        "PyxisNodes/BUILD_INFO.json": (json.dumps({"platform": PLATFORM}), regular),
    }


def make_install(tmp_path):
    install = tmp_path / "autoload"
    nodes = install / "PyxisNodes"
    nodes.mkdir(parents=True)
    (nodes / "BUILD_INFO.json").write_text(json.dumps({"platform": PLATFORM}))
    (nodes / "main.py").write_text("old\n")
    (install / "Pyxis_engine.lua").write_text(lua("1.0.0"))
    return install


def make_stage(install, version="2.0.0"):
    stage = install / ".pyxis_update" / "stage"
    stage.mkdir(parents=True)
    extract_release(make_zip(install / "r.zip", release_entries(version)), str(stage))
    (stage / "Pyxis_engine.lua").write_text(lua(version))
    (stage / updater.VERIFIED).write_text(version)


class Response(io.BytesIO):
    headers = {}


def fake_github(tmp_path, *, version="2.0.0", zip_sha=None, lua_digest="auto", url_base=REPO):
    zip_bytes = make_zip(tmp_path / "release.zip", release_entries(version)).read_bytes()
    zip_name = f"PyxisEffector-v{version}-{PLATFORM}.zip"
    files = {
        zip_name: zip_bytes,
        zip_name + ".sha256": f"{zip_sha or hashlib.sha256(zip_bytes).hexdigest()}  {zip_name}\n".encode(),
        "Pyxis_engine.lua": lua(version).encode(),
    }
    assets = [{"name": name, "browser_download_url": url_base + name} for name in files]
    if lua_digest == "auto":
        lua_digest = "sha256:" + hashlib.sha256(files["Pyxis_engine.lua"]).hexdigest()
    assets[-1]["digest"] = lua_digest
    release = json.dumps({"tag_name": "v" + version, "assets": assets}).encode()

    def opener(url, timeout=30):
        return Response(release if url.endswith("/releases/latest") else files[url.rsplit("/", 1)[1]])

    return opener


def make_updater(tmp_path, install, **github):
    return Updater(str(install / "PyxisNodes"), "1.0.0", str(tmp_path / "result.json"),
                   opener=fake_github(tmp_path, **github))


def download(upd):
    upd.start_download()
    upd._thread.join(30)
    return upd.status()


def assert_untouched(install):
    assert (install / "PyxisNodes" / "main.py").read_text() == "old\n"
    assert (install / "Pyxis_engine.lua").read_text() == lua("1.0.0")


def test_versions_compare_numerically():
    assert is_newer("v1.1.10", "1.1.9")
    assert is_newer("1.2", "1.1.9")
    assert not is_newer("1.1.9", "1.1.9")
    assert not is_newer("1.1.0", "1.1")
    assert not is_newer("1.0.9", "1.1.0")
    assert not is_newer("nightly", "1.0.0")


def test_environment_cannot_redirect_updates(tmp_path, monkeypatch):
    monkeypatch.setenv("PYXIS_RELEASE_REPO", "someone/fork")
    upd = make_updater(tmp_path, make_install(tmp_path))
    opener, seen = upd._open, []

    def spy(url, timeout=30):
        seen.append(url)
        return opener(url, timeout)

    upd._open = spy
    assert download(upd)["phase"] == "ready"
    assert len(seen) == 4 and all("/Mandholine/Pyxis-Effector/" in url for url in seen)


def test_only_one_updater_works_on_an_install(tmp_path):
    install = make_install(tmp_path)
    first = make_updater(tmp_path, install)
    assert download(first)["phase"] == "ready"
    second = make_updater(tmp_path, install)
    status = download(second)
    assert status["phase"] == "error" and "already updating" in status["error"]
    # Neither the refused download nor a pending result may delete the other one's files.
    (tmp_path / "result.json").write_text(json.dumps({"ok": False, "version": "2.0.0", "error": "x"}))
    assert second.check()["last_result"] is None
    assert (install / ".pyxis_update" / "stage" / updater.VERIFIED).is_file()
    first._release()
    assert second.check()["last_result"]["error"] == "x"
    assert download(second)["phase"] == "ready"


def test_lock_of_a_dead_process_is_recovered(tmp_path):
    install = make_install(tmp_path)
    code = (f"import sys; sys.path.insert(0, {os.path.dirname(updater.__file__)!r}); import updater; "
            f"updater.lock_install({str(install)!r}); print('locked', flush=True); sys.stdin.read()")
    owner = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        assert owner.stdout.readline().strip() == b"locked"
        assert download(make_updater(tmp_path, install))["phase"] == "error"
    finally:
        owner.kill()
        owner.communicate(timeout=30)
    assert (install / updater.LOCK).is_file()
    assert download(make_updater(tmp_path, install))["phase"] == "ready"


def test_apply_requires_a_verified_stage(tmp_path):
    install = make_install(tmp_path)
    make_stage(install)
    (install / ".pyxis_update" / "stage" / updater.VERIFIED).unlink()
    with pytest.raises(RuntimeError):
        updater.apply_update(str(install))
    assert_untouched(install)


@pytest.mark.parametrize("url", ["http://github.com/a", "https://evil.example/a", "file:///etc/passwd",
                                 "https://github.com.evil.example/a"])
def test_only_https_github_addresses(url):
    with pytest.raises(ValueError):
        updater.check_url(url)
    with pytest.raises(ValueError):
        updater._GitHubRedirects().redirect_request(None, None, 302, "", {}, url)


def test_check_offers_newer_release(tmp_path):
    info = make_updater(tmp_path, make_install(tmp_path)).check()
    assert info["available"] and info["latest"] == "2.0.0"
    assert info["notes_url"].endswith("/releases/tag/v2.0.0")


def test_check_without_network_reports_nothing_available(tmp_path):
    def offline(url, timeout=30):
        raise OSError("no network")

    upd = Updater(str(make_install(tmp_path) / "PyxisNodes"), "1.0.0", str(tmp_path / "r"), opener=offline)
    info = upd.check()
    assert info["enabled"] and not info["available"] and info["error"]


def test_development_checkout_is_disabled(tmp_path):
    install = make_install(tmp_path)
    (install / "PyxisNodes" / "BUILD_INFO.json").unlink()
    upd = make_updater(tmp_path, install)
    assert upd.check()["enabled"] is False
    assert download(upd)["phase"] == "error"
    assert_untouched(install)


def test_download_stages_without_touching_the_install(tmp_path):
    install = make_install(tmp_path)
    upd = make_updater(tmp_path, install)
    assert download(upd)["phase"] == "ready"
    assert (install / ".pyxis_update" / "stage" / "PyxisNodes" / "main.py").read_text() == "new\n"
    assert_untouched(install)


@pytest.mark.parametrize("github", [
    {"zip_sha": "0" * 64},
    {"lua_digest": "sha256:" + "0" * 64},
    {"lua_digest": None},
    {"url_base": "https://github.com/other/repo/releases/download/v2.0.0/"},
])
def test_unverifiable_download_aborts(tmp_path, github):
    install = make_install(tmp_path)
    upd = make_updater(tmp_path, install, **github)
    status = download(upd)
    assert status["phase"] == "error" and status["error"]
    assert not (install / ".pyxis_update").exists()
    with pytest.raises(RuntimeError):
        upd.install(os.getpid())
    assert_untouched(install)


@pytest.mark.parametrize("name", ["../evil", "PyxisNodes/../../evil", "/abs/evil", "other/evil",
                                  "PyxisNodes\\..\\evil", "PyxisNodes/c:evil"])
def test_rejects_paths_outside_the_application(tmp_path, name):
    archive = make_zip(tmp_path / "bad.zip", {name: ("x", stat.S_IFREG | 0o644)})
    with pytest.raises(ValueError):
        extract_release(archive, str(tmp_path / "out" / "stage"))
    assert not list(tmp_path.rglob("evil"))


LINK = stat.S_IFLNK | 0o777


@POSIX
@pytest.mark.parametrize("entries", [
    {"PyxisNodes/link": ("../..", LINK)},
    {"PyxisNodes/link": ("/etc", LINK)},
    # Lexically inside, but resolves outside through the first link.
    {"PyxisNodes/a": (".", LINK), "PyxisNodes/b": ("a/..", LINK)},
    {"PyxisNodes/d": (".", LINK), "PyxisNodes/d/evil": ("x", stat.S_IFREG | 0o644)},
    {"PyxisNodes/d": (".", LINK), "PyxisNodes/D/evil": ("..", LINK)},
])
def test_rejects_escaping_symlinks(tmp_path, entries):
    with pytest.raises(ValueError):
        extract_release(make_zip(tmp_path / "bad.zip", entries), str(tmp_path / "stage"))


@POSIX
def test_restores_permissions_and_symlinks(tmp_path):
    archive = make_zip(tmp_path / "ok.zip", {
        "PyxisNodes/bin/tool": ("#!/bin/sh\n", stat.S_IFREG | 0o755),
        "PyxisNodes/bin/alias": ("tool", LINK),
    })
    extract_release(archive, str(tmp_path / "stage"))
    bin_dir = tmp_path / "stage" / "PyxisNodes" / "bin"
    assert stat.S_IMODE((bin_dir / "tool").stat().st_mode) == 0o755
    assert os.readlink(bin_dir / "alias") == "tool"


def test_apply_swaps_both_and_keeps_the_previous_version(tmp_path):
    install = make_install(tmp_path)
    make_stage(install)
    updater.apply_update(str(install))
    assert (install / "PyxisNodes" / "main.py").read_text() == "new\n"
    assert (install / "Pyxis_engine.lua").read_text() == lua("2.0.0")
    assert (install / "PyxisNodes.old" / "main.py").read_text() == "old\n"


@pytest.mark.parametrize("failing", ["nodes", "lua"])
def test_apply_rolls_back(tmp_path, monkeypatch, failing):
    install = make_install(tmp_path)
    make_stage(install)
    real_rename, real_replace = os.rename, os.replace
    staged = str(install / ".pyxis_update" / "stage" / "PyxisNodes")

    def rename(src, dst):
        if failing == "nodes" and src == staged:
            raise PermissionError("locked")
        real_rename(src, dst)

    def replace(src, dst):
        if failing == "lua":
            raise PermissionError("locked")
        real_replace(src, dst)

    monkeypatch.setattr(updater.os, "rename", rename)
    monkeypatch.setattr(updater.os, "replace", replace)
    with pytest.raises(PermissionError):
        updater.apply_update(str(install), timeout=0)
    assert_untouched(install)
    assert not (install / "PyxisNodes.old").exists()


@POSIX
@pytest.mark.skipif(getattr(os, "geteuid", lambda: 1)() == 0, reason="root ignores permissions")
def test_read_only_install_is_left_alone(tmp_path):
    install = make_install(tmp_path)
    upd = make_updater(tmp_path, install)
    os.chmod(install, 0o555)
    try:
        status = download(upd)
    finally:
        os.chmod(install, 0o755)
    assert status["phase"] == "error" and "not writable" in status["error"]
    assert_untouched(install)


def test_helper_process_applies_after_the_app_exits(tmp_path):
    """Real detached helper, waiting on a real process standing in for the app."""
    install = make_install(tmp_path)
    upd = make_updater(tmp_path, install)
    assert download(upd)["phase"] == "ready"
    app = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE)
    helper = upd.install(app.pid)
    try:
        assert helper.poll() is None
        assert_untouched(install)  # nothing moves while the app is alive
        app.communicate(timeout=30)
        upd._release()  # this process played the application: exiting drops its lock
        assert helper.wait(timeout=60) == 0
    finally:
        app.kill()
        helper.kill()
    assert (install / "PyxisNodes" / "main.py").read_text() == "new\n"
    assert (install / "Pyxis_engine.lua").read_text() == lua("2.0.0")

    # Next start of the new version: report once, then clean up.
    updated = Updater(str(install / "PyxisNodes"), "2.0.0", str(tmp_path / "result.json"),
                      opener=fake_github(tmp_path))
    info = updated.check()
    assert info["last_result"] == {"ok": True, "version": "2.0.0", "error": None}
    assert not info["available"]
    assert not (install / "PyxisNodes.old").exists() and not (install / ".pyxis_update").exists()
    assert updated.check()["last_result"] is None


# Runs as the application: optionally inside a foreign job, then inside the app's real one.
APP_IN_A_JOB = """
import ctypes, os, sys
from pathlib import Path
sys.path[:0] = sys.argv[1:3]
from ctypes import wintypes
import test_updater as t
from shell.win32_hooks import setup_windows_job_object

tmp_path, outer, own = Path(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
if outer >= 0:  # a job without breakaway; `outer` holds its limit flags
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = k.GetCurrentProcess.restype = wintypes.HANDLE
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = k.CreateJobObjectW(None, None)
    info = (ctypes.c_uint32 * (36 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28))()
    info[4] = outer  # LimitFlags
    assert k.SetInformationJobObject(job, 9, info, ctypes.sizeof(info)), ctypes.get_last_error()
    assert k.AssignProcessToJobObject(job, k.GetCurrentProcess()), ctypes.get_last_error()
if own:
    assert setup_windows_job_object()
upd = t.make_updater(tmp_path, tmp_path / "autoload")
assert t.download(upd)["phase"] == "ready"
try:
    upd.install(os.getpid())
except RuntimeError as exc:
    print(exc)
    sys.exit(3)
"""


@pytest.mark.skipif(os.name != "nt", reason="Windows job objects")
@pytest.mark.parametrize("outer, own, installs", [
    (-1, 1, True),  # only the app's kill-on-close job
    (0, 0, True),  # a foreign job forbids breakaway
    (0, 1, True),
    (0x2000, 0, False),  # ... and it kills its processes when closed
    (0x2000, 1, False),
])
def test_helper_and_windows_jobs(tmp_path, outer, own, installs):
    install = make_install(tmp_path)
    result = tmp_path / "result.json"
    app = subprocess.run(
        [sys.executable, "-c", APP_IN_A_JOB, os.path.dirname(__file__),
         os.path.dirname(os.path.dirname(updater.__file__)), str(tmp_path), str(outer), str(own)],
        capture_output=True, text=True, timeout=120)
    # The process is gone and its job handles with it: only a helper that survived can finish.
    if not installs:
        assert app.returncode == 3 and "nothing was changed" in app.stdout, app.stderr
        assert_untouched(install)
        return
    assert app.returncode == 0, app.stdout + app.stderr
    deadline = time.monotonic() + 60
    while not (result.is_file() and result.stat().st_size) and time.monotonic() < deadline:
        time.sleep(0.2)
    assert json.loads(result.read_text())["ok"] is True
    assert (install / "PyxisNodes" / "main.py").read_text() == "new\n"


@POSIX
def test_helper_runs_with_a_copy_of_the_bundled_interpreter(tmp_path):
    install = make_install(tmp_path)
    bin_dir = install / "PyxisNodes" / "python" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "python3").symlink_to(sys.executable)
    upd = make_updater(tmp_path, install)
    assert download(upd)["phase"] == "ready"
    command = upd._helper_command()
    assert command[0].startswith(str(install / ".pyxis_update" / "helper"))
    assert command[-1].startswith(str(install / ".pyxis_update" / "helper"))


def test_update_endpoints(tmp_path):
    app = create_flask_app(auth_token="t", temp_ass=str(tmp_path / "t.ass"),
                           result_file=str(tmp_path / "r.txt"), session_file=str(tmp_path / "s.json"))
    client, auth = app.test_client(), {"X-Pyxis-Client-Auth": "t"}
    assert client.get("/api/v1/update/check").status_code == 401
    # This checkout has no BUILD_INFO.json, so the updater stays off and offline.
    assert client.get("/api/v1/update/check", headers=auth).get_json()["enabled"] is False
    assert client.get("/api/v1/update/status", headers=auth).get_json()["phase"] == "idle"
    assert client.post("/api/v1/update/install", headers=auth).get_json()["ok"] is False


def test_update_endpoints_take_the_header_only_and_no_cors(tmp_path):
    client = create_flask_app(api=object(), auth_token="t").test_client()
    origin = {"Origin": "http://localhost:9999"}
    for path in ("/api/v1/update/check", "/api/v1/update/status"):
        assert client.get(path + "?auth=t", headers=origin).status_code == 401
    for response in (client.options("/api/v1/update/install", headers=origin),
                     client.get("/api/v1/update/status", headers=origin)):
        assert "Access-Control-Allow-Origin" not in response.headers
    # The rest of the API keeps both.
    health = client.get("/api/v1/health?auth=t", headers=origin)
    assert health.status_code == 200 and health.headers["Access-Control-Allow-Origin"] == origin["Origin"]
