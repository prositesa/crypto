"""Use the original shared freeze/receipt interfaces for one component DIAG."""

import importlib.util
import json
from pathlib import Path
import sys

C = Path("C:/Users/NSDAA/CRYPTO")
SOURCE = C / ".claude/worktrees/p6-core-portal-host-import-01a20b61"
A = Path(__file__).resolve().parent
HEAD = "66488808ed24257d6cdec9c03cad1c82d576f023"
LABEL = "DIAG-P6-CORE-PORTAL-HOSTFIX-6648-X86-B-20261125"
spec = importlib.util.spec_from_file_location("p6_component_original_qualify", C / "_wf/claude-85437152/qualify.py")
assert spec and spec.loader
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
before = q.receipt.ident(SOURCE)
assert before["head"] == HEAD and not before["status_porcelain"]
inputs = json.loads((A / "X86-INPUT-PREFLIGHT.json").read_bytes())
assert inputs["head"] == HEAD and len(inputs["selectors"]) == 6
output = A / "x86"
output.mkdir(exist_ok=False)
parent = C / ".cache/integration/frozen"
parent.mkdir(exist_ok=True)
frozen = parent / LABEL
assert not q.receipt.present(frozen)
q.receipt.git(C, "worktree", "add", "--detach", str(frozen), HEAD)
actual = q.receipt.ident(frozen)
assert actual["head"] == HEAD and actual["detached"] and not actual["status_porcelain"]
q.receipt.write_json(output / "FROZEN-INPUT.json", {"source": str(SOURCE), "source_before": before, "frozen": str(frozen), "frozen_before": actual, "label": LABEL, "head": HEAD, "scope": "DIAGNOSTIC_NOT_QUALIFYING", "target": "x86", "selectors": inputs["selectors"], "decision": "P6-INDEPENDENT-CORE-PORTAL-DIAG-20261125"})
print(json.dumps({"status": "OWN_EXACT_CLEAN_DETACHED_COMPONENT_INPUT_FROZEN", "head": HEAD, "frozen": str(frozen), "source_Root_may_move_after_this_boundary": True}))
