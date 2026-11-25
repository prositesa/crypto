"""One original nonqualifying receipted x86 component run on an owned freeze."""

import importlib.util
import json
from pathlib import Path
import sys
import traceback

C = Path("C:/Users/NSDAA/CRYPTO")
A = Path(__file__).resolve().parent
O = A / "x86"
facts = json.loads((O / "FROZEN-INPUT.json").read_bytes())
spec = importlib.util.spec_from_file_location("p6_component_original_qualify", C / "_wf/claude-85437152/qualify.py")
assert spec and spec.loader
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
frozen = Path(facts["frozen"])
args = ["pytest", "--leg", "B", "--label", facts["label"], "--", *facts["selectors"]]
q.receipt.write_json(O / "COMMAND.json", {"argv": [str(sys.executable), "-I", "scripts/linux_gate.py", *args], "source_head": facts["head"], "original_receipt": str(C / "_wf/claude-85437152/run_with_receipt.py"), "diagnostic": True, "qualifying_scope": False})
try:
    code, receipt = q.receipt.run_receipted(frozen, facts["label"], args, diagnostic=True, expected=facts["frozen_before"])
except BaseException as error:
    (O / "ORIGINAL-REFUSAL.txt").write_text(traceback.format_exc(), encoding="utf-8")
    q.receipt.write_json(O / "RESULT.json", {"status": "ORIGINAL_DIAG_REFUSED_OR_INTERRUPTED_PRESERVE_FREEZE", "error_type": type(error).__name__, "error": str(error), "head": facts["head"], "native_may_start": False})
    raise
q.receipt.write_json(O / "RESULT.json", {"status": "ORIGINAL_COMPONENT_DIAGNOSTIC_TERMINAL", "head": facts["head"], "label": facts["label"], "exit": code, "receipt": receipt, "whole_phase_or_qualifying_acceptance": False})
print(json.dumps({"status": "ORIGINAL_COMPONENT_DIAGNOSTIC_TERMINAL", "head": facts["head"], "exit": code, "receipt_identity": receipt["identity"]}))
raise SystemExit(code)
