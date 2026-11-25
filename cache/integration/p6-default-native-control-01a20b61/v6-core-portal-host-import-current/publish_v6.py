"""Archive immutable CACHE source/static; never import or run workflow/product code."""

import ast
import hashlib
import json
import zipfile
from pathlib import Path

A = Path(__file__).resolve().parent
R = A.parent / "v5-independent-e6da-diag-r3-producer"


def pin(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def definitions(path: Path) -> dict[str, str]:
    tree = ast.parse(path.read_bytes())
    return {n.name: ast.dump(n, include_attributes=False) for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}


for name in ("native_courier.py", "native_bindings.py", "run_current_diagnostic.py"):
    assert definitions(A / name) == definitions(R / name), name
for name in ("native_timing_projection.py", "selfcheck.py"):
    assert (A / name).read_bytes() == (R / name).read_bytes(), name
static = json.loads((A / "STATIC.json").read_bytes())
assert static["status"] == "CACHE_STATIC_GREEN"
for name, digest in static["files"].items():
    assert pin(A / name) == digest
ready_ast = ast.parse((A / "component_ready.py").read_bytes())
literal = {n.targets[0].id: ast.literal_eval(n.value) for n in ready_ast.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in {"HEAD", "EXPECTED_ARCHIVE"}}
assert literal["HEAD"] == "66488808ed24257d6cdec9c03cad1c82d576f023"
assert len(literal["EXPECTED_ARCHIVE"]) == 64
proof = {
    "status": "V6_BINDING_ONLY_ALL_R3_RUNTIME_FUNCTION_CLASS_ASTS_HELD",
    "source_head": literal["HEAD"],
    "R3_manifest_sha256": pin(R / "MANIFEST.json"),
    "function_class_AST_exact_files": ["native_courier.py", "native_bindings.py", "run_current_diagnostic.py"],
    "byte_exact_files": ["native_timing_projection.py", "selfcheck.py"],
    "workflow_delta": "Only source HEAD/path/owned area constants plus readiness adaptation to actual new one-file review/sourceguard/full bounded static/current six-module raw x86 evidence",
    "source_delta": "Parent e6da to6648: original two-hunk fcntl import relocation in one helper; docs only elsewhere",
    "same_raw_review_sha256": "d237295e5aa33ce9e69f9ea8bc7c0c42c04b07c6aca144dbabe573546b8c9401",
    "actual_current_x86_archive_sha256": literal["EXPECTED_ARCHIVE"],
    "first_failure_raw_archive_preserved": "40ad71369387482b887dace92ad6cd5bfa847df93118b482e37406d179187bfd",
    "original_lifetime_control_reuse": "Current2PASS/R1causal2FAIL archivec9cf8a2047e3bea2db64f50704828e1824bbeb3b295d4180bcf2020292804fb7; exact LoadOwner AST retained",
    "execution_by_this_task": 0,
    "V5_R1_R2_R3_preserved": True,
}
(A / "BINDING-DELTA-PROOF.json").write_text(json.dumps(proof, indent=2)+"\n", encoding="utf-8")
members = {p.relative_to(A).as_posix(): p.read_bytes() for p in A.rglob("*") if p.is_file() and "mypy-cache" not in p.parts and p.name not in {"MANIFEST.json", "V6-CACHE.zip"}}
archive = A / "V6-CACHE.zip"
with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as saved:
    for name, raw in sorted(members.items()):
        saved.writestr(name, raw)
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None
    assert len(saved.namelist()) == len(set(saved.namelist())) == len(members)
    assert all(saved.read(name) == raw for name, raw in members.items())
manifest = {
    "status": "V6_ACTUAL_CURRENT_COMPONENT_DIAG_BINDING_STATIC_GREEN_NOT_EXECUTED",
    "source_head": literal["HEAD"],
    "source": "C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-core-portal-host-import-01a20b61",
    "entry": "C:/Python314/python.exe -I -B run_current_diagnostic.py --execute --label FRESH_LABEL",
    "default": "PLAN_ONLY",
    "case": "core-trade-portal",
    "target": "test",
    "root_seconds": 180,
    "original_native_argv": ["router-pytest", "--leg", "B", "--target", "test", "--label", "FRESH_LABEL", "--root-control", "core-trade-portal"],
    "files": {n: {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)} for n, b in sorted(members.items())},
    "archive": str(archive),
    "archive_sha256": pin(archive),
    "CRC_unique_members_all_bytes": len(members),
    "runtime_workflow_product_PLAN_test_freeze_SSH_native_sync_by_this_task": 0,
    "tracked_source_or_shared_workflow_edits": False,
    "actual_bindings_are_scoped_facts_not_approval_schema": True,
    "original_real_native_refusals_and_fixed_case_unchanged": True,
    "whole_phase_ordinary_qualification_HYG_PAPER_Source17_budgets_release_deploy": "OPEN",
}
(A / "MANIFEST.json").write_text(json.dumps(manifest, indent=2)+"\n", encoding="utf-8")
print(json.dumps({"manifest_sha256": pin(A / "MANIFEST.json"), "archive_sha256": pin(archive), "members": len(members), "proof_sha256": pin(A / "BINDING-DELTA-PROOF.json"), "files4": static["files"]}))
