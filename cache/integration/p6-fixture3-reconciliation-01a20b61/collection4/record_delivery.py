"""Record terminal collection evidence; no product or test execution."""
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

CANON = Path("C:/Users/NSDAA/CRYPTO")
ROOT = CANON / ".claude/worktrees/p6-fixture3-01a20b61"
AREA = Path(__file__).parent
LABEL = "P6-COLLECTION4-9BD9-B-20261124"
QUAL = CANON / ".cache/integration/qualifications" / LABEL
receipt_path = CANON / ".cache/integration/receipts" / f"{LABEL}.json"
result = json.loads((QUAL / "result.json").read_text(encoding="utf-8"))
receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
guard = json.loads((AREA / "SOURCE_GUARD.json").read_text(encoding="utf-8"))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=True).stdout


assert result["status"] == "GREEN" and receipt["state"] == "TERMINAL" and receipt["exit"] == 0
assert result["identity"] == receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
assert result["worktree_removed"] is True and not Path(result["frozen"]).exists()
assert sha(Path(result["archive"])) == result["archive_sha256"]
with zipfile.ZipFile(result["archive"]) as saved:
    assert saved.testzip() is None
    summary = json.loads(saved.read("linux-gate/run-0001/summary.json"))
report = summary["steps"]["pytest-B"]["report"]
assert report["outcomes"] == {"passed": 71} and report["deselected"] == 0
assert report["failures"] == [] and report["skips"] == {}
pregate = (QUAL / "pregate.stdout.txt").read_text(encoding="utf-8")
assert "PREGATE GREEN (static)" in pregate and "PREGATE-LEG-A []" in pregate
assert result["required"] == [guard["path"]]
head = git("rev-parse", "HEAD").decode().strip()
assert git("status", "--porcelain").strip() == b""
assert git("rev-parse", "origin/codex/p6-fixture3-reconciliation-01a20b61").decode().strip() == head
assert sha(ROOT / guard["path"]) == guard["after_sha256"]
assert git("diff", result["head"], head, "--", guard["path"]) == b""
assert git("diff", guard["base"], head, "--", "src", "tests/hardening/h3/test_write_paths.py", "tests/unit/binance_market/test_market_client.py", "tests/unit/binance_read/test_scope_law.py") == b""
inventory = subprocess.run(["docker", "ps", "-a", "--format", "{{.ID}} {{.Names}} {{.Status}}"], capture_output=True, check=True).stdout.decode()
delivery = {
    "status": "CURRENT_SOURCE_COLLECTION_DELTA_GREEN_CUSTODY_RETURNED_TO_ROOT",
    "returned_clean_pushed_head": head,
    "qualified_exact_source_head": result["head"],
    "base": result["base"],
    "branch": "codex/p6-fixture3-reconciliation-01a20b61",
    "after_qualification_delta": "HANDOFF result only; all test and product source bytes unchanged",
    "source_guard_sha256": sha(AREA / "SOURCE_GUARD.json"),
    "path": guard["path"],
    "before_sha256": guard["before_sha256"],
    "after_sha256": guard["after_sha256"],
    "retained_definitions": guard["definitions"],
    "retained_assertions_AST_held": guard["retained_assertions_AST_held"],
    "linux_B": {"label": LABEL, "outcomes": report["outcomes"], "pytest_seconds": 2.20, "receipt_sha256": sha(receipt_path), "identity": receipt["identity"], "required_scope": result["required"], "no_skips_or_deselections": True},
    "required_A": {"status": "NOT_REQUIRED", "selected": [], "authority": "official PREGATE-LEG-A []"},
    "static": {"full_pregate_exit": result["pregate_exit"], "strict_mypy_files": 1, "report": str(CANON / ".cache/integration/pregate-reports/mypy-9bd90a747b-mx3q0oy0")},
    "archive": {"path": result["archive"], "sha256": result["archive_sha256"], "byteCRC": "verified"},
    "cleanup": {"owned_qualification_freeze_removed": True, "runner": "official --rm Docker lifecycle terminal", "docker_inventory_at_read": inventory, "unrelated_jobs": "preserved; no global-empty claim", "source_worktree": "retained for Root integration"},
    "prior_fixture3": {"source_bytes": "held", "qualification": "467PASS/1 known H3 reference RED; unchanged evidence reused, no replay or upgrade", "archive_sha256": "b873cb6d557ad669cb424a68711b3ffbb88f964ac4788e3ad5a9d45d277c133a"},
    "custody": "returned to Root for same integrated review and final integration",
    "H3_or_product_edits": False,
    "native_or_phase_acceptance": False,
}
output = AREA / "SOURCE-DELIVERY.json"
output.write_text(json.dumps(delivery, indent=2) + "\n", encoding="utf-8")
patch = AREA / "COLLECTION4.full-index.patch"
patch.write_bytes(git("diff", "--full-index", "--binary", result["base"], result["head"], "--", guard["path"]))
files = {"SOURCE-DELIVERY.json": output, "SOURCE_GUARD.json": AREA / "SOURCE_GUARD.json", "adopt_and_prove.py": AREA / "adopt_and_prove.py", "record_delivery.py": Path(__file__), "COLLECTION4.full-index.patch": patch, "qualification/result.json": QUAL / "result.json", "qualification/receipt.json": receipt_path, "qualification/pregate.stdout.txt": QUAL / "pregate.stdout.txt", "qualification/pregate.stderr.txt": QUAL / "pregate.stderr.txt"}
mypy = CANON / ".cache/integration/pregate-reports/mypy-9bd90a747b-mx3q0oy0"
for name in ("stdout.txt", "stderr.txt", "source.json"):
    files["mypy/" + name] = mypy / name
digests = {name: sha(path) for name, path in files.items()}
archive = AREA / "SOURCE-DELIVERY.zip"
with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as saved:
    for name, path in files.items():
        saved.write(path, name)
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None and set(saved.namelist()) == set(files)
    assert {name: hashlib.sha256(saved.read(name)).hexdigest() for name in files} == digests
assert {name: sha(path) for name, path in files.items()} == digests
archive_record = {"path": str(archive), "sha256": sha(archive), "members": digests, "byte_readback_CRC": "verified", "delivery_sha256": sha(output)}
(AREA / "ARCHIVE.json").write_text(json.dumps(archive_record, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"head": head, "delivery_sha256": sha(output), "archive_sha256": sha(archive), "receipt_sha256": sha(receipt_path)}))
