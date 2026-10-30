from pathlib import Path
import subprocess
import sys
root=Path("C:/Users/NSDAA/CRYPTO")
repo=root/".claude/worktrees/wf_9d669769-6a3-9"
runner=root/".cache/p6-full-closure/frozen_native.py"
target=root/".cache/p6-full-closure/account-custody-v1/core-context-crash/native-atomic-e282"
subprocess.run([sys.executable,"-I",str(runner),"freeze",str(repo),str(target)],cwd=root,check=True)
selected=["tests/unit/service/test_brain_context_crash.py"]
selected+=["tests/unit/service/test_brain_account_context.py::"+name for name in (
    "test_call_publishes_closed_metadata_and_replay_preserves_original",
    "test_real_unsafe_existing_target_is_preserved_and_refused",
    "test_real_directory_replacement_between_write_and_publish_refuses",
    "test_login_real_journal_prefix_and_staging_permit_then_exact_retirement",
    "test_actual_context_fsync_failure_latches_without_replacing_durable_identity",
    "test_identity_change_during_actual_write_is_not_published",
)]
subprocess.run([sys.executable,"-I",str(runner),"pytest",str(target),"P6-IR14-ATOMIC-NEW-AFFECTED-e282","B",*selected],cwd=root,check=True)
