"""Freeze owned test evidence; static reads only, no product import or runtime."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CACHE = Path(__file__).resolve().parent
TEST = "tests/unit/ctl/test_clock_service.py"
FIRST = CACHE / "clock-service-test-statics-syntax-20261020T002809362744Z.candidate.py"
FINAL = CACHE / "clock-service-test-statics-closed2-20261020T003032752217Z.json"
WATCH = [TEST, "src/trader_domain/clock_service.py", "src/trader/admin/ctl/clock_service.py"]
def pin(path):
    data = path.read_bytes()
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
tree = ast.parse((ROOT / TEST).read_bytes())
checks = json.loads(FINAL.read_bytes())
assert checks["all_static_pass"] and checks["unchanged"]
assert checks["after"] == {name: pin(ROOT / name) for name in WATCH}
assert pin(ROOT / TEST)["sha256"] == "af664b5b3a4f15abd57198cefac506addda8bf848a99a1cfdb14c9192a687d4a"
diff = "".join(difflib.unified_diff(FIRST.read_text().splitlines(keepends=True),
    (ROOT / TEST).read_text().splitlines(keepends=True), fromfile=str(FIRST.relative_to(ROOT)), tofile=TEST))
diffpath = CACHE / "clock-service-test-first-to-final.diff"
with diffpath.open("x", encoding="utf8", newline="\n") as handle:
    handle.write(diff)
statics = [
    CACHE / "clock-service-test-statics-first-20261020T002844020329Z.json",
    CACHE / "clock-service-test-statics-repair-20261020T002911179768Z.json",
    CACHE / "clock-service-test-statics-closed-20261020T002937437050Z.json",
    FINAL,
]
result = {
    "status": "FROZEN_OWNED_TEST_SOURCE_REVIEW_READY_RUNTIME_UNRUN",
    "tracked_ownership": [TEST],
    "adoption": "runtime-clock-bootstrap-root-adoption.json:e520a67bfe0aab842a00d17c3dc3869ecce2aeefb83eb9c9b205c7262b612b4e",
    "inputs": {name: pin(ROOT / name) for name in WATCH},
    "first_syntax_valid": {"path": str(FIRST.relative_to(ROOT)), **pin(FIRST)},
    "first_to_final": {"path": str(diffpath.relative_to(ROOT)), **pin(diffpath)},
    "statics": [{"path": str(path.relative_to(ROOT)), **pin(path)} for path in statics],
    "actual_static_history": [
        "First: Ruff34/format1/mypy5 own errors, raw command outputs retained; no pytest/runtime RED.",
        "Repair: Ruff10 fixed with21 remaining long lines before formatter; formatter exit0.",
        "Closed: remaining Ruff1 long signature, format0/mypy0; retained, no hidden rerun.",
        "Root-requested measured-phase cancellation control added; final all3 exit0, full strict no-incremental new-module scope.",
    ],
    "module_level_tests": [node.name for node in tree.body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")],
    "controls": [
        "Required native no-I/O/bootstrap graph, owned settings/policy and exact shared native pools.",
        "Actual raw HTTP/parse/probe/whole-root CAS and parsed success RTT exactly once; native adapter warm-up distinct.",
        "Physical failure/rejection streak, exact partition and literal overlapping stop precedence.",
        "Actual first/second request inherited tasks and same-task incomplete setup reentry before lease waits.",
        "Genuine financial commit and actual invalidation while provider suspended, winner financial graph/root retained.",
        "Actual session close exception/cancel, setup failure, waiting-task cancel and warmup/measured-task cancel; next actual sync recovers.",
        "Literal -1ns sample, sum-floor vs split-floor, later extra UTC, actual RequestSigner and clock-refusal invalidation.",
        "Strict L0 report completeness/native types/partition and detached original/replace graphs.",
    ],
    "runtime": {"executed": False, "product_imports_executed": False, "test_collection_executed": False,
                "real_task_tests": "Use actual asyncio.run/create_task/wait_for, not current_task replacement or fake loop; Windows loop infra remains a measured obligation.",
                "parent_scope": "ONE new module Windows/Linux; Linux plus5 selected unchanged architecture controls only after final root/peer review."},
    "limitations": ["No network/source authentication/live runtime migration/ENTRY closure/durability/dispatch/shutdown proof.",
        "Empty financial tuples are explicit clock-only diagnostics; separate race uses genuine full risk originals/approval/V2/cash/H1 commit.",
        "Static module-level test names are not a pytest collected-count claim; root retains real runtime evidence.",
        "Measurement lease covers own service operations; direct controller remains supported standalone, not round-wide global continuity."],
}
jsonpath, mdpath = CACHE / "clock-service-test-readiness.json", CACHE / "clock-service-test-readiness.md"
with jsonpath.open("xb") as handle:
    handle.write((json.dumps(result, indent=2) + "\n").encode())
text = f"""# Native clock-bundle test readiness\n\nOnly `{TEST}` is owned and changed. Final SHA `{result['inputs'][TEST]['sha256']}`; first syntax-valid source `ac3cd5b7` is recoverable, and the finite first-to-final diff is saved. Product sources remain frozen `437eb69f` / `e5edeaee`.\n\nAll three actual final static commands pass: Ruff check, format check and ordinary strict mypy `--no-incremental` on this one new module. Earlier actual34 Ruff findings, format failure,5 own typing findings and the later one-line formatting finding remain raw evidence; they are static findings, not fabricated runtime failures. No test, collection or product import has been executed here.\n\nThe new tests use genuine request/parse/probe/CAS and real task-context execution. Cancellation separately blocks the actual warm-up and the second configured-provider measured request. Cleanup failure/cancellation and session setup failure each require a following actual sync probe to succeed. Financial and invalidation races retain the actual winning root and complete financial projections. Strict diagnostic reports and literal native rounding remain separate from authority.\n\nRoot and independent peer review must precede the first focused runtime. Existing test modules are unchanged. No full R11, current runtime hook closure, source authentication, dispatch or durability acceptance is implied.\n"""
with mdpath.open("x", encoding="utf8", newline="\n") as handle:
    handle.write(text)
print(json.dumps({"readiness_json": pin(jsonpath), "readiness_md": pin(mdpath), "first_to_final": pin(diffpath),
                  "module_level_test_functions": len(result["module_level_tests"])}))
