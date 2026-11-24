"""Read-only inventory of retained owned static work; never retries deletion."""

import hashlib
import json
import stat
from pathlib import Path

OUT = Path(__file__).parent
rows = []
for name in ("typing-projection", "mypy-cache", "private-objects"):
    path = OUT / name
    assert path.resolve().is_relative_to(OUT.resolve())
    files = []
    reparses = []
    nested = []
    for child in sorted(path.rglob("*")):
        info = child.lstat()
        if child.name == ".git":
            nested.append(child.relative_to(path).as_posix())
        if info.st_mode & stat.S_IFLNK == stat.S_IFLNK or getattr(info, "st_reparse_tag", 0):
            reparses.append(child.relative_to(path).as_posix())
        if stat.S_ISREG(info.st_mode):
            files.append({"path": child.relative_to(path).as_posix(), "bytes": info.st_size, "sha256": hashlib.sha256(child.read_bytes()).hexdigest()})
    raw = (json.dumps(files, sort_keys=True, separators=(",", ":")) + "\n").encode()
    rows.append({"absolute_path": str(path), "files": len(files), "bytes": sum(row["bytes"] for row in files), "inventory_sha256": hashlib.sha256(raw).hexdigest(), "reparse_paths": reparses, "nested_git_paths": nested})
record = {"status": "RETAINED_OWNED_STATIC_TEMPORARIES_NO_DELETE_ATTEMPT", "prior_automatic_cleanup_review": "BLOCKED_BY_POLICY_NO_BYPASS", "prior_refusal_path": str(OUT.parent / "activation-producer-source/cleanup-refusal.json"), "prior_refusal_sha256": "e7ec14b812f2c8efd137d2e842210b4744d065f6172782b6fb2402a9d1504dac", "paths": rows, "total_bytes": sum(row["bytes"] for row in rows)}
debt = OUT / "cleanup-debt.json"
debt.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
packet = OUT / "FINAL_PACKAGE.json"
value = json.loads(packet.read_bytes())
value["cleanup_debt_sha256"] = hashlib.sha256(debt.read_bytes()).hexdigest()
value["cleanup_debt_total_bytes"] = record["total_bytes"]
packet.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"final_package_sha256": hashlib.sha256(packet.read_bytes()).hexdigest(), "cleanup_debt_sha256": value["cleanup_debt_sha256"], "paths": rows}, indent=2))
