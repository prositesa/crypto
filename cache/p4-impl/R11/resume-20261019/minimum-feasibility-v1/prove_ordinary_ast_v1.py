"""Source-only False-branch normalization; never import or execute product code."""

import argparse
import ast
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path


ROOT = Path("C:/Users/NSDAA/CRYPTO")
HERE = Path(__file__).resolve().parent


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def dump(node):
    return ast.dump(node, include_attributes=False)


def ast_sha(node):
    return sha(dump(node).encode())


def definitions(node):
    return {n.name: n for n in node.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}


class DefaultQuery(ast.NodeTransformer):
    """Substitute only explicit mode/default names, then exact literal identities."""

    def __init__(self, *, point_default=False):
        self.point_default = point_default
        self.rules = Counter()

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Load) and isinstance(node.value, ast.Name) and node.value.id == "self" and node.attr == "minimum_query":
            self.rules["self.minimum_query=False"] += 1
            return ast.copy_location(ast.Constant(False), node)
        return self.generic_visit(node)

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Load) and node.id == "minimum_query":
            self.rules["minimum_query=False"] += 1
            return ast.copy_location(ast.Constant(False), node)
        if self.point_default and isinstance(node.ctx, ast.Load) and node.id == "point_quantity":
            self.rules["point_quantity=None"] += 1
            return ast.copy_location(ast.Constant(None), node)
        return node

    def visit_UnaryOp(self, node):
        node = self.generic_visit(node)
        if isinstance(node.op, ast.Not) and isinstance(node.operand, ast.Constant):
            self.rules["not-literal"] += 1
            return ast.copy_location(ast.Constant(not node.operand.value), node)
        return node

    def visit_BoolOp(self, node):
        node = self.generic_visit(node)
        if isinstance(node.op, ast.And):
            if isinstance(node.values[0], ast.Constant) and node.values[0].value is False:
                self.rules["False-and-short-circuit"] += 1
                return ast.copy_location(ast.Constant(False), node)
            values = [v for v in node.values if not (isinstance(v, ast.Constant) and v.value is True)]
        else:
            values = [v for v in node.values if not (isinstance(v, ast.Constant) and v.value is False)]
        if len(values) != len(node.values):
            self.rules["bool-condition-identity"] += 1
        if not values:
            return ast.copy_location(ast.Constant(isinstance(node.op, ast.And)), node)
        if len(values) == 1:
            return values[0]
        node.values = values
        return node

    def visit_Compare(self, node):
        node = self.generic_visit(node)
        if len(node.ops) == 1 and isinstance(node.left, ast.Constant) and isinstance(node.comparators[0], ast.Constant):
            a, b = node.left.value, node.comparators[0].value
            if isinstance(node.ops[0], (ast.Is, ast.IsNot)) and a is None and b is None:
                self.rules["None-identity-comparison"] += 1
                return ast.copy_location(ast.Constant(isinstance(node.ops[0], ast.Is)), node)
        return node

    def visit_If(self, node):
        node = self.generic_visit(node)
        if isinstance(node.test, ast.Constant) and isinstance(node.test.value, bool):
            self.rules["literal-if-branch"] += 1
            return node.body if node.test.value else node.orelse
        return node

    def visit_IfExp(self, node):
        node = self.generic_visit(node)
        if isinstance(node.test, ast.Constant) and isinstance(node.test.value, bool):
            self.rules["literal-conditional-expression"] += 1
            return node.body if node.test.value else node.orelse
        return node


