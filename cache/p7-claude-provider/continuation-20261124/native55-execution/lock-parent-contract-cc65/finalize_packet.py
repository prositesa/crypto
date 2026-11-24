"""Exact two-predicate containment and original producer proof; never execute product/tests."""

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
before, after = blob(BASE, HELPER), (OUT / "source" / HELPER).read_bytes()
old_parent = "and (runs_meta.st_uid, runs_meta.st_gid) == (0, 0)"
new_parent = "and (runs_meta.st_uid, runs_meta.st_gid) in {(0, 0), (1000, 1000)}"
old_lock = "and (lock_before.st_uid, lock_before.st_gid, lock_before.st_nlink) == (0, 0, 1)"
new_lock = "and (lock_before.st_uid, lock_before.st_gid) in {(0, 0), (1000, 1000)}\n        and lock_before.st_nlink == 1"
assert after.decode().count(new_parent) == after.decode().count(new_lock) == 1
restored = after.decode().replace(new_parent, old_parent).replace(new_lock, old_lock).encode()
assert restored == before
old_native, new_native = native(before), native(after)
assert new_native.replace(new_parent, old_parent).replace(new_lock, old_lock) == old_native
old_gate = blob(HISTORY, "scripts/linux_gate.py")
assert sha(old_gate) == "80573aaa89a60cacfce724b81ab51e5bfd2367a131a0a85aaadfe106753aae8f"
gate_tree = ast.parse(old_gate)
router_uid = next(node for node in gate_tree.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "ROUTER_UID")
assert ast.literal_eval(router_uid.value) == 1000
tester = next(node for node in gate_tree.body if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == "AS_TESTER")
assert isinstance(tester.value, ast.Tuple) and "--reuid=" in ast.unparse(tester) and "--regid=" in ast.unparse(tester) and "--clear-groups" in ast.unparse(tester)
mkrun = next(node for node in gate_tree.body if isinstance(node, ast.FunctionDef) and node.name == "mkrun_command")
mkrun_source = ast.get_source_segment(old_gate.decode(), mkrun)
assert "umask 077 && mkdir -p {ROUTER_RUNS}" in mkrun_source and "AS_TESTER" in mkrun_source
lock_class = next(node for node in gate_tree.body if isinstance(node, ast.ClassDef) and node.name == "RouterLock")
acquire = next(node for node in lock_class.body if isinstance(node, ast.FunctionDef) and node.name == "acquire")
acquire_source = ast.get_source_segment(old_gate.decode(), acquire)
assert "os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600" in acquire_source
assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {"chown", "fchown", "lchown"} for node in ast.walk(acquire))
assert all(word in acquire_source for word in ("fcntl.flock", "_root_role_uncertain(previous)", "group_alive(previous)", "os.fsync(fd)"))
types = json.loads((OUT / "MYPY.json").read_bytes())
assert types["exit"] == 0
for name in (HELPER, NEW_TEST):
    assert sha((OUT / "source" / name).read_bytes()) == types["input_sha256"][name]
assert all(row["exit"] == 0 for row in json.loads((OUT / "static-result.json").read_bytes()))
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
(OUT / "LOCK_OWNER_CONTRACT.full-index.patch").write_bytes(patch)
(OUT / "LOCK_OWNER_CONTRACT.inverse.patch").write_bytes(inverse)
checking = dict(env, GIT_INDEX_FILE=str(OUT / "apply.index"))
git("read-tree", BASE, env=checking)
git("apply", "--cached", "--check", "-", env=checking, raw=patch)
git("apply", "--cached", "-", env=checking, raw=patch)
for row in rows:
    assert git("rev-parse", ":" + row["path"], env=checking).decode().strip() == row["git_blob"]
git("apply", "--cached", "--check", "-", env=checking, raw=inverse)
git("apply", "--cached", "-", env=checking, raw=inverse)
assert not git("diff", "--cached", "--name-only", BASE, env=checking)
proof = {"base": BASE, "actual_parent_uid_gid_mode": "UNKNOWN", "actual_lockfile_uid_gid_mode": "UNKNOWN", "native_acceptance": False, "original_gate_sha256": sha(old_gate), "original_contract_extract_sha256": sha((OUT / "ORIGINAL_CONTRACT.txt").read_bytes()), "producer_UID_GID": [1000, 1000], "mkrun_uses_fixed_tester_and_umask077": True, "RouterLock_O_CREAT0600_no_chown_existing_inode": True, "only_two_ownership_predicates_changed": True, "undoing_two_predicates_restores_complete_helper_and_native_exact_bytes": True, "old_program_sha256": sha(old_native.encode()), "new_program_sha256": sha(new_native.encode()), "parent_ISDIR_no0022_nofollow_namedinode_and_freshguards_held": True, "lock_REG_nlink1_mode0600_namedinode_recordequalsowner_flock_deadowner_allfreshguards_held": True, "Root_namespace_marker_boot_prefixes_clocks_deadlines_CLEAN_held": True, "all_old47_tests_byteheld_sha256": sha(blob(BASE, OLD_TEST)), "new_DATA_controls": {"functions": 8, "parameter_cases": 25, "runtime": "UNRUN"}, "AST2_Ruff2_Mypy2": "GREEN_STATIC_ONLY", "private_index_apply_exactblobs_inverse": "PASS", "source_sharedworkflow_SSH_tests_globaldeps_cleanup_actions": "NONE"}
(OUT / "PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
manifest = {"format": "p7.lock-owner-producer-contract-proposal.v1", "status": "CACHE_STATIC_FROZEN_RUNTIME_UNRUN_NOT_SOURCE_LEASE", "base": BASE, "paths": rows, "patch_sha256": sha(patch), "inverse_sha256": sha(inverse), "new_helper_consumer_sha256": rows[0]["sha256"], "old_native_program_sha256": proof["old_program_sha256"], "new_native_program_sha256": proof["new_program_sha256"], "proof_sha256": sha((OUT / "PROOF.json").read_bytes()), "actual_stat_and_native_result": "UNKNOWN_UNRUN", "basis": "Exact original producer contract, not measured failure cause", "owner_action": "P6 custody/adoption/same privileged review + exact finite policy/tool controls/review + official affected B/requiredA before SSH"}
(OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
members = {"source/" + name: (OUT / "source" / name).read_bytes() for name in (HELPER, NEW_TEST)}
for name in ("MANIFEST.json", "PROOF.json", "PLAN.md", "ORIGINAL_CONTRACT.txt", "MYPY.json", "static-result.json", "LOCK_OWNER_CONTRACT.full-index.patch", "LOCK_OWNER_CONTRACT.inverse.patch"):
    members[name] = (OUT / name).read_bytes()
archive = OUT / "LOCK_OWNER_CONTRACT_STATIC.zip"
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
