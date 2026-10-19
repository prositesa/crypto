"""Explicit source/hash/AST reader only; no project imports or product calls."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
HISTORY = HERE / "quality-publication-source-history"

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def write_new(path: Path, raw: bytes) -> None:
    if path.exists():
        assert path.read_bytes() == raw, path
    else:
        with path.open("xb") as stream:
            stream.write(raw)

def funcs(raw: bytes) -> dict[str, bytes]:
    text = raw.decode("utf-8")
    lines = text.splitlines(keepends=True)
    result = {}
    def walk(body: list[ast.stmt], prefix: tuple[str, ...]) -> None:
        for node in body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = (*prefix, node.name)
                if not isinstance(node, ast.ClassDef):
                    start = min([node.lineno, *[d.lineno for d in node.decorator_list]])
                    key = ".".join(name)
                    assert key not in result
                    result[key] = "".join(lines[start - 1:node.end_lineno]).encode("utf-8")
                walk(node.body, name)
    walk(ast.parse(text).body, ())
    return result

adoption_path = HERE / "quality-publication-root-adoption.json"
adoption_raw = adoption_path.read_bytes()
adoption = json.loads(adoption_raw)
source_paths = (
    "src/trader_domain/quality_publication.py",
    "src/trader/marketdata/publisher.py",
    "src/trader/marketdata/state.py",
)
sources = {}
for name in source_paths:
    raw = (ROOT / name).read_bytes()
    ast.parse(raw)
    archive = HISTORY / f"final-{Path(name).name}-{sha(raw)[:8]}"
    write_new(archive, raw)
    sources[name] = {"sha256": sha(raw), "bytes": len(raw), "preserved": archive.relative_to(ROOT).as_posix()}

unchanged_pins = {}
for name, expected in adoption["all14_current_source_design_pins_exact_before_code"].items():
    if name in source_paths:
        continue
    actual = sha((ROOT / name).read_bytes())
    unchanged_pins[name] = {"expected": expected, "actual": actual, "exact": expected == actual}
assert len(unchanged_pins) == 12 and all(v["exact"] for v in unchanged_pins.values())
old_tests = {}
for name, expected in adoption["old7_test_modules_frozen_before_code"].items():
    actual = sha((ROOT / name).read_bytes())
    old_tests[name] = {"expected": expected, "actual": actual, "exact": expected == actual}
assert len(old_tests) == 7 and all(v["exact"] for v in old_tests.values())

function_proof = {}
for short, expected in (("publisher.py", "5d2520cf"), ("state.py", "8ae3c7ae")):
    old = (HISTORY / f"{short}-baseline-{expected}").read_bytes()
    current = (ROOT / f"src/trader/marketdata/{short}").read_bytes()
    before, after = funcs(old), funcs(current)
    changed = sorted(name for name in before if before[name] != after[name])
    function_proof[short] = {
        "baseline_sha256": sha(old),
        "current_sha256": sha(current),
        "baseline_qualified_function_count": len(before),
        "changed_old_functions": changed,
        "unchanged_old_function_count": len(before) - len(changed),
        "new_functions": sorted(set(after) - set(before)),
        "all_old_MarketViewImpl_functions_byte_exact": all(before[name] == after[name] for name in before if name.startswith("MarketViewImpl.")),
    }
    assert function_proof[short]["all_old_MarketViewImpl_functions_byte_exact"]
    delta = "".join(difflib.unified_diff(old.decode("utf-8").splitlines(keepends=True), current.decode("utf-8").splitlines(keepends=True), fromfile=f"baseline/{short}", tofile=f"current/{short}"))
    write_new(HERE / f"quality-publication-{short}.diff", delta.encode("utf-8"))

statics_path = HERE / "quality-publication-statics-final.json"
statics_raw = statics_path.read_bytes()
statics = json.loads(statics_raw)
assert len(statics["results"]) == 3 and all(v["status"] == "fulfilled" and v["value"]["exit_code"] == 0 for v in statics["results"])
result = {
    "status": "SOURCE_FROZEN_STATIC_PASS_RUNTIME_PENDING_ROOT",
    "claim": "4ac102e6; root adoption b675 and sync complete before coding",
    "sources": sources,
    "root_adoption": {"path": adoption_path.relative_to(ROOT).as_posix(), "sha256": sha(adoption_raw)},
    "compatibility_refinements": [
        "No new public MarketViewImpl method; capture lives ONLY on actual store.",
        "ContractRecord native original fields checked BEFORE native public model_validate(strict=True); no JSON serialization and no Decimal encoding normalization.",
        "Private one-pointer legacy result capture preserves stored IS result identities while private provenance remains separately detached."
    ],
    "unchanged12_adopted_source_design_pins": unchanged_pins,
    "unchanged7_old_tests": old_tests,
    "qualified_function_read_proof": function_proof,
    "statics": {"path": statics_path.relative_to(ROOT).as_posix(), "sha256": sha(statics_raw), "all3_exit0": True},
    "history": "First written and pre-static/native/identity versions retained as separate exact files in quality-publication-source-history; actual first static RED retained in quality-publication-statics-first.json.",
    "source_read_fix": "First patch's disconnect-clear block landed at an ordinary top check; exact first bytes preserved, moved before first static invocation. No executed RED claim for that reader finding.",
    "runtime_calls": 0,
    "tests": 0,
    "limitations": "Legacy structural association only. UTC judgment unavailable. No complete raw facts/hysteresis rollback/thread-safety/source-owner/ENTRY/currentness/latency or R11 acceptance. Reentrant controls during failing copy stay applied; writer does not restore old root."
}
target = HERE / "quality-publication-source-freeze.json"
write_new(target, (json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"sources": sources, "receipt": target.relative_to(ROOT).as_posix(), "receipt_sha256": sha(target.read_bytes()), "statics_sha256": sha(statics_raw), "all12pins7oldtests_exact": True, "old_function_diff": function_proof}, indent=2))
