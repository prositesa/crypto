"""Inspect/archive original current component facts and clean only its freeze."""

import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import zipfile

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
O = A / "x86"
facts = json.loads((O / "FROZEN-INPUT.json").read_bytes())
frozen = Path(facts["frozen"])
LABEL = facts["label"]
HEAD = facts["head"]
receipt_path = C / ".cache/integration/receipts" / (LABEL + ".json")
receipt = json.loads(receipt_path.read_bytes())
assert receipt["state"] == "TERMINAL" and receipt["exit"] == 0
assert receipt["scope"] == "DIAGNOSTIC_NOT_QUALIFYING"
assert receipt["identity"] == "PROVEN_CLEAN_AND_UNCHANGED"
assert receipt["before"]["head"] == receipt["after"]["head"] == HEAD
assert receipt["before"]["detached"] and receipt["after"]["detached"]
summaries = list((frozen / ".cache/linux-gate" / LABEL).glob("run-*/summary.json"))
assert len(summaries) == 1
summary = json.loads(summaries[0].read_bytes())
assert summary["head"] == HEAD and summary["verdict"] == "GREEN" and not summary["findings"]
report = summary["steps"]["pytest-B"]["report"]
assert report["outcomes"] == {"passed": 130} and not report["failures"]
assert not report["skips"] and report["deselected"] == 0
containers = subprocess.check_output(["docker", "ps", "-a", "--filter", "label=trader.linux-gate.label=" + LABEL, "--format", "{{.ID}}"]).decode().splitlines()
assert not containers
spec = importlib.util.spec_from_file_location("p6_component_original_qualify", C / "_wf/claude-85437152/qualify.py")
assert spec and spec.loader
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
assert q.receipt.unchanged(facts["frozen_before"], q.receipt.ident(frozen))
operation = {"scope": "CURRENT_COMPONENT_DIAGNOSTIC_FACTS_ONLY", "head": HEAD, "label": LABEL, "outcomes": report["outcomes"], "actual_x86_machine": summary["machine"], "actual_x86_python": summary["python"], "original_receipt_path": str(receipt_path), "original_receipt_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest(), "original_summary_path": str(summaries[0]), "original_summary_sha256": hashlib.sha256(summaries[0].read_bytes()).hexdigest(), "selectors": facts["selectors"], "source_identity": receipt["identity"], "remaining_owned_containers": containers, "full_qualifying_B_A_or_phase_accepted": False}
q.receipt.write_json(O / "OPERATION.json", operation)
archive, digest = q.archive_logs(O, frozen, LABEL)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None and len(z.namelist()) == len(set(z.namelist()))
    names = z.namelist()
    raw_summaries = [n for n in names if n.endswith("/summary.json")]
    assert len(raw_summaries) == 1
    assert json.loads(z.read(raw_summaries[0])) == summary
    archived_receipts = [n for n in names if n.startswith("receipts/") and n.endswith(".json")]
    assert len(archived_receipts) == 1 and json.loads(z.read(archived_receipts[0])) == receipt
    crc_members = len(names)
q.cleanup(frozen, C / ".cache/integration/frozen", Path(facts["source"]), facts["frozen_before"])
assert not q.receipt.present(frozen)
result = {**operation, "status": "CURRENT_COMPONENT_X86_DIAG_GREEN_130_ORIGINAL_RECEIPT_ARCHIVED_OWNED_FREEZE_REMOVED", "archive": str(archive), "archive_sha256": digest, "CRC_unique_members_all_bytes_verified": crc_members, "receipt_path": str(receipt_path), "receipt_sha256": hashlib.sha256(receipt_path.read_bytes()).hexdigest(), "archived_summary_member": raw_summaries[0], "archived_receipt_member": archived_receipts[0], "frozen_input_removed_by_original_q_cleanup": True, "healthy_old160_4_16_not_relabelled": True, "native_component_next_step": "Root decision permits original Core/Portal test-target component DIAG with actual current bindings; this record is not a new acceptance grant", "whole_B180_A141_HYG11_PAPER_productionBudgets_None": "OPEN"}
q.receipt.write_json(A / "X86-COMPONENT-RESULT.json", result)
print(json.dumps({"status": result["status"], "head": HEAD, "outcomes": report["outcomes"], "archive": str(archive), "archive_sha256": digest, "CRC_members": crc_members, "owned_freeze_removed": True}))
