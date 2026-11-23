import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / ".cache/static-closure-store"
CANONICAL = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p5-closure-20261123/static-store-20261124")
def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout.strip()
head = git("rev-parse", "HEAD")
assert head == "b86d1cd2989fd1ad0da746456a2640144f042faa"
assert not git("status", "--porcelain=v1")
summary = json.loads((LOCAL / "source-preparation.json").read_text(encoding="utf-8"))
summary["head"] = head
summary["pushed_branch"] = git("branch", "--show-current")
raw_fence = (LOCAL / "fence.stdout.txt").read_text(encoding="utf-8-sig")
fence_rows = [line for line in raw_fence.splitlines() if "NET-NEW " in line]
owned = {row["path"] for row in summary["source_files"]}
assert all(not any("NET-NEW " + path + ":" in line for path in owned) for line in fence_rows)
summary["fence"] = {"full_verdict": raw_fence.splitlines()[-1], "full_returncode": 1, "owned_source_test_red_rows": 0, "remaining": "unmerged other-lane source", "raw_stdout": "fence.stdout.txt"}
(LOCAL / "source-preparation.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
CANONICAL.mkdir(parents=True, exist_ok=True)
manifest = []
for source in sorted(LOCAL.iterdir()):
    if source.suffix not in {".json", ".txt", ".py"}:
        continue
    destination = CANONICAL / ("tools" if source.suffix == ".py" else "") / source.name
    destination.parent.mkdir(parents=True, exist_ok=True)
    data = source.read_bytes()
    assert not destination.exists() or destination.read_bytes() == data, str(destination)
    destination.write_bytes(data)
    manifest.append({"path": str(destination.relative_to(CANONICAL)).replace("\\", "/"), "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
(CANONICAL / "evidence-manifest.json").write_text(json.dumps({"head": head, "runtime": "UNRUN", "files": manifest}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"head": head, "canonical_evidence": str(CANONICAL), "files": len(manifest), "tracked_clean": True, "lease": "RELEASED", "runtime": "UNRUN"}))
