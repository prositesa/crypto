"""Add observed four-leg evidence without altering the original static packet."""

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
static_raw = (HERE / "packet.json").read_bytes()
assert sha(static_raw) == "9f314a998f7ae8ba9fe836863fc4462994ffc3b99eb40e759fcdfad2c41f76c8"
packet = json.loads(static_raw)
for rel, h in packet["evidence_pins"].items():
    assert sha((HERE / rel).read_bytes()) == h
author = HERE / "fresh-four-completed-author-audit-v1.json"
assert sha(author.read_bytes()) == "90049e998468fcb9b817d66bcf8b10b7876cc399570d9c8d9cc7dd47fbf6b904"
audit = json.loads(author.read_bytes())
assert len(audit["four_legs"]) == 4 and len(audit["actual_collected_unique_nodeids"]) == 52
paths = ["fresh-runtime-root-grant-20261022.json", "source-static-completed-root-review.json", "source-static-independent-peer-r11-v1.json", "runtime-harness-preparation-v1.json", "run_fresh_four_v1.py", "run_fresh_inner_v1.py", "audit_fresh_four_v1.py", "fresh-four-completed-author-audit-v1.json", "build_fresh_runtime_packet_v1.py"]
for path in sorted((HERE / "fresh-runtime/run0001").rglob("*")):
    if path.is_file():
        paths.append(path.relative_to(HERE).as_posix())
pins = {rel: sha((HERE / rel).read_bytes()) for rel in paths}
out = HERE / "fresh-four-runtime-packet-v1.json"
assert not out.exists()
report = {
    "status": "FOUR_FRESH_LEGS_COMPLETED_PRIVATE_TEST_ONLY_ROOT_AND_INDEPENDENT_AUDITS_PENDING",
    "original_static_packet": {"path": "packet.json", "sha256": sha(static_raw), "all_original90_evidence_pins_still_exact": True},
    "grant_sha256": pins["fresh-runtime-root-grant-20261022.json"],
    "source_static_reviews": {"root": pins["source-static-completed-root-review.json"], "independent": pins["source-static-independent-peer-r11-v1.json"]},
    "observed": {"legs": audit["four_legs"], "each_unique_successful_IDs": 52, "same52IDs_each_leg": True, "function_families": 19, "failures_errors_skip_deselect_collectionfail_each": 0, "actual_IDs": audit["actual_collected_unique_nodeids"]},
    "source24_pins": packet["source_pins"],
    "source_provenance": "Identical source24 static snapshot and every fresh container; original21py+config raw exact at preparation and completed audit. NEW2 private fixture only. No project source/HF/SAME2/Git/sync/router changes; root owns whole980 freeze audit separately.",
    "runtime_provenance": "One sequential fresh container per amd64A/amd64B/arm64A/arm64B; existing pinned images, default HOME/uid1000, networknone/read-only/capdropall/no-new-privileges. Explicit --rootdir=/tmp/source before collection, original strictflags/-vv, unchanged pyproject; no original conftest exists in private closure, no metadata conftest shim or module aliases in runtime.",
    "raw_proof": "Subprocess stdout/stderr write_bytes; exact hook/JUnit raw bytes emitted through base64 and decoded without newline conversion. Full verbose IDs, hook collected/call/setup/teardown and JUnit independently agree. Source origins canonical and no core/harness imports.",
    "limits": "This is private test-only fake-byte-port52 evidence, not actual B8 implementation, phase/package opening, full project architecture/gate, old139/63/75/87 acceptance, real provider delivery/model receipt/admission/currentUTC/journal/risk/quorum/execution/economics. CFE-S01 actual owner remains NONCLEAR. Root+independent completed audits pending.",
    "causal7": "Plan remains in original packet; no mutant prepared/executed and no separate causal release yet.",
    "evidence_pins": pins
}
raw = (json.dumps(report, indent=2) + "\n").encode()
out.write_bytes(raw)
print(json.dumps({"path": str(out), "sha256": sha(raw), "evidence_pins": len(pins), "observed_each": 52, "legs": 4}))
