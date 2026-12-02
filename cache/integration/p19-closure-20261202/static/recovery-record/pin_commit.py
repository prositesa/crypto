import json
import subprocess
from pathlib import Path

root = Path("C:/Users/NSDAA/.codex/worktrees/phase19-recovery-record/CRYPTO")
receipt = Path(__file__).with_name("static.json")
data = json.loads(receipt.read_text(encoding="utf-8"))
data["committed_head"] = subprocess.check_output(
    ["git", "rev-parse", "HEAD"], cwd=root, text=True
).strip()
data["worktree_status"] = subprocess.check_output(
    ["git", "status", "--porcelain"], cwd=root, text=True
)
data["cached_diff_check"] = subprocess.run(
    ["git", "diff", "--cached", "--check"], cwd=root, capture_output=True, text=True
).returncode
receipt.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
print(json.dumps({key: data[key] for key in ("committed_head", "worktree_status", "cached_diff_check")}))
