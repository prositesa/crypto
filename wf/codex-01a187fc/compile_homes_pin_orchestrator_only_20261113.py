"""AST compile only; no orchestrator import or execution."""
from pathlib import Path
import ast
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
T = R / "_wf/codex-01a187fc/run_startup_vertical_healthy6_checked_20261113.py"
E = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-homes-pin-repair-v1"
raw = T.read_bytes()
compile(ast.parse(raw.decode("utf-8")), str(T), "exec")
path = E / "ORCHESTRATION_PREPARATION.json"
assert not path.exists()
value = {"script_sha256": hashlib.sha256(raw).hexdigest(), "status": "AST_COMPILE_ONLY_NO_EXECUTION",
         "original_named_scope": 29, "separate_dependency_scope": 4, "composed_named_scope": 33,
         "dependency_proof_sha256": "540f78beae6960545aa67c48de66781e1db0266f14941a57ed729c42707695da",
         "canonical_tools": "Unchanged 3da/845/04a8/4ce1/da27; no flags or scope override"}
path.write_bytes((json.dumps(value, indent=2) + "\n").encode("utf-8"))
print(json.dumps(value))
