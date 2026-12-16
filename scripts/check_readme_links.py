"""Fail when the README contains a link or image PyPI cannot resolve.

PyPI shows the README as the package description, so every link must be absolute: ``https://``,
``mailto:`` or an in-page anchor. Relative paths resolve against ``pypi.org`` and lead to a 404.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

LINK = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
REFERENCE = re.compile(r"^\[[^\]]+\]:\s*(\S+)", re.MULTILINE)
ABSOLUTE = ("https://", "http://", "mailto:", "#")


def targets(readme: Path) -> list[str]:
    """Return every link and image target in the README."""
    text = readme.read_text(encoding="utf-8")
    found = [target.strip().split(" ")[0] for target in LINK.findall(text)]
    found += [target.strip() for target in REFERENCE.findall(text)]
    return found


def offenders(readme: Path) -> list[str]:
    """Return every link target that is not absolute."""
    return [target for target in targets(readme) if not target.startswith(ABSOLUTE)]


def main(argv: list[str]) -> int:
    """Check the README and report every relative target."""
    readme = Path(argv[1]) if len(argv) > 1 else Path("README.md")
    if not readme.is_file():
        print(f"README not found: {readme}", file=sys.stderr)
        return 2
    checked = targets(readme)
    found = [target for target in checked if not target.startswith(ABSOLUTE)]
    for target in found:
        print(f"relative link in {readme}: {target}", file=sys.stderr)
    if found:
        return 1
    print(f"{readme}: {len(checked)} links and images checked, all absolute")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
