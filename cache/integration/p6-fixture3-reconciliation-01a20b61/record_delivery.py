"""Persist terminal workflow evidence and verify the compact delivery archive."""

import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

CANON = Path("C:/Users/NSDAA/CRYPTO")
ROOT = CANON / ".claude/worktrees/p6-fixture3-01a20b61"
AREA = Path(__file__).parent
LABEL = "P6-FIXTURE3-F3B8-B-20261124"
QUAL = CANON / ".cache/integration/qualifications" / LABEL
RESULT = json.loads((QUAL / "result.json").read_text(encoding="utf-8"))
RECEIPT = CANON / ".cache/integration/receipts" / f"{LABEL}.json"
receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))
proof = json.loads((AREA / "SOURCE_GUARD.json").read_text(encoding="utf-8"))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=True).stdout


assert receipt["state"] == "TERMINAL" and receipt["exit"] == 1
assert RESULT["identity"] == receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
assert RESULT["worktree_removed"] is True and not Path(RESULT["frozen"]).exists()
official_archive = Path(RESULT["archive"])
assert sha(official_archive) == RESULT["archive_sha256"]
with zipfile.ZipFile(official_archive) as saved:
    assert saved.testzip() is None
    summary = json.loads(saved.read("linux-gate/run-0001/summary.json"))
report = summary["steps"]["pytest-B"]["report"]
assert report["outcomes"] == {"failed": 1, "passed": 467}
assert report["failures"][0]["fingerprint"] == "93d36aa6c5a24dd7905451668dcd5fc7da44d9ded8cf58cebd3556c141d24ece"
assert len(report["failures"]) == 1 and report["deselected"] == 0
pregate = (QUAL / "pregate.stdout.txt").read_text(encoding="utf-8")
assert "PREGATE GREEN (static)" in pregate and "PREGATE-LEG-A []" in pregate
assert git("status", "--porcelain").strip() == b""
returned = git("rev-parse", "HEAD").decode().strip()
assert git("rev-parse", "origin/codex/p6-fixture3-reconciliation-01a20b61").decode().strip() == returned
for relative, row in proof["files"].items():
    assert sha(ROOT / relative) == row["after_sha256"]
    assert git("diff", RESULT["head"], returned, "--", relative) == b""
assert git("diff", "59016bd750c82c31467cf7a4bf73207fda908a67", RESULT["head"], "--", "src/trader/sys/service/paper_service.py") == b""
inventory = subprocess.run(["docker", "ps", "-a", "--format", "{{.ID}} {{.Names}} {{.Status}}"], capture_output=True, check=True).stdout.decode()
assert not inventory.strip()
delivery = {
    "status": "BOUNDED_FIXTURE_REPAIR_DELIVERED_AGGREGATE_QUALIFICATION_RED",
    "branch": "codex/p6-fixture3-reconciliation-01a20b61",
    "returned_clean_pushed_head": returned,
    "qualified_exact_source_head": RESULT["head"],
    "base": RESULT["base"],
    "after_qualification_delta": "HANDOFF result only; all three test bytes unchanged",
    "source_guard_sha256": sha(AREA / "SOURCE_GUARD.json"),
    "files": proof["files"],
    "static": {"pregate_exit": RESULT["pregate_exit"], "strict_mypy_files": 3, "mypy_report": str(CANON / ".cache/integration/pregate-reports/mypy-f3b87baccf-43mk6e7i")},
    "linux_B": {"label": LABEL, "outcomes": report["outcomes"], "pytest_seconds": 73.15, "required_scope": RESULT["required"], "receipt": str(RECEIPT), "receipt_sha256": sha(RECEIPT), "identity": receipt["identity"], "failures": report["failures"]},
    "required_A": {"status": "NOT_REQUIRED", "selected": [], "authority": "official PREGATE-LEG-A []"},
    "archive": {"path": str(official_archive), "sha256": sha(official_archive), "CRC": "verified"},
    "cleanup": {"qualification_freeze_removed": True, "docker_inventory": inventory, "source_worktree": "retained for Root integration; no nested/shared cache deletion"},
    "custody": "returned to Root integration; same integrated review and P5 producer/reference-contract resolution pending",
    "remaining_cause": "H3 references scanner sees retained Httpx2Transport import/type-check in unchanged paper_service.py; preceding constructor-call assertions pass. Outside released fixture-only scope; no allowance/assertion relaxed.",
    "native_or_phase_or_installed_schema_acceptance": False,
}
target = AREA / "SOURCE-DELIVERY.json"
target.write_text(json.dumps(delivery, indent=2) + "\n", encoding="utf-8")
(AREA / "REPAIR.full-index.patch").write_bytes(git("diff", "--full-index", "--binary", RESULT["base"], RESULT["head"], "--", *proof["files"]))
files = {
    "SOURCE-DELIVERY.json": target,
    "SOURCE_GUARD.json": AREA / "SOURCE_GUARD.json",
    "source_guard.py": AREA / "source_guard.py",
    "record_delivery.py": Path(__file__),
    "REPAIR.full-index.patch": AREA / "REPAIR.full-index.patch",
    "qualification/result.json": QUAL / "result.json",
    "qualification/pregate.stdout.txt": QUAL / "pregate.stdout.txt",
    "qualification/pregate.stderr.txt": QUAL / "pregate.stderr.txt",
    "qualification/receipt.json": RECEIPT,
    "static/mypy.stdout.txt": CANON / ".cache/integration/pregate-reports/mypy-f3b87baccf-43mk6e7i/stdout.txt",
    "static/mypy.stderr.txt": CANON / ".cache/integration/pregate-reports/mypy-f3b87baccf-43mk6e7i/stderr.txt",
    "static/mypy.source.json": CANON / ".cache/integration/pregate-reports/mypy-f3b87baccf-43mk6e7i/source.json",
}
archive = AREA / "SOURCE-DELIVERY.zip"
before = {name: sha(path) for name, path in files.items()}
with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as saved:
    for name, path in files.items():
        saved.write(path, name)
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None and set(saved.namelist()) == set(files)
    assert {name: hashlib.sha256(saved.read(name)).hexdigest() for name in files} == before
assert {name: sha(path) for name, path in files.items()} == before
archive_record = {"path": str(archive), "sha256": sha(archive), "members": before, "byte_readback_CRC": "verified", "delivery_sha256": sha(target)}
(AREA / "ARCHIVE.json").write_text(json.dumps(archive_record, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"delivery": str(target), "delivery_sha256": sha(target), "archive": str(archive), "archive_sha256": sha(archive), "returned_clean_pushed_head": returned}))
