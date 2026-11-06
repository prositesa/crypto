import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/p6-image-input-identity"
ARCHIVE = ROOT / ".cache/continuation-20261024/linux-archives/P6-IMAGE-V2-9B432-20261106"
SOURCE = ARCHIVE / "source"
LABEL = "P6-IMAGE-V2-NEW-AFFECTED40-9B432"
FROZEN = json.loads((ARCHIVE / "manifest.json").read_text(encoding="utf-8"))
HEAD = "9b4325a6747f5cbc7864d879230ec82f219fc55d"
TEST = "tests/unit/deploy/test_container_checks.py"
FUNCTIONS = [
    "test_frozen_source_rejects_unproved_inventory_before_git",
    "test_context_capture_refuses_real_links_without_reading_foreign_bytes",
    "test_git_zip_metadata_preserves_dos_variant_and_refuses_unix_link_modes",
    "test_current_report_cannot_hide_missing_build_inputs_or_copy_aliases",
    "test_v2_report_requires_context_while_legacy_receipt_keeps_its_original_scope",
    "test_legacy_manifest_cannot_start_current_image_controls",
    "test_copy_census_includes_all_seven_binary_context_inputs",
    "test_report_schema_accepts_only_complete_scoped_claims",
    "test_forged_reports_and_payload_smuggling_are_rejected",
    "test_embedded_probes_parse_and_lower_uid_program_has_no_master_input",
    "test_actual_image_measurement_binds_inspected_root_descriptor_and_rootfs",
]
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args):
    return subprocess.check_output(["git", *args], cwd=WORK, encoding="utf-8").strip()
def verify():
    assert FROZEN["head"] == HEAD == git("rev-parse", "HEAD")
    assert not git("status", "--porcelain")
    assert sha(ARCHIVE / "source.zip") == FROZEN["archive_sha256"]
    assert set(git("ls-tree", "-r", "--name-only", HEAD).splitlines()) == set(FROZEN["files"])
    for name, pin in FROZEN["files"].items():
        assert sha(SOURCE / name) == sha(WORK / name) == pin, name
verify()
parsed = ast.parse((SOURCE / TEST).read_text(encoding="utf-8"))
functions = {node.name for node in parsed.body if isinstance(node, ast.FunctionDef)}
assert set(FUNCTIONS) <= functions
for node in ast.walk(parsed):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize":
        arg = node.args[0]
        names = [part.strip() for part in arg.value.split(",")] if isinstance(arg, ast.Constant) and isinstance(arg.value, str) else [
            item.value for item in arg.elts if isinstance(item, ast.Constant)
        ] if isinstance(arg, (ast.List, ast.Tuple)) else []
        assert "request" not in names
OUT = ROOT / ".cache/p6-full-closure/image-input-identity-20261106/v2-native-first"
OUT.mkdir(exist_ok=False)
selection = [TEST + "::" + name for name in FUNCTIONS]
command = [sys.executable, "-I", "-B", "-X", "utf8", str(SOURCE / "scripts/linux_gate.py"),
           "pytest", "--leg", "A", "--label", LABEL, "--", *selection]
(OUT / "SELECTION.json").write_text(json.dumps({
    "source": HEAD, "archive_sha256": FROZEN["archive_sha256"], "files": len(FROZEN["files"]),
    "new_and_concretely_affected_only": selection, "selector_AST_checked": True,
    "reserved_request_checked": True, "automatic_retry": False,
}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"state": "FIRST_NATIVE_NEW_AND_AFFECTED_STARTED", "source": HEAD, "functions": len(FUNCTIONS)}), flush=True)
log = OUT / "run.log"
with log.open("wb") as stream:
    done = subprocess.run(command, cwd=SOURCE, stdout=stream, stderr=subprocess.STDOUT, check=False)
verify()
spec = importlib.util.spec_from_file_location("image_v2_frozen_gate", SOURCE / "scripts/linux_gate.py")
assert spec and spec.loader
gate = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gate
spec.loader.exec_module(gate)
summary = gate.find_result(log.read_text(encoding="utf-8"))
remaining = subprocess.check_output(
    ["docker", "ps", "-aq", "--filter", "label=trader.linux-gate.label=" + LABEL], encoding="utf-8"
).strip()
result = {
    "source": HEAD, "archive_sha256": FROZEN["archive_sha256"], "files": len(FROZEN["files"]),
    "exit": done.returncode, "log_sha256": sha(log), "summary": summary,
    "source_worktree_Git_archive_identity_before_and_after": True,
    "own_containers_observed_after": remaining, "automatic_retry": False,
    "scope": "Focused new and affected x86 unit checks only; no native Root/ARM IMAGE or phase acceptance.",
}
(OUT / "RESULT.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result), flush=True)
assert remaining == ""
assert done.returncode == 0
