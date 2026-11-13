"""Freeze only after the actual isolated type check and its identity checks pass."""

import hashlib
import json
from pathlib import Path


HERE = Path(__file__).parent
WORK = Path("//?/C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
LOGICAL = "tests/unit/service/test_native_paper_query_lifecycle.py"


def pin(name):
    path = HERE / name
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


result_path = HERE / "FUNCTIONAL_COST_OFF_MYPY1_RESULT.json"
result = json.loads(result_path.read_text(encoding="utf-8"))
assert result["exit"] == 0 and result["identity_qualified"]
assert result["all_live_context_unchanged"] and result["all_snapshot_context_unchanged"]
assert not result["live_context_changes"] and not result["snapshot_context_changes"]
assert all(hashlib.sha256((WORK / name).read_bytes()).hexdigest() == value for name, value in result["context_dependencies"].items())
assert hashlib.sha256((WORK / LOGICAL).read_bytes()).hexdigest() == "4a63fea9b85f86c8c90eff2c4f35519dd9571533c7b9d33f6df7ba8c95bd46bb"
assert pin("candidate_query_lifecycle.py")["sha256"] == pin("delivery/" + LOGICAL)["sha256"] == "d815da26de99e02df9ca77307cd0fc2d37e677c64ceb7f208253e10c5a7e7dc2"
assert all(row["exit"] == 0 for row in json.loads((HERE / "STATIC1.json").read_text(encoding="utf-8")))
final = {
    "status": "CACHE_ONE_KEYWORD_STATIC_AND_TYPE_QUALIFIED_RUNTIME_UNRUN",
    "owner": "RootCodex01a1d35d / recovery_source / win-naji",
    "root_claim": pin("ROOT_CLAIM.json"),
    "initial_source_freeze": pin("SOURCE_FREEZE.json"),
    "logical": LOGICAL,
    "original_sha256": "4a63fea9b85f86c8c90eff2c4f35519dd9571533c7b9d33f6df7ba8c95bd46bb",
    "candidate": pin("candidate_query_lifecycle.py"),
    "delivery": pin("delivery/" + LOGICAL),
    "patch": pin("ONE_KEYWORD.patch"),
    "proof": pin("PROOF.json"),
    "static": pin("STATIC1.json"),
    "mypy": pin("FUNCTIONAL_COST_OFF_MYPY1_RESULT.json"),
    "mypy_start_full_context": pin("FUNCTIONAL_COST_OFF_MYPY1_START.json"),
    "mypy_stdout": pin("FUNCTIONAL_COST_OFF_MYPY1.stdout.log"),
    "mypy_stderr": pin("FUNCTIONAL_COST_OFF_MYPY1.stderr.log"),
    "current_root_source_context": result["root_reported_source_head"],
    "context_files": result["context_files"],
    "context_dependencies": result["context_dependencies"],
    "all_identity_and_live_snapshot_context_checks": "PASS",
    "scope": "Exactly observe_cost=False keyword in existing _genuine_query setting-chain call; whole RAW+AST inverse",
    "limits": ["no measured cure or observer cost attribution", "no changed funding max-age, horizon, deadline or production math", "one genuine refresh and all conservation proofs retained", "no runtime/product imports/Git/physical source writes"],
    "next": "Root literal integration then ONE commit selector; preserve R9 actual RED; previously passed Clock test not rerun",
    "phase_acceptance": "OPEN",
}
destination = HERE / "FINAL_FREEZE.json"
destination.write_text(json.dumps(final, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
ledger = {
    "prior_ledger": pin("ACTION_LEDGER.json"),
    "actions": [
        {"action": "Root announced physical R8 receiver ce466 integration b39 and stable context; type-check release", "source": "Root coordination message"},
        {"action": "Run mypy_current.py with isolated full current snapshot; no product imports", "exit": 0, "result": pin("FUNCTIONAL_COST_OFF_MYPY1_RESULT.json")},
        {"action": "Verify terminal result, all candidate/live/snapshot/context identities and static results; final freeze", "exit": 0},
    ],
    "preparation_failures": [],
    "runtime": "UNRUN",
}
(HERE / "ACTION_LEDGER_FINAL.json").write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"final_freeze": pin("FINAL_FREEZE.json"), "patch": pin("ONE_KEYWORD.patch"), "mypy": pin("FUNCTIONAL_COST_OFF_MYPY1_RESULT.json"), "ledger": pin("ACTION_LEDGER_FINAL.json"), "context_files": result["context_files"]}, ensure_ascii=True))
