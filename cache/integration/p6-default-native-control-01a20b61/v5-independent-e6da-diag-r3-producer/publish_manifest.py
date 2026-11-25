"""Package static workflow bytes; never import or execute the courier."""

import ast
import hashlib
import json
import zipfile
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
static = json.loads((A / "STATIC.json").read_bytes())
assert static["status"] == "CACHE_STATIC_GREEN"
compile(ast.parse((A / "selfcheck.py").read_bytes()), "selfcheck.py", "exec")
for name, pin in static["files"].items():
    assert hashlib.sha256((A / name).read_bytes()).hexdigest() == pin
timing = A / "native_timing_projection.py"
assert hashlib.sha256(timing.read_bytes()).hexdigest() == "bce4c4e051d94b401a9c525d9f88275a656e095178db5dbfd6da41bdd4cb2deb"
source = C / ".claude/worktrees/p6-public-okx-main-01a20b61"
wait = (source / "tests/support/journal_wait.py").read_bytes()
tree = ast.parse(wait)
value = next(n.value for n in tree.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == "FUNCTIONAL_JOURNAL_WAIT_MS")
assert ast.literal_eval(value) == 30000
contracts = {"decision": "P6-INDEPENDENT-CORE-PORTAL-DIAG-20261125", "audit": "NATIVE-DIAG-CONTRACT-AUDIT-20261125.json", "audit_sha256": "9bdd26d57d753d60b98162f10f2e464720be6c8f37a7f0a7d5d2fa9796fdeb1e", "x86_raw_archive_sha256": "2672a17857488b3d946c1a063c023a57cef7a862ff8b8cf8f7c5359346e7ff72", "current_scoped_review_sha256": "36b39f3cbe4e62d80635a3b6297dd35683113345df43b1cdafb84341b9f09d20", "before_after_and_during_remote_timeout_s": 15, "functional_wait_source": "tests/support/journal_wait.py", "functional_wait_source_sha256": hashlib.sha256(wait).hexdigest(), "functional_wait_ms": 30000, "observer_join_s": 45, "Root_native_seconds_unchanged": 180, "V3_run_semantic_delta": "On original nonzero receipt return, preserve and raise that failure before subsequent summary/guard file reads", "during_observer": "One metadata-only owned thread, original root-role.log creation stage, Event.wait(.5), one original RouterLink public read, stop/join on every path", "old_unconditional_HOLD_stub_not_present": True, "full_phase_qualifying_B_A_not_a_DIAG_predicate": True, "real_Gate_profile_hash_census_lock_datawindow_namespace_checks_unchanged": True, "preparation_failures": ["Initial inline shell-quoted preparation refused before Python execution; corrected by file-based metadata script", "Ruff and strict type preparation refusals retained in static/static-r2/static-r3; final static-r4 passes"]}
contracts["observer_R2"] = "Non-daemon; closed only after normal confirmed join; interrupted/unknown joins retried by exit; independent metadata write and original failure/existing cause retained."
contracts["preserved_R1_manifest_sha256"] = "d19d2ba9158b5d51e5cea5a35e7d14f389d06697dde75fb3047b795c8c2cd708"
contracts["workflow_control_source"] = "selfcheck.py CURRENT_MODULE [R1_MODULE]; stdlib-only owned real threads/files; prepared only, parent runs original Linux Gate separately"
(A / "CONTRACTS.json").write_text(json.dumps(contracts, indent=2) + "\n", encoding="utf-8")
members = {p.relative_to(A).as_posix(): p.read_bytes() for p in A.rglob("*") if p.is_file() and "mypy-cache" not in p.parts and p.name not in {"MANIFEST.json", "V5-CACHE.zip"}}
archive = A / "V5-CACHE.zip"
with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as saved:
    for name, raw in sorted(members.items()):
        saved.writestr(name, raw)
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None and len(saved.namelist()) == len(set(saved.namelist())) == len(members)
    assert all(saved.read(name) == raw for name, raw in members.items())
manifest = {"status": "V5_CURRENT_COMPONENT_DIAG_BINDING_STATIC_GREEN_NOT_EXECUTED", "source_head": "e6da23e7697c4a26d212c474536696e50880c976", "source": str(source), "case": "core-trade-portal", "target": "test", "target_ip": "172.31.0.3", "native_specific_reason": "Actual Root UID/CAP/FD7/IMAGE/installed-default behavior cannot be proved by ordinary x86", "default": "PLAN_ONLY", "entry": "run_current_diagnostic.py --execute --label FRESH_LABEL", "original_native_argv": ["router-pytest", "--leg", "B", "--target", "test", "--label", "FRESH_LABEL", "--root-control", "core-trade-portal"], "contracts": contracts, "files": {n: {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)} for n, raw in sorted(members.items())}, "archive": str(archive), "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "CRC_all_unique_members_bytes_verified": len(members), "PLAN_product_import_tests_SSH_native_runs": 0, "tracked_source_or_shared_workflow_edits": False, "V3_V4_unchanged": True, "production_budgets": None, "whole_phase_PAPER_default_boot_ordinary_qualification_release_deploy": "OPEN; no result claimed"}
(A / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"manifest_sha256": hashlib.sha256((A / "MANIFEST.json").read_bytes()).hexdigest(), "archive_sha256": manifest["archive_sha256"], "CRC_members": len(members), "entry_sha256": static["files"]["run_current_diagnostic.py"]}))
