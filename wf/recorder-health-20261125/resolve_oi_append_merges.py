"""Archive and retain both independently appended lessons/ledger sections."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/.codex/worktrees/binance-oi-recovery-20261125/CRYPTO")
OUT = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/oi-recovery-20261125/merge-main-before-release")
OUT.mkdir()


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


paths = git("diff", "--name-only", "--diff-filter=U").decode().splitlines()
assert set(paths) == {"docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"}
records = []
for relative in paths:
    path = ROOT / relative
    raw = path.read_bytes()
    name = path.stem
    files = {name + "-conflicted.md": raw}
    stages = []
    for number in (1, 2, 3):
        body = git("show", f":{number}:{relative}")
        files[f"{name}-stage{number}.md"] = body
        stages.append({"stage": number, "git_oid": git("rev-parse", f":{number}:{relative}").decode().strip(),
                       "sha256": hashlib.sha256(body).hexdigest()})
    for filename, body in files.items():
        with (OUT / filename).open("xb") as stream:
            stream.write(body)
        assert (OUT / filename).read_bytes() == body
    assert raw.count(b"<<<<<<< HEAD\n") == raw.count(b"=======\n") == raw.count(b">>>>>>> origin/main\n") == 1
    prefix, conflict = raw.split(b"<<<<<<< HEAD\n", 1)
    ours, conflict = conflict.split(b"=======\n", 1)
    theirs, suffix = conflict.split(b">>>>>>> origin/main\n", 1)
    assert not suffix.strip() and b"Binance" in ours or not suffix.strip() and b"Retention" in ours
    assert b"P6-PRECHECK-NUMERIC-EVIDENCE" in theirs
    resolved = prefix + ours + theirs + suffix
    path.write_bytes(resolved)
    records.append({"path": relative, "stages": stages,
                    "conflicted_sha256": hashlib.sha256(raw).hexdigest(),
                    "resolved_sha256": hashlib.sha256(resolved).hexdigest(), "both_appendices_held": True})
with (OUT / "resolution.json").open("xb") as stream:
    stream.write((json.dumps({"files": records, "discarded_owner_text": False}, indent=2) + "\n").encode())
print(json.dumps(records))
