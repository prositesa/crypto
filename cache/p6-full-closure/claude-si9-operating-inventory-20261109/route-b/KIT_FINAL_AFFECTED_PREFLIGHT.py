from __future__ import annotations
import ast
import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
import types
import zipfile
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO").resolve()
B = R / ".cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b"
K = B / "kit"
HEAD = "6377513f9cfb01ed9f6e9f0861bfb78b6c4af045"
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
packet_raw = (B / "UID_ROUTE_B_FINAL_SOURCE_PACKET.json").read_bytes()
assert sha(packet_raw) == "93d30d1815a284c4a12e456f56d485045f189d0d4f5dc51a7de6c4f961242770"
packet = json.loads(packet_raw)
source_rows = {}
for name, expected in packet["source"]["files"].items():
    p = Path(expected["archive"])
    assert p.resolve().is_relative_to(R)
    raw = p.read_bytes()
    original = subprocess.check_output(["git", "show", HEAD + ":" + name], cwd=R)
    assert raw == original and sha(raw) == expected["sha256"]
    source_rows[name] = {"sha256": sha(raw), "blob": expected["blob"], "bytes": len(raw)}
assert subprocess.check_output(["git", "rev-parse", HEAD + "^{tree}"], cwd=R).decode().strip() == packet["source"]["tree"]
table_raw = Path(packet["tables"]["path"]).read_bytes()
assert sha(table_raw) == "f2ddf4392273c50f7a68a03e78035861810039edc1015aed27f3edf434841bba"
table = json.loads(table_raw)
assert sha((B / "si9b_judge.py").read_bytes()) == packet["driver"]["sha256"]
test_source = Path(packet["source"]["files"]["tests/unit/deploy/test_si9_route_b_controls.py"]["archive"]).read_text(encoding="utf-8")
root_source = Path(packet["source"]["files"]["scripts/linux_si9_root_control.py"]["archive"]).read_text(encoding="utf-8")
test_tree, root_tree = ast.parse(test_source), ast.parse(root_source)
root_values = {n.targets[0].id: n.value for n in root_tree.body if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)}
names = ast.literal_eval(root_values["ROUTE_B_ORACLE_NAMES"].args[0])
nodes = [n for n in test_tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
assert len(nodes) == len(names) == 27 and all(not n.decorator_list for n in nodes)
oracle_sha = sha(ast.dump(ast.Module(body=nodes, type_ignores=[]), include_attributes=False).encode("utf-8"))
assertions = sum(isinstance(n, ast.Assert) for f in nodes for n in ast.walk(f))
assert oracle_sha == packet["native_oracle"]["ast_sha256"] and assertions == packet["native_oracle"]["assertions"] == 135
# Only the original pure literal table function is executed, not the imported test module or any actuator.
table_fn = next(n for n in nodes if n.name == "_si9b_tables")
assert not any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in ast.walk(table_fn))
calls = [ast.unparse(n) for n in ast.walk(table_fn) if isinstance(n, ast.Call)]
assert calls == ["tools['probe.sh'].removeprefix('#!/bin/sh\\n')"]
namespace = {}
exec(compile(ast.Module(body=[table_fn], type_ignores=[]), "<immutable-original-pure-table>", "exec"), namespace)
actual_table = namespace["_si9b_tables"]()
canonical = lambda obj: json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("ascii")
assert canonical(actual_table) == canonical(table)
assert sha(canonical(table)) == packet["tables"]["canonical_body_sha256"]
for name, text in table["tools"].items():
    assert sha(text.encode("ascii")) == table["tool_sha256"][name]
# Reuse the unchanged executables and DATA controls; do not replay the253 old passing controls.
with zipfile.ZipFile(B / "KIT_CHECKPOINT-f2d1306.zip") as old:
    original_controls = old.read("kit/kit_controls.py").decode("utf-8")
    unchanged = []
    for p in sorted(K.iterdir()):
        if p.is_file() and p.suffix in (".rsc", ".txt"):
            assert p.read_bytes() == old.read("kit/" + p.name), p.name
            unchanged.append(p.name)
