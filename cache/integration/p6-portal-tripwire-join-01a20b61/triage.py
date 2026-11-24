"""Read the first actual Linux failure from its immutable official archive."""

import hashlib
import json
from pathlib import Path
import zipfile

CANON = Path("C:/Users/NSDAA/CRYPTO")
ROOT = CANON / ".cache/integration/p6-portal-tripwire-join-01a20b61"
OUT = ROOT / "first-runtime-red"
OUT.mkdir(exist_ok=False)
result = json.loads((CANON / ".cache/integration/qualifications/PRE-P6PORTAL-0963-B/result.json").read_text(encoding="utf-8"))
archive = Path(result["archive"])
if hashlib.sha256(archive.read_bytes()).hexdigest() != result["archive_sha256"]:
    raise RuntimeError("Immutable qualification archive mismatch")
with zipfile.ZipFile(archive) as saved:
    if saved.testzip() is not None:
        raise RuntimeError("Archive CRC failed")
    names = saved.namelist()
    logs = [name for name in names if name.endswith("pytest-B.log")]
    if len(logs) != 1:
        raise RuntimeError("Expected exactly one actual pytest log")
    raw = saved.read(logs[0])
    (OUT / "pytest-B.log").write_bytes(raw)
    (OUT / "archive-members.json").write_text(json.dumps(names, indent=2) + "\n", encoding="utf-8")
text = raw.decode("utf-8", errors="replace")
lines = text.splitlines()
start = next(index for index, line in enumerate(lines) if "FAILURES" in line)
print("\n".join(lines[start:start + 230]))
print("\n".join(lines[-85:]))
proof = {"status": "TERMINAL_RED_PRESERVED_A_NOT_LAUNCHED", "head": result["head"], "identity": result["identity"], "archive_sha256": result["archive_sha256"], "worktree_removed": result["worktree_removed"], "log_sha256": hashlib.sha256(raw).hexdigest(), "archive_members": len(names)}
(OUT / "proof.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps(proof))
