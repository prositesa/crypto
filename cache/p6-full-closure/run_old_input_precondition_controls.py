from pathlib import Path
import subprocess
import sys
root=Path("C:/Users/NSDAA/CRYPTO")
target=root/".cache/p6-full-closure/account-custody-v1/core-context-crash/native-baseline-83f"
subprocess.run([sys.executable,"-I",str(root/".cache/p6-full-closure/frozen_native.py"),"pytest",str(target),"P6-OLD-INPUT-PRECONDITIONS-83f","B",
"tests/safebox/attestd/test_execution.py::test_missing_charter_producer_holds_before_any_helper_request",
"tests/safebox/attestd/test_runtime.py::test_actual_composition_uses_one_shared_slot_pool_and_existing_ports"],cwd=root,check=True)
