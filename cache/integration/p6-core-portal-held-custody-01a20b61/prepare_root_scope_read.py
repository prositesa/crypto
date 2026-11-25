"""CACHE source preparation only; no program, PLAN or remote execution."""
import ast
import hashlib
import json
from pathlib import Path

A = Path(__file__).resolve().parent
OLD = A / "v3-r2-worker"
NEW = A / "v3-root-scope-read"
NEW.mkdir(exist_ok=False)
body = (OLD / "native_readonly_probe.py").read_text()
body = body.replace("ACTOR_UIDS = frozenset({1000, 1001, 1002, 1003, 1010})", "ACTOR_UIDS = frozenset({0, 1000, 1001, 1002, 1003, 1010})")
anchor = "def capture() -> dict[str, Any]:"
addition = '''def observer_ancestry(timer: int) -> dict[str, Any]:
    """Numeric at-read self/parent chain, each linked to its real held pidfd."""
    pid = os.getpid()
    records: list[dict[str, Any]] = []
    seen: set[int] = set()
    for _ in range(64):
        active(timer)
        if pid == 1:
            return {"state": "OBSERVED_AT_READ", "pid1_boundary": 1, "processes": records}
        if pid <= 1 or pid in seen:
            return {"state": "UNOBSERVED_CHAIN", "processes": records, "next_pid": pid}
        seen.add(pid)
        item = proc_record(pid)
        records.append(item)
        if item["state"] != "OBSERVED":
            return {"state": "UNOBSERVED_CHAIN", "processes": records, "next_pid": pid}
        pid = item["ppid"]
    return {"state": "UNOBSERVED_CHAIN_LIMIT", "processes": records, "next_pid": pid}


'''
assert body.count(anchor) == 1
body = body.replace(anchor, addition + anchor)
anchor = '        pids = sorted(\n'
assert body.count(anchor) == 1
body = body.replace(anchor, '        ancestry_before = observer_ancestry(timer)\n' + anchor)
anchor = '        root = "/scratch/linux-gate-installed-role/" + RUN\n'
added = '''        ancestry_after = observer_ancestry(timer)
        ancestry_stable = (
            ancestry_before == ancestry_after
            and ancestry_before["state"] == "OBSERVED_AT_READ"
        )
        ancestor_pids = (
            {item["pid"] for item in ancestry_before["processes"]} if ancestry_stable else set()
        )
        root_candidates = [
            item for item in processes if 0 in item.get("credentials", {}).get("Uid", [])
        ]
        unresolved_root = [item for item in root_candidates if item["pid"] not in ancestor_pids]
'''
assert body.count(anchor) == 1
body = body.replace(anchor, added + anchor)
anchor = '            "actor_group_session_processes_at_read": processes,\n'
assert body.count(anchor) == 1
body = body.replace(anchor, anchor + '''            "observer_ancestry_before": ancestry_before,
            "observer_ancestry_after": ancestry_after,
            "observer_ancestry_stable_at_read": ancestry_stable,
            "root_processes_outside_observer_ancestry_at_read": unresolved_root,
            "root_scope_is_at_read_only_not_future_authority": True,
''')
ast.parse(body)
(NEW / "native_readonly_probe.py").write_text(body, newline="\n")
host = (OLD / "capture_once.py").read_text().replace('LABEL = "READ-P6-CORE-PORTAL-E694-20261125"', 'LABEL = "READ-P6-ROOT-SCOPE-E694-20261125"')
(NEW / "capture_once.py").write_text(host, newline="\n")
(NEW / "original_namespace_source.txt").write_bytes((OLD / "original_namespace_source.txt").read_bytes())
before = ast.parse((OLD / "native_readonly_probe.py").read_text())
after = ast.parse(body)
olddefs = {node.name: ast.dump(node, include_attributes=False) for node in before.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
newdefs = {node.name: ast.dump(node, include_attributes=False) for node in after.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
held = sorted(name for name in olddefs if olddefs[name] == newdefs[name])
changed = sorted(name for name in olddefs if olddefs[name] != newdefs[name])
assert changed == ["capture"]
(NEW / "SOURCE-DELTA.json").write_text(json.dumps({"purpose": "Small Root numeric process coverage observation; no effects", "baseline_probe_sha256": hashlib.sha256((OLD / "native_readonly_probe.py").read_bytes()).hexdigest(), "unchanged_original_defs": held, "changed_original_defs": changed, "added_def": "observer_ancestry", "private_content_or_signal_or_cleanup": False}, indent=2) + "\n")
print(NEW)
