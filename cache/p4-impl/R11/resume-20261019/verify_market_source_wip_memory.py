"""Read-only comparison of the same two project memory files and mirrored objects."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
memory = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")
rows = []
for name in ("MEMORY.md", "project_ai-trader-desktop.md"):
    local = (memory / name).read_bytes()
    remote = subprocess.check_output(["git", "show", "refs/remotes/origin/sync-state:claude-memory/" + name], cwd=ROOT)
    rows.append({"name": name, "exact": local == remote,
                 "local": hashlib.sha256(local).hexdigest(), "remote": hashlib.sha256(remote).hexdigest()})
refs = subprocess.check_output(["git", "for-each-ref", "--format=%(refname) %(objectname)", "refs/remotes/origin/sync-wip/win-naji"], cwd=ROOT).decode()
result = {"memory": rows, "snapshot_refs": refs.splitlines(), "no_content_printed": True}
with (HERE / "market-source-wip-memory-publication.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(result, stream, indent=2)
    stream.write("\n")
print(json.dumps(result))
