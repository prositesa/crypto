"""AST real-guard containment, exact source/private-index and archive proof only."""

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
BASE = "b9f4383aabb7d1e8dd11b2e149edb893a3632bf4"
HELPER = "scripts/linux_cli_incident_retire.py"
GATE = "scripts/linux_gate.py"
TEST = "tests/unit/scaffold/test_linux_cli_incident_retire.py"
NEW_TEST = "tests/unit/scaffold/test_linux_cli_incident_read_clock.py"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def git(*args, env=None, raw=None):
    result = subprocess.run(["git", *args], cwd=ROOT, env=env, input=raw, capture_output=True)
    assert result.returncode == 0, (args, result.stderr.decode(errors="replace"))
    return result.stdout

def dump(node):
    return ast.dump(node, include_attributes=False)

def functions(tree):
    return {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}

def native(raw):
    tree = ast.parse(raw)
    node = next(node for node in tree.body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "_NATIVE" for target in node.targets))
    return ast.literal_eval(node.value)

before = git("show", BASE + ":" + HELPER)
after = (SOURCE / HELPER).read_bytes()
old_native, new_native = native(before), native(after)
old_n, new_n = ast.parse(old_native), ast.parse(new_native)
old_fn, new_fn = functions(old_n), functions(new_n)
assert set(new_fn) == set(old_fn) | {"capture_facts"}
for name in old_fn.keys() - {"capture"}:
    assert ast.get_source_segment(old_native, old_fn[name]) == ast.get_source_segment(new_native, new_fn[name]), name
old_fact = ast.get_source_segment(old_native, old_fn["capture"])
new_fact = ast.get_source_segment(new_native, new_fn["capture_facts"])
assert old_fact.split("\n", 1)[1] == new_fact.split("\n", 1)[1]
assert dump(ast.Module(body=old_fn["capture"].body, type_ignores=[])) == dump(ast.Module(body=new_fn["capture_facts"].body, type_ignores=[]))
restored = copy.deepcopy(new_n)
restored.body = [node for node in restored.body if not (isinstance(node, ast.FunctionDef) and node.name == "capture") and not (isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "read_clock" for target in node.targets))]
next(node for node in restored.body if isinstance(node, ast.FunctionDef) and node.name == "capture_facts").name = "capture"
original_outer = next(node for node in old_n.body if isinstance(node, ast.Try))
outer = next(node for node in restored.body if isinstance(node, ast.Try))
assert isinstance(outer.finalbody[0], ast.Assign) and dump(outer.finalbody[0].value) == dump(ast.parse("sys.exception()", mode="eval").body)
outer.finalbody.pop(0)
metadata_emit = outer.finalbody[-2]
assert isinstance(metadata_emit, ast.Try) and "CLI-INCIDENT-READ-CLOCK " in ast.unparse(metadata_emit)
assert metadata_emit.handlers and isinstance(metadata_emit.handlers[0].type, ast.Name) and metadata_emit.handlers[0].type.id == "BaseException"
outer.finalbody.pop(-2)
assert dump(restored) == dump(old_n)
assert dump(outer.finalbody[-1]) == dump(original_outer.finalbody[-1])
wrapper = new_fn["capture"]
assert len([node for node in ast.walk(wrapper) if isinstance(node, ast.Call) and ast.unparse(node.func) == "time.time_ns"]) == 2
assert any(isinstance(node, ast.Raise) and node.exc is None for node in ast.walk(wrapper))
assert "CLI_INCIDENT_READ_CLOCK_CAPTURE_UNCONFIRMED" in ast.unparse(wrapper)

# Host real parsers/Root ACK/command guards and the complete gate executable AST are held.
old_host, new_host = ast.parse(before), ast.parse(after)
old_host_fn, new_host_fn = functions(old_host), functions(new_host)
for name in old_host_fn.keys() - {"main"}:
    assert dump(old_host_fn[name]) == dump(new_host_fn[name]), name
new_main = copy.deepcopy(new_host_fn["main"])
new_main.body = [node for node in new_main.body if not (isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in {"read_clock_metadata", "read_clock_error", "started_utc_ns", "ended_utc_ns"})]
old_main = old_host_fn["main"]
old_try = next(node for node in old_main.body if isinstance(node, ast.Try))
host_try = next(node for node in new_main.body if isinstance(node, ast.Try))
old_at = next(index for index, node in enumerate(old_try.body) if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "clock")
new_at = next(index for index, node in enumerate(host_try.body) if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and ast.unparse(node.value.func) == "link.remote")
assert isinstance(host_try.body[new_at + 1], ast.Try) and isinstance(host_try.body[new_at + 2], ast.If)
host_try.body[new_at:new_at + 3] = copy.deepcopy(old_try.body[old_at:old_at + 3])
for node in ast.walk(new_main):
    if isinstance(node, ast.Dict):
        pairs = [(key, value) for key, value in zip(node.keys, node.values, strict=True) if not (isinstance(key, ast.Constant) and key.value in {"read_started_utc_ns", "read_ended_utc_ns", "native_read_clock", "native_read_clock_error"})]
        node.keys, node.values = [pair[0] for pair in pairs], [pair[1] for pair in pairs]
        for index, key in enumerate(node.keys):
            if isinstance(key, ast.Constant) and key.value == "clock_scope":
                node.values[index] = ast.Constant(value="OUTSIDE_PRODUCT_HORIZON_REMOTE_READ_METADATA")
assert dump(new_main) == dump(old_main)

def strip_docs(tree):
    tree = copy.deepcopy(tree)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)) and node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str):
            node.body.pop(0)
    return tree
