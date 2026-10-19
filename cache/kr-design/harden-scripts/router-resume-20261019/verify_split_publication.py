"""Prove immutable origin/sync-state contains exact staged project/shared-memory bytes."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]


def git(*args):
    return subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=REPO, capture_output=True, check=True).stdout


def main():
    label = sys.argv[1]
    assert label.replace("-", "").isalnum()
    commit = git("rev-parse", "refs/remotes/origin/sync-state").decode().strip()
    paths = {}
    for name in ("xv_tops.py", "start-recorder.sh", "restart-recorder.sh", "tape_recorder.py", "xv_replay.py",
                 "xv_replay_frames.json", "xv_split_replay.py", "tests/test_ready_queue.py", "tests/test_split_workers.py",
                 "tests/test_restart_recorder.py", "tests/test_start_recorder.py", "tests/test_xv_tops_rev.py", "test-inputs/ready-burst-frames.json",
                 "tests/test_report_counter.py"):
        paths["cache/recorder/" + name] = REPO / ".cache/recorder" / name
    for name in ("manifest.json", "docker_unittest.py", "docker_replay_unittest.py", "docker_split_replay_unittest.py"):
        paths["router/" + name] = REPO / ".cache/sync-router" / name
    for name in ("MEMORY.md", "project_ai-trader-desktop.md"):
        paths["claude-memory/" + name] = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory") / name
    rows = []
    for path, local in paths.items():
        try:
            raw = git("show", commit + ":" + path)
            rows.append({"path": path, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
                         "local_exact_match": raw == local.read_bytes()})
        except subprocess.CalledProcessError:
            rows.append({"path": path, "missing": True, "local_exact_match": False})
    receipt = {"at_utc": dt.datetime.now(dt.UTC).isoformat(), "commit": commit, "objects": rows,
               "all_exact": all(r["local_exact_match"] for r in rows)}
    path = HERE / "tests" / (label + "-publication.json")
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({"commit": commit, "all_exact": receipt["all_exact"],
        "failed": [r for r in rows if not r["local_exact_match"]], "count": len(rows)}))
    return int(not receipt["all_exact"])


if __name__ == "__main__":
    raise SystemExit(main())
