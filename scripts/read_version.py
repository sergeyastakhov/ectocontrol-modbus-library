"""Read and compare the package version without importing the package.

The release workflow needs the version of `pyproject.toml` and of the module, but the build job
installs only the build backend, so importing the module would fail on its dependency. Parsing the
source avoids that: the version is a module-level literal, not a computed value.
"""

from __future__ import annotations

import argparse
import ast
import pathlib
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "pyproject.toml"
MODULE = ROOT / "src" / "ectocontrol_modbus_library" / "__init__.py"


def project_version() -> str:
    """Return the version declared in the manifest."""
    data = tomllib.loads(MANIFEST.read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def module_version() -> str:
    """Return the ``__version__`` literal of the package, without importing it."""
    tree = ast.parse(MODULE.read_text(encoding="utf-8"))
    for node in tree.body:
        target = None
        value = None
        if isinstance(node, ast.AnnAssign):
            target, value = node.target, node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        if (
            isinstance(target, ast.Name)
            and target.id == "__version__"
            and isinstance(value, ast.Constant)
            and isinstance(value.value, str)
        ):
            return value.value
    message = f"no __version__ literal found in {MODULE}"
    raise SystemExit(message)


def main(argv: list[str] | None = None) -> int:
    """Print both versions and, with ``--tag``, check they match the release tag."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="release tag to compare with, e.g. v0.2.0")
    args = parser.parse_args(argv)

    project = project_version()
    module = module_version()
    print(f"pyproject: {project}")
    print(f"module:    {module}")

    failed = False
    if project != module:
        print(
            f"pyproject version {project} does not match module __version__ {module}",
            file=sys.stderr,
        )
        failed = True
    if args.tag is not None and args.tag != f"v{project}":
        print(f"tag {args.tag} does not match version {project}", file=sys.stderr)
        failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
