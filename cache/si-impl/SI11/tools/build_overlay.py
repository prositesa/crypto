"""Build the SI11 scratch overlay: the committed tree of the PR #4 worktree (git archive HEAD,
read-only toward the repository) plus the SI11 cache candidate on top.

    C:/Python314/python.exe -I build_overlay.py <worktree> <candidate> <overlay>

The overlay is deleted and rebuilt each time. <overlay>.json BESIDE it (not inside: the layout
test names every top-level file) records the base commit and the sha256 of every candidate
file, so a test run names exactly what it ran on.
"""

import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path


def main() -> int:
    worktree, candidate, overlay = (Path(arg).resolve() for arg in sys.argv[1:4])
    if overlay.exists():
        shutil.rmtree(overlay)
    overlay.mkdir(parents=True)
    head = subprocess.run(
        ["git", "-C", str(worktree), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()  # fmt: skip
    archive = subprocess.run(
        ["git", "-C", str(worktree), "archive", "--format=tar", head],
        capture_output=True, check=True,
    ).stdout  # fmt: skip
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(overlay, filter="data")
    files = {}
    for path in sorted(candidate.rglob("*")):
        if path.is_dir() or "__pycache__" in path.parts:
            continue
        relative = path.relative_to(candidate).as_posix()
        target = overlay / relative
        existed = target.exists()
        target.parent.mkdir(parents=True, exist_ok=True)
        data = path.read_bytes()
        target.write_bytes(data)
        files[relative] = {
            "sha256": hashlib.sha256(data).hexdigest(),
            "replaces_tracked_file": existed,
        }
    record = {"base_commit": head, "candidate": str(candidate), "files": files}
    record_path = overlay.parent / f"{overlay.name}.json"
    record_path.write_text(json.dumps(record, indent=1), encoding="utf-8")
    print(json.dumps({"base_commit": head, "candidate_files": len(files)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
