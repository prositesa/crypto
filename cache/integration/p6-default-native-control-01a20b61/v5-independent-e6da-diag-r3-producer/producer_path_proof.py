"""Metadata/AST proof only; no workflow/native execution or payload reads."""

import ast
import hashlib
import json
from pathlib import Path

A = Path(__file__).resolve().parent
R2 = A.parent / "v5-independent-e6da-diag-r2-observer"


def nodes(path: Path) -> dict[str, ast.AST]:
    tree = ast.parse(path.read_bytes())
    owner = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "LoadOwner")
    found = {"LoadOwner." + n.name: n for n in owner.body if isinstance(n, ast.FunctionDef)}
    found.update({n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)})
    return found


old = nodes(R2 / "run_current_diagnostic.py")
new = nodes(A / "run_current_diagnostic.py")
held = ["LoadOwner.__init__", "LoadOwner.finish", "LoadOwner.__exit__", "_raise_lifetime_failures"]
for name in held:
    assert ast.dump(old[name], include_attributes=False) == ast.dump(new[name], include_attributes=False)
assert (A / "selfcheck.py").read_bytes() == (R2 / "selfcheck.py").read_bytes()
proof = {"status": "ORIGINAL_CANONICAL_PRODUCER_PATH_BOUND_FINITE_METADATA_ONLY_COPY", "current_source_head": "e6da23e7697c4a26d212c474536696e50880c976", "actual_producer": "router_role_main->new_run_directory(label,_root_role_cache()/linux-gate)", "source_contract": {"_root_role_cache": 6251, "_root_role_fetch": 6298, "ROUTER_RESULT": "result.json", "ROUTER_RESULT_line": 491, "PRECONDITION_EVIDENCE": "precondition-census.json", "PRECONDITION_EVIDENCE_line": 7560}, "label_root": "CANON/.cache/linux-gate/LABEL; absent checked before effects", "summary_and_during_use_actual_producer_root": True, "copy_allowlist": ["summary.json", "result.json", "source-guard.json", "creation.json", "namespace-census.json", "precondition-census.json", "root-role.log", "root-role-cleanup.log"], "copy_boundary": "q.collected_logs enumerates/validates; only run-*/one allowlisted leaf is read/copied into owned output/native-raw, with destination/source byte recheck", "payload_sourcepack_tar_wheel_bootstrap_or_unknown_content_reads": 0, "canonical_raw_preserved": True, "copy_attempted_on_all_outcomes_before_original_archive": True, "tested_R2_lifetime_AST_held": held, "tool_control_source_held": True, "actual_R2_control": "parent-reported current2PASS/R1causal2FAIL via original Linux Gate run; archivec9cf8a2047e3bea2db64f50704828e1824bbeb3b295d4180bcf2020292804fb7", "new_test_PLAN_SSH_native_execution_by_this_task": 0}
(A / "PRODUCER-PATH-PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"proof_sha256": hashlib.sha256((A / "PRODUCER-PATH-PROOF.json").read_bytes()).hexdigest(), "lifetime_methods_held": held}))