old_gate = git("show", BASE + ":" + GATE)
new_gate = (SOURCE / GATE).read_bytes()
assert dump(strip_docs(ast.parse(old_gate))) == dump(strip_docs(ast.parse(new_gate)))
assert ast.get_source_segment(old_gate.decode(), functions(ast.parse(old_gate))["_Stopwatch"]) == ast.get_source_segment(new_gate.decode(), functions(ast.parse(new_gate))["_Stopwatch"])
types = json.loads((OUT / "MYPY.json").read_bytes())
assert types["exit"] == 0
for name in (HELPER, GATE, NEW_TEST):
    assert sha((SOURCE / name).read_bytes()) == types["input_sha256"][name]
assert all(row["exit"] == 0 for row in json.loads((OUT / "static-result.json").read_bytes()))

common = Path(git("rev-parse", "--git-common-dir").decode().strip())
if not common.is_absolute():
    common = (ROOT / common).resolve()
objects = OUT / "private-objects"
objects.mkdir(exist_ok=True)
environment = dict(os.environ, GIT_INDEX_FILE=str(OUT / "candidate.index"), GIT_OBJECT_DIRECTORY=str(objects), GIT_ALTERNATE_OBJECT_DIRECTORIES=str(common / "objects"))
git("read-tree", BASE, env=environment)
rows = []
for name in (HELPER, GATE, NEW_TEST):
    raw = (SOURCE / name).read_bytes()
    blob = git("hash-object", "-w", "--stdin", env=environment, raw=raw).decode().strip()
    git("update-index", "--add", "--cacheinfo", "100644," + blob + "," + name, env=environment)
    rows.append({"path": name, "new_sha256": sha(raw), "target_blob": blob})
patch = git("diff", "--cached", "--full-index", "--binary", BASE, "--", env=environment)
inverse = git("diff", "--cached", "--full-index", "--binary", "-R", BASE, "--", env=environment)
git("diff", "--cached", "--check", BASE, env=environment)
(OUT / "NATIVE_READ_CLOCK.full-index.patch").write_bytes(patch)
(OUT / "NATIVE_READ_CLOCK.inverse.patch").write_bytes(inverse)
checking = dict(environment, GIT_INDEX_FILE=str(OUT / "apply.index"))
git("read-tree", BASE, env=checking)
git("apply", "--cached", "--check", "--binary", "-", env=checking, raw=patch)
git("apply", "--cached", "--binary", "-", env=checking, raw=patch)
for row in rows:
    assert git("rev-parse", ":" + row["path"], env=checking).decode().strip() == row["target_blob"]
git("apply", "--cached", "--check", "--binary", "-", env=checking, raw=inverse)
git("apply", "--cached", "--binary", "-", env=checking, raw=inverse)
assert not git("diff", "--cached", "--name-only", BASE, env=checking)
proof = {"base": BASE, "old_program_sha256": sha(old_native.encode()), "new_program_sha256": sha(new_native.encode()), "original_capture_facts_body_raw_and_AST_held": True, "all_other_native_functions_byte_held": True, "complete_native_real_guard_AST_reconstructed_exactly": True, "original_native_main_and_timer_deadline_and_cleanup_recovered_exactly": True, "clock_never_enters_census_state_or_ACK": True, "all_other_host_parsers_command_and_all_main_guards_reconstructed_exactly": True, "gate_executable_AST_held_Stopwatch_bytes_held": True, "original47_tests_sha256": sha(git("show", BASE + ":" + TEST)), "original47_and_both_outer_causal_assertions_held": True, "plain_host_has_no_product_clock_dependency": True, "UTC_values_are_metadata_not_authority_or_horizon": True, "metadata_output_after_all_real_FD_retirement_attempts": True, "metadata_errors_preserve_primary_native_or_cleanup_error": True, "AST3_Ruff3_Mypy3": "GREEN_STATIC_ONLY", "private_index_apply_exact_blobs_inverse": "PASS", "runtime_tests_or_native_or_SSH": "ALL_UNRUN", "actual_source_or_shared_workflow_edited": False}
(OUT / "PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
manifest = {"format": "p7.native-fact-read-clock-proposal.v1", "status": "CACHE_STATIC_FROZEN_RUNTIME_UNRUN", "base": BASE, "paths": rows, "patch_sha256": sha(patch), "inverse_sha256": sha(inverse), "new_helper_consumer_sha256": rows[0]["new_sha256"], "new_gate_sha256": rows[1]["new_sha256"], "new_native_program_sha256": proof["new_program_sha256"], "old_native_program_sha256": proof["old_program_sha256"], "proof_sha256": sha((OUT / "PROOF.json").read_bytes()), "actual_qualification_required": "P6 scope/contextual adoption + same privileged review + exact finite consumer policy/tool review/controls + official affected B/requiredA before SSH", "phase_or_native_acceptance": False}
(OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
members = {"source/" + name: (SOURCE / name).read_bytes() for name in (HELPER, GATE, NEW_TEST)}
for name in ("MANIFEST.json", "PROOF.json", "PLAN.md", "MYPY.json", "static-result.json", "NATIVE_READ_CLOCK.full-index.patch", "NATIVE_READ_CLOCK.inverse.patch"):
    members[name] = (OUT / name).read_bytes()
archive = OUT / "NATIVE_READ_CLOCK_STATIC.zip"
with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as saved:
    for name, raw in members.items():
        saved.writestr(name, raw)
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None and set(saved.namelist()) == set(members)
    for name, raw in members.items():
        assert saved.read(name) == raw
final = {"manifest_sha256": sha((OUT / "MANIFEST.json").read_bytes()), "archive_sha256": sha(archive.read_bytes()), "archive_bytes": archive.stat().st_size, "archive_members": len(members), "archive_crc_and_exact_bytes": "PASS", **manifest}
(OUT / "FINAL.json").write_text(json.dumps(final, indent=2) + "\n", encoding="utf-8")
print(json.dumps(final, indent=2))
