"""Mechanical metadata-only continuation of the preserved first runtime harness."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
grant_path = here / "missing3-metadata-continuation-root-grant-01a16039-v1.json"
digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
grant_sha = "10a16eea7175f25ad96131ef92c172e27f007714fe8aae8d216b012eb207669c"
assert digest(grant_path) == grant_sha
old_path = here / "fresh-runtime/epoch-1792645637543712300/host_runner_epoch1.py"
assert old_path.read_bytes() == (here / "run_fresh_runtime_01a16039.py").read_bytes()
old = old_path.read_bytes().decode("utf-8")
changes = [
    ('"""Four sequential immutable Linux legs for the granted NEW private module only."""',
     '"""Three missing legs only; preserve and explicitly reuse diagnosed AMD64-A53."""'),
    ('command=["-c","/control/pytest.ini","--confcutdir="',
     'command=["--rootdir=/tmp/source","-c","/control/pytest.ini","--confcutdir="'),
    ('"four_leg_order":["amd64-A","amd64-B","arm64-A","arm64-B"]',
     '"missing_three_leg_order":["amd64-B","arm64-A","arm64-B"]'),
    ('for architecture, leg in (("amd64","A"),("amd64","B"),("arm64","A"),("arm64","B")):',
     'for architecture, leg in (("amd64","B"),("arm64","A"),("arm64","B")):'),
    ('complete=len(rows)==4 and all(row["status"]=="GREEN_NEW53_ONLY" for row in rows)',
     'complete=len(rows)==3 and all(row["status"]=="GREEN_NEW53_ONLY" for row in rows)'),
    ('"ALL_FOUR_GREEN_NEW_MODULE_ONLY" if complete',
     '"ALL_THREE_MISSING_GREEN_NEW_MODULE_ONLY" if complete'),
    ('"complete_four_green":complete', '"complete_three_missing_green":complete'),
]
new = old
for original, replacement in changes:
    assert new.count(original) == 1, original
    new = new.replace(original, replacement, 1)
restored = new
for original, replacement in reversed(changes):
    assert restored.count(replacement) == 1
    restored = restored.replace(replacement, original, 1)
assert restored == old
ast.parse(new)
path = here / "run_missing3_runtime_01a16039.py"
assert not path.exists()
path.write_bytes(new.encode("utf-8"))
diff_path = here / "missing3-harness-only.diff"
diff_path.write_bytes("".join(difflib.unified_diff(old.splitlines(keepends=True),
    new.splitlines(keepends=True),fromfile="preserved-epoch1-host",tofile="missing3-host")).encode("utf-8"))
report = {
    "status": "METADATA_ONLY_PREPARATION_FOR_THREE_MISSING_LEGS",
    "continuation_grant_sha256": grant_sha,
    "old_host_runner_sha256": digest(old_path),
    "new_host_runner_sha256": digest(path),
    "exact_reverse_bytes": True,
    "behavior_delta": "Inner pytest --rootdir=/tmp/source and outer select only AMD-B/ARM-A/ARM-B; no other command/environment/source/assertion/count/guard changes.",
    "bookkeeping_delta": "Docstring and three-vs-four completion/order/status JSON labels only.",
    "changes": changes,
    "original_AMD_A_raw_and_RED_immutable": True,
    "original_AMD_A_must_not_rerun": True,
    "old_new_inner_delta": "Only pytest argument --rootdir=/tmp/source; no test/source mutation.",
    "diff_sha256": digest(diff_path),
}
report_path = here / "missing3-harness-preparation-proof-01a16039.json"
assert not report_path.exists()
report_path.write_bytes((json.dumps(report, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"harness": str(path), "sha256": digest(path),
                  "proof_sha256": digest(report_path)}))
