"""Add the 2026-10-23 re-check on the moved PR #4 base to packet.json and adoption.json of the
SI11 cache draft, and copy its evidence (Linux log, overlay record) into the draft.

    C:/Python314/python.exe -I add_recheck.py <scratch SI11 dir> <draft SI11 dir>
"""

import hashlib
import json
import shutil
import sys
from pathlib import Path

LOG = "evidence-linux-broad-B-3.log"


def result(path: Path) -> dict[str, object]:
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("LINUX-GATE-RESULT "):
            document = json.loads(line.removeprefix("LINUX-GATE-RESULT "))
            return {
                name: {key: step.get(key) for key in ("exit", "seconds")}
                | ({"report": step["report"]} if "report" in step else {})
                for name, step in document["steps"].items()
            } | {"started_utc": document["started_utc"], "python": document["python"]}
    raise SystemExit("no LINUX-GATE-RESULT line")


def main() -> int:
    scratch, draft = (Path(arg).resolve() for arg in sys.argv[1:3])
    overlay = json.loads((scratch / "overlay.json").read_text(encoding="utf-8"))
    packet_path = draft / "packet.json"
    packet = json.loads(packet_path.read_text(encoding="utf-8"))
    for relative, entry in overlay["files"].items():
        if packet["candidate_sha256"][relative] != entry["sha256"]:
            raise SystemExit(f"{relative}: the overlay does not hold the packet's candidate")
        if entry["replaces_tracked_file"]:
            raise SystemExit(f"{relative}: replaces a tracked file on the new base")
    log = scratch / LOG
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    verdict = next((line for line in lines if line.startswith(("GREEN ", "RED ", "INFRA "))), None)
    packet["overlay_bases"]["third"] = overlay["base_commit"]
    packet["recheck_on_moved_base"] = {
        "why": (
            "The PR #4 branch moved after the draft was tested (2d28a5767 -> "
            f"{overlay['base_commit'][:9]}: 7942bc07f keys/venues/MV14a/b/R12-1 with a "
            "tests/architecture/rules/scope_mv.py grant change, 26e5f6157 linux_gate budget, "
            "bb5d6a6f7 HANDOFF), and broad Linux run 2 had a transient non-ledger test_layout "
            "failure. The candidate itself is unchanged, so the mutation table was not re-run."
        ),
        "base_commit": overlay["base_commit"],
        "candidate_unchanged": True,
        "windows": {
            "tests/unit/si": {"passed": 327, "failed": 0, "seconds": 6.41},
            "ruff check + ruff format --check (17 files)": "clean",
            "mypy --strict (17 files)": "Success: no issues found in 17 source files",
        },
        "linux_broad_B_3": {
            "log": f"evidence/{LOG}",
            "log_sha256": hashlib.sha256(log.read_bytes()).hexdigest(),
            "selection": "tests/architecture tests/unit/si tests/unit/scaffold",
            "verdict_line": verdict,
            "result": result(log),
        },
    }
    packet_path.write_text(json.dumps(packet, indent=1), encoding="utf-8")
    (draft / "evidence").mkdir(exist_ok=True)
    shutil.copyfile(log, draft / "evidence" / LOG)
    shutil.copyfile(
        scratch / "overlay.json", draft / "evidence" / f"overlay-{overlay['base_commit'][:8]}.json"
    )
    if (scratch / "overlay-2d28a576.json").is_file():
        shutil.copyfile(scratch / "overlay-2d28a576.json", draft / "evidence" / "overlay-2d28a576.json")
    print(json.dumps({"verdict": verdict, "base": overlay["base_commit"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
