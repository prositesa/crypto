"""Archive the original static output and complete mypy report through q.archive_logs."""

import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).parent
R = C / ".claude/worktrees/p6-default-ca-device-setup-01a20b61"
P = A / "actual-bounded-pregate-6107"
process = json.loads((P / "process.json").read_bytes())
assert process["terminal"] and process["exit"] == 0 and process["source_and_tool_held"]
assert subprocess.check_output(["git", "-C", str(R), "rev-parse", "HEAD"]).decode().strip() == process["head"]
assert not subprocess.check_output(["git", "-C", str(R), "status", "--porcelain"])
raw = (P / "stdout.txt").read_text(encoding="utf-8")
match = re.search(r"^MYPY-COMPLETE-REPORT (.+)$", raw, re.MULTILINE)
assert match
origin = Path(match.group(1).strip())
assert origin.resolve().parent == (C / ".cache/integration/pregate-reports").resolve()
dest = P / "complete-mypy-report"
dest.mkdir(exist_ok=False)
for name in ("source.json", "stdout.txt", "stderr.txt"):
    value = (origin / name).read_bytes()
    (dest / name).write_bytes(value)
    assert (dest / name).read_bytes() == value
spec = importlib.util.spec_from_file_location("original_qualify_for_static", C / "_wf/claude-85437152/qualify.py")
assert spec and spec.loader
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
archive, digest = q.archive_logs(P, R, "PG-P6-DEFAULT-DEVICE-6107-20261125")
record = {"status": "ORIGINAL_FULL_BOUNDED_PREGATE_GREEN", "head": process["head"], "base": process["base"],
          "exit": 0, "tool_source_held": True, "strict_Mypy_paths": 5, "fence": 0, "selected_B": ["tests/architecture", "tests/unit/scaffold/test_linux_trade_portal_control.py", "tests/unit/service/test_default_ca_device_setup.py", "tests/unit/service/test_default_ca_native_controls.py", "tests/unit/service/test_trade_portal_native_controls.py"],
          "required_A": ["tests/unit/service/test_default_ca_device_setup.py"], "runtime": False,
          "archive": str(archive), "archive_sha256": digest, "full_mypy_report_bytecopied": str(origin), "no_unknown_HYG_architecture_replay": True}
(A / "ORIGINAL_PREGATE_ARCHIVE.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
print(json.dumps(record))
