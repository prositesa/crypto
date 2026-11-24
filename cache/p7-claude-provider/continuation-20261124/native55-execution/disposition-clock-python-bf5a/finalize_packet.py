"""Static AST/source containment and private-index proof only; no product imports/tests."""

import ast
import copy
import hashlib
import json
import os
import subprocess
import zipfile
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
SOURCE = OUT / "source"
BF5 = "bf5a53f5c4c49368203296eec7c5d4f1e86b4d9d"
ACTUAL = "f2402b80f09f614f7b59023e8e8e858cf2ea6e44"
HELPER = "scripts/linux_cli_incident_retire.py"
GATE = "scripts/linux_gate.py"
TEST = "tests/unit/scaffold/test_linux_cli_incident_retire.py"

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def git(*args, env=None, raw=None):
    result = subprocess.run(["git", *args], cwd=ROOT, env=env, input=raw, capture_output=True)
    assert result.returncode == 0, (args, result.stderr.decode(errors="replace"))
    return result.stdout

def data(head, name):
    return git("show", head + ":" + name)

def assigned(raw, name):
    tree = ast.parse(raw)
    nodes = [node for node in tree.body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)]
    assert len(nodes) == 1
    return nodes[0], ast.literal_eval(nodes[0].value)

def functions(raw):
    return {node.name: node for node in ast.parse(raw).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}

def dump(node):
    return ast.dump(node, include_attributes=False)

before, after = data(BF5, HELPER), (SOURCE / HELPER).read_bytes()
old_node, old_native = assigned(before, "_NATIVE")
new_node, new_native = assigned(after, "_NATIVE")
assert old_native == new_native
assert ast.get_source_segment(before.decode(), old_node) == ast.get_source_segment(after.decode(), new_node)
old_funcs, new_funcs = functions(before), functions(after)
assert old_funcs.keys() == new_funcs.keys()
for name in old_funcs.keys() - {"command", "main"}:
    assert dump(old_funcs[name]) == dump(new_funcs[name]), name
prior_one_line = OUT.parent / "disposition-python-entry-bf5a/source" / HELPER
assert sha(prior_one_line.read_bytes()) == "9d66cd9080058bdaad971532f7891b4c36a3938662c49f04125f1b3045bd89c1"
assert data(ACTUAL, HELPER) == prior_one_line.read_bytes()
assert dump(functions(prior_one_line.read_bytes())["command"]) == dump(new_funcs["command"])
assert data(ACTUAL, GATE) == data(BF5, GATE)
assert data(ACTUAL, TEST) == data(BF5, TEST)
changed = git("diff", "--name-only", BF5, ACTUAL).decode().splitlines()
assert set(changed) == {HELPER, "docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"}

# Reconstruct the original main AST from only the explicit new clock statements.
restored = copy.deepcopy(new_funcs["main"])
outer = next(node for node in restored.body if isinstance(node, ast.Try))
clock_at = next(index for index, node in enumerate(outer.body) if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "clock")
factory, capture, remote = outer.body[clock_at:clock_at + 3]
assert isinstance(factory, ast.AnnAssign) and dump(factory.value) == dump(ast.parse("gate.source_clock(gate.ROOT)", mode="eval").body)
assert dump(capture) == dump(ast.parse("started_utc = clock.now_utc().isoformat()").body[0])
assert isinstance(remote, ast.Try) and len(remote.body) == 1 and len(remote.finalbody) == 1
assert isinstance(remote.body[0], ast.Assign) and isinstance(remote.body[0].value, ast.Call) and dump(remote.body[0].value.func) == dump(ast.parse("link.remote", mode="eval").body)
assert dump(remote.finalbody[0]) == dump(ast.parse("ended_utc = clock.now_utc().isoformat()").body[0])
outer.body.pop(clock_at)
outer.body[clock_at] = ast.parse("started_utc = datetime.now(UTC).isoformat()").body[0]
remote.finalbody[0] = ast.parse("ended_utc = datetime.now(UTC).isoformat()").body[0]
assert dump(restored) == dump(old_funcs["main"])

