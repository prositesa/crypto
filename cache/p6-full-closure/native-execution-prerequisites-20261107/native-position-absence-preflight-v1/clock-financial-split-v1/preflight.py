import ast
import copy
import hashlib
import json
import subprocess
from functools import lru_cache
from pathlib import Path

BASE = "845c63c79"
OUT = Path(__file__).parent


@lru_cache(None)
def old(path):
    return subprocess.check_output(["git", "show", f"{BASE}:{path}"]).decode("utf-8")


def dump(node):
    return ast.dump(node, include_attributes=False)


recon_path = "src/trader/recon/recon.py"
before = ast.parse(old(recon_path))
current = ast.parse(Path(recon_path).read_text(encoding="utf-8"))
inverse = copy.deepcopy(current)
port = next(n for n in inverse.body if isinstance(n, ast.ClassDef) and n.name == "OwnedPassPublication")
port.body = [n for n in port.body if not isinstance(n, ast.FunctionDef) or n.name != "capture_clock_cut"]
runtime = next(n for n in inverse.body if isinstance(n, ast.ClassDef) and n.name == "Recon")
run = next(n for n in runtime.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "_run_pass")
run.body = [
    n for n in run.body
    if not (
        isinstance(n, ast.If)
        and ast.unparse(n.test) == "self._async_publication is not None"
        and len(n.body) == 1
        and isinstance(n.body[0], ast.Expr)
        and isinstance(n.body[0].value, ast.Call)
        and ast.unparse(n.body[0].value.func) == "self._async_publication.capture_clock_cut"
    )
]
assert dump(inverse) == dump(before), "Clock hook inverse changed other original Recon nodes"
test_path = "tests/unit/service/test_native_recon_adoption.py"
named = lambda t: {
    n.name: dump(n) for n in t.body
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
}
a = named(ast.parse(old(test_path)))
b = named(ast.parse(Path(test_path).read_text(encoding="utf-8")))
assert all(b.get(k) == value for k, value in a.items())
new_names = sorted(b.keys() - a.keys())
new_cases = 0
for n in ast.parse(Path(test_path).read_text(encoding="utf-8")).body:
    if not isinstance(n, ast.FunctionDef) or n.name not in new_names:
        continue
    cases = 1
    for d in n.decorator_list:
        if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr == "parametrize":
            assert "request" not in ast.literal_eval(d.args[0]).split(",")
            assert isinstance(d.args[1], (ast.List, ast.Tuple))
            cases *= len(d.args[1].elts)
    new_cases += cases
assert new_cases == 4
changes = []
for p in Path("tests/hardening/h5/rows").glob("*.json"):
    for row in json.loads(p.read_text(encoding="utf-8")):
        if row.get("kind") not in {"RUN", "EQUIVALENT"}:
            continue
        module, anchor = row.get("module"), row.get("anchor")
        if not isinstance(module, str) or not isinstance(anchor, str):
            continue
        path = "src/" + module.replace(".", "/") + ".py"
        if not Path(path).is_file():
            continue
        counts = old(path).count(anchor), Path(path).read_text(encoding="utf-8").count(anchor)
        if counts[0] != counts[1]:
            changes.append({"id": row["id"], "path": str(p), "counts": counts})
assert not subprocess.check_output([
    "git", "diff", BASE, "--", "src/trader/risk/durable_repository.py", "src/trader/risk/inputs.py"
]), "Unowned native root/clock producer edited"
paths = [recon_path, "src/trader/sys/service/recon_runtime.py", test_path]
report = {
    "base": BASE,
    "status": "SOURCE_WIP_NOT_READY",
    "native": "UNRUN_TRAIN6E_HOLD",
    "financial_predicate": "Actual finalized digest/head plus identical books/receipts/contexts/records; original SQL/head/CAS still required.",
    "clock_producer": "Exact Source-owned RepositoryClock original now_utc_ns; Binance only, None stays None; native pass captures actual original clock cut.",
    "account_fences": "Original cut clock and captured market refs remain consumption fences; never take latest siblings as favorable facts.",
    "no_root_math_or_risk_inputs_edits": True,
    "whole_Recon_inverse_after_only_native_clock_hook": "EXACT",
    "prior_test_nodes_exact": len(a),
    "new_names": new_names,
    "new_literal_cases": new_cases,
    "anchor_count_changes": changes,
    "files": {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in paths},
}
(OUT / "SOURCE_PREFLIGHT.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report, indent=2))
