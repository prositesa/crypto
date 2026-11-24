"""Freeze measured parent-only cache proposal; no product/test execution."""

import ast
import hashlib
import json
import os
import subprocess
import zipfile
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
BASE = "cc65b761f283a0f2f3a05a7db52199abe2ef1ab7"
HISTORY = "81dd5fdb01092ad4d593bc51253680e5f6a1044a"
HELPER = "scripts/linux_cli_incident_retire.py"
NEW_TEST = "tests/unit/scaffold/test_linux_cli_incident_lock_contract.py"
OLD_TEST = "tests/unit/scaffold/test_linux_cli_incident_retire.py"
EVIDENCE = OUT.parent.parent / "lock-public-metadata-cc65-20261124"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args, env=None, raw=None):
    result = subprocess.run(["git", *args], cwd=ROOT, env=env, input=raw, capture_output=True)
    assert result.returncode == 0, (args, result.stderr.decode(errors="replace"))
    return result.stdout


def blob(head, name):
    return git("show", head + ":" + name)


def native(raw):
    return ast.literal_eval(next(node.value for node in ast.parse(raw).body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "_NATIVE" for target in node.targets)))


before = blob(BASE, HELPER)
after = (OUT / "source" / HELPER).read_bytes()
old_parent = "and (runs_meta.st_uid, runs_meta.st_gid) == (0, 0)"
new_parent = "and (runs_meta.st_uid, runs_meta.st_gid) in {(0, 0), (1000, 1000)}"
lock_guard = "and (lock_before.st_uid, lock_before.st_gid, lock_before.st_nlink) == (0, 0, 1)"
assert after.decode().count(new_parent) == before.decode().count(old_parent) == 1
assert after.decode().replace(new_parent, old_parent).encode() == before
assert before.decode().count(lock_guard) == after.decode().count(lock_guard) == 1
old_native, new_native = native(before), native(after)
assert new_native.replace(new_parent, old_parent) == old_native

observed = json.loads((EVIDENCE / "OPERATION.json").read_bytes())
assert observed["head"] == BASE and observed["status"] == "OBSERVED_SOURCE_UNCHANGED"
assert observed["child_exit"] == 0 and observed["before"] == {**observed["after"], "utc": observed["before"]["utc"]}
assert observed["facts"]["runs"][:6] == [66304, 35656865, 0o40700, 1000, 1000, 2]
assert observed["facts"]["lock"][:6] == [66304, 35656920, 0o100600, 0, 0, 1]
assert observed["facts"]["mutations"] is False
assert observed["facts"]["content_read"] is False and observed["facts"]["flock_attempted"] is False

old_gate = blob(HISTORY, "scripts/linux_gate.py")
assert sha(old_gate) == "80573aaa89a60cacfce724b81ab51e5bfd2367a131a0a85aaadfe106753aae8f"
gate_tree = ast.parse(old_gate)
router_uid = next(node for node in gate_tree.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "ROUTER_UID")
assert ast.literal_eval(router_uid.value) == 1000
tester = next(node for node in gate_tree.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "AS_TESTER")
assert "--reuid=" in ast.unparse(tester) and "--regid=" in ast.unparse(tester) and "--clear-groups" in ast.unparse(tester)
mkrun = next(node for node in gate_tree.body if isinstance(node, ast.FunctionDef) and node.name == "mkrun_command")
mkrun_source = ast.get_source_segment(old_gate.decode(), mkrun)
assert "umask 077 && mkdir -p {ROUTER_RUNS}" in mkrun_source and "AS_TESTER" in mkrun_source
(OUT / "ORIGINAL_CONTRACT.txt").write_bytes((OUT.parent / "ORIGINAL_CONTRACT.txt").read_bytes())
for name in ("OPERATION.json", "ARCHIVE.json"):
    (OUT / ("MEASUREMENT_" + name)).write_bytes((EVIDENCE / name).read_bytes())

