from pathlib import Path
import json
import subprocess
import sys

root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
base=root/".cache/p6-full-closure/account-custody-v1"
target=base/"old-input-fixture-repair/native-first-56e"
runner=root/".cache/p6-full-closure/frozen_native.py"
subprocess.run([sys.executable,"-I",str(runner),"freeze",str(repo),str(target)],cwd=root,check=True)
packet=json.loads((base/"old-input-preflight/selectors.json").read_text(encoding="utf-8"))
selectors=[v["selector"] for v in packet["changed_input"]+packet["narrow_changed_helper_lifecycle_regression"]]
assert len(selectors)==14
# All actual failed/previously uncollected scopes; no already-passing cohort is replayed.
subprocess.run([sys.executable,"-I",str(runner),"pytest",str(target),"P6-OLD-ACCOUNT-FIXTURE-REPAIR-56e","B",*selectors],cwd=root,check=True)
