"""Readonly review aid: distinguish legacy executable changes from annotations/format."""
import ast
import copy
import hashlib
import json
from pathlib import Path
import sys

CANON = Path("C:/Users/NSDAA/CRYPTO")
baseline = CANON / ".cache/integration/oi-recovery-20261125/baseline-tape_recorder.py"
source = Path(sys.argv[1]) / "deploy/router/tape_recorder.py"
assert hashlib.sha256(baseline.read_bytes()).hexdigest() == "adc6e05314d3438db1e571e75fa71ae3ec87edfdca39ef09b07961525dc2ceca"


class Runtime(ast.NodeTransformer):
    def visit_arg(self, node):
        node.annotation = None
        node.type_comment = None
        return node

    def visit_AnnAssign(self, node):
        return ast.Assign(targets=[node.target], value=node.value) if node.value is not None else None

    def generic_visit(self, node):
        result = super().generic_visit(node)
        if isinstance(result, (ast.FunctionDef, ast.AsyncFunctionDef)):
            result.returns = None
            result.type_comment = None
        if isinstance(result, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if result.body and isinstance(result.body[0], ast.Expr) and isinstance(result.body[0].value, ast.Constant) and isinstance(result.body[0].value.value, str):
                result.body.pop(0)
        return result


def inventory(path):
    tree = ast.parse(path.read_bytes())
    result = {}
    for node in tree.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            result[node.name] = ast.dump(Runtime().visit(copy.deepcopy(node)), include_attributes=False)
    return result


before, after = inventory(baseline), inventory(source)
report = {"kind": "REVIEW_AID_NOT_RUNTIME_OR_EQUIVALENCE_PROOF", "baseline_sha256": hashlib.sha256(baseline.read_bytes()).hexdigest(),
          "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
          "unchanged_top_level_definitions_after_annotation_docstring_normalization": [name for name in before if before[name] == after.get(name)],
          "changed_existing_definitions_requiring_review": [name for name in before if name in after and before[name] != after[name]],
          "added_definitions_requiring_review": [name for name in after if name not in before],
          "removed_definitions_requiring_review": [name for name in before if name not in after]}
print(json.dumps(report, indent=2))
