"""Packaging invariants: version, naming, typing and independence from Home Assistant."""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

import ectocontrol_modbus_library

ROOT = Path(__file__).resolve().parents[1]


def test_version_matches_pyproject() -> None:
    """The version has one source of truth, checked against the manifest."""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["version"] == ectocontrol_modbus_library.__version__


def test_module_name_differs_from_integration_domain() -> None:
    """The import name must not collide with ``custom_components/ectocontrol``."""
    assert ectocontrol_modbus_library.__name__ == "ectocontrol_modbus_library"
    assert ectocontrol_modbus_library.__name__ != "ectocontrol"


def test_py_typed_marker_is_shipped() -> None:
    """The package is typed for downstream users."""
    assert (ROOT / "src" / "ectocontrol_modbus_library" / "py.typed").is_file()


def test_import_does_not_load_home_assistant() -> None:
    """The library never imports Home Assistant, even transitively."""
    script = (
        "import sys; sys.path.insert(0, 'src'); "
        "import ectocontrol_modbus_library; "
        "raise SystemExit(1 if 'homeassistant' in sys.modules else 0)"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def _run_version_script(*args: str) -> subprocess.CompletedProcess[str]:
    """Run the version script in a subprocess, the way CI does."""
    return subprocess.run(
        [sys.executable, "scripts/read_version.py", *args],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )


def test_version_script_matches_the_release_tag() -> None:
    """The script reads both versions without importing the package."""
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]
    result = _run_version_script("--tag", f"v{version}")
    assert result.returncode == 0, result.stderr
    assert version in result.stdout


def test_version_script_rejects_a_wrong_tag() -> None:
    """A mismatched tag fails the release with a readable message."""
    result = _run_version_script("--tag", "v0.0.0")
    assert result.returncode == 1
    assert "does not match" in result.stderr


def test_readme_link_check_reports_the_number_of_links() -> None:
    """The checker names what it checked, so a silent pass cannot hide a skipped README."""
    result = subprocess.run(
        [sys.executable, "scripts/check_readme_links.py", "README.md"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "README.md:" in result.stdout
