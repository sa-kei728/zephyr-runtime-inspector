#!/usr/bin/env python3
"""Pack the Host and the built dashboard into one archive, which needs only Python.

Usage: python3 scripts/make_release.py VERSION [output folder]

Build the dashboard first, as web/README.md says.
"""

import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILT = ("index.html", "licenses.md")  # the licenses of what the dashboard contains must go with it


def pack(root: Path, version: str, output: Path) -> Path:
    """Write the archive and return its path. Everything in it is in one folder."""
    if not re.fullmatch(r"v\d+\.\d+\.\d+(-[\w.]+)?", version):
        raise ValueError(f"the version must be like v1.2.3, not {version!r}")
    package = root / "host/zri"
    for name in BUILT:
        if not (package / "web" / name).is_file():
            raise FileNotFoundError(f"the dashboard is not built: {package / 'web' / name} is missing")
    files = [root / "LICENSE"]
    files += sorted(p for p in package.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    folder = f"zri-{version}"
    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"{folder}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as packed:
        for path in files:
            base = root / "host" if package in path.parents else root
            packed.write(path, f"{folder}/{path.relative_to(base).as_posix()}")
    return archive


def main():
    if len(sys.argv) not in (2, 3):
        print(__doc__, file=sys.stderr)
        return 2
    try:
        print(pack(ROOT, sys.argv[1], Path(sys.argv[2]) if len(sys.argv) == 3 else ROOT / "build"))
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
