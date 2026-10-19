"""Reader-only source/AST/hash evidence; imports no project/product modules."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
HISTORY = HERE / "clock-plan-source-history"

def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def write_new(path: Path, raw: bytes) -> None:
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError(f"existing evidence differs: {path}")
        return
    with path.open("xb") as stream:
        stream.write(raw)

def functions(raw: bytes) -> dict[str, bytes]:
    source = raw.decode("utf-8")
    lines = source.splitlines(keepends=True)
    found: dict[str, bytes] = {}
    def visit(body: list[ast.stmt], prefix: tuple[str, ...]) -> None:
        for node in body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = prefix + (node.name,)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    start = min([node.lineno] + [item.lineno for item in node.decorator_list])
                    key = ".".join(name)
                    if key in found:
                        raise ValueError(f"duplicate qualified function: {key}")
                    found[key] = "".join(lines[start - 1:node.end_lineno]).encode("utf-8")
                visit(node.body, name)
    visit(ast.parse(source).body, ())
    return found

baseline_path = HISTORY / "clock-d08f4f54.py"
baseline = baseline_path.read_bytes()
assert digest(baseline) == "d08f4f541cc59dd2812d230ed92651a068f72406e24b9e793a40a1fc2883aa73"
clock_path = ROOT / "src/trader_domain/clock.py"
plan_path = ROOT / "src/trader_domain/clock_plan.py"
clock = clock_path.read_bytes()
plan = plan_path.read_bytes()
clock_ast = ast.parse(clock)
clock_ast.body = [node for node in clock_ast.body if not (isinstance(node, ast.ClassDef) and node.name == "ClockBracketRead")]
for node in clock_ast.body:
    if isinstance(node, ast.ClassDef) and node.name == "SystemClock":
        node.body = [child for child in node.body if not (isinstance(child, ast.FunctionDef) and child.name == "read_bracket")]
ast_equal = ast.dump(clock_ast, include_attributes=False) == ast.dump(ast.parse(baseline), include_attributes=False)
assert ast_equal
old_functions = functions(baseline)
new_functions = functions(clock)
function_proof = {key: {"sha256": digest(raw), "current_sha256": digest(new_functions[key]), "exact_bytes": raw == new_functions[key]} for key, raw in old_functions.items()}
assert all(item["exact_bytes"] for item in function_proof.values())
added_functions = sorted(set(new_functions) - set(old_functions))
assert added_functions == ["ClockBracketRead.__post_init__", "SystemClock.read_bracket"]
adoption_path = HERE / "clock-plan-root-adoption.json"
adoption_raw = adoption_path.read_bytes()
adoption = json.loads(adoption_raw)
input_proof = {}
for name, expected in adoption["all24_current_input_pins_exact_before_code"].items():
    if name == "src/trader_domain/clock.py":
        continue
    raw = (ROOT / name).read_bytes()
    input_proof[name] = {"expected": expected, "actual": digest(raw), "bytes": len(raw), "exact": digest(raw) == expected}
assert len(input_proof) == 23 and all(row["exact"] for row in input_proof.values())
sources = {}
for name, raw in (("clock.py", clock), ("clock_plan.py", plan)):
    archived = HISTORY / f"final-{Path(name).stem}-{digest(raw)[:8]}.py"
    write_new(archived, raw)
    sources[f"src/trader_domain/{name}"] = {"sha256": digest(raw), "bytes": len(raw), "preserved": archived.relative_to(ROOT).as_posix()}
first_plan = (HISTORY / "first-clock_plan-126f6087.py").read_bytes()
for label, before, after in (("clock-d08-to-final", baseline, clock), ("clock-plan-first-to-final", first_plan, plan)):
    delta = "".join(difflib.unified_diff(before.decode("utf-8").splitlines(keepends=True), after.decode("utf-8").splitlines(keepends=True), fromfile=f"{label}:before", tofile=f"{label}:after"))
    write_new(HERE / f"{label}.diff", delta.encode("utf-8"))
static_path = HERE / "clock-plan-statics-final.json"
static_raw = static_path.read_bytes()
static = json.loads(static_raw)
assert len(static["results"]) == 3 and all(row["status"] == "fulfilled" and row["value"]["exit_code"] == 0 for row in static["results"])
result = {
    "status": "FINAL_SOURCE_FROZEN_STATIC_PASS_NO_RUNTIME",
    "claim": "5acaa30f; root adopted after claim/sync complete",
    "adoption_sha256": digest(adoption_raw),
    "sources": sources,
    "old_clock_baseline": {"path": baseline_path.relative_to(ROOT).as_posix(), "sha256": digest(baseline)},
    "old_module_ast_exact_after_only_dto_and_method_removed": ast_equal,
    "old_qualified_function_count": len(function_proof),
    "old_function_byte_proof": function_proof,
    "only_added_qualified_functions": added_functions,
    "all23_other_adopted_input_pins": input_proof,
    "statics_receipt": {"path": static_path.relative_to(ROOT).as_posix(), "sha256": digest(static_raw), "all3_exit0": True},
    "initial_source_and_static_findings": ["clock-plan-first-source.json", "clock-plan-statics-first.json"],
    "plan_first_to_final_change": "private truth argument keyword-only; narrow same-module flat-operands noqa; Ruff formatting only",
    "runtime_calls": 0,
    "tests": 0,
    "limitations": "Pure arithmetic prerequisite only; no source-owner/authenticity/ENTRY/currentness/chronology or phase acceptance. Runtime awaits root authorization."
}
receipt = HERE / "clock-plan-source-freeze.json"
write_new(receipt, (json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"sources": sources, "old_functions": len(function_proof), "all23pins_exact": True, "receipt": str(receipt.relative_to(ROOT)), "receipt_sha256": digest(receipt.read_bytes()), "statics_sha256": digest(static_raw)}, indent=2))
