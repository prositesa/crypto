"""SB-SI2: copy the finished packet byte for byte to the owned path of the task.

The packet is authored in the PR #4 worktree's .cache/si-impl/SI2/; the task names the base
checkout's C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI2/ as the owned place (SB-SI1 and the reviewers
read it there). Copies every file of the packet except tool caches and __pycache__, refuses to
replace a file of the target that is not part of this packet, re-reads every copy and writes
MIRROR.json (relative path -> sha256) in both places.
Run: C:/Python314/python.exe -I mirror_to_base.py [TARGET]
"""

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SI2 = HERE.parent
TARGET = Path(sys.argv[1] if len(sys.argv) > 1 else "C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI2")
SKIPPED = {".cache", "__pycache__", ".hypothesis", ".mypy_cache", ".ruff_cache"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def packet() -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    for path in sorted(SI2.rglob("*")):
        relative = path.relative_to(SI2)
        if path.is_file() and not SKIPPED & set(relative.parts) and relative.name != "MIRROR.json":
            found[relative.as_posix()] = path.read_bytes()
    return found


def main() -> int:
    assert TARGET.resolve() != SI2.resolve(), "the target is the source"
    files = packet()
    if TARGET.exists():
        previous = TARGET / "MIRROR.json"
        known = set(json.loads(previous.read_bytes())["files"]) if previous.exists() else set()
        for path in TARGET.rglob("*"):
            relative = path.relative_to(TARGET).as_posix()
            if path.is_file() and relative != "MIRROR.json" and relative not in set(files) | known:
                print(f"STOP: {path} is not part of this packet", file=sys.stderr)
                return 1
    for relative, data in files.items():
        destination = TARGET / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    for relative, data in files.items():
        assert (TARGET / relative).read_bytes() == data, relative
    record = {
        "task": "SB-SI2 packet mirror",
        "source": SI2.as_posix(),
        "target": TARGET.as_posix(),
        "files": {relative: sha(data) for relative, data in files.items()},
    }
    text = (json.dumps(record, indent=1) + "\n").encode("utf-8")
    (TARGET / "MIRROR.json").write_bytes(text)
    (SI2 / "MIRROR.json").write_bytes(text)
    print(json.dumps({"target": TARGET.as_posix(), "files": len(files)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
