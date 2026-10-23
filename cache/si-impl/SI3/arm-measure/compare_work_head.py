"""SB-ARM addendum: compare the measured working tree's src/*.py pins with the PR #4 HEAD now."""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

WORKTREE = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f")
PINS = Path("C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI3/arm-measure/trees/pins-work.json")


def main() -> int:
    commit = sys.argv[1]
    archive = subprocess.run(
        ["git", "-C", str(WORKTREE), "-c", "core.autocrlf=false", "archive", "--format=tar", commit],
        check=True,
        capture_output=True,
    ).stdout
    now: dict[str, str] = {}
    sizes: dict[str, int] = {}
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar.getmembers():
            if member.isfile() and member.name.startswith("src/") and member.name.endswith(".py"):
                handle = tar.extractfile(member)
                assert handle is not None
                data = handle.read()
                now[member.name] = hashlib.sha256(data).hexdigest()
                sizes[member.name] = len(data)
    pins = json.loads(PINS.read_text(encoding="utf-8"))
    work = {k: v for k, v in pins.items() if k.startswith("src/") and k.endswith(".py")}
    same = sorted(k for k in work if now.get(k) == work[k])
    changed = sorted(k for k in work if k in now and now[k] != work[k])
    only_work = sorted(k for k in work if k not in now)
    only_now = sorted(k for k in now if k not in work)
    json.dump(
        {
            "commit": commit,
            "measured_work_src_py": len(work),
            "head_src_py": len(now),
            "identical": len(same),
            "changed": changed,
            "only_in_measured_work": only_work,
            "only_in_head": only_now,
            "bytes_only_in_head": sum(sizes[k] for k in only_now),
        },
        sys.stdout,
        indent=1,
    )
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
