"""Syntax preparation only, with no import/execution of the result recorder."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
T = R / "_wf/codex-01a187fc/record_startup_final007_diagnostics_20261113.py"
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-final007-preservation-preflight-v1"
raw = T.read_bytes()
compile(ast.parse(raw.decode("utf-8")), str(T), "exec")
path = E / "RESULT_RECORDER_PREPARATION.json"
assert not path.exists()
value = {"script": str(T), "sha256": hashlib.sha256(raw).hexdigest(), "status": "AST_COMPILE_ONLY_NO_RECORDER_EXECUTION"}
path.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))
print(json.dumps(value))