typing = json.loads((OUT / "MYPY.json").read_bytes())
assert typing["exit"] == 0
for name in (HELPER, NEW_TEST):
    assert sha((OUT / "source" / name).read_bytes()) == typing["input_sha256"][name]
assert all(row["exit"] == 0 for row in json.loads((OUT / "static-result.json").read_bytes()))
test_tree = ast.parse((OUT / "source" / NEW_TEST).read_bytes())
tests = [node for node in test_tree.body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")]
case_count = 0
for node in tests:
    count = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == "parametrize":
            assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
            count *= len(decorator.args[1].elts)
    case_count += count
assert len(tests) == 9 and case_count == 25

common = Path(git("rev-parse", "--git-common-dir").decode().strip())
if not common.is_absolute():
    common = (ROOT / common).resolve()
objects = OUT / "private-objects"
objects.mkdir(exist_ok=True)
env = dict(os.environ, GIT_INDEX_FILE=str(OUT / "candidate.index"), GIT_OBJECT_DIRECTORY=str(objects), GIT_ALTERNATE_OBJECT_DIRECTORIES=str(common / "objects"))
git("read-tree", BASE, env=env)
rows = []
for name in (HELPER, NEW_TEST):
    raw = (OUT / "source" / name).read_bytes()
    target = git("hash-object", "-w", "--stdin", env=env, raw=raw).decode().strip()
    git("update-index", "--add", "--cacheinfo", "100644," + target + "," + name, env=env)
    rows.append({"path": name, "sha256": sha(raw), "git_blob": target})
patch = git("diff", "--cached", "--full-index", "--binary", BASE, "--", env=env)
inverse = git("diff", "--cached", "--full-index", "--binary", "-R", BASE, "--", env=env)
git("diff", "--cached", "--check", BASE, env=env)
(OUT / "MEASURED_PARENT_ONLY.full-index.patch").write_bytes(patch)
(OUT / "MEASURED_PARENT_ONLY.inverse.patch").write_bytes(inverse)
checking = dict(env, GIT_INDEX_FILE=str(OUT / "apply.index"))
git("read-tree", BASE, env=checking)
git("apply", "--cached", "--check", "-", env=checking, raw=patch)
git("apply", "--cached", "-", env=checking, raw=patch)
for row in rows:
    assert git("rev-parse", ":" + row["path"], env=checking).decode().strip() == row["git_blob"]
git("apply", "--cached", "--check", "-", env=checking, raw=inverse)
git("apply", "--cached", "-", env=checking, raw=inverse)
assert not git("diff", "--cached", "--name-only", BASE, env=checking)

plan = """# Measured parent-only repair proposal

One official read-only Gate cc65/test2 observation measured /data/test-runs as
1000:1000 mode0700 and .runner.lock as Root0:0 mode0600 nlink1. Archive:
91789e7cdb6c1b31b20528b389adf9fea90052666c0610e81df274d91d741017.
The original Gate80573 producer also fixes ROUTER_UID=1000 and creates the runs
directory through AS_TESTER with umask077. This is measured support for changing
only the parent ownership predicate to paired Root0 or tester1000.

The lockfile Root0/nlink1/0600 predicate remains raw-exact. UID1000 lockfiles
remain refused. All remaining helper bytes, namespace Root rules, fd/inode
custody, flock/record/dead-owner guards, complete rechecks, time budgets, CLEAN,
ACK and original 47 controls are unchanged. Old899/tool899 are retained,
unapproved, and must not be applied.

Prepared DATA controls exercise the consumed parent predicate for paired1000,
foreign1001, mixed owner pairs, writable modes and wrong type. Lock controls use
Root0 for causal nlink/mode/type failures and separately reject tester1000.
AST/Ruff/Mypy2 and private-index apply/inverse only; all runtime UNRUN.

P6 must adopt under source custody, obtain same privileged exact-source CLOSED0,
then tool owner must update the single finite consumer hash and run existing
tool controls/review, then official affected B plus tool-required A. No SSH,
native census, retirement or acceptance is authorized by this cache packet.
"""
(OUT / "PLAN.md").write_text(plan, encoding="utf-8")
proof = {
    "base": BASE,
    "actual_parent_uid_gid_mode": "1000:1000 0700",
    "actual_lockfile_uid_gid_mode_nlink": "0:0 0600 nlink1",
    "measurement_archive_sha256": "91789e7cdb6c1b31b20528b389adf9fea90052666c0610e81df274d91d741017",
    "measurement_files_sha256": {name: sha((EVIDENCE / name).read_bytes()) for name in ("OPERATION.json", "ARCHIVE.json")},
    "original_gate_sha256": sha(old_gate),
    "fixed_producer_UID_GID": [1000, 1000],
    "mkrun_uses_fixed_tester_and_umask077": True,
    "production_delta_predicates": 1,
    "undo_parent_predicate_restores_complete_helper_and_native_bytes": True,
    "lockfile_Root0_nlink1_0600_predicate_RAWexact": True,
    "all_other_real_guards_clocks_deadlines_ACK_CLEAN_RAWexact": True,
    "old_program_sha256": sha(old_native.encode()),
    "new_program_sha256": sha(new_native.encode()),
    "all_old47_tests_byteheld_sha256": sha(blob(BASE, OLD_TEST)),
    "new_DATA_controls": {"functions": len(tests), "parameter_cases": case_count, "runtime": "UNRUN"},
    "AST2_Ruff2_Mypy2": "GREEN_STATIC_ONLY",
    "private_index_apply_exactblobs_inverse": "PASS",
    "native_acceptance": False,
    "old899_tool899": "RETAINED_IMMUTABLE_UNAPPROVED_DO_NOT_APPLY",
    "tracked_source_sharedworkflow_SSH_runtime_tests_cleanup_actions": "NONE",
}
(OUT / "PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
manifest = {
    "format": "p7.measured-lock-parent-only.v1",
    "status": "CACHE_STATIC_FROZEN_RUNTIME_UNRUN_NOT_SOURCE_LEASE",
    "base": BASE,
    "paths": rows,
    "patch_sha256": sha(patch),
    "inverse_sha256": sha(inverse),
    "helper_consumer_sha256": rows[0]["sha256"],
    "old_native_program_sha256": proof["old_program_sha256"],
    "native_program_sha256": proof["new_program_sha256"],
    "proof_sha256": sha((OUT / "PROOF.json").read_bytes()),
    "measurement_archive_sha256": proof["measurement_archive_sha256"],
    "production_delta": "ONE measured parent ownership predicate only; lockfile Root0 guard raw-exact",
    "runtime_or_native_acceptance": False,
    "old899_tool899": proof["old899_tool899"],
    "owner_action": "P6 custody + exact-source same privileged CLOSED0; finite consumer tool controls/review; official affected B/requiredA before SSH",
}
(OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
members = {"source/" + name: (OUT / "source" / name).read_bytes() for name in (HELPER, NEW_TEST)}
for name in ("MANIFEST.json", "PROOF.json", "PLAN.md", "ORIGINAL_CONTRACT.txt", "MEASUREMENT_OPERATION.json", "MEASUREMENT_ARCHIVE.json", "MYPY.json", "static-result.json", "MEASURED_PARENT_ONLY.full-index.patch", "MEASURED_PARENT_ONLY.inverse.patch"):
    members[name] = (OUT / name).read_bytes()
archive = OUT / "MEASURED_PARENT_ONLY_STATIC.zip"
with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as saved:
    for name, raw in members.items():
        saved.writestr(name, raw)
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None and set(saved.namelist()) == set(members)
    for name, raw in members.items():
        assert saved.read(name) == raw
final = {"manifest_sha256": sha((OUT / "MANIFEST.json").read_bytes()), "archive_sha256": sha(archive.read_bytes()), "archive_bytes": archive.stat().st_size, "archive_members": len(members), "archive_crc_and_exactbytes": "PASS", **manifest}
(OUT / "FINAL.json").write_text(json.dumps(final, indent=2) + "\n", encoding="utf-8")
print(json.dumps(final, indent=2))
