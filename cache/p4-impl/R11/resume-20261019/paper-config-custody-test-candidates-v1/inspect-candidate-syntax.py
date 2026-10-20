"""Syntax inspection only; never import or execute either candidate or product module."""
import ast
import hashlib
import json
from pathlib import Path
root = Path(__file__).resolve().parent
rows = []
for name in ("test_paper_config_source.py", "test_paper_config_wiring.py"):
    data = (root / name).read_bytes()
    parsed = ast.parse(data.decode("utf-8"), filename=name)
    rows.append({"name": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "syntaxParsedOnly": True, "testFunctionNames": [node.name for node in parsed.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")]})
report={"schema":"r11-paper-config-cache-test-candidates-v1","status":"CACHE_ONLY_NOT_ADOPTED_NOT_IMPORTED_NOT_RUN","files":rows,"testCaseCounts":"Unknown until actual adopted collection; no count or pass claim.","remainingBeforeActualTests":["Root maintenance GREEN, SAME expanded claim/commit/SYNC/adoption.","Consolidated exact API/payload names and source identity/attempt lifecycle table.","Repair real statics against implemented API before freeze; candidates have not run ruff/mypy or any functional tests.","Finalize exact legitimate-positive ABA coverage separately; no fabricated Root/sample counts as proof.","Add pre-swap and post-swap copy/lost-response controls against final exact helper boundaries; current candidate covers main copy/race/identity/clock/closure controls."],"authority":"Positive owner activation only through real native factory/build_settings/genesis/exactSystemClock. Neutral DTO construction in common module is inspection only. Actors remain supplied metadata, not human/store authentication."}
(root/"candidate-manifest.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"syntaxParsedOnly":True,"files":len(rows),"sourceEdits":False,"functionalTestsRun":False}))
