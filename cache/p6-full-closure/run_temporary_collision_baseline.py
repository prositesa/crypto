from pathlib import Path
import subprocess
import sys
root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
runner=root/".cache/p6-full-closure/frozen_native.py"
target=root/".cache/p6-full-closure/account-custody-v1/core-startup-recovery/temporary-collision/native-baseline-dd7"
subprocess.run([sys.executable,"-I",str(runner),"freeze",str(repo),str(target)],cwd=root,check=True)
subprocess.run([sys.executable,"-I",str(runner),"pytest",str(target),"P6-TEMP-COLLISION-BASELINE-dd7","B","tests/unit/service/test_brain_context_temporary.py"],cwd=root,check=True)
