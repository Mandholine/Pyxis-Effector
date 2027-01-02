import os
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
NODES_DIR = REPO_ROOT / "PyxisNodes"

# Keep the app's user data out of the real profile.
_HOME = tempfile.mkdtemp(prefix="pyxis_test_home_")
for _var in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_DATA_HOME", "XDG_CONFIG_HOME"):
    os.environ[_var] = _HOME

sys.path.insert(0, str(NODES_DIR / "src"))
sys.path.insert(0, str(REPO_ROOT / "tools"))
