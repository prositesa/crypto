"""Preserve all three ledger stages, then retain both independent appended entries."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/.codex/worktrees/binance-oi-recovery-20261125/CRYPTO")
OUT = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/oi-recovery-20261125/merge-main-e783f6647c")
OUT.mkdir()
relative = "docs/spec/mistakes-ledger.md"
path = ROOT / relative
raw = path.read_bytes()
files = {"conflicted-ledger.md": raw}
stages = []
for stage in (1, 2, 3):
    value = subprocess.check_output(["git", "-C", str(ROOT), "show", f":{stage}:{relative}"])
    oid = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", f":{stage}:{relative}"]).decode().strip()
    name = f"stage-{stage}.md"
    files[name] = value
    stages.append({"stage": stage, "git_oid": oid, "sha256": hashlib.sha256(value).hexdigest()})
for name, body in files.items():
    with (OUT / name).open("xb") as stream:
        stream.write(body)
    assert (OUT / name).read_bytes() == body
assert raw.count(b"<<<<<<< HEAD\n") == raw.count(b"=======\n") == raw.count(b">>>>>>> origin/main\n") == 1
prefix, conflict = raw.split(b"<<<<<<< HEAD\n", 1)
ours, conflict = conflict.split(b"=======\n", 1)
theirs, suffix = conflict.split(b">>>>>>> origin/main\n", 1)
assert b"Binance OI/taker repeated" in ours and b"P7 real-TTL native737" in theirs
resolved = prefix + ours + theirs + suffix
path.write_bytes(resolved)
report = {"kind": "PRESERVED_THREE_STAGES_AND_BOTH_INDEPENDENT_APPENDICES",
          "stages": stages, "conflicted_sha256": hashlib.sha256(raw).hexdigest(),
          "resolved_sha256": hashlib.sha256(resolved).hexdigest(),
          "outside_conflict_bytes_held": True, "discarded_either_owner_entry": False}
with (OUT / "resolution.json").open("xb") as stream:
    stream.write((json.dumps(report, indent=2) + "\n").encode())
print(json.dumps(report))
