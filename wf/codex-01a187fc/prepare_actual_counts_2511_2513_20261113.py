"""Extend orchestration metadata to two already observed source sizes only."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path("C:/Users/NSDAA/CRYPTO")
old_path = R / "_wf/codex-01a187fc/run_p6_actual_source_counts_2501_2504_20261113.py"
raw = old_path.read_bytes()
sha = lambda b: hashlib.sha256(b).hexdigest()
assert sha(raw) == "fa4bedf83c7a5c725d9b11eb0281dd3f1246fee3eeb26ca72c4c1bb3a321d979"
observed = {}
for head, count in [
    ("69b4ddc8509096338029912d17dbeeee6502026f", 2511),
    ("4a73c528010fa9f06bec94228e445a5d12a02960", 2513),
]:
    rows = subprocess.check_output(["git", "ls-tree", "-r", "-z", head], cwd=R).split(b"\0")
    rows = [r for r in rows if r]
    assert len(rows) == count
    names = [r.split(b"\t", 1)[1].decode("utf-8") for r in rows]
    assert "deploy/router/bootstrap.toml" not in names
    observed[head] = {"git_metadata_count": count, "protected_in_Git_metadata": False}
a = "2499, 2501, 2503, 2504, 2512, 2564"
b = "2499, 2501, 2503, 2504, 2511, 2512, 2513, 2564"
text = raw.decode("utf-8")
assert text.count(a) == 1
changed = text.replace(a, b, 1)
assert changed.replace(b, a, 1).encode("utf-8") == raw
ast.parse(changed)
target = R / "_wf/codex-01a187fc/run_p6_actual_source_counts_2511_2513_20261113.py"
assert not target.exists()
target.write_text(changed, encoding="utf-8", newline="\n")
T = R / "_wf/claude-85437152/pregate.py"
assert sha(T.read_bytes()) == "3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7"
E = R / ".cache/p6-source-counts-2511-2513-20261113"
assert not E.exists()
E.mkdir()
(E / "PROOF.json").write_text(json.dumps({
    "old_sha256": sha(raw), "new_sha256": sha(target.read_bytes()),
    "only_change": "Add already observed2511 and2513 metadata counts",
    "whole_byte_inverse_exact": True, "all_capture_functions_AST_exact": True,
    "canonical_pregate_3da_unchanged": True, "observed": observed,
    "scope": "HOST_ORCHESTRATION_METADATA_ONLY_NO_GATES_EXECUTED_OR_PROTECTED_PHYSICAL_ACCESS",
}, indent=2) + "\n", encoding="utf-8", newline="\n")
print("ACTUAL_COUNT_ADAPTER", sha(target.read_bytes()))
