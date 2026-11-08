"""Source-only inverse/selector evidence; no project imports or native work."""
import ast
import copy
import hashlib
import json
import pathlib
import subprocess

ROOT = pathlib.Path(r"C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine")
Q = pathlib.Path(__file__).resolve().parent
BASE = "76dc0bd6d"
CHANGED = {
    "src/trader/store/journal_db.py": {
        "DbJournal.__init__", "DbJournal.reserve_pending", "DbJournal.mark_sent_pending",
        "DbJournal.close_pending",
    },
    "src/trader/sys/service/oms_runtime.py": {"AsyncOmsRuntime.bind_engine"},
    "src/trader/execution/oms.py": {
        "NativeReconPreparation.__init__", "OMS.prepare_reconciliation",
        "OMS._query_data_pending", "OMS.reconciliation_pending", "_query_preparation_hash",
    },
}
NEW = [
    "src/trader/store/repos/system_orders.py", "src/trader/sys/service/system_query.py",
    "tests/unit/store/test_system_order_snapshots.py",
    "tests/unit/execution/test_system_query_publication.py",
    "tests/unit/service/test_native_system_query.py",
]


def dump(node):
    return ast.dump(node, include_attributes=False)


def named(tree):
    output = {}
    def walk(body, prefix=""):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                output[prefix + node.name] = node
            elif isinstance(node, ast.ClassDef):
                walk(node.body, prefix + node.name + ".")
    walk(tree.body)
    return output


class OriginalTypes(ast.NodeTransformer):
    def visit_BinOp(self, node):
        self.generic_visit(node)
        if (isinstance(node.op, ast.BitOr) and isinstance(node.left, ast.Name)
            and node.left.id == "_QueryPlan" and isinstance(node.right, ast.Name)
            and node.right.id == "_SystemQueryPlan"):
            return node.left
        return node


proof = {"base": BASE, "grade": "SOURCE_WIP_NATIVE_UNRUN", "files": {}, "inverse": {}}
for path, allowed in CHANGED.items():
    before = subprocess.check_output(["git", "show", f"{BASE}:{path}"], cwd=ROOT)
    after = (ROOT / path).read_bytes()
    left, right = named(ast.parse(before)), named(ast.parse(after))
    assert set(left) <= set(right), path
    actual = {name for name in left if dump(left[name]) != dump(right[name])}
    assert actual == allowed, (path, actual, allowed)
    for name in allowed:
        node = copy.deepcopy(right[name])
        if path.endswith("journal_db.py"):
            if name.endswith(".__init__"):
                node.body = node.body[:-2]
            else:
                node.body = node.body[:-2]
        elif path.endswith("oms_runtime.py"):
            branch = next(n for n in node.body if isinstance(n, ast.If)
                          and "engine._system is not None" in ast.unparse(n.test))
            # Only newly added concrete snapshot metadata binding.
            del branch.body[2:4]
        else:
            node = OriginalTypes().visit(node)
            if name == "OMS._query_data_pending":
                loop = next(n for n in node.body if isinstance(n, ast.For)
                            and isinstance(n.target, ast.Name) and n.target.id == "change")
                assert "_system_query_data_pending" in ast.unparse(loop.body[0])
                del loop.body[0]
            elif name == "OMS.reconciliation_pending":
                loop = next(n for n in node.body if isinstance(n, ast.For)
                            and isinstance(n.target, ast.Name) and n.target.id == "plan")
                assert len(loop.body) == 1 and isinstance(loop.body[0], ast.If)
                loop.body = loop.body[0].orelse
        assert dump(node) == dump(left[name]), (path, name)
    proof["inverse"][path] = {
        "all_old_named_nodes_present": True,
        "all_other_old_named_nodes_exact": True,
        "declared_branch_or_private_type_inverse_exact": sorted(allowed),
    }
    proof["files"][path] = hashlib.sha256(after).hexdigest()
    (Q / (path.replace("/", "_") + ".before.py")).write_bytes(before)

selectors = []
for path in NEW:
    body = (ROOT / path).read_bytes()
    proof["files"][path] = hashlib.sha256(body).hexdigest()
    tree = ast.parse(body)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            selector = path + "::" + node.name
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute):
                    if decorator.func.attr == "parametrize":
                        names = ast.literal_eval(decorator.args[0])
                        assert "request" not in [n.strip() for n in names.split(",")]
                        values = ast.literal_eval(decorator.args[1])
                        ids = next((ast.literal_eval(k.value) for k in decorator.keywords
                                    if k.arg == "ids"), None)
                        assert len(names.split(",")) == 1
                        for index, value in enumerate(values):
                            identity = ids[index] if ids is not None else str(value)
                            selectors.append(selector + "[" + identity + "]")
                        break
            else:
                selectors.append(selector)
proof["literal_native_cases"] = len(selectors)
proof["native"] = "UNRUN_ALL_DOCKER_HOLD_TRAIN8B"
proof["open"] = [
    "Original Source context issuer/validator and same retained inventory/physical consumer owned Recon",
    "Actual nonzero financial FULL native controls unrun; SQL receiver is explicit controlled DATA composition, not Source",
    "Current default pregate, architecture/import checks and authoritative native/gates pending",
]
(Q / "SOURCE_PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
(Q / "SELECTORS.json").write_text(json.dumps(selectors, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"cases": len(selectors), "proof": str(Q / "SOURCE_PROOF.json")}))
