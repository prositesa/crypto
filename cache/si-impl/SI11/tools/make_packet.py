"""Write packet.json for the SI11 cache draft: the candidate's file hashes, the overlay bases and
the LINUX-GATE-RESULT lines of the saved logs, plus the mutation summary.

    C:/Python314/python.exe -I make_packet.py <SI11 work dir>
"""

import hashlib
import json
import sys
from pathlib import Path

LOGS = (
    "evidence-linux-focused-B.log",
    "evidence-linux-focused-A.log",
    "evidence-linux-broad-B.log",
    "evidence-linux-broad-B-2.log",
)


def result_line(path: Path) -> dict[str, object] | None:
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("LINUX-GATE-RESULT "):
            document = json.loads(line.removeprefix("LINUX-GATE-RESULT "))
            return {
                name: {
                    key: step.get(key)
                    for key in ("exit", "seconds")
                }
                | ({"report": step["report"]} if "report" in step else {})
                for name, step in document["steps"].items()
            } | {"started_utc": document["started_utc"], "python": document["python"]}
    return None


def main() -> int:
    work = Path(sys.argv[1]).resolve()
    candidate = work / "candidate"
    files = {
        path.relative_to(candidate).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(candidate.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }
    mutations = json.loads((work / "mutation-results.json").read_text(encoding="utf-8"))
    rounds = [
        {row["id"]: row["verdict"] for row in rows} for rows in mutations["rounds"]
    ]
    packet = {
        "task": "SB-SI11",
        "candidate_sha256": files,
        "overlay_bases": {
            "first": json.loads((work / "overlay-0e11b73a.json").read_text(encoding="utf-8"))[
                "base_commit"
            ],
            "second": json.loads((work / "overlay.json").read_text(encoding="utf-8"))[
                "base_commit"
            ],
        },
        "linux": {
            name: result_line(work / name) for name in LOGS if (work / name).is_file()
        },
        "mutations": {
            "baseline": mutations["baseline"],
            "rounds": rounds,
            "all_killed_every_round": all(
                verdict == "KILLED" for row in rounds for verdict in row.values()
            ),
        },
    }
    (work / "packet.json").write_text(json.dumps(packet, indent=1), encoding="utf-8")
    print(json.dumps({"files": len(files), "killed": packet["mutations"]["all_killed_every_round"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
