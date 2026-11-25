"""Read-only runtime/archive/cleanup verification; imports no product code."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile


area = Path(__file__).parent
assert sys.argv[1:] in (["fixed"], ["mutant"])
mode = sys.argv[1]
config = json.loads((area / (mode + "_source.json")).read_bytes())
run_path = area / config["label"] / "result.json"
run = json.loads(run_path.read_bytes())
assert run["exit"] == 0
assert run["status"] == ("FIXED_CONTROL_GREEN" if mode == "fixed" else "EXPECTED_MUTANT_KILL")
assert run["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
assert run["worktree_removed"] is True
assert not Path(run["frozen"]).exists()
assert run["before"] == {**run["after"], "utc": run["before"]["utc"]}
receipt_path = Path(run["receipt"])
receipt = json.loads(receipt_path.read_bytes())
assert receipt["state"] == "TERMINAL"
assert receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
assert receipt["exit"] == (0 if mode == "fixed" else 1)
assert receipt["before"]["head"] == receipt["after"]["head"] == config["head"]
assert receipt["before"]["tracked_index_sha256"] == receipt["after"]["tracked_index_sha256"]
docker = subprocess.run(
    ["docker", "ps", "-a", "--filter", "label=trader.linux-gate.label=" + config["label"], "--format", "{{.ID}} {{.Names}}"],
    capture_output=True, text=True, check=True,
)
assert not docker.stdout.strip(), "owned labeled container remains"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
archive_path = Path(run["archive"])
assert sha(archive_path.read_bytes()) == run["archive_sha256"]
with zipfile.ZipFile(archive_path) as archive:
    assert archive.testzip() is None
    names = archive.namelist()
    assert len(names) == len(set(names))
    assert archive.read("receipts/" + config["label"] + ".json") == receipt_path.read_bytes()
    log = archive.read("linux-gate/run-0001/pytest-B.log")
    assert sha(log) == run["raw_pytest_log_sha256"]
    summary = json.loads(archive.read("linux-gate/run-0001/summary.json"))
    assert summary == run["summary_body"]
    members = [{"path": n, "sha256": sha(archive.read(n)), "bytes": len(archive.read(n))} for n in names]
report = summary["steps"]["pytest-B"]["report"]
assert report["outcomes"] == ({"passed": 2} if mode == "fixed" else {"failed": 1, "passed": 1})
assert report["deselected"] == 0 and not report["skips"] and not report["skip_ids"]
timing = re.search(r"(?:2 passed|1 failed, 1 passed) in ([0-9.]+)s", log.decode())
assert timing is not None
proof = {
    "format": "p7.account4.paired-bootstrap-control.runtime-proof.v1",
    "mode": mode,
    "status": run["status"],
    "never_merge": True,
    "head": config["head"],
    "result": str(run_path),
    "result_sha256": sha(run_path.read_bytes()),
    "receipt": str(receipt_path),
    "receipt_sha256": sha(receipt_path.read_bytes()),
    "official_exit": receipt["exit"],
    "outcomes": report["outcomes"],
    "failures": report["failures"],
    "official_findings_preserved": summary["findings"],
    "pytest_seconds": float(timing.group(1)),
    "official_step_seconds": summary["steps"]["pytest-B"]["seconds"],
    "snapshot_seconds": summary["steps"]["snapshot"]["seconds"],
    "install_seconds": summary["steps"]["install"]["seconds"],
    "wall_seconds": run["receipted_wall_seconds"],
    "max_rss_kib": summary["max_rss_kib"],
    "archive": str(archive_path),
    "archive_sha256": sha(archive_path.read_bytes()),
    "CRC": "PASS",
    "byte_exact_members": members,
    "raw_log_sha256": sha(log),
    "identity": run["identity"],
    "index_held": True,
    "owned_freeze_absent": True,
    "owned_labeled_container_absent": True,
    "container_filter": "trader.linux-gate.label=" + config["label"],
    "original_hypothesis_file_selected": False,
    "speed_or_phase_claim": False,
}
(area / (mode.upper() + "_RUNTIME_PROOF.json")).write_text(json.dumps(proof, indent=2) + "\n")
print(json.dumps({k: proof[k] for k in ("mode", "status", "head", "official_exit", "outcomes", "pytest_seconds", "archive_sha256")}))
