"""Extract the unique "POST /api/v5/..." paths of the saved OKX V5 doc copy (finding MUT-MV-01).

    C:/Python314/python.exe -I .cache/mv-impl/MUT-MV/extract_okx_post.py

Reads .cache/mv-design/okx-v5/okx-docs-v5-en.txt (read only) and writes the sorted unique paths,
one per line (a sentence-ending period is stripped), to
tests/unit/boundary/data/okx_v5_post_paths.txt. Prints the count and each path's first line.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / ".cache" / "mv-design" / "okx-v5" / "okx-docs-v5-en.txt"
OUT = ROOT / "tests" / "unit" / "boundary" / "data" / "okx_v5_post_paths.txt"
POST = re.compile(r"POST (/api/v5/[A-Za-z0-9_./-]+)")


def main() -> int:
    first_line: dict[str, int] = {}
    for number, line in enumerate(DOC.read_text(encoding="utf-8").splitlines(), start=1):
        for match in POST.finditer(line):
            path = match[1].rstrip(".")
            first_line.setdefault(path, number)
    paths = sorted(first_line)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("".join(f"{path}\n" for path in paths), encoding="utf-8", newline="\n")
    print(f"{len(paths)} paths -> {OUT.relative_to(ROOT).as_posix()}")
    for path in paths:
        print(f"  L{first_line[path]} {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
