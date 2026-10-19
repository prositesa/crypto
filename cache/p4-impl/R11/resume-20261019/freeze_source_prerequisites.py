"""Source/AST/hash evidence only; no project imports or runtime tests."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
HISTORY = HERE / "source-prerequisite-source-history"
BASELINE = HERE / "source-prerequisite-root-baseline"

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def write_new(path: Path, raw: bytes) -> None:
    if path.exists():
        assert path.read_bytes() == raw, path
    else:
        with path.open("xb") as stream:
            stream.write(raw)

def functions(raw: bytes) -> dict[str, bytes]:
    source = raw.decode("utf-8")
    lines = source.splitlines(keepends=True)
    output = {}
    def visit(body: list[ast.stmt], prefix: tuple[str, ...]) -> None:
        for node in body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                name = (*prefix, node.name)
                if not isinstance(node, ast.ClassDef):
                    start = min([node.lineno, *[item.lineno for item in node.decorator_list]])
                    key = ".".join(name)
                    assert key not in output
                    output[key] = "".join(lines[start - 1:node.end_lineno]).encode("utf-8")
                visit(node.body, name)
    visit(ast.parse(source).body, ())
    return output

source_names = ("src/trader_domain/clock.py", "src/trader/risk/memory_store.py")
adoption_path = HERE / "source-prerequisite-root-adoption.json"
adoption_raw = adoption_path.read_bytes()
adoption = json.loads(adoption_raw)
sources = {}
proof = {}
for name in source_names:
    short = Path(name).name
    baseline = (BASELINE / short).read_bytes()
    assert sha(baseline) == adoption["baseline"][name]["sha256"]
    current = (ROOT / name).read_bytes()
    old_funcs, new_funcs = functions(baseline), functions(current)
    changed = sorted(key for key, raw in old_funcs.items() if new_funcs[key] != raw)
    added = sorted(set(new_funcs) - set(old_funcs))
    if short == "clock.py":
        assert len(old_funcs) == 67 and changed == []
        assert added == ["ClockOffsetEstimator.probe_once", "ClockOffsetEstimator.probe_once_async"]
        stripped = ast.parse(current)
        for node in stripped.body:
            if isinstance(node, ast.ClassDef) and node.name == "ClockOffsetEstimator":
                node.body = [member for member in node.body if not (isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)) and member.name in {"probe_once", "probe_once_async"})]
        ast_exact = ast.dump(stripped, include_attributes=False) == ast.dump(ast.parse(baseline), include_attributes=False)
        assert ast_exact
    else:
        assert len(old_funcs) == 38
        assert changed == ["MemoryRiskRepository.commit", "MemoryRiskRepository.load_context", "MemoryRiskRepository.lookup", "MemoryRiskRepository.read"]
        assert added == ["MemoryRiskRepository._capture_root"]
        # The entire tail beginning at actual final publication lock is exact.
        old_commit = old_funcs["MemoryRiskRepository.commit"]
        new_commit = new_funcs["MemoryRiskRepository.commit"]
        marker = b"        with self._publication:\n"
        assert old_commit[old_commit.index(marker):] == new_commit[new_commit.index(marker):]
        ast_exact = None
    archive = HISTORY / f"final-{short}-{sha(current)[:8]}"
    write_new(archive, current)
    sources[name] = {"sha256": sha(current), "bytes": len(current), "preserved": archive.relative_to(ROOT).as_posix()}
    proof[name] = {
        "baseline_sha256": sha(baseline), "baseline_function_count": len(old_funcs),
        "changed_old_functions": changed, "new_functions": added,
        "unchanged_old_function_count": len(old_funcs) - len(changed),
        "old_module_ast_exact_after_only2probe_removal": ast_exact,
        "final_commit_lock_and_entire_tail_byte_exact": True if short == "memory_store.py" else None,
        "old_function_sha256": {key: {"baseline": sha(raw), "current": sha(new_funcs[key]), "exact": raw == new_funcs[key]} for key, raw in old_funcs.items()},
    }
    delta = "".join(difflib.unified_diff(baseline.decode("utf-8").splitlines(keepends=True), current.decode("utf-8").splitlines(keepends=True), fromfile=f"baseline/{short}", tofile=f"current/{short}"))
    write_new(HERE / f"source-prerequisite-{short}.diff", delta.encode("utf-8"))

api_path = HERE / "source-prerequisite-api.json"
api_raw = api_path.read_bytes()
api = json.loads(api_raw)
other_pins = {}
for name, expected in api["source_pins"].items():
    if name in source_names:
        continue
    actual = sha((ROOT / name).read_bytes())
    other_pins[name] = {"expected": expected["sha256"], "actual": actual, "exact": actual == expected["sha256"]}
assert len(other_pins) == 11 and all(row["exact"] for row in other_pins.values())
statics_path = HERE / "source-prerequisite-statics-final.json"
statics_raw = statics_path.read_bytes()
statics = json.loads(statics_raw)
assert all(row["status"] == "fulfilled" and row["value"]["exit_code"] == 0 for row in statics["results"])
result = {
    "status": "FINAL_SOURCE_FROZEN_FIRST_STATICS_PASS_RUNTIME_PENDING_ROOT",
    "claim": adoption["claim_commit"],
    "adoption": {"path": adoption_path.relative_to(ROOT).as_posix(), "sha256": sha(adoption_raw)},
    "api_sha256": sha(api_raw), "sources": sources, "function_proof": proof,
    "unchanged11_other_source_design_pins": other_pins,
    "statics": {"path": statics_path.relative_to(ROOT).as_posix(), "sha256": sha(statics_raw), "first3_exit0": True, "repairs": 0},
    "first_syntax_valid_versions": "source-prerequisite-source-history/first-*; identical to final, preserved before statics",
    "actual_static_red": None,
    "tests": 0, "product_runtime_calls": 0,
    "limitations": "Prerequisites only; external shared estimator writers remain possible, no source-owner/private authoritative clock/full temporal collector/ENTRY/currentness or durable acceptance. Captured-budget repository contracts unchanged."
}
target = HERE / "source-prerequisite-source-freeze.json"
write_new(target, (json.dumps(result, indent=2) + "\n").encode("utf-8"))
print(json.dumps({"sources": sources, "receipt": target.relative_to(ROOT).as_posix(), "receipt_sha256": sha(target.read_bytes()), "statics_sha256": sha(statics_raw), "all67clock_exact": True, "memory_changed_only4": True, "finalCAS_tail_exact": True, "other11pins_exact": True}, indent=2))
