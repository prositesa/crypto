from pathlib import Path
import subprocess
import sys

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
target = root / ".cache/p6-full-closure/account-custody-v1/cleanup-test-first/native-repair-b9c"
runner = root / ".cache/p6-full-closure/frozen_native.py"
subprocess.run([sys.executable, "-I", str(runner), "freeze", str(repo), str(target)], cwd=root, check=True)
subprocess.run([
    sys.executable, "-I", str(runner), "pytest", str(target), "P6-CLEANUP-REPAIR-b9c", "B",
    "tests/unit/brain/test_account_context_cleanup.py::test_existing_provider_cleanup_survives_another_provider_retirement_debt",
    "tests/unit/brain/test_admin_accounts.py::test_signin_code_reaches_the_runner_from_memory_and_the_journal_keeps_its_length",
    "tests/unit/brain/test_admin_accounts.py::test_cancel_and_signout_journal_first_then_relay_and_need_sign_in",
    "tests/unit/brain/test_admin_accounts.py::test_failed_durable_code_or_cancel_record_relays_nothing_and_keeps_the_sign_in",
    "tests/unit/brain/test_admin_accounts.py::test_a_code_for_a_removed_account_is_refused_before_the_journal",
], cwd=root, check=True)
