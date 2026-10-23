"""Linux evidence: scripts/linux_gate.py pytest legs B and A, run FROM a scratch tree.

Usage: C:/Python314/python.exe -I run_linux.py PACKET_DIR SCRATCH_TREE RUN_NAME LABEL -- ARGS...

linux_gate.py snapshots the directory it runs from, so each leg tests the scratch tree (the
worktree plus this packet's sources at their tracked paths). ARGS go to pytest after ``-rA`` (so
the log names every passed test). The legs' run folders (log and summary.json) are copied into
PACKET_DIR/runs/RUN_NAME/, with receipt.json: exit codes, outcomes, unique passed node ids per
leg and per file, and the packet sources' sha256 in the tree before and after. Never ``gate``.
"""

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

PYTHON = "C:/Python314/python.exe"
PASSED = re.compile(r"^PASSED (.+?)\s*$", re.MULTILINE)  # node ids may hold spaces


def pins(packet: Path, tree: Path) -> dict[str, str]:
    source = packet / "source"
    return {
        p.relative_to(source).as_posix(): hashlib.sha256(
            (tree / p.relative_to(source)).read_bytes()
        ).hexdigest()
        for p in sorted(source.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }


def main() -> int:
    packet, tree = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    run_name, label = sys.argv[3], sys.argv[4]
    assert sys.argv[5] == "--"
    args = ["-rA", *sys.argv[6:]]
    folder = packet / "runs" / run_name
    folder.mkdir(parents=True)
    before = pins(packet, tree)
    logs = tree / ".cache" / "linux-gate" / label
    legs = {}
    for leg in ("B", "A"):
        existing = set(logs.iterdir()) if logs.is_dir() else set()
        command = [PYTHON, "-I", "scripts/linux_gate.py", "pytest", "--leg", leg, "--label",
                   label, "--", *args]  # fmt: skip
        done = subprocess.run(command, cwd=tree, capture_output=True, check=False)
        (folder / f"leg-{leg}.host.stdout.txt").write_bytes(done.stdout)
        (folder / f"leg-{leg}.host.stderr.txt").write_bytes(done.stderr)
        created = sorted(set(logs.iterdir()) - existing)
        assert len(created) == 1, created
        copied = folder / f"leg-{leg}"
        shutil.copytree(created[0], copied)
        summary = json.loads((copied / "summary.json").read_text(encoding="utf-8"))
        step = summary.get("steps", {}).get(f"pytest-{leg}", {})
        report = step.get("report") or {}
        log = (copied / f"pytest-{leg}.log").read_text(encoding="utf-8", errors="replace")
        passed = sorted(set(PASSED.findall(log)))
        by_file: dict[str, int] = {}
        for node in passed:
            name = node.split("::", 1)[0]
            by_file[name] = by_file.get(name, 0) + 1
        legs[leg] = {
            "command": command,
            "host_exit": done.returncode,
            "verdict": summary.get("verdict"),
            "findings": summary.get("findings"),
            "machine": summary.get("machine"),
            "python": summary.get("python"),
            "step_exit": step.get("exit"),
            "seconds": step.get("seconds"),
            "outcomes": report.get("outcomes"),
            "deselected": report.get("deselected"),
            "skips": report.get("skips"),
            "unique_passed": len(passed),
            "passed_by_file": by_file,
            "source_run_folder": str(created[0]),
            "summary_sha256": hashlib.sha256((copied / "summary.json").read_bytes()).hexdigest(),
            "log_sha256": hashlib.sha256((copied / f"pytest-{leg}.log").read_bytes()).hexdigest(),
        }
        print(leg, done.returncode, summary.get("verdict"), report.get("outcomes"), flush=True)
    after = pins(packet, tree)
    a_ids = set(PASSED.findall((folder / "leg-A" / "pytest-A.log").read_text(encoding="utf-8")))
    b_ids = set(PASSED.findall((folder / "leg-B" / "pytest-B.log").read_text(encoding="utf-8")))
    receipt = {
        "tool": "scripts/linux_gate.py pytest (single leg, no ledger verdict), run from the tree",
        "tree": str(tree),
        "pytest_args": args,
        "legs": legs,
        "same_passed_ids_both_legs": a_ids == b_ids,
        "sources_in_tree_before": before,
        "sources_in_tree_after": after,
        "unchanged": before == after,
    }
    (folder / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    ok = all(leg["host_exit"] == 0 and leg["verdict"] == "GREEN" for leg in legs.values())
    return int(not (ok and before == after and a_ids == b_ids))


if __name__ == "__main__":
    raise SystemExit(main())
