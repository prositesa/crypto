"""CACHE-only seven-site pure dispatch JSON reuse; no product import."""
from __future__ import annotations

import ast
import copy
import difflib
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PIN = "92fe26c4712fddadec53fa39c6fccc98709b3ce5"
TARGETS = {
    "src/trader/store/repos/paper_risk.py": {
        "closed_bindings", "order_bindings", "evidence_bindings", "origin_bindings",
        "_native_primary_observed_origin",
    },
    "src/trader/store/repos/paper_protection.py": {
        "_protection_observation_at", "_protection_origin_at",
    },
}
HELPER = '''def _dispatch_record_from_json(data: bytes) -> DispatchRecord:
    """Decode supplied dispatch DATA; no currentness or physical authority."""

    def parse() -> DispatchRecord:
        return DispatchRecord.from_body(loads_strict(data))

    return once_by_bytes_detached("paper_risk.DispatchRecord.from_json", data, parse, deepcopy)


'''


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def is_dispatch(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name) and node.func.value.id == "DispatchRecord"
        and node.func.attr == "from_body"
    )


def snapshot(path: str) -> bytes:
    return subprocess.check_output(["git", "show", f"{PIN}:{path}"], cwd=ROOT)


class Invert(ast.NodeTransformer):
    count = 0

    def visit_Call(self, node: ast.Call) -> ast.AST:
        self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id == "_dispatch_record_from_json":
            assert len(node.args) == 1 and not node.keywords
            self.count += 1
            old = ast.parse("DispatchRecord.from_body(loads_strict(data))", mode="eval").body
            assert isinstance(old, ast.Call) and isinstance(old.args[0], ast.Call)
            old.args[0].args = [node.args[0]]
            return old
        return node


artifacts = {}
sites = []
patches, inverses = [], []
for path, names in TARGETS.items():
    old = snapshot(path)
    text = old.decode()
    tree = ast.parse(text)
    edits = []
    lines = text.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    for func in ast.walk(tree):
        if not isinstance(func, ast.FunctionDef) or func.name not in names:
            continue
        calls = [n for n in ast.walk(func) if is_dispatch(n)]
        assert len(calls) == 1, (path, func.name, len(calls))
        call = calls[0]
        assert isinstance(call, ast.Call) and len(call.args) == 1 and not call.keywords
        load = call.args[0]
        assert isinstance(load, ast.Call) and isinstance(load.func, ast.Name)
        assert load.func.id == "loads_strict" and len(load.args) == 1 and not load.keywords
        arg = ast.get_source_segment(text, load.args[0])
        assert arg is not None
        a = offsets[call.lineno - 1] + call.col_offset
        b = offsets[call.end_lineno - 1] + call.end_col_offset
        edits.append((a, b, f"_dispatch_record_from_json({arg})"))
        sites.append({"path": path, "function": func.name, "line": call.lineno, "original_argument": arg, "argument_ast": dump(load.args[0])})
    assert len(edits) == len(names)
    for a, b, new in sorted(edits, reverse=True):
        text = text[:a] + new + text[b:]
    if path.endswith("paper_risk.py"):
        assert "from copy import deepcopy" not in text
        text = text.replace("from contextlib import contextmanager, nullcontext\n", "from contextlib import contextmanager, nullcontext\nfrom copy import deepcopy\n", 1)
        text = text.replace("class PaperRiskEvent(BaseModel):\n", HELPER + "class PaperRiskEvent(BaseModel):\n", 1)
    else:
        text = text.replace("    _native_primary_observed_origin,\n", "    _dispatch_record_from_json,\n    _native_primary_observed_origin,\n", 1)
    candidate = text.encode()
    parsed = ast.parse(candidate)
    if path.endswith("paper_risk.py"):
        parsed.body = [n for n in parsed.body if not (isinstance(n, ast.FunctionDef) and n.name == "_dispatch_record_from_json")]
        parsed.body = [n for n in parsed.body if not (isinstance(n, ast.ImportFrom) and n.module == "copy" and len(n.names) == 1 and n.names[0].name == "deepcopy")]
    else:
        for node in parsed.body:
            if isinstance(node, ast.ImportFrom) and node.module == "trader.store.repos.paper_risk":
                node.names = [n for n in node.names if n.name != "_dispatch_record_from_json"]
    inverse = Invert()
    normalized = inverse.visit(parsed)
    assert inverse.count == len(names)
    assert dump(tree) == dump(normalized)
    name = Path(path).stem
    (HERE / f"{name}.original.py").write_bytes(old)
    (HERE / f"{name}.candidate.py").write_bytes(candidate)
    patches.append("".join(difflib.unified_diff(old.decode().splitlines(keepends=True), text.splitlines(keepends=True), fromfile=f"a/{path}", tofile=f"b/{path}")))
    inverses.append("".join(difflib.unified_diff(text.splitlines(keepends=True), old.decode().splitlines(keepends=True), fromfile=f"a/{path}", tofile=f"b/{path}")))
    artifacts[path] = {"original_sha256": sha(old), "candidate_sha256": sha(candidate), "whole_original_ast_inverse": True, "calls": len(names)}

patch = "".join(patches).encode()
inverse = "".join(inverses).encode()
(HERE / "dispatch-json.patch").write_bytes(patch)
(HERE / "dispatch-json.inverse.patch").write_bytes(inverse)
assert len(sites) == 7
proof = {"status": "CACHE_ONLY_NOT_SOURCE_QUALIFICATION", "pin": PIN, "artifacts": artifacts, "patch_sha256": sha(patch), "inverse_sha256": sha(inverse), "exactly_seven_sites": sites, "all_original_arguments_and_outer_ast_held": True, "setting_model_93cc_unchanged": True, "public_DispatchRecord_API_unchanged": True}
(HERE / "candidate-proof.json").write_text(json.dumps(proof, indent=2) + "\n")
for path in ("src/trader_domain/exec_journal.py", "src/trader_domain/exec_ids.py", "src/trader_domain/venues.py", "src/trader_domain/venue_models.py", "src/trader_domain/guard_wire.py", "src/trader_domain/financial_job_scope.py", "src/trader/store/repos/paper.py"):
    target = HERE / "contracts" / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(snapshot(path))
print(json.dumps(proof, indent=2))
