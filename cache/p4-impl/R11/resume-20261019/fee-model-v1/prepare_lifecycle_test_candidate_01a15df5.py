"""Only copy original tracked20 tests + cache append, check AST; never import/run them."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = ROOT / ".cache/p4-impl/R11/resume-20261019/fee-model-v1"
RELATIVE = "tests/unit/ctl/test_paper_fee_wiring.py"
raw = (ROOT / RELATIVE).read_bytes()
old = raw.decode("utf-8").replace("\r\n", "\n")
append = (HERE / "native-retained-lifecycle-additions-01a15df5.py").read_text("utf-8")
assert "retained_model=True" not in old
new = old.replace("import asyncio\n", "import asyncio\n", 1)
new = new.replace("from typing import TYPE_CHECKING, Any\n", "from typing import TYPE_CHECKING, Any, cast\n", 1)
assert new != old
new += "\n\n" + append
before, after = ast.parse(old), ast.parse(new)
old_defs = {node.name: ast.dump(node) for node in before.body if isinstance(node, ast.FunctionDef)}
new_defs = {node.name: ast.dump(node) for node in after.body if isinstance(node, ast.FunctionDef)}
assert all(new_defs[name] == body for name, body in old_defs.items())
destination = HERE / "test-candidates-v2" / RELATIVE
destination.parent.mkdir(parents=True, exist_ok=True)
destination.write_bytes(new.encode("utf-8"))
preimage = HERE / "native-actual20-style-fixed-preimage.py"
if preimage.exists():
    assert preimage.read_bytes() == raw
else:
    preimage.write_bytes(raw)
receipt = {
    "schema": "native-retained-model-test-cache-proposal-v1",
    "actual_original20_raw_sha256": hashlib.sha256(raw).hexdigest(),
    "original20_preimage": str(preimage),
    "candidate": str(destination),
    "candidate_sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
    "new_cases": 8,
    "all_actual_original20_helper_and_test_definitions_ast_exact": True,
    "new_controls": ["actualFalseENDED model-positive plus original strict initialization refusal", "five mixed/premature/wrong-stage/non-native-bool pairs refuse retained mode", "two foreign actual native terminal/settings links refuse while lifecycle staysFalseENDED"],
    "source_method_observer": "Original native producer.validate return profile, never patched or called to supply authority; called[] required, no loader/clock reads",
    "scope": "Cache syntax/AST only. No product imports/runtime/tests/actual writes or native finalizer execution-receipt claim.",
}
target = HERE / "native-retained-model-test-candidate-review-01a15df5.json"
target.write_bytes((json.dumps(receipt, indent=2) + "\n").encode("ascii"))
print(json.dumps({"receipt": str(target), "sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "candidate_sha256": receipt["candidate_sha256"], "cases": 28}))
