"""Source-only review and exact first failed/new/affected selector preparation."""
import ast
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-portal-http-runtime"
H = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1"
A = H / "actual2-repair-author-v1"
N = H / "integrated-review-v1/ACTUAL2_FINAL3_SOURCE_REVIEW.json"
assert not N.exists()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
cp_path = A / "checkpoint-001-final-source3/CHECKPOINT.json"
assert sha(cp_path.read_bytes()) == "379a83cc7fd376bd27caa8eb7e63f0fd428edf90eb1c6a1992f302ae0aeb6917"
cp = json.loads(cp_path.read_text(encoding="utf-8"))
for name in ("static", "proof", "inverse", "selectors"):
    item = cp[name]
    assert sha(Path(item["path"]).read_bytes()) == item["sha256"]
sources = {}
for path, pin in cp["sources"].items():
    raw = (W / path).read_bytes()
    assert sha(raw) == pin
    sources[path] = raw.decode("utf-8")
    ast.parse(sources[path])
old = subprocess.check_output(["git", "show", "eac16910fcc11937737b91b04b05c3be77bc7161:tests/unit/dash/test_app.py"], cwd=W)
assert sha(old) == "db879adf93f320508abbb5629e40dae2c04aaefe7c893bc53b9a5266f29d8760"
assert sources["tests/unit/dash/test_app.py"].encode("utf-8").startswith(old)
catalogue = json.loads(Path(cp["selectors"]["path"]).read_text(encoding="utf-8"))
assert catalogue["new_cases"] == 3 and catalogue["reserved_request_absent"]
selectors = list(catalogue["affected_original_selectors"]) + [row["selector"] for row in catalogue["new"]]
assert len(selectors) == len(set(selectors)) == 6
cases = 0
for selector in selectors:
    path, function = selector.split("::")
    source = sources.get(path)
    if source is None:
        source = (W / path).read_text(encoding="utf-8")
    node = next(node for node in ast.parse(source).body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function)
    rows = 1
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and ast.unparse(decorator.func) == "pytest.mark.parametrize":
            names = ast.literal_eval(decorator.args[0])
            names = [part.strip() for part in names.split(",")] if isinstance(names, str) else names
            assert "request" not in names
            assert isinstance(decorator.args[1], (ast.List, ast.Tuple))
            rows *= len(decorator.args[1].elts)
    cases += rows
assert cases == 8, cases
E = H / "actual2-failed-new-affected8-preparation-v1"
E.mkdir(parents=True, exist_ok=False)
select_path = E / "SELECTORS.json"
select_path.write_text(json.dumps(selectors, indent=2) + "\n", encoding="utf-8", newline="\n")
result = {
    "at": datetime.now(UTC).isoformat(), "reviewer": "RootCodex01a1d35d-6f16/win-naji",
    "status": "CLOSED0_SOURCE_ONLY_ACTUAL2_REPAIR3_RUNTIME_UNRUN",
    "checkpoint_sha256": sha(cp_path.read_bytes()), "sources": cp["sources"],
    "source_dispositions": [
        "Package declaration restores both exact effective plan paths without changing the package ownership test.",
        "Safe response header tuple10/body33 is passive immutable source DATA byte-exact to the previously retained original canonical operands; no policy donor executes at module import.",
        "Real _HTTP/_Runtime constructors perform original sources then sealed initialization helper before any fields/native effects. Helper uses original declaration guard before and after the original header function, rechecks sources, and qualifies retained response identity/code/value equality without resealing or recapturing request-time values.",
        "Three framework factory bodies, original safe response/error/refusal/source functions and security/APP2/fixture/grants remain source-exact; new helper is part of original declaring function capsule.",
        "Original test_app whole prefix including safe-operand controls is byte-exact; two appended controls/three cases exercise original create_app donor substitution and actual original-return operand drift, require zero foreign/native effects, empty uninitialized owner, and restored genuine factory.",
    ],
    "first_selector_scope": {"functions": 6, "literal_cases": 8, "roles": "failed2 +new3 +affected original safeoperand2 +actual healthy1", "path": str(select_path), "sha256": sha(select_path.read_bytes()), "AST_and_reserved_request_checked": True},
    "prior_actual_NORMAL66": {"passed": 12608, "failed": 2, "clean": True, "root_sha256": "f8c61256a8fe2e4430b5cb86ed970f24b54ec51957b2b2ce95183fe9b08692c4", "status": "REMAINS_RED_B_NOTSTARTED"},
    "next": "Actual published source identity and canonical current-source pre-gate first, then selected8 only; qualify additional actual constructor-affected old cases after this result, no blanket12608 replay.",
    "not_credit": ["runtime", "native", "whole normal66 green", "B", "phase acceptance", "merge/release/deploy"],
}
for path, pin in cp["sources"].items():
    assert sha((W / path).read_bytes()) == pin
N.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps({"path": str(N), "sha256": sha(N.read_bytes()), "selectors_sha256": sha(select_path.read_bytes()), "cases": cases}))
