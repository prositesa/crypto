"""Build public source offers and check against isolated indexes of only the released paths."""

import hashlib
import json
import os
import subprocess
from pathlib import Path

root = Path("C:/Users/NSDAA/.codex/worktrees/phase19-power-binding/CRYPTO")
out = Path(__file__).parent
offers = out.parent.parent / "owner-offers"
offers.mkdir(exist_ok=True)
receipt_file = out / "static.json"
receipt = json.loads(receipt_file.read_text(encoding="utf-8"))
head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
base = receipt["base_head"]
owner_paths = ["src/trader_domain/clock.py", "src/trader/sys/service/app.py",
               "tests/unit/service/test_power_records_binding.py"]
root_paths = ["src/trader/sys/power/power_start.py", "src/trader/sys/power/runtime.py"]
packets = []
for label, before, paths in (
    ("power-records-binding", base, receipt["scope"]),
    ("power-records-binding-original", receipt["receiver"], owner_paths),
    ("power-records-binding-start-stamps", base, root_paths),
):
    data = subprocess.check_output(["git", "diff", "--binary", before, head, "--", *paths], cwd=root)
    patch = offers / (label + ".patch")
    patch.write_bytes(data)
    index = out / (label + "-" + head[:10] + ".index")
    env = dict(os.environ, GIT_INDEX_FILE=str(index))
    subprocess.run(["git", "read-tree", "--empty"], cwd=root, env=env, check=True)
    # Only public released source metadata enters this check index. No other
    # repository paths, bootstrap/blob contents or protected files are inspected.
    for path in paths:
        result = subprocess.run(["git", "rev-parse", "--verify", before + ":" + path],
                                cwd=root, capture_output=True, text=True)
        if result.returncode == 0:
            subprocess.run(["git", "update-index", "--add", "--cacheinfo",
                            "100644," + result.stdout.strip() + "," + path],
                           cwd=root, env=env, check=True)
    checked = subprocess.run(["git", "apply", "--check", "--cached", str(patch)],
                             cwd=root, env=env, capture_output=True, text=True)
    packets.append({"path": str(patch), "sha256": hashlib.sha256(data).hexdigest(),
                    "bytes": len(data), "base": before, "head": head, "scope": paths,
                    "apply_check": {"exit_code": checked.returncode,
                                    "stdout": checked.stdout, "stderr": checked.stderr,
                                    "note": "FORWARD CHECK ONLY against an isolated index containing only these released public paths"}})
    checked.check_returncode()
receipt["committed_head"] = head
receipt["worktree_status"] = subprocess.check_output(
    ["git", "status", "--porcelain"], cwd=root, text=True
)
receipt["offers"] = packets
receipt_file.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
metadata = {"status": "UNAPPLIED", "tests": "UNRUN", "head": head, "receiver": receipt["receiver"],
            "prerequisites": receipt["prerequisites"], "packets": packets,
            "receipt": str(receipt_file), "source_pins": receipt["pins"],
            "limitation": "Patch applicability and static checks do not prove native service/S11/PAPER or FULL acceptance"}
(offers / "power-records-binding.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"head": head, "worktree_status": receipt["worktree_status"], "packets": packets}))
