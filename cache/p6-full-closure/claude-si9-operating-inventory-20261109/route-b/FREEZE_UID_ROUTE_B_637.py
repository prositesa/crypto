"""Freeze this exact delivered source; never overwrites historical Route B evidence."""
import ast
import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path

b = Path(__file__).parent
w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b4e3c3ee-52a-1")
head = "6377513f9cfb01ed9f6e9f0861bfb78b6c4af045"
git = lambda *args: subprocess.check_output(["git", "-C", str(w), *args])
assert git("rev-parse", "HEAD").decode().strip() == head
assert git("status", "--porcelain=v1", "--untracked-files=all") == b""
tree = git("rev-parse", "HEAD^{tree}").decode().strip()
home = b / "UID_FROZEN_6377513f9"
home.mkdir(exist_ok=False)
source_files = ("scripts/linux_gate.py", "scripts/linux_si9_root_control.py", "tests/unit/deploy/test_si9_route_b_controls.py", "tests/unit/scaffold/test_linux_gate_router.py", "tests/fixtures/vault/linux_vault_v1.json")
manifest = {}
for name in source_files:
    raw = git("show", head + ":" + name)
    assert raw == (w / name).read_bytes(), name
    path = home / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as output:
        output.write(raw)
    manifest[name] = {"blob": git("rev-parse", head + ":" + name).decode().strip(), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "archive": str(path)}
spec = importlib.util.spec_from_file_location("freeze_actual_uid_driver", b / "si9b_judge.py")
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)
tables = driver.original_judges(w)["_si9b_tables"]()
tables_raw = driver.canonical(tables)
table_path = home / "NATIVE_TABLES.json"
table_path.write_bytes(tables_raw + b"\n")
tracked = []
for line in git("ls-tree", "-r", "--full-tree", head).decode("utf-8").splitlines():
    metadata, name = line.split("\t", 1)
    mode, kind, blob = metadata.split()
    tracked.append({"path": name, "mode": mode, "kind": kind, "blob": blob})
tracked_path = home / "TRACKED_MANIFEST.json"
tracked_path.write_text(json.dumps(tracked, indent=2) + "\n", encoding="utf-8")
route_tree = ast.parse((w / source_files[2]).read_text(encoding="utf-8"))
subjects = [source_files[2] + "::" + node.name for node in route_tree.body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")]
record = {
    "format": "uid.si9b.frozen-source-packet.v1", "status": "SOURCE_COMPLETE_FOR_INTEGRATED_REVIEW_NOT_NATIVE_READY",
    "source": {"head": head, "tree": tree, "files": manifest}, "branch": "claude/p6-si9-routeb",
    "author_worktree": str(w), "archive_is_checkout": False,
    "tables": {"path": str(table_path), "sha256": hashlib.sha256(table_path.read_bytes()).hexdigest(), "canonical_body_sha256": hashlib.sha256(tables_raw).hexdigest(), "stage1": list(tables["kit_stage1"]), "final_rsc": tables["kit"], "final_rsc_count": len(tables["kit"]), "tools": tables["tool_sha256"]},
    "tracked_manifest": {"path": str(tracked_path), "sha256": hashlib.sha256(tracked_path.read_bytes()).hexdigest(), "count": len(tracked)},
    "source_inverse": {"path": str(b / "UID_SOURCE_6377513f9_PREFLIGHT.json"), "sha256": hashlib.sha256((b / "UID_SOURCE_6377513f9_PREFLIGHT.json").read_bytes()).hexdigest(), "old_nodes": 545, "exact": 506, "declared_changed": 39, "removed_or_moved": 0},
    "native_oracle": {"ast_sha256": "0f9fc39432a81f50f912658b98dc269ed3975732c50b6bd395d2ceb7c3ad8af2", "assertions": 135},
    "tracked_statics": {"ruff": "GREEN", "format": "GREEN", "mypy": "GREEN", "files": 4, "not_whole_gate": True},
    "selector_scope": {"literal_route_functions": subjects, "function_count": len(subjects), "new_parser_Q3_DATA_cases": 29, "new_native_actuator_model_cases": 3, "new_real_Linux_child_cases_UNRUN": 6, "new_job_codec_cases": 6, "new_immutable_file_case_UNRUN": 1, "reserved_request": False, "pytest_collection_unrun": True},
    "driver": {"path": str(b / "si9b_judge.py"), "sha256": hashlib.sha256((b / "si9b_judge.py").read_bytes()).hexdigest(), "proof": str(b / "driver-data-6377513f9/DATA-CONTROLS-RESULT.json"), "proof_sha256": hashlib.sha256((b / "driver-data-6377513f9/DATA-CONTROLS-RESULT.json").read_bytes()).hexdigest(), "two_pass_modeled_DATA": "GREEN", "actual_mutations_refused_or_nonGREEN": 9, "identity_monkeypatch": False, "source_identity_before_after": "EXACT", "actual_chronology": "OWN clean author W temporarily detached at exact pushed head for pure HOST read-only controls, then same branch reattached unchanged; no separate copy claimed", "standalone_repository_wide_ruff": "17 script-policy findings on ignored artifact; not a tracked-source gate or claimed GREEN"},
    "retained": {"original_fb91": "fb91585cf8644076610c1002ae37b4adc5198f01", "old_4e83_and_pending_fb91_native": "Root owned; no replay", "image": "52a281349ff27fb80caa898f0ed18d1ca39f741785a111951dfa341e3ddea2e6", "source_and_record_diagnostic_failures": str(b / "UID_AFFECTED_DATA_HISTORICAL_RED.json")},
    "boundaries": ["No native/Docker/PG/image/router/User act by author", "No operator ACK emitted by driver", "No protected test window opened", "Whole-container exit UNMEASURED; child result producer-only", "Opaque image contents never recursively adopted or retired natively", "E11 alone owns KIT rebind; immutable f2d1306 packet retained", "Root review/official gates/actual observations and final KIT ACK remain required"],
    "ready": False, "native_acceptance": False,
}
out = b / "UID_ROUTE_B_FINAL_SOURCE_PACKET.json"
with out.open("x", encoding="utf-8") as output:
    output.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
assert git("status", "--porcelain=v1", "--untracked-files=all") == b""
print(out)
print(hashlib.sha256(out.read_bytes()).hexdigest())
print("HEAD", head, "TREE", tree, "tables", record["tables"]["sha256"], "literal route functions", len(subjects))
