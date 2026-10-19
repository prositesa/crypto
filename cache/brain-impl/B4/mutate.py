"""Gate-container mutation driver of task B4 (copied from B3) (brain plan section 6), with an early restore.

Like .cache/brain-impl/mutate.py: back up the file, replace the exact text (it must occur once),
run ``linux_gate.py pytest --leg B -- <ids>``, restore, check the hash. Difference: other gates may
snapshot this shared tree at the same time, so the file is restored as soon as the container
prints ``===== install`` (its snapshot of the tree is complete by then), not after the run.

Usage: C:/Python314/python.exe -I .cache/brain-impl/B4/mutate.py <mutations.json> <results.json>
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BACKUP_SUFFIX = ".mutate-backup"
MARKER = "LINUX-GATE-RESULT "
SNAPSHOT_DONE = "===== install"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def restore_leftovers() -> None:
    for backup in ROOT.rglob(f"*{BACKUP_SUFFIX}"):
        if ".git" in backup.parts or ".cache" in backup.parts:
            continue
        target = backup.with_name(backup.name[: -len(BACKUP_SUFFIX)])
        target.write_bytes(backup.read_bytes())
        backup.unlink()
        print(f"restored leftover {target}", flush=True)


def run_one(mutation: dict[str, object]) -> dict[str, object]:
    path = ROOT / str(mutation["file"])
    original = path.read_bytes()
    digest = sha(original)
    text = original.decode("utf-8")
    old, new = str(mutation["old"]), str(mutation["new"])
    if text.count(old) != 1:
        return {"id": mutation["id"], "verdict": "BAD_MUTATION", "count": text.count(old)}
    backup = path.with_name(path.name + BACKUP_SUFFIX)
    backup.write_bytes(original)
    restored = False

    def restore() -> None:
        nonlocal restored
        if not restored:
            path.write_bytes(original)
            backup.unlink(missing_ok=True)
            restored = True

    tests = [str(test) for test in mutation["tests"]]  # type: ignore[union-attr]
    command = [
        sys.executable, "-I", str(ROOT / "scripts" / "linux_gate.py"), "pytest", "--leg", "B",
        "--label", "BR-B4-mutation", "--", *tests, "-q",
    ]  # fmt: skip
    lines: list[str] = []
    try:
        path.write_bytes(text.replace(old, new, 1).encode("utf-8"))
        process = subprocess.Popen(  # noqa: S603
            command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
        )  # fmt: skip
        assert process.stdout is not None
        for line in process.stdout:
            lines.append(line)
            if line.startswith(SNAPSHOT_DONE):
                restore()
        code = process.wait()
    finally:
        restore()
    if sha(path.read_bytes()) != digest:
        raise SystemExit(f"hash differs after restoring {path}")
    failures: list[str] = []
    outcomes: object = None
    for line in lines:
        if line.startswith(MARKER):
            result = json.loads(line[len(MARKER) :])
            report = result["steps"]["pytest-B"].get("report", {})
            outcomes = report.get("outcomes")
            failures = [failure["id"] for failure in report.get("failures", [])]
    killed = code == 1 and bool(failures)
    return {
        "id": mutation["id"],
        "edit": mutation["edit"],
        "exit": code,
        "verdict": "KILLED" if killed else ("INFRA" if code == 3 else "SURVIVED"),
        "outcomes": outcomes,
        "failing": failures,
    }


def main() -> int:
    restore_leftovers()
    mutations = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    results = []
    for mutation in mutations:
        result = run_one(mutation)
        print(json.dumps(result), flush=True)
        results.append(result)
        Path(sys.argv[2]).write_text(json.dumps(results, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
