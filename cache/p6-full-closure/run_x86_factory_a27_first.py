from pathlib import Path
import json
import subprocess
import sys

root = Path("C:/Users/NSDAA/CRYPTO")
base = root / ".cache/p6-full-closure"
target = base / "account-custody-v1/core-startup-recovery/native-fixture-repair-a27"
manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
assert manifest["head"] == "a27ba466df87857004180125a2b9dd595f58e83c"
assert manifest["archive_sha256"] == "dce05ecca68541efb484b50970b54a54df6c39dfa0b120c77c95ba382869794c"
packet = json.loads((base / "account-custody-v1/core-startup-recovery/source-repair/actual-fixture4-repair/first-selectors.json").read_text(encoding="utf-8"))["x86_affected_old25_first"]
assert packet["cases"] == 25 and len(packet["selectors"]) == 11
label = "P6-X86-FACTORY-A27-FIRST"
subprocess.run([sys.executable, "-I", str(base / "frozen_native.py"), "pytest", str(target),
                label, "B", *packet["selectors"]], cwd=root, check=True)
result = json.loads((target / (label + "-result.json")).read_text(encoding="utf-8"))
assert result["qualified"] and result["summary"]["steps"]["pytest-B"]["report"]["outcomes"] == {"passed": 25}
print("Exact x86 affected old25 qualified; no whole phase claim.")
