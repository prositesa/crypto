"""Hash every tracked-or-untracked, non-ignored text file of the tree (throwaway tool)."""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    out = subprocess.run(  # noqa: S603
        ["git", "ls-files", "-co", "--exclude-standard"],  # noqa: S607
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True,
    ).stdout.splitlines()
    skip = ("docs/evidence/phase-2/report.md",)
    digest = hashlib.sha256()
    count = 0
    for rel in sorted(out):
        if rel in skip or rel.startswith(".cache/"):
            continue
        p = ROOT / rel
        if not p.is_file():
            continue
        digest.update(rel.encode("utf-8"))
        digest.update(hashlib.sha256(p.read_bytes()).digest())
        count += 1
    print(f"files={count} sha256={digest.hexdigest()[:16]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
