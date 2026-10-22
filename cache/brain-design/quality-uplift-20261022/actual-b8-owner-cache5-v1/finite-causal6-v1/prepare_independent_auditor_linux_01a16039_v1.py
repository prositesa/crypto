"""Pin/parse the future execution auditor without invoking it or inspecting future runtime."""

import ast
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
B8 = HERE.parent
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
read = lambda path: json.loads(path.read_bytes())
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2) + "\n").encode())
assert sha(HERE / "preparation-packet-v1.json") == "71be71105c319454ebb18e3c66e258106d49deb5c307d3189c1da176fec3c10d"
assert sha(HERE / "preparation-independent-source-harness-review-worker-v1.json") == "fd367824e18eb72bed433e00be2f65741c2e4d537dca3ef07d72f1f613f400d1"
prep = read(HERE / "preparation-packet-v1.json")
evidence = read(HERE / prep["evidence_pins_file"])
assert sha(HERE / prep["evidence_pins_file"]) == prep["evidence_pins_sha256"]
assert len(evidence) == prep["evidence_pins_count"] == 203
for relative, expected in evidence.items():
    path = (HERE / relative).resolve()
    assert path.is_relative_to(HERE) and sha(path) == expected
plan = read(HERE / "runtime-plan-v1.json")
assert len(plan["cases"]) == 6 and [case["id"] for case in plan["cases"]] == ["BC01", "BC02", "BC03", "BC04", "BC05", "BC06"]
assert plan["architecture"] == "amd64" and plan["leg"] == "A"
auditor = HERE / "audit_completed_execution_linux_01a16039_v1.py"
raw = auditor.read_bytes()
tree = ast.parse(raw, filename=auditor.name)
imports = [node.module if isinstance(node, ast.ImportFrom) else alias.name
    for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))
    for alias in (node.names if isinstance(node, ast.Import) else [None])]
assert not any(name and (name.startswith("trader") or name.split(".")[0] in {"subprocess", "socket", "pytest", "httpx", "requests"}) for name in imports)
assert b'--root-announced-terminal' in raw and b'--announced-terminal-sha256' in raw and b'--announced-host-sha256' in raw
guard_fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "current_guard_hashes_only")
assert not any(isinstance(node, ast.Constant) and type(node.value) is int and node.value in {981, 983} for node in ast.walk(guard_fn))
baseline = read(B8 / "fresh-runtime/epoch-1792657970823371700/amd64-A/proof.json")
passed = {row["nodeid"] for row in baseline["phase_reports"] if row["when"] == "call" and row["outcome"] == "passed"}
assert len(passed) == 63 and baseline["pytest_exit"] == 1
assert all(case["nodeid"] in passed for case in plan["cases"])
history = HERE / "auditor-history/prepared-draft-before-XML-message-correction/audit_completed_execution_linux_01a16039_v1.py"
metadata = {"status": "FUTURE_FINITE_CAUSAL6_EXECUTION_AUDITOR_PREPARED_UNEXECUTED",
    "auditor": auditor.name, "auditor_sha256": sha(auditor),
    "preparation_packet_sha256": sha(HERE / "preparation-packet-v1.json"),
    "independent_worker_source_harness_review_sha256": sha(HERE / "preparation-independent-source-harness-review-worker-v1.json"),
    "original_preparation203pins_checked": True,
    "future_invocation_only_after_root_announced_terminal": "C:/Python314/python.exe -I audit_completed_execution_linux_01a16039_v1.py --root-announced-terminal --epoch <absolute root-announced finite-causal6/runtime/epoch> --announced-terminal-sha256 <root-announced SHA> --announced-host-sha256 765e86729d74c86ea39a66318a87aeb04d2cfcf0d2afbf32e2990fcbff173088",
    "future_requirements": ["Root supplies completed epoch/terminalSHA/exacthost, no automatic polling or partial reads.",
        "All original preparation203pins, six immutable30-source mutants, independent byte reconstruction+singleASTinverse, original29/frozen29/runtime30 and failed65 raw retained.",
        "Only6 ordered AMD-A single-node jobs; complete setup/call/teardown, exact vv/collection/XML nodeID, original full config/conftest/profile/security/source beforeafter.",
        "Intended kill requires selected original baselinePASS and callFAIL at final actual traceback source frame/statement/class/message plus matching XML failure message. No later assertion credit.",
        "PASS means survivor/equivalence/otherguard with zero kill; unexpected call/infra/source/metadata/absence failure zero-credit and report findings. Original65 overallRED never relabelledGREEN.",
        "Dynamic currentactual guard filecount and SAME2 hash-only verified from fresh root release; no obsolete981 or forecast983 hardcode, no Git calls by auditor.",
        "Owned exact-name query receipts, timeout kill30/query30 and absence required; original hard300/mountcaps no changes.",
        "Overall all-six-classified is not six kills. Not-run remainder recorded on stop; no retry/adoption/phase authority."],
    "draft_metadata_correction_preserved": {"path": str(history.relative_to(HERE)), "sha256": sha(history),
        "reason": "Existing completed original pytest XML has failure message attributes, not a type attribute. Initial unexecuted draft used type; final uses XML message plus last raw traceback frame. No audit/runtime was run to discover or correct this.",
        "evidence_used": "Existing immutable original AMD-A failed65 report.xml only"},
    "independence": "Original B8 author; future execution-artifact auditor independent of r11 finite mutation/harness/execution author. Existing original root/worker/source peers remain separate.",
    "actualguard_current_HEAD_SAME2_frozen_or_read": False,
    "auditor_execution_product_import_pytestcollection_runtime_or_git": 0,
    "helper_sha256": sha(Path(__file__)),
    "limits": "No general hostile traceback authenticity proof, no actual package/CFE-S01/Clock/UTC/READY/STRONG/financial authority. Root still owns finite source/harness review and separate runtime release."}
out = HERE / "independent-execution-auditor-prepared-linux-01a16039-v1.json"
assert not out.exists()
write(out, metadata)
print(json.dumps({"preparation_sha256": sha(out), "auditor_sha256": sha(auditor), "execution": 0}))
