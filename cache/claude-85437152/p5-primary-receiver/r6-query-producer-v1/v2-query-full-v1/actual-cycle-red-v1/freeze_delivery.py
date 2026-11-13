"""Freeze the exact type-only architecture remedy, with no product imports."""
from pathlib import Path
import ast
import difflib
import hashlib
import json

evidence = Path(__file__).parent
work = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
name = "src/trader/store/repos/paper.py"
original = (evidence / "original" / name).read_bytes()
candidate = (evidence / "candidate" / name).read_bytes()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha(original) == "f8ef49fc1425a061750d0dcbf32a3f8cf5ec25115c5f02040ad8ee45a2be5965"
assert sha(candidate) == "245c7f794ade7379125ba419288191044f9a2dfc3b554ed9b3c285cbecc70aed"
assert (work / name).read_bytes() == original
static = json.loads((evidence / "CYCLE_STATIC2.json").read_text(encoding="utf-8"))
assert all(static[key] for key in ("whole_module_AST_inverse", "whole_module_byte_inverse", "runtime_body_AST_exact", "runtime_body_source_bytes_exact", "runtime_body_recursive_bytecode_exact_excluding_lines", "physical_source_unchanged"))
for label in ("CYCLE_MYPY1", "CYCLE_MYPY2"):
    result = json.loads((evidence / (label + "_RESULT.json")).read_text(encoding="utf-8"))
    assert result["exit"] == 0 and result["identity_qualified"]

