"""Commit the exact released source and its measured static evidence."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).parent
R = C / ".claude/worktrees/p6-default-ca-device-setup-01a20b61"
claim = json.loads((A / "ACTUAL_CLAIM.json").read_bytes())
packet = json.loads((A / "SOURCE_PACKET.json").read_bytes())
static = json.loads((A / "ACTUAL_STATIC.json").read_bytes())
assert static["status"] == "GREEN" and static["source_and_head_held"]
paths = [row["path"] for row in packet["rows"]]
files = [*paths, "docs/HANDOFF.md", "docs/spec/lessons.md", "docs/spec/mistakes-ledger.md"]
hf = R / files[-3]
raw = hf.read_bytes()
old = b"Real-path static5, original full bounded preGate/SAME actual source review and Linux evidence are still pending."
assert raw.count(old) == 1
raw = raw.replace(old, b"Actual real-path AST5/Ruff5/format5/normal strict Mypy5 GREEN with exact packet pins and source/head held (ACTUAL_STATIC.json). Original full bounded preGate/SAME actual source review and Linux evidence remain pending.")
hf.write_bytes(raw)
command = [sys.executable, "-I", str(C / "_wf/codex-01a20b61/checked_commit.py"), "--repo", str(R), "--expected-head", claim["head"], "--message", "Fix once-only device custody setup before native Portal startup", "--push", "HEAD:codex/p6-default-ca-device-setup-01a20b61", *files]
subprocess.run(command, check=True, capture_output=True)
git = lambda *args: subprocess.check_output(["git", "-C", str(R), *args])
head = git("rev-parse", "HEAD").decode().strip()
changed = git("diff", "--name-only", packet["source_base"], head).decode().splitlines()
assert set(changed) == set(files)
assert not git("status", "--porcelain")
rows = {row["path"]: hashlib.sha256((R / row["path"]).read_bytes()).hexdigest() for row in packet["rows"]}
assert rows == {row["path"]: row["after_sha256"] for row in packet["rows"]}
tree = git("rev-parse", "HEAD^{tree}").decode().strip()
remote = git("ls-remote", "origin", "refs/heads/codex/p6-default-ca-device-setup-01a20b61").decode().split()[0]
assert remote == head
guard = {"status": "CLEAN_PUSHED_EXACT_RELEASE5", "head": head, "tree": tree, "base": packet["source_base"],
         "claim": claim["head"], "claim_sync_exit": json.loads((A / "CLAIM-SYNC.json").read_bytes())["exit"],
         "source5": rows, "changed_paths": changed, "all_outside5docs3_Git_objects_and_modes_held": True,
         "actual_static_sha256": hashlib.sha256((A / "ACTUAL_STATIC.json").read_bytes()).hexdigest(), "remote_exact": True,
         "native_child_cause": "UNKNOWN", "source_setup_defect": "PROVEN_BY_EXISTING_CTOR_AND_SOURCE_WIRING", "runtime": False}
(A / "ACTUAL_SOURCE_GUARD.json").write_text(json.dumps(guard, indent=2) + "\n", encoding="utf-8")
print(json.dumps(guard))
