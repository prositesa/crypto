import ast
import copy
import hashlib
import json
import subprocess
from functools import lru_cache
from pathlib import Path

BASE = "6608d77acfd287e21cf5fd98094e116c9143055c"
OUT = Path(__file__).parent


@lru_cache(None)
def previous(path):
    return subprocess.check_output(["git", "show", f"{BASE}:{path}"])


def tree(path):
    return ast.parse(Path(path).read_text(encoding="utf-8"))


def dump(node):
    return ast.dump(node, include_attributes=False)


path = "src/trader/recon/recon.py"
old = ast.parse(previous(path).decode("utf-8"))
new = tree(path)
inverse = copy.deepcopy(new)
inverse.body = [
    n for n in inverse.body
    if not isinstance(n, ast.ClassDef)
    or n.name not in {"OwnedPassPublication", "_QuarantineProposal"}
]
runtime = next(n for n in inverse.body if isinstance(n, ast.ClassDef) and n.name == "Recon")
methods = {n.name: n for n in runtime.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
init = methods["__init__"]
init.body = [
    n for n in init.body
    if not isinstance(n, ast.Assign) or ast.unparse(n.targets[0]) != "self._async_publication"
]
run = methods["_run_pass"]
body = []
for n in run.body:
    if isinstance(n, ast.AnnAssign) and ast.unparse(n.target) == "quarantine_effects":
        continue
    if isinstance(n, ast.If) and ast.unparse(n.test) == "self._async_publication is None":
        body.extend(n.body)
    else:
        body.append(n)
run.body = body
step = methods["_step_quarantines"]
assert step.args.kwonlyargs[-1].arg == "stage"
step.args.kwonlyargs.pop()
step.args.kw_defaults.pop()
loop = next(n for n in step.body if isinstance(n, ast.Try)).body[0]


class LegacyEffects(ast.NodeTransformer):
    def visit_Assign(self, n):
        n = self.generic_visit(n)
        if ast.unparse(n.targets[0]) == "halted":
            n.targets[0] = ast.Attribute(ast.Name("self", ast.Load()), "_quarantine_halt", ast.Store())
        return n

    def visit_Attribute(self, n):
        n = self.generic_visit(n)
        if isinstance(n.value, ast.Name) and n.value.id == "incidents":
            n.value = ast.Attribute(ast.Name("self", ast.Load()), "incidents", ast.Load())
        return n


loop = LegacyEffects().visit(loop)
tail = next(
    i for i, n in enumerate(step.body)
    if isinstance(n, ast.If) and ast.unparse(n.test) == "tuple(updated) != local.quarantines"
)
step.body = [step.body[0], step.body[2], step.body[3], loop, *step.body[tail:]]
project = methods["_project"]
assignment = next(
    n for n in project.body if isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) == "facts"
)
assert isinstance(assignment.value, ast.IfExp)
assignment.value = assignment.value.body
assert dump(inverse) == dump(old), "Original whole Recon AST inverse differs"

tests = {}
for path in (
    "tests/unit/service/test_native_recon_adoption.py",
    "tests/unit/recon/test_recon_fakebinance.py",
):
    a = ast.parse(previous(path).decode("utf-8"))
    b = tree(path)
    named = lambda t: {
        n.name: dump(n) for n in t.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }
    before, after = named(a), named(b)
    assert all(after.get(k) == value for k, value in before.items()), path
    tests[path] = {"prior_nodes_exact": len(before), "new_nodes": sorted(after.keys() - before.keys())}

source = tree("src/trader/sys/service/recon_runtime.py")
assert not any(
    isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
    and n.func.attr in {"query", "execute", "executemany"}
    for n in ast.walk(source)
), "SQL call introduced into SysService"
anchors = []
for path in Path("tests/hardening/h5/rows").glob("*.json"):
    for row in json.loads(path.read_text(encoding="utf-8")):
        if row.get("kind") not in {"RUN", "EQUIVALENT"}:
            continue
        module, anchor = row.get("module"), row.get("anchor")
        if not isinstance(module, str) or not isinstance(anchor, str):
            continue
        target = "src/" + module.replace(".", "/") + ".py"
        if not Path(target).is_file():
            continue
        before = previous(target).decode("utf-8").count(anchor)
        after = Path(target).read_text(encoding="utf-8").count(anchor)
        if before != after:
            anchors.append({"id": row["id"], "path": str(path), "before": before, "after": after})
files = (
    "src/trader/sys/service/recon_runtime.py",
    "src/trader/store/repos/recon_runtime.py",
    "src/trader/recon/recon.py",
    *tests,
)
report = {
    "base": BASE,
    "source_status": "WIP_NOT_READY",
    "native": "UNRUN_TRAIN6E_HOLD",
    "legacy_whole_recon_inverse_AST": "EXACT",
    "tests": tests,
    "no_SQL_calls_in_SysService": True,
    "anchor_count_changes": anchors,
    "files": {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in files},
    "limits": [
        "Changed position/ALGO/quarantine publications still explicitly held; required goal scope remains open.",
        "Original placeholder NTC remains unchanged.",
        "No actual Source positive FULL or physical cancellation proof is claimed from DATA/marker controls.",
        "Root metadata4/QUERY18/comparator9 and Source new controls remain native UNRUN.",
    ],
}
target = OUT / "SOURCE_PREFLIGHT.json"
if target.exists() and not (OUT / "SOURCE_PREFLIGHT.first.json").exists():
    (OUT / "SOURCE_PREFLIGHT.first.json").write_bytes(target.read_bytes())
target.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report, indent=2))
