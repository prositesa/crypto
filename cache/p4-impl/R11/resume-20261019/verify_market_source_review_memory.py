"""Hash-only read of the same existing shared memory after the review sync."""
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
MEMORY = Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory")
rows = []
for name in ("MEMORY.md", "project_ai-trader-desktop.md"):
    local = (MEMORY / name).read_bytes()
    remote = subprocess.check_output(
        ["git", "show", "refs/remotes/origin/sync-state:claude-memory/" + name], cwd=ROOT
    )
    rows.append({"name": name, "exact": local == remote,
                 "local": hashlib.sha256(local).hexdigest(),
                 "remote": hashlib.sha256(remote).hexdigest()})
result = {"same_existing_two_files": True, "memory": rows,
          "no_content_printed": True, "all_exact": all(row["exact"] for row in rows)}
with (HERE / "market-source-review-memory-publication.json").open("x", encoding="utf-8") as stream:
    json.dump(result, stream, indent=2)
assert result["all_exact"]
print(json.dumps(result))