old_gate, new_gate = functions(data(BF5, GATE)), functions((SOURCE / GATE).read_bytes())
assert set(new_gate) == set(old_gate) | {"source_clock"}
for name in old_gate.keys() - {"_Stopwatch"}:
    assert dump(old_gate[name]) == dump(new_gate[name]), name
old_watch = copy.deepcopy(old_gate["_Stopwatch"])
new_watch = copy.deepcopy(new_gate["_Stopwatch"])
old_init = next(node for node in old_watch.body if isinstance(node, ast.FunctionDef) and node.name == "__init__")
new_init = next(node for node in new_watch.body if isinstance(node, ast.FunctionDef) and node.name == "__init__")
assert dump(ast.Module(body=old_init.body[3:], type_ignores=[])) == dump(ast.Module(body=new_init.body[1:], type_ignores=[]))
for method in ("now_ns", "seconds_since"):
    old_method = next(node for node in old_watch.body if isinstance(node, ast.FunctionDef) and node.name == method)
    new_method = next(node for node in new_watch.body if isinstance(node, ast.FunctionDef) and node.name == method)
    assert dump(old_method) == dump(new_method)
factory_node = new_gate["source_clock"]
assert len(factory_node.body) == 4
assert dump(factory_node.body[1]) == dump(old_init.body[0])
assert dump(factory_node.body[2]) == dump(old_init.body[1])
assert isinstance(factory_node.body[3], ast.Return) and dump(factory_node.body[3].value) == dump(old_init.body[2].value)

types = json.loads((OUT / "MYPY.json").read_bytes())
assert types["exit"] == 0
for name in (HELPER, GATE):
    assert sha((SOURCE / name).read_bytes()) == types["input_sha256"][name]
static = json.loads((OUT / "static-result.json").read_bytes())
assert len(static) == 2 and all(row["exit"] == 0 for row in static)

common = Path(git("rev-parse", "--git-common-dir").decode().strip())
if not common.is_absolute():
    common = (ROOT / common).resolve()
objects = OUT / "private-objects"
objects.mkdir(exist_ok=True)
environment = dict(os.environ, GIT_INDEX_FILE=str(OUT / "candidate.index"), GIT_OBJECT_DIRECTORY=str(objects), GIT_ALTERNATE_OBJECT_DIRECTORIES=str(common / "objects"))
git("read-tree", ACTUAL, env=environment)
rows = []
for name in (HELPER, GATE):
    raw = (SOURCE / name).read_bytes()
    blob = git("hash-object", "-w", "--stdin", env=environment, raw=raw).decode().strip()
    git("update-index", "--add", "--cacheinfo", "100644," + blob + "," + name, env=environment)
    rows.append({"path": name, "bf5_sha256": sha(data(BF5, name)), "actual_f240_sha256": sha(data(ACTUAL, name)), "target_sha256": sha(raw), "target_blob": blob})
git("diff", "--cached", "--check", ACTUAL, env=environment)
clock_patch = git("diff", "--cached", "--full-index", ACTUAL, "--", HELPER, GATE, env=environment)
combined_patch = git("diff", "--cached", "--full-index", BF5, "--", HELPER, GATE, env=environment)
(OUT / "CLOCK_ONLY.full-index.patch").write_bytes(clock_patch)
(OUT / "COMBINED_BF5_REFERENCE.full-index.patch").write_bytes(combined_patch)
for base, patch, tag in ((ACTUAL, clock_patch, "actual-f240"), (BF5, combined_patch, "combined-bf5")):
    checking = dict(environment, GIT_INDEX_FILE=str(OUT / (tag + ".index")))
    git("read-tree", base, env=checking)
    git("apply", "--cached", "--check", "-", env=checking, raw=patch)
    git("apply", "--cached", "-", env=checking, raw=patch)
    for row in rows:
        assert git("rev-parse", ":" + row["path"], env=checking).decode().strip() == row["target_blob"]

