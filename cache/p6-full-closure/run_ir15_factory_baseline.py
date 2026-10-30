from pathlib import Path
import subprocess
import sys
root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
target=root/".cache/p6-full-closure/account-custody-v1/core-startup-recovery/native-baseline-4e0"
runner=root/".cache/p6-full-closure/frozen_native.py"
subprocess.run([sys.executable,"-I",str(runner),"freeze",str(repo),str(target)],cwd=root,check=True)
subprocess.run([sys.executable,"-I",str(runner),"pytest",str(target),"P6-IR15-FACTORY-BASELINE-4e0","B","tests/unit/service/test_brain_context_startup_recovery.py"],cwd=root,check=True)