base = Path("//?/C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/DIAG-MODELS-ARCH-65E-A")
raw_actual = (base / "ACTUAL_pytest-A.log").read_bytes()
summary_actual = (base / "ACTUAL_summary.json").read_bytes()
assert sha(raw_actual) == "d443e56d0191f4dc80fda7f28b3157e0b8bf4079079492aaedf730759544fc96"
assert sha(summary_actual) == "379a38304ab78a760cdb88e1de8bf5cc185a09822a34e6710e3dd742e6c1ea7b"
lines = raw_actual.decode("utf-8").splitlines()
target = next(i for i, line in enumerate(lines) if line == "E         - .store -> .adapters (1 import)")
excerpt = "\n".join(f"{i + 1}: {lines[i]}" for i in range(max(0, target - 9), min(target + 3, len(lines)))) + "\n"
assert all(len(line) < 1000 for line in excerpt.splitlines())
(evidence / "ACTUAL_IMPORT_CYCLE_EXCERPT.txt").write_text(excerpt, encoding="utf-8")
tree = ast.parse(original.decode("utf-8"))
imports = [node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module == "trader.adapters.paper.venue"]
uses = [node for node in ast.walk(tree) if isinstance(node, ast.Name) and node.id == "PaperVenue"]
assert len(imports) == 1 and imports[0].lineno == 189
assert len(uses) == 1 and uses[0].lineno == 4222
cause = {
    "scope": "ONE actual import_contracts cycle edge; remaining actual architecture failures Root-owned",
    "raw_log": {"path": str(base / "ACTUAL_pytest-A.log"), "sha256": sha(raw_actual), "cycle_line": target + 1},
    "summary": {"path": str(base / "ACTUAL_summary.json"), "sha256": sha(summary_actual)},
    "actual_result": "1480PASS_8FAIL_CLEAN; no overall gate upgrade",
    "original_AST": {"paper_sha256": sha(original), "import_line": 189, "only_annotation_use": 4222},
    "original_runtime_auth_order": static["original_authentication_before_scope"],
    "6747a3": "Tool output chunk only, not an evidence artifact",
    "fix": "Remove type-only store->adapter import; private TYPE_CHECKING Protocol exposes existing readonly VenueScope only; original runtime body exact",
    "compatibility": "CYCLE_MYPY2: actual PaperVenue satisfies protocol and actual original Store call type-checks",
    "runtime": "UNRUN_PENDING_ROOT_ACTUAL_AFFECTED_ARCHITECTURE"
}
(evidence / "CAUSE.json").write_text(json.dumps(cause, indent=2) + "\n", encoding="utf-8")
patch = "".join(difflib.unified_diff(original.decode("utf-8").splitlines(keepends=True), candidate.decode("utf-8").splitlines(keepends=True), fromfile="a/" + name, tofile="b/" + name))
(evidence / "TYPE_ONLY_CYCLE.patch").write_text(patch, encoding="utf-8", newline="")
delivery = evidence / "delivery"
assert not delivery.exists()
target_path = delivery / name
target_path.parent.mkdir(parents=True)
target_path.write_bytes(candidate)
evidence_names = ["CLAIM.json", "CAUSE.json", "ACTUAL_IMPORT_CYCLE_EXCERPT.txt", "CYCLE_STATIC1.json", "CYCLE_STATIC1_FAILURE.json", "CYCLE_DELIVERY_PREPARATION_FAILURE1.json", "CYCLE_STATIC2.json", "CYCLE_MYPY1_START.json", "CYCLE_MYPY1_RESULT.json", "CYCLE_MYPY1.stdout.log", "CYCLE_MYPY1.stderr.log", "CYCLE_MYPY2_START.json", "CYCLE_MYPY2_RESULT.json", "CYCLE_MYPY2.stdout.log", "CYCLE_MYPY2.stderr.log", "static_cycle.py", "mypy_cycle.py", "type_compatibility.py", "freeze_delivery.py", "TYPE_ONLY_CYCLE.patch"]
pins = {path: sha((evidence / path).read_bytes()) for path in evidence_names}
ledger = {
    "owner": "/root/recovery_source", "root_source_claim": "b94c879ffc08b77cc035818869703c6538fd9850", "paper_lease": "95e2b8fbe10410a60482415c90057b843a3395e8",
    "actions": [
        "Read original physical f8ef and actual failure artifacts; frozen original snapshot/claim before cache candidate.",
        "Changed only type-checking block and one venue annotation; no E2 WIP merge or physical edits.",
        "CYCLE_STATIC1 Ruff0; AST inverse PASS; raw inverse-span proof failed. Failure preserved; corrected proof boundary only.",
        "CYCLE_STATIC2 Ruff format0/check0, exact whole AST/byte inverse, exact runtime body source/AST/recursive bytecode excluding line tables; original authentication before scope getter.",
        "CYCLE_MYPY1 Store+original Source PASS2 in frozen2089-file context, before/after identity qualified; physical f8ef unchanged.",
        "Metadata read used wrong CYCLE_MYPY1_stdout.log filename and returned exit1; corrected read to actual CYCLE_MYPY1.stdout.log, no check/source mutation.",
        "Static compatibility preparation corrected PaperSaved defining module to original trader_domain.paper_ports before any probe execution.",
        "CYCLE_MYPY2 actual PaperVenue->private Protocol plus original Store-call static relation PASS1, source/probe identity qualified; no runtime import.",
        "Initial delivery freeze exited1 before delivery: excerpt included long LINTER-PROVENANCE line beyond actual cycle block. Preserved failure receipt; bounded exact excerpt to cycle text only; no source/check changes.",
        "Freeze exact one-file delivery/patch and original raw cause pins; Root owns actual affected architecture rerun and integration."
    ],
    "E2": "PAUSED; prior76f4 WIP unchanged", "runtime": "NO_PYTEST_PRODUCT_IMPORT_DOCKER_NATIVE_SSH_GIT_OR_PHYSICAL_SOURCE_EDIT", "acceptance": "ACTUAL_AFFECTED_ARCHITECTURE_REMAIN_OPEN"
}
(evidence / "ACTION_LEDGER.json").write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
pins["ACTION_LEDGER.json"] = sha((evidence / "ACTION_LEDGER.json").read_bytes())
manifest = {"status": "CACHE_ONLY_STATIC_QUALIFIED_ACTUAL_ARCHITECTURE_UNRUN", "owner": "/root/recovery_source", "old": {name: sha(original)}, "delivery": {name: sha(candidate)}, "evidence": pins, "physical_source_unchanged": (work / name).read_bytes() == original, "integration": "Apply only TYPE_ONLY_CYCLE.patch against exact physical f8ef; no E2 WIP or other file replacement", "runtime": "Root must qualify actual affected architecture; no phase/gate completion claim"}
(evidence / "DELIVERY_MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"candidate": sha(candidate), "patch": pins["TYPE_ONLY_CYCLE.patch"], "cause": pins["CAUSE.json"], "ledger": pins["ACTION_LEDGER.json"], "manifest": sha((evidence / "DELIVERY_MANIFEST.json").read_bytes()), "physical_unchanged": manifest["physical_source_unchanged"]}))
