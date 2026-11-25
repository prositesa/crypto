"""Attach real static evidence and return before committing the bounded source."""

import hashlib
import json
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-bootstrap-pins-01a20b61"
A = Path(__file__).resolve().parent
static = A / "ACTUAL-STATIC.json"
assert json.loads(static.read_bytes())["status"] == "ACTUAL_REAL_PATH_NORMAL_STRICT_STATIC_GREEN"
guard_path = A / "SOURCE-GUARD.json"
guard = json.loads(guard_path.read_bytes())
guard["normal_strict_static"] = "AST/Ruff/format/normal strict Mypy1 GREEN on real owned source path"
guard["actual_static_sha256"] = hashlib.sha256(static.read_bytes()).hexdigest()
guard["explicit_helper_custody"] = "RETURN exclusively Root P6 in this source commit; no child writer after commit"
guard_path.write_text(json.dumps(guard, indent=2) + "\n", encoding="utf-8")
hf = W / "docs/HANDOFF.md"
row = ("- **P6 DEFAULT BOOTSTRAP HELPER RETURN, 2026-11-25 / p6_native_courier:** RETURN EXCLUSIVELY to RootP6 scripts/linux_default_ca_control.py in THIS source commit; no child writer remains. Exact three-literal patch47b4915a changes before059fd5b1 to afterff1ad9d3: existing build5f05 wheel67f54/source04581/fixed path, lock3543 unchanged. Actual real-path AST/Ruff/format/normal strict Mypy1 GREEN; six other function/class ASTs exact and fresh_artifacts full inverse exact. SOURCE-GUARD/ACTUAL-STATIC at p6-default-bootstrap-pins-01a20b61/v1 bind claim668524 and terminal normal sync22251 LOCK_HELD. No Gate/source174/MF343/package/controller/budget change, no rebuild or wheel read; source1+HF/lesson/ledger only. SAME integrated reviewer can extend actual40 context by these three literals. Current f810 full normal static GREEN remains its real source receipt; affected runtime/whole B/A/native/default/phase remain OPEN.\n\n").encode()
hf.write_bytes(row + hf.read_bytes())
print(json.dumps({"source_guard_sha256": hashlib.sha256(guard_path.read_bytes()).hexdigest(), "actual_static_sha256": hashlib.sha256(static.read_bytes()).hexdigest()}))
