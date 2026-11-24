"""Read and preserve the terminal official archive without product imports."""
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path("C:/Users/NSDAA/CRYPTO")
LABEL = "P6-DEFAULT-H3-4C23-B-20261124"
AREA = ROOT / ".cache/integration/p6-phase-join-01a20b61/4c-terminal-inspection-v1"
AREA.mkdir(exist_ok=True)
result_path = ROOT / f".cache/integration/qualifications/{LABEL}/result.json"
result_raw = result_path.read_bytes()
result = json.loads(result_raw)
archive = Path(result["archive"])
archive_raw = archive.read_bytes()
assert hashlib.sha256(archive_raw).hexdigest() == result["archive_sha256"]
assert result["status"] == "RED" and result["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
assert result["worktree_removed"] is True and not Path(result["frozen"]).exists()
receipt_raw = Path(result["receipt"]).read_bytes()
receipt = json.loads(receipt_raw)
assert receipt["state"] == "TERMINAL" and receipt["exit"] == 1
assert receipt["before"]["head"] == receipt["after"]["head"] == result["head"]
assert not receipt["before"]["status_porcelain"] and not receipt["after"]["status_porcelain"]
with zipfile.ZipFile(archive) as bundle:
    assert bundle.testzip() is None
    names = bundle.namelist()
    assert len(names) == len(set(names))
    assert bundle.read(f"receipts/{LABEL}.json") == receipt_raw
    summary_raw = bundle.read("linux-gate/run-0001/summary.json")
    log_raw = bundle.read("linux-gate/run-0001/pytest-B.log")
summary = json.loads(summary_raw)
assert summary["head"] == result["head"] and summary["verdict"] == "RED"
report = summary["steps"]["pytest-B"]["report"]
assert len(report["failures"]) == report["outcomes"]["failed"] == 90
modules = {}
for failure in report["failures"]:
    modules.setdefault(failure["id"].split("::")[0], []).append(failure)
for filename, raw in (("summary.json", summary_raw), ("pytest-B.log", log_raw),
                      ("receipt.json", receipt_raw), ("result.json", result_raw)):
    (AREA / filename).write_bytes(raw)
inspection = {
    "status": "TERMINAL_RED_ARCHIVE_VERIFIED_NO_PHASE_ACCEPTANCE",
    "head": result["head"], "base": result["base"],
    "archive_sha256": result["archive_sha256"], "crc_members": len(names),
    "outcomes": report["outcomes"], "seconds": summary["steps"]["pytest-B"]["seconds"],
    "receipt_terminal": True, "source_clean_unchanged": True, "owned_freeze_absent": True,
    "modules": {path: len(rows) for path, rows in modules.items()},
    "files": {name: hashlib.sha256((AREA / name).read_bytes()).hexdigest()
              for name in ("summary.json", "pytest-B.log", "receipt.json", "result.json")},
    "A": "NOT_LAUNCHED_B_RED", "native": "NOT_LAUNCHED_B_RED",
}
(AREA / "INSPECTION.json").write_text(json.dumps(inspection, sort_keys=True, indent=2) + "\n", encoding="utf-8")
(AREA / "FAILURES-BY-MODULE.json").write_text(json.dumps(modules, sort_keys=True, indent=2) + "\n", encoding="utf-8")
print(json.dumps(inspection, sort_keys=True))
