"""Verify whole old root-owned ASTs after reversing only declared extensions."""
import argparse
import ast
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PATHS = ("src/trader_domain/market_source.py", "src/trader/risk/market_source.py")


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


class DomainReverse(ast.NodeTransformer):
    new_classes = {"OwnedRiskListing", "_RiskListingUpdate", "_RiskListingValidationSink"}
    tuple_additions = {"OwnedRiskListing", "_RiskListingUpdate", "InstrumentRiskListing", "InstrumentRiskSpec"}

    def visit_ImportFrom(self, node: ast.ImportFrom):
        if node.module == "trader_domain.risk_inputs":
            assert {item.name for item in node.names} == {"InstrumentRiskListing", "InstrumentRiskSpec"}
            return None
        if node.module == "trader_domain.venues":
            node.names = [item for item in node.names if item.name != "require_binance_segment"]
        return node

    def visit_ClassDef(self, node: ast.ClassDef):
        if node.name in self.new_classes:
            return None
        return self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef):
        if node.name in {"capture_risk_listing", "_validate_risk_listing"}:
            return None
        return self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign):
        if any(isinstance(item, ast.Name) and item.id in {"RISK_LISTING", "RISK_LISTING_REFRESH"} for item in node.targets):
            return None
        return self.generic_visit(node)

    def visit_Tuple(self, node: ast.Tuple):
        node.elts = [item for item in node.elts if not (isinstance(item, ast.Name) and item.id in self.tuple_additions)]
        return self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp):
        if isinstance(node.op, ast.BitOr) and isinstance(node.right, ast.Name) and node.right.id == "_RiskListingUpdate":
            return self.visit(node.left)
        return self.generic_visit(node)


class RiskReverse(ast.NodeTransformer):
    def visit_ImportFrom(self, node: ast.ImportFrom):
        if node.module == "trader_domain.market_source":
            node.names = [item for item in node.names if item.name not in {"OwnedRiskListing", "_RiskListingUpdate"}]
        if node.module == "trader_domain.venues":
            node.names = [item for item in node.names if item.name != "require_binance_segment"]
        return node

    def visit_AnnAssign(self, node: ast.AnnAssign):
        if isinstance(node.target, ast.Name) and node.target.id == "risk_listings":
            return None
        return self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef):
        if node.name == "capture_risk_listing":
            return None
        if node.name == "_publish":
            assert len(node.body) >= 3
            before_lock = [i for i, item in enumerate(node.body) if isinstance(item, ast.With)]
            assert len(before_lock) == 1
            final = node.body[before_lock[0] - 1]
            assert isinstance(final, ast.If)
            assert ast.unparse(final.test) == "invocation.family is _SourceFamily.RISK_LISTING"
            assert len(final.body) == 1 and ast.unparse(final.body[0]) == "operations._validate_risk_listing(invocation)"
        return self.generic_visit(node)

    def visit_Call(self, node: ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id == "_MarketRows":
            assert len(node.args) == 17 and not node.keywords
            last = ast.unparse(node.args[-1])
            assert last in {"MappingProxyType({})", "old.risk_listings"}
            node.args.pop()
        return self.generic_visit(node)

    def visit_If(self, node: ast.If):
        if ast.unparse(node.test) in {"type(update) is _RiskListingUpdate", "invocation.family is _SourceFamily.RISK_LISTING"}:
            assert not node.orelse
            return None
        return self.generic_visit(node)


def functions(raw: bytes) -> dict[str, bytes]:
    text = raw.decode("utf-8").replace("\r\n", "\n")
    lines = text.splitlines(keepends=True)
    result = {}

    def descend(nodes, prefix=""):
        for node in nodes:
            if isinstance(node, ast.ClassDef):
                descend(node.body, prefix + node.name + ".")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                start = min([node.lineno, *(decorator.lineno for decorator in node.decorator_list)])
                result[prefix + node.name] = "".join(lines[start - 1:node.end_lineno]).encode("utf-8")

    descend(ast.parse(raw).body)
    return result


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--label", default="risk-instrument-root-preservation")
args = parser.parse_args()
assert args.label.replace("-", "").isalnum() and "/" not in args.label
receipt = {"utc": datetime.now(UTC).isoformat(), "status": "WHOLE_OLD_ROOT_AST_EXACT_AFTER_ONLY_DECLARED_RISK_LEAF_EXTENSIONS", "paths": {}, "runtime_tests": False, "phase_acceptance": False}
changes = (
    {"_clone"},
    {"_initial", "_changed", "OwnedMarketController._close", "OwnedMarketController._publish"},
)
for index, name in enumerate(PATHS):
    original = (HERE / "risk-instrument-root-baseline/before" / name).read_bytes()
    current = (ROOT / name).read_bytes()
    old_tree, new_tree = ast.parse(original), ast.parse(current)
    reversed_tree = (DomainReverse() if index == 0 else RiskReverse()).visit(new_tree)
    assert dump(old_tree) == dump(reversed_tree), name
    before, after = functions(original), functions(current)
    unchanged = sorted(set(before) - changes[index])
    assert all(before[key] == after[key] for key in unchanged), name
    receipt["paths"][name] = {"baseline_sha256": digest(original), "current_sha256": digest(current),
                               "entire_old_module_AST_exact_after_declared_reversal": True,
                               "unchanged_old_function_bytes": unchanged,
                               "unchanged_old_function_count": len(unchanged),
                               "declared_changed_old_functions": sorted(changes[index])}
path = HERE / (args.label + ".json")
with path.open("x", encoding="utf-8") as stream:
    json.dump(receipt, stream, indent=2)
    stream.write("\n")
print(json.dumps({"path": path.name, "sha256": digest(path.read_bytes()), "whole_old_AST_exact": True,
                  "unchanged_functions": [value["unchanged_old_function_count"] for value in receipt["paths"].values()]}))