old_nodes = {n.name: n for n in ast.parse(original_controls).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
current_controls = (K / "kit_controls.py").read_text(encoding="utf-8")
new_nodes = {n.name: n for n in ast.parse(current_controls).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
exact_nodes = []
for name, n in old_nodes.items():
    if name == "main":
        continue
    assert ast.get_source_segment(original_controls, n) == ast.get_source_segment(current_controls, new_nodes[name]), name
    exact_nodes.append(name)
spec = importlib.util.spec_from_file_location("kit_affected_controls", K / "kit_controls.py")
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
body = json.loads((K / "KIT.json").read_text(encoding="utf-8"))
texts = {name: (K / name).read_text(encoding="utf-8") for name in body["files"]}
owned = module.owned_rows(texts["01-setup.rsc"])
secrets = {row["list"]: row["value"] for row in owned["envs"] if row["key"] == "TRADER_VAULT_KEY"}
fixture = types.SimpleNamespace(kit=body, r8=body["run"], size=body["image_bytes"], text=texts, owned=owned,
    run_dir="nvme1/test/data/si9b-" + body["run"], old_run_dir="nvme1/test/si9b-" + body["run"],
    secret_by_list=secrets, secrets=list(secrets.values()))
listing = body["files"]
verify = [row["name"] for row in body["verify"]]
rows = module.static_rows(fixture, texts, listing, verify)
rows += module.native_hash_rows(module.native_kit_names, body["inputs"]["native_tables"])
for family, name, ok, detail in rows:
    print(("PASS" if ok else "FAIL") + " [" + family + "] " + name + " :: " + detail)
assert all(row[2] for row in rows), [row for row in rows if not row[2]]
baseline_red = {row[1] for row in module.static_rows(fixture, texts, listing, verify) if not row[2]}
assert not baseline_red
extra = {**texts, "11-more.rsc": "{}\n"}
extra_listing = {**listing, "11-more.rsc": sha(extra["11-more.rsc"].encode("utf-8"))}
extra_red = [row[1] for row in module.static_rows(fixture, extra, extra_listing, verify) if not row[2]]
assert extra_red == ["the .rsc set equals the hash-pinned native table"], extra_red
fn = new_nodes["native_kit_names"]
source = ast.get_source_segment(current_controls, fn)
guard = 'if hashlib.sha256(raw).hexdigest() != binding["sha256"]:\n        raise ValueError("NATIVE_TABLE_SOURCE_HASH_MISMATCH")'
assert source.count(guard) == 1
mutated = source.replace(guard, 'if False:\n        raise ValueError("NATIVE_TABLE_SOURCE_HASH_MISMATCH")')
ns = dict(vars(module))
exec(compile(mutated, "<actual-native-hash-guard-deletion>", "exec"), ns)
hash_red = [row[1] for row in module.native_hash_rows(ns["native_kit_names"], body["inputs"]["native_tables"]) if not row[2]]
assert hash_red == ["wrong native source hash refuses before AST use"], hash_red
stage_raw = (K / "KIT-STAGE1.json").read_bytes()
stage = json.loads(stage_raw)
assert body["stage"] == "FINAL" and stage["stage"] == "STAGE1"
assert stage["files"] == {"01-setup.rsc": listing["01-setup.rsc"]}
assert stage["transported_rsc"] == table["kit_stage1"] == ["01-setup.rsc"]
assert body["transported_rsc"] == sorted(table["kit"]) and len(table["kit"]) == 14
assert body["stage1_sha256"] == sha(stage_raw)
expected_dirs = {"/data/si9b/" + row[0] for row in table["rows"] if row[1] == "dir"}
expected_dirs |= {"/data/" + table["opaque_root"] + ("/" + n if n else "") for n in table["opaque_rows"]}
assert {row["native"] for row in body["prepared_paths"]} == expected_dirs
assert len(expected_dirs) == 23
md = texts["KIT-SI9-ROUTE-B.md"]
assert "P-ROS8: U0 authenticates" in md and "NO_FIELD fallback" in md
assert "01 requires the native-precreated new DATA root" in md
assert "not a whole-container exit check" in md
assert "Root ACKs the fully rendered STAGE1 manifest before initial" in md
for obsolete in ("01-setup.rsc refuses an existing run directory", "so the directory was created by this run", "actual stop/exit check", "P-ROS8 the stopped-state test and the healthcheck output field exist"):
    assert obsolete not in md, obsolete
assert body["inputs"]["source_head"] == HEAD
assert body["inputs"]["native_oracle"] == packet["native_oracle"]
assert body["inputs"]["probe_tool_sha256"] == table["tool_sha256"]["probe.sh"]
result = {
 "format": "E11_SI9B_FINAL_REBIND_AFFECTED_PREFLIGHT_V1",
 "status": "GREEN_HOST_SOURCE_AND_DATA_ONLY_NOT_ROUTEROS_OR_NATIVE_OR_OPERATOR_ACK",
 "source": {"head": HEAD, "tree": packet["source"]["tree"], "actual_files": source_rows,
            "oracle_ast_sha256": oracle_sha, "assertions": assertions, "pure_table_body_sha256": sha(canonical(table))},
 "affected_controls": len(rows), "affected_controls_failed": 0,
 "mutants": {"extra_name_through_actual_static_rows_RED": extra_red, "actual_native_hash_guard_deletion_RED": hash_red},
 "reuse": {"prior_passes": 253, "prior_mutants_killed": 83, "old_executable_files_byte_exact": unchanged,
          "control_nodes_literal_exact_except_main": exact_nodes, "replayed_old_DATA_controls": 0},
 "coherence": {"final_rsc": 14, "stage1_rsc": 1, "prepared_dirs": 23, "source_tools": table["tool_sha256"],
               "stage1_raw_sha256": sha(stage_raw), "final_kit_sha256": sha((K / "KIT.json").read_bytes())},
 "holds": ["actual RouterOS CLI/log capacity/state/modes/creation and carrier evidence unmeasured",
           "actual original native prepared IDs and Q3 parent/protection continuity required",
           "whole-container exit remains UNMEASURED; CHILD_WAIT_RESULT only",
           "Root official gates/integrated rendered review/ACK and exclusive window required"],
}
raw = (json.dumps(result, indent=2) + "\n").encode("utf-8")
(B / "KIT_FINAL_REBIND_AFFECTED_PREFLIGHT.json").write_bytes(raw)
print("AFFECTED-PREFLIGHT GREEN", len(rows), "controls; 2 actual mutants RED; sha", sha(raw))
