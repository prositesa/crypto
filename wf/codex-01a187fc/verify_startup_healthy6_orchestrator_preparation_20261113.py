"""Compile/read-pin preparation only; never import or execute the orchestrator."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "gate-orchestration-preparation-v1"
T = R / "_wf/codex-01a187fc/run_startup_vertical_healthy6_checked_20261113.py"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
raw = T.read_bytes()
tree = ast.parse(raw.decode("utf-8"), filename=str(T))
compile(tree, str(T), "exec")
constants = {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)}
pins = {
    "_wf/codex-01a187fc/run_p6_actual_source_counts_2511_2513_20261113.py": "04a8bb25014b4488f758c2d4a576842db2b449f26f5ba561ff3d08a19d72ae3e",
    "_wf/codex-01a187fc/run_image_failed2_bounded_20261113.py": "4ce1e3f0cf929456486fb5bff15c664ef193184faede25755cdb9308655b63c2",
    "_wf/codex-01a187fc/archive_current_bounded_x86.py": "da27eddebb3d608ec231938683bfdec6d5cb5fc914c00f7bc3376583aafc407c",
    "_wf/claude-85437152/pregate.py": "3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7",
    "_wf/claude-85437152/run_with_receipt.py": "845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db",
    "_wf/codex-01a187fc/run_nohc_source_pregate_20261112.py": "14b8d67fc1b57d744266f258c794220c1ab0f0ab66c54a0be27f80c38eea0267",
}
for name, expected in pins.items():
    assert expected in constants and sha((R / name).read_bytes()) == expected
inputs = {
    "CLAIM.json": "8d9381870da0ba416037cb3c4ab0ebcce3f7e78a5f90b8c19597398754bed263",
    "rpc2-denied-amendment-v1/CLAIM.json": "db4a7aa1ba70b8e4153dd716c8fbfabaccd163434de6d3510765e5925d5a6817",
    "healthy-first-controls-v1/SELECTORS.json": "28ba2a98d1c06695cf100c37db821a91a769bf9b92f45152afed856e6cc42a2d",
    "safebox-author-v1/rpc2-denied-implementation-v1/final-source-v1/FROZEN.json": "06a45f75d5552b0239f859b60e7e7d5fa996496b6dfdcc8f757adb62c1607123",
}
for name, expected in inputs.items():
    assert expected in constants and sha((B / name).read_bytes()) == expected
assert not (E / "PREPARATION.json").exists() and not (E / "FINAL_TOOL.py").exists()
(E / "FINAL_TOOL.py").write_bytes(raw)
assert (E / "FINAL_TOOL.py").read_bytes() == T.read_bytes() == raw
result = {
    "status": "AST_COMPILE_AND_LITERAL_PIN_CHECK_ONLY_NO_WORKFLOW_EXECUTION",
    "script": str(T), "script_sha256": sha(raw), "tool_pins": pins, "input_pins": inputs,
    "runtime": "UNRUN; no Git/source/HANDOFF/gate/test/native operation from preparation",
    "execution_barrier": "Root-released final Core10 packet SHA and final H/T/2513 required",
    "historical_preparation": [
        {"status": "UNEXECUTED_DRAFT_PIN_CORRECTION", "draft1_sha256": sha((E / "DRAFT1.py").read_bytes()),
         "detail": "Replaced an unmeasured full denial-claim pin with the actual SHA before AST preparation; original draft retained."},
        {"status": "READ_ONLY_OPTIONAL_PATH_ABSENT", "path": "root-companion-generic-oracle-v1/PROOF.json",
         "detail": "Optional read returned nonzero; no run/source effect or acceptance. Retained companion identity is checked from the original committed metadata instead."},
    ],
}
(E / "PREPARATION.json").write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"status": result["status"], "script_sha256": result["script_sha256"],
                  "preparation_sha256": sha((E / "PREPARATION.json").read_bytes())}))
