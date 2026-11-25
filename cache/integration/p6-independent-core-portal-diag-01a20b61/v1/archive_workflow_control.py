"""Record actual Linux tool-only causal controls and original owned cleanup."""

import hashlib
import importlib.util
import json
from pathlib import Path
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
O = A / "workflow-control"
command = json.loads((O / "COMMAND.json").read_bytes())
LABEL = command["label"]
frozen = Path(command["frozen"])
receipt_path = C / ".cache/integration/receipts" / (LABEL + ".json")
receipt = json.loads(receipt_path.read_bytes())
assert receipt["state"] == "TERMINAL" and receipt["exit"] == 0 and receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
assert receipt["scope"] == "DIAGNOSTIC_NOT_QUALIFYING"
raw = (receipt_path.parent / (LABEL + ".stdout.txt")).read_text(encoding="utf-8")
lines = [line.removeprefix("WORKFLOW-V5-LIFETIME ") for line in raw.splitlines() if line.startswith("WORKFLOW-V5-LIFETIME ")]
assert len(lines) == 1
actual = json.loads(lines[0])
assert actual["current"]["passed"] == 2 and actual["current"]["failed"] == 0
assert actual["original_R1"]["failed"] == 2 and actual["original_R1"]["passed"] == 0
summaries = list((frozen / ".cache/linux-gate" / LABEL).glob("run-*/summary.json"))
assert len(summaries) == 1
summary = json.loads(summaries[0].read_bytes())
assert summary["verdict"] == "GREEN" and not summary["findings"]
assert summary["machine"] == "x86_64" and summary["python"] == "3.14.8"
assert summary["steps"]["run"]["exit"] == 0
spec = importlib.util.spec_from_file_location("p6_workflow_control_original_qualify", C / "_wf/claude-85437152/qualify.py")
assert spec and spec.loader
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
archive, digest = q.archive_logs(O, frozen, LABEL)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and len(z.namelist()) == len(set(z.namelist()))
    members = len(z.namelist())
q.cleanup(frozen, C / ".cache/integration/frozen", Path(command["source"]), command["before"])
assert not q.receipt.present(frozen)
result = {"status": "ACTUAL_LINUX_WORKFLOW_LIFETIME_CURRENT2PASS_ORIGINAL_R1_CAUSAL2FAIL", "head": command["head"], "label": LABEL, "actual_control_report": actual, "source_module_SHA256": command["explicit_workflow_CACHE_files"], "original_receipt": str(receipt_path), "original_receipt_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest(), "archive": str(archive), "archive_sha256": digest, "CRC_unique_members_all_bytes_verified": members, "source_identity": receipt["identity"], "original_owned_freeze_removed": True, "scope": "workflow own threads and real filesystem failure only; not product/native/whole qualification", "product_tests_SSH_native_source_edits": False}
q.receipt.write_json(A / "WORKFLOW-LIFETIME-RESULT.json", result)
print(json.dumps({"status": result["status"], "archive_sha256": digest, "CRC_members": members, "owned_freeze_removed": True}))
