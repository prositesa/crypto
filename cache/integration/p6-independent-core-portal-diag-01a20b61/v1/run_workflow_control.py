"""One original Linux Gate run DIAG of workflow-only owned-thread controls."""

import hashlib
import importlib.util
import json
from pathlib import Path
import sys

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
SOURCE = C / ".claude/worktrees/p6-public-okx-main-01a20b61"
CURRENT = C / ".cache/integration/p6-default-native-control-01a20b61/v5-independent-e6da-diag-r2-observer"
OLD = CURRENT.parent / "v5-independent-e6da-diag"
HEAD = "e6da23e7697c4a26d212c474536696e50880c976"
LABEL = "DIAG-P6-V5-THREAD-LIFETIME-E6DA-X86-20261125"
spec = importlib.util.spec_from_file_location("p6_workflow_control_original_qualify", C / "_wf/claude-85437152/qualify.py")
assert spec and spec.loader
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
before = q.receipt.ident(SOURCE)
assert before["head"] == HEAD and not before["status_porcelain"]
output = A / "workflow-control"
output.mkdir(exist_ok=False)
parent = C / ".cache/integration/frozen"
frozen = parent / LABEL
assert not q.receipt.present(frozen)
q.receipt.git(C, "worktree", "add", "--detach", str(frozen), HEAD)
fixture = frozen / ".cache/workflow-v5-control"
fixture.mkdir(parents=True, exist_ok=False)
files = {"selfcheck.py": CURRENT / "selfcheck.py", "run_current_diagnostic.py": CURRENT / "run_current_diagnostic.py", "run_current_diagnostic_r1.py": OLD / "run_current_diagnostic.py"}
pins = {}
for name, path in files.items():
    raw = path.read_bytes()
    (fixture / name).write_bytes(raw)
    pins[name] = hashlib.sha256(raw).hexdigest()
assert pins["run_current_diagnostic.py"] == "298115c3a3fee368159614fbde093a939f4db7aa61e95ba9f193b7891f28f355"
actual = q.receipt.ident(frozen)
assert actual["head"] == HEAD and actual["detached"] and not actual["status_porcelain"]
script = "/src/.cache/workflow-v5-control/"
args = ["run", "--label", LABEL, "--", "/opt/venv/bin/python", "-I", "-B", script + "selfcheck.py", script + "run_current_diagnostic.py", script + "run_current_diagnostic_r1.py"]
q.receipt.write_json(output / "COMMAND.json", {"label": LABEL, "head": HEAD, "source": str(SOURCE), "frozen": str(frozen), "before": actual, "argv": [str(sys.executable), "-I", "scripts/linux_gate.py", *args], "original_readonly_source_mount": "/src", "explicit_workflow_CACHE_files": pins, "subject": "real owned thread interruption/secondary output failure only; no product imports/UID fake/SSH/native", "source_and_tests_tracked_delta": []})
code, receipt = q.receipt.run_receipted(frozen, LABEL, args, diagnostic=True, expected=actual)
q.receipt.write_json(output / "RESULT.json", {"head": HEAD, "label": LABEL, "exit": code, "receipt": receipt, "workflow_only": True, "product_or_native_or_phase_accepted": False})
print(json.dumps({"label": LABEL, "exit": code, "identity": receipt["identity"], "workflow_only": True}))
raise SystemExit(code)
