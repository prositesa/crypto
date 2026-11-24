"""Freeze two owned-path cache repair; AST/Ruff/Mypy only, no product execution."""

import ast
import hashlib
import json
import os
import subprocess
import zipfile
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
BASE = "e36773bbba3a79642f21e4544bee3b059f586bd0"
HELPER = "scripts/linux_cli_incident_retire.py"
TEST = "tests/unit/scaffold/test_linux_cli_incident_lock_contract.py"
OLD_TEST = "tests/unit/scaffold/test_linux_cli_incident_retire.py"
EVIDENCE = OUT.parent / "disposition-measured-parent-retire-prepared-20261124" / "LOCAL_EVIDENCE_METADATA_STABLE_READ.json"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args, env=None, raw=None):
    result = subprocess.run(["git", *args], cwd=ROOT, env=env, input=raw, capture_output=True)
    assert result.returncode == 0, (args, result.stderr.decode(errors="replace"))
    return result.stdout


def blob(name):
    return git("show", BASE + ":" + name)


def native(raw):
    return ast.literal_eval(next(node.value for node in ast.parse(raw).body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "_NATIVE" for target in node.targets)))


before, after = blob(HELPER), (OUT / "source" / HELPER).read_bytes()
addition = '''

def _record_cross_api_identity(meta: os.stat_result) -> tuple[int, ...]:
    # Windows named/held reads can report different stable ctime values.
    identity = _record_identity(meta)
    return identity[:8] if os.name == "nt" else identity
'''
old_first = "        if _record_identity(os.fstat(descriptor)) != _record_identity(before):\n"
new_first = "        held_before = os.fstat(descriptor)\n        if _record_cross_api_identity(held_before) != _record_cross_api_identity(before):\n"
old_final = "            or _record_identity(os.fstat(descriptor)) != _record_identity(before)\n"
new_final = "            or _record_identity(os.fstat(descriptor)) != _record_identity(held_before)\n"
restored = after.decode().replace(addition, "").replace(new_first, old_first).replace(new_final, old_final).encode()
assert restored == before
assert native(after) == native(before)
assert sha(native(after).encode()) == "b31f9eb465edf229750b596bfd47c83ff3fa34f4e563447444f29e2d012740f4"
old_tree, new_tree = ast.parse(before), ast.parse(after)
for name in ("_record_identity", "parse_ack", "parse_census", "canonical", "command", "main"):
    old = next(node for node in old_tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
    new = next(node for node in new_tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
    assert ast.get_source_segment(before.decode(), old) == ast.get_source_segment(after.decode(), new)
old_tests = blob(TEST)
new_tests = (OUT / "source" / TEST).read_bytes()
old_body = old_tests[old_tests.index(b"def metadata("):]
assert new_tests.count(old_body) == 1
assert sha(EVIDENCE.read_bytes()) == "300b32dff9e937af22062420375fe780f00cbba8e7998b910269d3765cec7fb8"
measured = json.loads(EVIDENCE.read_bytes())
row = next(row for row in measured["rows"] if row["name"] == "census.json")
assert row["named_before"] == row["named_after"] and row["held_before"] == row["held_after"]
assert [field for field in row["named_before"] if row["named_before"][field] != row["held_before"][field]] == ["st_ctime_ns"]
assert row["read_bytes"] == 415815 and row["read_sha256"] == "8a07d97a8169ffefd38c63629d4782bc2ec00d5831861e1e5d91b51671efa8c2"
(OUT / "MEASUREMENT.json").write_bytes(EVIDENCE.read_bytes())
typing = json.loads((OUT / "MYPY.json").read_bytes())
assert typing["exit"] == 0
for name in (HELPER, TEST):
    assert sha((OUT / "source" / name).read_bytes()) == typing["input_sha256"][name]
assert all(row["exit"] == 0 for row in json.loads((OUT / "static-result.json").read_bytes()))

common = Path(git("rev-parse", "--git-common-dir").decode().strip())
if not common.is_absolute():
    common = (ROOT / common).resolve()
objects = OUT / "private-objects"
objects.mkdir(exist_ok=True)
env = dict(os.environ, GIT_INDEX_FILE=str(OUT / "candidate.index"), GIT_OBJECT_DIRECTORY=str(objects), GIT_ALTERNATE_OBJECT_DIRECTORIES=str(common / "objects"))
git("read-tree", BASE, env=env)
rows = []
for name in (HELPER, TEST):
    raw = (OUT / "source" / name).read_bytes()
    target = git("hash-object", "-w", "--stdin", env=env, raw=raw).decode().strip()
    git("update-index", "--cacheinfo", "100644," + target + "," + name, env=env)
    rows.append({"path": name, "sha256": sha(raw), "git_blob": target})
patch = git("diff", "--cached", "--full-index", "--binary", BASE, "--", env=env)
inverse = git("diff", "--cached", "--full-index", "--binary", "-R", BASE, "--", env=env)
git("diff", "--cached", "--check", BASE, env=env)
(OUT / "LOCAL_EVIDENCE_CTIME.full-index.patch").write_bytes(patch)
(OUT / "LOCAL_EVIDENCE_CTIME.inverse.patch").write_bytes(inverse)
checking = dict(env, GIT_INDEX_FILE=str(OUT / "apply.index"))
git("read-tree", BASE, env=checking)
git("apply", "--cached", "--check", "-", env=checking, raw=patch)
git("apply", "--cached", "-", env=checking, raw=patch)
for row in rows:
    assert git("rev-parse", ":" + row["path"], env=checking).decode().strip() == row["git_blob"]
git("apply", "--cached", "--check", "-", env=checking, raw=inverse)
git("apply", "--cached", "-", env=checking, raw=inverse)
assert not git("diff", "--cached", "--name-only", BASE, env=checking)

old_names = {node.name for node in ast.parse(old_tests).body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")}
new_controls = [node.name for node in ast.parse(new_tests).body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_") and node.name not in old_names]
plan = """# Local evidence ctime repair: measured e367 refusal

Actual official RetireE367 refused EVIDENCE locally before check_target/native.
Archive070904928c30a00287ddd70875655e10826ab2c33e2bd93c48db07e8985d67eb.
The bounded public metadata read300b32 showed all eight common fields equal,
named lstat9 stable before/after, held fstat9 stable before/after, and only ctime
different across those APIs. Census415815B hash8a07d97a... was exact; ACK399B
hash4fe4501e... had all nine fields equal. No remote retirement was dispatched.

Production change is restricted to the existing local evidence reader. It keeps
_record_identity's complete nine fields. Initial named/held binding compares the
common eight fields only on Windows; Linux retains all nine. The initial held
fstat result is retained independently, then the final held fstat9 compares to it;
final named lstat9 still compares to initial named lstat9. ctime remains a strict
same-API change detector, including on Windows. It is not normalized to mtime or
birthtime, removed from all validation, or used as authority.

The exact nativeb31, Gate, Root-lock guard, clocks/deadlines, endpoint/ACK binding,
byte bounds, FD/no-follow/no-link checks, hashes and all other source bytes remain
unchanged. Existing47 incident assertions and existing25 DATA are byte-held.
New controls call the actual reader with real Linux file descriptors and isolated
Windows metadata DATA; no global os.name change and no mirrored reader predicate.
Only AST/Ruff/Mypy and private-index apply/inverse have run on Windows. All new
product tests/runtime are UNRUN and must run through the original official gates.

Parent/P6 owns actual source adoption, same privileged source review, exact finite
consumer tool update/controls/review and affected official B/requiredA. New source
requires fresh census and fresh Root ACK; e367 ACK must not authorize another head.
No tracked source, shared tool, SSH, native operation or cleanup was changed here.
"""
(OUT / "PLAN.md").write_text(plan, encoding="utf-8")
proof = {
    "base": BASE,
    "actual_refusal": "LOCAL_EVIDENCE_BEFORE_CHECKTARGET_OR_NATIVE",
    "measured_metadata_sha256": sha(EVIDENCE.read_bytes()),
    "measured_named9_stable_held9_stable_only_cross_ctime_differs": True,
    "cross_API_comparison": {"Windows": 8, "Linux": 9},
    "same_API_before_after_comparison_fields": {"named": 9, "held": 9},
    "record_identity9_RAWexact": True,
    "only_three_bounded_reader_changes_restore_complete_original": True,
    "native_program_RAWexact_sha256": sha(native(after).encode()),
    "Gate_RAWexact_sha256": sha(blob("scripts/linux_gate.py")),
    "original47_RAWexact_sha256": sha(blob(OLD_TEST)),
    "original25_DATA_body_RAWexact_sha256": sha(old_body),
    "original25_DATA_fullfile_before_sha256": sha(old_tests),
    "new_actual_reader_controls": new_controls,
    "AST2_Ruff2_Mypy2": "GREEN_STATIC_ONLY",
    "private_index_apply_exactblobs_inverse": "PASS",
    "new_product_tests_runtime": "UNRUN",
    "fresh_Census_ACK_required_for_new_head": True,
    "source_custody_sharedworkflow_SSH_native_cleanup": "NONE",
}
(OUT / "PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
manifest = {"format": "p7.local-evidence-ctime-repair.v1", "status": "CACHE_STATIC_FROZEN_RUNTIME_UNRUN_NOT_SOURCE_LEASE", "base": BASE, "paths": rows, "patch_sha256": sha(patch), "inverse_sha256": sha(inverse), "helper_consumer_sha256": rows[0]["sha256"], "native_program_sha256": proof["native_program_RAWexact_sha256"], "proof_sha256": sha((OUT / "PROOF.json").read_bytes()), "metadata_proof_sha256": sha(EVIDENCE.read_bytes()), "runtime_or_native_acceptance": False, "owner_action": "Exact adopted source same privileged CLOSED0; finite consumer tool controls/review; official affected B/requiredA; fresh Census+RootACK before native retire"}
(OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
members = {"source/" + name: (OUT / "source" / name).read_bytes() for name in (HELPER, TEST)}
for name in ("MANIFEST.json", "PROOF.json", "PLAN.md", "MEASUREMENT.json", "MYPY.json", "static-result.json", "LOCAL_EVIDENCE_CTIME.full-index.patch", "LOCAL_EVIDENCE_CTIME.inverse.patch"):
    members[name] = (OUT / name).read_bytes()
archive = OUT / "LOCAL_EVIDENCE_CTIME_STATIC.zip"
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
