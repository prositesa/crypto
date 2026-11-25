"""CACHE-only four physical Writer callback pure-data scope proposal."""
from __future__ import annotations

import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if ROOT != Path.cwd().resolve():
    raise RuntimeError("CACHE cwd mismatch")
HERE = Path(__file__).resolve().parent
PIN = "a3b670eee484d97024a89e825953a0ad656b950a"
SOURCE = "src/trader/store/repos/paper.py"
base = subprocess.check_output(["git", "show", f"{PIN}:{SOURCE}"], cwd=ROOT)
text = base.decode()
tree = ast.parse(base)
cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "PaperRepository")
targets = ("_read_native_protection_checkpoint", "_read_native_protection_delivery", "_read_native_protection_delivery_receipt", "_publish_native_protection_checkpoint")
lines = text.splitlines(keepends=True)
for name in targets:
    method = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name)
    before = "".join(lines[method.lineno - 1:method.end_lineno])
    if name == "_publish_native_protection_checkpoint":
        after = before.replace("        return paper_protection.publish_checkpoint(self, writer, captured)\n", "        with financial_job_scope():\n            return paper_protection.publish_checkpoint(self, writer, captured)\n")
    else:
        budget = next(node for node in method.body if isinstance(node, ast.With))
        old_line = lines[budget.lineno - 1]
        assert old_line.startswith("        with ") and old_line.endswith(":\n")
        expression = old_line.removeprefix("        with ").removesuffix(":\n")
        new_line = "        with (\n            " + expression + ",\n            financial_job_scope(),\n        ):\n"
        after = before.replace(old_line, new_line)
    assert after != before and text.count(before) == 1
    text = text.replace(before, after, 1)
anchor = "from trader_domain.paper_config import native_paper_configuration_bytes\n"
assert text.count(anchor) == 1
text = text.replace(anchor, "from trader_domain.financial_job_scope import financial_job_scope\n" + anchor)
candidate = text.encode()
(HERE / "paper.original.py").write_bytes(base)
(HERE / "paper.candidate.py").write_bytes(candidate)
for name, left, right in (("scope.patch", base, candidate), ("scope.inverse.patch", candidate, base)):
    (HERE / name).write_bytes("".join(difflib.unified_diff(left.decode().splitlines(keepends=True), right.decode().splitlines(keepends=True), fromfile="a/" + SOURCE, tofile="b/" + SOURCE)).encode())
new = ast.parse(candidate)
new_class = next(node for node in new.body if isinstance(node, ast.ClassDef) and node.name == "PaperRepository")
for name in targets:
    old_method = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name)
    method = next(node for node in new_class.body if isinstance(node, ast.FunctionDef) and node.name == name)
    if name == "_publish_native_protection_checkpoint":
        assert isinstance(method.body[0], ast.With)
        assert ast.unparse(method.body[0].items[0].context_expr) == "financial_job_scope()"
        method.body = method.body[0].body
    else:
        budget = next(node for node in method.body if isinstance(node, ast.With))
        assert ast.unparse(budget.items[-1].context_expr) == "financial_job_scope()"
        assert len(budget.items) == 2 and "read_budget" in ast.unparse(budget.items[0].context_expr)
        budget.items = budget.items[:-1]
    assert ast.dump(old_method, include_attributes=False) == ast.dump(method, include_attributes=False)
new.body = [node for node in new.body if not (isinstance(node, ast.ImportFrom) and node.module == "trader_domain.financial_job_scope")]
assert ast.dump(tree, include_attributes=False) == ast.dump(new, include_attributes=False)
print(json.dumps({"pin": PIN, "candidate_sha256": hashlib.sha256(candidate).hexdigest(), "original_sha256": hashlib.sha256(base).hexdigest(), "exact_four": targets, "all_original_body_ast_exact_after_scope_removal": True, "whole_module_ast_exact_after_scope_import_removal": True, "census_recheck_unchanged": True}))
