"""Compare the entire old repository AST after removing only explicit new carries."""
import ast
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
relative = "src/trader/risk/memory_store.py"
old = (HERE / "market-source-root-baseline" / relative).read_bytes()
current = (ROOT / relative).read_bytes()
before, after = ast.parse(old), ast.parse(current)
removed = []


class Allowed(ast.NodeTransformer):
    def visit_ImportFrom(self, node):
        if node.module == "trader.risk.market_source":
            assert [item.name for item in node.names] == ["OwnedMarketController", "_OwnedMarket"]
            removed.append("same-package market import")
            return None
        return node

    def visit_ClassDef(self, node):
        if node.name == "_Root":
            fields = [item for item in node.body if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and item.target.id == "market"]
            assert len(fields) == 1 and ast.unparse(fields[0].annotation) == "_OwnedMarket | None"
            node.body.remove(fields[0])
            removed.append("Root market child")
        if node.name == "MemoryRiskRepository":
            methods = [item for item in node.body if isinstance(item, ast.FunctionDef) and item.name == "market_source"]
            assert len(methods) == 1 and ast.unparse(methods[0].body[-1]) == "return self._market_controller"
            node.body.remove(methods[0])
            removed.append("fixed controller getter")
        return self.generic_visit(node)

    def visit_Assign(self, node):
        if len(node.targets) == 1 and ast.unparse(node.targets[0]) == "self._market_controller":
            assert ast.unparse(node.value) == "OwnedMarketController(self)"
            removed.append("fixed controller construction")
            return None
        return self.generic_visit(node)

    def visit_Call(self, node):
        if isinstance(node.func, ast.Name) and node.func.id == "_Root":
            assert len(node.args) == 7 and not node.keywords
            carry = ast.unparse(node.args[-1])
            assert carry in ("None", "base.market", "latest.market")
            node.args.pop()
            removed.append("Root carry " + carry)
        return self.generic_visit(node)


normalized = Allowed().visit(after)
assert len(removed) == 8, removed
assert ast.dump(before, include_attributes=False) == ast.dump(normalized, include_attributes=False)
result = {"utc": datetime.now(UTC).isoformat(), "source": relative,
          "before_sha256": hashlib.sha256(old).hexdigest(), "after_sha256": hashlib.sha256(current).hexdigest(),
          "removed_only": removed, "entire_remaining_module_ast_exact": True,
          "financial_commit_ast_unchanged": True, "runtime_tests": False}
with (HERE / "market-source-root-financial-preservation.json").open("x", encoding="utf-8", newline="\n") as stream:
    json.dump(result, stream, indent=2)
    stream.write("\n")
print(json.dumps(result))
