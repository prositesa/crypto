from pathlib import Path
import subprocess
import sys
root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
runner=root/".cache/p6-full-closure/frozen_native.py"
target=root/".cache/p6-full-closure/account-custody-v1/core-context-crash/native-baseline-83f"
subprocess.run([sys.executable,"-I",str(runner),"freeze",str(repo),str(target)],cwd=root,check=True)
subprocess.run([sys.executable,"-I",str(runner),"pytest",str(target),"P6-IR14-BASELINE-83f","B","tests/unit/service/test_brain_context_crash.py"],cwd=root,check=True)
