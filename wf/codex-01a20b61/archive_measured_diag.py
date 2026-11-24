"""Use the original archive helper for a terminal diagnostic, preserving attached source."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
parser = argparse.ArgumentParser()
parser.add_argument("source", type=Path)
parser.add_argument("label")
parser.add_argument("--head", required=True)
args = parser.parse_args()
area = C / ".cache/integration/diagnostics" / args.label
data = json.loads((area / "diagnostic.json").read_bytes())
assert data["status"] == "DIAGNOSTIC_NOT_QUALIFYING" and "exit" in data
assert data["head"] == data["head_after"] == args.head
assert not data["status_before"] and not data["status_after"]
head = subprocess.check_output(["git", "-C", str(args.source), "rev-parse", "HEAD"]).decode().strip()
assert head == args.head
assert not subprocess.check_output(["git", "-C", str(args.source), "status", "--porcelain"])
summaries = list((args.source / ".cache/linux-gate" / args.label).glob("run-*/summary.json"))
assert len(summaries) == 1
summary = json.loads(summaries[0].read_bytes())
assert summary["head"] == args.head
assert summary["verdict"] == ("GREEN" if data["exit"] == 0 else "RED")
spec = importlib.util.spec_from_file_location("measured_original_qualify", C / "_wf/claude-85437152/qualify.py")
assert spec and spec.loader
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
archive, sha256 = q.archive_logs(area, args.source, args.label)
containers = subprocess.check_output([
    "docker", "ps", "-a", "--filter", "label=trader.linux-gate.label=" + args.label,
    "--format", "{{.ID}}",
]).decode().splitlines()
report = summary["steps"]["pytest-B"]["report"]
inspection = {"status": "DIAGNOSTIC_ARCHIVED_NOT_QUALIFYING", "label": args.label,
              "head": args.head, "verdict": summary["verdict"], "outcomes": report["outcomes"],
              "seconds": summary["steps"]["pytest-B"]["seconds"],
              "archive": str(archive), "archive_sha256": sha256,
              "source_clean_unchanged": True, "remaining_owned_containers": containers,
              "attached_source_retained": True, "owned_freeze_created": False,
              "phase_native_release_deploy": "OPEN"}
destination = area / "ROOT-ARCHIVE-INSPECTION.json"
assert not destination.exists()
destination.write_text(json.dumps(inspection, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps(inspection))
for failure in report.get("failures", []):
    print(json.dumps({"id": failure["id"], "fingerprint": failure["fingerprint"], "lines": failure["lines"][:10]}))
assert not containers
