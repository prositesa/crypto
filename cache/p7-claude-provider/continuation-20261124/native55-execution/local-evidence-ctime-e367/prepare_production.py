"""Prepare exact bounded host-reader cache proposal; no product import/execution."""

import ast
import hashlib
import json
import os
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
BASE = "e36773bbba3a79642f21e4544bee3b059f586bd0"
HELPER = "scripts/linux_cli_incident_retire.py"
TEST = "tests/unit/scaffold/test_linux_cli_incident_lock_contract.py"


def git(*args, env=None, raw=None):
    result = subprocess.run(["git", *args], cwd=ROOT, env=env, input=raw, capture_output=True)
    assert result.returncode == 0, (args, result.stderr.decode(errors="replace"))
    return result.stdout


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


before = git("show", BASE + ":" + HELPER)
original = before.decode()
anchor = "\n\ndef _read_record(path: Path, limit: int) -> bytes:\n"
addition = '''

def _record_cross_api_identity(meta: os.stat_result) -> tuple[int, ...]:
    # Windows named/held reads can report different stable ctime values.
    identity = _record_identity(meta)
    return identity[:8] if os.name == "nt" else identity
'''
assert original.count(anchor) == 1
after = original.replace(anchor, addition + anchor)
old_first = "        if _record_identity(os.fstat(descriptor)) != _record_identity(before):\n"
new_first = "        held_before = os.fstat(descriptor)\n        if _record_cross_api_identity(held_before) != _record_cross_api_identity(before):\n"
old_final = "            or _record_identity(os.fstat(descriptor)) != _record_identity(before)\n"
new_final = "            or _record_identity(os.fstat(descriptor)) != _record_identity(held_before)\n"
assert after.count(old_first) == after.count(old_final) == 1
after = after.replace(old_first, new_first).replace(old_final, new_final)
assert after.replace(addition, "").replace(new_first, old_first).replace(new_final, old_final) == original
for name, raw in ((HELPER, after.encode()), (TEST, git("show", BASE + ":" + TEST))):
    target = OUT / "source" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
for name in (HELPER, TEST):
    target = OUT / "before" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(git("show", BASE + ":" + name))
common = Path(git("rev-parse", "--git-common-dir").decode().strip())
if not common.is_absolute():
    common = (ROOT / common).resolve()
objects = OUT / "private-objects"
objects.mkdir(exist_ok=True)
env = dict(os.environ, GIT_INDEX_FILE=str(OUT / "preview.index"), GIT_OBJECT_DIRECTORY=str(objects), GIT_ALTERNATE_OBJECT_DIRECTORIES=str(common / "objects"))
git("read-tree", BASE, env=env)
candidate_blob = git("hash-object", "-w", "--stdin", env=env, raw=after.encode()).decode().strip()
git("update-index", "--cacheinfo", "100644," + candidate_blob + "," + HELPER, env=env)
patch = git("diff", "--cached", "--full-index", "--binary", BASE, env=env)
(OUT / "PRODUCTION_ONLY.preview.patch").write_bytes(patch)
tree = ast.parse(after)
native = ast.literal_eval(next(node.value for node in tree.body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "_NATIVE" for target in node.targets)))
record = {"base": BASE, "status": "CACHE_PREVIEW_NOT_SOURCE_ADOPTION_RUNTIME_UNRUN", "helper_sha256": sha(after.encode()), "helper_git_blob": candidate_blob, "preview_patch_sha256": sha(patch), "native_program_sha256": sha(native.encode()), "restoring_three_exact_reader_changes_restores_complete_original": True}
(OUT / "EARLY_PINS.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record, indent=2))
