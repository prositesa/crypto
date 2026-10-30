from pathlib import Path
import subprocess
import sys

root = Path("C:/Users/NSDAA/CRYPTO")
repo = root / ".claude/worktrees/wf_9d669769-6a3-9"
runner = root / ".cache/p6-full-closure/frozen_native.py"
target = root / ".cache/p6-full-closure/account-custody-v1/cleanup-test-first/native-valid-fixture"
subprocess.run([sys.executable, "-I", str(runner), "freeze", str(repo), str(target)], cwd=root, check=True)
subprocess.run([
    sys.executable, "-I", str(runner), "pytest", str(target),
    "P6-CLEANUP-VALID-BASELINE-84d", "B",
    "tests/unit/brain/test_account_context_cleanup.py::test_existing_provider_cleanup_survives_another_provider_retirement_debt",
], cwd=root, check=True)
