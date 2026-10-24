"""Existing scope law over owned AST bytes only; do not import either producer."""
import ast
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
WT=ROOT/".claude/worktrees/codex-p5-e1-vocabulary"
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(WT))
from tests.architecture.rules import scope

sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
native=Path(scope.__file__).resolve()
assert native==WT/"tests/architecture/rules/scope.py",native
rels=["src/trader_domain/venue_models.py","src/trader_domain/venue_ports.py"]
before={rel:sha(WT/rel) for rel in rels}
rows=[]
for rel in rels:
    found=scope.scan_scope_law(ast.parse((WT/rel).read_bytes(),filename=rel),rel)
    rows.append({"path":rel,"sha256":before[rel],"count":len(found),"findings":[asdict(row) for row in found]})
assert before=={rel:sha(WT/rel) for rel in rels}
assert not any(name in sys.modules for name in ("trader_domain.venue_models","trader_domain.venue_ports"))
pytest_dependency=sys.modules.get("pytest")
receipt={"status":"ACTUAL_SCOPE_SCANNER_DIAGNOSTIC_NO_SOURCE_EDITS","rule_module":{"path":str(native),"sha256":sha(native)},"producer_pins_unchanged":True,"rows":rows,"pytest_indirect_dependency":None if pytest_dependency is None else str(pytest_dependency.__file__),"pytest_API_called":False,"producer_imports":0,"tests_executed":0,"grants_or_policy_edits":0,"initial_diagnostic":"The first helper incorrectly assumed native scope's import graph did not load pytest; that final metadata assertion failed after the two AST scans. No producer imported or tests executed. Corrected reader records this indirect dependency honestly; no scanner/product policy changed."}
out=HERE/"scope-impact.json"
out.write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n")
print(json.dumps(receipt,indent=2))
print("receipt_sha256",sha(out))
