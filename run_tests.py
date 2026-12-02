"""Autonomous test runner for the Pyxis Effector architecture and API contract suite.

Resolves all workspace paths relative to this file and isolates user data
directories (APPDATA, XDG_DATA_HOME) in a temporary sandbox per execution.
"""

import argparse
import os
import sys
import tempfile
import unittest
from pathlib import Path

SUITES = ("all", "api", "architecture", "core", "engine", "frontend", "nodes", "services", "shell")


def get_paths():
    """Return canonical relative paths for the migration workspace."""
    migration_root = Path(__file__).resolve().parent
    pyxis_root = migration_root / "PyxisNodes"
    return {
        "migration_root": migration_root,
        "pyxis_root": pyxis_root,
        "src_dir": pyxis_root / "src",
        "web_dir": pyxis_root / "web",
        "tests_dir": migration_root / "tests",
    }


def run_suite(suite: str, verbosity: int = 1) -> int:
    """Discover and execute tests for the selected suite inside an isolated sandbox."""
    paths = get_paths()
    migration_root = paths["migration_root"]
    src_dir = paths["src_dir"]
    tests_dir = paths["tests_dir"]

    if str(migration_root) not in sys.path:
        sys.path.insert(0, str(migration_root))
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))

    start_dir = tests_dir if suite == "all" else tests_dir / suite
    if not start_dir.is_dir():
        print(f"Test suite directory does not exist: {start_dir}", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory(prefix="pyxis_migration_test_") as sandbox_dir:
        sandbox_path = Path(sandbox_dir)
        appdata_dir = sandbox_path / "appdata"
        xdg_dir = sandbox_path / "xdg_data"
        appdata_dir.mkdir(parents=True, exist_ok=True)
        xdg_dir.mkdir(parents=True, exist_ok=True)

        prev_appdata = os.environ.get("APPDATA")
        prev_xdg = os.environ.get("XDG_DATA_HOME")
        os.environ["APPDATA"] = str(appdata_dir)
        os.environ["XDG_DATA_HOME"] = str(xdg_dir)
        try:
            loader = unittest.TestLoader()
            discovered = loader.discover(
                start_dir=str(start_dir),
                pattern="test_*.py",
                top_level_dir=str(migration_root),
            )
            runner = unittest.TextTestRunner(verbosity=verbosity)
            result = runner.run(discovered)
            return 0 if result.wasSuccessful() else 1
        finally:
            if prev_appdata is None:
                os.environ.pop("APPDATA", None)
            else:
                os.environ["APPDATA"] = prev_appdata
            if prev_xdg is None:
                os.environ.pop("XDG_DATA_HOME", None)
            else:
                os.environ["XDG_DATA_HOME"] = prev_xdg


def main(argv=None) -> int:
    """Parse CLI arguments and run the requested test suite."""
    parser = argparse.ArgumentParser(
        description="Run scoped architecture and API contract tests for Pyxis Effector."
    )
    parser.add_argument(
        "--suite",
        choices=SUITES,
        default="all",
        help="Test suite scope to execute (default: all).",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose unittest output.",
    )
    args = parser.parse_args(argv)
    return run_suite(args.suite, verbosity=2 if args.verbose else 1)


if __name__ == "__main__":
    raise SystemExit(main())
