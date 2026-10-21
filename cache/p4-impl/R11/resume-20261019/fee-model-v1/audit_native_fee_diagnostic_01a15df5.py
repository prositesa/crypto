"""Read/hash a completed offline diagnostic; never execute its child or product."""

import hashlib
import json
from pathlib import Path


ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent
RUN = HERE / "native-fee-diagnostic-0001"
OUT = HERE / "independent-native-fee-diagnostic-review-01a15df5.json"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


assert not OUT.exists()
receipt_bytes = (RUN / "receipt.json").read_bytes()
assert sha(receipt_bytes) == "c872d9ea59737c96e7c102c4240ad7dff3f2f0751439b99d7c8ca04d6deae6ed"
receipt = json.loads(receipt_bytes)
raw = (RUN / "diagnostic.log").read_bytes()
assert sha(raw) == receipt["raw_log_sha256"]
lines = raw.decode("utf-8").splitlines()
diagnostics = [json.loads(line.removeprefix("R11-FEE-DIAGNOSTIC ")) for line in lines if line.startswith("R11-FEE-DIAGNOSTIC ")]
gates = [json.loads(line.removeprefix("LINUX-GATE-RESULT ")) for line in lines if line.startswith("LINUX-GATE-RESULT ")]
assert len(diagnostics) == len(gates) == 1
assert diagnostics[0] == receipt["diagnostic"] and gates[0] == receipt["gate_result"]
assert receipt["network"] is False and receipt["host_default_network_run_cli_used"] is False
assert receipt["no_added_container_env"] is True
assert receipt["container_exit"] == 0 and receipt["timed_out"] is False
assert gates[0]["python"] == "3.14.8" and gates[0]["machine"] == "x86_64"
assert set(gates[0]["steps"]) == {"snapshot", "install", "run"}
assert all(step["exit"] == 0 for step in gates[0]["steps"].values())
assert gates[0]["steps"]["snapshot"]["files"] == 966
assert gates[0]["steps"]["snapshot"]["skipped"] == 0
diagnostic = diagnostics[0]
assert diagnostic["link_count"] == 2492 and diagnostic["original_binding_current"] is False
assert diagnostic["original_risk_slots_current"] is True and diagnostic["activation_present"] is True
assert diagnostic["same_repository_root_after_read_checks"] is True
assert diagnostic["owner_fee_rates_is_none"] is True
assert diagnostic["financial_evaluation_commit_or_test_execution"] is False
assert diagnostic["direct_original_fee_check"] == {
    "exception_type": "PaperConfigurationUnavailable",
    "message": "owned fee model original association changed",
}
assert diagnostic["link_mismatches"] == [
    {"held_link_fields_same": True, "name": "alive", "original_storage_value_same": False},
    {"held_link_fields_same": True, "name": "stage", "original_storage_value_same": False},
]
freeze_bytes = (HERE / "focused-repair-before.json").read_bytes()
assert sha(freeze_bytes) == receipt["freeze_sha256"] == "07e443f6fd6fa401c4b4cd7be2d8c10dce25386b7d9f2aff3e6344d1f55791ab"
pins = json.loads(freeze_bytes)["pins"]
assert len(pins) == 965
current = {name: sha((ROOT / name).read_bytes()) for name in pins}
assert current == pins
script = (HERE / "diagnose_native_fee_01a15df5.py").read_bytes()
assert sha(script) == "1d192015bcde7f84f54fb53ce48378707b20e5db564f434edbe7ac314f5422d8"
review = {
    "schema": "same-r11-independent-native-fee-diagnostic-review-v1",
    "reviewer": "/root/r11_next_review",
    "scope": "Completed receipt/raw/script/source hash and JSON read only; no diagnostic rerun, product imports, tests or tracked mutation.",
    "diagnostic_receipt_sha256": sha(receipt_bytes), "raw_sha256": sha(raw),
    "reviewed_diagnostic_script_sha256": sha(script), "source_freeze_sha256": sha(freeze_bytes),
    "all965_source_bytes_current_exact": current == pins,
    "raw_markers_exact_receipt": True, "reported_offline_network_false": True,
    "diagnostic": diagnostic,
    "conclusion": "Evidence isolates legitimate completed initialization lifecycle links alive/stage as the two mismatches among2492; risk slots and held link wrapper identities remain exact. This diagnoses source unavailability and proves no financial oracle or successful commit.",
    "limits": "No assertion that a future retained-mode fix is safe or that finalizer execution is unforgeable against arbitrary private-memory writes. Existing RED financial tests and full gate remain incomplete."
}
OUT.write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(OUT), "sha256": sha(OUT.read_bytes()), "all965_exact": current == pins}))