def drop_kwonly(node, name, expected):
    indices = [i for i, argument in enumerate(node.args.kwonlyargs) if argument.arg == name]
    assert len(indices) == 1
    index = indices[0]
    assert isinstance(node.args.kw_defaults[index], ast.Constant)
    assert node.args.kw_defaults[index].value is expected
    del node.args.kwonlyargs[index]
    del node.args.kw_defaults[index]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="ordinary-false-branch-normalization-v1.json")
    args = parser.parse_args()
    if Path(args.out).name != args.out:
        raise ValueError("one fresh cache receipt filename required")
    freeze_raw = (HERE / "source-freeze-v1.json").read_bytes()
    freeze = json.loads(freeze_raw)
    assert sha(freeze_raw) == "aa200d7dbb4f5a352a4525766baaf0afbb6f5e77f88dffe9848d5f4f2c663f24"
    source = {}
    for name, pins in freeze["files"].items():
        old = (ROOT / name).read_bytes()
        new = (HERE / "candidates-v1" / name).read_bytes()
        assert sha(old) == pins["actual_preimage_sha256"] and sha(new) == pins["candidate_sha256"]
        source[name] = (ast.parse(old), ast.parse(new))
    results = {}

    def prove(label, original, candidate, *, point=False, app=False, selector=False):
        normalizer = DefaultQuery(point_default=point)
        normalized = normalizer.visit(copy.deepcopy(candidate))
        extras = []
        if app:
            assert normalized.name == "_preview" and original.name == "dry_run"
            normalized.name = original.name
            drop_kwonly(normalized, "minimum_query", False)
            extras.extend(["helper renamed to original public method for body/signature comparison",
                           "removed explicitly substituted default-False helper keyword"])
        if point:
            drop_kwonly(normalized, "point_quantity", None)
            extras.append("removed explicitly substituted default-None point keyword")
        if selector:
            aliases = [n for n in normalized.body if isinstance(n, ast.Assign)
                       and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
                       and n.targets[0].id == "verify"]
            assert len(aliases) == 1 and isinstance(aliases[0].value, ast.Name)
            assert aliases[0].value.id == "verify_approval"
            normalized.body.remove(aliases[0])
            replacement_count = 0
            for node in ast.walk(normalized):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "verify":
                    node.func.id = "verify_approval"
                    replacement_count += 1
            assert replacement_count == 1
            imports = [n for n in normalized.body if isinstance(n, ast.ImportFrom)
                       and n.module == "trader_domain.risk_verify"]
            assert len(imports) == 1 and [n.name for n in imports[0].names] == ["verify_approval", "verify_minimum_approval"]
            imports[0].names = [imports[0].names[0]]
            extras.extend(["inlined the single resolved verify=verify_approval local alias",
                           "removed unused additional import of the declared pure minimum checker"])
        assert dump(original) == dump(normalized), label
        results[label] = {"original_AST_sha256": ast_sha(original),
                          "normalized_AST_sha256": ast_sha(normalized), "AST_exact": True,
                          "literal_substitution_rules": dict(normalizer.rules), "explicit_extra_rules": extras}

    engine_name = "src/trader/risk/engine.py"
    old_engine, new_engine = (definitions(t)["RiskEngine"] for t in source[engine_name])
    old_methods, new_methods = definitions(old_engine), definitions(new_engine)
    wrapper = copy.deepcopy(new_methods["dry_run"])
    assert len(wrapper.body) == 2 and isinstance(wrapper.body[0], ast.Expr) and isinstance(wrapper.body[0].value, ast.Constant)
    expected_return = ast.parse("async def dry_run(self, intent):\n return await self._preview(intent)\n").body[0].body[0]
    assert dump(wrapper.body[1]) == dump(expected_return)
    assert dump(wrapper.args) == dump(old_methods["dry_run"].args)
    assert dump(wrapper.returns) == dump(old_methods["dry_run"].returns)
    prove("RiskEngine.dry_run body via default _preview", old_methods["dry_run"], new_methods["_preview"], app=True)
    assert dump(old_methods["__init__"]) == dump(new_methods["__init__"])

    for name, cls, methods in (
        ("src/trader_domain/risk_evaluate.py", "_EntryCase", ("__init__", "_risk_fraction", "_caps", "answer")),
        ("src/trader_domain/risk_verify.py", "_Check", ("_budget", "run")),
    ):
        old_tree, new_tree = source[name]
        old_cls, new_cls = definitions(old_tree)[cls], definitions(new_tree)[cls]
        declared = [n for n in new_cls.body if isinstance(n, ast.AnnAssign)
                    and isinstance(n.target, ast.Name) and n.target.id == "minimum_query"]
        assert len(declared) == 1 and ast.literal_eval(declared[0].value) is False
        a, b = definitions(old_cls), definitions(new_cls)
        for method in methods:
            prove(cls + "." + method, a[method], b[method], point=method == "_caps", selector=method == "answer")
        assert not any(isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign))
                       and any(isinstance(target, ast.Attribute) and target.attr == "minimum_query"
                               for target in (n.targets if isinstance(n, ast.Assign) else [n.target]))
                       for method in b.values() for n in ast.walk(method))

    exact = {}
    for name, names in {
        "src/trader_domain/risk_evaluate.py": ("evaluate", "_evaluate_increasing", "_entry", "evaluate_gates", "EvaluationPolicy"),
        "src/trader_domain/risk_verify.py": ("verify_approval", "_ProtectionCheck", "_RawGates"),
    }.items():
        a, b = (definitions(t) for t in source[name])
        for item in names:
            assert dump(a[item]) == dump(b[item])
            exact[item] = ast_sha(a[item])
    after = {name: {"actual": sha((ROOT / name).read_bytes()),
                    "candidate": sha((HERE / "candidates-v1" / name).read_bytes())}
             for name in freeze["files"]}
    assert all(after[name]["actual"] == pins["actual_preimage_sha256"]
               and after[name]["candidate"] == pins["candidate_sha256"] for name, pins in freeze["files"].items())
    out = HERE / args.out
    assert not out.exists()
    result = {"schema": "same-r11-minimum-ordinary-False-branch-AST-proof-v1",
              "reviewer": "/root/r11_next_review", "source_freeze_sha256": sha(freeze_raw),
              "scope": "AST/text/hash only; no imported/evaluated product functions, pytest, math/kernel replay or runtime source mutation.",
              "normalizations": results, "unmodified_executable_and_policy_AST_sha256": exact,
              "wrapper_default_False_argument_delegation_exact": True,
              "base_context_default_False_declarations_exact": True,
              "actual_and_candidate_source_after": after,
              "all_normalized_AST_exact": True,
              "minimum_edge_source_review": {
                  "concrete_new_safety_defects_found": [],
                  "checked": [
                      "MARKET joint grid uses both actual lot steps; independent verifier uses reduced rational numerator-LCM/denominator-GCD and requires exact q. Positive minimum even at zero min filters; both native maxima checked before leverage enumeration.",
                      "MARKET notional minimum uses original mark while planned slippage price still governs economics; LIMIT uses validated own entry. Native inverse face size/OKX contract value/base units remain distinct; min_notional absent segment shapes canonical-refused if fabricated.",
                      "q_min is exact Fraction-derived with existing _exact roundtrip refusal. Native scalar bounds40digits/adjusted exponent30 fit existing400precision context for joint-grid products; an unrepresentable value refuses rather than silently rounds. Global Decimal context is not used by new min arithmetic.",
                      "Point caps retain ordinary pending H1/pool, risk/Kelly/brake/reentry, liquidity/collateral bounds; explicit signed net lower-side check and direct post-minimum CVaR avoid upper-bound/existence/from-zero inference. Independent pointwise verifier remains mandatory.",
                      "Original independent checker additionally enforces both grids/native maxima/prices/gates/full raw financial constraints before returning True. Public query output always strips both payloads and reservation, including faults; unsupported app actions refuse before source collection."]},
              "limits": [
                  "Conditional source equivalence assumes the actual base context's declared False flag, default point_quantity=None, original class/helper/module bindings and schema-valid source graph. This is not proof against arbitrary private rebinding/subclass interception.",
                  "Additional pure-checker name import and one async helper delegation are explicitly normalized; no stack-trace/performance/import-availability equivalence claim. The new checker is declared in the same pinned module.",
                  "No dynamic numerical compatibility, minimum fixture acceptance, native source authority or whole R11 acceptance follows from AST proof. Actual adoption/focused/full gates remain required."]}
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(out), "sha256": sha(out.read_bytes()),
                      "normalized_methods": len(results), "all_AST_exact": True, "concrete_findings": []}))


if __name__ == "__main__":
    main()
