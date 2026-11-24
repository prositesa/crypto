"""CACHE-only two-predicate producer-contract proposal; no imports/tests/remote access."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
BASE = "cc65b761f283a0f2f3a05a7db52199abe2ef1ab7"
HISTORY = "81dd5fdb01092ad4d593bc51253680e5f6a1044a"
HELPER = "scripts/linux_cli_incident_retire.py"
def blob(head, name):
    return subprocess.run(["git", "show", head + ":" + name], cwd=ROOT, capture_output=True, check=True).stdout
raw = blob(BASE, HELPER)
path = OUT / "before" / HELPER
path.parent.mkdir(parents=True, exist_ok=True)
path.write_bytes(raw)
text = raw.decode()
old_parent = "and (runs_meta.st_uid, runs_meta.st_gid) == (0, 0)"
new_parent = "and (runs_meta.st_uid, runs_meta.st_gid) in {(0, 0), (1000, 1000)}"
old_lock = "and (lock_before.st_uid, lock_before.st_gid, lock_before.st_nlink) == (0, 0, 1)"
new_lock = "and (lock_before.st_uid, lock_before.st_gid) in {(0, 0), (1000, 1000)}\n        and lock_before.st_nlink == 1"
assert text.count(old_parent) == text.count(old_lock) == 1
text = text.replace(old_parent, new_parent).replace(old_lock, new_lock)
path = OUT / "source" / HELPER
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(text, encoding="utf-8", newline="\n")
original = blob(HISTORY, "scripts/linux_gate.py")
assert hashlib.sha256(original).hexdigest() == "80573aaa89a60cacfce724b81ab51e5bfd2367a131a0a85aaadfe106753aae8f"
tree = ast.parse(original)
selected = []
for node in tree.body:
    if isinstance(node, (ast.Assign, ast.AnnAssign)):
        names = [target.id for target in node.targets if isinstance(target, ast.Name)] if isinstance(node, ast.Assign) else [node.target.id] if isinstance(node.target, ast.Name) else []
        if set(names) & {"ROUTER_UID", "AS_TESTER", "ROUTER_RUNS", "ROUTER_LOCK_NAME"}:
            selected.append(ast.get_source_segment(original.decode(), node))
    elif isinstance(node, ast.FunctionDef) and node.name == "mkrun_command":
        selected.append(ast.get_source_segment(original.decode(), node))
    elif isinstance(node, ast.ClassDef) and node.name == "RouterLock":
        selected.append(ast.get_source_segment(original.decode(), node))
(OUT / "ORIGINAL_CONTRACT.txt").write_text("\n\n".join(selected) + "\n", encoding="utf-8", newline="\n")
(OUT / "BASE.json").write_text(json.dumps({"base": BASE, "helper_before_sha256": hashlib.sha256(raw).hexdigest(), "historical_head": HISTORY, "historical_gate_sha256": hashlib.sha256(original).hexdigest(), "actual_parent_stat": "UNKNOWN", "actual_lockfile_stat": "UNKNOWN", "reason": "Proposed from original producer contracts, not inferred actual metadata or native acceptance"}, indent=2) + "\n", encoding="utf-8")
print("TWO_PREDICATES_PREPARED_CACHE_ONLY")