proof = {"base_reference": BF5, "actual_adopted_base": ACTUAL, "paths": rows, "native_value_sha256": sha(old_native.encode()), "native_literal_source_sha256": sha(ast.get_source_segment(before.decode(), old_node).encode()), "native_literal_and_value_byte_held": True, "other_helper_functions_and_all_main_guards_exact_AST_held": True, "read_clock_lazy_before_actual_remote_and_finally_after": True, "existing_Stopwatch_constructor_reused_and_methods_held": True, "all47_controls_byte_held_sha256": sha(data(BF5, TEST)), "both_original_outer_entry_causal_assertions_held": True, "supersedes_one_line_patch_sha256": "7b1c31e617a244dc97efb52f780d8c8fac0d6fce8d0d36b5b65586804e2460fb", "one_line_command_AST_contained": True, "typed_projection_equivalence_bf5_to_f240": {"all_changed_paths": changed, "only_Python_difference_is_absorbed_helper_line": True}, "clock_only_apply_actual_f240": "PASS", "combined_reference_apply_bf5": "PASS", "Mypy2": "PASS", "Ruff2_AST2": "PASS", "host_dependency": {"future_interpreter": "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "venv_python_exists": (ROOT / ".venv/Scripts/python.exe").is_file(), "venv_pydantic_exists": (ROOT / ".venv/Lib/site-packages/pydantic/__init__.py").is_file(), "plain_C314_has_pydantic": Path("C:/Python314/Lib/site-packages/pydantic/__init__.py").is_file(), "imports_or_install_performed": False}, "runtime": "UNRUN_WINDOWS_STATIC_ONLY", "new_reviewed_consumer_sha256_for_Root_policy": rows[0]["target_sha256"], "actual_source_or_shared_workflow_modified": False}
(OUT / "PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
manifest = {"format": "p7.disposition-combined-clock-python-repair.v1", "status": "CACHE_STATIC_READY_RUNTIME_UNRUN", "primary_patch": "CLOCK_ONLY.full-index.patch", "primary_patch_base": ACTUAL, "clock_only_patch_sha256": sha(clock_patch), "combined_reference_patch_sha256": sha(combined_patch), "new_helper_consumer_sha256": rows[0]["target_sha256"], "new_gate_sha256": rows[1]["target_sha256"], "proof_sha256": sha((OUT / "PROOF.json").read_bytes()), "mypy_evidence_sha256": sha((OUT / "MYPY.json").read_bytes()), "source_owner_action": "Extend P6 clock lease, contextual Clock_ONLY adoption, same privileged review, exact reviewed finite consumer policy update/tool review, official B/requiredA before any SSH", "no_claim": ["pytest", "native", "census", "Root_ACK", "cleanup", "phase_acceptance"]}
(OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
members = {"source/" + name: (SOURCE / name).read_bytes() for name in (HELPER, GATE)}
for name in ("CLOCK_ONLY.full-index.patch", "COMBINED_BF5_REFERENCE.full-index.patch", "PROOF.json", "MANIFEST.json", "PLAN.md", "MYPY.json", "static-result.json"):
    members[name] = (OUT / name).read_bytes()
archive = OUT / "DISPOSITION_CLOCK_PYTHON_STATIC.zip"
with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as saved:
    for name, raw in members.items():
        saved.writestr(name, raw)
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None and set(saved.namelist()) == set(members)
    for name, raw in members.items():
        assert saved.read(name) == raw
final = {"manifest_sha256": sha((OUT / "MANIFEST.json").read_bytes()), "archive_sha256": sha(archive.read_bytes()), "archive_bytes": archive.stat().st_size, "archive_members": len(members), "archive_crc_bytes": "PASS", **manifest}
(OUT / "FINAL.json").write_text(json.dumps(final, indent=2) + "\n", encoding="utf-8")
print(json.dumps(final, indent=2))
