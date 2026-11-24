"""CACHE measured minimum: one parent predicate, Root lockfile bytes held."""

import ast
import hashlib
import json
import os
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
BASE = "cc65b761f283a0f2f3a05a7db52199abe2ef1ab7"
HELPER = "scripts/linux_cli_incident_retire.py"
TEST = "tests/unit/scaffold/test_linux_cli_incident_lock_contract.py"
def git(*args, env=None, data=None):
    result = subprocess.run(["git", *args], cwd=ROOT, env=env, input=data, capture_output=True)
    assert result.returncode == 0, (args, result.stderr.decode(errors="replace"))
    return result.stdout
def sha(raw):
    return hashlib.sha256(raw).hexdigest()
before = git("show", BASE + ":" + HELPER)
old = "and (runs_meta.st_uid, runs_meta.st_gid) == (0, 0)"
new = "and (runs_meta.st_uid, runs_meta.st_gid) in {(0, 0), (1000, 1000)}"
assert before.decode().count(old) == 1
after = before.decode().replace(old, new).encode()
assert after.decode().replace(new, old).encode() == before
for folder, data in (("before", before), ("source", after)):
    path = OUT / folder / HELPER
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
tests = (OUT.parent / "source" / TEST).read_text()
tests = tests.replace("Fixed legitimate owner-pair contract DATA; never actual native metadata/approval.", "Measured parent-only repair DATA; Root lockfile predicate stays unchanged.")
old_case = '@pytest.mark.parametrize("owner", [(0, 0), (1000, 1000)])\ndef test_lock_admits_either_original_creator_without_relaxing_file_contract('
new_case = '@pytest.mark.parametrize("owner", [(0, 0)])\ndef test_original_root_only_lock_guard_stays_unchanged('
assert tests.count(old_case) == 1
tests = tests.replace(old_case, new_case)
tests += '\n\ndef test_lock_test_uid_is_still_refused_by_the_unchanged_root_only_guard() -> None:\n    assert not admitted("lock_before", metadata(1000, 1000, stat.S_IFREG | 0o600))\n'
path = OUT / "source" / TEST
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(tests, encoding="utf-8", newline="\n")
observation = ROOT / ".cache/p7-claude-provider/continuation-20261124/native55-execution/lock-public-metadata-cc65-20261124"
op = json.loads((observation / "OPERATION.json").read_bytes())
assert op["head"] == BASE and op["child_exit"] == 0 and op["status"] == "OBSERVED_SOURCE_UNCHANGED"
assert op["facts"]["runs"][3:5] == [1000, 1000]
assert op["facts"]["lock"][3:6] == [0, 0, 1]
assert op["facts"]["runs"][2] & 0o777 == 0o700 and op["facts"]["lock"][2] & 0o777 == 0o600
native = ast.literal_eval(next(node.value for node in ast.parse(after).body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "_NATIVE" for target in node.targets)))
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
    blob = git("hash-object", "-w", "--stdin", env=env, data=raw).decode().strip()
    git("update-index", "--add", "--cacheinfo", "100644," + blob + "," + name, env=env)
    rows.append({"path": name, "sha256": sha(raw), "git_blob": blob})
patch = git("diff", "--cached", "--full-index", "--binary", BASE, "--", env=env)
inverse = git("diff", "--cached", "--full-index", "--binary", "-R", BASE, "--", env=env)
(OUT / "MEASURED_PARENT_ONLY.full-index.patch").write_bytes(patch)
(OUT / "MEASURED_PARENT_ONLY.inverse.patch").write_bytes(inverse)
manifest = {"format": "p7.measured-lock-parent-only.v1", "status": "PREPARED_CACHE_STATIC_CHECKS_PENDING_RUNTIME_UNRUN", "base": BASE, "paths": rows, "patch_sha256": sha(patch), "inverse_sha256": sha(inverse), "helper_consumer_sha256": sha(after), "native_program_sha256": sha(native.encode()), "production_delta": "ONE parent ownership predicate only; lockfile Root0 predicate and all other bytes unchanged", "measured_evidence_archive_sha256": "91789e7cdb6c1b31b20528b389adf9fea90052666c0610e81df274d91d741017", "measured_parent": "UID:GID1000:1000 mode0700 dev66304 ino35656865", "measured_lockfile": "UID:GID0:0 mode0600 nlink1 dev66304 ino35656920", "old899_and_tool899": "RETAINED_IMMUTABLE_UNAPPROVED_DO_NOT_APPLY", "runtime_or_native_acceptance": False}
(OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(json.dumps(manifest, indent=2))
