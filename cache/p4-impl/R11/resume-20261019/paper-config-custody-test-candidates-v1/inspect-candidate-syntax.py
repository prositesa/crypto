"""Syntax inspection only; never import or execute either candidate or product module."""
import ast
import hashlib
import json
from pathlib import Path
root = Path(__file__).resolve().parent
rows = []
for name in ("test_paper_config_source.py", "test_paper_config_wiring.py", "test_virtual_account_wiring.py"):
    data = (root / name).read_bytes()
    parsed = ast.parse(data.decode("utf-8"), filename=name)
    rows.append({"name": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "syntaxParsedOnly": True, "testFunctionNames": [node.name for node in parsed.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")]})
report={"schema":"r11-paper-config-cache-test-candidates-v1","status":"CACHE_ONLY_NOT_ADOPTED_NOT_IMPORTED_NOT_RUN","files":rows,"testCaseCounts":"Unknown until actual adopted collection; no count or pass claim.","remainingBeforeActualTests":["Maintenance gate GREEN is recorded by root. Expanded SAME claim f080700c is committed; root must finish normal SYNC and explicit candidate adoption before actual tests.","Actual implementation and typed imports must match pinned consolidated API; mypy not run while modules are unadopted.","All three candidates Ruff target-context checks and formatting have passed; actual mypy/functional collection are unrun and wait for adopted modules.","Finalize exact legitimate-positive ABA coverage separately; no fabricated Root/sample counts as proof.","Independent POST-GENESIS owner signing-negative integration is INCOMPLETE: no supported same-loop reprobe boundary in this finite synchronous activation. Rejected cross-loop recipe retained; no production no-op seam added.","Actual initial high-uncertainty clock measurement plus matching compiler math is a weaker GENESIS-failure/no-config-authority control only, not proof of that independent guard."],"authority":"Positive owner activation only through real native factory/build_settings/genesis/exactSystemClock. Neutral DTO construction in common module is inspection only. Actors remain supplied metadata, not human/store authentication."}
(root/"candidate-manifest.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"syntaxParsedOnly":True,"files":len(rows),"sourceEdits":False,"functionalTestsRun":False}))
