"""Bind independent source review and original current PG to one healthy selector."""
import ast
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-version-durable-status"
V = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/version-runtime-next-v1"
E = V / "first-healthy-version1-preparation-v1"
E.mkdir(parents=True, exist_ok=False)
sha = lambda raw: hashlib.sha256(raw).hexdigest()
cp_path = V / "author-v1/clock-origin-repair-v1/checkpoint-002-final/CHECKPOINT.json"
assert sha(cp_path.read_bytes()) == "513ad8daa82a3764d3a2e9026877366f2d83266e12213ca32e427ddc2b11d34e"
cp = json.loads(cp_path.read_text(encoding="utf-8"))
reviews = {
    "HISTORY_CURRENT_STATUS_SOURCE28_REVIEW.json": "730f660fa296854ce7a0f91a63f3b28a76fa8cd580d55fc0b5ea483f812dc16f",
    "RECORD_NATIVE_SOURCE28_REVIEW.json": "cdefd9cfcab3292c9c301db5f7e133e0ddb8c7de6617d98080b286a39f65ab1b",
    "CLOCK_ORIGIN_DELTA_REVIEW.json": "58e4a030085e8fbde6e7e418621a5f6a7ecc897ca1c039f4bf513592dbc25399",
}
for name, pin in reviews.items():
    assert sha((V / "integrated-review-v1" / name).read_bytes()) == pin
source_proof = cp_path.parent / "SOURCE_PROOF.json"
assert sha(source_proof.read_bytes()) == cp["source_proof_sha256"]
for path, pin in cp["sources29"].items():
    assert path != "deploy/router/bootstrap.toml"
    assert sha((W / path).read_bytes()) == pin
pg_path = V / "clock-origin-repair-v1/current-pregate-v1/RESULT.json"
assert sha(pg_path.read_bytes()) == "e8274c95a5014b9256db5fabd975d92496927b0f3b33931f31e22abd465d45de"
pg = json.loads(pg_path.read_text(encoding="utf-8"))
assert pg["head"] == "3d0c2fac8a08bac672aa61fac272b682c0cc98ac"
assert pg["tree"] == "a31efabcfef25aa4d1dee13fd8d528a3b6ce0c7d"
assert pg["exit"] == 0 and pg["included_RAW_and_all_metadata_before_after_exact"]
assert pg["git_metadata_count"] == pg["physical_included_count"] == 2546
assert len(pg["actual_affected_paths"]) == 68
selector = "tests/unit/service/test_brain_current_status_version.py::test_actual_core_hello_dispatches_one_version_check_only_after_durable_consumption"
path, name = selector.split("::")
tree = ast.parse((W / path).read_text(encoding="utf-8"))
function = next(node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)
assert not any(isinstance(item, ast.Call) and ast.unparse(item.func) == "pytest.mark.parametrize" for item in function.decorator_list)
for node in tree.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        for item in node.decorator_list:
            if isinstance(item, ast.Call) and ast.unparse(item.func) == "pytest.mark.parametrize":
                names = ast.literal_eval(item.args[0])
                assert "request" not in ([part.strip() for part in names.split(",")] if isinstance(names, str) else names)
select_path = E / "SELECTORS.json"
select_path.write_text(json.dumps([selector], indent=2) + "\n", encoding="utf-8", newline="\n")
result = {
    "at": datetime.now(UTC).isoformat(), "source": pg["head"], "tree": pg["tree"], "all_metadata_RAW_count": 2546,
    "status": "INDEPENDENT_SOURCE29_CLOSED0_CURRENT_PG_GREEN68_RUNTIME_UNRUN",
    "reviews": reviews, "current_CP_sha256": sha(cp_path.read_bytes()), "current_original_PG_sha256": sha(pg_path.read_bytes()),
    "identity_delta": "Current property-origin repair3 whole-byte inverse/other26+old150 AST qualifies reuse of prior history semantic and record/native subsets; Clock finding98d947 source CLOSED1/OPEN0 via58e4. No old source HEAD is retagged.",
    "healthy_scope": {"selector": selector, "literal_cases": 1, "selector_sha256": sha(select_path.read_bytes()), "AST_checked_no_reserved_request": True, "meaning": "Actual original Core Unix HELLO, current VERSION context, Journal fsync consumption before original runtime RPC/admission and report. Ordinary Linux DATA/native owner classes, not actual installed router UID/cohort/account acceptance."},
    "new154_runtime": "ALL_UNRUN", "permission": "Only this first genuine diagnostic1 through unchanged845/original Linux DockerA after sameHF qualification record; stop on actual fail/identity/refusal and retain it.",
    "still_open": ["new154 and concretely affected old runtime scopes", "required authoritative component/full/native gates and final phase batch", "installed reader8/cohort/installer/rollback", "real accounts BLOCKEDP7P8", "default/release/deploy/full6"],
}
N = V / "integrated-review-v1/INTEGRATED_SOURCE29_CLOSED.json"
assert not N.exists()
N.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
(E / "QUALIFICATION.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"review_sha256": sha(N.read_bytes()), "selector_sha256": sha(select_path.read_bytes()), "cases": 1, "source": pg["head"]}))
