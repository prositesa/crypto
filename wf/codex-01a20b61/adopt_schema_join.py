"""Apply the released r3 schema hunks, keeping the active P5 registry untouched."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys


CANON = Path("C:/Users/NSDAA/CRYPTO")
TARGET = CANON / ".claude/worktrees/p6-core-schema-01a20b61"
PACKET = CANON / ".cache/integration/p6-schema-export-01a20b61/r3"
SOURCE = "98632d9da499b2ce39e69dac3a424396fcd31a38"
OUT = CANON / ".cache/integration/p6-schema-export-01a20b61/adoption"
SELECTED = (
    "src/trader/sys/service/admin_reads.py",
    "src/trader_domain/admin_wire.py",
    "tests/unit/service/test_admin_reads.py",
    "tests/unit/service/test_admin_wire.py",
    "tests/unit/service/test_server_admin.py",
)
NEW = (
    "src/trader/store/market_schema.py",
    "src/trader/store/migrations/0005_market.sql",
    "tests/unit/store/test_market_schema.py",
)


def git(*args: str, cwd: Path = TARGET) -> bytes:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, check=True).stdout


if git("rev-parse", "--abbrev-ref", "HEAD").decode().strip() != "codex/p6-core-schema-join-01a20b61":
    raise RuntimeError("Wrong explicit source branch")
if git("status", "--porcelain"):
    raise RuntimeError("Source is dirty; preserve it")
before = git("rev-parse", "HEAD").decode().strip()
if not git("merge-base", "--is-ancestor", "c8d1b8dcd", "HEAD") == b"":
    raise RuntimeError("Committed source claim required")
ready = json.loads((PACKET / "READY.json").read_text(encoding="utf-8"))
patches = (PACKET / "p5-target.patch", PACKET / "canary-target.patch")
for patch in patches:
    if hashlib.sha256(patch.read_bytes()).hexdigest() != ready["patches"][patch.name]:
        raise RuntimeError("Immutable reviewed patch changed")
calls = [
    (str(patches[0]),),
    (*[f"--include={name}" for name in SELECTED], str(patches[1])),
]
for call in calls:
    git("apply", "--check", *call)
new_bytes = {name: git("show", f"{SOURCE}:{name}", cwd=CANON) for name in NEW}
for name in NEW:
    if (TARGET / name).exists():
        raise RuntimeError(f"Refuse existing new-module target: {name}")
if "--apply" not in sys.argv[1:]:
    print(json.dumps({"status": "PREPARATION_CHECK_GREEN_NO_SOURCE_WRITE", "head": before, "patches": len(calls), "new": list(NEW)}))
    raise SystemExit(0)
OUT.mkdir(exist_ok=False)
for call in calls:
    git("apply", *call)
for name, blob in new_bytes.items():
    path = TARGET / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(blob)
proof = {
    "status": "RELEASED_SOURCE_ADOPTED_RUNTIME_UNRUN",
    "base_claim": before,
    "patches": ready["patches"],
    "qualified_new_file_source": SOURCE,
    "new_files": {name: hashlib.sha256(blob).hexdigest() for name, blob in new_bytes.items()},
    "registry": "UNTOUCHED_PENDING_TWO_ADDITIVE_REGISTRATIONS_OWNER_ACK",
    "diff_stat": git("diff", "--stat").decode(),
    "source_status": git("status", "--porcelain").decode().splitlines(),
}
(OUT / "result.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
print(json.dumps({key: proof[key] for key in ("status", "base_claim", "registry")}))
