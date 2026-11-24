"""Read the existing P7-owned exact-source qualification archives without replay or mutation."""

import hashlib
import json
from pathlib import Path
import zipfile


CANON = Path("C:/Users/NSDAA/CRYPTO")
ROOT = CANON / ".cache/integration/p6-version-simplify-01a20b61/native55-adoption-20261124"
target = ROOT / "p7-owned-results-readonly.json"
if target.exists():
    raise RuntimeError("Preserve previous observed result")
rows = {}


def walk(value):
    yield value
    if isinstance(value, dict):
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


for leg in ("A", "B"):
    label = f"P6-NATIVE55-9ADA-{leg}"
    result_path = CANON / ".cache/integration/qualifications" / label / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    if result["head"] != "9ada5008ac5024f96bc3654c92333e44ee00a881" or result["base"] != "a47b74d2e35fc4abdf9883c0476e58a022c449ee":
        raise RuntimeError("Exact actual reused source/base differs")
    archive_path = Path(result["archive"])
    if hashlib.sha256(archive_path.read_bytes()).hexdigest() != result["archive_sha256"]:
        raise RuntimeError("Original archive digest differs")
    with zipfile.ZipFile(archive_path) as archive:
        summary = json.loads(archive.read(f"linux-gate/run-0001/summary.json").decode("utf-8"))
    failures = {}
    counts = []
    for node in walk(summary):
        if not isinstance(node, dict):
            continue
        if node.get("kind") in {"failed", "error"} and isinstance(node.get("id"), str):
            failures[node["id"]] = {"kind": node["kind"], "fingerprint": node.get("fingerprint"), "lines": node.get("lines", [])}
        if "passed" in node and "failed" in node:
            counts.append({key: value for key, value in node.items() if isinstance(value, int | float | str)})
    rows[leg] = {"label": label, "head": result["head"], "base": result["base"], "status": result["status"], "identity": result["identity"], "archive_sha256": result["archive_sha256"], "worktree_removed": result["worktree_removed"], "exit": result["exit"], "counts": counts, "failed": failures, "execution_owner": "P7-01a20b62", "source_owner": "P6-01a20b61", "our_jobs_launched": 0}
record = {"status": "EXISTING_P7_OWNED_QUALIFICATION_RESULTS_READONLY_NOT_REPLAYED", "legs": rows, "same_failed_id_set": set(rows["A"]["failed"]) == set(rows["B"]["failed"]), "source_changes": False, "native_jobs": 0, "current_P6_native_target": "test", "old_publication_target_note": "test2 was a superseded planning instruction. Existing immutable publication/review/profile artifacts remain unchanged; no native dispatch occurred here."}
target.write_bytes((json.dumps(record, indent=2) + "\n").encode())
print(json.dumps({"path": str(target), "sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "same_failed_id_set": record["same_failed_id_set"]}))
for leg, row in rows.items():
    print(json.dumps({"leg": leg, "counts": row["counts"], "archive": row["archive_sha256"], "removed": row["worktree_removed"], "failed": [{"id": name, "fingerprint": failure["fingerprint"], "first": failure["lines"][:2]} for name, failure in row["failed"].items()]}))
