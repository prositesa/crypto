"""Read-only contract/metadata freeze, static tool-code checks only; no driver execution."""

import ast
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
COHORT = ROOT / ".claude/worktrees/p6-phase-join-01a20b61"
OUT = Path(__file__).parent


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args):
    return subprocess.run(["git", *args], cwd=COHORT, capture_output=True, check=True).stdout


head, status = git("rev-parse", "HEAD").decode().strip(), git("status", "--porcelain").decode().splitlines()
paths = ("scripts/linux_gate.py", "scripts/linux_si9_root_control.py", "deploy/router/brain_cli_install.py", "deploy/router/brain_root_policy.py", "deploy/router/supervisor.py", "deploy/router/supervisor_image.py")
rows = []
functions = {}
for name in paths:
    raw = git("show", head + ":" + name)
    rows.append({"path": name, "sha256": sha(raw), "git_blob": git("rev-parse", head + ":" + name).decode().strip()})
    if name.startswith("scripts/"):
        tree = ast.parse(raw)
        selected = {"source_clock", "_brain_cli_approved_path", "_brain_cli_approved_preflight", "_release_prepare_courier", "_brain_cli_native_findings", "brain_cli_approved_native_findings", "brain_cli_native_findings", "_router_role_run", "router_role_main", "_run_brain_cli", "_brain_cli_approved_context", "_brain_cli_approved_fixture", "_brain_cli_approved_binary_hash", "run_brain_cli_approved_install", "run_brain_cli_install"}
        functions[name] = {node.name: {"line": node.lineno, "raw_sha256": sha(ast.get_source_segment(raw.decode(), node).encode())} for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in selected}
assert head == git("rev-parse", "HEAD").decode().strip() and status == git("status", "--porcelain").decode().splitlines()
observed = {"format": "p7.current-brain-courier-contract-read.v1", "head": head, "status_porcelain": status, "head_status_held_during_read": True, "paths": rows, "actual_functions": functions, "cases": ["brain-cli-approved-installed", "brain-cli-installed"], "source_review": "UNSUPPLIED_HELD", "exact_head_official_B_requiredA": "UNSUPPLIED_HELD", "runtime": "UNRUN", "source_changes": False}
(OUT / "OBSERVED_COHORT.json").write_text(json.dumps(observed, indent=2) + "\n", encoding="utf-8")
tools = {}
for name in ("qualify.py", "run_with_receipt.py"):
    path = ROOT / "_wf/claude-85437152" / name
    raw = path.read_bytes()
    tree = ast.parse(raw)
    tools[name] = {"sha256": sha(raw), "actual_API": {node.name: ast.unparse(node.args) for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in {"common_dir", "archive_logs", "cleanup", "run_receipted", "ident", "unchanged", "selected_scope"}}}
(OUT / "OFFICIAL_TOOL_API.json").write_text(json.dumps(tools, indent=2) + "\n", encoding="utf-8")
static = json.loads((OUT / "STATIC.json").read_bytes())
assert static["AST"] == "PASS" and static["Ruff_exit"] == static["Mypy_exit"] == 0
assert static["driver_sha256"] == sha((OUT / "run_approved_native.py").read_bytes())
native_area = ROOT / ".cache/p7-claude-provider/continuation-20261124/native55-execution/e0c1-prepared-20261124/DIAG-P7-NATIVE55-E0C1-TEST2-20261124"
result = json.loads((native_area / "result.json").read_bytes())
assert result["status"] == "COMPONENT_GREEN" and result["exit"] == 0 and result["worktree_removed"] is True
with zipfile.ZipFile(Path(result["archive"])) as saved:
    names = saved.namelist()
    summary_names = [name for name in names if name.endswith("/summary.json")]
    assert len(summary_names) == 1
    summary = json.loads(saved.read(summary_names[0]))
    receipt = json.loads(saved.read("receipts/DIAG-P7-NATIVE55-E0C1-TEST2-20261124.json"))
    assert summary["complete"] is summary["namespace_removed"] is True
    assert receipt["state"] == "TERMINAL" and receipt["exit"] == 0
native = {"result_sha256": sha((native_area / "result.json").read_bytes()), "parent_inspection_sha256": sha((native_area / "PARENT_COMPONENT_INSPECTION.json").read_bytes()), "archive_sha256": result["archive_sha256"], "archive_members": len(names), "archived_receipt_summary_contract": "PASS_READ_ONLY", "old_worktree_required": False, "CRC18": "Parent verified; reused unchanged, not rerun"}
manifest = {"format": "p7.current-cohort-brain-courier-cache-driver.v1", "status": "FROZEN_STATIC_HELD_CURRENT_REVIEW_AND_QUALIFICATION", "observed_cohort_head": head, "source_clean_observed": not status, "driver_sha256": static["driver_sha256"], "source_review": None, "official_B": None, "required_A": "ACTUAL_SELECTOR_PENDING", "native55_actual_terminal": native, "files": {name: sha((OUT / name).read_bytes()) for name in ("run_approved_native.py", "PLAN.md", "STATIC.json", "OBSERVED_COHORT.json", "OFFICIAL_TOOL_API.json")}, "static": "AST/Ruff/format/strictMypy1 GREEN", "driver_or_plan_executed": False, "product_imports_tests_SSH_native_source_mutation": False, "phase_accepted": False}
(OUT / "PACKAGE.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"package_sha256": sha((OUT / "PACKAGE.json").read_bytes()), **manifest}, indent=2))
