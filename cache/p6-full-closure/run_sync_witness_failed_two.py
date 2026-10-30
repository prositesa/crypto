from pathlib import Path
import subprocess
import sys
root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
runner=root/".cache/p6-full-closure/frozen_native.py"
target=root/".cache/p6-full-closure/account-custody-v1/production-core-tests/fixture-sync-repair/native-976"
subprocess.run([sys.executable,"-I",str(runner),"freeze",str(repo),str(target)],cwd=root,check=True)
subprocess.run([sys.executable,"-I",str(runner),"pytest",str(target),"P6-CORE-FSYNC-FAILED2-976","B","tests/unit/service/test_brain_account_production.py::test_actual_admin_fsync_context_then_relay_and_durable_reopen"],cwd=root,check=True)
