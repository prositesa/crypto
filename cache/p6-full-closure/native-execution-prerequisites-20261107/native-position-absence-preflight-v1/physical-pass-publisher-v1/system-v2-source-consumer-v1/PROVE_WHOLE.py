"""Precisely invert only the declared new SYSTEM consumer hunks, not old bodies."""

import ast
import copy
import hashlib
import json
from pathlib import Path

Q = Path(__file__).parent
FILES = [
    "src/trader/sys/service/recon_runtime.py",
    "src/trader/store/repos/recon_runtime.py",
]


def dump(node):
    return ast.dump(node, include_attributes=False)


def attr(node, name):
    return isinstance(node, ast.Attribute) and node.attr == name


def target(node, name):
    return isinstance(node, ast.Name) and node.id == name


def assigned(node, name):
    return (
        isinstance(node, ast.Assign)
        and any(target(item, name) or attr(item, name) for item in node.targets)
    ) or (isinstance(node, ast.AnnAssign) and (target(node.target, name) or attr(node.target, name)))


def call_statement(node, name):
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and attr(node.value.func, name)


def original_function(tree, name):
    return next(node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)


class Inverse(ast.NodeTransformer):
    def __init__(self, source, original):
        self.source, self.original = source, original

    def visit_ImportFrom(self, node):
        remove = {
            "DbJournal", "system_orders_for", "OrderKind", "_SYSTEM_QUERY_INVENTORY_ORIGINAL",
        }
        if self.source:
            remove -= {"DbJournal", "system_orders_for"}
            if node.module == "trader.sys.service.system_query":
                return None
        node.names = [name for name in node.names if name.name not in remove]
        return node if node.names else None

    def visit_ClassDef(self, node):
        if node.name == "_NativeSystemQueryContext":
            return None
        if node.name in {"_NativeCapturedPass", "NativeReconInventory"}:
            fields = {"system_queries", "system_orders"}
            node.body = [item for item in node.body if not any(assigned(item, name) for name in fields)]
        return self.generic_visit(node)

    def visit_Assign(self, node):
        if any(assigned(node, name) for name in {
            "_SYSTEM_QUERY_INVENTORY_ORIGINAL", "_SOURCE_SYSTEM_QUERY_OPERATIONS",
            "_SOURCE_ORIGINAL_VALIDATE_SYSTEM_QUERY_CONTEXT",
        }):
            return None
        return self.generic_visit(node)

    def visit_Tuple(self, node):
        node.elts = [item for item in node.elts if not target(item, "_SYSTEM_QUERY_INVENTORY_ORIGINAL")]
        return self.generic_visit(node)

    def visit_Call(self, node):
        node.keywords = [kw for kw in node.keywords if kw.arg not in {"system_journal", "system_contexts"}]
        if target(node.func, "_NativeCapturedPass"):
            assert isinstance(node.args[-1], ast.Call) and target(node.args[-1].func, "tuple") and target(node.args[-1].args[0], "system_contexts")
            node.args.pop()
        if target(node.func, "NativeReconInventory"):
            assert target(node.args[-1], "system_orders")
            node.args.pop()
        return self.generic_visit(node)

    def visit_BoolOp(self, node):
        node.values = [value for value in node.values if not (
            isinstance(value, ast.Compare) and any(target(item, "system_clients") for item in value.comparators)
        )]
        return self.generic_visit(node)

    def visit_FunctionDef(self, node):
        return self.function(node)

    def visit_AsyncFunctionDef(self, node):
        return self.function(node)

    def function(self, node):
        new = {
            "_check_native_system_query", "_native_system_order_cover",
            "_validate_native_system_query_context", "_validate_native_system_query_captures",
            "_system_query_inventory_pending",
        }
        if node.name in new:
            return None
        paired = list(zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True))
        node.args.kwonlyargs = [a for a, _ in paired if a.arg not in {"system_journal", "system_contexts"}]
        node.args.kw_defaults = [d for a, d in paired if a.arg not in {"system_journal", "system_contexts"}]
        if node.name == "__init__" and self.source:
            node.body = [item for item in node.body if not any(assigned(item, name) for name in {"_system_query", "_issued_system_queries"})]
        if node.name == "_check" and self.source:
            assert isinstance(node.body[-2], ast.For) and target(node.body[-2].target, "system_original")
            assert call_statement(node.body[-1], "_check_native_system_query")
            node.body = node.body[:-2]
        if node.name == "start" and self.source:
            for item in node.body:
                if isinstance(item, ast.If):
                    item.body = [sub for sub in item.body if not assigned(sub, "_system_query")]
        if node.name == "_read_local_state":
            block = next(item for item in node.body if isinstance(item, ast.With))
            block.body = [item for item in block.body if not assigned(item, "system_clients") and not (
                isinstance(item, ast.For) and attr(item.iter, "system_orders")
            )]
        if node.name == "capture_pass":
            node.body = [item for item in node.body if not assigned(item, "system_contexts") and not call_statement(item, "_validate_native_system_query_captures")]
        if node.name == "_query_orders":
            node.body = [item for item in node.body if not assigned(item, "selected_tuple")]
            loop = next(item for item in node.body if isinstance(item, ast.For) and target(item.target, "step"))
            old = original_function(self.original, node.name)
            old_loop = next(item for item in old.body if isinstance(item, ast.For))
            assert assigned(loop.body[0], "before") is False
            assert isinstance(loop.body[0], ast.Assign) and target(loop.body[0].value, "step")
            loop.body.pop(0)
            loop.target, loop.iter = copy.deepcopy(old_loop.target), copy.deepcopy(old_loop.iter)
            loop.body = [item for item in loop.body if not (isinstance(item, ast.If) and isinstance(item.test, ast.Compare) and attr(item.test.left, "purpose"))]
            current_if = next(item for item in loop.body if isinstance(item, ast.If) and any(
                isinstance(part, ast.Constant) and part.value == "RECON_NATIVE_QUERY_PURPOSE_PRODUCER_REQUIRED" for part in ast.walk(item)
            ))
            original_if = next(item for item in old_loop.body if isinstance(item, ast.If) and any(
                isinstance(part, ast.Constant) and part.value == "RECON_NATIVE_QUERY_PURPOSE_PRODUCER_REQUIRED" for part in ast.walk(item)
            ))
            current_if.test = copy.deepcopy(original_if.test)
        if node.name == "_validate_full_pass":
            node.body = [item for item in node.body if not call_statement(item, "_validate_native_system_query_captures")]
        if node.name == "_prepare_native_algo_batch":
            node.body = [item for item in node.body if not (isinstance(item, ast.For) and target(item.target, "system_context"))]
            for item in node.body:
                if isinstance(item, ast.Try):
                    item.body = [sub for sub in item.body if not call_statement(sub, "_validate_native_system_query_captures")]
        if node.name == "_inventory_pending":
            block = next(item for item in node.body if isinstance(item, ast.With))
            block.body = [item for item in block.body if not assigned(item, "system_orders") and not call_statement(item, "extend")]
        return self.generic_visit(node)


results = {}
for index, filename in enumerate(FILES):
    original = ast.parse((Q / f"BEFORE_{index}.py").read_text(encoding="utf-8"))
    current = ast.parse(Path(filename).read_text(encoding="utf-8"))
    inverse = Inverse(index == 0, original).visit(copy.deepcopy(current))
    exact = dump(inverse) == dump(original)
    if not exact:
        (Q / f"INVERSE_DEBUG_{index}.py").write_text(ast.unparse(inverse), encoding="utf-8")
        (Q / f"ORIGINAL_DEBUG_{index}.py").write_text(ast.unparse(original), encoding="utf-8")
    assert exact, filename
    results[filename] = {
        "whole_original_module_AST_inverse_exact": exact,
        "old_functions_methods": sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in ast.walk(original)),
        "source_sha256": hashlib.sha256(Path(filename).read_bytes()).hexdigest(),
    }
report = {"grade": "SOURCE_INVERSE_ONLY_NATIVE_UNRUN", "modules": results}
(Q / "WHOLE_INVERSE.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report))
